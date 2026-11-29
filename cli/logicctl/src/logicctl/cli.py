"""The commands: status, show, look. A few lines with a last RESULT line, or one JSON object."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, project as project_module, session, views
from .notepad import NotePad
from .project import CannotSay, Project, bar_text, missing_plugins, pan_text, read_project

EXIT_OK, EXIT_PARTLY, EXIT_NOTHING = 0, 1, 2
NOT_A_PROJECT = "not a Logic project folder"
UNREADABLE = "cannot be read"
_touching = False            # a command has begun to touch Logic: something may be left open if it dies


def _why(e) -> str:
    """An exception as the lines name it: its type and its message."""
    return "%s: %s" % (type(e).__name__, str(e)[:160])


def _touching_from_here() -> None:
    """Said before the first call that may touch Logic. It stays said until the run has printed
    its own last line (`_emit`), wherever it dies before that: main() then ends the run with one
    line that says what may still be open (`_died`). It is not taken back on the way out of a
    guarded part: the run has not spoken yet."""
    global _touching
    _touching = True


def _level(db) -> str:
    return "?" if db is None else "%.1f" % db


def _tempo(bpm) -> str:
    return "?" if not isinstance(bpm, (int, float)) else "%.1f" % bpm


def _emit(lines: list[str], payload: dict, as_json: bool, code: int) -> int:
    global _touching
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=1, default=str))
    else:
        for line in lines:
            print(line)
    _touching = False             # the run has printed its own last line, which says what is still open
    return code


# ---- status ----

def render_status(state: session.Status) -> list[str]:
    accessibility = "accessibility: %s" % ("allowed" if state.accessibility else "not allowed")
    if not state.running:
        return ["Logic: not running",
                "screen: %s" % ("locked" if state.screen_locked else "unlocked"),
                accessibility,
                "RESULT " + session.summary(state)]
    lines = ["Logic: running"]
    for path, changed in state.documents:
        lines.append("open: %s — %s" % (path or "a project never saved",
                                        "unsaved changes" if changed else "unchanged"))
    if state.question_not_read:                # Logic's windows could not be looked at: not "none"
        lines.append("question on screen: not read (%s)" % state.question_not_read)
    else:
        lines.append("question on screen: %s" % (state.question or "none"))
    lines.append("screen: %s" % ("locked" if state.screen_locked else "unlocked"))
    lines.append(accessibility)
    lines.append("RESULT " + session.summary(state))
    return lines


def _status_payload(state: session.Status) -> dict:
    return {"command": "status", "logicctl": __version__, "running": state.running,
            "documents": [{"path": path, "unsaved_changes": changed} for path, changed in state.documents],
            "question": state.question, "question_not_read": state.question_not_read,
            "screen_locked": state.screen_locked, "accessibility": state.accessibility,
            "error": state.error, "result": session.summary(state)}


def cmd_status(args) -> int:
    state = session.status()
    code = EXIT_NOTHING if state.error else EXIT_OK
    return _emit(render_status(state), _status_payload(state), args.json, code)


# ---- show ----

def _plug_names(track) -> str:
    return ", ".join(plug.name + (" (side chain: %s)" % plug.side_chain if plug.side_chain else "")
                     for plug in track.plugins)


def _region_note(project: Project, track_name: str) -> str:
    regions = project.regions.get(track_name, [])
    if not regions:
        return "no regions"
    seconds = sum(region.seconds or 0 for region in regions)
    if len(regions) == 1:
        return "1 region, bar %s, %.1f s" % (bar_text(regions[0].start_bar), seconds)
    return "%d regions, first at bar %s, %.1f s in all" % (
        len(regions), bar_text(regions[0].start_bar), seconds)


def _warnings(project: Project, missing: list[str] | None, unsaid: str | None = None) -> list[str]:
    warnings = []
    if project.missing_files:
        warnings.append("%d audio file%s missing (%s)" % (
            len(project.missing_files), "" if len(project.missing_files) == 1 else "s",
            ", ".join(project.missing_files)))
    if project.third_party_slots:
        warnings.append("%d third-party plug-in slot%s, listed by code (--check-plugins names "
                        "the ones this Mac does not list)" % (
                            project.third_party_slots, "" if project.third_party_slots == 1 else "s"))
    if missing:
        warnings.append("%d plug-in%s this Mac does not list (%s); that list can be incomplete" % (
            len(missing), "" if len(missing) == 1 else "s", ", ".join(missing)))
    if unsaid:                       # the list of this Mac's Audio Units could not be read
        warnings.append("plug-ins this Mac lists: not read (%s)" % unsaid)
    return warnings


def render_project(project: Project, missing: list[str] | None = None, *, regions: bool = False,
                   markers: bool = False, note_pad: bool = False, unsaid: str | None = None) -> list[str]:
    saved = project.saved.strftime("%Y-%m-%d %H:%M")
    rate = "%g kHz" % (project.sample_rate / 1000) if project.sample_rate else "sample rate unknown"
    lines = ["%s — %s, saved %s, %s" % (project.path.name, project.logic_version, saved, rate),
             "audio tracks (%d):" % len(project.tracks)]
    for track in project.tracks:
        parts = ["%-15s" % track.name[:15], "%-10s" % track.channel, "%7s dB" % _level(track.fader_db),
                 "pan %s" % pan_text(track.pan)]
        if track.muted:
            parts.append("muted")
        if track.soloed:
            parts.append("soloed")
        parts.append(_region_note(project, track.name))
        line = "  " + "  ".join(parts)
        if track.plugins:
            line += "   " + _plug_names(track)
        lines.append(line)
    if project.stereo_out is not None:
        lines.append("stereo out: %s dB, %s" % (
            _level(project.stereo_out.fader_db),
            ", ".join(plug.name for plug in project.stereo_out.plugins) or "no plug-ins"))
    lines.append("not handled: %d track%s%s" % (
        len(project.others), "" if len(project.others) == 1 else "s",
        " (%s)" % ", ".join(project.others) if project.others else ""))
    lines.append("tempo: %s bpm at bar 1, %d tempo event%s; %s; key %s" % (
        _tempo(project.tempo), project.tempo_events, "" if project.tempo_events == 1 else "s",
        project.time_signature or "?", project.key or "?"))
    lines.append("markers: %d" % len(project.markers))
    if markers:
        lines += ["  bar %s  %s" % (bar_text(marker.bar), marker.name) for marker in project.markers]
    if regions:
        for track in project.tracks:
            for region in project.regions.get(track.name, []):
                lines.append("  %-15s  bar %s  %.1f s  %s  %s" % (
                    track.name[:15], bar_text(region.start_bar), region.seconds or 0, region.name,
                    region.file or "no file"))
    pad = project.note_pad
    lines.append("note pad: %s" % ("none" if pad is None else "%d lines, first %r" % (pad.line_count, pad.first)))
    if note_pad and pad is not None:
        lines.append(pad.text.rstrip("\n"))
    warnings = _warnings(project, missing, unsaid)
    lines.append("warnings: %s" % ("; ".join(warnings) if warnings else "none"))
    lines.append("RESULT %s: %d audio tracks, %d track%s not handled, %d warning%s" % (
        project.name, len(project.tracks), len(project.others),
        "" if len(project.others) == 1 else "s", len(warnings),
        "" if len(warnings) == 1 else "s"))
    return lines


def _track_payload(track) -> dict:
    return {"name": track.name, "channel": track.channel, "fader_db": track.fader_db, "pan": track.pan,
            "muted": track.muted, "soloed": track.soloed, "output": track.output,
            "plugins": [{"name": plug.name, "native": plug.native, "side_chain": plug.side_chain}
                        for plug in track.plugins]}


def project_payload(project: Project, missing: list[str] | None = None, unsaid: str | None = None) -> dict:
    """The same information as `render_project`, all of it whatever flags were given. `unsaid`: why
    the list of this Mac's Audio Units could not be read (`missing` is None then)."""
    stereo = project.stereo_out
    return {"command": "show", "logicctl": __version__, "path": str(project.path), "name": project.name,
            "logic_version": project.logic_version, "sample_rate": project.sample_rate,
            "saved": project.saved.isoformat(timespec="seconds"), "tempo": project.tempo,
            "tempo_events": project.tempo_events, "time_signature": project.time_signature,
            "key": project.key,
            "tracks": [dict(_track_payload(track),
                            regions=[{"name": r.name, "start_bar": r.start_bar, "seconds": r.seconds,
                                      "file": r.file} for r in project.regions.get(track.name, [])])
                       for track in project.tracks],
            "others": project.others,
            "stereo_out": None if stereo is None else _track_payload(stereo),
            "markers": [{"name": marker.name, "bar": marker.bar} for marker in project.markers],
            "note_pad": None if project.note_pad is None else project.note_pad.text,
            "missing_files": project.missing_files, "third_party_slots": project.third_party_slots,
            "missing_plugins": missing, "plugins_list_not_read": unsaid}


def cmd_show(args) -> int:
    path = Path(args.project).resolve()
    if path.suffix != ".logicx" or not path.is_dir():
        return _emit(["RESULT %s: %s" % (args.project, NOT_A_PROJECT)],
                     {"error": NOT_A_PROJECT}, args.json, EXIT_NOTHING)
    try:
        found = read_project(path)
    except Exception as e:                      # noqa: BLE001 - nothing to recover: say what was found
        detail = _why(e)
        return _emit(["RESULT %s: %s (%s)" % (path.stem, UNREADABLE, detail)],
                     {"error": UNREADABLE, "detail": detail}, args.json, EXIT_NOTHING)
    missing = unsaid = None
    if args.check_plugins:
        try:
            missing = missing_plugins(path)
        except CannotSay as e:                  # the project is read; only this Mac's list is not
            unsaid = str(e)
    lines = render_project(found, missing, regions=args.regions, markers=args.markers,
                           note_pad=args.note_pad, unsaid=unsaid)
    code = EXIT_PARTLY if unsaid else EXIT_OK
    return _emit(lines, project_payload(found, missing, unsaid), args.json, code)


# ---- look ----

def _failed(missing: list[str], reading: str) -> str | None:
    """'not read (<reason>)' when that reading is among the failures, else None."""
    hit = next((m for m in missing if m.startswith("the %s not read" % reading)), None)
    if hit is None:
        return None
    return "not read " + hit[hit.index("("):]


AS_IT_WAS = "it is still open, as it was"
MAY_BE_OPEN = "it may still be open in Logic (close it with \"Don't Save\")"
STILL_CHANGED = "it is still open, but Logic counts it as changed; nothing was saved"
NOT_SAID = "Logic does not say whether the project is still open"
NOTHING_OPENED = "nothing was opened"
NOT_OPEN_ANYMORE = "it is no longer open: the tool closed nothing"


def _bundle_note(unchanged: bool | None, not_compared: str | None = None) -> str:
    """Said only when the two digests of the bundle were compared; else that they were not, and
    why when that is known."""
    if unchanged is None:
        return "; the bundle was not compared" + (" (%s)" % not_compared if not_compared else "")
    return "; the bundle is unchanged" if unchanged else "; WARNING: files of the bundle changed"


def _ending(was_open: bool, after: str, unchanged: bool | None, *, closed: bool,
            close_failed: str | None = None, unsaid: str | None = None,
            not_compared: str | None = None) -> tuple[str, str, bool]:
    """(The line that says what became of the project, what the RESULT line says is still open, and
    whether that line already speaks of the bundle.) Only what Logic said is said.

    Logic does not say (`unsaid`: it could not be asked; `after` is `unknown`): that is said, and
    nothing of what is open. "As it was": only of a project that was open before, is still open,
    and that Logic does not count as changed. "Closed without saving": only when the tool closed
    the project (`closed`: close_without_saving asked Logic to, and Logic said it is closed) and
    Logic does not list it any more. A project the tool opened that is still open, or whose close
    failed: it may still be open, and the person at the screen is told what to do."""
    bundle, failed = _bundle_note(unchanged, not_compared), ""
    if close_failed:
        failed = "; the close failed (%s)" % close_failed
    if unsaid or after == "unknown":
        return NOT_SAID + (" (%s)" % unsaid if unsaid else "") + failed + bundle, NOT_SAID, True
    if not was_open and (close_failed or after in ("open", "changed")):
        return MAY_BE_OPEN + failed + bundle, MAY_BE_OPEN, True
    if was_open and after == "changed":
        return STILL_CHANGED, STILL_CHANGED, False
    if was_open and after == "open":
        return "left open: it was open before", AS_IT_WAS, False
    left = "closed without saving" if closed else (NOTHING_OPENED if not was_open else NOT_OPEN_ANYMORE)
    return left + bundle, "nothing is open", True


def _has_assistant(project: Project) -> bool:
    """The project's file shows the Mastering Assistant on the Stereo Out."""
    stereo = project.stereo_out
    return stereo is not None and any(plug.name == "Mastering Assistant" for plug in stereo.plugins)


def render_look(name: str, looked: views.Looked, missing: list[str], *, ending: tuple[str, str],
                made: bool, stopped: str | None = None, stopped_after: str | None = None,
                not_done: list[tuple[str, str]] = (), note_pad: bool = False) -> list[str]:
    """The lines of `look` after its first. `ending`: what became of the project and what is still
    open (`_ending`). `made`: whether a reading was made. `stopped`: why the reading stopped (S3);
    `stopped_after`: a window found once the project was closed. `not_done`: (what could not be
    done after the readings, why)."""
    lines = []
    failed = _failed(missing, "chords and key")
    if failed:
        lines.append("chords: %s" % failed)
    else:
        chords = "%d on the chord track" % views.chord_count(looked.chords) if looked.chords else "none"
        lines.append("chords: %s%s" % (chords, ", key %s" % looked.key if looked.key else ""))
    failed = _failed(missing, "tempo")
    lines.append("tempo: %s" % (failed or "%s bpm at bar 1" % _tempo(looked.tempo)))
    failed = _failed(missing, "locators")
    lines.append("locators: %s" % (failed or looked.locators or "not read"))
    failed = _failed(missing, "Mastering Assistant")
    lines.append("mastering assistant: %s" % (failed or looked.mastering_assistant or "not read"))
    failed = _failed(missing, "note pad")
    if failed:
        lines.append("note pad: %s" % failed)
    elif not looked.note_pad:
        lines.append("note pad: none")
    else:
        pad = NotePad(looked.note_pad)
        lines.append("note pad: %d lines, first %r" % (pad.line_count, pad.first))
        if note_pad:
            lines.append(looked.note_pad.rstrip("\n"))
    failed = _failed(missing, "volumes")
    lines.append("volumes as Logic shows them: %s" % (
        failed or ", ".join("%s %s dB" % (who, _level(db)) for who, db in looked.volumes.items())))
    lines += list(looked.notes)                # what a reading had to leave as it found it
    for why in (stopped, stopped_after):
        if why:
            lines.append("stopped: %s" % why)
    for what, why in not_done:
        lines.append("not done: %s (%s)" % (what, why))
    left, state = ending
    lines.append(left)
    tail = "; not read: " + ", ".join(m[4:].split(" not read")[0] for m in missing) if missing else ""
    if not_done:
        tail += "; not done: " + ", ".join(what for what, _why in not_done)
    tail += "".join("; %s" % note for note in looked.notes)
    lines.append("RESULT %s: %s; %s%s" % (name, _read_or_stopped(stopped, stopped_after, made), state, tail))
    return lines


def _read_or_stopped(stopped: str | None, stopped_after: str | None, made: bool) -> str:
    """What the RESULT line of `look` says was done: read in Logic (only when a reading was made),
    nothing was read, stopped at a window, or read and then stopped."""
    done = "stopped, %s" % stopped if stopped else "read in Logic" if made else "nothing was read"
    return done + (", then stopped, %s" % stopped_after if stopped_after else "")


def _look_payload(path: Path, looked: views.Looked, missing: list[str], still_open: bool,
                  unchanged: bool, stopped: str | None = None, stopped_after: str | None = None,
                  result: str | None = None, not_done: list[tuple[str, str]] = ()) -> dict:
    return {"command": "look", "logicctl": __version__, "path": str(path), "name": path.stem,
            "chords": views.chord_count(looked.chords), "key": looked.key, "tempo": looked.tempo,
            "locators": looked.locators, "mastering_assistant": looked.mastering_assistant,
            "note_pad": looked.note_pad or None, "volumes": looked.volumes, "not_read": missing,
            "still_open": still_open, "bundle_unchanged": unchanged, "stopped": stopped or stopped_after,
            "result": result, "left": list(looked.notes), "unclosed_windows": list(looked.unclosed),
            "not_done": [{"what": what, "why": why} for what, why in not_done]}


def cmd_look(args) -> int:
    path = Path(args.project).resolve()
    if path.suffix != ".logicx" or not path.is_dir():
        return _emit(["RESULT %s: %s" % (args.project, NOT_A_PROJECT)],
                     {"error": NOT_A_PROJECT}, args.json, EXIT_NOTHING)
    try:
        found = read_project(path)
    except Exception as e:                      # noqa: BLE001 - nothing to recover: say what was found
        detail = _why(e)
        return _emit(["RESULT %s: %s (%s)" % (path.stem, UNREADABLE, detail)],
                     {"error": UNREADABLE, "detail": detail}, args.json, EXIT_NOTHING)
    state = session.status()
    reasons = session.refusals(state)
    if reasons:
        return _emit(["RESULT %s: refused, nothing was opened (%s)" % (path.stem, "; ".join(reasons))],
                     {"name": path.stem, "refused": reasons}, args.json, EXIT_NOTHING)
    try:                                        # asked before anything is touched
        before_state, unsaid = session.asked_state(path)
    except Exception as e:                      # noqa: BLE001 - refused below: nothing is touched
        before_state, unsaid = "unknown", _why(e)
    if unsaid or before_state == "unknown":     # not "closed": the tool could close a project of the user's
        reason = "Logic does not say whether it has this project open" + (": %s" % unsaid if unsaid else "")
    elif before_state == "changed":
        reason = "Logic has %s open with unsaved changes" % path
    else:
        reason = None
    if reason:
        return _emit(["RESULT %s: refused, nothing was opened (%s)" % (path.stem, reason)],
                     {"name": path.stem, "refused": [reason]}, args.json, EXIT_NOTHING)
    was_open = before_state == "open"

    name = path.stem
    print(_look_head(name, launching=not state.running),          # S9: said before Logic is touched
          file=sys.stderr if args.json else sys.stdout, flush=True)
    _touching_from_here()
    names = session.document_names(state.documents)   # the projects open before the run, as the check before it names them
    return _look(args, path, name, found, names, was_open)


def _look_head(name: str, launching: bool) -> str:
    """The first line of `look` (S9): the project, and how long Logic is taken over."""
    if launching:
        return ("Logic: opening %s (Logic is not running: it is launched, and is taken over for a minute or two)"
                % name)
    return "Logic: opening %s (Logic is taken over for about half a minute)" % name


def _look(args, path: Path, name: str, found: Project, names: list[str], was_open: bool) -> int:
    """`look` in Logic: open, read, close. Whatever fails on the way is named in the lines, so
    that the run ends with them and a code (main() is the last line of defence for the rest).
    `was_open`: whether Logic had the project open before the run (`session.asked_state`)."""
    before = front = logic = None
    closed, others, failure, close_failed = False, [], None, None
    looked, missing = views.Looked(), []
    stopped = stopped_after = None
    not_done: list[tuple[str, str]] = []            # (what could not be done once the readings were over, why)
    try:                                                   # the calls made before the project is opened
        before = session.bundle_digest(path)
        front = session.frontmost()
        logic = session.connect()
        others = session.others_open(logic, path)
    except Exception as e:                                 # noqa: BLE001 - said in the RESULT line
        failure = _why(e)
    else:
        try:
            name = session.open_project(logic, path)
            looked, missing, stopped = views.look(logic, name, [track.name for track in found.tracks],
                                                  names=names, assistant=_has_assistant(found))
        except Exception as e:                             # noqa: BLE001 - said in the RESULT line
            failure = _why(e)
        finally:
            try:
                if not was_open:
                    closed = bool(session.close_without_saving(logic, path))
            except Exception as e:                         # noqa: BLE001 - recorded, not raised: the lines print
                close_failed = _why(e)
            stopped_after = views.stopped_by(logic, [*names, name], looked.unclosed)   # S3, once closed
            try:
                session.reopen(others)
            except Exception as e:                         # noqa: BLE001 - said in the lines: the readings are kept
                not_done.append(("the projects that were open before were not opened again", _why(e)))
            try:
                session.put_back(front)
            except Exception as e:                         # noqa: BLE001 - said in the lines: the readings are kept
                not_done.append(("%s was not put back in front" % (front or "the app in front"), _why(e)))
    after, unsaid, unchanged, not_compared = "unknown", None, None, None
    try:
        after, unsaid = session.asked_state(path)          # Logic is asked again what it has open
    except Exception as e:                                 # noqa: BLE001 - said in the lines: the readings are kept
        after, unsaid = "unknown", _why(e)
    if before is not None:
        try:
            unchanged = session.bundle_digest(path) == before
        except Exception as e:                             # noqa: BLE001 - said: the bundle was not compared
            not_compared = _why(e)
    left, state, speaks_of_bundle = _ending(was_open, after, unchanged, closed=closed, close_failed=close_failed,
                                            unsaid=unsaid, not_compared=not_compared)
    # Logic does not say (`unknown`): neither open nor closed, in the object as in the lines
    still_open = None if after == "unknown" else after in ("open", "changed")
    if failure:
        lines = [left if speaks_of_bundle else left + _bundle_note(unchanged, not_compared)]
        if stopped_after:                                 # S3: the window is named, nothing was read or not
            lines.append("stopped: %s" % stopped_after)
        lines += ["not done: %s (%s)" % (what, why) for what, why in not_done]
        lines.append("RESULT %s: nothing was read (%s)%s" % (
            name, failure, "; stopped, %s" % stopped_after if stopped_after else ""))
        return _emit(lines,
                     {"name": name, "error": "nothing was read", "detail": failure, "stopped": stopped_after,
                      "still_open": still_open, "bundle_unchanged": unchanged,
                      "not_done": [{"what": what, "why": why} for what, why in not_done]}, args.json, EXIT_NOTHING)
    made = bool(looked.made)
    lines = render_look(name, looked, missing, ending=(left, state), made=made, stopped=stopped,
                        stopped_after=stopped_after, not_done=not_done, note_pad=args.note_pad)
    code = (EXIT_NOTHING if not made else                  # no reading was made: the tool did nothing
            EXIT_PARTLY if missing or stopped or stopped_after or not_done or looked.notes
            or unchanged is not True
            or state != (AS_IT_WAS if was_open else "nothing is open") else EXIT_OK)
    return _emit(lines,
                 _look_payload(path, looked, missing, still_open, unchanged, stopped, stopped_after, state,
                               not_done),
                 args.json, code)


# ---- the entry point ----

def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="logicctl",
                                 description="Look at, mix, finish and bounce Logic Pro projects.")
    ap.add_argument("--version", action="version", version="logicctl " + __version__)
    sub = ap.add_subparsers(dest="command", required=True)
    one = sub.add_parser("status", help="is Logic running, and what has it open")
    one.add_argument("--json", action="store_true", help="one JSON object instead of lines")
    one.set_defaults(func=cmd_status)
    one = sub.add_parser("show", help="what a project holds, read from the file (no Logic)")
    one.add_argument("project", help="the .logicx folder")
    one.add_argument("--regions", action="store_true", help="list every audio region")
    one.add_argument("--markers", action="store_true", help="list every marker")
    one.add_argument("--note-pad", action="store_true", help="print the note pad in full")
    one.add_argument("--check-plugins", action="store_true",
                     help="also name the plug-ins this Mac does not list (reads the system's Audio Unit "
                          "list with auval -l)")
    one.add_argument("--json", action="store_true", help="one JSON object with everything")
    one.set_defaults(func=cmd_show)
    one = sub.add_parser("look", help="what Logic shows for a project: opens it in Logic, closes it")
    one.add_argument("project", help="the .logicx folder")
    one.add_argument("--note-pad", action="store_true", help="print the note pad in full")
    one.add_argument("--json", action="store_true", help="one JSON object instead of lines")
    one.set_defaults(func=cmd_look, opens_logic=True)      # a run of it may leave a project open
    return ap


NOT_DONE = "not done"


def _died(args, why: str, code: int) -> int:
    """The last line of defence, for a run that died before its own last line: one line, as every
    run ends with one (2.3). Not "nothing was done": readings may have been made. What is still
    open in Logic is said as far as the tool knows (S7): the project may be open when the run had
    begun to touch Logic; nothing was opened when a `look` had not begun; and nothing is said for
    a command that opens no project (`still_open` is null). With `--json`: one object, and nothing
    else on stdout. `why`: the error as the lines name it."""
    project = getattr(args, "project", None)
    name = Path(project).stem if project else args.command
    if _touching:
        still_open, left = True, "; " + MAY_BE_OPEN
    elif getattr(args, "opens_logic", False):
        still_open, left = False, "; " + NOTHING_OPENED
    else:
        still_open, left = None, ""
    said = "%s: %s (%s)%s" % (name, NOT_DONE, why, left)
    return _emit(["RESULT " + said],
                 {"command": args.command, "error": NOT_DONE, "detail": why, "still_open": still_open,
                  "result": said}, args.json, code)


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        return _died(args, "stopped by Ctrl-C", 130)
    except Exception as e:                     # noqa: BLE001 - the last line of defence: a run ends with RESULT
        return _died(args, _why(e), EXIT_NOTHING)


if __name__ == "__main__":
    sys.exit(main())
