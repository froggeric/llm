"""The commands, on hand-made data and on a real project read from disk. No Logic is opened:
the one test of `look` that runs here stands in for Logic."""
import datetime
import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from logicctl import cli, project as project_module, session, views
from logicctl.notepad import NotePad
from logicctl.project import Plugin, Project, Region, Track

REAL_LOOK, REAL_STOPPED_BY = views.look, views.stopped_by     # before any test replaces them
REAL_CLOSE = session.close_without_saving


def a_project() -> Project:
    return Project(
        path=Path("/x/Song.logicx"), logic_version="Logic Pro 13.0 (7801)", sample_rate=48000,
        saved=datetime.datetime(2026, 11, 28, 21, 7), tempo=120.0225, tempo_events=40,
        time_signature="4/4", key="F minor",
        tracks=[Track("Full track", "Audio 1", -12.0, 64, True, False, "Output 1-2", ()),
                Track("Arpeggiator", "Audio 2", -12.0, 50, False, False, "Output 1-2",
                      (Plugin("Channel EQ", True), Plugin("WsFy/Tk25", False, "Synth Lead")))],
        others=["Keys"],
        stereo_out=Track("Stereo Out", "Output 1-2", 0.0, 64, False, False, None,
                         (Plugin("Mastering Assistant", True),)),
        regions={"Full track": [Region("Song [FINAL]", "Full track", 1.2716, 198.0, "Song [FINAL].wav")]},
        markers=[], note_pad=NotePad("oktodrop mixing recipe\n\nDrums\t-16 dB\n"),
        missing_files=["Old.wav"], third_party_slots=1)


def test_show_lines():
    lines = cli.render_project(a_project())
    assert lines == [
        "Song.logicx — Logic Pro 13.0 (7801), saved 2026-11-28 21:07, 48 kHz",
        "audio tracks (2):",
        "  Full track       Audio 1       -12.0 dB  pan C  muted  1 region, bar 1.27, 198.0 s",
        "  Arpeggiator      Audio 2       -12.0 dB  pan L14  no regions   "
        "Channel EQ, WsFy/Tk25 (side chain: Synth Lead)",
        "stereo out: 0.0 dB, Mastering Assistant",
        "not handled: 1 track (Keys)",
        "tempo: 120.0 bpm at bar 1, 40 tempo events; 4/4; key F minor",
        "markers: 0",
        "note pad: 2 lines, first 'oktodrop mixing recipe'",
        "warnings: 1 audio file missing (Old.wav); 1 third-party plug-in slot, listed by code "
        "(--check-plugins names the ones this Mac does not list)",
        "RESULT Song: 2 audio tracks, 1 track not handled, 2 warnings",
    ]


def test_show_without_a_note_pad_and_with_flags():
    project = a_project()
    object.__setattr__(project, "note_pad", None)
    lines = cli.render_project(project, ["WsFy/Tk25"], regions=True, note_pad=True)
    assert "note pad: none" in lines
    assert "  %-15s  bar 1.27  198.0 s  Song [FINAL]  Song [FINAL].wav" % "Full track" in lines
    assert lines[-2] == ("warnings: 1 audio file missing (Old.wav); 1 third-party plug-in slot, listed by code "
                         "(--check-plugins names the ones this Mac does not list); "
                         "1 plug-in this Mac does not list (WsFy/Tk25); that list can be incomplete")


def test_show_json_holds_everything():
    payload = cli.project_payload(a_project(), None)
    text = json.dumps(payload)                       # it must be one JSON object
    back = json.loads(text)
    assert back["name"] == "Song" and back["path"] == "/x/Song.logicx"
    assert [track["name"] for track in back["tracks"]] == ["Full track", "Arpeggiator"]
    assert back["tracks"][1]["plugins"][1] == {"name": "WsFy/Tk25", "native": False, "side_chain": "Synth Lead"}
    assert back["tracks"][0]["regions"][0]["seconds"] == 198.0
    assert back["stereo_out"]["plugins"] == [{"name": "Mastering Assistant", "native": True, "side_chain": None}]
    assert back["note_pad"] == "oktodrop mixing recipe\n\nDrums\t-16 dB\n" and back["missing_plugins"] is None


def test_status_lines():
    """Accessibility is read without Logic (AXIsProcessTrusted), so it is said whether or not
    Logic runs; `status` exits 0 as before when Logic is not running."""
    assert cli.render_status(session.Status(running=False, accessibility=True)) == [
        "Logic: not running", "screen: unlocked", "accessibility: allowed", "RESULT Logic is not running"]
    assert cli.render_status(session.Status(running=False))[2] == "accessibility: not allowed"
    lines = cli.render_status(session.Status(
        running=True, documents=[("/a/b.logicx", False), ("", True)], accessibility=True))
    assert lines == ["Logic: running", "open: /a/b.logicx — unchanged",
                     "open: a project never saved — unsaved changes", "question on screen: none",
                     "screen: unlocked", "accessibility: allowed",
                     "RESULT Logic running, 2 projects open, 1 with unsaved changes"]


def test_status_exit_code(monkeypatch, capsys):
    monkeypatch.setattr(session, "status", lambda: session.Status(running=False))
    assert cli.main(["status"]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == "RESULT Logic is not running"
    monkeypatch.setattr(session, "status", lambda: session.Status(running=True, error="no answer"))
    assert cli.main(["status", "--json"]) == 2
    assert json.loads(capsys.readouterr().out)["error"] == "no answer"


def test_show_a_real_project(real_project, capsys):
    assert cli.main(["show", str(real_project)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("%s — Logic Pro" % real_project.name)
    assert lines[-1] == "RESULT %s: %d audio tracks" % (real_project.stem, lines[1] and int(lines[1][14:-2])) \
        or lines[-1].startswith("RESULT %s: " % real_project.stem)
    assert cli.main(["show", str(real_project), "--json", "--regions", "--markers", "--note-pad"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["name"] == real_project.stem and payload["tracks"] and payload["command"] == "show"


def test_show_what_is_no_project_and_what_cannot_be_read(real_project, project_copy, capsys):
    assert cli.main(["show", "/no/such/folder.logicx"]) == 2
    assert capsys.readouterr().out.endswith("not a Logic project folder\n")
    (project_copy / "Alternatives/000/ProjectData").write_bytes(b"garbage" * 100)
    assert cli.main(["show", str(project_copy)]) == 2
    assert "cannot be read (" in capsys.readouterr().out
    assert cli.main(["show", str(real_project / "..")]) == 2


def test_look_refuses_before_touching_logic(real_project, monkeypatch, capsys):
    """Review focus 5: a question on screen, or unsaved work: nothing is opened."""
    monkeypatch.setattr(session, "status", lambda: session.Status(
        running=True, accessibility=True, question="Logic Pro: Save?"))
    monkeypatch.setattr(session, "connect", lambda: (_ for _ in ()).throw(AssertionError("Logic was touched")))
    assert cli.main(["look", str(real_project)]) == 2
    out = capsys.readouterr().out
    assert out == ("RESULT %s: refused, nothing was opened (Logic has a window of its own on screen "
                   "(Logic Pro: Save?))\n" % real_project.stem)


def nothing_of_the_system(monkeypatch, trusted):
    """The calls into the system that `look` makes before the project is opened, replaced: the
    screen is unlocked, Logic is not running, and this app is allowed accessibility or not. Nothing
    is launched and nothing is asked: `connect` fails the test if it is called."""
    monkeypatch.setattr(session.ax, "screen_locked", lambda: False)
    monkeypatch.setattr(session.ax, "pid_of", lambda name: None)
    monkeypatch.setattr(session.ax, "_is_trusted", lambda: trusted)
    monkeypatch.setattr(session, "bundle_digest", lambda path: "same")
    monkeypatch.setattr(session, "frontmost", lambda: "Terminal")
    monkeypatch.setattr(session, "connect", lambda: (_ for _ in ()).throw(AssertionError("Logic was launched")))


def test_look_refuses_before_launching_logic_when_accessibility_is_not_allowed(real_project, monkeypatch, capsys):
    """Logic is not running and this app is not allowed accessibility: refused before the first
    line, and Logic is not launched. `status()` and `refusals()` are the real ones."""
    nothing_of_the_system(monkeypatch, trusted=False)
    assert cli.main(["look", str(real_project)]) == 2
    assert capsys.readouterr().out == ("RESULT %s: refused, nothing was opened (macOS does not let this app "
                                       "use accessibility)\n" % real_project.stem)


def test_status_when_logic_is_not_running_prints_accessibility_and_exits_zero(monkeypatch, capsys):
    """So a missing permission is seen before anything launches Logic: `status` is the check."""
    nothing_of_the_system(monkeypatch, trusted=False)
    assert cli.main(["status"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "Logic: not running", "screen: unlocked", "accessibility: not allowed", "RESULT Logic is not running"]
    nothing_of_the_system(monkeypatch, trusted=True)
    assert cli.main(["status", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["accessibility"] is True


DEAF = ("Logic is running but does not answer the accessibility API "
        "(accessibility error -25204 on AXWindows)")


def test_status_when_logic_does_not_answer_says_which_lines_were_not_read():
    """The lines that could not be read say so, with the reason: "none" and "not allowed" were
    printed there, and neither had been read. 4.1's RESULT line, exit 2."""
    deaf = session.Status(running=True, error=DEAF, accessibility=True, question_not_read=DEAF)
    assert cli.render_status(deaf) == ["Logic: running", "question on screen: not read (%s)" % DEAF,
                                       "screen: unlocked", "accessibility: allowed",
                                       "RESULT cannot tell what Logic has open: %s" % DEAF]
    payload = cli._status_payload(deaf)
    assert (payload["question"], payload["question_not_read"], payload["result"]) == (
        None, DEAF, "cannot tell what Logic has open: %s" % DEAF)


def test_a_status_whose_applescript_hangs_ends_in_its_own_result_line(monkeypatch, capsys):
    """Logic runs and a hung AppleScript is a Logic that does not answer: 4.1's RESULT line, exit
    2. It escaped as a LogicError, to main()'s last line of defence."""
    monkeypatch.setattr(session.ax, "screen_locked", lambda: False)
    monkeypatch.setattr(session.ax, "pid_of", lambda name: 4242)
    monkeypatch.setattr(session.ax, "_is_trusted", lambda: True)
    monkeypatch.setattr(session.ax, "Logic", lambda wait=0.0: SimpleNamespace(windows=lambda: []))
    monkeypatch.setattr(session.ax, "apple", lambda script, seconds=None: (_ for _ in ()).throw(
        session.ax.LogicError("Logic did not answer AppleScript in time")))
    assert cli.main(["status"]) == 2
    assert capsys.readouterr().out.splitlines()[-1] == (
        "RESULT cannot tell what Logic has open: Logic did not answer AppleScript in time")


def stand_in_for_logic(monkeypatch, was_open, missing=(), stopped=None, stranger=None, after=None, seen=None,
                       documents=(), notes=()):
    """Logic, replaced: every call into it is recorded in the list that comes back. `stopped`: why
    the reading stops; `stranger`: what the check after the close answers (None: no window);
    `after`: what Logic answers of the project once the run is over (by default: as it was);
    `seen`: gets what the reading is told about the Mastering Assistant; `documents`: what Logic
    says it has open before the run, as (path, changed)."""
    calls = []
    monkeypatch.setattr(session, "status",
                        lambda: session.Status(running=True, accessibility=True, documents=list(documents)))
    monkeypatch.setattr(session, "bundle_digest", lambda path: "same")
    monkeypatch.setattr(session, "frontmost", lambda: "Terminal")
    monkeypatch.setattr(session, "connect", lambda: object())
    monkeypatch.setattr(session, "open_state", lambda path: "open" if was_open else "closed")
    monkeypatch.setattr(session, "others_open", lambda logic, path: ["/other.logicx"])
    monkeypatch.setattr(session, "close_without_saving", lambda logic, path: calls.append("closed") or True)
    monkeypatch.setattr(session, "reopen", lambda paths: calls.append(("reopened", paths)))
    monkeypatch.setattr(session, "put_back", lambda app: calls.append(("front", app)))
    monkeypatch.setattr(session, "open_project", lambda logic, path: path.stem)
    monkeypatch.setattr(session, "document_state",
                        lambda path: calls.append(("asked again", path)) or after or ("open" if was_open else "closed"))
    asked = []

    def asked_state(asked_path):
        """What Logic says of the project: before the run as the test says it was; after the close
        as `after` says (by default: as it was)."""
        if asked:                                           # not the first ask: the one after the close
            calls.append(("asked again", asked_path))
            return (after or ("open" if was_open else "closed")), None
        asked.append(asked_path)
        return ("open" if was_open else "closed"), None

    monkeypatch.setattr(session, "asked_state", asked_state, raising=False)
    monkeypatch.setattr(views, "stopped_by", lambda logic, names, own=(): stranger)

    def look(logic, name, labels, names=(), assistant=True):
        if seen is not None:
            seen.append(assistant)
        told = "off" if assistant else "none in this project"          # as the real reading says it
        failed = {one[4:].split(" not read")[0] for one in missing}
        looked = views.Looked(["C major"], "C major", 100.0, "cycle off", told, None, {"Bass": -10.0})
        looked.made = [what for what in EVERY_READING if what not in failed
                       and not (what == "Mastering Assistant" and not assistant)]
        looked.notes = list(notes)                           # what the reading had to leave, as the real one says it
        return looked, list(missing), stopped

    monkeypatch.setattr(views, "look", look)
    return calls


AS_IT_WAS = "it is still open, as it was"
CHANGED = "it is still open, but Logic counts it as changed; nothing was saved"
MAY_BE_OPEN = "it may still be open in Logic (close it with \"Don't Save\")"


def test_look_closes_what_it_opened(real_project, monkeypatch, capsys):
    calls = stand_in_for_logic(monkeypatch, was_open=False)
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())     # the lines are hand-made: the
    assert cli.main(["look", str(real_project)]) == 0                      # project on disk lends its name
    assert capsys.readouterr().out.splitlines() == [
        "Logic: opening %s (Logic is taken over for about half a minute)" % real_project.stem,
        "chords: 1 on the chord track, key C major", "tempo: 100.0 bpm at bar 1", "locators: cycle off",
        "mastering assistant: off", "note pad: none", "volumes as Logic shows them: Bass -10.0 dB",
        "closed without saving; the bundle is unchanged",
        "RESULT %s: read in Logic; nothing is open" % real_project.stem]
    assert calls == ["closed", ("reopened", ["/other.logicx"]), ("front", "Terminal"),
                     ("asked again", real_project.resolve())]


def test_look_leaves_open_what_was_open(monkeypatch, capsys, tmp_path):
    """Review focus 4: a project that was open without changes stays open, and it is said."""
    calls = stand_in_for_logic(monkeypatch, was_open=True)
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 0
    assert "left open: it was open before" in capsys.readouterr().out.splitlines()
    assert calls == [("reopened", ["/other.logicx"]), ("front", "Terminal"),
                     ("asked again", (tmp_path / "Song.logicx").resolve())]


# ---- what is left in a project that was open before (S4) ----


def a_project_with_the_assistant(assistant):
    project = a_project()
    project.stereo_out = replace(project.stereo_out, plugins=(Plugin("Mastering Assistant", True),) if assistant else ())
    return project


def test_look_says_as_it_was_only_while_logic_still_counts_the_project_unchanged(monkeypatch, capsys, tmp_path):
    """Logic is asked again once the run is over. Open, but counted as changed: said so in the
    line before and in the RESULT line, and exit 1."""
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project_with_the_assistant(True))
    calls = stand_in_for_logic(monkeypatch, was_open=True, after="changed")
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert lines[-2:] == [CHANGED, "RESULT Song: read in Logic; %s" % CHANGED]
    assert AS_IT_WAS not in lines[-1] and "left open: it was open before" not in lines
    assert calls[-1] == ("asked again", (tmp_path / "Song.logicx").resolve())


def test_look_says_so_when_the_project_it_closed_is_still_open(monkeypatch, capsys, tmp_path):
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    stand_in_for_logic(monkeypatch, was_open=False, after="open")
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert lines[-2:] == [MAY_BE_OPEN + "; the bundle is unchanged", "RESULT Song: read in Logic; %s" % MAY_BE_OPEN]
    assert AS_IT_WAS not in lines[-1] and "nothing is open" not in lines[-1]


def test_look_says_none_in_this_project_and_opens_no_mastering_assistant_menu(monkeypatch, capsys, tmp_path):
    """The project's file shows no Mastering Assistant on the Stereo Out: the menu that shows it
    would switch it on, so it is not opened, and that is no missing reading."""
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project_with_the_assistant(False))
    seen = []
    stand_in_for_logic(monkeypatch, was_open=True, seen=seen)
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "mastering assistant: none in this project" in lines
    assert lines[-1] == "RESULT Song: read in Logic; %s" % AS_IT_WAS
    assert seen == [False]


def test_look_reads_the_mastering_assistant_that_the_project_has(monkeypatch, capsys, tmp_path):
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project_with_the_assistant(True))
    seen = []
    stand_in_for_logic(monkeypatch, was_open=False, seen=seen)
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 0
    assert "mastering assistant: off" in capsys.readouterr().out.splitlines()
    assert seen == [True]


def test_look_says_what_it_could_not_read_and_exits_one(real_project, monkeypatch, capsys):
    stand_in_for_logic(monkeypatch, was_open=False,
                       missing=["the tempo not read (gave up waiting)", "the Mastering Assistant not read (gone)"])
    assert cli.main(["look", str(real_project)]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert lines[2] == "tempo: not read (gave up waiting)"
    assert lines[4] == "mastering assistant: not read (gone)"
    assert lines[-1] == "RESULT %s: read in Logic; nothing is open; not read: tempo, Mastering Assistant" % real_project.stem


def test_look_on_a_logic_that_shows_nothing_says_so_of_every_reading(monkeypatch, capsys, tmp_path):
    """Review probe 3, through the command, with the readings and the window check as they are: a
    Logic with no window. Readings answered ("chords: none", "locators: cycle off") and counted as
    made. Each now says that it is not read and why, and the RESULT line says that nothing was
    read (exit 2)."""
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    stand_in_for_logic(monkeypatch, was_open=False)         # opened, closed and asked: stand-ins
    monkeypatch.setattr(views, "look", REAL_LOOK)
    monkeypatch.setattr(views, "stopped_by", REAL_STOPPED_BY)
    pressed = []
    monkeypatch.setattr(session, "connect", lambda: SimpleNamespace(
        windows=lambda: [], click_menu=lambda path, window: pressed.append(path)))
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 2
    assert pressed == []                                   # the three that press a menu pressed none
    no_window = "not read (LogicError: the project's window is not in Logic's list: nothing was pressed)"
    assert capsys.readouterr().out.splitlines() == [
        HEAD,
        "chords: not read (LogicError: the Chord track is not shown)",
        "tempo: not read (LogicError: the tempo is not shown)",
        "locators: not read (LogicError: the cycle area is not shown)",
        "mastering assistant: " + no_window, "note pad: " + no_window,
        "volumes as Logic shows them: " + no_window,
        "closed without saving; the bundle is unchanged",
        "RESULT Song: nothing was read; nothing is open; not read: chords and key, tempo, locators, "
        "Mastering Assistant, note pad, volumes"]


def test_look_in_json(monkeypatch, capsys, tmp_path):
    stand_in_for_logic(monkeypatch, was_open=False)
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    assert cli.main(["look", str(tmp_path / "Song.logicx"), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["chords"] == 1 and payload["volumes"] == {"Bass": -10.0} and payload["bundle_unchanged"] is True


# ---- look: rule S3 while the tool works ----

AT_WINDOW = "a window the tool did not open is on screen (Bounce “Song”: Bouncing)"
EVERY_READING = ("chords and key", "tempo", "locators", "Mastering Assistant", "note pad", "volumes")


def not_read(stopped, readings=EVERY_READING[1:]):
    return ["the %s not read (stopped: %s)" % (what, stopped) for what in readings]


def test_look_stops_at_a_window_the_tool_did_not_open(monkeypatch, capsys, tmp_path):
    """S3 while the tool works, some readings made (exit 1): nothing is pressed in that window,
    the tool's own project is closed without saving as before, and the RESULT line names it."""
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    calls = stand_in_for_logic(monkeypatch, was_open=False, missing=not_read(AT_WINDOW), stopped=AT_WINDOW)
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert "chords: 1 on the chord track, key C major" in lines          # what was read is printed
    assert "tempo: not read (stopped: %s)" % AT_WINDOW in lines
    assert "stopped: %s" % AT_WINDOW in lines
    assert lines[-1] == ("RESULT Song: stopped, %s; nothing is open; not read: tempo, locators, "
                         "Mastering Assistant, note pad, volumes" % AT_WINDOW)
    assert calls == ["closed", ("reopened", ["/other.logicx"]), ("front", "Terminal"),
                     ("asked again", (tmp_path / "Song.logicx").resolve())]


def test_look_stopped_before_any_reading_was_made_exits_two(monkeypatch, capsys, tmp_path):
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    calls = stand_in_for_logic(monkeypatch, was_open=False, missing=not_read(AT_WINDOW, EVERY_READING),
                               stopped=AT_WINDOW)
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 2
    lines = capsys.readouterr().out.splitlines()
    assert lines[-1] == ("RESULT Song: stopped, %s; nothing is open; not read: chords and key, tempo, locators, "
                         "Mastering Assistant, note pad, volumes" % AT_WINDOW)
    assert calls == ["closed", ("reopened", ["/other.logicx"]), ("front", "Terminal"),
                     ("asked again", (tmp_path / "Song.logicx").resolve())]


def test_look_stopped_in_a_project_that_was_open_leaves_it_open(monkeypatch, capsys, tmp_path):
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    calls = stand_in_for_logic(monkeypatch, was_open=True, missing=not_read(AT_WINDOW), stopped=AT_WINDOW)
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert "left open: it was open before" in lines
    assert lines[-1] == ("RESULT Song: stopped, %s; it is still open, as it was; not read: tempo, locators, "
                         "Mastering Assistant, note pad, volumes" % AT_WINDOW)
    assert calls == [("reopened", ["/other.logicx"]), ("front", "Terminal"),
                     ("asked again", (tmp_path / "Song.logicx").resolve())]


def test_look_names_a_window_that_is_there_once_it_has_closed(monkeypatch, capsys, tmp_path):
    """S3 after the close: the window is named too, and what was read is still printed (exit 1)."""
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    calls = stand_in_for_logic(monkeypatch, was_open=False, stranger=AT_WINDOW)
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert "volumes as Logic shows them: Bass -10.0 dB" in lines
    assert "stopped: %s" % AT_WINDOW in lines
    assert lines[-1] == "RESULT Song: read in Logic, then stopped, %s; nothing is open" % AT_WINDOW
    assert calls == ["closed", ("reopened", ["/other.logicx"]), ("front", "Terminal"),
                     ("asked again", (tmp_path / "Song.logicx").resolve())]


def test_look_that_read_nothing_names_a_window_there_once_it_has_closed(monkeypatch, capsys, tmp_path):
    """S3 holds when nothing could be read (exit 2): the RESULT line names the window too."""
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    calls = stand_in_for_logic(monkeypatch, was_open=False, stranger=AT_WINDOW)

    def not_opened(logic, path):
        raise session.ax.LogicError("Logic did not open it")

    monkeypatch.setattr(session, "open_project", not_opened)
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 2
    lines = capsys.readouterr().out.splitlines()
    assert lines[-2:] == ["stopped: %s" % AT_WINDOW,
                          "RESULT Song: nothing was read (LogicError: Logic did not open it); stopped, %s" % AT_WINDOW]
    assert calls == ["closed", ("reopened", ["/other.logicx"]), ("front", "Terminal"),
                     ("asked again", (tmp_path / "Song.logicx").resolve())]


# ---- every run of look ends with a RESULT line, and its first line comes first (S9) ----

HEAD = "Logic: opening Song (Logic is taken over for about half a minute)"
CLOSE_FAILED = "LogicError: gave up waiting for the project to close"


def does_not_close(logic, path):
    raise session.ax.LogicError("gave up waiting for the project to close")


def test_a_close_that_fails_is_recorded_and_what_was_read_is_still_printed(monkeypatch, capsys, tmp_path):
    """Not raised: the lines say the project may still be open, and why the close failed; exit 1,
    readings were made."""
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    calls = stand_in_for_logic(monkeypatch, was_open=False, after="open")
    monkeypatch.setattr(session, "close_without_saving", does_not_close)
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert "volumes as Logic shows them: Bass -10.0 dB" in lines
    assert lines[-2:] == [MAY_BE_OPEN + "; the close failed (%s); the bundle is unchanged" % CLOSE_FAILED,
                          "RESULT Song: read in Logic; %s" % MAY_BE_OPEN]
    assert calls == [("reopened", ["/other.logicx"]), ("front", "Terminal"),
                     ("asked again", (tmp_path / "Song.logicx").resolve())]


def test_a_close_that_fails_is_said_even_when_logic_no_longer_lists_the_project(monkeypatch, capsys, tmp_path):
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    stand_in_for_logic(monkeypatch, was_open=False, after="closed")
    monkeypatch.setattr(session, "close_without_saving", does_not_close)
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 1
    assert capsys.readouterr().out.splitlines()[-2:] == [
        MAY_BE_OPEN + "; the close failed (%s); the bundle is unchanged" % CLOSE_FAILED,
        "RESULT Song: read in Logic; %s" % MAY_BE_OPEN]


def test_nothing_read_and_a_close_that_fails_exits_two(monkeypatch, capsys, tmp_path):
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    stand_in_for_logic(monkeypatch, was_open=False, after="open",
                       missing=["the %s not read (gave up waiting)" % what for what in EVERY_READING])
    monkeypatch.setattr(session, "close_without_saving", does_not_close)
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 2
    assert capsys.readouterr().out.splitlines()[-1] == (
        "RESULT Song: nothing was read; %s; not read: chords and key, tempo, locators, Mastering Assistant, "
        "note pad, volumes" % MAY_BE_OPEN)


@pytest.mark.parametrize("call, error", [
    ("bundle_digest", OSError("Permission denied")),
    ("frontmost", session.ax.LogicError("Logic did not answer AppleScript in time")),
    ("connect", session.ax.LogicError("Logic Pro is not running")),
    ("others_open", session.ax.AXError(-25204, "AXWindows"))])
def test_a_call_that_fails_before_the_project_is_opened_ends_with_a_result_line(
        monkeypatch, capsys, tmp_path, call, error):
    """The calls made before the project is opened are guarded too: exit 2, a RESULT line that
    names the failure, and Logic asked what it has open."""
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    calls = stand_in_for_logic(monkeypatch, was_open=False)

    def fails(*args):
        raise error

    monkeypatch.setattr(session, call, fails)
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 2
    compared = "; the bundle was not compared" if call == "bundle_digest" else "; the bundle is unchanged"
    assert capsys.readouterr().out.splitlines() == [
        HEAD, NOTHING_OPENED + compared,
        "RESULT Song: nothing was read (%s: %s)" % (type(error).__name__, error)]
    assert calls == [("asked again", (tmp_path / "Song.logicx").resolve())]


def test_a_failure_before_the_tool_could_open_does_not_ask_to_close_a_project_that_was_open(
        monkeypatch, capsys, tmp_path):
    """open was never called: a project Logic has open now was open before, and it stays so."""
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    stand_in_for_logic(monkeypatch, was_open=True, after="open")

    def not_allowed():
        raise session.ax.LogicError("macOS does not let this app use accessibility")

    monkeypatch.setattr(session, "connect", not_allowed)
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 2
    why = "LogicError: macOS does not let this app use accessibility"
    assert capsys.readouterr().out.splitlines() == [
        HEAD, "left open: it was open before; the bundle is unchanged", "RESULT Song: nothing was read (%s)" % why]


def test_a_damaged_project_given_to_look_exits_two_with_a_result_line(real_project, project_copy, monkeypatch,
                                                                      capsys):
    (project_copy / "Alternatives/000/ProjectData").write_bytes(b"garbage" * 100)
    monkeypatch.setattr(session, "connect", lambda: (_ for _ in ()).throw(AssertionError("Logic was touched")))
    assert cli.main(["look", str(project_copy)]) == 2
    out = capsys.readouterr().out
    assert out.startswith("RESULT a copy: cannot be read (") and out.endswith(")\n")


def test_the_first_line_is_on_screen_before_logic_is_touched(monkeypatch, capsys, tmp_path):
    """S9: the person at the screen hears of the takeover before it begins, and once."""
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    stand_in_for_logic(monkeypatch, was_open=False)
    on_screen = {}

    def frontmost():
        on_screen["then"] = capsys.readouterr().out       # what is on screen at the first call into the system
        return "Terminal"

    monkeypatch.setattr(session, "frontmost", frontmost)
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 0
    assert on_screen == {"then": HEAD + "\n"}
    assert capsys.readouterr().out.splitlines()[0] == "chords: 1 on the chord track, key C major"


def test_with_json_the_first_line_goes_to_stderr(monkeypatch, capsys, tmp_path):
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    stand_in_for_logic(monkeypatch, was_open=False)
    assert cli.main(["look", str(tmp_path / "Song.logicx"), "--json"]) == 0
    captured = capsys.readouterr()
    assert captured.err == HEAD + "\n"
    assert json.loads(captured.out)["command"] == "look"


def test_the_first_line_says_so_when_logic_has_to_be_launched(monkeypatch, capsys, tmp_path):
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    stand_in_for_logic(monkeypatch, was_open=False)
    monkeypatch.setattr(session, "status", lambda: session.Status(running=False, accessibility=True))
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 0
    assert capsys.readouterr().out.splitlines()[0] == (
        "Logic: opening Song (Logic is not running: it is launched, and is taken over for a minute or two)")


def test_a_command_that_dies_ends_with_one_line_and_exits_two(monkeypatch, capsys):
    """main() is the last line of defence: a command that dies of anything still ends with RESULT,
    and that line is the only one. `status` opens no project: nothing is said of what is open."""
    def dies(args):
        raise RuntimeError("boom")

    monkeypatch.setattr(cli, "cmd_status", dies)
    assert cli.main(["status"]) == 2
    assert capsys.readouterr().out == "RESULT status: not done (RuntimeError: boom)\n"
    assert cli.main(["status", "--json"]) == 2
    assert json.loads(capsys.readouterr().out) == {
        "command": "status", "error": "not done", "detail": "RuntimeError: boom", "still_open": None,
        "result": "status: not done (RuntimeError: boom)"}      # one object, and nothing else on stdout


# ---- main()'s last line of defence, and readings kept when a later call fails ----

CLOSE_BY_HAND = "it may still be open in Logic (close it with \"Don't Save\")"
NOT_SAID = "Logic does not say whether the project is still open"


def test_the_last_line_of_defence_is_one_line_and_names_what_may_still_be_open_however_late_a_run_dies(
        monkeypatch, capsys, tmp_path):
    """The flag that says Logic was being touched stays set until the run has printed its own
    last line. A run that dies outside its guards, here while rendering, after the readings and
    the close, ends with one line (2.3, S7): not done (readings may have been made), and the
    project may still be open. With --json it is one object on stdout, and the takeover line
    stays on stderr."""
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    stand_in_for_logic(monkeypatch, was_open=False)

    def dies(*args, **options):
        raise RuntimeError("boom")

    monkeypatch.setattr(cli, "render_look", dies)
    said = "Song: not done (RuntimeError: boom); " + CLOSE_BY_HAND
    project = str(tmp_path / "Song.logicx")
    assert cli.main(["look", project]) == 2
    assert capsys.readouterr().out.splitlines() == [HEAD, "RESULT " + said]
    assert cli.main(["look", project, "--json"]) == 2
    captured = capsys.readouterr()
    assert captured.err == HEAD + "\n"
    assert json.loads(captured.out) == {
        "command": "look", "error": "not done", "detail": "RuntimeError: boom", "still_open": True,
        "result": said}


def test_a_look_that_dies_before_it_touches_logic_says_that_nothing_was_opened(monkeypatch, capsys, tmp_path):
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    stand_in_for_logic(monkeypatch, was_open=False)

    def dies():
        raise RuntimeError("boom")

    monkeypatch.setattr(session, "status", dies)              # the first call into the system
    project = str(tmp_path / "Song.logicx")
    assert cli.main(["look", project]) == 2
    assert capsys.readouterr().out == "RESULT Song: not done (RuntimeError: boom); nothing was opened\n"
    assert cli.main(["look", project, "--json"]) == 2
    assert json.loads(capsys.readouterr().out) == {
        "command": "look", "error": "not done", "detail": "RuntimeError: boom", "still_open": False,
        "result": "Song: not done (RuntimeError: boom); nothing was opened"}


def test_what_may_still_be_open_is_not_said_once_a_run_has_said_its_own_last_line(monkeypatch, capsys, tmp_path):
    """The flag does not outlive a run: a run that printed its own last line (which says what is
    still open) takes it back, so a `look` that dies later, before it touches Logic, says that
    nothing was opened."""
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    stand_in_for_logic(monkeypatch, was_open=False)
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == "RESULT Song: read in Logic; nothing is open"

    def dies():
        raise RuntimeError("boom")

    monkeypatch.setattr(session, "status", dies)
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 2
    assert capsys.readouterr().out == "RESULT Song: not done (RuntimeError: boom); nothing was opened\n"


def test_show_that_dies_says_nothing_of_logic(monkeypatch, capsys, real_project):
    """It opens no project: the single line, and the object with `still_open` null."""
    def dies(*args, **options):
        raise RuntimeError("boom")

    monkeypatch.setattr(cli, "render_project", dies)
    said = "%s: not done (RuntimeError: boom)" % real_project.stem
    assert cli.main(["show", str(real_project)]) == 2
    assert capsys.readouterr().out == "RESULT " + said + "\n"
    assert cli.main(["show", str(real_project), "--json"]) == 2
    assert json.loads(capsys.readouterr().out) == {
        "command": "show", "error": "not done", "detail": "RuntimeError: boom", "still_open": None,
        "result": said}


STOPPED = "not done (stopped by Ctrl-C)"


def test_ctrl_c_ends_a_run_with_the_same_line_and_the_exit_stays_130(monkeypatch, capsys, tmp_path):
    """A Ctrl-C is a run that dies too: one line, with what may still be open in Logic."""
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    stand_in_for_logic(monkeypatch, was_open=False)

    def stopped(*args, **options):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "render_look", stopped)
    said = "Song: %s; %s" % (STOPPED, CLOSE_BY_HAND)
    project = str(tmp_path / "Song.logicx")
    assert cli.main(["look", project]) == 130
    assert capsys.readouterr().out.splitlines() == [HEAD, "RESULT " + said]
    assert cli.main(["look", project, "--json"]) == 130
    assert json.loads(capsys.readouterr().out) == {
        "command": "look", "error": "not done", "detail": "stopped by Ctrl-C", "still_open": True,
        "result": said}

    monkeypatch.setattr(cli, "cmd_status", stopped)
    assert cli.main(["status"]) == 130
    assert capsys.readouterr().out == "RESULT status: %s\n" % STOPPED


def test_readings_are_kept_when_logic_cannot_be_asked_afterwards_what_it_has_open(monkeypatch, capsys, tmp_path):
    """The question after the close is guarded like the calls around it: what was read is printed,
    with what Logic did not say, and the last line says so too (exit 1)."""
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    stand_in_for_logic(monkeypatch, was_open=False)
    asked = []

    def asked_state(asked_path):
        asked.append(asked_path)
        if len(asked) > 1:                                  # the question after the close
            raise session.ax.LogicError("Logic did not answer AppleScript in time")
        return "closed", None

    monkeypatch.setattr(session, "asked_state", asked_state)
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert "volumes as Logic shows them: Bass -10.0 dB" in lines
    assert lines[-2:] == [NOT_SAID + " (LogicError: Logic did not answer AppleScript in time); the bundle is unchanged",
                          "RESULT Song: read in Logic; %s" % NOT_SAID]


@pytest.mark.parametrize("call, was_not_done", [
    ("reopen", "the projects that were open before were not opened again"),
    ("put_back", "Terminal was not put back in front")])
def test_readings_are_kept_when_a_call_after_the_close_fails(monkeypatch, capsys, tmp_path, call, was_not_done):
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    stand_in_for_logic(monkeypatch, was_open=False)

    def dies(*args):
        raise RuntimeError("boom")

    monkeypatch.setattr(session, call, dies)
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert "volumes as Logic shows them: Bass -10.0 dB" in lines
    assert "not done: %s (RuntimeError: boom)" % was_not_done in lines
    assert lines[-1] == "RESULT Song: read in Logic; nothing is open; not done: %s" % was_not_done


# ---- rule S3 while the tool works: it exempts what the check before the run exempts ----

class WindowInLogic:
    def __init__(self, title, words=()):
        self.title, self.role, self.words = title, "AXWindow", list(words)

    def get(self, name, default=None):
        return self.role if name == "AXRole" else default


class WindowsInLogic:
    """Logic as the reading's window check sees it: its windows frame by frame (each ask gives the
    next frame; the last stays), and their words. A window is its title, or (title, words)."""

    def __init__(self, *frames):
        self.frames = [[window if isinstance(window, WindowInLogic) else
                        WindowInLogic(window) if isinstance(window, str) else WindowInLogic(*window)
                        for window in frame] for frame in frames]

    def windows(self):
        self.given = self.frames.pop(0) if len(self.frames) > 1 else self.frames[0]
        return list(self.given)

    def texts(self, window):
        return window.words


def stand_in_for_a_reading(monkeypatch, windows, documents, was_open):
    """look with its real reading and its real window check: only the readings themselves, and
    Logic, are stand-ins. `windows`: Logic's windows, frame by frame; `documents`: what Logic had
    open before the run. What comes back: the names of the readings taken, in order."""
    stand_in_for_logic(monkeypatch, was_open=was_open, documents=documents)
    monkeypatch.setattr(views, "look", REAL_LOOK)
    monkeypatch.setattr(views, "stopped_by", REAL_STOPPED_BY)
    monkeypatch.setattr(session, "connect", lambda: WindowsInLogic(*windows))
    taken = []

    def take(what):
        def read(logic, name, labels=None, notes=None):
            taken.append(what)
            return "read"
        return read

    keep = lambda looked, value, what: setattr(looked, "kept_" + what.replace(" ", "_"), value)   # noqa: E731
    monkeypatch.setattr(views, "READINGS", [(what, take(what), lambda looked, value, what=what: keep(looked, value, what))
                                            for what in EVERY_READING])
    return taken


@pytest.mark.parametrize("open_before", [False, True])
def test_another_project_open_before_the_run_does_not_stop_the_reading(monkeypatch, capsys, tmp_path, open_before):
    """The check before the run exempts every project that is open; so does the check while the tool
    works. With another project open, its Mixer showing, every reading is taken, whether the project
    of the run was open before or not."""
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    project = str(tmp_path / "Song.logicx")
    documents = [("/where/other.logicx", False)] + ([(project, False)] if open_before else [])
    windows = [["Song - Tracks", "other - Tracks", "other - Mixer: Tracks"]]
    taken = stand_in_for_a_reading(monkeypatch, windows, documents, was_open=open_before)
    assert cli.main(["look", project]) == 0
    assert taken == list(EVERY_READING)
    assert capsys.readouterr().out.splitlines()[-1] == (
        "RESULT Song: read in Logic; %s" % (AS_IT_WAS if open_before else "nothing is open"))


def test_a_window_of_a_project_that_was_not_open_before_stops_the_reading(monkeypatch, capsys, tmp_path):
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    project = str(tmp_path / "Song.logicx")
    before = ["Song - Tracks", "other - Tracks"]
    with_third = before + [("third - Tracks", ["A file is missing"])]
    taken = stand_in_for_a_reading(monkeypatch, [before, with_third], [("/where/other.logicx", False)], was_open=False)
    assert cli.main(["look", project]) == 1
    assert taken == ["chords and key", "tempo"]
    at = "a window the tool did not open is on screen (third - Tracks: A file is missing)"
    last = capsys.readouterr().out.splitlines()[-1]
    # the window is still there after the close, and is named again there (the double "stopped" is deferred)
    assert last.startswith("RESULT Song: stopped, %s" % at)
    assert last.endswith("; nothing is open; not read: locators, Mastering Assistant, note pad, volumes")


AT_OWN_WINDOW = "a window the tool opened could not be closed (Stereo Out: View: Mastering Assistant Stereo Out)"
NO_CLOSE_BUTTON = "the Stereo Out window has no close button: it was left open"


def test_a_window_the_tool_opened_and_could_not_close_is_named_as_the_tool_s_own_once_the_project_is_closed(
        monkeypatch, capsys, tmp_path):
    """After the close the windows are looked at again. A Mastering Assistant window the tool
    could not close is still there (the project was open before the run): it stops the run, and
    the reason names it as the tool's own, not "a window the tool did not open"."""
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    stand_in_for_logic(monkeypatch, was_open=True,
                       missing=["the note pad not read (LogicError: %s)" % NO_CLOSE_BUTTON])
    stand_in = views.look

    def look(*args, **options):
        looked, missing, stopped = stand_in(*args, **options)
        looked.unclosed = ["Stereo Out"]         # as the reading notes a window it could not close
        return looked, missing, stopped

    monkeypatch.setattr(views, "look", look)
    monkeypatch.setattr(views, "stopped_by", REAL_STOPPED_BY)
    monkeypatch.setattr(session, "connect", lambda: WindowsInLogic(
        [("Stereo Out", ["View: Mastering Assistant Stereo Out"])]))
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert "note pad: not read (LogicError: %s)" % NO_CLOSE_BUTTON in lines
    assert lines[-3:] == ["stopped: %s" % AT_OWN_WINDOW, "left open: it was open before",
                          "RESULT Song: read in Logic, then stopped, %s; it is still open, as it was; "
                          "not read: note pad" % AT_OWN_WINDOW]
    assert cli.main(["look", str(tmp_path / "Song.logicx"), "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert (payload["stopped"], payload["unclosed_windows"]) == (AT_OWN_WINDOW, ["Stereo Out"])


# ---- say only what Logic said ----

NOTHING_OPENED = "nothing was opened"
NOT_OPEN_ANYMORE = "it is no longer open: the tool closed nothing"


@pytest.mark.parametrize("open_before", [False, True])
def test_when_logic_does_not_say_after_the_close_whether_the_project_is_still_open_nothing_else_is_said(
        monkeypatch, capsys, tmp_path, open_before):
    """`unknown` after the close: the lines do not say "closed" or "nothing is open". They say that
    Logic does not say, the last line too; exit 1."""
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    stand_in_for_logic(monkeypatch, was_open=open_before, after="unknown")
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 1
    out = capsys.readouterr().out
    assert out.splitlines()[-2:] == [NOT_SAID + "; the bundle is unchanged",
                                     "RESULT Song: read in Logic; %s" % NOT_SAID]
    for not_said in ("nothing is open", "closed without saving", AS_IT_WAS, "left open"):
        assert not_said not in out


def test_when_logic_does_not_say_after_the_close_and_nothing_was_read_the_exit_is_two(monkeypatch, capsys, tmp_path):
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    stand_in_for_logic(monkeypatch, was_open=False, after="unknown",
                       missing=["the %s not read (gave up waiting)" % what for what in EVERY_READING])
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 2
    assert capsys.readouterr().out.splitlines()[-1] == (
        "RESULT Song: nothing was read; %s; not read: chords and key, tempo, locators, Mastering Assistant, "
        "note pad, volumes" % NOT_SAID)


def test_when_logic_does_not_say_before_the_run_whether_it_has_the_project_open_look_refuses(
        monkeypatch, capsys, tmp_path):
    """Nothing is touched then: Logic is not connected to, the takeover is not announced; exit 2,
    with the reason in the last line."""
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    stand_in_for_logic(monkeypatch, was_open=False)
    monkeypatch.setattr(session, "asked_state", lambda path: ("unknown", "Logic did not answer in time"), raising=False)
    monkeypatch.setattr(session, "connect", lambda: (_ for _ in ()).throw(AssertionError("Logic was touched")))
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 2
    assert capsys.readouterr().out == (
        "RESULT Song: refused, nothing was opened (Logic does not say whether it has this project open: "
        "Logic did not answer in time)\n")


def test_a_project_that_logic_counts_as_changed_before_the_run_makes_look_refuse_too(monkeypatch, capsys, tmp_path):
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    stand_in_for_logic(monkeypatch, was_open=False)
    monkeypatch.setattr(session, "asked_state", lambda path: ("changed", None), raising=False)
    monkeypatch.setattr(session, "connect", lambda: (_ for _ in ()).throw(AssertionError("Logic was touched")))
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 2
    assert capsys.readouterr().out == (
        "RESULT Song: refused, nothing was opened (Logic has %s open with unsaved changes)\n"
        % (tmp_path / "Song.logicx").resolve())


def test_nothing_read_is_said_so_and_exits_two(monkeypatch, capsys, tmp_path):
    """No reading made: "read in Logic" is not said, and the exit is 2."""
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    stand_in_for_logic(monkeypatch, was_open=False,
                       missing=["the %s not read (gave up waiting)" % what for what in EVERY_READING])
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 2
    out = capsys.readouterr().out
    assert "read in Logic" not in out
    assert out.splitlines()[-1] == (
        "RESULT Song: nothing was read; nothing is open; not read: chords and key, tempo, locators, "
        "Mastering Assistant, note pad, volumes")


def test_none_in_this_project_is_an_answer_not_a_reading(monkeypatch, capsys, tmp_path):
    """A project without the Mastering Assistant: the five other readings failing is no reading
    made: exit 2."""
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project_with_the_assistant(False))
    five = [what for what in EVERY_READING if what != "Mastering Assistant"]
    stand_in_for_logic(monkeypatch, was_open=False,
                       missing=["the %s not read (gave up waiting)" % what for what in five])
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 2
    lines = capsys.readouterr().out.splitlines()
    assert "mastering assistant: none in this project" in lines
    assert lines[-1] == ("RESULT Song: nothing was read; nothing is open; not read: chords and key, tempo, "
                         "locators, note pad, volumes")


def test_closed_without_saving_is_said_only_when_the_tool_closed_something(monkeypatch, capsys, tmp_path):
    """Nothing was opened, because the run failed before the open: said so. A project that was open
    before and that somebody else closed meanwhile: said so, and exit 1."""
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    stand_in_for_logic(monkeypatch, was_open=False)

    def not_connected():
        raise session.ax.LogicError("Logic Pro is not running")

    monkeypatch.setattr(session, "connect", not_connected)
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 2
    assert capsys.readouterr().out.splitlines()[1] == NOTHING_OPENED + "; the bundle is unchanged"

    calls = stand_in_for_logic(monkeypatch, was_open=True, after="closed")
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 1
    assert capsys.readouterr().out.splitlines()[-2:] == [NOT_OPEN_ANYMORE + "; the bundle is unchanged",
                                                         "RESULT Song: read in Logic; nothing is open"]
    assert calls == [("reopened", ["/other.logicx"]), ("front", "Terminal"),
                     ("asked again", (tmp_path / "Song.logicx").resolve())]


def test_when_open_project_fails_before_anything_was_opened_the_line_says_nothing_was_opened(
        monkeypatch, capsys, tmp_path):
    """`closed without saving` is said only when the tool closed something. It was said when
    open_project failed before anything was opened. close_without_saving runs as it is: Logic does
    not list the project, so the tool closes nothing."""
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    calls = stand_in_for_logic(monkeypatch, was_open=False)
    monkeypatch.setattr(session, "open_project", lambda logic, path: (_ for _ in ()).throw(
        session.ax.LogicError("gave up waiting for Logic to open Song")))
    monkeypatch.setattr(session, "close_without_saving", REAL_CLOSE)
    monkeypatch.setattr(session, "connect", lambda: SimpleNamespace(documents=lambda: []))
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 2
    assert capsys.readouterr().out.splitlines() == [
        HEAD, NOTHING_OPENED + "; the bundle is unchanged",
        "RESULT Song: nothing was read (LogicError: gave up waiting for Logic to open Song)"]
    assert calls == [("reopened", ["/other.logicx"]), ("front", "Terminal"),      # and nothing closed
                     ("asked again", (tmp_path / "Song.logicx").resolve())]


def test_in_json_still_open_is_null_when_logic_does_not_say(monkeypatch, capsys, tmp_path):
    """`false` there would read as "nothing is open", which the lines do not say."""
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    stand_in_for_logic(monkeypatch, was_open=False, after="unknown")
    assert cli.main(["look", str(tmp_path / "Song.logicx"), "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert (payload["still_open"], payload["result"]) == (None, NOT_SAID)


def test_the_bundle_is_said_to_be_unchanged_only_when_it_was_compared(monkeypatch, capsys, tmp_path):
    """The digest after the run fails: said not compared, with why; exit 1. (When the first one
    fails, the run has failed before anything was opened: see the cases of the call before the open.)"""
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    stand_in_for_logic(monkeypatch, was_open=False)
    answers = iter(["same", OSError("Permission denied")])

    def digest(path):
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(session, "bundle_digest", digest)
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 1
    assert capsys.readouterr().out.splitlines()[-2:] == [
        "closed without saving; the bundle was not compared (OSError: Permission denied)",
        "RESULT Song: read in Logic; nothing is open"]


# ---- the Mixer shown in the project's own window: left there, and said ----

MIXER_LEFT = "the Mixer is shown in the project's window, and was left there"


def test_look_says_that_the_mixer_was_left_shown_in_the_project_s_window_and_exits_one(monkeypatch, capsys, tmp_path):
    """A Mac that shows the Mixer inside the project's window: the tool presses nothing there. The
    volumes are read, a line says what was left, the last line says it too, and the exit is 1."""
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    stand_in_for_logic(monkeypatch, was_open=True, notes=[MIXER_LEFT])
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 1
    assert capsys.readouterr().out.splitlines()[-3:] == [
        MIXER_LEFT, "left open: it was open before", "RESULT Song: read in Logic; %s; %s" % (AS_IT_WAS, MIXER_LEFT)]


# ---- show --check-plugins: what this Mac lists, or that it cannot be said ----

def cannot_say(path):
    raise project_module.CannotSay("auval -l exited with 139")


def test_show_names_a_plug_in_this_mac_does_not_list(real_project, monkeypatch, capsys):
    monkeypatch.setattr(cli, "missing_plugins", lambda path: ["Tdrl/Td5a"])
    assert cli.main(["show", str(real_project), "--check-plugins"]) == 0
    assert "1 plug-in this Mac does not list (Tdrl/Td5a); that list can be incomplete" in capsys.readouterr().out


def test_show_says_when_it_cannot_say_and_names_no_plug_in_as_missing(real_project, monkeypatch, capsys):
    """The list of this Mac's Audio Units cannot be read: said among the warnings, exit 1 (not 2,
    "cannot be read" is for the project's data), and no plug-in named as missing."""
    monkeypatch.setattr(cli, "missing_plugins", cannot_say)
    assert cli.main(["show", str(real_project), "--check-plugins"]) == 1
    out = capsys.readouterr().out
    assert "plug-ins this Mac lists: not read (auval -l exited with 139)" in out
    assert "this Mac does not list (" not in out and "cannot be read" not in out
    assert out.splitlines()[-1].startswith("RESULT %s: " % real_project.stem)


def test_show_in_json_says_too_when_it_cannot_say(real_project, monkeypatch, capsys):
    monkeypatch.setattr(cli, "missing_plugins", cannot_say)
    assert cli.main(["show", str(real_project), "--check-plugins", "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["missing_plugins"] is None
    assert payload["plugins_list_not_read"] == "auval -l exited with 139"
