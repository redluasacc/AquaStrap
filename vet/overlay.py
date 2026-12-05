"""AquaStrap's in-game control centre: a PS5-style dock summoned with F8.

Tk only hears keys while one of its own windows has focus, so the global watcher
polls the X11 keymap through libX11 (no extra Python packages); when that is
unavailable, F8 on the AquaStrap window still works.

The dock is painted on two floating glass cards (a control bar and, when open, a
settings sheet above it) whose rounded corners come from real X11 window shaping,
so the canvas can paint edge to edge without rounding artifacts.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import math
import queue
import threading
import time
import tkinter as tk

from theme import (
    INK,
    gradient_round_rect,
    load_icon,
    load_logo,
    mix,
    round_rect,
    tween,
)
from session_info import (SessionInfo, avatar_path, load_recent, place_icon,
                          read_session, remember, resolve)

# -- palette --------------------------------------------------------------
# Cool charcoal glass instead of saas-blue slabs; the only saturated hue is the
# focus blue, used like PlayStation uses it: sparingly, on state.
SHELL_TOP = "#1a1e26"
SHELL_BOTTOM = "#0a0c10"
GLASS_TOP = "#1e232c"
GLASS_BOTTOM = "#0c0f14"
TILE_TOP = "#232a35"
TILE_BOTTOM = "#161b23"
TILE_HOVER_TOP = "#313a47"
TILE_HOVER_BOTTOM = "#1e242e"
TILE_FOCUS_TOP = "#3a4a60"
TILE_FOCUS_BOTTOM = "#232d3b"
HAIRLINE = "#2a3039"
HAIRLINE_SOFT = "#20252d"
TEXT_HI = "#f5f8fc"
TEXT_MID = "#a6b0bd"
TEXT_LOW = "#858e9b"
ACCENT_BLUE = "#4d9dff"
ACCENT_SOFT = "#9ccdff"
ACCENT_DIM = "#2b6cb8"
DANGER = "#ff7b8f"

GLYPHS = {"settings": "⚙", "overlay": "◎", "close": "✕", "game": "▣", "launch": "▶"}

_SHAPE_BOUNDING = 0
_SHAPE_INPUT = 2
_SHAPE_SET = 0
_AVATAR = 42

_X_ERRORS = 0
_X_IO_ERRORS = 0
_GUARDED = False
_PREVIOUS_ERROR_HANDLER = 0
_PREVIOUS_IO_HANDLER = 0
# Display connections AquaStrap opened itself, so a fault on one of them can be
# told apart from a fault on Tk's own connection.
_OWN_DISPLAYS: set[int] = set()

_ERROR_CFUNC = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)
_IO_ERROR_CFUNC = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p)


def _count_x_error(display, event):
    """Count X errors on AquaStrap's connections and leave Tk's connection alone.

    Xlib's default handler calls exit() unconditionally, so a single bad request
    on an overlay connection would close AquaStrap with nothing in the terminal.
    """
    global _X_ERRORS
    if display is not None and int(display) in _OWN_DISPLAYS:
        _X_ERRORS += 1
        return 0
    if _PREVIOUS_ERROR_HANDLER:
        try:
            return _ERROR_CFUNC(_PREVIOUS_ERROR_HANDLER)(display, event)
        except Exception:
            return 0
    return 0


def _ignore_own_io_error(display):
    """Survive a broken overlay connection; every other connection keeps the
    handler that was installed before AquaStrap touched anything."""
    global _X_IO_ERRORS
    _X_IO_ERRORS += 1
    key = int(display) if display else 0
    if key in _OWN_DISPLAYS:
        _OWN_DISPLAYS.discard(key)
        return 0
    if _PREVIOUS_IO_HANDLER:
        try:
            return _IO_ERROR_CFUNC(_PREVIOUS_IO_HANDLER)(display)
        except Exception:
            return 1
    return 1


def _guard_x(x11) -> None:
    """Install both Xlib guards once per process.

    They only intercept faults on displays AquaStrap opened itself (the shaping
    and hotkey connections); Tk's display keeps whatever handler Tk installed.
    """
    global _GUARDED, _PREVIOUS_ERROR_HANDLER, _PREVIOUS_IO_HANDLER
    if _GUARDED:
        return
    _GUARDED = True
    try:
        x11.XSetErrorHandler.restype = ctypes.c_void_p
        x11.XSetErrorHandler.argtypes = [ctypes.c_void_p]
        _PREVIOUS_ERROR_HANDLER = x11.XSetErrorHandler(
            ctypes.cast(_X_ERROR_HANDLER, ctypes.c_void_p)) or 0
        x11.XSetIOErrorHandler.restype = ctypes.c_void_p
        x11.XSetIOErrorHandler.argtypes = [ctypes.c_void_p]
        _PREVIOUS_IO_HANDLER = x11.XSetIOErrorHandler(
            ctypes.cast(_X_IO_HANDLER, ctypes.c_void_p)) or 0
    except Exception:
        pass


# Keep the callbacks alive: Xlib stores the bare function pointers.
_X_ERROR_HANDLER = _ERROR_CFUNC(_count_x_error)
_X_IO_HANDLER = _IO_ERROR_CFUNC(_ignore_own_io_error)


class _QuietX:
    """Run X requests with protocol errors swallowed.

    Xlib's default handler calls exit(), so a window that Tk destroys while a
    shape request is queued would take AquaStrap down with it. The previous
    handler is restored after XSync has delivered any errors.
    """

    def __init__(self, x11, display):
        self.x11 = x11
        self.display = display
        self.previous = 0
        self.installed = False
        self.before = _X_ERRORS

    def __enter__(self):
        try:
            self.x11.XSetErrorHandler.restype = ctypes.c_void_p
            self.x11.XSetErrorHandler.argtypes = [ctypes.c_void_p]
            previous = self.x11.XSetErrorHandler(
                ctypes.cast(_X_ERROR_HANDLER, ctypes.c_void_p))
            self.previous = previous or 0
            self.installed = True
        except Exception:
            self.installed = False
        return self

    def __exit__(self, *_exc):
        try:
            self.x11.XSync.restype = ctypes.c_int
            self.x11.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
            self.x11.XSync(self.display, 0)
        except Exception:
            pass
        if self.installed:
            try:
                self.x11.XSetErrorHandler(self.previous)
            except Exception:
                pass
        return False

    @property
    def errors(self) -> int:
        return _X_ERRORS - self.before


def _shorten(text: str, limit: int) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _thin(text: str) -> str:
    """Letter-spaced caps, the way premium game UIs track their eyebrows."""
    return "\u2009".join(text.upper())


def round_rect_points(x1, y1, x2, y2, radius) -> list[float]:
    """Corner points of a rounded rectangle, in the shape round_rect draws."""
    radius = max(0, min(radius, (x2 - x1) / 2, (y2 - y1) / 2))
    return [
        x1 + radius, y1, x2 - radius, y1,
        x2, y1, x2, y1 + radius,
        x2, y2 - radius, x2, y2,
        x2 - radius, y2, x1 + radius, y2,
        x1, y2, x1, y2 - radius,
        x1, y1 + radius, x1, y1,
    ]


def _rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


# -- motion ---------------------------------------------------------------
def _ease_out_cubic(t: float) -> float:
    return 1.0 - (1.0 - t) ** 3


def _ease_in_out(t: float) -> float:
    return t * t * (3.0 - 2.0 * t)


def _ease_out_back(t: float, overshoot: float = 1.42) -> float:
    t -= 1.0
    return 1.0 + t * t * ((overshoot + 1.0) * t + overshoot)


# -- type -----------------------------------------------------------------
_DISPLAY_WANTED = (
    "SST", "SF Pro Display", "Google Sans Flex", "Space Grotesk",
    "Inter 18pt", "Adwaita Sans", "DejaVu Sans",
)
_TEXT_WANTED = ("Inter 18pt", "Google Sans Flex", "Adwaita Sans", "DejaVu Sans")
_FAMILY_CACHE: dict[tuple[str, ...], str] = {}
_AVAILABLE: set[str] | None = None


def _families(widget) -> set[str]:
    global _AVAILABLE
    if _AVAILABLE is None:
        try:
            from tkinter import font as tkfont

            _AVAILABLE = {name.strip() for name in tkfont.families(widget)}
        except Exception:
            _AVAILABLE = set()
    return _AVAILABLE


def _family(widget, wanted: tuple[str, ...]) -> str:
    chosen = _FAMILY_CACHE.get(wanted)
    if chosen is not None:
        return chosen
    available = _families(widget)
    chosen = next((name for name in wanted if name in available), "TkDefaultFont")
    _FAMILY_CACHE[wanted] = chosen
    return chosen


# -- X11 window shaping ---------------------------------------------------
def _open_x11():
    """Display handle plus the two libraries used for shaping, or None."""
    try:
        x11 = ctypes.CDLL(ctypes.util.find_library("X11"))
        xext = ctypes.CDLL(ctypes.util.find_library("Xext"))
    except (OSError, TypeError):
        return None
    try:
        x11.XOpenDisplay.restype = ctypes.c_void_p
        x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
        display = x11.XOpenDisplay(None)
    except Exception:
        return None
    if not display:
        return None
    _guard_x(x11)
    _OWN_DISPLAYS.add(int(display))
    return x11, xext, display


class _XRectangle(ctypes.Structure):
    _fields_ = [
        ("x", ctypes.c_short),
        ("y", ctypes.c_short),
        ("width", ctypes.c_ushort),
        ("height", ctypes.c_ushort),
    ]


def _round_spans(width: int, height: int, radius: float) -> list[int]:
    """Left inset for every scanline of a rounded rectangle."""
    radius = max(0.0, min(radius, width / 2, height / 2))
    insets = []
    for y in range(height):
        cy = y + 0.5
        if cy < radius:
            dy = radius - cy
            inset = radius - math.sqrt(max(0.0, radius * radius - dy * dy))
        elif cy > height - radius:
            dy = cy - (height - radius)
            inset = radius - math.sqrt(max(0.0, radius * radius - dy * dy))
        else:
            inset = 0.0
        insets.append(max(0, min(width // 2, int(math.ceil(inset)))))
    return insets


def _window_stack(x11, display, window: int) -> list[int]:
    """A toplevel plus Tk's outer wrapper, which is what shows the square corners."""
    stack = [window]
    try:
        x11.XQueryTree.restype = ctypes.c_int
        x11.XQueryTree.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong),
            ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.POINTER(ctypes.c_ulong)),
            ctypes.POINTER(ctypes.c_uint),
        ]
        root = ctypes.c_ulong()
        parent = ctypes.c_ulong()
        children = ctypes.POINTER(ctypes.c_ulong)()
        count = ctypes.c_uint()
        status = x11.XQueryTree(display, window, ctypes.byref(root),
                                ctypes.byref(parent), ctypes.byref(children),
                                ctypes.byref(count))
        if children:
            x11.XFree.argtypes = [ctypes.c_void_p]
            x11.XFree(children)
        if status and parent.value and parent.value != root.value:
            stack.append(parent.value)
    except Exception:
        pass
    return stack


def _window_size(x11, display, window: int):
    """Geometry of an X window, or None when it no longer exists."""
    try:
        x11.XGetGeometry.restype = ctypes.c_int
        x11.XGetGeometry.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong),
            ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_uint),
            ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_uint),
        ]
        root = ctypes.c_ulong()
        x = ctypes.c_int()
        y = ctypes.c_int()
        width = ctypes.c_uint()
        height = ctypes.c_uint()
        border = ctypes.c_uint()
        depth = ctypes.c_uint()
        if x11.XGetGeometry(display, window, ctypes.byref(root), ctypes.byref(x),
                            ctypes.byref(y), ctypes.byref(width), ctypes.byref(height),
                            ctypes.byref(border), ctypes.byref(depth)):
            return width.value, height.value
    except Exception:
        pass
    return None


def _shape_regions(widget, width: int, height: int, regions) -> bool:
    """Clip a mapped toplevel (and its wrapper) to a union of rounded rectangles.

    ``regions`` holds ``(top, bottom, radius)`` triples in window coordinates so
    the dock can be two separate floating cards with a real gap between them.
    """
    opened = _open_x11()
    if opened is None:
        return False
    x11, xext, display = opened
    try:
        window = int(widget.winfo_id())
        rows = []
        for top, bottom, radius in regions:
            top = max(0, int(top))
            bottom = min(height, int(bottom))
            if bottom <= top:
                continue
            for offset, inset in enumerate(_round_spans(width, bottom - top, radius)):
                rows.append((inset, top + offset, width - 2 * inset))
        if not rows:
            return False
        rectangles = (_XRectangle * len(rows))()
        for index, (x, y, span) in enumerate(rows):
            rectangles[index].x = x
            rectangles[index].y = y
            rectangles[index].width = max(0, span)
            rectangles[index].height = 1
        xext.XShapeCombineRectangles.restype = None
        xext.XShapeCombineRectangles.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int,
            ctypes.c_int, ctypes.POINTER(_XRectangle), ctypes.c_int, ctypes.c_int,
            ctypes.c_int,
        ]
        shaped = False
        with _QuietX(x11, display) as quiet:
            for target in _window_stack(x11, display, window):
                if target != window:
                    # Tk's wrapper keeps the square background; only shape it
                    # once it has caught up with the toplevel's new size.
                    size = _window_size(x11, display, target)
                    if size is not None and size != (width, height):
                        continue
                xext.XShapeCombineRectangles(display, target, _SHAPE_BOUNDING, 0, 0,
                                             rectangles, len(rows), _SHAPE_SET, 0)
                shaped = True
        return shaped and quiet.errors == 0
    except Exception:
        return False
    finally:
        _OWN_DISPLAYS.discard(int(display))
        try:
            x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
            x11.XCloseDisplay(display)
        except Exception:
            pass


def _shape_round(widget, width: int, height: int, radius: float) -> bool:
    """Clip a mapped toplevel to a single rounded rectangle."""
    return _shape_regions(widget, width, height, [(0, height, radius)])


def _click_through(widget) -> bool:
    """Empty input shape so clicks land on the game underneath."""
    opened = _open_x11()
    if opened is None:
        return False
    x11, xext, display = opened
    try:
        xext.XShapeCombineRectangles.restype = None
        xext.XShapeCombineRectangles.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int,
            ctypes.c_int, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        ]
        with _QuietX(x11, display) as quiet:
            for target in _window_stack(x11, display, int(widget.winfo_id())):
                xext.XShapeCombineRectangles(display, target, _SHAPE_INPUT,
                                             0, 0, None, 0, _SHAPE_SET, 0)
        return quiet.errors == 0
    except Exception:
        return False
    finally:
        _OWN_DISPLAYS.discard(int(display))
        try:
            x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
            x11.XCloseDisplay(display)
        except Exception:
            pass


class X11Hotkey:
    """Rising-edge watcher for one key, read straight from the X11 keymap."""

    def __init__(self, keysym: str = "F8", pressed=None):
        self.pressed = pressed
        self.active = False
        self._lib = None
        self._display = None
        self._keycode = 0
        self._was_down = False
        self._widget = None
        self._job = None
        try:
            self._open(keysym)
        except Exception:
            self.active = False

    def _open(self, keysym: str) -> None:
        library = ctypes.util.find_library("X11")
        if not library:
            raise OSError("libX11 not found")
        lib = ctypes.CDLL(library)
        lib.XOpenDisplay.restype = ctypes.c_void_p
        lib.XOpenDisplay.argtypes = [ctypes.c_char_p]
        lib.XStringToKeysym.restype = ctypes.c_ulong
        lib.XStringToKeysym.argtypes = [ctypes.c_char_p]
        lib.XKeysymToKeycode.restype = ctypes.c_ubyte
        lib.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        lib.XQueryKeymap.restype = ctypes.c_int
        lib.XQueryKeymap.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        lib.XCloseDisplay.argtypes = [ctypes.c_void_p]
        display = lib.XOpenDisplay(None)
        if not display:
            raise OSError("no X display")
        code = lib.XKeysymToKeycode(display, lib.XStringToKeysym(keysym.encode()))
        if not code:
            lib.XCloseDisplay(display)
            raise OSError(f"{keysym} is not on the keymap")
        _guard_x(lib)
        _OWN_DISPLAYS.add(int(display))
        self._lib, self._display, self._keycode = lib, display, code
        self.active = True

    def start(self, widget: tk.Misc) -> bool:
        if not self.active or self._display is None:
            return False
        self._widget = widget
        self._poll()
        return True

    def stop(self) -> None:
        job, self._job = self._job, None
        if job is not None and self._widget is not None:
            try:
                self._widget.after_cancel(job)
            except tk.TclError:
                pass
        display, self._display = self._display, None
        if display:
            _OWN_DISPLAYS.discard(int(display))
        if display and self._lib is not None:
            try:
                self._lib.XCloseDisplay.argtypes = [ctypes.c_void_p]
                self._lib.XCloseDisplay(display)
            except Exception:
                pass
        self._widget = None
        self.active = False

    def _poll(self) -> None:
        self._job = None
        if self._display is None or self._widget is None:
            return
        down = self._was_down
        try:
            buffer = ctypes.create_string_buffer(32)
            if self._lib.XQueryKeymap(self._display, buffer):
                down = bool(buffer.raw[self._keycode >> 3] & (1 << (self._keycode & 7)))
        except Exception:
            down = self._was_down
        if down and not self._was_down:
            self._was_down = True
            if self.pressed is not None:
                try:
                    self.pressed()
                except Exception:
                    pass
        elif not down:
            self._was_down = False
        try:
            self._job = self._widget.after(70, self._poll)
        except tk.TclError:
            self._job = None


class WatermarkOverlay(tk.Toplevel):
    """Small AquaStrap badge that floats over the game and ignores clicks."""

    SIZE = 68
    MARGIN = 24
    RADIUS = 20

    def __init__(self, master):
        super().__init__(master)
        self.withdraw()
        try:
            self.overrideredirect(True)
        except tk.TclError:
            pass
        self.configure(bg=INK)
        for option, value in (("-topmost", True), ("-alpha", 0.92)):
            try:
                self.attributes(option, value)
            except tk.TclError:
                pass
        self.canvas = tk.Canvas(self, width=self.SIZE, height=self.SIZE, bg=INK,
                                highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        gradient_round_rect(self.canvas, 1, 1, self.SIZE - 1, self.SIZE - 1, self.RADIUS,
                            SHELL_TOP, SHELL_BOTTOM, tags="ui")
        round_rect(self.canvas, 1.5, 1.5, self.SIZE - 1.5, self.SIZE - 1.5, self.RADIUS,
                   fill="", outline=HAIRLINE, width=1, tags="ui")
        self.canvas.create_line(14, 2, self.SIZE - 14, 2, fill="#39414d", tags="ui")
        self.canvas.create_oval(14, 14, self.SIZE - 14, self.SIZE - 14,
                                fill=mix(SHELL_TOP, ACCENT_BLUE, 0.10), outline="", tags="ui")
        self._logo = load_logo(38)
        if self._logo is not None:
            self.canvas.create_image(self.SIZE / 2, self.SIZE / 2, image=self._logo, tags="ui")
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        x = max(0, screen_width - self.SIZE - self.MARGIN)
        y = max(0, screen_height - self.SIZE - self.MARGIN)
        self.geometry(f"{self.SIZE}x{self.SIZE}+{x}+{y}")
        self.deiconify()
        self._shape_ok = True
        self._shape_job = None
        self._shape_tries = 0
        self._schedule_shape(25)

    def _schedule_shape(self, delay: int) -> None:
        if self._shape_job is not None or not self._shape_ok:
            return
        try:
            self._shape_job = self.after(delay, self._shape)
        except tk.TclError:
            self._shape_job = None

    def _shape(self) -> None:
        self._shape_job = None
        if not self._shape_ok:
            return
        try:
            if not self.winfo_exists() or not self.winfo_ismapped():
                self._shape_tries += 1
                if self._shape_tries < 6:
                    self._schedule_shape(40)
                return
        except tk.TclError:
            return
        if _shape_round(self, self.SIZE, self.SIZE, self.RADIUS):
            _click_through(self)
        else:
            self._shape_ok = False

    def close(self) -> None:
        self._shape_ok = False
        job, self._shape_job = self._shape_job, None
        if job is not None:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass
        try:
            self.destroy()
        except tk.TclError:
            pass


class AquaOverlay(tk.Toplevel):
    """PS5-style control centre: a shelf of recent experiences plus an overlay sheet."""

    WIDTH = 860
    BAR_H = 288
    PANEL_H = 292
    GAP = 10
    MARGIN = 26
    PAD = 24
    RADIUS = 26
    PANEL_RADIUS = 24
    TILE_RADIUS = 18
    TILE_GAP = 14
    TILE_COUNT = 5
    TILE_H = 156

    ROWS = (
        ("Session timer", "Elapsed time in the dock", "overlay_timer"),
        ("Button labels", "Captions on each experience tile", "overlay_labels"),
        ("Stay on top", "Float above the game window", "overlay_topmost"),
        ("Watermark", "Small badge in the corner", "overlay_watermark"),
        ("Goodbye card", "Farewell when a session ends", "overlay_goodbye"),
    )

    def __init__(self, master, *, session_start=None, settings=None, is_running=None,
                 on_close=None, on_watermark=None, on_join=None):
        super().__init__(master)
        self.withdraw()
        try:
            self.overrideredirect(True)
        except tk.TclError:
            pass
        self.configure(bg=INK)
        self._session_start = session_start
        self._settings = settings
        self._is_running = is_running
        self._was_running = bool(is_running()) if is_running is not None else False
        self._watch_job = None
        self.on_close = on_close
        self.on_watermark = on_watermark
        self.on_join = on_join
        self._recent = load_recent()
        self._items: list[dict] = []
        self._covers: dict[int, object] = {}
        self._cover_jobs: set[int] = set()
        self._cover_queue: queue.SimpleQueue = queue.SimpleQueue()
        self._actions: dict[str, tuple[int, int]] = {}
        self._tile_size: tuple[int, int] = (150, self.TILE_H)
        self._notice: str | None = None
        self._expanded = False
        self._labels = True
        self._timer = True
        self._tiles: dict[str, dict] = {}
        self._switches: dict[str, dict] = {}
        self._values: dict[str, float] = {}
        self._jobs: dict[str, str] = {}
        self._backdrops: dict[tuple, object] = {}
        self._sprites: dict[tuple, object] = {}
        self._focus_key: str | None = None
        self._closing = False
        self._stagger = True
        self._timer_job = None
        self._session_job = None
        self._goodbye_job = None
        self._goodbye_mode = False
        self._goodbye_done = False
        self._status_item: int | None = None
        self._clock_item: int | None = None
        self._date_item: int | None = None
        self._live_item: int | None = None
        self._session = SessionInfo()
        self._session_key: tuple[int | None, int | None, int | None] | None = None
        self._name_queue: queue.SimpleQueue = queue.SimpleQueue()
        self._resolving = False
        self._avatar_photo = None
        self._avatar_user: int | None = None
        self._avatar_queue: queue.SimpleQueue = queue.SimpleQueue()
        self._logo = None
        self._alpha_ok = True
        self._shape_ok = True
        self._shape_size: tuple[int, int] | None = None
        self._shape_job = None
        self._shell_width = self.WIDTH
        self._shell_height = self.BAR_H
        self._painted: tuple[int, int] | None = None
        try:
            self.attributes("-alpha", 0.0)
        except tk.TclError:
            self._alpha_ok = False
        self._apply_topmost()
        self.canvas = tk.Canvas(self, bg=INK, highlightthickness=0, bd=0,
                                width=self.WIDTH, height=self.BAR_H)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", self._on_configure)
        self.bind("<Escape>", lambda _event: self.close())
        self.bind("<Left>", lambda _event: self._move_focus(-1))
        self.bind("<Right>", lambda _event: self._move_focus(1))
        self.bind("<Tab>", lambda _event: self._move_focus(1 if not _event.state & 1 else -1))
        self.bind("<Return>", self._activate_focus)
        self.bind("<KP_Enter>", self._activate_focus)
        self.bind("<space>", self._activate_focus)
        self.bind("<Destroy>", self._on_destroy, add="+")
        self.protocol("WM_DELETE_WINDOW", self.close)
        self._place()
        self.deiconify()
        # No focus_force/GrabKeyboard: taking focus from a Wine game can stall its
        # input loop, which makes Sober consider the instance frozen and kill it.
        try:
            self.lift()
        except tk.TclError:
            pass
        self._tick()
        self._watch()
        self._poll_session()
        self.after(30, self._intro)
        self.after(40, self._shape_window)

    # -- type -------------------------------------------------------------
    def _font(self, size: int, *, bold: bool = False, display: bool = False):
        family = _family(self, _DISPLAY_WANTED if display else _TEXT_WANTED)
        return (family, size, "bold" if bold else "normal")

    # -- animation --------------------------------------------------------
    def _cancel(self, key: str) -> None:
        job = self._jobs.pop(key, None)
        if job is not None:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass

    def _tween_to(self, key: str, target: float, duration: float, apply,
                  ease=_ease_out_cubic, delay: float = 0.0, done=None) -> None:
        """Animate one channel towards ``target`` from wherever it currently is."""
        self._cancel(key)

        def begin() -> None:
            if self._closing:
                return
            origin = self._values.get(key, target)
            started = time.monotonic()

            def frame() -> None:
                if self._closing:
                    return
                p = min(1.0, (time.monotonic() - started) / max(0.001, duration))
                value = origin + (target - origin) * ease(p)
                self._values[key] = value
                try:
                    apply(value)
                except tk.TclError:
                    return
                if p < 1.0:
                    self._jobs[key] = self.after(15, frame)
                else:
                    self._values[key] = target
                    self._jobs.pop(key, None)
                    if done is not None:
                        done()

            frame()

        if delay > 0:
            self._jobs[key] = self.after(int(delay * 1000), begin)
        else:
            begin()

    # -- window -----------------------------------------------------------
    def _apply_topmost(self, remap: bool = False) -> None:
        enabled = bool(getattr(self._settings, "overlay_topmost", True)) if self._settings else True
        try:
            if remap:
                # X11 keeps reporting the old value until an override-redirect
                # window is remapped, so re-show it with the new stacking hint.
                self.withdraw()
                self.attributes("-topmost", 1 if enabled else 0)
                self.deiconify()
                self.lift()
            else:
                self.attributes("-topmost", 1 if enabled else 0)
        except tk.TclError:
            pass

    def _height_target(self) -> int:
        height = self.BAR_H + (self.PANEL_H + self.GAP if self._expanded else 0)
        return min(height, max(self.BAR_H, self.winfo_screenheight() - self.MARGIN * 2))

    def _set_geometry(self, height: int) -> None:
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        width = min(self.WIDTH, max(420, screen_width - 48))
        height = max(self.BAR_H, height)
        self._shell_width = width
        self._shell_height = height
        x = max(0, (screen_width - width) // 2)
        y = max(0, screen_height - height - self.MARGIN)
        try:
            self.geometry(f"{width}x{height}+{x}+{y}")
        except tk.TclError:
            pass

    def _place(self) -> None:
        self._set_geometry(self._height_target())
        try:
            self.update_idletasks()
        except tk.TclError:
            pass

    def _regions(self, height: int) -> list[tuple[int, int, float]]:
        bar_top = height - self.BAR_H
        regions = [(bar_top, height, self.RADIUS)]
        panel_bottom = bar_top - self.GAP
        if panel_bottom > 24:
            regions.insert(0, (panel_bottom - self.PANEL_H, panel_bottom, self.PANEL_RADIUS))
        return regions

    def _shape_window(self) -> None:
        self._shape_job = None
        if self._closing or not self._shape_ok:
            return
        try:
            if not self.winfo_exists() or not self.winfo_ismapped():
                return
            width, height = self.winfo_width(), self.winfo_height()
        except tk.TclError:
            return
        if width < 4 or height < 4 or (width, height) == self._shape_size:
            return
        self._shape_size = (width, height)
        if not _shape_regions(self, width, height, self._regions(height)):
            self._shape_ok = False

    def _request_shape(self) -> None:
        """Coalesce the bursts of Configure events into one shape request."""
        if self._closing or not self._shape_ok or self._shape_job is not None:
            return
        try:
            self._shape_job = self.after(16, self._shape_window)
        except tk.TclError:
            self._shape_job = None

    def _on_destroy(self, event=None) -> None:
        if event is not None and event.widget is not self:
            return
        self._closing = True
        self._stop_timer()
        self._stop_watch()
        self._stop_session()
        for key in list(self._jobs):
            self._cancel(key)
        for job in (self._shape_job, self._goodbye_job):
            if job is not None:
                try:
                    self.after_cancel(job)
                except tk.TclError:
                    pass
        self._shape_job = None
        self._goodbye_job = None
        jobs = getattr(self, "_tween_jobs", {})
        for job in list(jobs.values()):
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass
        jobs.clear()

    def _intro(self) -> None:
        """Slide the whole card up out of the screen edge while it fades in."""
        if self._closing:
            return
        try:
            self.update_idletasks()
        except tk.TclError:
            return
        self._set_geometry(self._height_target())

        def apply(p: float) -> None:
            if self._closing:
                return
            height = self._shell_height
            screen_height = self.winfo_screenheight()
            x = max(0, (self.winfo_screenwidth() - self._shell_width) // 2)
            y = max(0, screen_height - height - self.MARGIN) + int(round(16 * (1.0 - p)))
            try:
                self.geometry(f"{self._shell_width}x{height}+{x}+{y}")
                if self._alpha_ok:
                    self.attributes("-alpha", max(0.0, min(0.975, 0.975 * p)))
            except tk.TclError:
                self._alpha_ok = False

        self._tween_to("intro", 1.0, 0.42, apply, _ease_out_cubic)
        self.after(150, self._reveal_tiles)

    def _reveal_tiles(self) -> None:
        if self._closing:
            return
        for index, item in enumerate(self._items):
            key = item["key"]
            self._tween_to(f"reveal:{key}", 1.0, 0.44,
                           lambda _value, name=key: self._apply_tile(name),
                           _ease_out_back, delay=index * 0.055)

    def close(self) -> None:
        if self._closing:
            return
        self._closing = True
        self._stop_timer()
        self._stop_watch()
        self._stop_session()
        for key in list(self._jobs):
            self._cancel(key)
        shape_job, self._shape_job = self._shape_job, None
        if shape_job is not None:
            try:
                self.after_cancel(shape_job)
            except tk.TclError:
                pass
        job, self._goodbye_job = self._goodbye_job, None
        if job is not None:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass
        callback, self.on_close = self.on_close, None
        try:
            self.destroy()
        except tk.TclError:
            pass
        if callback is not None:
            try:
                callback()
            except Exception:
                pass

    # -- backdrops --------------------------------------------------------
    def _backdrop(self, width: int, height: int, top: str, bottom: str, glow: str,
                  key: str):
        """A soft mesh gradient with a whisper of film grain, rendered once."""
        cache_key = (width, height, key)
        if cache_key in self._backdrops:
            return self._backdrops[cache_key]
        photo = self._render_backdrop(width, height, top, bottom, glow)
        if photo is not None:
            self._backdrops[cache_key] = photo
        return photo

    def _render_backdrop(self, width: int, height: int, top: str, bottom: str, glow: str):
        if width < 16 or height < 16:
            return None
        try:
            from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageTk
        except Exception:
            return None
        scale = 2
        wide, tall = width * scale, height * scale
        start, end = _rgb(top), _rgb(bottom)
        ramp = Image.new("RGB", (1, tall))
        ramp.putdata([
            tuple(int(round(start[c] + (end[c] - start[c]) * (row / max(1, tall - 1)) ** 1.12))
                  for c in range(3))
            for row in range(tall)
        ])
        card = ramp.resize((wide, tall), Image.BILINEAR)
        mask = Image.new("L", (wide, tall), 0)
        # A blurred ellipse rather than a radial ramp: the glow reaches zero
        # inside its own square, so its boundary never shows as a seam.
        stamp = Image.new("L", (256, 256), 0)
        ImageDraw.Draw(stamp).ellipse([60, 60, 196, 196], fill=255)
        stamp = stamp.filter(ImageFilter.GaussianBlur(14))
        for cx, cy, spread, strength in ((0.16, -0.08, 1.05, 0.34), (0.94, 1.02, 1.25, 0.24)):
            size = max(8, int(max(wide, tall) * spread))
            bloom = stamp.point(lambda value, s=strength: int(value * s))
            bloom = bloom.resize((size, size), Image.BICUBIC)
            layer = Image.new("L", (wide, tall), 0)
            layer.paste(bloom, (int(wide * cx) - size // 2, int(tall * cy) - size // 2))
            mask = ImageChops.add(mask, layer)
        card = Image.composite(Image.new("RGB", (wide, tall), _rgb(glow)), card, mask)
        noise = Image.effect_noise((wide, tall), 16)
        card = Image.blend(card, Image.merge("RGB", (noise, noise, noise)), 0.032)
        try:
            return ImageTk.PhotoImage(card.resize((width, height), Image.LANCZOS))
        except Exception:
            return None

    def _tile_sprite(self, width: float, height: float, radius: float,
                     top: str, bottom: str, rim: str):
        """Antialiased tile face: gradient, hairline and a whisper of top sheen."""
        key = (int(round(width)), int(round(height)), top, bottom, rim)
        cached = self._sprites.get(key)
        if cached is not None:
            return cached
        try:
            from PIL import Image, ImageDraw, ImageTk
        except Exception:
            return None
        scale = 2
        wide, tall = key[0] * scale, key[1] * scale
        if wide < 8 or tall < 8:
            return None
        start, end = _rgb(top), _rgb(bottom)
        ramp = Image.new("RGB", (1, tall))
        ramp.putdata([
            tuple(int(round(start[c] + (end[c] - start[c]) * (row / max(1, tall - 1)) ** 1.05))
                  for c in range(3))
            for row in range(tall)
        ])
        face = ramp.resize((wide, tall), Image.BILINEAR)
        image = Image.new("RGBA", (wide, tall), (0, 0, 0, 0))
        mask = Image.new("L", (wide, tall), 0)
        ImageDraw.Draw(mask).rounded_rectangle(
            [0, 0, wide - 1, tall - 1], radius=radius * scale, fill=255)
        image.paste(face, (0, 0), mask)
        hair = max(1, scale // 2)
        ImageDraw.Draw(image).rounded_rectangle(
            [hair, hair, wide - 1 - hair, tall - 1 - hair],
            radius=max(1.0, radius * scale - hair), outline=_rgb(rim) + (235,), width=hair)
        sheen = Image.new("RGBA", (wide, tall), (0, 0, 0, 0))
        ImageDraw.Draw(sheen).line(
            [(radius * scale, scale * 0.9), (wide - radius * scale, scale * 0.9)],
            fill=(255, 255, 255, 20), width=hair)
        image = Image.alpha_composite(image, sheen)
        try:
            photo = ImageTk.PhotoImage(image.resize(key[:2], Image.LANCZOS))
        except Exception:
            return None
        if len(self._sprites) > 240:
            self._sprites.clear()
        self._sprites[key] = photo
        return photo

    def _paint_card(self, width: int, height: int, top: int, radius: float,
                    top_color: str, bottom_color: str, glow: str, key: str) -> None:
        canvas = self.canvas
        photo = self._backdrop(width, height, top_color, bottom_color, glow, key)
        if photo is not None:
            canvas.create_image(width / 2, top + height / 2, image=photo, tags="ui")
        else:
            gradient_round_rect(canvas, 0, top, width, top + height, radius,
                                top_color, bottom_color, tags="ui")
        round_rect(canvas, 0.5, top + 0.5, width - 0.5, top + height - 0.5, radius,
                   fill="", outline=HAIRLINE, width=1, tags="ui")
        canvas.create_line(self.PAD + 4, top + 1, width - self.PAD - 4, top + 1,
                           fill="#3a4351", tags="ui")

    # -- painting ---------------------------------------------------------
    def _on_configure(self, event) -> None:
        if self._closing:
            return
        # While the sheet unrolls the animation owns the height; a late
        # Configure reporting an intermediate frame must not undo it.
        if "panel" in self._jobs:
            self._request_shape()
            return
        # Ask the window, not the event: Tk can deliver a Configure that still
        # carries the size from before the last geometry request.
        width, height = self.winfo_width(), self.winfo_height()
        if width < 360 or height < self.BAR_H:
            self._request_shape()
            return
        if (width, height) != self._painted:
            self._render(width, height)
        self._request_shape()

    def _render(self, width: int, height: int) -> None:
        if self._closing:
            return
        canvas = self.canvas
        canvas.delete("all")
        self._tiles = {}
        self._switches = {}
        self._actions = {}
        self._status_item = None
        self._clock_item = None
        self._date_item = None
        self._live_item = None
        self._painted = (width, height)
        self._shell_width, self._shell_height = width, height
        self._labels = bool(getattr(self._settings, "overlay_labels", True)) if self._settings else True
        self._timer = bool(getattr(self._settings, "overlay_timer", True)) if self._settings else True
        if self._goodbye_mode:
            self._render_goodbye(width, height)
            return

        bar_top = height - self.BAR_H
        panel_bottom = bar_top - self.GAP
        if panel_bottom > 30:
            self._render_settings(width, panel_bottom)
        self._render_bar(width, height, bar_top)

    def _render_bar(self, width: int, height: int, bar_top: int) -> None:
        self._paint_card(width, self.BAR_H, bar_top, self.RADIUS,
                         SHELL_TOP, SHELL_BOTTOM, ACCENT_DIM, "bar")
        self._draw_shelf(width, bar_top)

    # -- shelf ------------------------------------------------------------
    def _shelf_items(self) -> list[dict]:
        """The current game first, then the recently played experiences."""
        now_place = self._session.place_id if self._was_running else None
        now_title = self._session.game if self._was_running else None
        items: list[dict] = []
        if now_place:
            items.append({"key": f"place:{now_place}", "place_id": now_place,
                          "title": now_title or "Current game", "now": True})
        for row in self._recent:
            place = row.get("place_id")
            if not place or place == now_place:
                continue
            items.append({"key": f"place:{place}", "place_id": place,
                          "title": row.get("game") or "Experience", "now": False})
            if len(items) >= self.TILE_COUNT:
                break
        if not items:
            items.append({"key": "launch", "place_id": None, "title": "Roblox",
                          "now": False, "launch": True})
        return items

    def _draw_shelf(self, width: int, top: int) -> None:
        canvas = self.canvas
        pad = self.PAD
        canvas.create_text(pad, top + 24, text=_thin("Recent"), anchor="w",
                           fill=TEXT_LOW, font=self._font(7, bold=True), tags="ui")
        canvas.create_text(width - pad, top + 24, text="F8  hide    ·    ESC  close",
                           anchor="e", fill=TEXT_LOW, font=self._font(8), tags="ui")

        items = self._shelf_items()
        self._items = items
        gap = self.TILE_GAP
        tile_w = (width - 2 * pad - gap * (self.TILE_COUNT - 1)) / self.TILE_COUNT
        self._tile_size = (int(round(tile_w)), self.TILE_H)
        tile_top = top + 40
        for index, item in enumerate(items):
            key = item["key"]
            x1 = pad + index * (tile_w + gap)
            tag = f"tile:{key}"
            self._draw_tile(item, x1, x1 + tile_w, tile_top, tag)
            self._values.setdefault(f"hover:{key}", 0.0)
            self._values[f"reveal:{key}"] = 0.0 if self._stagger else 1.0
            canvas.tag_bind(tag, "<Enter>", lambda _event, name=key: self._set_hover(name, True))
            canvas.tag_bind(tag, "<Leave>", lambda _event, name=key: self._set_hover(name, False))
            canvas.tag_bind(tag, "<Button-1>", lambda _event, name=key: self._press(name))
        for index in range(len(items), self.TILE_COUNT):
            self._draw_placeholder(pad + index * (tile_w + gap), tile_top, tile_w)
        self._draw_strip(width, top + 40 + self.TILE_H)
        for item in items:
            self._apply_tile(item["key"])
        if self._stagger:
            self._stagger = False
        self._request_covers()

    def _draw_tile(self, item: dict, x1: float, x2: float, top: float, tag: str) -> None:
        canvas = self.canvas
        key = item["key"]
        place = item["place_id"]
        height = self.TILE_H
        radius = self.TILE_RADIUS
        cx = (x1 + x2) / 2
        ring = round_rect(canvas, x1 - 2, top - 2, x2 + 2, top + height + 2, radius + 2,
                          fill="", outline="", width=2, tags=("ui", tag))
        cover = self._covers.get(place) if place is not None else None
        bands = rim = face = None
        if cover is not None:
            face = canvas.create_image(cx, top + height / 2, image=cover, anchor="center",
                                       tags=("ui", tag))
        else:
            bands = gradient_round_rect(canvas, x1, top, x2, top + height, radius,
                                        TILE_TOP, TILE_BOTTOM, tags=("ui", tag))
            rim = round_rect(canvas, x1 + 0.5, top + 0.5, x2 - 0.5, top + height - 0.5,
                             radius, fill="", outline=HAIRLINE_SOFT, width=1, tags=("ui", tag))
            if item.get("launch"):
                mark, mark_font = GLYPHS["launch"], self._font(28, display=True)
            else:
                mark = (item["title"] or "?")[:1].upper()
                mark_font = self._font(34, bold=True, display=True)
            canvas.create_text(cx, top + height * 0.38, text=mark,
                               fill=mix(TEXT_LOW, TEXT_HI, 0.35), font=mark_font,
                               tags=("ui", tag, f"pc:{key}"))
            round_rect(canvas, x1 + 8, top + height - 60, x2 - 8, top + height - 8, 12,
                       fill=mix(TILE_BOTTOM, "#05070a", 0.45), outline="",
                       tags=("ui", tag))
        caption = "Now playing" if item["now"] else ("Launch" if item.get("launch") else "Continue")
        cap_x = x1 + 13
        if item["now"]:
            canvas.create_oval(cap_x, top + height - 47, cap_x + 5, top + height - 42,
                               fill=DANGER, outline="", tags=("ui", tag, f"cap:{key}"))
            cap_x += 10
        canvas.create_text(cap_x, top + height - 44, text=_thin(caption), anchor="w",
                           fill=DANGER if item["now"] else ACCENT_SOFT,
                           font=self._font(7, bold=True), tags=("ui", tag, f"cap:{key}"))
        title = canvas.create_text(x1 + 13, top + height - 18,
                                   text=_shorten(item["title"], 15), anchor="w",
                                   fill=TEXT_HI, font=self._font(10, bold=True),
                                   tags=("ui", tag, f"lbl:{key}"))
        self._tiles[key] = {
            "tag": tag, "bands": bands, "rim": rim, "face": face, "ring": ring,
            "rect": (x1, top, x2, top + height), "offset": 0.0,
            "now": item["now"], "launch": bool(item.get("launch")),
            "title": title, "place": place, "size": (x2 - x1, height),
        }

    def _draw_placeholder(self, x1: float, top: float, width: float) -> None:
        canvas = self.canvas
        round_rect(canvas, x1, top, x1 + width, top + self.TILE_H, self.TILE_RADIUS,
                   fill=mix(TILE_BOTTOM, SHELL_BOTTOM, 0.55), outline=HAIRLINE_SOFT,
                   width=1, tags="ui")
        canvas.create_text(x1 + width / 2, top + self.TILE_H / 2, text="—",
                           fill=mix(TEXT_LOW, TILE_TOP, 0.45), font=self._font(13),
                           tags="ui")

    def _draw_strip(self, width: int, top: int) -> None:
        canvas = self.canvas
        pad = self.PAD
        cy = top + 26
        radius = 20
        cx = pad + radius
        player = self._session.player if self._was_running else None
        canvas.create_oval(cx - radius - 1.5, cy - radius - 1.5,
                           cx + radius + 1.5, cy + radius + 1.5,
                           fill=mix(SHELL_TOP, ACCENT_BLUE, 0.22), outline="", tags="ui")
        if self._avatar_photo is not None:
            canvas.create_image(cx, cy, image=self._avatar_photo, anchor="center", tags="ui")
        else:
            canvas.create_oval(cx - radius, cy - radius, cx + radius, cy + radius,
                               fill=mix(SHELL_TOP, ACCENT_BLUE, 0.12),
                               outline=mix(HAIRLINE, ACCENT_BLUE, 0.4), tags="ui")
            canvas.create_text(cx, cy, text=(player or "?")[:1].upper(),
                               fill=mix(TEXT_HI, ACCENT_SOFT, 0.2),
                               font=self._font(12, bold=True, display=True), tags="ui")
        name = _shorten(player, 18) if player else "Player"
        canvas.create_text(pad + 50, cy - 9, text=name, anchor="w", fill=TEXT_HI,
                           font=self._font(10, bold=True), tags="ui")
        self._status_item = canvas.create_text(pad + 50, cy + 10, text=self._status_text(),
                                              anchor="w", fill=TEXT_LOW,
                                              font=self._font(8), tags="ui")

        right = width - pad
        for action in ("close", "overlay", "settings"):
            right -= 40
            tag = f"act:{action}"
            bg = round_rect(canvas, right, cy - 16, right + 32, cy + 16, 16,
                            fill=mix(SHELL_TOP, ACCENT_BLUE, 0.0), outline=HAIRLINE,
                            width=1, tags=("ui", tag))
            glyph = canvas.create_text(right + 16, cy, text=GLYPHS[action], fill=TEXT_MID,
                                       font=self._font(11), tags=("ui", tag))
            self._actions[action] = (bg, glyph)
            canvas.tag_bind(tag, "<Button-1>", lambda _event, name=action: self._press(name))
            canvas.tag_bind(tag, "<Enter>", lambda _event, name=action: self._paint_action(name, True))
            canvas.tag_bind(tag, "<Leave>", lambda _event, name=action: self._paint_action(name, False))

    def _paint_action(self, action: str, hovered: bool) -> None:
        spec = self._actions.get(action)
        if spec is None:
            return
        bg, glyph = spec
        try:
            self.canvas.itemconfigure(
                bg, fill=mix(SHELL_TOP, ACCENT_BLUE, 0.30 if hovered else 0.0),
                outline=mix(HAIRLINE, ACCENT_BLUE, 0.75 if hovered else 0.0))
            self.canvas.itemconfigure(glyph, fill=TEXT_HI if hovered else TEXT_MID)
            self.canvas.configure(cursor="hand2" if hovered else "")
        except tk.TclError:
            pass

    def _apply_tile(self, key: str) -> None:
        spec = self._tiles.get(key)
        if spec is None:
            return
        canvas = self.canvas
        hover = self._values.get(f"hover:{key}", 0.0)
        reveal = self._values.get(f"reveal:{key}", 1.0)
        focus = 1.0 if self._focus_key == key else 0.0
        lit = max(hover, focus)
        target = -5.0 * lit + 12.0 * (1.0 - reveal)
        delta = target - spec["offset"]
        if abs(delta) > 0.01:
            canvas.move(spec["tag"], 0, delta)
            spec["offset"] = target
        try:
            canvas.itemconfigure(spec["ring"],
                                 outline=mix(HAIRLINE, ACCENT_BLUE, 0.85 * lit), width=2)
            if spec["bands"] is not None:
                top = mix(SHELL_BOTTOM, mix(TILE_TOP, TILE_FOCUS_TOP, lit), reveal)
                bottom = mix(SHELL_BOTTOM, mix(TILE_BOTTOM, TILE_FOCUS_BOTTOM, lit), reveal)
                for band, position in spec["bands"]:
                    canvas.itemconfigure(band, fill=mix(top, bottom, position))
                canvas.itemconfigure(spec["rim"],
                                     outline=mix(HAIRLINE_SOFT, ACCENT_BLUE, 0.20 + 0.55 * lit))
                for glyph in canvas.find_withtag(f"pc:{key}"):
                    canvas.itemconfigure(
                        glyph, fill=mix(mix(SHELL_BOTTOM, TEXT_MID, reveal), TEXT_HI, lit))
            canvas.itemconfigure(spec["title"], fill=mix(TEXT_MID, TEXT_HI, 0.55 + 0.45 * lit))
        except tk.TclError:
            return

    # -- cover art --------------------------------------------------------
    def _request_covers(self) -> None:
        for item in self._items:
            place = item["place_id"]
            if place is None or place in self._covers or place in self._cover_jobs:
                continue
            self._cover_jobs.add(place)
            threading.Thread(target=self._cover_worker, args=(place,), daemon=True).start()

    def _cover_worker(self, place: int) -> None:
        try:
            path = place_icon(place)
        except Exception:
            path = None
        self._cover_queue.put((place, path))

    def _drain_covers(self) -> None:
        if self._closing:
            return
        tile_w, tile_h = self._tile_size
        changed = False
        while True:
            try:
                place, path = self._cover_queue.get_nowait()
            except queue.Empty:
                break
            self._cover_jobs.discard(place)
            if path is None or place in self._covers:
                continue
            sprite = self._cover_sprite(path, tile_w, tile_h, self.TILE_RADIUS)
            if sprite is not None:
                self._covers[place] = sprite
                changed = True
        if not changed:
            return
        width, height = self._shell_width, self._shell_height
        if width >= 360 and height >= self.BAR_H:
            try:
                self._render(width, height)
            except tk.TclError:
                pass

    def _cover_sprite(self, path, width: int, height: int, radius: float):
        """Rounded cover art with a scrim along the bottom for the captions."""
        key = (str(path), width, height)
        cached = self._sprites.get(key)
        if cached is not None:
            return cached
        try:
            from PIL import Image, ImageDraw, ImageTk
        except Exception:
            return None
        scale = 2
        wide, tall = width * scale, height * scale
        try:
            source = Image.open(path).convert("RGB")
        except Exception:
            return None
        factor = max(wide / source.width, tall / source.height)
        size = (max(1, int(source.width * factor)), max(1, int(source.height * factor)))
        cover = source.resize(size, Image.LANCZOS)
        left = max(0, (cover.width - wide) // 2)
        upper = max(0, (cover.height - tall) // 2)
        cover = cover.crop((left, upper, left + wide, upper + tall))
        ramp = Image.new("L", (1, tall))
        ramp.putdata([int(232 * max(0.0, (row / tall - 0.40) / 0.60) ** 1.25) for row in range(tall)])
        cover = Image.composite(Image.new("RGB", (wide, tall), (4, 6, 10)),
                                cover, ramp.resize((wide, tall)))
        image = Image.new("RGBA", (wide, tall), (0, 0, 0, 0))
        mask = Image.new("L", (wide, tall), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, wide - 1, tall - 1],
                                               radius=radius * scale, fill=255)
        image.paste(cover, (0, 0), mask)
        ImageDraw.Draw(image).rounded_rectangle(
            [1, 1, wide - 2, tall - 2], radius=max(1, int(radius * scale) - 1),
            outline=(255, 255, 255, 44), width=2)
        try:
            photo = ImageTk.PhotoImage(image.resize((width, height), Image.LANCZOS))
        except Exception:
            return None
        if len(self._sprites) > 240:
            self._sprites.clear()
        self._sprites[key] = photo
        return photo

    # -- joining ----------------------------------------------------------
    def _join(self, place_id: int | None) -> None:
        if self.on_join is None:
            self._set_status("Joining is unavailable right now", False)
            return
        try:
            ok, message = self.on_join(place_id)
        except Exception as error:  # never let a launch fault kill the overlay
            ok, message = False, str(error)
        if ok:
            self._set_status(message or "Joining…")
            self.after(450, self.close)
        else:
            self._set_status(message or "Could not join that experience", False)

    def _set_status(self, message: str, ok: bool = True) -> None:
        self._notice = message
        if self._status_item is not None:
            try:
                self.canvas.itemconfigure(self._status_item, text=message,
                                          fill=TEXT_MID if ok else DANGER)
            except tk.TclError:
                pass

    def _keycap(self, right: float, y: float, label: str, tags="ui") -> None:
        width = 26
        height = 17
        round_rect(self.canvas, right - width, y - height / 2, right, y + height / 2, 5,
                   fill="#161b22", outline=HAIRLINE, width=1, tags=tags)
        self.canvas.create_text(right - width / 2, y, text=label, fill=TEXT_MID,
                                font=self._font(7, bold=True), tags=tags)

    def _render_settings(self, width: int, panel_bottom: int) -> None:
        canvas = self.canvas
        pad = self.PAD
        top = panel_bottom - self.PANEL_H
        self._paint_card(width, self.PANEL_H, top, self.PANEL_RADIUS,
                         GLASS_TOP, GLASS_BOTTOM, "#2f6fb5", "sheet")
        canvas.create_text(pad, top + 26, text=_thin("Overlay"), anchor="w",
                           fill=ACCENT_SOFT, font=self._font(7, bold=True), tags="ui")
        canvas.create_text(pad, top + 47, text="In-game dock", anchor="w", fill=TEXT_HI,
                           font=self._font(14, bold=True, display=True), tags="ui")
        canvas.create_text(pad, top + 67, text="Choose what stays on screen while you play.",
                           anchor="w", fill=TEXT_LOW, font=self._font(8), tags="ui")

        hint_x = width - pad
        canvas.create_text(hint_x - 32, top + 30, text="hide", anchor="e", fill=TEXT_LOW,
                           font=self._font(8), tags="ui")
        self._keycap(hint_x, top + 30, "F8")
        canvas.create_text(hint_x - 32, top + 52, text="close", anchor="e", fill=TEXT_LOW,
                           font=self._font(8), tags="ui")
        self._keycap(hint_x, top + 52, "ESC")
        canvas.create_line(pad, top + 86, width - pad, top + 86, fill=HAIRLINE_SOFT, tags="ui")

        y = top + 110
        for index, (label, description, attr) in enumerate(self.ROWS):
            tag = f"row:{attr}"
            canvas.create_rectangle(pad - 10, y - 16, width - pad + 10, y + 16,
                                    fill="", outline="", tags=("ui", tag, f"hit:{attr}"))
            canvas.create_rectangle(pad - 17, y - 8, pad - 14, y + 8, fill="", outline="",
                                    tags=("ui", tag, f"pill:{attr}"))
            canvas.create_text(pad, y - 4, text=label, anchor="w",
                               fill=mix(TEXT_MID, TEXT_HI, 0.45),
                               font=self._font(10), tags=("ui", tag, f"rlbl:{attr}"))
            canvas.create_text(pad, y + 10, text=description, anchor="w", fill=TEXT_LOW,
                               font=self._font(7), tags=("ui", tag, f"rdesc:{attr}"))
            self._draw_switch(width - pad, y, attr, ("ui", tag, f"sw:{attr}"))
            if index < len(self.ROWS) - 1:
                canvas.create_line(pad, y + 22, width - pad, y + 22, fill=HAIRLINE_SOFT,
                                   tags="ui")
            canvas.tag_bind(tag, "<Button-1>", lambda _event, name=attr: self._toggle(name))
            canvas.tag_bind(tag, "<Enter>", lambda _event, name=attr: self._set_row_hover(name, True))
            canvas.tag_bind(tag, "<Leave>", lambda _event, name=attr: self._set_row_hover(name, False))
            y += 34

    def _draw_switch(self, right: float, cy: float, attr: str, tags) -> None:
        enabled = bool(getattr(self._settings, attr, True)) if self._settings else True
        track_w, track_h = 44.0, 23.0
        left = right - track_w
        track = round_rect(self.canvas, left, cy - track_h / 2, right, cy + track_h / 2,
                           track_h / 2, fill=mix("#1b2027", ACCENT_DIM, 0.0),
                           outline=HAIRLINE, width=1, tags=tags)
        knob = self.canvas.create_oval(0, 0, 0, 0, fill="#ffffff", outline="", tags=tags)
        self._switches[attr] = {
            "track": track, "knob": knob, "left": left, "right": right,
            "cy": cy, "width": track_w, "height": track_h,
        }
        value = self._values.get(f"switch:{attr}", 1.0 if enabled else 0.0)
        self._apply_switch(attr, value)

    def _apply_switch(self, attr: str, value: float) -> None:
        spec = self._switches.get(attr)
        if spec is None:
            return
        value = max(0.0, min(1.0, value))
        canvas = self.canvas
        canvas.itemconfigure(spec["track"],
                             fill=mix("#1b2027", ACCENT_BLUE, value),
                             outline=mix(HAIRLINE, ACCENT_SOFT, 0.25 + 0.65 * value))
        radius = 8.2
        knife = spec["height"] / 2
        knob_x = spec["left"] + knife + value * (spec["width"] - spec["height"])
        cy = spec["cy"]
        canvas.coords(spec["knob"], knob_x - radius, cy - radius,
                      knob_x + radius, cy + radius)
        canvas.itemconfigure(spec["knob"], fill=mix("#79828e", "#ffffff", value))

    # -- interaction ------------------------------------------------------
    def _set_hover(self, key: str, entered: bool) -> None:
        if self._closing or key not in self._tiles:
            return
        try:
            self.canvas.configure(cursor="hand2" if entered else "")
        except tk.TclError:
            pass
        self._tween_to(f"hover:{key}", 1.0 if entered else 0.0, 0.18,
                       lambda _value, name=key: self._apply_tile(name), _ease_out_cubic)

    def _set_row_hover(self, attr: str, entered: bool) -> None:
        if self._closing:
            return
        try:
            self.canvas.configure(cursor="hand2" if entered else "")
            # A slim accent tick instead of a card behind the row: reads as
            # console UI rather than a list of boxes.
            self.canvas.itemconfigure(f"pill:{attr}", fill=ACCENT_BLUE if entered else "")
            self.canvas.itemconfigure(f"rlbl:{attr}",
                                      fill=TEXT_HI if entered else mix(TEXT_MID, TEXT_HI, 0.45))
            self.canvas.itemconfigure(f"rdesc:{attr}",
                                      fill=TEXT_MID if entered else TEXT_LOW)
        except tk.TclError:
            pass

    def _move_focus(self, step: int) -> str:
        keys = [item["key"] for item in self._items]
        if not keys:
            return "break"
        if self._focus_key in keys:
            index = (keys.index(self._focus_key) + step) % len(keys)
        else:
            index = 0
        self._focus_key = keys[index]
        for key in keys:
            self._apply_tile(key)
        return "break"

    def _activate_focus(self, _event=None) -> str:
        if self._focus_key is not None:
            self._press(self._focus_key)
        return "break"

    def _ripple(self, key: str) -> None:
        spec = self._tiles.get(key)
        if spec is None:
            return
        x1, y1, x2, y2 = spec["rect"]
        self.canvas.delete("ripple")
        item = round_rect(self.canvas, x1 + 2, y1 + 2 + spec["offset"],
                          x2 - 2, y2 - 2 + spec["offset"], self.TILE_RADIUS,
                          fill="", outline=ACCENT_SOFT, width=2, tags=("ui", "ripple"))
        self._tween_to(
            "ripple", 1.0, 0.34,
            lambda value: self._ripple_frame(item, spec, value),
            _ease_out_cubic, done=lambda: self._discard(item),
        )

    def _ripple_frame(self, item, spec, value) -> None:
        x1, y1, x2, y2 = spec["rect"]
        shift = spec["offset"]
        grow = 9 * value
        self.canvas.coords(item, *round_rect_points(
            x1 + 2 - grow, y1 + 2 + shift - grow,
            x2 - 2 + grow, y2 - 2 + shift + grow, self.TILE_RADIUS))
        self.canvas.itemconfigure(item, outline=mix(ACCENT_SOFT, TILE_BOTTOM, value),
                                  width=max(1, int(round(2 - value))))

    def _discard(self, item) -> None:
        try:
            self.canvas.delete(item)
        except tk.TclError:
            pass

    def _press(self, key: str) -> None:
        if self._closing:
            return
        self._focus_key = key
        self._ripple(key)
        if key == "settings":
            self._toggle_panel()
            return
        if key == "overlay":
            self._toggle_watermark()
            return
        if key == "close":
            self.close()
            return
        if key == "launch":
            self._join(None)
            return
        if key.startswith("place:"):
            place = int(key.split(":", 1)[1])
            if self._was_running and place == self._session.place_id:
                self.close()
                return
            self._join(place)

    def _toggle_panel(self) -> None:
        self._expanded = not self._expanded
        start = self._shell_height
        end = self._height_target()
        self._cancel("panel")
        started = time.monotonic()
        duration = 0.34

        def frame() -> None:
            if self._closing:
                return
            p = min(1.0, (time.monotonic() - started) / duration)
            height = int(round(start + (end - start) * _ease_out_cubic(p)))
            try:
                self._set_geometry(height)
                self._render(self._shell_width, height)
                self._shape_window()
            except tk.TclError:
                return
            if p < 1.0:
                self._jobs["panel"] = self.after(15, frame)
            else:
                self._jobs.pop("panel", None)
                self._set_geometry(end)
                self._render(self._shell_width, end)
                self._shape_window()

        frame()

    def _shape_distance(self) -> None:
        job, self._shape_job = self._shape_job, None
        if job is not None:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass
        self._shape_size = None
        self._shape_window()

    def _toggle_watermark(self) -> None:
        if self._settings is None:
            return
        self._settings.overlay_watermark = not bool(
            getattr(self._settings, "overlay_watermark", False))
        try:
            self._settings.save()
        except OSError:
            pass
        if self.on_watermark is not None:
            try:
                self.on_watermark()
            except Exception:
                pass
        self._render(self._shell_width, self._shell_height)

    def _toggle(self, attr: str) -> None:
        if self._settings is None:
            return
        enabled = not bool(getattr(self._settings, attr, True))
        setattr(self._settings, attr, enabled)
        try:
            self._settings.save()
        except OSError:
            pass
        if attr == "overlay_topmost":
            self._apply_topmost(remap=True)
            # Re-showing drops the X shape on some window managers.
            self.after(40, self._shape_distance)
        if attr == "overlay_watermark" and self.on_watermark is not None:
            try:
                self.on_watermark()
            except Exception:
                pass

        def settle() -> None:
            self._render(self._shell_width, self._shell_height)

        if attr in self._switches:
            self._tween_to(f"switch:{attr}", 1.0 if enabled else 0.0, 0.28,
                           lambda value, name=attr: self._apply_switch(name, value),
                           _ease_out_back,
                           done=settle if attr in ("overlay_labels", "overlay_timer") else None)
        else:
            settle()

    # -- current session --------------------------------------------------
    def _elapsed_text(self) -> str:
        if not self._session_start:
            return ""
        elapsed = max(0, int(time.time() - self._session_start))
        hours, rest = divmod(elapsed, 3600)
        minutes, seconds = divmod(rest, 60)
        return f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes}:{seconds:02d}"

    def _session_text(self) -> str:
        stamp = self._elapsed_text()
        return f"Session {stamp}" if stamp else "Ready"

    def _status_text(self) -> str:
        if self._notice:
            return self._notice
        if not self._was_running:
            return "Ready when you are"
        parts = []
        game = self._session.game
        if game:
            parts.append(_shorten(game, 26))
        if self._timer:
            parts.append(self._session_text())
        return "  ·  ".join(parts) if parts else "In game"

    def _tick(self) -> None:
        self._timer_job = None
        try:
            if self._status_item is not None:
                self.canvas.itemconfigure(self._status_item, text=self._status_text())
            if self._clock_item is not None:
                self.canvas.itemconfigure(self._clock_item, text=time.strftime("%H:%M"))
            if self._date_item is not None:
                self.canvas.itemconfigure(self._date_item,
                                          text=_thin(time.strftime("%a %d %b")))
            self._drain_covers()
            self._pulse()
            self._timer_job = self.after(1000, self._tick)
        except tk.TclError:
            self._timer_job = None

    def _pulse(self) -> None:
        if self._live_item is None:
            return
        base = ACCENT_BLUE if self._was_running else TEXT_LOW
        dim = mix("#0a0c10", base, 0.45)
        self._tween_to("pulse", 1.0, 0.9,
                       lambda value, base=base, dim=dim: self._pulse_frame(base, dim, value),
                       _ease_in_out)

    def _pulse_frame(self, base: str, dim: str, value: float) -> None:
        if self._live_item is None:
            return
        try:
            self.canvas.itemconfigure(self._live_item, fill=mix(base, dim, value))
        except tk.TclError:
            pass

    def _render_goodbye(self, width: int, height: int) -> None:
        """The card shown for a moment when the game session ends."""
        canvas = self.canvas
        pad = self.PAD
        self._paint_card(width, height, 0, self.RADIUS, SHELL_TOP, SHELL_BOTTOM,
                         ACCENT_DIM, "farewell")
        cx, cy = pad + 24, height / 2 - 4
        radius = 22
        player = self._session.player
        canvas.create_oval(cx - radius - 1.5, cy - radius - 1.5, cx + radius + 1.5,
                           cy + radius + 1.5, fill=mix(SHELL_TOP, ACCENT_BLUE, 0.22),
                           outline="", tags="ui")
        if self._avatar_photo is not None:
            canvas.create_image(cx, cy, image=self._avatar_photo, anchor="center", tags="ui")
        else:
            canvas.create_oval(cx - radius, cy - radius, cx + radius, cy + radius,
                               fill=mix(SHELL_TOP, ACCENT_BLUE, 0.12),
                               outline=mix(HAIRLINE, ACCENT_BLUE, 0.4), tags="ui")
            canvas.create_text(cx, cy, text=(player or "?")[:1].upper(),
                               fill=mix(TEXT_HI, ACCENT_SOFT, 0.2),
                               font=self._font(14, bold=True, display=True), tags="ui")
        title = f"See you soon, {_shorten(player, 20)}" if player else "See you soon"
        canvas.create_text(pad + 62, cy - 11, text=title, anchor="w", fill=TEXT_HI,
                           font=self._font(15, bold=True, display=True), tags="ui")
        elapsed = self._elapsed_text()
        subtitle = "Session ended" + (f"  ·  {elapsed}" if elapsed else "")
        canvas.create_text(pad + 62, cy + 12, text=subtitle, anchor="w", fill=TEXT_LOW,
                           font=self._font(8), tags="ui")
        logo = load_logo(26)
        if logo is not None:
            self._logo = logo
            canvas.create_image(width - pad - 14, cy, image=logo, anchor="center", tags="ui")
        canvas.create_line(pad, height - 20, width - pad, height - 20,
                           fill=HAIRLINE_SOFT, width=2, tags=("ui", "leftover"))
        self._tween_to("farewell-line", 1.0, 2.15,
                       lambda value: self._goodbye_line(width, height, value),
                       _ease_in_out)

    def _goodbye_line(self, width: int, height: int, value: float) -> None:
        pad = self.PAD
        right = width - pad - (width - 2 * pad) * value
        self.canvas.coords("leftover", pad, height - 20, max(pad, right), height - 20)
        self.canvas.itemconfigure("leftover", fill=mix(DANGER, ACCENT_BLUE, 0.55))

    def _stop_timer(self) -> None:
        job, self._timer_job = self._timer_job, None
        if job is not None:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass

    def _watch(self) -> None:
        """Dismiss the bar (or say goodbye) as soon as the session it belongs to ends."""
        self._watch_job = None
        if self._is_running is None:
            return
        try:
            running = bool(self._is_running())
        except Exception:
            running = self._was_running
        if running:
            self._was_running = True
        elif self._was_running:
            if self._goodbye_done:
                return
            enabled = bool(getattr(self._settings, "overlay_goodbye", True)) if self._settings else True
            if enabled:
                self._show_goodbye()
            else:
                self.close()
            return
        try:
            self._watch_job = self.after(1200, self._watch)
        except tk.TclError:
            self._watch_job = None

    def _stop_watch(self) -> None:
        job, self._watch_job = self._watch_job, None
        if job is not None:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass

    def _show_goodbye(self) -> None:
        self._goodbye_done = True
        self._goodbye_mode = True
        self._expanded = False
        self._stop_timer()
        self._stop_session()
        self._stop_watch()
        self._place()
        self._render(self._shell_width, self._shell_height)
        self._shape_distance()
        self._goodbye_job = self.after(
            2400, lambda: tween(self, "goodbye", 6, 60, self._goodbye_fade))

    def _goodbye_fade(self, amount: float) -> None:
        if self._closing or not self.winfo_exists():
            return
        if self._alpha_ok:
            try:
                self.attributes("-alpha", max(0.0, 0.96 * (1.0 - amount)))
            except tk.TclError:
                self._alpha_ok = False
        if amount >= 1:
            self.close()

    def _poll_session(self) -> None:
        self._session_job = None
        if self._closing or not self.winfo_exists():
            return
        try:
            raw = read_session() if self._was_running else SessionInfo()
        except Exception:
            raw = self._session
        key = (raw.place_id, raw.universe_id, raw.user_id)
        if key != self._session_key:
            self._session_key = key
            self._session = raw
            if raw.user_id and raw.user_id != self._avatar_user:
                self._request_avatar(raw.user_id)
            if raw.identified and not self._resolving:
                self._resolving = True
                threading.Thread(target=self._resolve_worker, args=(raw,), daemon=True).start()
            self._notice = None
            self._recent = load_recent()
            width, height = self._shell_width, self._shell_height
            if width >= 360 and height >= self.BAR_H:
                try:
                    self._render(width, height)
                except tk.TclError:
                    return
        self._drain_names()
        self._drain_avatar()
        try:
            self._session_job = self.after(2000, self._poll_session)
        except tk.TclError:
            self._session_job = None

    def _resolve_worker(self, raw: SessionInfo) -> None:
        try:
            resolved = resolve(raw)
        except Exception:
            resolved = raw
        finally:
            self._resolving = False
        self._name_queue.put(resolved)

    def _drain_names(self) -> None:
        if self._closing:
            return
        resolved = None
        while True:
            try:
                candidate = self._name_queue.get_nowait()
            except queue.Empty:
                break
            if candidate.universe_id == self._session.universe_id:
                resolved = candidate
        if resolved is None:
            return
        self._session = resolved
        remember(resolved)
        self._recent = load_recent()
        width, height = self._shell_width, self._shell_height
        if width >= 360 and height >= self.BAR_H:
            try:
                self._render(width, height)
            except tk.TclError:
                pass

    def _request_avatar(self, user_id: int) -> None:
        self._avatar_user = user_id
        self._avatar_photo = None
        threading.Thread(target=self._avatar_worker, args=(user_id,), daemon=True).start()

    def _avatar_worker(self, user_id: int) -> None:
        try:
            path = avatar_path(user_id)
        except Exception:
            path = None
        self._avatar_queue.put((user_id, path))

    def _drain_avatar(self) -> None:
        if self._closing:
            return
        photo = None
        while True:
            try:
                user_id, path = self._avatar_queue.get_nowait()
            except queue.Empty:
                break
            if path is None or user_id != self._session.user_id:
                continue
            try:
                source = tk.PhotoImage(file=str(path))
            except tk.TclError:
                continue
            factor = max(1, round(source.height() / (_AVATAR - 2)))
            photo = source.subsample(factor, factor) if factor > 1 else source
            photo._source = source
        if photo is None:
            return
        self._avatar_photo = photo
        width, height = self._shell_width, self._shell_height
        if width >= 360 and height >= self.BAR_H:
            try:
                self._render(width, height)
            except tk.TclError:
                pass

    def _stop_session(self) -> None:
        job, self._session_job = self._session_job, None
        if job is not None:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass
