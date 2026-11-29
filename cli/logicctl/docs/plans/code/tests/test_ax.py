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
