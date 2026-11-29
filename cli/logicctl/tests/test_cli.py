"""The commands, on hand-made data and on a real project read from disk. No Logic is opened:
the one test of `look` that runs here stands in for Logic."""
import datetime
import json
from pathlib import Path

from logicctl import cli, session, views
from logicctl.notepad import NotePad
from logicctl.project import Plugin, Project, Region, Track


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
    lines = cli.render_status(session.Status(running=False))
    assert lines == ["Logic: not running", "screen: unlocked", "RESULT Logic is not running"]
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


def stand_in_for_logic(monkeypatch, was_open, missing=(), stopped=None, stranger=None):
    """Logic, replaced: every call into it is recorded in the list that comes back. `stopped`: why
    the reading stops; `stranger`: what the check after the close answers (None: no window)."""
    calls = []
    monkeypatch.setattr(session, "status", lambda: session.Status(running=True, accessibility=True))
    monkeypatch.setattr(session, "bundle_digest", lambda path: "same")
    monkeypatch.setattr(session, "frontmost", lambda: "Terminal")
    monkeypatch.setattr(session, "connect", lambda: object())
    monkeypatch.setattr(session, "open_state", lambda path: "open" if was_open else "closed")
    monkeypatch.setattr(session, "others_open", lambda logic, path: ["/other.logicx"])
    monkeypatch.setattr(session, "close_without_saving", lambda logic, path: calls.append("closed"))
    monkeypatch.setattr(session, "reopen", lambda paths: calls.append(("reopened", paths)))
    monkeypatch.setattr(session, "put_back", lambda app: calls.append(("front", app)))
    monkeypatch.setattr(session, "open_project", lambda logic, path: path.stem)
    monkeypatch.setattr(views, "stopped_by", lambda logic, name: stranger)

    def look(logic, name, labels):
        return views.Looked(["C major"], "C major", 100.0, "cycle off", "off", None, {"Bass": -10.0}), \
            list(missing), stopped

    monkeypatch.setattr(views, "look", look)
    return calls


def test_look_closes_what_it_opened(real_project, monkeypatch, capsys):
    calls = stand_in_for_logic(monkeypatch, was_open=False)
    assert cli.main(["look", str(real_project)]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "Logic: opening %s (Logic is taken over for about half a minute)" % real_project.stem,
        "chords: 1 on the chord track, key C major", "tempo: 100.0 bpm at bar 1", "locators: cycle off",
        "mastering assistant: off", "note pad: none", "volumes as Logic shows them: Bass -10.0 dB",
        "closed without saving; the bundle is unchanged",
        "RESULT %s: read in Logic; nothing is open" % real_project.stem]
    assert calls == ["closed", ("reopened", ["/other.logicx"]), ("front", "Terminal")]


def test_look_leaves_open_what_was_open(monkeypatch, capsys, tmp_path):
    """Review focus 4: a project that was open without changes stays open, and it is said."""
    calls = stand_in_for_logic(monkeypatch, was_open=True)
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 0
    assert "left open: it was open before" in capsys.readouterr().out.splitlines()
    assert calls == [("reopened", ["/other.logicx"]), ("front", "Terminal")]


def test_look_says_what_it_could_not_read_and_exits_one(real_project, monkeypatch, capsys):
    stand_in_for_logic(monkeypatch, was_open=False,
                       missing=["the tempo not read (gave up waiting)", "the Mastering Assistant not read (gone)"])
    assert cli.main(["look", str(real_project)]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert lines[2] == "tempo: not read (gave up waiting)"
    assert lines[4] == "mastering assistant: not read (gone)"
    assert lines[-1] == "RESULT %s: read in Logic; nothing is open; not read: tempo, Mastering Assistant" % real_project.stem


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
    assert calls == ["closed", ("reopened", ["/other.logicx"]), ("front", "Terminal")]


def test_look_stopped_before_any_reading_was_made_exits_two(monkeypatch, capsys, tmp_path):
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    calls = stand_in_for_logic(monkeypatch, was_open=False, missing=not_read(AT_WINDOW, EVERY_READING),
                               stopped=AT_WINDOW)
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 2
    lines = capsys.readouterr().out.splitlines()
    assert lines[-1] == ("RESULT Song: stopped, %s; nothing is open; not read: chords and key, tempo, locators, "
                         "Mastering Assistant, note pad, volumes" % AT_WINDOW)
    assert calls == ["closed", ("reopened", ["/other.logicx"]), ("front", "Terminal")]


def test_look_stopped_in_a_project_that_was_open_leaves_it_open(monkeypatch, capsys, tmp_path):
    (tmp_path / "Song.logicx").mkdir()
    monkeypatch.setattr(cli, "read_project", lambda path: a_project())
    calls = stand_in_for_logic(monkeypatch, was_open=True, missing=not_read(AT_WINDOW), stopped=AT_WINDOW)
    assert cli.main(["look", str(tmp_path / "Song.logicx")]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert "left open: it was open before" in lines
    assert lines[-1] == ("RESULT Song: stopped, %s; it is still open, as it was; not read: tempo, locators, "
                         "Mastering Assistant, note pad, volumes" % AT_WINDOW)
    assert calls == [("reopened", ["/other.logicx"]), ("front", "Terminal")]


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
    assert calls == ["closed", ("reopened", ["/other.logicx"]), ("front", "Terminal")]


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
    assert calls == ["closed", ("reopened", ["/other.logicx"]), ("front", "Terminal")]
