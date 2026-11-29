"""The views' pure parts, on stand-ins for Logic's interface (no Logic needed)."""
import unicodedata

import pytest

from logicctl import ax, session, views

# Where Logic 13.0 puts the two windows of a project (this Mac): Window › Open Mixer opens a
# window of its own, in another place and of another size than the project's window.
PROJECT_WINDOW = ((72, 31), (1658, 1409))
MIXER_WINDOW = ((92, 51), (1024, 644))


class El:
    def __init__(self, role, description="", title="", value=None, *kids):
        self.role = role
        self._description, self._title, self._value, self._kids = description, title, value, kids
        self.subrole, self.at, self.size = None, None, None     # as get() hands them out
        self.enabled = None                                      # AXEnabled, when it is read

    def get(self, name, default=None):
        values = {"AXRole": self.role, "AXValue": self._value, "AXDescription": self._description,
                  "AXTitle": self._title, "AXSubrole": self.subrole, "AXPosition": self.at,
                  "AXSize": self.size, "AXEnabled": self.enabled}
        return values[name] if name in values else default

    def attr(self, name):
        if name == "AXChildren":
            return list(self._kids)
        raise KeyError(name)

    @property
    def description(self):
        return self._description

    @property
    def title(self):
        return self._title


class FakeLogic:
    def __init__(self, *windows):
        self._windows = windows

    def windows(self):
        return list(self._windows)

    def texts(self, window):
        return [kid._value for kid in window._kids if kid.role == "AXStaticText" and kid._value]


def test_chord_count():
    assert views.chord_count([]) == 0
    assert views.chord_count(["C major", "chord group D minor, G major", "A minor"]) == 4


def test_each_name_is_paired_with_the_volume_that_follows_it():
    mixer = El("AXWindow", "", "Song - Mixer: Tracks", None,
               El("AXGroup", "", "", None,
                 El("AXTextField", "name", "", "Bass"),
                 El("AXTextField", "volume", "volume, -10.0 dB")),
               El("AXGroup", "", "", None,
                 El("AXTextField", "name", "", "Bass 2"),
                 El("AXTextField", "volume", "volume, 0.0 dB")))
    assert views.mixer_volumes(FakeLogic(mixer), "Song") == {"Bass": -10.0, "Bass 2": 0.0}


def test_a_read_out_is_found_whatever_logic_calls_it_and_a_send_is_no_volume():
    """Recorded in Logic 13.0 on 2026-11-29: one and the same field of the Mixer is described
    "volume" in aquarium and "volume fader level" in tests/fixtures/tiny.logicx."""
    mixer = El("AXWindow", "", "tiny - Mixer: Tracks", None,
               El("AXGroup", "", "", None,
                 El("AXTextField", "name", "", "sine"),
                 El("AXTextField", "volume fader level", "volume fader level, 0.0 dB")),
               El("AXGroup", "", "", None,
                 El("AXTextField", "name", "", "Bass"),
                 El("AXTextField", "send", "send, Bus 1, -5.0 dB"),
                 El("AXTextField", "volume", "volume, -6.0 dB")))
    assert views.mixer_volumes(FakeLogic(mixer), "tiny") == {"sine": 0.0, "Bass": -6.0}


def test_no_mixer_yet_is_none_and_an_empty_mixer_is_empty():
    assert views.mixer_volumes(FakeLogic(), "Song") is None
    assert views.mixer_volumes(FakeLogic(El("AXWindow", title="Song - Mixer: Tracks")), "Song") == {}


def a_mixer(title, *channels, close=None, place=MIXER_WINDOW):
    """A Mixer window: for each channel its name, then the volume that follows it; and, given
    `close`, the close button as Logic shows it: a direct child of the window, an AXButton whose
    subrole is AXCloseButton, with an empty description and an empty title. Pressed, it calls
    `close`. `place`: the window's position and size."""
    kids = [El("AXGroup", "", "", None, El("AXTextField", "name", "", who),
               El("AXTextField", "volume", "volume, %s dB" % db)) for who, db in channels]
    button = Button("", close, subrole="AXCloseButton") if close else None
    window = El("AXWindow", "", title, None, *(kids + [button] if button else kids))
    window.at, window.size = place
    return window


class Button(El):
    """A button that does something when pressed."""

    def __init__(self, description, pressed, subrole=None):
        super().__init__("AXButton", description)
        self.do, self.subrole = pressed, subrole

    def perform(self, action):
        self.do()


def test_a_mixer_window_titled_in_the_other_unicode_form_is_found():
    """macOS hands a title back in the other Unicode form than the name was given in."""
    name = "Τα μαύρα ρούχα"
    mixer = a_mixer(unicodedata.normalize("NFD", name + " - Mixer: Tracks"), ("Bass", "-10.0"))
    assert views.mixer_volumes(FakeLogic(mixer), name) == {"Bass": -10.0}


def test_a_project_does_not_read_the_mixer_of_a_project_whose_name_starts_with_its_own():
    """`aloha` and `aloha-oe` can be open together: a title is the project's own only behind
    "<name> - "."""
    mixer = a_mixer("aloha-oe - Mixer: Tracks", ("Bass", "-10.0"))
    assert views.mixer_volumes(FakeLogic(mixer), "aloha") is None
    assert views.mixer_volumes(FakeLogic(mixer), "aloha-oe") == {"Bass": -10.0}


def test_the_assistant_window_is_never_the_project_s_own_window_whatever_its_form():
    """The project's window is passed over in either Unicode form; the Mastering Assistant's is
    the other one, known by its Reanalyze check box alone (see the recorded shapes below)."""
    name = "Τα μαύρα ρούχα"
    own = El("AXWindow", "", unicodedata.normalize("NFD", name + " - Tracks"), None, El("AXCheckBox", "Reanalyze"))
    assistant = El("AXDialog", "", "Stereo Out", None, El("AXCheckBox", "Reanalyze"))
    assert views.assistant_window(WithMainWindow(own, assistant), name) is assistant


# ---- the reading as a whole: when it stops (S3) ----

BOUNCING = El("AXWindow", "", "Bounce “Song”", None, El("AXStaticText", "", "", "Bouncing"))
AT_WINDOW = "a window the tool did not open is on screen (Bounce “Song”: Bouncing)"


class Frames(FakeLogic):
    """Logic asked for its windows again and again: each ask gives the next frame; the last stays."""

    def __init__(self, *frames):
        super().__init__()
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


def readings(*answers):
    """A table of stand-in readings for views.look, (what is read, what comes back or what it
    raises), and the list the names of the readings taken go into. Nothing in it touches Logic."""
    taken = []

    def take(what, answer):
        def read(logic, name, labels=None, notes=None):
            taken.append(what)
            if isinstance(answer, Exception):
                raise answer
            return answer
        return read

    table = [(what, take(what, answer), lambda looked, value, what=what: setattr(looked, "kept_" + what, value))
             for what, answer in answers]
    return table, taken


def test_look_takes_every_reading_while_no_other_window_is_there(monkeypatch):
    table, taken = readings(("tempo", 100.0), ("locators", "cycle off"))
    monkeypatch.setattr(views, "READINGS", table)
    looked, missing, stopped = views.look(FakeLogic(), "Song", [])
    assert (taken, missing, stopped) == (["tempo", "locators"], [], None)
    assert (looked.kept_tempo, looked.kept_locators) == (100.0, "cycle off")


def test_look_stops_at_a_window_the_tool_did_not_open_and_takes_no_reading_after_it(monkeypatch):
    """S3 while the tool works: after each reading the windows are looked at. A window that is not
    the project's stops the reading; the readings not taken are among the failures."""
    table, taken = readings(("tempo", 100.0), ("locators", "cycle off"), ("note pad", "words"))
    monkeypatch.setattr(views, "READINGS", table)
    looked, missing, stopped = views.look(Frames([], [BOUNCING]), "Song", [])
    assert stopped == AT_WINDOW
    assert taken == ["tempo", "locators"] and looked.kept_tempo == 100.0
    assert missing == ["the note pad not read (stopped: %s)" % AT_WINDOW]


def test_look_looks_at_the_windows_after_a_reading_that_failed_too(monkeypatch):
    """The check comes after each reading, a failed one included: the window is there, and the
    reading stops there."""
    table, taken = readings(("tempo", ax.LogicError("gave up waiting for the tempo")), ("locators", "cycle off"))
    monkeypatch.setattr(views, "READINGS", table)
    _looked, missing, stopped = views.look(Frames([BOUNCING]), "Song", [])
    assert taken == ["tempo"]
    assert missing == ["the tempo not read (LogicError: gave up waiting for the tempo)",
                       "the locators not read (stopped: %s)" % AT_WINDOW]
    assert stopped == AT_WINDOW


def test_a_reading_that_fails_with_any_exception_is_named_with_its_type_and_the_rest_is_read(monkeypatch):
    """Whatever a reading fails with, it is one reading not made: named with its type and its
    message, and the readings after it are still taken."""
    table, taken = readings(("tempo", AttributeError("'NoneType' object has no attribute 'get'")),
                            ("locators", "cycle off"), ("volumes", KeyError("volumes")))
    monkeypatch.setattr(views, "READINGS", table)
    looked, missing, stopped = views.look(FakeLogic(), "Song", [])
    assert taken == ["tempo", "locators", "volumes"] and looked.kept_locators == "cycle off"
    assert missing == ["the tempo not read (AttributeError: 'NoneType' object has no attribute 'get')",
                       "the volumes not read (KeyError: 'volumes')"]
    assert stopped is None


def test_look_passes_over_a_window_the_tool_has_just_closed(monkeypatch):
    """The tool closes windows itself: right after a reading its own window can still be listed,
    its title there and its words gone. It vanishes, so it is no stranger."""
    table, taken = readings(("tempo", 100.0), ("locators", "cycle off"))
    monkeypatch.setattr(views, "READINGS", table)
    monkeypatch.setattr(session, "time", Clock())
    assistant = El("AXWindow", "", "Mastering Assistant")
    _looked, missing, stopped = views.look(Frames([assistant], []), "Song", [])
    assert (taken, missing, stopped) == (["tempo", "locators"], [], None)


def test_look_stops_too_when_the_windows_cannot_be_looked_at(monkeypatch):
    """A check that itself fails is no reason to read on: the tool stops, and says why."""

    class Blind(FakeLogic):
        def windows(self):
            raise ax.AXError(-25204, "AXWindows")

    table, taken = readings(("tempo", 100.0), ("locators", "cycle off"))
    monkeypatch.setattr(views, "READINGS", table)
    _looked, missing, stopped = views.look(Blind(), "Song", [])
    assert stopped == "the windows could not be checked (AXError: accessibility error -25204 on AXWindows)"
    assert taken == ["tempo"]
    assert missing == ["the locators not read (stopped: %s)" % stopped]


def test_look_goes_on_while_the_windows_are_those_of_the_projects_open_before(monkeypatch):
    """Another project was open before the run: its windows are no stranger, and every reading is
    taken, as after the check that precedes the run."""
    table, taken = readings(("tempo", 100.0), ("locators", "cycle off"))
    monkeypatch.setattr(views, "READINGS", table)
    own, other = El("AXWindow", "", "Song - Tracks"), El("AXWindow", "", "other - Tracks")
    looked, missing, stopped = views.look(FakeLogic(own, other), "Song", [], names=["Song", "other"])
    assert (taken, missing, stopped) == (["tempo", "locators"], [], None)


def test_look_stops_at_the_window_of_a_project_that_was_not_open_before(monkeypatch):
    table, taken = readings(("tempo", 100.0), ("locators", "cycle off"))
    monkeypatch.setattr(views, "READINGS", table)
    own, other = El("AXWindow", "", "Song - Tracks"), El("AXWindow", "", "other - Tracks")
    third = El("AXWindow", "", "third - Tracks", None, El("AXStaticText", "", "", "A file is missing"))
    _looked, missing, stopped = views.look(FakeLogic(own, other, third), "Song", [], names=["Song", "other"])
    assert taken == ["tempo"]
    assert stopped == "a window the tool did not open is on screen (third - Tracks: A file is missing)"
    assert missing == ["the locators not read (stopped: %s)" % stopped]


def test_only_the_readings_that_were_made_are_said_to_be_made(monkeypatch):
    """`made` names the readings that were made: a failed one is not among them, and "none in this
    project" is an answer, not a reading."""
    table, _taken = readings(("tempo", ax.LogicError("gave up waiting for the tempo")),
                             ("Mastering Assistant", "on"), ("note pad", "words"))
    monkeypatch.setattr(views, "READINGS", table)
    looked, _missing, _stopped = views.look(FakeLogic(), "Song", [], assistant=False)
    assert looked.made == ["note pad"]


# ---- what is left in a project that was open before (S4) ----

class MixerLogic(FakeLogic):
    """Logic with a project, as the facts of Logic 13.0 have it: Window>Open Mixer opens a window
    of its own, "<name> - Mixer: Tracks", in another place and of another size than the project's
    window; pressing its close button closes that window only. Clicking the menu again opens a
    second Mixer window: it is not a toggle. `read_outs` False: the read-outs never come."""

    def __init__(self, mixer=None, mixer_place=MIXER_WINDOW, read_outs=True):
        super().__init__()
        self.project = El("AXWindow", "", "Song - Tracks")
        self.project.at, self.project.size = PROJECT_WINDOW
        self.shown, self.pressed, self.closed = ([] if mixer is None else [mixer]), [], []
        self.mixer_place, self.read_outs = mixer_place, read_outs
        self.main, self.pressed_in = self.project, []    # the project's window is the app's main window

    def windows(self):
        return [self.project, *self.shown]              # the project's window, then what is shown beside it

    def main_window(self):
        return self.main

    def mixers(self):
        """The Mixer windows Logic lists, besides the project's window."""
        return list(self.shown)

    def click_menu(self, path, window=None):
        self.pressed.append(path)
        self.pressed_in.append(window)
        if path == views.MIXER_MENU:
            channels = (("Bass", "-10.0"),) if self.read_outs else ()

            def close():                                    # what the Mixer's own close button does
                self.closed.append("Mixer")
                self.shown.remove(window)

            window = a_mixer("Song - Mixer: Tracks", *channels, close=close, place=self.mixer_place)
            self.shown.append(window)


def test_the_mixer_window_the_tool_opened_is_closed_again():
    """The Mixer would stay in a project that was open before: the window the tool opened is
    closed once the volumes are read, by its own close button, and the menu is clicked once."""
    logic = MixerLogic()
    assert views.volumes(logic, "Song", ["Bass"]) == {"Bass": -10.0}
    assert (logic.pressed, logic.closed, logic.mixers()) == ([views.MIXER_MENU], ["Mixer"], [])
    assert logic.pressed_in == [logic.project]          # pressed for the project's window, which is the main one


def test_the_mixer_window_the_tool_opened_is_closed_though_the_read_outs_never_come(monkeypatch):
    """The close is in a `finally`. And the menu is not clicked a second time, waiting for them:
    that would open a second Mixer window."""
    monkeypatch.setattr(ax, "time", Clock())
    logic = MixerLogic(read_outs=False)
    with pytest.raises(ax.LogicError, match="gave up waiting for the mixer's volume read-outs"):
        views.volumes(logic, "Song", ["Bass"])
    assert (logic.pressed, logic.closed, logic.mixers()) == ([views.MIXER_MENU], ["Mixer"], [])


def test_a_mixer_window_that_was_open_already_is_read_where_it_is():
    """The menu is not clicked, and nothing in that window is pressed: it is left as it is."""
    presses = []
    mixer = a_mixer("Song - Mixer: Tracks", ("Bass", "-10.0"), close=lambda: presses.append("close"))
    logic = MixerLogic(mixer)
    assert views.volumes(logic, "Song", ["Bass"]) == {"Bass": -10.0}
    assert (logic.pressed, logic.mixers(), presses) == ([], [mixer], [])


def test_the_close_button_is_the_window_s_own_direct_child_with_the_subrole():
    """As Logic shows it in the Mixer window: an AXButton whose subrole is AXCloseButton, with an
    empty description and an empty title. A button described "close…" deeper in the window comes
    second: so the Mastering Assistant window's is found, as before."""
    own = Button("", None, subrole="AXCloseButton")
    deeper = Button("close", None)
    assert views.close_button(El("AXWindow", "", "Mastering Assistant", None, own,
                                 El("AXGroup", "", "", None, deeper))) is own
    assert views.close_button(El("AXWindow", "", "Mastering Assistant", None,
                                 El("AXGroup", "", "", None, deeper))) is deeper


def test_a_window_without_a_close_button_is_left_open_and_a_logic_error_names_it():
    window = a_mixer("Song - Mixer: Tracks", ("Bass", "-10.0"))
    logic = MixerLogic(window)
    with pytest.raises(ax.LogicError, match="Song - Mixer: Tracks"):
        views.close_window(logic, window)
    assert logic.mixers() == [window]


MIXER_LEFT = "the Mixer is shown in the project's window, and was left there"


def test_nothing_is_pressed_when_the_mixer_is_shown_in_the_project_s_own_window():
    """A Mac that shows the Mixer inside the project's window: the window titled "<name> - Mixer…"
    has the project window's own place and size, so it is not a window of its own. The tool never
    presses a close button there: the volumes are read, and what was left is said."""
    logic = MixerLogic(mixer_place=PROJECT_WINDOW)
    notes = []
    assert views.volumes(logic, "Song", ["Bass"], notes=notes) == {"Bass": -10.0}
    assert (logic.pressed, logic.closed, len(logic.mixers())) == ([views.MIXER_MENU], [], 1)
    assert notes == [MIXER_LEFT]


def test_look_keeps_what_the_volumes_reading_had_to_leave(monkeypatch):
    def take(logic, name, labels=None, notes=None):
        notes.append(MIXER_LEFT)
        return {"Bass": -10.0}

    monkeypatch.setattr(views, "READINGS", [("volumes", take, lambda looked, value: setattr(looked, "volumes", value))])
    looked, missing, stopped = views.look(FakeLogic(), "Song", [])
    assert (looked.volumes, looked.notes, missing, stopped) == ({"Bass": -10.0}, [MIXER_LEFT], [], None)


def test_look_does_not_open_the_mastering_assistant_menu_when_the_project_has_none(monkeypatch):
    """The menu would switch the Mastering Assistant on: a change to a project the user has open."""
    table, taken = readings(("tempo", 100.0), ("Mastering Assistant", "on"), ("note pad", "words"))
    monkeypatch.setattr(views, "READINGS", table)
    looked, missing, stopped = views.look(FakeLogic(), "Song", [], assistant=False)
    assert taken == ["tempo", "note pad"]
    assert getattr(looked, "kept_Mastering Assistant") == "none in this project"
    assert (missing, stopped) == ([], None)


# ---- a menu acts on whichever window is in front: the guard before each press (S2) ----

NOTHING_PRESSED = "nothing was pressed"
NO_WINDOW = "the project's window is not in Logic's list: "
NO_MAIN = "Logic names no main window: the project's window may not be the one in front: "
OTHER_IN_FRONT = "another window is in front, not the project's (Other - Tracks): "
OWN, THEIRS = El("AXWindow", "", "Song - Tracks"), El("AXWindow", "", "Other - Tracks")
ASSISTANT_MENU = "Mix>Mastering Assistant…"
THE_THREE = (views.mastering_assistant, views.note_pad, lambda logic, name: views.volumes(logic, name, ["Bass"]))


class WithMainWindow(FakeLogic):
    """Logic with the windows given, `main` as the app's main window (None: Logic names none), and
    every menu press recorded with the window it was asked to act on."""

    def __init__(self, *windows, main=None):
        super().__init__(*windows)
        self.main, self.pressed = main, []

    def main_window(self):
        return self.main

    def click_menu(self, path, window=None):
        self.pressed.append((path, window))


@pytest.mark.parametrize("windows, main, reason", [
    ([], None, NO_WINDOW),                            # the project's window is not there
    ([THEIRS], None, NO_WINDOW),                      # there is a window, but it is not the project's
    ([OWN], None, NO_MAIN),                           # the project's is there; Logic names no main window
    ([OWN, THEIRS], THEIRS, OTHER_IN_FRONT)])         # a project of the user's is in front
def test_no_menu_is_pressed_unless_the_project_s_window_is_the_main_one(monkeypatch, windows, main, reason):
    """A menu acts on whichever window is in front. The three readings that press a menu first make
    sure that the project's window is there and is the app's main window; otherwise nothing is
    pressed, and the reading says so and why (S2: the press would land in a project of the user's)."""
    monkeypatch.setattr(ax, "time", Clock())
    logic = WithMainWindow(*windows, main=main)
    for read in THE_THREE:
        with pytest.raises(ax.LogicError) as failed:
            read(logic, "Song")
        assert str(failed.value) == reason + NOTHING_PRESSED
    assert logic.pressed == []


def test_a_menu_is_pressed_for_the_project_s_window_when_it_is_the_main_one(monkeypatch):
    """And the note pad is switched off again when the wait for it fails: the wait is inside the
    try, so View › Note Pads is pressed a second time."""
    monkeypatch.setattr(ax, "time", Clock())
    logic = WithMainWindow(OWN, main=OWN)
    with pytest.raises(ax.LogicError, match="gave up waiting for the note pad"):
        views.note_pad(logic, "Song")
    assert logic.pressed == [(views.NOTE_PADS_MENU, OWN), (views.NOTE_PADS_MENU, OWN)]


def test_the_note_pad_is_not_switched_off_in_a_window_that_came_in_front(monkeypatch):
    """Somebody clicked a project of theirs while the tool waited for the pane: View › Note Pads
    is not pressed a second time, which would toggle the pane there. The reading says what may be
    left on in the project."""
    monkeypatch.setattr(ax, "time", Clock())
    logic = WithMainWindow(OWN, THEIRS, main=OWN)

    def click_menu(path, window=None):
        WithMainWindow.click_menu(logic, path, window)
        logic.main = THEIRS

    logic.click_menu = click_menu
    with pytest.raises(ax.LogicError) as failed:
        views.note_pad(logic, "Song")
    assert str(failed.value) == "the note pad pane may be left on in Song (%s%s)" % (OTHER_IN_FRONT, NOTHING_PRESSED)
    assert logic.pressed == [(views.NOTE_PADS_MENU, OWN)]


def test_look_presses_no_menu_while_the_project_s_window_is_not_the_main_one(monkeypatch):
    """Review probe 3, with the readings as they are: the three that press a menu are not read and
    say that nothing was pressed; the others are read as before, and the reading goes on."""
    monkeypatch.setattr(ax, "time", Clock())
    own = El("AXWindow", "", "Song - Tracks", None, El("AXLayoutArea", "chord track"),
             El("AXSlider", "Tempo", value=120.0), El("AXLayoutItem", "cycle region"))
    logic = WithMainWindow(own, THEIRS, main=THEIRS)
    looked, missing, stopped = views.look(logic, "Song", [], names=["Other"])
    assert looked.made == ["chords and key", "tempo", "locators"]
    assert missing == ["the %s not read (LogicError: %s%s)" % (what, OTHER_IN_FRONT, NOTHING_PRESSED)
                       for what in ("Mastering Assistant", "note pad", "volumes")]
    assert (stopped, logic.pressed) == (None, [])


class Area(El):
    """A Tracks area, as focus_tracks knows one (a scroll area with a layout area in it), that
    remembers what was set on it."""

    def __init__(self):
        super().__init__("AXScrollArea", "", "", None, El("AXLayoutArea"))
        self.focused = None

    def set(self, name, value):
        self.focused = (name, value)


class AppEl:
    """The app as ax.Logic asks it: its menu bar frame by frame (each ask gives the next; the last
    stays), whether it is frontmost, and what is set on it."""

    def __init__(self, *menu_bars):
        self.bars, self.front, self.set_to = list(menu_bars), False, []

    def attr(self, name):
        if name == "AXMenuBar":
            return self.bars.pop(0) if len(self.bars) > 1 else self.bars[0]
        raise KeyError(name)

    def get(self, name, default=None):
        return self.front if name == "AXFrontmost" else default

    def set(self, name, value):
        self.set_to.append((name, value))
        self.front = value


def item(title):
    it = El("AXMenuItem", "", title)
    it.enabled = True
    return it


def test_the_tracks_area_that_gets_the_focus_is_the_project_s_own(monkeypatch):
    """While another app is in front Logic shows a short menu; the app is brought forward and a
    Tracks area is given the focus so that the full menus come back. That area is the one in the
    window the caller named, the project's own: never the first window with one, which may be a
    project of the user's."""
    monkeypatch.setattr(ax, "time", Clock())
    short = El("AXMenuBar", "", "", None, El("AXMenuBarItem", "", "File"))
    full = El("AXMenuBar", "", "", None, El("AXMenuBarItem", "", "File"),
              El("AXMenuBarItem", "", "Mix", None, El("AXMenu", "", "", None, item("Mastering Assistant…"))))
    logic = object.__new__(ax.Logic)                  # the method alone: no Logic is connected
    logic.app = AppEl(short, full)
    mine, theirs = Area(), Area()
    own = El("AXWindow", "", "Song - Tracks", None, El("AXGroup", "", "", None, mine))
    assert logic.menu(ASSISTANT_MENU, own).title == "Mastering Assistant…"
    assert (mine.focused, theirs.focused, logic.app.set_to) == (
        ("AXFocused", True), None, [("AXFrontmost", True)])
    logic.focus_tracks(El("AXWindow", "", "Stereo Out"))     # no Tracks area there: nothing is touched
    assert (mine.focused, theirs.focused) == (("AXFocused", True), None)


# ---- a reading that found nothing says so: only what Logic said ----

CHORD_TRACK_NOT_SHOWN = "the Chord track is not shown"
CYCLE_NOT_SHOWN = "the cycle area is not shown"
TEMPO_NOT_SHOWN = "the tempo is not shown"
READABLE = (El("AXLayoutArea", "chord track"),             # a Chord track, shown and empty
            El("AXSlider", "Tempo", value=120.0), El("AXLayoutItem", "cycle region"))


def project_shows(*what):
    """Logic whose project window shows `what`."""
    return WithMainWindow(El("AXWindow", "", "Song - Tracks", None, *what))


NOT_THERE = WithMainWindow()                               # the project has no window at all


def test_none_chords_is_said_only_of_a_chord_track_that_is_shown_and_empty():
    """A Chord track that is shown and empty reads as no chords. No Chord track at all (hidden
    among the global tracks, or another view in the window) is no reading: Logic said nothing,
    and an agent would read "chords: none" as "this song has no chords"."""
    assert views.chords_and_key(project_shows(*READABLE), "Song") == ([], None)
    for logic in (project_shows(El("AXLayoutArea", "Track 1 Bass")), NOT_THERE):
        with pytest.raises(ax.LogicError, match=CHORD_TRACK_NOT_SHOWN):
            views.chords_and_key(logic, "Song")


def test_cycle_off_is_said_only_of_a_cycle_area_that_is_shown():
    assert views.locators(project_shows(*READABLE), "Song") == "cycle off"
    for logic in (project_shows(El("AXLayoutArea", "chord track")), NOT_THERE):
        with pytest.raises(ax.LogicError, match=CYCLE_NOT_SHOWN):
            views.locators(logic, "Song")


def test_a_tempo_that_is_not_shown_is_not_read_and_not_question_marks():
    assert views.tempo(project_shows(*READABLE), "Song") == 120.0
    for logic in (project_shows(El("AXSlider", "Division", value=16.0)), NOT_THERE):
        with pytest.raises(ax.LogicError, match=TEMPO_NOT_SHOWN):
            views.tempo(logic, "Song")


def test_what_the_chord_track_shows_is_none_without_a_chord_track_and_a_list_when_it_is_empty():
    assert ax.chords(None) is None
    assert ax.chords(project_shows(El("AXLayoutArea", "Track 1 Bass")).windows()[0]) is None
    assert ax.chords(project_shows(*READABLE).windows()[0]) == []


def test_look_names_what_a_reading_could_not_find_and_does_not_count_it_as_made(monkeypatch):
    """Each is "not read (…)", none is among the readings made, and the others are still taken."""
    monkeypatch.setattr(views, "READINGS", [row for row in views.READINGS if row[0] in ("chords and key", "tempo", "locators")])
    looked, missing, stopped = views.look(NOT_THERE, "Song", [])
    assert (looked.made, stopped) == ([], None)
    assert missing == ["the chords and key not read (LogicError: %s)" % CHORD_TRACK_NOT_SHOWN,
                       "the tempo not read (LogicError: %s)" % TEMPO_NOT_SHOWN,
                       "the locators not read (LogicError: %s)" % CYCLE_NOT_SHOWN]


# ---- the Mastering Assistant window, as Logic Pro 13.0 (7801) showed it on 2026-11-29 ----

ASSISTANT_WORDS = "View: Mastering Assistant Stereo Out"
AT_OWN_WINDOW = "a window the tool opened could not be closed (%s)" % ("Stereo Out: " + ASSISTANT_WORDS)
NO_CLOSE_BUTTON = "the Stereo Out window has no close button: it was left open"


def assistant_form(power, reanalyze_enabled, button="Reanalyze", bypass=None, close=None):
    """The Mastering Assistant window in one of the two forms Logic Pro 13.0 (7801) showed on
    2026-11-29: an AXDialog titled "Stereo Out", whose words are "View: Mastering Assistant
    Stereo Out". In it: an AXCheckBox described "Reanalyze" (or "Analyze"), enabled while the
    plug-in is on and disabled while it is off; the plug-in's on/off control, described "bypass":
    `power` is a number for the AXCheckBox of the window's first seconds (1.0 on, 0.0 off), or
    None for the AXButton it becomes (no value, an empty title, no children); another AXCheckBox,
    "Bypass" with a capital B and the subrole AXToggle, which is another control (`bypass`: its
    value); and, given `close`, the close button (an AXButton described "close"), which calls it
    when pressed."""
    on_off = El("AXCheckBox", "bypass", value=power) if power is not None else El("AXButton", "bypass")
    other = El("AXCheckBox", "Bypass", value=bypass)
    other.subrole = "AXToggle"
    reanalyze = El("AXCheckBox", button)
    reanalyze.enabled = reanalyze_enabled
    kids = [El("AXStaticText", "", "", ASSISTANT_WORDS), reanalyze, on_off, other]
    return El("AXDialog", "", "Stereo Out", None, *(kids + [Button("close", close)] if close else kids))


class AssistantLogic(WithMainWindow):
    """Logic with a project whose Mastering Assistant is on its Stereo Out. Mix › Mastering
    Assistant… opens the Mastering Assistant window: each press shows the next of `forms` (the last
    stays). A form is a function of the window's close action, and answers the window."""

    def __init__(self, *forms):
        super().__init__(OWN, main=OWN)
        self.forms, self.shown, self.closed = list(forms), [], []

    def windows(self):
        return [OWN, *self.shown]

    def click_menu(self, path, window=None):
        WithMainWindow.click_menu(self, path, window)
        shown = self.shown

        def close():
            self.closed.append("Stereo Out")
            shown.remove(new)

        new = (self.forms.pop(0) if len(self.forms) > 1 else self.forms[0])(close)
        shown.append(new)


@pytest.mark.parametrize("power, reanalyze_enabled, said", [
    (1.0, True, "on"), (0.0, False, "off"),         # the check box of the window's first seconds
    (None, True, "on")])                            # the button it becomes: no value, Reanalyze enabled
def test_the_assistant_is_read_at_once_from_its_check_box_or_from_reanalyze(monkeypatch, power, reanalyze_enabled,
                                                                            said):
    """Both forms, as recorded: the window is found by its Reanalyze check box, read as soon as it
    is there, and closed. One opening."""
    monkeypatch.setattr(ax, "time", Clock())
    logic = AssistantLogic(lambda close: assistant_form(power, reanalyze_enabled, close=close))
    assert views.mastering_assistant(logic, "Song") == said
    assert (logic.pressed, logic.closed, logic.shown) == ([(ASSISTANT_MENU, OWN)], ["Stereo Out"], [])


def test_the_assistant_window_is_known_by_analyze_too(monkeypatch):
    """The check box is described "Reanalyze" or "Analyze"."""
    logic = AssistantLogic(lambda close: assistant_form(0.0, False, button="Analyze", close=close))
    assert views.mastering_assistant(logic, "Song") == "off"
    assert len(logic.pressed) == 1


@pytest.mark.parametrize("power, said", [(0.0, "off"), (1.0, "on")])
def test_with_no_value_and_reanalyze_disabled_the_window_is_opened_once_more(monkeypatch, power, said):
    """The control has no value and Reanalyze is disabled: the plug-in is off, or an analysis runs.
    The window is closed and opened once more with the same menu; a fresh window shows the control
    with a value in its first seconds."""
    monkeypatch.setattr(ax, "time", Clock())
    logic = AssistantLogic(lambda close: assistant_form(None, False, close=close),
                           lambda close: assistant_form(power, False, close=close))
    assert views.mastering_assistant(logic, "Song") == said
    assert (logic.pressed, logic.closed, logic.shown) == (
        [(ASSISTANT_MENU, OWN)] * 2, ["Stereo Out"] * 2, [])


def test_when_the_on_off_is_shown_neither_time_the_reading_is_not_read(monkeypatch):
    """Still no value the second time: nothing is said of on or off. Both windows are closed."""
    monkeypatch.setattr(ax, "time", Clock())
    logic = AssistantLogic(lambda close: assistant_form(None, False, close=close))
    with pytest.raises(ax.LogicError, match="the on/off is not shown"):
        views.mastering_assistant(logic, "Song")
    assert (logic.pressed, logic.closed, logic.shown) == (
        [(ASSISTANT_MENU, OWN)] * 2, ["Stereo Out"] * 2, [])


def test_the_other_bypass_check_box_is_not_the_plug_in_s_on_off(monkeypatch):
    """Another AXCheckBox, "Bypass" with a capital B and the subrole AXToggle, is another control:
    a value of its own does not make the plug-in on. Here the control has no value and Reanalyze
    is disabled, so the window is opened once more."""
    monkeypatch.setattr(ax, "time", Clock())
    logic = AssistantLogic(lambda close: assistant_form(None, False, bypass=1.0, close=close),
                           lambda close: assistant_form(0.0, False, close=close))
    assert views.mastering_assistant(logic, "Song") == "off"
    assert len(logic.pressed) == 2


def test_a_mastering_assistant_window_the_tool_cannot_close_stops_the_reading_named_as_the_tool_s_own(monkeypatch):
    """The tool opened the window and could not close it. It stops the reading, as a window that
    is still there does, and the reason names it as the tool's own: not "a window the tool did not
    open". The readings after it are not taken."""
    monkeypatch.setattr(views, "READINGS", [row for row in views.READINGS
                                            if row[0] in ("Mastering Assistant", "volumes")])
    logic = AssistantLogic(lambda close: assistant_form(1.0, True))
    looked, missing, stopped = views.look(logic, "Song", [])
    assert missing == ["the Mastering Assistant not read (LogicError: %s)" % NO_CLOSE_BUTTON,
                       "the volumes not read (stopped: %s)" % AT_OWN_WINDOW]
    assert (stopped, looked.unclosed, looked.made) == (AT_OWN_WINDOW, ["Stereo Out"], [])
    assert logic.pressed == [(ASSISTANT_MENU, OWN)]
