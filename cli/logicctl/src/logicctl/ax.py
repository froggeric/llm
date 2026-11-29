#!/usr/bin/env python3
"""Logic Pro's interface through macOS accessibility, from plain Python (no third-party packages).

Logic's own scripting (AppleScript) only opens, saves and closes projects. Its interface,
however, is exposed to the macOS accessibility API: regions, menu items, dialogs and plug-in
windows can be found, read and pressed. This is a small client for that API. Nothing here moves
the mouse or types: every action names an element and asks Logic to press it.

Where the code comes from: the core and the helpers were taken from the user's `logicax.py`
(the `tools/` folder of the oktodrop-glm project), the accessibility client of its finishing
pass, `logicfinish.py`. Step 1 of logicctl uses part of it. The rest is kept as it was for
step 4 (finish a song), unused until then: `Logic.window`, `Logic.project_window`,
`Logic.other_windows`, `Logic.open_document`, `lane`, `regions`, `select_region`, `region_menu`
and `menu_entry`.

The app that runs it (Terminal, or the app Claude Code runs in) must be allowed under
System Settings > Privacy & Security > Accessibility.
"""
import contextlib
import ctypes
import os
import re
import subprocess
import threading
import time

AS = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
CF = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
CG = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")

REF = ctypes.c_void_p
UTF8 = 0x08000100
TRUE = REF.in_dll(CF, "kCFBooleanTrue")
FALSE = REF.in_dll(CF, "kCFBooleanFalse")


class CGPoint(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


class CGSize(ctypes.Structure):
    _fields_ = [("w", ctypes.c_double), ("h", ctypes.c_double)]


def _fn(lib, name, restype, argtypes):
    f = getattr(lib, name)
    f.restype = restype
    f.argtypes = argtypes
    return f


_is_trusted = _fn(AS, "AXIsProcessTrusted", ctypes.c_bool, [])
_create_app = _fn(AS, "AXUIElementCreateApplication", REF, [ctypes.c_int])
_get_attr = _fn(AS, "AXUIElementCopyAttributeValue", ctypes.c_int32, [REF, REF, ctypes.POINTER(REF)])
_set_attr = _fn(AS, "AXUIElementSetAttributeValue", ctypes.c_int32, [REF, REF, REF])
_set_timeout = _fn(AS, "AXUIElementSetMessagingTimeout", ctypes.c_int32, [REF, ctypes.c_float])
_perform = _fn(AS, "AXUIElementPerformAction", ctypes.c_int32, [REF, REF])
_copy_actions = _fn(AS, "AXUIElementCopyActionNames", ctypes.c_int32, [REF, ctypes.POINTER(REF)])
_value_type = _fn(AS, "AXValueGetType", ctypes.c_uint32, [REF])
_value_get = _fn(AS, "AXValueGetValue", ctypes.c_bool, [REF, ctypes.c_uint32, REF])
_value_create = _fn(AS, "AXValueCreate", REF, [ctypes.c_uint32, REF])
_str_create = _fn(CF, "CFStringCreateWithCString", REF, [REF, ctypes.c_char_p, ctypes.c_uint32])
_str_len = _fn(CF, "CFStringGetLength", ctypes.c_long, [REF])
_str_cstr = _fn(CF, "CFStringGetCString", ctypes.c_bool, [REF, REF, ctypes.c_long, ctypes.c_uint32])
_arr_count = _fn(CF, "CFArrayGetCount", ctypes.c_long, [REF])
_arr_at = _fn(CF, "CFArrayGetValueAtIndex", REF, [REF, ctypes.c_long])
_bool_value = _fn(CF, "CFBooleanGetValue", ctypes.c_ubyte, [REF])
_num_get = _fn(CF, "CFNumberGetValue", ctypes.c_bool, [REF, ctypes.c_uint32, REF])
_num_create = _fn(CF, "CFNumberCreate", REF, [REF, ctypes.c_int, REF])
_type_id = _fn(CF, "CFGetTypeID", ctypes.c_ulong, [REF])
_session = _fn(CG, "CGSessionCopyCurrentDictionary", REF, [])
_dict_get = _fn(CF, "CFDictionaryGetValue", REF, [REF, REF])
TYPES = {n: _fn(lib, n + "GetTypeID", ctypes.c_ulong, [])()
         for n, lib in (("CFString", CF), ("CFBoolean", CF), ("CFNumber", CF), ("CFArray", CF),
                        ("AXUIElement", AS), ("AXValue", AS))}


def _cfstr(text):
    return _str_create(None, text.encode("utf-8"), UTF8)


class LogicError(Exception):
    """Logic's interface was not where or how this code expected it. The message is for the user."""


class AXError(Exception):
    def __init__(self, code, what):
        Exception.__init__(self, "accessibility error %d on %s" % (code, what))
        self.code = code


def _py(ref):
    """A CoreFoundation object as a Python value."""
    if not ref:
        return None
    kind = _type_id(ref)
    if kind == TYPES["AXUIElement"]:
        return El(ref)
    if kind == TYPES["CFString"]:
        buf = ctypes.create_string_buffer(4 * _str_len(ref) + 16)
        return buf.value.decode("utf-8", "replace") if _str_cstr(ref, buf, ctypes.sizeof(buf), UTF8) else None
    if kind == TYPES["CFBoolean"]:
        return bool(_bool_value(ref))
    if kind == TYPES["CFNumber"]:
        number = ctypes.c_double()
        _num_get(ref, 6, ctypes.byref(number))
        return number.value
    if kind == TYPES["CFArray"]:
        return [_py(_arr_at(ref, i)) for i in range(_arr_count(ref))]
    if kind == TYPES["AXValue"]:
        what = _value_type(ref)
        if what == 1:
            v = CGPoint()
            _value_get(ref, what, ctypes.byref(v))
            return (v.x, v.y)
        if what == 2:
            v = CGSize()
            _value_get(ref, what, ctypes.byref(v))
            return (v.w, v.h)
    return None


class _Pair(tuple):
    __slots__ = ()

    def __new__(cls, first, second):
        return tuple.__new__(cls, (first, second))


class Point(_Pair):
    """An (x, y) to set, as with a window's AXPosition."""


class Size(_Pair):
    """A (width, height) to set, as with a window's AXSize."""


def _to_cf(value):
    if isinstance(value, bool):
        return TRUE if value else FALSE
    if isinstance(value, str):
        return _cfstr(value)
    if isinstance(value, (int, float)):
        number = ctypes.c_double(float(value))
        return _num_create(None, 6, ctypes.byref(number))
    if isinstance(value, Size):
        v = CGSize(float(value[0]), float(value[1]))
        return _value_create(2, ctypes.byref(v))
    if isinstance(value, Point):
        v = CGPoint(float(value[0]), float(value[1]))
        return _value_create(1, ctypes.byref(v))
    if isinstance(value, El):
        return value.ref
    raise TypeError("cannot set %r" % (value,))


class El:
    """One element of Logic's interface."""

    __slots__ = ("ref",)

    def __init__(self, ref):
        self.ref = ref

    def __repr__(self):
        try:
            return "<%s %r>" % (self.role, (self.description or self.title)[:40])
        except AXError:
            return "<gone>"

    def attr(self, name):
        out = REF()
        err = _get_attr(self.ref, _cfstr(name), ctypes.byref(out))
        if err:
            raise AXError(err, name)
        return _py(out.value)

    def get(self, name, default=None):
        """Attribute value, or default when the element has none or is gone."""
        try:
            return self.attr(name)
        except AXError:
            return default

    def set(self, name, value):
        err = _set_attr(self.ref, _cfstr(name), _to_cf(value))
        if err:
            raise AXError(err, name)

    def perform(self, action):
        err = _perform(self.ref, _cfstr(action))
        if err:
            raise AXError(err, action)

    def actions(self):
        out = REF()
        if _copy_actions(self.ref, ctypes.byref(out)):
            return []
        return _py(out.value) or []

    @property
    def role(self):
        return self.get("AXRole")

    @property
    def description(self):
        return self.get("AXDescription") or ""

    @property
    def title(self):
        return self.get("AXTitle") or ""

    @property
    def position(self):
        return self.attr("AXPosition")

    @property
    def size(self):
        return self.attr("AXSize")


def children(el):
    try:
        return el.attr("AXChildren") or []
    except AXError:
        return []


def find(el, role=None, prefix="", where=None):
    """The first element at or below el whose role, description and where() match, else None.
    Elements that do not tell their role are passed over; the mixer is never looked into."""
    if el is None:
        return None
    el_role = el.get("AXRole")
    described = el.get("AXDescription") or ""
    if (role is None or el_role == role) and described.startswith(prefix) \
            and (where is None or where(el)):
        return el
    if described == "Mixer":
        return None
    for kid in children(el):
        hit = find(kid, role, prefix, where)
        if hit is not None:
            return hit
    return None


def find_all(el, role=None, prefix="", where=None, acc=None):
    if acc is None:
        acc = []
    if el is None:                # as find: no element is nothing found, not an error
        return acc
    el_role = el.get("AXRole")
    described = el.get("AXDescription") or ""
    if (role is None or el_role == role) and described.startswith(prefix) \
            and (where is None or where(el)):
        acc.append(el)
    if described != "Mixer":
        for kid in children(el):
            find_all(kid, role, prefix, where, acc)
    return acc


def norm(title):
    """A menu title without its trailing dots, so "Save" finds "Save…"."""
    return re.sub(r"[…\.]+$", "", title or "").strip()


def pid_of(name):
    out = subprocess.run(["pgrep", "-x", name], capture_output=True, text=True).stdout.split()
    return int(out[0]) if out else None


def screen_locked():
    info = _session()
    if not info:
        return False
    value = _dict_get(info, _cfstr("CGSSessionScreenIsLocked"))
    return bool(value) and _type_id(value) == TYPES["CFBoolean"] and bool(_bool_value(value))


def apple(script, seconds=None):
    """Run AppleScript; returns (exit code, output, error text)."""
    if seconds:
        script = "with timeout of %d seconds\n%s\nend timeout" % (seconds, script)
    try:
        r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True,
                           timeout=(seconds or 60) + 30)
    except subprocess.TimeoutExpired:
        raise LogicError("Logic did not answer AppleScript in time")
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def wait_for(probe, what, timeout=15.0, interval=0.3):
    """probe() until it returns a value; LogicError says what was waited for."""
    deadline = time.time() + timeout
    last = None
    while True:
        try:
            value = probe()
            if value:
                return value
        except AXError as e:
            last = e
        if time.time() > deadline:
            raise LogicError("gave up waiting for %s%s" % (what, " (%s)" % last if last else ""))
        time.sleep(interval)


def _press_later(el, action, box):
    """perform() in the calling thread's background; Logic blocks while a menu it shows is open."""
    try:
        el.perform(action)
    except AXError as e:
        box.append(str(e))


class Logic:
    """Logic Pro as seen through the accessibility API."""

    def __init__(self, wait=0.0):
        """Logic must be running; with <wait> seconds, a Logic that is still starting is waited for
        (it does not answer the accessibility API in its first seconds)."""
        deadline = time.time() + wait
        while True:
            pid = pid_of("Logic Pro")
            if pid is None:
                raise LogicError("Logic Pro is not running")
            if not _is_trusted():
                raise LogicError("macOS does not let this app use accessibility: allow it under "
                                 "System Settings > Privacy & Security > Accessibility")
            self.app = El(_create_app(pid))
            _set_timeout(self.app.ref, 10.0)
            try:
                self.app.attr("AXWindows")
                return
            except AXError as e:
                if time.time() > deadline:
                    raise LogicError("Logic is running but does not answer the accessibility API "
                                     "(%s)" % e)
                time.sleep(0.5)

    def windows(self):
        return self.app.attr("AXWindows") or []

    def main_window(self):
        """The app's main window: the one a menu press acts on. None when Logic names none."""
        return self.app.get("AXMainWindow")

    def window(self, title):
        """The window with exactly this title."""
        for w in self.windows():
            if w.title == title:
                return w
        return None

    def project_window(self, name):
        """The window of project <name>: its title is "<name> - <what is shown>"."""
        for w in self.windows():
            t = w.title
            if t == name or t.startswith(name + " - "):
                return w
        return None

    def other_windows(self, *titles):
        """Windows that are none of the projects and plain windows named here
        (a project's window is "<project> - <what is shown>"). A help tag, the tooltip that
        follows the pointer, is passed over: it is no window of Logic's own."""
        keep = [k for t in titles for k in (t if isinstance(t, (list, tuple)) else (t,))]
        out = []
        for w in self.windows():
            t = w.title
            if w.get("AXRole") == "AXHelpTag":
                continue
            if not any(t == k or t.startswith(k + " - ") for k in keep):
                out.append(w)
        return out

    def texts(self, window):
        out = []
        for e in find_all(window, role="AXStaticText"):
            value = e.get("AXValue")
            if isinstance(value, str) and value.strip():
                out.append(value)
        return out

    def frontmost(self):
        return bool(self.app.get("AXFrontmost"))

    def activate(self):
        if not self.frontmost():
            self.app.set("AXFrontmost", True)
            wait_for(self.frontmost, "Logic to come to the front", 5)

    def focus_tracks(self, window):
        """Give keyboard focus to the Tracks area of <window>, the project's own: another window
        may be a project of the user's, and is never touched. Logic offers its full menus only
        while it is the active app and that area has the focus; both are lost when another app is
        used."""
        area = find(window, role="AXScrollArea",
                    where=lambda e: any(k.role == "AXLayoutArea" for k in children(e)))
        if area is not None:
            area.set("AXFocused", True)
            return
        time.sleep(0.3)

    def come_forward(self, window):
        if not self.frontmost():
            self.activate()
        self.focus_tracks(window)

    def menu(self, path, window):
        """The menu item given as "Edit>Tempo>Apply Region Tempo to Project Tempo…", enabled.
        `window`: the project's window the menu acts on; the caller has seen to it that it is the
        app's main window, since a menu acts on whichever window is in front. Menus are rebuilt
        just after an operation, and shrink to a short list while another app is in front: Logic
        is brought forward, the Tracks area of that window is given the focus, and the item is
        asked for again until it is there."""
        parts = path.split(">")
        last = "not found"
        for attempt in range(8):
            menu = self.app.attr("AXMenuBar")
            item = None
            try:
                for i, part in enumerate(parts):
                    hit = [x for x in children(menu)
                           if x.role in ("AXMenuBarItem", "AXMenuItem") and norm(x.title) == norm(part)]
                    if not hit:
                        raise LookupError(part)
                    item = hit[0]
                    if i < len(parts) - 1:
                        subs = children(item)
                        if not subs:
                            raise LookupError(part)
                        menu = subs[0]
                if item.get("AXEnabled"):
                    return item
                last = "dimmed"
            except (LookupError, AXError) as e:
                last = str(e)
            if attempt == 0:
                self.come_forward(window)
            time.sleep(0.5)
        raise LogicError("Logic has no usable menu item %s (%s)" % (" › ".join(parts), last))

    def click_menu(self, path, window):
        """Press the menu item. `window`: the project's window the menu acts on (see `menu`)."""
        self.menu(path, window).perform("AXPress")

    def documents(self):
        """[(path, changed since its last save)] for the projects Logic has open."""
        rc, out, err = apple('tell application id "com.apple.logic10"\n'
                             'set out to ""\n'
                             'repeat with d in documents\n'
                             'set out to out & (path of d as text) & tab & (modified of d as text) & linefeed\n'
                             'end repeat\n'
                             'return out\n'
                             'end tell')
        if rc:
            raise LogicError("Logic did not say which projects are open: %s" % err)
        docs = []
        for line in out.splitlines():
            if "\t" in line:
                path, changed = line.split("\t", 1)
                docs.append((path, changed.strip() == "true"))
        return docs

    def open_document(self, path):
        """(number of this project among Logic's documents, 1-based; whether it has unsaved
        changes), or (None, None) when Logic does not have it open."""
        real = os.path.realpath(path)
        for i, (path_, changed) in enumerate(self.documents()):
            if os.path.realpath(path_) == real:
                return i + 1, changed
        return None, None


# ---- the Tracks area ----

def lane(window, track):
    """The part of one track that holds its regions. A track scrolled out of view is not in the
    interface at all, so the track lists are scrolled back to their top when it is missing."""
    found = find(window, role="AXLayoutArea",
                 where=lambda e: e.description.startswith("Track ") and ("“%s”" % track) in e.description)
    if found is not None:
        return found
    for bar in find_all(window, role="AXScrollBar"):
        size = bar.get("AXSize")
        if size and size[1] > size[0]:            # a vertical one
            bar.set("AXValue", 0.0)
    time.sleep(0.5)
    return find(window, role="AXLayoutArea",
                where=lambda e: e.description.startswith("Track ") and ("“%s”" % track) in e.description)


def regions(track_lane):
    return [k for k in children(track_lane) if k.role == "AXLayoutItem"]


def select_region(logic, window, track):
    """Select the one region on <track> (and nothing else); returns it."""
    track_lane = lane(window, track)
    if track_lane is None:
        raise LogicError("the Tracks area has no track named %r (it is hidden, or not there)" % track)
    found = regions(track_lane)
    if len(found) != 1:
        raise LogicError("expected one region on %r, found %d" % (track, len(found)))
    region = found[0]
    logic.click_menu("Edit>Select>Deselect All", window)
    region.set("AXSelected", True)

    def selected():
        now = lane(window, track)
        names = [x.description for x in (now.get("AXSelectedChildren") or [])] if now else []
        return names == [region.description]

    wait_for(selected, "the region on %r to be selected" % track, 10)
    return region


@contextlib.contextmanager
def region_menu(logic, name, region):
    """The region's context menu, open on screen. Inside the block, press one of its items."""
    failed = []
    thread = threading.Thread(target=_press_later, args=(region, "AXShowMenu", failed), daemon=True)
    thread.start()

    def opened():
        if failed:
            raise LogicError("Logic did not open the region's menu (%s)" % failed[0])
        return find(logic.project_window(name), role="AXMenu")

    menu = wait_for(opened, "the region's menu to open", 10)
    try:
        yield menu
    finally:
        if thread.is_alive():        # the menu is still up: leave it with Escape
            logic.activate()
            apple('tell application "System Events" to key code 53')
        thread.join(5)


def menu_entry(menu, title):
    """The item of an open menu with this title, directly in it or one submenu down."""
    want = norm(title)
    items = [x for x in children(menu) if x.role == "AXMenuItem"]
    for item in items:
        if norm(item.title) == want:
            return item
    for item in items:
        for sub in children(item):
            if sub.role == "AXMenu":
                hit = [x for x in children(sub) if x.role == "AXMenuItem" and norm(x.title) == want]
                if hit:
                    return hit[0]
    return None


def chords(window):
    """What the Chord track shows: one text per chord group, as Logic describes it. None when no
    Chord track is shown (it is hidden, or the window shows another view): Logic said nothing
    then, and an empty list would read as "no chords"."""
    if window is None:
        return None
    track_lane = find(window, role="AXLayoutArea", prefix="chord track")
    if track_lane is None:
        return None
    return [c.description.strip() for c in children(track_lane) if c.role == "AXLayoutItem"]


def tempo(window):
    """The project tempo Logic shows in its display."""
    for s in find_all(window, role="AXSlider"):
        if s.description == "Tempo":
            return s.get("AXValue")
    return None


def key_signature(window):
    for p in find_all(window, role="AXPopUpButton"):
        if p.description == "Key Signature":
            return p.get("AXValue")
    return None


def cycle(window):
    """(on, x, width) of the cycle region in the ruler, or None."""
    bar = find(window, role="AXLayoutItem", prefix="cycle region")
    if bar is None:
        return None
    x = bar.get("AXPosition") or (None, None)
    w = bar.get("AXSize") or (None, None)
    button = find(window, role="AXCheckBox", where=lambda e: e.description == "Cycle")
    return (bool(button and button.get("AXValue") == 1), x[0], w[0])
