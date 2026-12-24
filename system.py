"""Everything this tool asks Windows itself, through ctypes only.

The game runs behind an anti-cheat, so nothing here touches it: the list of
running programs is all that is read about it, and its log is opened in a way
that never stands in its way.
"""

import ctypes
import ctypes.wintypes as wt
import fnmatch
import locale
import mmap
import msvcrt
import os
import shutil
import subprocess
import sys
import time
import winreg

import config

HERE = os.path.dirname(os.path.abspath(__file__))
MAIN = os.path.join(HERE, "main.py")

# "TOTClient-Win64-Shipping.exe" on Steam; the middle part names the platform.
GAME_PROCESS = "totclient*-shipping.exe"

# Names what the running copies share. Tests set their own, so that they never
# meet the copy the user has running.
_SHARED = "Local\\" + os.environ.get("BETTER_OUTLAST_INSTANCE", "BetterOutlastPresence")

LINK_NAME = config.NAME + ".lnk"

# Where the installer notes what it did. The tests have their own.
UNINSTALL_KEY = os.environ.get("BETTER_OUTLAST_UNINSTALL_KEY",
                               "Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\" + config.NAME)

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_u32 = ctypes.WinDLL("user32", use_last_error=True)

_ERROR_ALREADY_EXISTS = 183
_INVALID_HANDLE = ctypes.c_void_p(-1).value
_SYNCHRONIZE = 0x00100000
_EVENT_MODIFY_STATE = 0x0002
_GENERIC_READ = 0x80000000
_SHARE_ALL = 0x7                    # read, write and delete
_OPEN_EXISTING = 3
_DETACHED = 0x00000008 | 0x00000200  # no console, and not part of our group


class _ProcessEntry(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ProcessID", wt.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wt.DWORD),
                ("cntThreads", wt.DWORD), ("th32ParentProcessID", wt.DWORD),
                ("pcPriClassBase", wt.LONG), ("dwFlags", wt.DWORD), ("szExeFile", wt.WCHAR * 260)]


class _PowerStatus(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                ("BatteryLifeTime", wt.DWORD), ("BatteryFullLifeTime", wt.DWORD)]


def declare(library, name, result, *arguments):
    """Tell ctypes what a Windows function takes and returns."""
    function = getattr(library, name)
    function.restype = result
    function.argtypes = arguments


declare(_k32, "CreateToolhelp32Snapshot", wt.HANDLE, wt.DWORD, wt.DWORD)
declare(_k32, "Process32FirstW", wt.BOOL, wt.HANDLE, ctypes.POINTER(_ProcessEntry))
declare(_k32, "Process32NextW", wt.BOOL, wt.HANDLE, ctypes.POINTER(_ProcessEntry))
declare(_k32, "CreateMutexW", wt.HANDLE, ctypes.c_void_p, wt.BOOL, wt.LPCWSTR)
declare(_k32, "CreateEventW", wt.HANDLE, ctypes.c_void_p, wt.BOOL, wt.BOOL, wt.LPCWSTR)
declare(_k32, "OpenEventW", wt.HANDLE, wt.DWORD, wt.BOOL, wt.LPCWSTR)
declare(_k32, "SetEvent", wt.BOOL, wt.HANDLE)
declare(_k32, "ResetEvent", wt.BOOL, wt.HANDLE)
declare(_k32, "WaitForSingleObject", wt.DWORD, wt.HANDLE, wt.DWORD)
declare(_k32, "CloseHandle", wt.BOOL, wt.HANDLE)
declare(_k32, "OpenProcess", wt.HANDLE, wt.DWORD, wt.BOOL, wt.DWORD)
declare(_k32, "CreateFileW", wt.HANDLE, wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p,
        wt.DWORD, wt.DWORD, wt.HANDLE)
declare(_k32, "GetSystemPowerStatus", wt.BOOL, ctypes.POINTER(_PowerStatus))
declare(_k32, "GetUserDefaultUILanguage", wt.WORD)
declare(_k32, "GetStdHandle", wt.HANDLE, wt.DWORD)
declare(_k32, "GetConsoleMode", wt.BOOL, wt.HANDLE, ctypes.POINTER(wt.DWORD))
declare(_k32, "SetConsoleMode", wt.BOOL, wt.HANDLE, wt.DWORD)
declare(_k32, "SetConsoleTitleW", wt.BOOL, wt.LPCWSTR)
declare(_k32, "GetConsoleWindow", wt.HWND)
declare(_k32, "GetConsoleProcessList", wt.DWORD, ctypes.POINTER(wt.DWORD), wt.DWORD)
declare(_u32, "IsIconic", wt.BOOL, wt.HWND)
declare(_u32, "IsWindowVisible", wt.BOOL, wt.HWND)
declare(_u32, "GetClassNameW", ctypes.c_int, wt.HWND, wt.LPWSTR, ctypes.c_int)
declare(_u32, "GetAncestor", wt.HWND, wt.HWND, wt.UINT)
declare(_u32, "ShowWindow", wt.BOOL, wt.HWND, ctypes.c_int)
declare(_u32, "SetForegroundWindow", wt.BOOL, wt.HWND)


# --- the game ---------------------------------------------------------------

def running(pattern=GAME_PROCESS):
    """Whether a program whose name fits is running."""
    snapshot = _k32.CreateToolhelp32Snapshot(0x2, 0)    # the list of processes
    if not snapshot or snapshot == _INVALID_HANDLE:
        return False
    try:
        entry = _ProcessEntry()
        entry.dwSize = ctypes.sizeof(entry)
        more = _k32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            if fnmatch.fnmatchcase(entry.szExeFile.lower(), pattern):
                return True
            more = _k32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        _k32.CloseHandle(snapshot)
    return False


def open_shared(path):
    """Open a file for reading while leaving others free to rename or delete it.

    Python's own open() would not: a game restarted after a crash could then
    not set its old log aside, and would write to another file than the one
    this tool reads.
    """
    handle = _k32.CreateFileW(path, _GENERIC_READ, _SHARE_ALL, None, _OPEN_EXISTING, 0, None)
    if not handle or handle == _INVALID_HANDLE:
        raise ctypes.WinError(ctypes.get_last_error())
    return os.fdopen(msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY), "rb")


# --- one copy at a time -----------------------------------------------------

class Instance:
    """The one copy that runs, and the signal that stops it.

    Two cards from two copies would replace each other on Discord. A new copy
    therefore asks the one before it to stop, and waits for it to be gone.
    """

    def __init__(self):
        self.ended_by_user = False      # rather than by another copy taking over
        self._mutex = None
        self._pid = None
        self._flags = {}
        self._stop = _k32.CreateEventW(None, True, False, None)

    def acquire(self):
        """Become the running copy. False when another one already is."""
        mutex = _k32.CreateMutexW(None, False, _SHARED)
        if ctypes.get_last_error() == _ERROR_ALREADY_EXISTS:
            _k32.CloseHandle(mutex)
            return False
        self._mutex = mutex
        _k32.CloseHandle(self._stop)
        self._stop = _k32.CreateEventW(None, True, False, _SHARED + ".stop")
        _k32.ResetEvent(self._stop)
        self._pid = _shared_pid()
        self._pid[:] = os.getpid().to_bytes(4, "little")
        return True

    def take_over(self, timeout=8.0):
        """Stop the other copy and take its place. False if it does not let go."""
        deadline = time.monotonic() + timeout
        while not self.acquire():
            request_stop()
            if time.monotonic() > deadline:
                return False
            time.sleep(0.05)
        return True

    def release(self):
        for name in list(self._flags):
            self.flag(name, False)
        if self._mutex:
            self._pid.close()
            _k32.CloseHandle(self._mutex)
            self._mutex = None

    # Something about the running copy the next one may want to know, for as
    # long as it runs: that it has no window, that the user hid the card.

    def flag(self, name, raised=True):
        if raised and self._mutex and name not in self._flags:
            self._flags[name] = _k32.CreateEventW(None, True, False, "%s.%s" % (_SHARED, name))
        elif not raised and name in self._flags:
            _k32.CloseHandle(self._flags.pop(name))

    # The stop signal, whether it comes from the keyboard, from the window
    # closing or from another copy.

    def stop(self, by_user=True):
        self.ended_by_user = by_user
        _k32.SetEvent(self._stop)

    def stopping(self):
        return self.wait(0)

    def wait(self, seconds):
        """Sleep, but wake up at once when asked to stop. True when asked."""
        return _k32.WaitForSingleObject(self._stop, max(0, int(seconds * 1000))) == 0


def _shared_pid():
    """Where the running copy writes its process id. Zero while there is none."""
    return mmap.mmap(-1, 4, _SHARED + ".pid")


def _open_event(name):
    return _k32.OpenEventW(_EVENT_MODIFY_STATE | _SYNCHRONIZE, False, "%s.%s" % (_SHARED, name))


def flagged(name):
    """Whether the running copy has raised that flag."""
    handle = _open_event(name)
    if handle:
        _k32.CloseHandle(handle)
    return bool(handle)


def request_stop():
    """Ask the running copy to stop. False when there is none."""
    handle = _open_event("stop")
    if not handle:
        return False
    _k32.SetEvent(handle)
    _k32.CloseHandle(handle)
    return True


def is_running():
    """Whether a copy of this tool is running."""
    probe = _k32.CreateMutexW(None, False, _SHARED)
    found = ctypes.get_last_error() == _ERROR_ALREADY_EXISTS
    _k32.CloseHandle(probe)
    return found


def stop_running(timeout=8.0):
    """Stop the running copy. True once its process has ended.

    It lets go of its name a little earlier, but until it has ended its files
    can be neither replaced nor deleted, which is what an update is after.
    """
    deadline = time.monotonic() + timeout
    with _shared_pid() as shared:
        pid = int.from_bytes(shared[:], "little")
    process = _k32.OpenProcess(_SYNCHRONIZE, False, pid) if pid not in (0, os.getpid()) else None
    try:
        while is_running():
            request_stop()
            if time.monotonic() > deadline:
                return False
            time.sleep(0.05)
        left = max(0, int((deadline - time.monotonic()) * 1000))
        return not process or _k32.WaitForSingleObject(process, left) == 0
    finally:
        if process:
            _k32.CloseHandle(process)


# --- in the background, and with Windows ------------------------------------

def _python(name):
    """This same Python under another name, or None."""
    beside = os.path.join(os.path.dirname(sys.executable), name)
    return beside if os.path.exists(beside) else shutil.which(name)


def pythonw():
    """The Python that opens no window, or None."""
    return _python("pythonw.exe")


def start_background(*arguments):
    """Start a copy without a window. False when that cannot be done."""
    program = pythonw()
    if not program:
        return False
    try:
        subprocess.Popen([program, MAIN, "--background", *arguments], cwd=HERE, close_fds=True,
                         creationflags=_DETACHED)
    except OSError:
        return False
    return True


def installed():
    """What the installer noted about this copy, by name. Empty if it did not put it here."""
    values = {}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as key:
            for index in range(winreg.QueryInfoKey(key)[1]):
                name, value, _ = winreg.EnumValue(key, index)
                values[name] = value
    except OSError:
        pass
    here = os.path.normcase(values.get("InstallLocation", "")) == os.path.normcase(HERE)
    return values if here else {}


def open_console():
    """Start a copy with a window. It takes over from the one that runs."""
    link = os.path.join(installed().get("StartMenuFolder", ""), LINK_NAME)
    if os.path.isabs(link) and os.path.exists(link):
        os.startfile(link)          # the installer's shortcut, which gives the window its icon
    else:
        subprocess.Popen([_python("python.exe"), MAIN], cwd=HERE, close_fds=True,
                         creationflags=subprocess.CREATE_NEW_CONSOLE)


def open_notepad(path):
    subprocess.Popen([os.path.join(os.environ["SYSTEMROOT"], "System32", "notepad.exe"), path],
                     close_fds=True)


def icon():
    """The icon's file: next to the program once installed, with the installer's files before that."""
    beside = os.path.join(HERE, "icon.ico")
    return beside if os.path.exists(beside) else os.path.join(HERE, "installer", "icon.ico")


def startup_link():
    return os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu",
                        "Programs", "Startup", LINK_NAME)


def starts_with_windows():
    return os.path.exists(startup_link())


def start_with_windows(wanted):
    """Create or remove the Startup shortcut. Returns what went wrong, or None."""
    link = startup_link()
    if not wanted:
        try:
            os.remove(link)
        except FileNotFoundError:
            pass
        except OSError as exc:
            return str(exc)
        return None
    program = pythonw()
    if not program:
        return "pythonw.exe"

    def quoted(text):
        return "'%s'" % str(text).replace("'", "''")

    script = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut(%s);$s.TargetPath=%s;"
              "$s.Arguments=%s;$s.WorkingDirectory=%s;$s.IconLocation=%s;$s.Save()"
              % (quoted(link), quoted(program), quoted('"%s" --background' % MAIN), quoted(HERE),
                 quoted(icon())))
    try:
        done = subprocess.run(["powershell", "-NoProfile", "-Command", script],
                              capture_output=True, text=True, timeout=60,
                              creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return str(exc)
    if done.returncode or not os.path.exists(link):
        return done.stderr.strip() or "powershell"
    return None


# --- the computer -----------------------------------------------------------

def windows_language():
    """The language Windows is displayed in, like 'fr-CA'."""
    return locale.windows_locale.get(_k32.GetUserDefaultUILanguage(), "en").replace("_", "-")


def short_path(path):
    """A path without the user's name in it: the window may well be on a stream."""
    for name in ("LOCALAPPDATA", "USERPROFILE"):
        folder = os.environ.get(name)
        if folder and os.path.normcase(path).startswith(os.path.normcase(folder) + os.sep):
            return "%%%s%%%s" % (name, path[len(folder):])
    return path


def battery():
    """(percent, plugged in); the percentage is None on a computer without one."""
    status = _PowerStatus()
    if not _k32.GetSystemPowerStatus(ctypes.byref(status)):
        return None, True
    percent = status.BatteryLifePercent
    # Flag 128 is "no battery", 255 "unknown", and 255 percent says so too.
    if status.BatteryFlag in (128, 255) or percent > 100:
        return None, True
    return percent, status.ACLineStatus == 1


# --- the console window -----------------------------------------------------

_STDIN, _STDOUT = wt.DWORD(-10), wt.DWORD(-11)
_ANSI = 0x1 | 0x2 | 0x4             # processed output, wrapping, escape sequences
_EXTENDED_FLAGS, _QUICK_EDIT = 0x80, 0x40
_ROOT_OWNER, _RESTORE = 3, 9


def _console_mode(which, value=None):
    """Read, or set, a console mode. None when there is no such console."""
    handle, mode = _k32.GetStdHandle(which), wt.DWORD()
    if not handle or not _k32.GetConsoleMode(handle, ctypes.byref(mode)):
        return None
    if value is not None and not _k32.SetConsoleMode(handle, value):
        return None
    return mode.value


def enable_ansi():
    """Turn on colours and cursor movement. False if this console has none."""
    return _console_mode(_STDOUT, _ANSI) is not None


class QuickEditOff:
    """Keep a click in the window from freezing whatever writes to it.

    With quick edit on, which is the default, a click starts a selection and
    Windows holds every write back until it is over.
    """

    def __enter__(self):
        self._mode = _console_mode(_STDIN)
        if self._mode is not None:
            _console_mode(_STDIN, (self._mode & ~_QUICK_EDIT) | _EXTENDED_FLAGS)
        return self

    def __exit__(self, *_):
        if self._mode is not None:
            _console_mode(_STDIN, self._mode | _EXTENDED_FLAGS)


def set_title(text):
    _k32.SetConsoleTitleW(text)


def owns_window():
    """Whether someone sees a window that closes along with us, taking away what it says."""
    window = _k32.GetConsoleWindow()
    if not window:
        return False
    kind = ctypes.create_unicode_buffer(64)
    _u32.GetClassNameW(window, kind, 64)
    # Windows Terminal stands behind a window of another kind, never shown.
    if kind.value == "ConsoleWindowClass" and not _u32.IsWindowVisible(window):
        return False
    return _k32.GetConsoleProcessList((wt.DWORD * 2)(), 2) == 1


def minimised():
    window = _k32.GetConsoleWindow()
    return bool(window and _u32.IsIconic(window))


def show_console():
    """Bring our own window to the front."""
    window = _k32.GetConsoleWindow()
    if window:
        # The window we know of belongs to the real one in Windows Terminal, and
        # to nobody elsewhere.
        window = _u32.GetAncestor(window, _ROOT_OWNER)
        if _u32.IsIconic(window):
            _u32.ShowWindow(window, _RESTORE)
        _u32.SetForegroundWindow(window)


class CloseGuard:
    """Ctrl+C and the window closing both end the tool the clean way.

    Windows kills the program as soon as the handler returns from a closing
    window, or after about five seconds, so the handler waits for the card to
    be cleared.
    """

    def __init__(self, on_close, finished):
        kind = ctypes.WINFUNCTYPE(wt.BOOL, wt.DWORD)

        def handler(event):
            on_close(event < 5)         # 5 and 6: Windows itself is closing
            if event >= 2:              # not the keyboard
                finished.wait(4.5)
            return True

        self._handler = kind(handler)   # kept, or it would be freed while in use
        _k32.SetConsoleCtrlHandler(self._handler, True)

    def remove(self):
        _k32.SetConsoleCtrlHandler(self._handler, False)
