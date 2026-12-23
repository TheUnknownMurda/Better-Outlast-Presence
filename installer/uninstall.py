"""Uninstalls Better Outlast Presence, all but Python and uninstall.bat.

Those two are in use for as long as this runs, so uninstall.bat, which starts
it, deletes them afterwards.

    --yes    ask nothing, keep the settings and the statistics
    --all    ask nothing, delete those as well
"""

import glob
import logging
import msvcrt
import os
import shutil
import sys
import winreg

import console
import strings
import system

log = logging.getLogger("uninstall")
ui = strings.ui

HERE = os.path.dirname(os.path.abspath(__file__))

# What the installer noted. The tests have their own.
KEY = os.environ.get("BETTER_OUTLAST_UNINSTALL_KEY",
                     r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Better Outlast Presence")

PROGRAM = ("*.py", "README.md", "LICENSE", "THIRD_PARTY.md", "icon.ico", "presence.log*")
YOURS = ("config.json", "stats.json", "unknown_trials.txt")


def noted():
    """What the installer wrote down, by name. Empty if this is not an installed copy."""
    values = {}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            for index in range(winreg.QueryInfoKey(key)[1]):
                name, value, _ = winreg.EnumValue(key, index)
                values[name] = value
    except OSError:
        pass
    return values


def ask(question):
    """Yes or no, with one key."""
    agreed = "y", ui("un_yes")[0]
    sys.stdout.write("\n %s  %s " % (question, ui("un_keys")))
    sys.stdout.flush()
    while True:
        key = msvcrt.getwch().lower()
        if key in agreed or key in "n\x1b\x03":
            sys.stdout.write("%s\n" % ui("un_yes" if key in agreed else "un_no"))
            return key in agreed


def delete(paths):
    """Delete files. Returns those that would not go."""
    left = []
    for path in paths:
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
        except OSError:
            left.append(path)
    return left


def shortcuts(installed):
    """The shortcuts the installer made, and the one of `main.py --startup on`, which is the same."""
    menu = installed.get("StartMenuFolder", "")
    links = [installed.get("StartupLink"), installed.get("DesktopLink")]
    if menu:
        links += glob.glob(os.path.join(glob.escape(menu), "*.lnk"))
        links += glob.glob(os.path.join(glob.escape(menu), "*.url"))
    left = delete(filter(None, links))
    if os.path.isdir(menu) and not os.listdir(menu):
        os.rmdir(menu)
    return left


def program():
    """The program itself. This file is still being run: uninstall.bat takes it."""
    here = glob.escape(HERE)
    files = [path for name in PROGRAM for path in glob.glob(os.path.join(here, name))]
    shutil.rmtree(os.path.join(HERE, "__pycache__"), ignore_errors=True)
    return delete(path for path in files if not os.path.samefile(path, __file__))


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    console.use_plain_log(stamped=False)
    strings.set_console_language(system.windows_language())
    for line in console.banner():
        log.info("%s", line)

    installed = noted()
    if os.path.normcase(installed.get("InstallLocation", "")) != os.path.normcase(HERE):
        log.error("%s", ui("un_not_installed"))
        return 1
    asks = not {"--yes", "--all"} & set(sys.argv)
    everything = "--all" in sys.argv
    if asks:
        log.info(" %s", ui("un_intro"))
        if not ask(ui("un_go")):
            return 1
        if any(os.path.exists(os.path.join(HERE, name)) for name in YOURS):
            everything = ask(ui("un_data"))
        log.info("")

    if not system.stop_running():
        log.error(" × %s", ui("msg_busy"))
        left = [HERE]
    else:
        left = shortcuts(installed) + program()
        if everything:
            left += delete(os.path.join(HERE, name) for name in YOURS)
        for path in left:
            log.warning(" × %s", ui("un_left", path=path))
    if not left:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, KEY)
        log.info(" √ %s", ui("un_done"))
        if not everything and any(os.path.exists(os.path.join(HERE, name)) for name in YOURS):
            log.info(" · %s", ui("un_kept", path=HERE))
    if asks:
        sys.stdout.write("\n %s " % ui("un_close"))
        sys.stdout.flush()
        msvcrt.getwch()
    return 1 if left else 0


if __name__ == "__main__":
    sys.exit(main())
