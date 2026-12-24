"""
Default settings of Better Outlast Presence.

To change one, write it in config.json next to this file rather than here:
that file is yours and an update never touches it. The names are the same in
lower case, for example {"language": "fr", "show_region": false}, and a change
is picked up while the tool runs. Most of these also have a command line flag,
which wins over both.
"""

import json
import os

# Where your settings and statistics are kept: next to the program. The tests
# point it somewhere else.
_DATA = os.environ.get("BETTER_OUTLAST_DATA") or os.path.dirname(os.path.abspath(__file__))

# --- Discord ---------------------------------------------------------------

APP_ID = "1453685678012366878"

# Asset key uploaded to the Discord application. Used for the menu, the lobby
# and any trial whose artwork has not been uploaded yet.
DEFAULT_IMAGE = "murkoff"

# What Discord writes next to your name in member lists and profiles:
#   "name"    -> The Outlast Trials
#   "details" -> the first line of the presence, e.g. "Kill the Snitch"
#   "state"   -> the second line, e.g. "Police Station - Standard"
STATUS_DISPLAY = "name"

# Up to two buttons under the presence. Set to None to show none.
BUTTONS = [
    {"label": "Get this presence",
     "url": "https://github.com/TheUnknownMurda/Better-Outlast-Presence"},
]

# --- What the presence shows -----------------------------------------------

SHOW_ELAPSED_TIME = True     # the "XX:XX elapsed" counter
SHOW_PARTY_SIZE = True       # "(2 of 4)" during a trial
MAX_PARTY_SIZE = 4

SHOW_REGION = True           # the server region and ping, e.g. "US East (26 ms)"
SHOW_SEASON = True           # "Season 8" in the image tooltip
SHOW_PROGRAM = True          # "Escalation" or "Trial Maker" before the difficulty
SHOW_VARIATORS = True        # the active variators in the image tooltip
SHOW_RESULT = True           # "Completed in 12:41 - Grade A+" once a trial ends
SHOW_LAST_TRIAL = True       # your last trial as the small image in the Sleep Room
SHOW_MENU_ACTIVITY = True    # "At the Terminal" instead of "In the Sleep Room"

# "Playing chess" while you sit at one of the Sleep Room tables.
SHOW_LOBBY_GAME = True

# Off by default: this is your in-game name, and the presence is public to
# everyone who can see your Discord profile.
SHOW_PLAYER_NAME = False

# --- Wording ---------------------------------------------------------------

# "auto" follows the language the game is running in. Otherwise force a code
# listed in strings.py, for example "en" or "fr".
LANGUAGE = "auto"

# The language of the console window, which only you see. "auto" follows
# Windows.
CONSOLE_LANGUAGE = "auto"

# Reword any single line without editing strings.py, e.g.
#   "text_overrides": {"lobby": "Chilling in the Sleep Room"}
TEXT_OVERRIDES = {}

# --- Statistics ------------------------------------------------------------

TRACK_STATS = True

# --- Game log --------------------------------------------------------------

LOG_PATH = os.path.join(
    os.getenv("LOCALAPPDATA", ""), "OPP", "Saved", "Logs", "OPP.log"
)

# --- Timing, in seconds ----------------------------------------------------

# The game never logs standing up from a Sleep Room table, so the wording is
# dropped this long after sitting down if nothing else cleared it first.
LOBBY_GAME_HOLD = 1800.0

# The same safety net for a search whose end was never logged.
MATCHMAKING_HOLD = 900.0

LOG_POLL_INTERVAL = 1.0      # how often new log lines are read while playing
LOG_POLL_MAX_INTERVAL = 3.0  # slowest poll, reached only when the log is silent
CLIENT_POLL_INTERVAL = 5.0   # how often we check whether the game was launched
RPC_MIN_INTERVAL = 2.0       # shortest wait between two updates sent to Discord
RECONNECT_DELAY = 15.0       # wait between two Discord reconnection attempts

# --- The icon next to the clock ---------------------------------------------

# It is there for as long as the tool runs, with a window or without one: what
# the card shows, a menu to hide it, and the way out.
TRAY_ICON = True

# --- Console ---------------------------------------------------------------

CONSOLE = "full"             # "plain" prints one line per event instead
CONSOLE_EFFECTS = True       # static, picture roll and glitches
USE_COLOR = True
VERBOSE = False              # True -> also print every log line we matched

# --- Your own settings -----------------------------------------------------

_DEFAULTS = {name: value for name, value in globals().items() if name.isupper()
             and not name.startswith("_")}

NAME = "Better Outlast Presence"
VERSION = "1.1.0"

SETTINGS_FILE = os.path.join(_DATA, "config.json")
STATS_FILE = os.path.join(_DATA, "stats.json")

# Trial ids seen in the log that we could not name are appended here, so they
# can be filled in later instead of having to catch the console message.
UNKNOWN_TRIALS_FILE = os.path.join(_DATA, "unknown_trials.txt")

# What the windowless copy has to say, since it has no console to say it in.
JOURNAL_FILE = os.path.join(_DATA, "presence.log")

_CHOICES = {
    "STATUS_DISPLAY": ("name", "details", "state"),
    "CONSOLE": ("full", "plain"),
}

# What a first config.json holds: a blank to fill in, not a copy of the
# defaults, which would freeze today's values into every later version.
_STARTER = """{
  "_help": "Write here only what you want to change, e.g. \\"language\\": \\"fr\\". Every setting is listed in README.md."
}
"""


def _acceptable(name, value):
    """Whether a value from config.json can be used for a setting."""
    if name in _CHOICES:
        return value in _CHOICES[name]
    if name == "BUTTONS":
        return value is None or (
            isinstance(value, list) and len(value) <= 2 and all(
                isinstance(b, dict) and isinstance(b.get("label"), str)
                and 0 < len(b["label"]) <= 32 and isinstance(b.get("url"), str)
                and b["url"].startswith(("https://", "http://")) for b in value))
    if name == "TEXT_OVERRIDES":
        return isinstance(value, dict) and all(isinstance(v, str) for v in value.values())
    default = _DEFAULTS[name]
    if isinstance(default, bool):
        return isinstance(value, bool)
    if isinstance(default, (int, float)):
        return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0
    return isinstance(value, str) and bool(value.strip())


def settings_stamp():
    """Changes whenever config.json is saved. None when there is none."""
    try:
        found = os.stat(SETTINGS_FILE)
    except OSError:
        return None
    return found.st_mtime_ns, found.st_size


def load(path=None):
    """Apply config.json on top of the defaults.

    Returns what was wrong with it as (strings.py key, fields) pairs. Nothing
    in that file can stop the tool: a setting that makes no sense keeps its
    default, and a file that cannot be read changes nothing at all, since it
    may simply be half saved.
    """
    try:
        with open(path or SETTINGS_FILE, encoding="utf-8-sig") as f:
            chosen = json.load(f)
        if not isinstance(chosen, dict):
            raise ValueError("not a list of settings")
    except FileNotFoundError:
        chosen = {}
    except (OSError, ValueError) as exc:
        return [("settings_unreadable", {"error": exc})]

    values, problems = dict(_DEFAULTS), []
    for key, value in chosen.items():
        name = key.upper()
        if key.startswith("_"):
            continue                     # a comment
        if name not in _DEFAULTS:
            problems.append(("settings_unknown", {"name": key}))
        elif not _acceptable(name, value):
            problems.append(("settings_invalid", {"name": key, "value": json.dumps(value)}))
        else:
            values[name] = value
    globals().update(values)        # in one go: other threads read them
    return problems


def create_settings_file():
    """Leave a config.json to fill in, unless there is one already."""
    try:
        with open(SETTINGS_FILE, "x", encoding="utf-8", newline="\r\n") as f:
            f.write(_STARTER)
    except OSError:
        pass
