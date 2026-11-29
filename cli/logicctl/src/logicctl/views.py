"""What Logic shows for a project, read through its interface."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import ax
from .session import names_project, one_text, project_window, stranger

NOTE_PADS_MENU = "View>Note Pads"
MIXER_MENU = "Window>Open Mixer"
ASSISTANT_MENU = "Mix>Mastering Assistant…"
MIXER_SHOWN_IN_PROJECT_WINDOW = "the Mixer is shown in the project's window, and was left there"
NOTHING_PRESSED = "nothing was pressed"


def in_front(logic, name: str):
    """The project's window, when it is there and it is the window a menu press acts on: the
    app's main window, known by its title. Otherwise nothing is pressed (S2: a menu acts on
    whichever window is in front, and that may be a project of the user's): a LogicError says
    why, and ends with "nothing was pressed"."""
    window = project_window(logic, name)
    if window is None:
        raise ax.LogicError("the project's window is not in Logic's list: " + NOTHING_PRESSED)
    main = logic.main_window()
    if main is None:
        raise ax.LogicError("Logic names no main window: the project's window may not be the one "
                            "in front: " + NOTHING_PRESSED)
    if not names_project(main.title, name):
        raise ax.LogicError("another window is in front, not the project's (%s): %s"
                            % (main.title[:40], NOTHING_PRESSED))
    return window


def chord_count(names: list[str]) -> int:
    """Chords in what the Chord track shows; a group lists its chords separated by commas."""
    return sum((name.count(",") + 1 if name.startswith("chord group") else 1) for name in names)


def chords_and_key(logic, name: str) -> tuple[list[str], str | None]:
    """What the Chord track shows, and the key. A Chord track that is shown and empty is no
    chords; no Chord track at all is no reading (only what Logic said)."""
    window = project_window(logic, name)
    chords = ax.chords(window)
    if chords is None:
        raise ax.LogicError("the Chord track is not shown")
    return chords, ax.key_signature(window)


def tempo(logic, name: str):
    """The project tempo Logic shows in its display."""
    shown = ax.tempo(project_window(logic, name))
    if shown is None:
        raise ax.LogicError("the tempo is not shown")
    return shown


def locators(logic, name: str) -> str:
    cycle = ax.cycle(project_window(logic, name))
    if cycle is None:
        raise ax.LogicError("the cycle area is not shown")
    return "cycle on" if cycle[0] else "cycle off"


def assistant_button(window):
    """The window's Reanalyze (or Analyze) check box: what tells a Mastering Assistant window.
    It is there at every look, where the on/off control is a check box only for the window's
    first seconds (as recorded in Logic Pro 13.0 (7801) on 2026-11-29)."""
    return ax.find(window, role="AXCheckBox",
                   where=lambda e: e.description.startswith(("Reanalyze", "Analyze")))


def assistant_power(window):
    """The plug-in's on/off control while it is a check box, described "bypass" (a small b):
    there only for the window's first seconds. "Bypass", with a capital B, is another control."""
    return ax.find(window, role="AXCheckBox", prefix="bypass")


def assistant_state(window) -> str | None:
    """'on' or 'off' as the Mastering Assistant window shows it; None when it does not show the
    on/off. As recorded in Logic Pro 13.0 (7801) on 2026-11-29: the control described "bypass" is
    a check box with the value 1 (on) or 0 (off) only for the window's first seconds, then a
    button with no value. Reanalyze is enabled while the plug-in is on, and disabled while it is
    off and while an analysis runs. So a value decides; with none, Reanalyze enabled is on; with
    none and Reanalyze disabled nothing is said here (off, or still analysing)."""
    box = assistant_power(window)
    value = box.get("AXValue") if box is not None else None
    if value == 1:
        return "on"
    if value == 0:
        return "off"
    button = assistant_button(window)
    if button is not None and button.get("AXEnabled"):
        return "on"
    return None


def assistant_window(logic, name: str):
    """The Mastering Assistant window the menu opened, known by its Reanalyze check box alone
    (not by its title: that is the name of the output the plug-in is on)."""
    for window in logic.windows():
        if names_project(window.title, name):
            continue
        if assistant_button(window) is not None:
            return window
    return None


def close_button(window):
    """The window's close button: its direct child whose subrole is AXCloseButton (as Logic shows
    it in the Mixer window: an AXButton with an empty description and an empty title), else a
    button described "close…" anywhere in the window (the Mastering Assistant window). None when
    the window has neither."""
    for kid in ax.children(window):
        if kid.get("AXRole") == "AXButton" and kid.get("AXSubrole") == "AXCloseButton":
            return kid
    return ax.find(window, role="AXButton", prefix="close")


def _left_open(message: str, title: str) -> ax.LogicError:
    """The error of a window the tool opened and could not close. `left_open` names it by its
    title, so that the check for foreign windows does not call it a window the tool did not open."""
    error = ax.LogicError(message)
    error.left_open = [title]
    return error


def close_window(logic, window) -> None:
    """Close a window the tool opened, with that window's own close button (the callers see to it
    that it is never the project's window). A window without a close button, or that does not
    close, is left open, and a LogicError names it as the tool's own (`_left_open`)."""
    title = window.title
    button = close_button(window)
    if button is None:
        raise _left_open("the %s window has no close button: it was left open" % title, title)
    button.perform("AXPress")
    try:
        ax.wait_for(lambda: all(w.title != title for w in logic.windows()) or None,
                    "the %s window to close" % title, 10)
    except ax.LogicError as e:
        raise _left_open(str(e), title) from e


def _open_assistant(logic, name: str, project) -> str | None:
    """Open the Mastering Assistant window with the menu, read it, and close it: its state, or
    None when it does not show the on/off."""
    logic.click_menu(ASSISTANT_MENU, project)
    window = ax.wait_for(lambda: assistant_window(logic, name), "the Mastering Assistant window", 20)
    try:
        return assistant_state(window)
    finally:
        close_window(logic, window)


def mastering_assistant(logic, name: str) -> str:
    """'on' or 'off': the Mastering Assistant of the Stereo Out, as its window shows it.

    The window is known by its Reanalyze check box and read as soon as it is there, while its
    on/off control still has a value (`assistant_state`). When it has none and Reanalyze is
    disabled (the plug-in is off, or still analysing), the window is closed and opened once more:
    a fresh window shows the control with a value in its first seconds. When it shows none then
    either, nothing is said: a LogicError, and the line reads "not read (…)". No menu is pressed
    unless the project's window is the one in front."""
    state = _open_assistant(logic, name, in_front(logic, name))
    if state is None:
        state = _open_assistant(logic, name, in_front(logic, name))
    if state is None:
        raise ax.LogicError("the on/off is not shown: Reanalyze is disabled and the control has "
                            "no value (off, or still analysing)")
    return state


def text_area(window):
    return ax.find(window, role="AXTextArea")


def note_pad(logic, name: str) -> str | None:
    """The note pad as Logic shows it. Its pane is shown only while View › Note Pads is on:
    when the tool has to switch it on, it switches it off again, also when the wait for it fails
    (the wait is inside the try). Each press comes after the guard `in_front`: nothing is pressed
    while another window is in front."""
    shown = text_area(project_window(logic, name))
    if shown is not None:
        return shown.get("AXValue")
    logic.click_menu(NOTE_PADS_MENU, in_front(logic, name))
    try:
        return ax.wait_for(lambda: text_area(project_window(logic, name)), "the note pad", 15).get("AXValue")
    finally:
        try:
            logic.click_menu(NOTE_PADS_MENU, in_front(logic, name))
        except ax.LogicError as e:        # the pane could not be switched off: say what may be left on
            raise ax.LogicError("the note pad pane may be left on in %s (%s)" % (name, e)) from e


def _text_fields(element, acc=None):
    """Every AXTextField under element, in order. `ax.find_all` keeps out of the mixer on purpose."""
    if acc is None:
        acc = []
    if element.get("AXRole") == "AXTextField":
        acc.append(element)
    for kid in ax.children(element):
        _text_fields(kid, acc)
    return acc


def mixer_window(logic, name: str):
    """The project's Mixer window, "<name> - Mixer: <tab>": in either Unicode form, and the
    project's own only behind "<name> - " (a project `aloha` is not `aloha-oe`)."""
    name = one_text(name)
    for window in logic.windows():
        title = one_text(window.title)
        if title.startswith(name + " - ") and "Mixer" in title[len(name) + 3:]:
            return window
    return None


def mixer_volumes(logic, name: str) -> dict[str, float | None] | None:
    """Channel name -> the dB its volume display reads, from the Mixer; None while there is none."""
    window = mixer_window(logic, name)
    if window is None:
        return None
    volumes, last = {}, None
    for field in _text_fields(window):
        if field.description == "name":
            last = field.get("AXValue")
        elif (field.description or "").startswith("volume") and last:
            # Logic 13.0 describes the read-out "volume" in one project and "volume fader level" in
            # another (tests/fixtures/tiny.logicx). A send's level is described otherwise.
            match = re.search(r"(-?\d+(?:\.\d+)?) dB", field.title or "")
            volumes[last] = float(match.group(1)) if match else None
            last = None
    return volumes


def _read_outs(logic, name: str, labels: list[str]):
    """The Mixer's read-outs once every named channel has one; None until then."""
    found = mixer_volumes(logic, name)
    return found if found and all(label in found for label in labels) else None


def volumes(logic, name: str, labels: list[str],
            notes: list | None = None) -> dict[str, float | None]:
    """Every channel's volume, as the Mixer shows them; waits until the named ones are there.

    A Mixer window of the project that is open before the tool does anything is read where it is:
    the menu is not clicked, and the window is left as it is. Otherwise Window › Open Mixer is
    clicked once, after the guard `in_front`: nothing is pressed while the project's window is
    not the one in front. (Clicking it again would open a second Mixer window: it is not a
    toggle.) The window that appears is the tool's: it is closed in a `finally`, also when the
    read-outs never come.

    The tool never presses a close button in the project's own window. The window titled
    "<name> - Mixer: …" is a window of its own only when its position and size differ from those
    of the project's window, taken before the click. When the Mixer is shown in the project's
    window, nothing is pressed: the volumes are read, what was left is appended to `notes`, and
    the exit of `look` is 1."""
    if mixer_window(logic, name) is not None:
        return ax.wait_for(lambda: _read_outs(logic, name, labels), "the mixer's volume read-outs", 25)
    project = in_front(logic, name)       # a menu acts on the window in front: the project's, or nothing is pressed
    place = (project.get("AXPosition"), project.get("AXSize"))
    logic.click_menu(MIXER_MENU, project)
    try:
        return ax.wait_for(lambda: _read_outs(logic, name, labels), "the mixer's volume read-outs", 25)
    finally:
        window = mixer_window(logic, name)
        if window is not None:
            if place is None or (window.get("AXPosition"), window.get("AXSize")) != place:
                close_window(logic, window)
            elif notes is not None:
                notes.append(MIXER_SHOWN_IN_PROJECT_WINDOW)


@dataclass
class Looked:
    chords: list[str] = field(default_factory=list)
    key: str | None = None
    tempo: object = None
    locators: str | None = None
    mastering_assistant: str | None = None
    note_pad: str | None = None
    volumes: dict[str, float | None] = field(default_factory=dict)
    made: list[str] = field(default_factory=list)     # the readings that were made, by name: an
    # answer ("none in this project") and a failed reading are none
    notes: list[str] = field(default_factory=list)    # what a reading had to leave as it found it,
    # each said in a line of `look`; the exit is 1 then
    unclosed: list[str] = field(default_factory=list)  # windows the tool opened and could not
    # close, by title: they stop the reading, named as the tool's own


READINGS = (
    # what is read, how it is named in a failure, how it is taken, where it is kept
    ("chords and key", lambda logic, name: chords_and_key(logic, name),
     lambda looked, value: (setattr(looked, "chords", value[0]), setattr(looked, "key", value[1]))),
    ("tempo", tempo, lambda looked, value: setattr(looked, "tempo", value)),
    ("locators", locators, lambda looked, value: setattr(looked, "locators", value)),
    ("Mastering Assistant", mastering_assistant,
     lambda looked, value: setattr(looked, "mastering_assistant", value)),
    ("note pad", note_pad, lambda looked, value: setattr(looked, "note_pad", value)),
    ("volumes", volumes, lambda looked, value: setattr(looked, "volumes", value)),
)


def stopped_by(logic, names, own=()) -> str | None:
    """S3, after a reading or after the close: why the tool stops, or None when it may go on.
    `names`: the projects whose windows are not strangers (`session.stranger`). Nothing is pressed
    in that window. `own`: windows the tool opened and could not close, by title: they stop the
    tool too, and are named as the tool's own. A check that itself fails stops the tool too, and
    says so."""
    try:
        window = stranger(logic, names)
    except Exception as e:                  # noqa: BLE001 - nothing can be said about Logic's windows
        return "the windows could not be checked (%s: %s)" % (type(e).__name__, str(e)[:120])
    if not window:
        return None
    if any(window == title or window.startswith(title + ": ") for title in own):
        return "a window the tool opened could not be closed (%s)" % window
    return "a window the tool did not open is on screen (%s)" % window


def look(logic, name: str, labels: list[str], names: list[str] = (),
         assistant: bool = True) -> tuple[Looked, list[str], str | None]:
    """What Logic shows; the readings that could not be made, each as
    "the <reading> not read (<reason>)"; and why the reading stopped (`stopped_by`), or None.

    One reading failing does not stop the others. After each reading the windows are looked at
    (S3): a window the tool did not open stops the reading, and the readings not taken yet are
    among the failures, with that reason. So does a window the tool itself opened and could not
    close (`Looked.unclosed`), named as the tool's own. `names`: the projects that were open
    before the run, whose windows are no stranger, as in the check that precedes the run.

    `assistant` is False when the project's file shows no Mastering Assistant on the Stereo Out.
    The menu that shows it would switch it on, a change to a project the user has open, so it is
    not opened: the reading says "none in this project", and is no reading not made."""
    looked, missing = Looked(), []
    names = [*names, name]                  # the project of the run too, open before or not
    left = [what for what, _take, _keep in READINGS]
    for what, take, keep in READINGS:
        left.remove(what)
        if what == "Mastering Assistant" and not assistant:
            keep(looked, "none in this project")
        else:
            try:
                keep(looked, take(logic, name, labels, notes=looked.notes) if what == "volumes"
                     else take(logic, name))
            except Exception as e:             # noqa: BLE001 - named below, with its type: the others go on
                missing.append("the %s not read (%s: %s)" % (what, type(e).__name__, str(e)[:120]))
                looked.unclosed += [t for t in getattr(e, "left_open", ()) if t not in looked.unclosed]
            else:
                looked.made.append(what)
        stopped = stopped_by(logic, names, looked.unclosed)
        if stopped:
            missing += ["the %s not read (stopped: %s)" % (other, stopped) for other in left]
            return looked, missing, stopped
    return looked, missing, None
