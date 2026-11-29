"""The views' pure parts, on stand-ins for Logic's interface (no Logic needed)."""
import unicodedata

from logicctl import ax, session, views


class El:
    def __init__(self, role, description="", title="", value=None, *kids):
        self.role = role
        self._description, self._title, self._value, self._kids = description, title, value, kids

    def get(self, name, default=None):
        values = {"AXRole": self.role, "AXValue": self._value, "AXDescription": self._description,
                  "AXTitle": self._title}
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


def test_no_mixer_yet_is_none_and_an_empty_mixer_is_empty():
    assert views.mixer_volumes(FakeLogic(), "Song") is None
    assert views.mixer_volumes(FakeLogic(El("AXWindow", title="Song - Mixer: Tracks")), "Song") == {}


def a_mixer(title, *channels, close=None):
    """A Mixer window: for each channel its name, then the volume that follows it; and, given
    `close`, a close button that calls it when pressed."""
    kids = [El("AXGroup", "", "", None, El("AXTextField", "name", "", who),
               El("AXTextField", "volume", "volume, %s dB" % db)) for who, db in channels]
    return El("AXWindow", "", title, None, *(kids + [Button("close", close)] if close else kids))


class Button(El):
    """A button that does something when pressed."""

    def __init__(self, description, pressed):
        super().__init__("AXButton", description)
        self.do = pressed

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
    the other one with its two check boxes."""

    def with_checks(title):
        return El("AXWindow", "", title, None, El("AXCheckBox", "Analyze"), El("AXCheckBox", "bypass"))

    name = "Τα μαύρα ρούχα"
    own = with_checks(unicodedata.normalize("NFD", name + " - Tracks"))
    assistant = with_checks("Mastering Assistant")
    assert views.assistant_window(FakeLogic(own, assistant), name) is assistant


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
        def read(logic, name, labels=None):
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
    """Logic with a Mixer window: Window>Open Mixer shows it when it is not there, and pressing
    its close button hides it again."""

    def __init__(self, mixer=None):
        super().__init__()
        self.shown, self.pressed = ([] if mixer is None else [mixer]), []

    def windows(self):
        return list(self.shown)

    def click_menu(self, path):
        self.pressed.append(path)
        if path == views.MIXER_MENU and not self.shown:
            self.shown.append(a_mixer("Song - Mixer: Tracks", ("Bass", "-10.0"), close=self.shown.clear))


def test_the_mixer_window_the_tool_opened_is_closed_again():
    """The Mixer would stay in a project that was open before: the window the tool opened is
    closed once the volumes are read."""
    logic = MixerLogic()
    assert views.volumes(logic, "Song", ["Bass"]) == {"Bass": -10.0}
    assert (logic.pressed, logic.windows()) == ([views.MIXER_MENU], [])


def test_a_mixer_window_that_was_open_already_is_left_alone():
    """Only the tool's own window is closed: one the user had open stays, and nothing in it is pressed."""
    mixer = a_mixer("Song - Mixer: Tracks", ("Bass", "-10.0"))
    logic = MixerLogic(mixer)
    assert views.volumes(logic, "Song", ["Bass"]) == {"Bass": -10.0}
    assert (logic.pressed, logic.windows()) == ([views.MIXER_MENU], [mixer])


def test_look_does_not_open_the_mastering_assistant_menu_when_the_project_has_none(monkeypatch):
    """The menu would switch the Mastering Assistant on: a change to a project the user has open."""
    table, taken = readings(("tempo", 100.0), ("Mastering Assistant", "on"), ("note pad", "words"))
    monkeypatch.setattr(views, "READINGS", table)
    looked, missing, stopped = views.look(FakeLogic(), "Song", [], assistant=False)
    assert taken == ["tempo", "note pad"]
    assert getattr(looked, "kept_Mastering Assistant") == "none in this project"
    assert (missing, stopped) == ([], None)
