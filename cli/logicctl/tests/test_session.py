import os
import unicodedata
from types import SimpleNamespace

import pytest

"""The session's judgements, on stand-ins for Logic's windows (no Logic needed)."""
from logicctl import session


class Window:
    def __init__(self, title="", role="AXWindow", texts=()):
        self.title, self.role, self.words = title, role, list(texts)

    def get(self, name, default=None):
        return self.role if name == "AXRole" else default


class FakeLogic:
    def __init__(self, *windows):
        self._windows = windows

    def windows(self):
        return list(self._windows)

    def texts(self, window):
        return window.words


def test_a_help_tag_the_start_screen_and_the_project_window_are_no_question():
    logic = FakeLogic(Window("", "AXHelpTag"), Window("Song - Tracks"))
    assert session.question(logic, ["Song"]) is None
    assert session.question(FakeLogic(Window("", "AXHelpTag"), Window("Choose a Project")), []) is None
    assert session.question(FakeLogic(Window("Logic Pro")), []) is None


def test_a_window_of_logic_s_own_is_named_with_its_words():
    logic = FakeLogic(Window("", "AXHelpTag"), Window("Song - Tracks"),
                      Window("", "AXWindow", ["You are about to delete channel strips!"]))
    assert session.question(logic, ["Song"]) == "You are about to delete channel strips!"
    titled = FakeLogic(Window("Bounce “Song”", texts=["Bouncing"]))
    assert session.question(titled, ["Song"]) == "Bounce “Song”: Bouncing"


def test_a_project_window_when_logic_names_no_project_counts_as_a_question():
    """With a save prompt up, Logic lists no documents but still shows the project's window."""
    assert session.question(FakeLogic(Window("Song - Tracks")), []) == "Song - Tracks: no text"


def test_summary_names_what_is_open():
    assert session.summary(session.Status(running=False)) == "Logic is not running"
    two = session.Status(running=True, documents=[("/a.logicx", False), ("/b.logicx", True)])
    assert session.summary(two) == "Logic running, 2 projects open, 1 with unsaved changes"
    one = session.Status(running=True, documents=[("/a.logicx", False)])
    assert session.summary(one) == "Logic running, 1 project open, 0 with unsaved changes"
    silent = session.Status(running=True, error="macOS has not allowed control of Logic")
    assert session.summary(silent) == "cannot tell what Logic has open: macOS has not allowed control of Logic"
    asking = session.Status(running=True, question="Logic Pro: Save?")
    assert session.summary(asking) == "Logic is running with a question on screen and no project it will name"


def test_refusals():
    free = session.Status(running=True, accessibility=True, documents=[("/a.logicx", False)])
    assert session.refusals(free) == []
    busy = session.Status(running=True, accessibility=True, screen_locked=True,
                           documents=[("", True)], question="Logic Pro: Save?")
    reasons = session.refusals(busy)
    assert reasons == ["the screen is locked",
                       "Logic has a window of its own on screen (Logic Pro: Save?)",
                       "Logic has a project never saved open with unsaved changes"]
    deaf = session.Status(running=True, accessibility=True, error="does not answer")
    assert session.refusals(deaf) == ["Logic is running but does not answer (does not answer)"]
    # Accessibility is read without Logic (AXIsProcessTrusted): a look is refused before the first
    # line, not failed after Logic was launched for a run that cannot work
    assert session.refusals(session.Status(running=False)) == ["macOS does not let this app use accessibility"]
    assert session.refusals(session.Status(running=False, accessibility=True)) == []


# ---- status(): its own code, with the calls into the system replaced ----

DEAF = ("Logic is running but does not answer the accessibility API "
        "(accessibility error -25204 on AXWindows)")


def stand_in_for_the_system(monkeypatch, running, trusted=True, apple=(0, "")):
    """What status() asks of the system: the screen is unlocked, Logic runs (or not), this app is
    allowed accessibility (or not), and the AppleScript that lists Logic's documents answers
    `apple`: (exit code, output), or the exception it raises. Nothing is asked of Logic, of the
    screen or of macOS."""
    monkeypatch.setattr(session.ax, "screen_locked", lambda: False)
    monkeypatch.setattr(session.ax, "pid_of", lambda name: 4242 if running else None)
    monkeypatch.setattr(session.ax, "_is_trusted", lambda: trusted)

    def answered(script, seconds=None):
        if isinstance(apple, Exception):
            raise apple
        return apple[0], apple[1], ""

    monkeypatch.setattr(session.ax, "apple", answered)


def test_status_reads_accessibility_whether_or_not_logic_runs(monkeypatch):
    stand_in_for_the_system(monkeypatch, running=False, trusted=True)
    assert session.status() == session.Status(running=False, accessibility=True)
    stand_in_for_the_system(monkeypatch, running=False, trusted=False)
    assert session.status() == session.Status(running=False)


def test_status_of_a_logic_that_does_not_answer_says_which_line_was_not_read(monkeypatch):
    """Logic runs and does not answer the accessibility API: the question on screen was not read.
    That is said with the reason, where "none" was printed as if it had been looked at."""
    def deaf(wait=0.0):
        raise session.ax.LogicError(DEAF)

    monkeypatch.setattr(session.ax, "Logic", deaf)
    stand_in_for_the_system(monkeypatch, running=True, apple=(0, "/x/Song.logicx\tfalse\n"))
    state = session.status()
    assert (state.error, state.question, state.question_not_read, state.accessibility) == (DEAF, None, DEAF, True)


def test_a_hung_applescript_is_a_logic_that_does_not_answer_not_a_crash(monkeypatch):
    """The AppleScript that lists the documents times out: status() ends in 4.1's RESULT line
    ("cannot tell what Logic has open: <reason>"), not in main()'s last line of defence."""
    monkeypatch.setattr(session.ax, "Logic", lambda wait=0.0: FakeLogic())
    stand_in_for_the_system(monkeypatch, running=True,
                            apple=session.ax.LogicError("Logic did not answer AppleScript in time"))
    state = session.status()
    assert (state.running, state.error, state.documents) == (
        True, "Logic did not answer AppleScript in time", [])

def test_the_module_hides_no_built_in():
    """A function called `open` was almost the name here, and it hid the built-in one: bundle_digest
    then tried to open a file in Logic. The built-in must stay reachable."""
    assert "open" not in vars(session)


def test_a_path_in_another_unicode_form_is_the_same_project(tmp_path):
    """Review focus 2: macOS hands a path back in another form than it was given, a decomposed
    one for accented and Greek letters."""
    given = tmp_path / "Τα μαύρα ρούχα.logicx"
    given.mkdir()
    handed_back = unicodedata.normalize("NFD", str(given))
    assert handed_back != str(given)
    assert session.same_path(given, handed_back)
    assert not session.same_path(given, tmp_path / "other.logicx")


def test_a_path_in_another_letter_case_is_the_same_project(tmp_path):
    """The disk does not tell letter cases apart: a project Logic lists under another case than it
    was given in is the same project, and must not read as closed (the tool would open it a second
    time, read it, press menus in it). A link to the folder names it too."""
    given = tmp_path / "Song.logicx"
    given.mkdir()
    try:
        assert os.path.samefile(given, tmp_path / "song.logicx")
    except OSError:
        pytest.skip("this disk tells letter cases apart")
    assert session.same_path(given, tmp_path / "song.logicx")
    assert not session.same_path(given, tmp_path / "Other.logicx")
    link = tmp_path / "Link.logicx"
    link.symlink_to(given, target_is_directory=True)
    assert session.same_path(link, given)
    gone = tmp_path / "Gone.logicx"                 # what is not there can only be compared by name
    assert session.same_path(gone, gone) and not session.same_path(gone, tmp_path / "gone.logicx")


def test_a_window_title_in_another_unicode_form_is_the_project_s():
    logic = FakeLogic(Window(unicodedata.normalize("NFD", "Τα μαύρα ρούχα - Tracks")))
    assert session.project_window(logic, "Τα μαύρα ρούχα") is logic.windows()[0]
    assert session.project_window(FakeLogic(Window("Other - Tracks")), "Τα μαύρα ρούχα") is None
    assert session.question(logic, ["Τα μαύρα ρούχα"]) is None


class Frames(FakeLogic):
    """Logic asked for its windows again and again: each ask gives the next frame; the last stays."""

    def __init__(self, *frames):
        self.frames = [list(frame) for frame in frames]

    def windows(self):
        self.given = self.frames.pop(0) if len(self.frames) > 1 else self.frames[0]
        return list(self.given)


class Clock:
    """Time that passes only when slept."""

    def __init__(self):
        self.now = 1000.0

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def test_while_the_tool_works_a_window_that_is_not_the_project_s_is_named_with_its_words():
    """S3: any window other than the project's makes the tool stop, and it is named with its words."""
    bouncing = Window("Bounce “Song”", texts=["Bouncing"])
    assert session.stranger(FakeLogic(bouncing), ["Song"]) == "Bounce “Song”: Bouncing"
    untitled = Window("", texts=["You are about to delete channel strips!"])
    assert session.stranger(FakeLogic(untitled), ["Song"]) == "You are about to delete channel strips!"
    assert session.stranger(FakeLogic(), ["Song"]) is None


def test_while_the_tool_works_the_project_s_window_the_progress_window_and_a_help_tag_are_no_stranger():
    """The project's own window in the other Unicode form, Logic's progress window ("Logic Pro", at
    any time) and the tooltip that follows the pointer are passed over."""
    name = "Τα μαύρα ρούχα"
    logic = FakeLogic(Window(unicodedata.normalize("NFD", name + " - Tracks")), Window("Logic Pro"),
                      Window("", "AXHelpTag", ["a tip"]))
    assert session.stranger(logic, [name]) is None


def test_a_window_whose_role_cannot_be_read_is_gone():
    """A window the tool closed stays listed for an instant, and its words go before it does;
    sometimes its role can no longer be read. Then it is gone, and no stranger."""
    closing = Window("Mastering Assistant", role=None, texts=["words left over"])
    assert session.stranger(FakeLogic(closing), ["Song"]) is None


def test_a_window_whose_words_are_gone_and_that_vanishes_is_no_stranger(monkeypatch):
    monkeypatch.setattr(session, "time", Clock())
    logic = Frames([Window("Mastering Assistant")], [])
    assert session.stranger(logic, ["Song"]) is None
    assert logic.frames == [[]]                      # it was looked at again, and it was gone


def test_a_window_without_words_that_stays_counts(monkeypatch):
    """Looked at again for up to about two seconds: it counts when it is still there, without words."""
    monkeypatch.setattr(session, "time", Clock())
    assert session.stranger(FakeLogic(Window("Loading…")), ["Song"]) == "Loading…: no text"


def test_of_two_windows_without_words_only_the_one_that_stays_counts(monkeypatch):
    """One is closing and vanishes, the other is still there two seconds later: only that one counts."""
    monkeypatch.setattr(session, "time", Clock())
    closing, staying = Window("Mastering Assistant"), Window("Loading…")
    assert session.stranger(Frames([closing, staying], [staying]), ["Song"]) == "Loading…: no text"


def test_a_window_that_comes_up_with_words_while_another_is_looked_at_is_named_at_once(monkeypatch):
    monkeypatch.setattr(session, "time", Clock())
    closing, alert = Window("Mastering Assistant"), Window("", texts=["Cancel?", "OK"])
    assert session.stranger(Frames([closing], [closing, alert]), ["Song"]) == "Cancel? OK"


def test_while_the_tool_works_the_windows_of_the_projects_open_before_are_no_stranger():
    """What the check before the run exempts, the check while the tool works exempts: the windows
    of every project that was open before the run (`status` lists them), and Logic's start screens."""
    logic = FakeLogic(Window("Song - Tracks"), Window("other - Tracks"), Window("third - Mixer: Tracks"),
                      Window("Choose a Project"), Window("Logic Pro"))
    assert session.stranger(logic, ["Song", "other", "third"]) is None


def test_while_the_tool_works_a_window_of_a_project_that_was_not_open_before_is_named(monkeypatch):
    monkeypatch.setattr(session, "time", Clock())
    logic = FakeLogic(Window("Song - Tracks"), Window("other - Tracks"), Window("third - Tracks"))
    assert session.stranger(logic, ["Song", "other"]) == "third - Tracks: no text"


def test_the_names_are_those_of_the_projects_logic_lists_as_open():
    """The same list of names for the check before the run and the check while the tool works."""
    handed_back = unicodedata.normalize("NFD", "/y/Τα μαύρα ρούχα.logicx")
    documents = [("/x/Song.logicx", False), ("", True), (handed_back, True)]
    assert session.document_names(documents) == ["Song", "Τα μαύρα ρούχα"]


# ---- the close, and what Logic says of a project: only that is said ----


def stand_in_for_the_close(monkeypatch, state):
    """close_without_saving on a stand-in Logic that has the project as its first document. Logic
    is asked to close it (the script comes back), says `state` of it afterwards, and time passes
    only when slept."""
    clock = Clock()
    monkeypatch.setattr(session, "time", clock)
    monkeypatch.setattr(session.ax, "time", clock)
    asked = []
    monkeypatch.setattr(session.ax, "apple", lambda script, seconds=None: asked.append(script) or (0, "", ""))
    monkeypatch.setattr(session, "_answer_save_prompt", lambda logic, start: False)
    monkeypatch.setattr(session, "open_state", lambda path: state)
    return SimpleNamespace(documents=lambda: [("/x/Song.logicx", True)]), asked


def test_a_close_ends_when_logic_says_the_project_is_closed(monkeypatch):
    logic, asked = stand_in_for_the_close(monkeypatch, "closed")
    assert session.close_without_saving(logic, "/x/Song.logicx") is True     # the tool closed it
    assert len(asked) == 1 and "close document 1 saving no" in asked[0]


def test_a_close_of_a_project_logic_does_not_list_asks_nothing_and_says_the_tool_closed_nothing(monkeypatch):
    """open_project failed before anything was opened: the project is not among Logic's documents.
    Nothing is asked of Logic, and the answer is that the tool closed nothing."""
    asked = []
    monkeypatch.setattr(session.ax, "apple", lambda script, seconds=None: asked.append(script) or (0, "", ""))
    logic = SimpleNamespace(documents=lambda: [("/x/Other.logicx", False)])
    assert session.close_without_saving(logic, "/x/Song.logicx") is False
    assert asked == []


def test_a_close_that_ends_without_logic_saying_the_project_is_closed_is_no_close(monkeypatch):
    """`unknown` after the attempt is not "closed": the close fails, as it does while Logic keeps
    listing the project. A failed close is said to be: the project may still be open."""
    for state in ("unknown", "open"):
        logic, _asked = stand_in_for_the_close(monkeypatch, state)
        with pytest.raises(session.ax.LogicError, match="gave up waiting for the project to close"):
            session.close_without_saving(logic, "/x/Song.logicx")


def test_what_logic_says_of_a_project_comes_with_the_reason_when_it_does_not_say(monkeypatch):
    answers = iter([([], "Logic did not answer in time"),
                    ([("/x/Song.logicx", False)], None),
                    ([("/x/Song.logicx", True)], None),
                    ([], None), ([], None)])
    monkeypatch.setattr(session, "open_documents", lambda: next(answers))
    said = [session.asked_state("/x/Song.logicx") for _ in range(4)]
    assert said == [("unknown", "Logic did not answer in time"), ("open", None), ("changed", None),
                    ("closed", None)]
    assert session.document_state("/x/Song.logicx") == "closed"


# ---- other projects that were open before the run (S4): on real folders, no stand-in ----


def test_projects_that_were_open_before_are_found_among_folders_and_opened_again(tmp_path, monkeypatch):
    """A `.logicx` project is a folder, not a file. Logic puts a project that was open before out
    of the way when the tool opens its own: the others are found again by their folder and opened
    once more. Both functions run as they are, on folders made here. Not kept: the project of the
    run itself, a project with unsaved changes, Logic's never-saved project, and a plain file."""
    mine, other = tmp_path / "Mine.logicx", tmp_path / "Other.logicx"
    other.mkdir()
    (other / "ProjectData").write_bytes(b"")
    listed = [(str(other), False), (str(mine), False), (str(tmp_path / "Changed.logicx"), True),
              ("", False), (str(other / "ProjectData"), False)]
    logic = SimpleNamespace(documents=lambda: listed)
    assert session.others_open(logic, mine) == [str(other)]

    opened = []
    monkeypatch.setattr(session.subprocess, "run", lambda args, **options: opened.append(args))
    session.reopen([str(other), str(tmp_path / "Gone.logicx"), str(other / "ProjectData")])
    assert opened == [["open", "-g", "-a", "Logic Pro", str(other)]]
