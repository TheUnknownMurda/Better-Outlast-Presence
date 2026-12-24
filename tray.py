"""The icon next to the clock: how the tool is reached, and closed, without its console.

Its tooltip says what the card shows, and its menu opens the console, hides the
card or ends the tool. Like the console, nothing in here decides anything: it
looks at the same `Scene`, from a thread of its own.

Windows talks to an icon through a window, so that thread keeps one, never
shown, and answers its messages.
"""

import ctypes
import ctypes.wintypes as wt
import logging
import sys
import threading
import time

import config
import strings
import system
from presence import MISSING, REFUSED

log = logging.getLogger(__name__)
ui = strings.ui

LOOK = 2.0                  # seconds between two looks at what there is to say
OPENING = 8.0               # how long a console may take to open; asking again meanwhile does nothing

_PROCEDURE = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


class _WindowClass(ctypes.Structure):       # WNDCLASSW
    _fields_ = [("style", wt.UINT), ("lpfnWndProc", _PROCEDURE), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH), ("lpszMenuName", wt.LPCWSTR),
                ("lpszClassName", wt.LPCWSTR)]


class _IconData(ctypes.Structure):          # NOTIFYICONDATAW
    _fields_ = [("cbSize", wt.DWORD), ("hWnd", wt.HWND), ("uID", wt.UINT), ("uFlags", wt.UINT),
                ("uCallbackMessage", wt.UINT), ("hIcon", wt.HICON), ("szTip", wt.WCHAR * 128),
                ("dwState", wt.DWORD), ("dwStateMask", wt.DWORD), ("szInfo", wt.WCHAR * 256),
                ("uVersion", wt.UINT), ("szInfoTitle", wt.WCHAR * 64), ("dwInfoFlags", wt.DWORD),
                ("guidItem", wt.DWORD * 4), ("hBalloonIcon", wt.HICON)]


_u32 = ctypes.WinDLL("user32", use_last_error=True)
_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_shell = ctypes.WinDLL("shell32", use_last_error=True)

system.declare(_k32, "GetModuleHandleW", wt.HMODULE, wt.LPCWSTR)
system.declare(_shell, "Shell_NotifyIconW", wt.BOOL, wt.DWORD, ctypes.POINTER(_IconData))
system.declare(_u32, "RegisterClassW", wt.ATOM, ctypes.POINTER(_WindowClass))
system.declare(_u32, "UnregisterClassW", wt.BOOL, wt.LPCWSTR, wt.HINSTANCE)
system.declare(_u32, "CreateWindowExW", wt.HWND, wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
               ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU,
               wt.HINSTANCE, wt.LPVOID)
system.declare(_u32, "DestroyWindow", wt.BOOL, wt.HWND)
system.declare(_u32, "DefWindowProcW", ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
system.declare(_u32, "GetMessageW", ctypes.c_int, ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT)
system.declare(_u32, "DispatchMessageW", ctypes.c_ssize_t, ctypes.POINTER(wt.MSG))
system.declare(_u32, "PostMessageW", wt.BOOL, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
system.declare(_u32, "PostQuitMessage", None, ctypes.c_int)
system.declare(_u32, "RegisterWindowMessageW", wt.UINT, wt.LPCWSTR)
system.declare(_u32, "SetTimer", ctypes.c_size_t, wt.HWND, ctypes.c_size_t, wt.UINT, wt.LPVOID)
system.declare(_u32, "SetForegroundWindow", wt.BOOL, wt.HWND)
system.declare(_u32, "GetSystemMetrics", ctypes.c_int, ctypes.c_int)
system.declare(_u32, "LoadImageW", wt.HANDLE, wt.HINSTANCE, wt.LPCWSTR, wt.UINT, ctypes.c_int,
               ctypes.c_int, wt.UINT)
system.declare(_u32, "LoadIconW", wt.HICON, wt.HINSTANCE, wt.LPVOID)
system.declare(_u32, "CreatePopupMenu", wt.HMENU)
system.declare(_u32, "DestroyMenu", wt.BOOL, wt.HMENU)
system.declare(_u32, "EndMenu", wt.BOOL)
system.declare(_u32, "AppendMenuW", wt.BOOL, wt.HMENU, wt.UINT, ctypes.c_size_t, wt.LPCWSTR)
system.declare(_u32, "SetMenuDefaultItem", wt.BOOL, wt.HMENU, wt.UINT, wt.UINT)
system.declare(_u32, "TrackPopupMenuEx", ctypes.c_int, wt.HMENU, wt.UINT, ctypes.c_int, ctypes.c_int,
               wt.HWND, wt.LPVOID)

_WM_NULL, _WM_CLOSE, _WM_ENDSESSION, _WM_CONTEXTMENU, _WM_TIMER = 0x0, 0x10, 0x16, 0x7B, 0x113
_WM_ICON, _WM_LEAVE = 0x8001, 0x8002        # ours: from the icon, and from close()
_SELECTED, _KEY_SELECTED = 0x400, 0x401     # a click, and Enter or Space

_ADD, _MODIFY, _DELETE, _SET_VERSION = 0, 1, 2, 4
_ALL_OF_IT = 0x1 | 0x2 | 0x4 | 0x80         # message, icon, tooltip, and do show that tooltip

_GREYED, _TICKED, _LINE = 0x1, 0x8, 0x800
_RIGHT_ALIGNED, _NO_NOTIFY, _RETURN_CHOICE = 0x8, 0x80, 0x100
_SMALL_ICON, _MENU_DROPS_LEFT = 49, 40      # what to ask GetSystemMetrics

# Why there is no card although there is something to show.
_TROUBLE = {MISSING: "tray_no_discord", REFUSED: "tray_refused"}


def headline(scene):
    """What the card shows, or why there is none to see."""
    view = scene.view
    if scene.hidden:
        return ui("msg_hidden")
    if not view:
        return ui("msg_starting" if scene.game else "msg_waiting")
    if scene.link in _TROUBLE:
        return ui(_TROUBLE[scene.link])
    card = view["card"]
    return " | ".join(card[line] for line in ("details", "state") if card.get(line))


# --- Windows' side of it ------------------------------------------------------

def _notify(order, data):
    """Tell the taskbar about the icon. False when there is no taskbar to hear it."""
    return bool(_shell.Shell_NotifyIconW(order, ctypes.byref(data)))


def _real_pixels():
    """Keep this thread's icon and menu sharp on a scaled screen."""
    try:
        _u32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))      # per monitor, version 2
    except AttributeError:
        pass                        # before Windows 10 1607


def _dark_menus():
    """Let the menu be dark when Windows is.

    There is no documented way to ask for it. Programs that have a dark menu
    all ask like this; should it stop working, the menu is light again.
    """
    if sys.getwindowsversion().build < 18362:
        return                      # the same number was another function
    try:
        theme = ctypes.WinDLL("uxtheme")
        theme[135](1)               # SetPreferredAppMode: dark is allowed
        theme[136]()                # FlushMenuThemes
    except (AttributeError, OSError):
        pass


def _load_icon(window):
    """The icon, in the size the taskbar shows it."""
    try:
        size = _u32.GetSystemMetricsForDpi(_SMALL_ICON, _u32.GetDpiForWindow(wt.HWND(window)))
    except AttributeError:
        size = _u32.GetSystemMetrics(_SMALL_ICON)
    return (_u32.LoadImageW(None, system.icon(), 1, size, size, 0x10)       # an icon, from a file
            or _u32.LoadIconW(None, 32512))         # Windows' own, for a program without one


def _build(entries):
    """The menu made of (words, state, action) entries, numbered from 1. None is a line."""
    menu = _u32.CreatePopupMenu()
    for number, entry in enumerate(entries, 1):
        if entry is None:
            _u32.AppendMenuW(menu, _LINE, 0, None)
        else:
            words, state, _ = entry
            _u32.AppendMenuW(menu, state, number, words.replace("&", "&&"))
    return menu


def _choose(window, menu, x, y):
    """Show the menu until it is closed. Returns the number of what was chosen, or 0."""
    side = _RIGHT_ALIGNED if _u32.GetSystemMetrics(_MENU_DROPS_LEFT) else 0
    # Without the first line the menu would stay there after a click elsewhere,
    # and without the last one the next menu would close at once.
    _u32.SetForegroundWindow(window)
    chosen = _u32.TrackPopupMenuEx(menu, side | _NO_NOTIFY | _RETURN_CHOICE, x, y, window, None)
    _u32.PostMessageW(window, _WM_NULL, 0, 0)
    return chosen


# --- the icon -----------------------------------------------------------------

class Tray:
    """The icon itself: a thread that keeps it there and does what it is asked."""

    def __init__(self, scene, toggle_card, stop, refresh=None, has_console=False):
        self.scene = scene
        self._toggle_card = toggle_card
        self._stop = stop
        self._refresh = refresh             # called before each look at the scene
        self._has_console = has_console     # already, so that there is none to open
        self._class = "BetterOutlastPresence.%x" % id(self)
        self._procedure = _PROCEDURE(self._answer)      # kept, or it would be freed while in use
        self._window = None
        self._icon = None
        self._tip = None
        self._there = False                 # whether the taskbar has it
        self._opening_until = 0.0
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, name="tray", daemon=True)

    def start(self):
        self._thread.start()

    def close(self):
        self._ready.wait(2.0)
        if self._window:
            _u32.PostMessageW(self._window, _WM_LEAVE, 0, 0)
        self._thread.join(2.0)

    # -- its thread ----------------------------------------------------------

    def _run(self):
        module = _k32.GetModuleHandleW(None)
        try:
            self._open(module)
        except OSError:
            log.exception("%s", ui("msg_error"))
            return
        finally:
            self._ready.set()
        message = wt.MSG()
        while _u32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            _u32.DispatchMessageW(ctypes.byref(message))
        _u32.UnregisterClassW(self._class, module)

    def _open(self, module):
        _real_pixels()
        _dark_menus()
        # Explorer says this to every window once it has a taskbar: when it
        # restarts, and when the size of the icons changes.
        self._new_taskbar = _u32.RegisterWindowMessageW("TaskbarCreated")
        kind = _WindowClass(lpfnWndProc=self._procedure, hInstance=module, lpszClassName=self._class)
        if not _u32.RegisterClassW(ctypes.byref(kind)):
            raise ctypes.WinError(ctypes.get_last_error())
        # An ordinary window: one made for messages only would not be told.
        self._window = _u32.CreateWindowExW(0, self._class, config.NAME, 0, 0, 0, 0, 0,
                                            None, None, module, None)
        if not self._window:
            raise ctypes.WinError(ctypes.get_last_error())
        self._icon = _load_icon(self._window)
        self._look()
        _u32.SetTimer(self._window, 1, int(LOOK * 1000), None)

    def _answer(self, window, message, wparam, lparam):
        """Everything Windows says to the window ends up here."""
        try:
            if self._window and self._heard(message, wparam, lparam):
                return 0
        except Exception:
            log.exception("%s", ui("msg_error"))
        return _u32.DefWindowProcW(window, message, wparam, lparam)

    def _heard(self, message, wparam, lparam):
        """Act on a message. False when it means nothing to us."""
        if message == _WM_ICON:
            event = lparam & 0xFFFF
            if event in (_SELECTED, _KEY_SELECTED):
                self._open_console()
            elif event == _WM_CONTEXTMENU:
                # Where the icon is, which can be left of the main screen.
                self._show_menu(*(ctypes.c_short(wparam >> shift & 0xFFFF).value for shift in (0, 16)))
        elif message == _WM_TIMER:
            self._look()
        elif message == self._new_taskbar:
            self._there, self._icon = False, _load_icon(self._window)
            self._look()
        elif message == _WM_LEAVE:
            self._leave()
        elif message == _WM_CLOSE or message == _WM_ENDSESSION and wparam:
            self._quit()            # asked by another program, or by Windows closing
        else:
            return False
        return True

    # -- what it says --------------------------------------------------------

    def _look(self):
        """Keep the icon there and its tooltip true."""
        if not config.TRAY_ICON:
            self._remove()
            return
        if self._refresh:
            self._refresh()
        # 127 characters, some of which count for two.
        tip = "%s\n%s" % (config.NAME, headline(self.scene))
        tip = tip.encode("utf-16-le")[:254].decode("utf-16-le", "ignore")
        if self._there and tip == self._tip:
            return
        self._tip = tip
        if self._there:
            self._there = self._tell(_MODIFY)
        elif self._tell(_ADD) or self._tell(_MODIFY):       # a slow taskbar can have it already
            self._there = True
            self._tell(_SET_VERSION)

    def _tell(self, order):
        return _notify(order, _IconData(
            cbSize=ctypes.sizeof(_IconData), hWnd=self._window, uID=1, uFlags=_ALL_OF_IT,
            uCallbackMessage=_WM_ICON, hIcon=self._icon, szTip=self._tip, uVersion=4))

    def _remove(self):
        if self._there:
            self._there = False
            self._tell(_DELETE)

    # -- what it does --------------------------------------------------------

    def _entries(self):
        """The menu as it is now: (words, state, what it does), or None for a line."""
        starts = system.starts_with_windows()
        return [(headline(self.scene), _GREYED, None),
                None,
                (ui("tray_open"), 0, self._open_console),
                (ui("tray_show" if self.scene.hidden else "tray_hide"), 0, self._toggle_card),
                None,
                (ui("tray_startup"), _TICKED if starts else 0, lambda: self._start_with_windows(not starts)),
                (ui("tray_settings"), 0, self._open_settings),
                None,
                (ui("tray_quit"), 0, self._quit)]

    def _show_menu(self, x, y):
        if self._refresh:
            self._refresh()
        entries = self._entries()
        menu = _build(entries)
        _u32.SetMenuDefaultItem(menu, 3, False)     # the console, which a click opens too
        try:
            chosen = _choose(self._window, menu, x, y)
        finally:
            _u32.DestroyMenu(menu)
        if chosen and self._window:
            entries[chosen - 1][2]()
            if self._window:
                self._look()

    def _open_console(self):
        if self._has_console:
            system.show_console()
            return
        # Once: a double click asks for it twice, and so can the keyboard.
        now = time.monotonic()
        if now >= self._opening_until:
            self._opening_until = now + OPENING
            system.open_console()

    def _open_settings(self):
        config.create_settings_file()
        system.open_notepad(config.SETTINGS_FILE)

    @staticmethod
    def _start_with_windows(wanted):
        def change():               # it can take a second, during which the icon must answer
            error = system.start_with_windows(wanted)
            if error:
                log.error("%s", ui("msg_startup_failed", error=error))
            else:
                log.info("%s", ui("msg_startup_on" if wanted else "msg_startup_off"))

        threading.Thread(target=change, name="startup", daemon=True).start()

    def _quit(self):
        self._leave()               # first: the rest can take a moment
        self._stop()

    def _leave(self):
        """Take the icon away and end the thread, even in the middle of a menu."""
        self._remove()
        window, self._window = self._window, None
        _u32.EndMenu()
        _u32.DestroyWindow(window)
        _u32.PostQuitMessage(0)
