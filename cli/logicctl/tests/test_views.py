"""The views' pure parts, on stand-ins for Logic's interface (no Logic needed)."""
from logicctl import views


class El:
    def __init__(self, role, description="", title="", value=None, *kids):
        self.role = role
        self._description, self._title, self._value, self._kids = description, title, value, kids

    def get(self, name, default=None):
        return {"AXRole": self.role, "AXValue": self._value}.get(name, default)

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
