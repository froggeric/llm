"""The views' pure parts, on stand-ins for Logic's interface (no Logic needed)."""
import unicodedata

from logicctl import views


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


def a_mixer(title, *channels):
    """A Mixer window: for each channel its name, then the volume that follows it."""
    return El("AXWindow", "", title, None, *[
        El("AXGroup", "", "", None, El("AXTextField", "name", "", who),
           El("AXTextField", "volume", "volume, %s dB" % db)) for who, db in channels])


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
