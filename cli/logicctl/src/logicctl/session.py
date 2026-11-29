"""Logic as it is, and a project opened and closed under the safety rules of the design."""
from __future__ import annotations

import hashlib
import os
import subprocess
import threading
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from . import ax

START_SCREENS = ("Logic Pro", "Choose a Project")     # what Logic shows with no project open

DOCUMENTS = (
    "set AppleScript's text item delimiters to linefeed\n"
    'tell application id "com.apple.logic10"\n'
    'set out to ""\n'
    'repeat with d in documents\n'
    'set p to ""\n'
    'try\n'
    'set p to path of d as text\n'
    'end try\n'
    'set m to false\n'
    'try\n'
    'set m to modified of d as text\n'
    'end try\n'
    'set out to out & p & tab & m & linefeed\n'
    'end repeat\n'
    'return out\n'
    'end tell\n')


@dataclass
class Status:
    running: bool
    documents: list[tuple[str, bool]] = field(default_factory=list)    # (path, unsaved changes)
    question: str | None = None         # a window of Logic's that is no project's
    screen_locked: bool = False
    accessibility: bool = False
    error: str | None = None            # Logic runs but does not answer
    question_not_read: str | None = None    # why the question on screen could not be looked at


def open_documents() -> tuple[list[tuple[str, bool]], str | None]:
    """What Logic lists as open, and an error when it did not answer (None when it did)."""
    if ax.pid_of("Logic Pro") is None:
        return [], None
    rc, out, err = ax.apple(DOCUMENTS)
    if rc:
        return [], (err or "Logic did not answer").strip()[:160]
    documents = []
    for line in out.splitlines():
        if "\t" in line:
            path, changed = line.split("\t", 1)
            documents.append((path, changed.strip() == "true"))
    return documents, None


def one_text(form: str) -> str:
    """One Unicode form for a name: macOS hands a path back in another form than it was given
    (a decomposed one for accented and Greek letters)."""
    return unicodedata.normalize("NFC", form or "")


def same_path(one, other) -> bool:
    """Whether two paths name one project: symbolic links resolved, one Unicode form, and one
    letter case on a disk that does not tell cases apart (Logic may list a project under another
    case than it was given in). What is not there can only be compared by name."""
    try:
        return os.path.samefile(os.path.realpath(one), os.path.realpath(other))
    except OSError:
        return one_text(os.path.realpath(one)) == one_text(os.path.realpath(other))


def names_project(title: str, name: str) -> bool:
    """Whether a window title is the project's: the name alone, or "<name> - <what is shown>",
    in one Unicode form (macOS hands a title back in the other form than the name was given in)."""
    title, name = one_text(title), one_text(name)
    return title == name or title.startswith(name + " - ")


def project_window(logic, name: str):
    """The window of project <name>: its title is "<name> - <what is shown>"."""
    name = one_text(name)
    for window in logic.windows():
        title = one_text(window.title)
        if title == name or title.startswith(name + " - "):
            return window
    return None


def question(logic, names: list[str]) -> str | None:
    """The first window that is neither a project's, a help tag nor the start screen: its title
    and its words."""
    for window in logic.windows():
        title = one_text(window.title)
        if window.get("AXRole") == "AXHelpTag":
            continue
        if any(title == one_text(name) or title.startswith(one_text(name) + " - ") for name in names):
            continue
        if not names and title in START_SCREENS:
            continue
        words = " ".join(logic.texts(window)).strip()
        return (title + ": " if title else "") + (words or "no text")
    return None


def document_names(documents) -> list[str]:
    """The names of the projects in what Logic lists as open: their windows are titled with them.
    The check before the run and the check while the tool works both exempt them."""
    return [one_text(os.path.splitext(os.path.basename(path))[0]) for path, _changed in documents if path]


def stranger(logic, names, wait: float = 2.0) -> str | None:
    """S3, while the tool works: the first window that is none of these, as "title: words"; None
    when there is none. What the check before the run exempts (`question`, from `status`): the
    windows of the projects that were open before the run, each by its name in `names`
    (`document_names`), and Logic's start screens; and a help tag (the tooltip that follows the
    pointer). A window of a project that was not open before the run is named.

    A window that is closing does not count. It stays listed for an instant after the tool closed
    it, and its words go before it does: a window whose role cannot be read is gone, and one
    without words is looked at again for up to <wait> seconds and counts only when it is still
    there, without words."""
    names = [one_text(one) for one in names]
    silent: dict[tuple, float] = {}         # a window without words: when it was first seen so
    while True:
        now, listed = time.time(), set()
        for window in logic.windows():
            role = window.get("AXRole")
            if role is None or role == "AXHelpTag":
                continue                            # gone, or the tooltip that follows the pointer
            title = one_text(window.title)
            if any(names_project(title, one) for one in names) or title in START_SCREENS:
                continue                            # a project's own, or one of Logic's start screens
            key = (role, title)
            listed.add(key)
            words = " ".join(logic.texts(window)).strip()
            if words:
                return (title + ": " if title else "") + words
            silent.setdefault(key, now)
        silent = {key: seen for key, seen in silent.items() if key in listed}
        if not silent:
            return None
        stayed = [key for key, seen in silent.items() if now - seen >= wait]
        if stayed:
            return (stayed[0][1] + ": " if stayed[0][1] else "") + "no text"
        time.sleep(0.25)


def status() -> Status:
    """Logic as it is. Logic is never launched for this, and nothing is opened. Accessibility
    (AXIsProcessTrusted) needs no Logic: it is read whether or not Logic runs, so that a Mac where
    the app is not allowed is told so before anything launches Logic. When Logic runs but does not
    answer, the lines say which was not read (`error`, `question_not_read`)."""
    locked, trusted = ax.screen_locked(), bool(ax._is_trusted())
    if ax.pid_of("Logic Pro") is None:
        return Status(running=False, screen_locked=locked, accessibility=trusted)
    try:
        documents, error = open_documents()
    except ax.LogicError as e:                 # a hung AppleScript: Logic did not answer
        documents, error = [], str(e)
    state = Status(running=True, documents=documents, error=error, screen_locked=locked,
                   accessibility=trusted)
    try:
        logic = ax.Logic()
    except ax.LogicError as e:
        state.error = state.error or str(e)
        state.question_not_read = str(e)[:160]
        return state
    state.question = question(logic, document_names(documents))
    return state


def summary(state: Status) -> str:
    """The RESULT line of `status`, without the word RESULT."""
    if state.error:
        return "cannot tell what Logic has open: %s" % state.error
    if not state.running:
        return "Logic is not running"
    if state.question and not state.documents:
        return "Logic is running with a question on screen and no project it will name"
    unsaved = sum(1 for _path, changed in state.documents if changed)
    return "Logic running, %d project%s open, %d with unsaved changes" % (
        len(state.documents), "" if len(state.documents) == 1 else "s", unsaved)


def open_state(path) -> str:
    """'open', 'closed' or 'unknown': whether Logic has this project open."""
    documents, error = open_documents()
    if error:
        return "unknown"
    return "open" if any(p and same_path(p, path) for p, _changed in documents) else "closed"


def asked_state(path) -> tuple[str, str | None]:
    """(The state of a project as Logic tells it, and why Logic does not tell it.) The state is
    'open' when Logic has the project open and counts it as it was saved, 'changed' when it has
    it open with changes, 'closed', or 'unknown' when Logic does not say."""
    documents, error = open_documents()
    if error:
        return "unknown", error
    return next((("changed" if modified else "open") for p, modified in documents if p and same_path(p, path)),
                "closed"), None


def document_state(path) -> str:
    """The state of a project as Logic tells it (`asked_state`)."""
    return asked_state(path)[0]


def refusals(state: Status) -> list[str]:
    """Why no command may touch Logic now; empty when one may."""
    reasons = []
    if state.error:
        reasons.append("Logic is running but does not answer (%s)" % state.error)
    if state.screen_locked:
        reasons.append("the screen is locked")
    if not state.accessibility:                # whether or not Logic runs: `look` would launch it
        reasons.append("macOS does not let this app use accessibility")
    if state.question:
        reasons.append("Logic has a window of its own on screen (%s)" % state.question[:160])
    for path, changed in state.documents:
        if changed:
            reasons.append("Logic has %s open with unsaved changes" % (path or "a project never saved"))
    return reasons


def connect():
    """Logic through accessibility; launched when it is not running."""
    starting = ax.pid_of("Logic Pro") is None
    if starting:
        subprocess.run(["open", "-g", "-a", "Logic Pro"], check=True)
    return ax.Logic(wait=90 if starting else 0)


def _buttons(window):
    return ax.find_all(window, role="AXButton")


def save_prompt(logic):
    """Logic's "Do you want to save the changes made to the document …?" window, when it is up."""
    for window in logic.windows():
        if window.title and window.description != "alert":
            continue                        # the prompt is an untitled alert window
        if {"Save", "Cancel"} <= {button.title for button in _buttons(window)}:
            return window
    return None


def _answer_save_prompt(logic, start: str) -> bool:
    """Press the prompt's button whose title starts with <start> ("Don" or "Cancel"), if it is up."""
    prompt = save_prompt(logic)
    if prompt is None:
        return False
    for button in _buttons(prompt):
        if button.title.startswith(start):
            button.perform("AXPress")
            return True
    return False


def others_open(logic, path) -> list[str]:
    """The projects, other than this one, that Logic has open without changes and that are project
    folders (a `.logicx` is a folder). Logic's empty "Untitled" project is no folder on disk: not
    put back."""
    return [p for p, changed in logic.documents()
            if not changed and p and not same_path(p, path) and os.path.isdir(p)]


def open_project(logic, path) -> str:
    """Open a project in Logic and wait for its window. Returns the project's name.

    A question that is already on screen is left alone (the caller must have checked). One that
    Logic asks while opening, about another project, gets Cancel: things stay as they are."""
    path = os.path.abspath(path)
    name = one_text(os.path.basename(path)[: -len(".logicx")])
    subprocess.run(["open", "-a", "Logic Pro", path], check=True)

    def shown():
        if save_prompt(logic) is not None:
            _answer_save_prompt(logic, "Cancel")
            raise ax.LogicError("Logic asks whether to save another project: answer it, then rerun")
        if any(p and same_path(p, path) for p, _changed in logic.documents()):
            return project_window(logic, name)
        return None

    ax.wait_for(shown, "Logic to open %s" % name, 120)
    time.sleep(1.5)                        # Logic finishes laying the project out after its window
    return name


def close_without_saving(logic, path) -> bool:
    """Close the project without saving. A project Logic counts as changed gets a "save?" prompt;
    its "Don't Save" is pressed from here, for that one project. True when the tool asked Logic to
    close it and Logic says it is closed; False when Logic did not list the project: the tool
    closed nothing (open_project failed before anything was opened)."""
    number = next((i for i, (p, _changed) in enumerate(logic.documents(), 1)
                   if p and same_path(p, path)), None)
    if number is None:
        return False

    def ask_logic():
        ax.apple('tell application id "com.apple.logic10" to close document %d saving no' % number,
                 seconds=20)

    thread = threading.Thread(target=ask_logic, daemon=True)
    thread.start()
    deadline = time.time() + 30
    while thread.is_alive() and time.time() < deadline:
        _answer_save_prompt(logic, "Don")
        time.sleep(0.3)
    thread.join(35)
    # done only when Logic says "closed": `unknown` after the attempt is not "closed"
    ax.wait_for(lambda: open_state(path) == "closed" or None, "the project to close", 30)
    return True


def bundle_digest(path) -> str:
    """A digest of every file of a bundle: the same before and after means nothing was written."""
    digest = hashlib.sha256()
    for file in sorted(Path(path).rglob("*")):
        if file.is_file():
            digest.update(str(file.relative_to(path)).encode())
            with open(file, "rb") as handle:
                digest.update(hashlib.file_digest(handle, "sha256").digest())
    return digest.hexdigest()


def frontmost() -> str | None:
    rc, out, _err = ax.apple('tell application "System Events" to get name of '
                             'first process whose frontmost is true')
    return out.strip() if rc == 0 and out.strip() else None


def put_back(app: str | None) -> None:
    """The app that was in front before Logic was taken over, back in front."""
    if app and app != "Logic Pro":
        ax.apple('tell application "System Events" to set frontmost of '
                 '(first process whose name is %s) to true' % repr(app))


def reopen(paths: list[str]) -> None:
    """Open again, in the background, the projects that were open before ours replaced them."""
    for path in paths:
        if os.path.isdir(path):                  # a project folder, where it still is
            subprocess.run(["open", "-g", "-a", "Logic Pro", path], check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
