"""The accessibility core: only what can be checked without Logic."""
from logicctl import ax


def test_menu_titles_lose_their_ellipsis():
    assert ax.norm("Bounce…") == "Bounce"
    assert ax.norm("Save...") == "Save"
    assert ax.norm("") == ""


def test_points_and_sizes_are_pairs():
    assert tuple(ax.Point(3, 4)) == (3, 4)
    assert tuple(ax.Size(10, 20)) == (10, 20)


def test_errors_are_exceptions_and_a_missing_process_is_none():
    assert issubclass(ax.LogicError, Exception)
    assert issubclass(ax.AXError, Exception)
    assert ax.pid_of("no-such-process-at-all") is None


def test_find_and_find_all_take_no_element_as_find_does():
    """A reading whose window is not there ends as a reason ("not read (…)"), not as
    "AttributeError: 'NoneType' object has no attribute 'get'"."""
    assert ax.find(None, role="AXSlider") is None
    assert ax.find_all(None, role="AXSlider") == []
    assert ax.tempo(None) is None and ax.key_signature(None) is None and ax.cycle(None) is None
