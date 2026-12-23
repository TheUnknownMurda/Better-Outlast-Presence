"""The console window: the terminal Murkoff would observe you from.

Nothing in here decides anything. The rest of the tool notes what happens in a
`Scene`, and a thread of its own draws it a few times a second, so a window
that is slow, frozen or being resized never holds up the presence.
"""

import collections
import logging
import msvcrt
import os
import random
import sys
import threading
import time
import unicodedata

import config
import strings
import system
from game_constants import FAILED, HUNT, INVASION
from GameInfo import (CONNECTING, IMPOSTER, IN_TRIAL, INTRO, LOADING, LOBBY,
                      MATCHMAKING, MENU, RESULTS, TRIAL_PHASES, clock)
from thumbnails import LEVELS, SIZE, THUMBNAILS

log = logging.getLogger(__name__)

FRAMES = 4                  # per second
KEY_WAIT = 0.05             # how long a key press can go unnoticed
JOURNAL_LINES = 200
PULSE_BEATS = 400

ui = strings.ui


# --- colours ----------------------------------------------------------------

# The glow of a night vision tube, from unlit to burnt in, and the same tube
# seen in alarm and switched off.
_TUBES = {
    "night": ((0.0, (5, 10, 7)), (0.25, (8, 48, 25)), (0.5, (24, 112, 54)),
              (0.75, (88, 200, 102)), (1.0, (214, 255, 204))),
    "alarm": ((0.0, (12, 5, 5)), (0.25, (58, 12, 11)), (0.5, (138, 26, 22)),
              (0.75, (228, 74, 54)), (1.0, (255, 220, 196))),
    "off": ((0.0, (7, 9, 8)), (0.25, (24, 30, 27)), (0.5, (58, 68, 62)),
            (0.75, (112, 126, 118)), (1.0, (196, 208, 200))),
}
_STEPS = len(LEVELS)


def _glow(tube, light):
    """The colour of a tube lit between 0 and 1."""
    stops = _TUBES[tube]
    light = min(1.0, max(0.0, light))
    for (low, dark), (high, bright) in zip(stops, stops[1:]):
        if light <= high:
            part = (light - low) / (high - low)
            return tuple(round(a + (b - a) * part) for a, b in zip(dark, bright))


def _style(ink, paper=None, bold=False):
    """The escape sequence for one kind of text."""
    paper = paper or _TUBES["night"][0][1]
    return "\x1b[0%s;38;2;%d;%d;%d;48;2;%d;%d;%dm" % ((";1" if bold else "",) + tuple(ink) + tuple(paper))


_RAMPS = {tube: [_glow(tube, (i / (_STEPS - 1)) ** 1.15) for i in range(_STEPS)] for tube in _TUBES}

FAINT = _style(_glow("night", 0.34))
DIM = _style(_glow("night", 0.54))
TEXT = _style(_glow("night", 0.74))
BRIGHT = _style(_glow("night", 0.92), bold=True)
LABEL = _style(_TUBES["night"][0][1], _glow("night", 0.62), bold=True)
RED = _style((236, 62, 50), bold=True)
RED_DIM = _style((140, 38, 32))
AMBER = _style((238, 182, 78))
CHIP = _style((236, 244, 238), (28, 78, 46))
_NONE = "\x1b[0m"


# --- a grid of characters ----------------------------------------------------

def _cells(text):
    """(character, columns) pairs: names can be Japanese, or carry an emoji."""
    for char in text:
        if unicodedata.category(char) in ("Mn", "Me", "Cf", "Cc", "Cs"):
            continue
        if ord(char) > 0xFFFF:
            char = "?"
        yield char, 2 if unicodedata.east_asian_width(char) in "WF" else 1


def measure(text):
    return sum(columns for _, columns in _cells(text))


def fit(text, width):
    """The text cut to a number of columns, with a mark where it was cut."""
    if measure(text) <= width:
        return text
    kept, used = [], 0
    for char, columns in _cells(text):
        if used + columns > width - 1:
            break
        kept.append(char)
        used += columns
    return "".join(kept).rstrip() + "…" if width > 0 else ""


def wrap(text, width, lines):
    """The text on at most so many lines, broken between words."""
    rows = [""]
    for word in text.split():
        longer = (rows[-1] + " " + word).strip()
        if measure(longer) <= width or not rows[-1]:
            rows[-1] = longer
        else:
            rows.append(word)
    if len(rows) > lines:
        rows = rows[:lines - 1] + [" ".join(rows[lines - 1:])]
    return [fit(row, width) for row in rows]


class Canvas:
    """What the window shows. Writing outside of it is cut, not an error."""

    def __init__(self, width, height):
        self.width, self.height = width, height
        self._chars = [[" "] * width for _ in range(height)]
        self._styles = [[TEXT] * width for _ in range(height)]

    def put(self, x, y, text, style=TEXT):
        """Write a text. Returns the column that follows it."""
        for char, columns in _cells(text):
            if 0 <= y < self.height and 0 <= x and x + columns <= self.width:
                self._chars[y][x], self._styles[y][x] = char, style
                if columns == 2:
                    self._chars[y][x + 1], self._styles[y][x + 1] = "", style
            x += columns
        return x

    def right(self, x, y, text, style=TEXT):
        """Write a text that ends before a column."""
        self.put(x - measure(text), y, text, style)

    def fill(self, x, y, width, char, style):
        if width > 0:
            self.put(x, y, char * width, style)

    def nudge(self, y, start, end, by):
        """Shift part of a row sideways, as a bad tape does."""
        for grid, blank in ((self._chars, " "), (self._styles, TEXT)):
            part = grid[y][start:end]
            moved = [blank] * abs(by) + part if by > 0 else part[-by:] + [blank] * -by
            grid[y][start:end] = moved[:len(part)]

    def row(self, y):
        """One row as the console takes it."""
        out, current = [], None
        for char, style in zip(self._chars[y], self._styles[y]):
            if style != current:
                out.append(style)
                current = style
            out.append(char)
        return "".join(out)

    def text(self):
        """Everything without its colours, for the tests."""
        return "\n".join("".join(row).rstrip() for row in self._chars)


# --- what there is to show ---------------------------------------------------

def describe(session):
    """A session as the console shows it, copied.

    The drawing thread works from this copy, so it never catches the session
    in the middle of a log line.
    """
    card = session.build_payload()
    if card is None:
        return None
    in_trial = session.game_phase in TRIAL_PHASES
    party = session.player_count if in_trial else None
    return {
        "phase": session.game_phase, "card": card,
        "since": session.phase_started_at,
        "alarm": session.role == IMPOSTER or session.trial_result == FAILED,
        "subject": session.player_name if config.SHOW_PLAYER_NAME else None,
        "site": (session.trial_map if in_trial
                 else ui("site_menu" if session.game_phase in (MENU, CONNECTING) else "site_lobby")),
        "therapy": session.difficulty_text(ui) if in_trial and session.program != HUNT else None,
        "program": session.program_text if in_trial else None,
        "party": party,
        "variators": ", ".join(session.variator_names),
        "server": session.server,
        "season": session.season,
        "last": session.last_trial_text(ui),
    }


class Scene:
    """Everything a frame is drawn from. Written by the tool, read by the drawing."""

    def __init__(self, stats=None):
        self.view = None            # describe(), or None without a game to watch
        self.game = False           # the game runs, even if it said nothing yet
        self.stats = stats
        self.link = "wait"          # see the "link_" strings
        self.hidden = False
        self.resumes = False        # a copy without a window takes over from this one
        self.show_stats = False
        self.journal = collections.deque(maxlen=JOURNAL_LINES)   # (time, level, text)
        self.pulse = collections.deque([0] * PULSE_BEATS, maxlen=PULSE_BEATS)
        self.battery = (None, True)
        self.started_at = time.time()
        self.now = self.started_at
        self.frame = 0
        self.disturbed = 0          # frames of bad picture left
        self._lines = 0             # log lines since the last frame
        self._recent = collections.deque(maxlen=5 * FRAMES)

    def look(self, session):
        """The game, or the player in it, did something."""
        view = describe(session) if session else None
        before = self.view["phase"] if self.view else None
        if (view["phase"] if view else None) != before:
            self.disturbed = 3
        self.view = view

    def heard(self, lines):
        """The game wrote so many lines to its log."""
        self._lines += lines

    @property
    def rate(self):
        """Lines the game writes to its log per second, over the last five."""
        return sum(self._recent) * FRAMES / len(self._recent) if self._recent else 0

    def step(self):
        """On to the next frame."""
        self.now = time.time()
        self.frame += 1
        self.disturbed = max(0, self.disturbed - 1)
        lines, self._lines = self._lines, 0
        self._recent.append(lines)
        # A heartbeat: up with what was written, and a dip after a strong one.
        beat = 0 if not lines else 1 if lines < 12 else 2
        after = -1 if self.pulse[-1] == 2 else 0
        self.pulse.append(beat or after)


class JournalHandler(logging.Handler):
    """Puts the tool's messages on the screen."""

    def __init__(self, scene):
        super().__init__()
        self._scene = scene

    def emit(self, record):
        self._scene.journal.append((record.created, record.levelno, record.getMessage()))


# --- the picture -------------------------------------------------------------

_LIGHT = {char: level for level, char in enumerate(LEVELS)}
_dot_styles = {}


def _dots(tube, top, bottom):
    """The style that paints two dots with one half block."""
    key = tube, top, bottom
    if key not in _dot_styles:
        _dot_styles[key] = _style(_RAMPS[tube][top], _RAMPS[tube][bottom])
    return _dot_styles[key]


def _picture(scene):
    """(tube, rows of brightness): the artwork on the card, or what a camera without one shows."""
    view = scene.view
    calm = not config.CONSOLE_EFFECTS
    if view is None or scene.hidden:
        # Static. Held still when effects are off, and slower than the rest.
        noise = random.Random(0 if calm else scene.frame // 2)
        dots = [[int(noise.random() ** 2.2 * 30) for _ in range(SIZE)] for _ in range(SIZE)]
        if not calm:
            band = scene.frame % (SIZE + 10)
            for y in range(max(0, band - 4), min(SIZE, band)):
                dots[y] = [min(_STEPS - 1, dot + 14) for dot in dots[y]]
        return "off" if scene.hidden else "night", dots

    text = THUMBNAILS.get(view["card"].get("large_image")) or THUMBNAILS["murkoff"]
    dots = [[_LIGHT[char] for char in text[y * SIZE:(y + 1) * SIZE]] for y in range(SIZE)]
    if not calm:
        if scene.disturbed:
            tear = random.Random(scene.frame)
            for y in range(SIZE):
                by = tear.randrange(-9, 10) if tear.random() < 0.6 else 0
                dots[y] = [min(_STEPS - 1, dot + tear.randrange(18)) for dot in dots[y][by:] + dots[y][:by]]
        else:
            scan = scene.frame % (2 * SIZE)     # the line sweeping down, then a rest
            if scan < SIZE:
                dots[scan] = [min(_STEPS - 1, dot + 9) for dot in dots[scan]]
    return "alarm" if view["alarm"] else "night", dots


def _draw_picture(canvas, x, y, scene):
    tube, dots = _picture(scene)
    for row in range(SIZE // 2):
        for column, (top, bottom) in enumerate(zip(dots[2 * row], dots[2 * row + 1])):
            canvas.put(x + column, y + row, "▀", _dots(tube, top, bottom))

    def caption(row, text, ink):
        """Text laid over the picture, which stays visible around the letters."""
        text = fit(text, SIZE - 2)
        for column, char in enumerate(text, 1):
            dot = dots[2 * row + 1][min(column, SIZE - 1)]
            canvas.put(x + column, y + row, char, _style(ink, _RAMPS[tube][dot // 3], bold=True))

    if scene.hidden or scene.view is None:
        text = " %s " % ui("ui_hidden" if scene.hidden else "ui_no_signal")
        canvas.put(x + max(0, (SIZE - measure(text)) // 2), y + SIZE // 4, fit(text, SIZE), LABEL)
        return
    site = scene.view["site"]
    if site:
        caption(SIZE // 2 - 1, site.upper(), (236, 255, 230))


# --- the parts of the screen --------------------------------------------------

_LETTERS = {        # 3 dots wide, 6 high; two dots to a character
    "A": "### #.# #.# ### #.# #.#", "B": "##. #.# ##. #.# #.# ##.",
    "C": "### #.. #.. #.. #.. ###", "E": "### #.. ##. #.. #.. ###",
    "L": "#.. #.. #.. #.. #.. ###", "N": "#..# ##.# ##.# #.## #.## #..#",
    "O": "### #.# #.# #.# #.# ###", "P": "### #.# #.# ### #.. #..",
    "R": "##. #.# #.# ##. #.# #.#", "S": "### #.. ### ..# ..# ###",
    "T": "### .#. .#. .#. .#. .#.", "U": "#.# #.# #.# #.# #.# ###",
}
_HALVES = {"..": " ", "#.": "▀", ".#": "▄", "##": "█"}
TITLE = ("BETTER", "OUTLAST", "PRESENCE")


def _lettering(word):
    """A word in block letters, as three rows of text."""
    rows = [" ".join(_LETTERS[letter].split()[dot] for letter in word).replace(" ", ".")
            for dot in range(6)]
    return ["".join(_HALVES[a + b] for a, b in zip(rows[y], rows[y + 1])) for y in (0, 2, 4)]


_TITLE_ROWS = [_lettering(word) for word in TITLE]
TITLE_WIDTH = sum(len(rows[0]) for rows in _TITLE_ROWS) + 3 * (len(TITLE) - 1)


def _title_style(word, row):
    """The game's name glows, the words around it do not."""
    light = (0.98, 0.84, 0.66) if word == 1 else (0.60, 0.50, 0.40)
    return _style(_glow("night", light[row]))


def _draw_title(canvas, x, y, scene):
    for word, rows in enumerate(_TITLE_ROWS):
        for row, text in enumerate(rows):
            canvas.put(x, y + row, text, _title_style(word, row))
        x += len(rows[0]) + 3
    if scene.disturbed and config.CONSOLE_EFFECTS:
        shaken = random.Random(scene.frame)
        canvas.nudge(y + shaken.randrange(3), 1, canvas.width - 1, shaken.choice((-3, -2, 2, 3)))


def _draw_heading(canvas, x, y, width, text, note=None, style=DIM):
    """A label followed by a line, and something said at the end of it."""
    end = canvas.put(x, y, " %s " % text, LABEL)
    if note:
        note = " " + note
        canvas.right(x + width, y, note, style)
        width -= measure(note)
    canvas.fill(end, y, x + width - end, "─", FAINT)


def _draw_frame(canvas, scene):
    """The viewfinder: its corners, and what a camera writes in them."""
    w, h = canvas.width, canvas.height
    for y in range(1, h - 1):
        for x in (0, w - 1):
            if y == 1 or y == h - 2:
                canvas.put(x, y, "┃", DIM)
    canvas.put(0, 0, "┏━", DIM)
    canvas.put(w - 2, 0, "━┓", DIM)
    canvas.put(0, h - 1, "┗━", DIM)
    canvas.put(w - 2, h - 1, "━┛", DIM)

    x = 3
    if scene.game:
        lit = scene.frame % (2 * FRAMES) < FRAMES or not config.CONSOLE_EFFECTS
        x = canvas.put(x, 0, "●", RED if lit else RED_DIM)
        x = canvas.put(x + 1, 0, "REC", RED)
    else:
        x = canvas.put(x, 0, "■ " + ui("ui_standby"), DIM)
    hours, rest = divmod(int(scene.now - scene.started_at), 3600)
    canvas.put(x + 2, 0, "%02d:%02d:%02d:%02d" % (hours, *divmod(rest, 60), scene.frame % FRAMES * 6), TEXT)

    percent, plugged = scene.battery
    x = w - 3
    if percent is None:
        canvas.right(x, 0, ui("ui_mains"), DIM)
    else:
        full = max(1, round(percent / 10)) if percent else 0
        style = RED if percent <= 15 and not plugged else TEXT
        canvas.right(x, 0, "%d%%" % percent, style)
        canvas.right(x - 5, 0, "]", DIM)
        canvas.right(x - 6, 0, "■" * full, style)
        canvas.put(x - 16, 0, "□" * (10 - full), FAINT)
        canvas.right(x - 16, 0, "[", DIM)
        if full:
            canvas.put(x - 16, 0, "■" * full + "□" * (10 - full), style)
        if w >= 70:
            canvas.right(x - 18, 0, ui("ui_mains" if plugged else "ui_battery"), DIM)


def _draw_card(canvas, x, y, width, rows, scene):
    """The words on the card, laid out as Discord does."""
    view = scene.view
    if scene.hidden or view is None:
        note = ("ui_hidden_note", AMBER) if scene.hidden else ("ui_waiting", TEXT)
        lines = [(line, BRIGHT) for line in wrap(ui("ui_nothing"), width, 2)]
        if scene.hidden or not scene.game:
            lines += [(line, note[1]) for line in wrap(ui(note[0]), width, 2)]
        for row, (line, style) in enumerate(lines[:rows - 1], 1):
            canvas.put(x, y + row, line, style)
        return
    card = view["card"]
    canvas.put(x, y, fit(strings.text("game"), width), DIM)
    canvas.put(x, y + 1, fit(card.get("details") or "", width), BRIGHT)
    canvas.put(x, y + 2, fit(card.get("state") or "", width), TEXT)
    row = y + 3
    if card.get("party_size"):
        count, most = card["party_size"]
        end = canvas.put(x, row, "●" * count, TEXT)
        end = canvas.put(end, row, "○" * (most - count), FAINT)
        canvas.put(end + 1, row, ui("ui_party", count=count, most=most), DIM)
        row += 1
    if card.get("start"):
        canvas.put(x, row, ui("ui_elapsed", time=clock(scene.now - card["start"])), TEXT)
    if rows < SIZE // 2:
        return                  # no room for what Discord only shows on hovering
    row = y + 6
    if card.get("small_text"):
        canvas.put(x, row, "■", RED if card.get("small_image") == "impostor" else DIM)
        for line in wrap(card["small_text"], width - 2, 2):
            canvas.put(x + 2, row, line, TEXT)
            row += 1
    for line in wrap(card.get("large_text") or "", width, y + rows - 2 - row):
        canvas.put(x, row, line, DIM)
        row += 1
    end = x
    for button in card.get("buttons") or []:
        text = "  %s  " % button["label"]
        if end + measure(text) <= x + width:
            end = canvas.put(end, y + rows - 1, text, CHIP) + 1


def _leader(canvas, x, y, width, label, value, column, style=TEXT):
    """'SITE ······ Police Station', the way a form is filled in."""
    end = canvas.put(x, y, fit(label, column - 2), DIM)
    canvas.fill(end + 1, y, x + column - end - 2, "·", FAINT)
    canvas.put(x + column, y, fit(value, width - column), style)


def _draw_file(canvas, x, y, width, rows, scene):
    """What is known about the subject."""
    view = scene.view or {}
    column = max(measure(ui("field_" + name)) for name in (
        "subject", "site", "therapy", "program", "group", "variators", "server", "season", "last")) + 4
    blank = "–"
    fields = [("subject", view.get("subject") or "████████ ██████"),
              ("site", view.get("site")),
              ("therapy", view.get("therapy")),
              ("program", view.get("program")),
              ("group", str(view["party"]) if view.get("party") else None),
              ("variators", view.get("variators")),
              ("server", view.get("server")),
              ("season", str(view["season"]) if view.get("season") else None),
              ("last", view.get("last"))]
    spare = rows - len(fields)
    for name, value in fields:
        lines = [value or blank]
        if value and name in ("variators", "last"):
            lines = wrap(value, width - column, 1 + max(0, min(2, spare)))
            spare -= len(lines) - 1
        style = (FAINT if not value else BRIGHT if name in ("site", "therapy")
                 else RED if name == "program" and value == INVASION else TEXT)
        if name == "subject" and not view.get("subject"):
            style = DIM
        _leader(canvas, x, y, width, ui("field_" + name), lines[0], column, style)
        for line in lines[1:]:
            y += 1
            canvas.put(x + column, y, line, style)
        y += 1


def _draw_stats(canvas, x, y, width, rows, scene):
    """The play statistics, in the place of the file."""
    stats, last = scene.stats, y + rows
    tables = [(ui("stat_session"), stats.rows(stats.session)),
              (ui("stat_total"), stats.rows(stats.total))] if stats else []
    tables = [(title, table) for title, table in tables if table]
    if not tables:
        canvas.put(x, y + 1, fit(ui("stat_none"), width), DIM)
        return
    if sum(len(table) + 1 for _, table in tables) > rows:
        # Both do not fit: today's game gets its first lines, the rest goes to
        # the figures that took longer to gather.
        tables[0] = (tables[0][0], tables[0][1][:2])
    column = max(measure(label) for _, table in tables for label, _ in table) + 4
    for title, table in tables:
        if y < last:
            canvas.put(x, y, title, BRIGHT)
        y += 1
        for label, value in table:
            if y < last:
                _leader(canvas, x, y, width, label, value, min(column, width // 2 + 2))
            y += 1


_TRACK = ((LOBBY, "track_lobby"), (MATCHMAKING, "track_search"), (LOADING, "track_loading"),
          (INTRO, "track_wagon"), (IN_TRIAL, "track_trial"), (RESULTS, "track_results"))


def _draw_track(canvas, x, y, width, scene):
    """Where the subject is on the way through a trial."""
    phase = scene.view["phase"] if scene.view else None
    at = next((i for i, (name, _) in enumerate(_TRACK) if name == phase), -1)
    names = [ui(key) for _, key in _TRACK]
    if sum(measure(name) + 4 for name in names) + 2 * len(names) > width:
        # No room for every name: only the one that matters keeps it.
        names = [name if i == at else "" for i, name in enumerate(names)]
    used = sum(measure(name) + (3 if name else 1) for name in names)
    links = len(names) - 1
    room = max(0, width - used - 2 * links)
    for i, name in enumerate(names):
        mark = "●" if i == at else "■" if i < at else "□"
        style = BRIGHT if i == at else TEXT if i < at else FAINT
        x = canvas.put(x, y, mark, RED if i == at and scene.view["alarm"] else style)
        if name:
            x = canvas.put(x + 1, y, name, style) + 1
        if i == links:
            break
        length = room // links + (i < room % links)
        canvas.fill(x + (0 if name else 1), y, length + (1 if name else 0), "━" if i < at else "┄",
                    DIM if i < at else FAINT)
        if i == at and length and config.CONSOLE_EFFECTS:
            canvas.put(x + scene.frame % (length + 1), y, "━", TEXT)
        x += length + 2


def _draw_pulse(canvas, x, y, width, scene):
    """The game's log as a heartbeat, three rows high."""
    beats = list(scene.pulse)[-(width + 1):]
    for column, (before, now) in enumerate(zip(beats, beats[1:])):
        age = (column + 1) / width
        style = (RED_DIM if not scene.game
                 else FAINT if age < 0.3 else DIM if age < 0.65 else TEXT if age < 0.97 else BRIGHT)
        before, now = min(1, before), min(1, now)     # three rows: up, level, down
        if before == now:
            canvas.put(x + column, y + 1 - now, "─", style)
            continue
        canvas.put(x + column, y + 1 - before, "╯" if now > before else "╮", style)
        canvas.put(x + column, y + 1 - now, "╭" if now > before else "╰", style)
        if abs(now - before) == 2:
            canvas.put(x + column, y + 1, "│", style)


def _draw_journal(canvas, x, y, width, rows, scene):
    entries = list(scene.journal)[-rows:]
    for i, (when, level, text) in enumerate(entries):
        newest = i == len(entries) - 1
        style = (RED if level >= logging.ERROR else AMBER if level >= logging.WARNING
                 else TEXT if newest else DIM)
        canvas.put(x, y + i, time.strftime("%H:%M:%S", time.localtime(when)), DIM if newest else FAINT)
        canvas.put(x + 9, y + i, "›" if newest else " ", BRIGHT)
        canvas.put(x + 11, y + i, fit(text.replace("\n", " "), width - 11), style)


_LINK_STYLES = {"on": BRIGHT, "missing": AMBER, "refused": RED}


def _draw_status(canvas, scene):
    """The bottom line: what is linked, and the keys."""
    y, w = canvas.height - 1, canvas.width
    keys = [("H", ui("key_show" if scene.hidden else "key_hide")),
            ("S", ui("key_file" if scene.show_stats else "key_stats")),
            ("Q", ui("key_back" if scene.resumes else "key_quit"))]
    links = [(ui("link_discord"), ui("link_" + scene.link), _LINK_STYLES.get(scene.link, DIM)),
             (ui("link_game"), ui("link_running" if scene.game else "link_closed"),
              BRIGHT if scene.game else DIM)]
    needed = 3 + sum(measure(name) + measure(state) + 6 for name, state, _ in links)
    short = 5 * len(keys)
    if needed + short > w - 1:          # the colour of the mark says it too
        links = [(name, "", style) for name, _, style in links]
    x = 3
    for name, state, style in links:
        x = canvas.put(x, y, "■ ", style)
        x = canvas.put(x, y, name, DIM)
        x = canvas.put(x + 1, y, state, style) + (3 if state else 1)
    named = sum(measure(text) + 7 for _, text in keys)
    if x + named > w - 1:
        keys = [(key, "") for key, _ in keys]
        named = short
    x = w - 1 - named
    for key, text in keys:
        x = canvas.put(x, y, "[%s]" % key, TEXT)
        x = canvas.put(x + 1, y, text, DIM) + (3 if text else 1)


# --- the whole screen ----------------------------------------------------------

_SMALLEST = 46, 12
_FILE_FROM = 100            # columns from which the file gets a column of its own


def draw(canvas, scene):
    """One frame, whatever the size of the window."""
    w, h = canvas.width, canvas.height
    if w < _SMALLEST[0] or h < _SMALLEST[1]:
        _draw_card(canvas, 0, 0, w, h, scene)
        return

    _draw_frame(canvas, scene)
    _draw_status(canvas, scene)
    left, width = 2, w - 4
    picture = w >= 62 and h >= 20
    card = SIZE // 2 if picture else 6

    # What is left over once the card and two messages have their place goes,
    # in that order, to the heartbeat, the title, some air, and more messages.
    spare = h - 2 - (1 + card) - 1 - 3
    pulse = spare >= 4
    spare -= 4 * pulse
    title = spare >= 4 and width >= TITLE_WIDTH
    spare -= 4 * title
    air = spare >= 3
    spare -= 2 * air

    y = 1
    if title:
        _draw_title(canvas, left + 1, y, scene)
        for row, text in enumerate((ui("ui_terminal"), "v" + config.VERSION)):
            if left + 1 + TITLE_WIDTH + 2 + measure(text) <= w - 3:
                canvas.right(w - 3, y + row, text, DIM if row else TEXT)
        y += 4

    wide = w >= _FILE_FROM
    file_width = max(44, width * 2 // 5) if wide else 0
    card_width = width - file_width - (2 if wide else 0)
    _draw_heading(canvas, left, y, card_width, ui("ui_feed"))
    x = left
    if picture:
        _draw_picture(canvas, x, y + 1, scene)
        x += SIZE + 2
    _draw_card(canvas, x, y + 1, left + card_width - x, card, scene)
    if wide:
        x = left + card_width + 2
        _draw_heading(canvas, x, y, file_width, ui("ui_stats" if scene.show_stats else "ui_file"))
        side = _draw_stats if scene.show_stats else _draw_file
        side(canvas, x, y + 1, file_width, card, scene)
    elif scene.show_stats and picture:
        for row in range(card):         # no column of its own: in the place of the words
            canvas.fill(x, y + 1 + row, left + width - x, " ", TEXT)
        _draw_stats(canvas, x, y + 1, left + width - x, card, scene)
    y += 1 + card + air

    _draw_track(canvas, left, y, width, scene)
    y += 1 + air
    if pulse:
        flat = not scene.game
        note = ui("ui_flat") if flat else ui("ui_rate", count=round(scene.rate))
        _draw_heading(canvas, left, y, width, ui("ui_pulse"), note, RED_DIM if flat else DIM)
        _draw_pulse(canvas, left, y + 1, width, scene)
        y += 4
    _draw_heading(canvas, left, y, width, ui("ui_journal"))
    _draw_journal(canvas, left, y + 1, width, h - 1 - (y + 1), scene)


class Console:
    """The window itself: a thread that draws the scene and reads the keys."""

    def __init__(self, scene, keys, refresh=None):
        self.scene = scene
        self.failed = None
        self._keys = keys                   # {"q": what to do}
        self._refresh = refresh             # called before each frame
        self._size = None
        self._shown = []
        self._closing = threading.Event()
        self._thread = threading.Thread(target=self._run, name="console", daemon=True)

    def start(self):
        self._thread.start()

    def close(self):
        self._closing.set()
        self._thread.join(2.0)      # not forever: a selection can hold a write

    def _run(self):
        with system.QuickEditOff():
            # The alternate screen: whatever was in the window comes back after.
            self._write("\x1b[?1049h\x1b[?25l")
            try:
                self._loop()
            except Exception as exc:
                self.failed = exc
            finally:
                self._write(_NONE + "\x1b[?25h\x1b[?1049l")
        if self.failed:
            use_plain_log()
            log.error("The console view failed, carrying on without it", exc_info=self.failed)

    def _loop(self):
        due = battery_due = 0.0
        while not self._closing.wait(KEY_WAIT):
            while msvcrt.kbhit():
                key = msvcrt.getwch()
                if key in "\x00\xe0":
                    msvcrt.getwch()         # an arrow or function key, in two parts
                    continue
                action = self._keys.get(key.lower())
                if action:
                    action()
                    due = 0.0
            now = time.monotonic()
            if now < due:
                continue
            due = max(due + 1 / FRAMES, now)
            if now >= battery_due:
                battery_due = now + 15
                self.scene.battery = system.battery()
            if self._refresh:
                self._refresh()
            self.scene.step()
            if not system.minimised():
                self._draw()

    def _draw(self):
        size = os.get_terminal_size(sys.stdout.fileno())
        canvas = Canvas(max(1, size.columns), max(1, size.lines))
        draw(canvas, self.scene)
        rows = [canvas.row(y) for y in range(canvas.height)]
        out = []
        if size != self._size:
            self._size, self._shown = size, [None] * len(rows)
            out.append(_NONE + "\x1b[2J")
        for y, row in enumerate(rows):
            if row != self._shown[y]:
                out.append("\x1b[%d;1H%s" % (y + 1, row))
        self._shown = rows
        if out:
            self._write("".join(out) + _NONE)

    @staticmethod
    def _write(text):
        sys.stdout.write(text)
        sys.stdout.flush()


# --- one line per event ---------------------------------------------------------

def _ink(style, text):
    """A printed text in the ink of a style. The window keeps its own background."""
    return "%sm%s%s" % (style.split(";48;")[0].rstrip("m"), text, _NONE)


class _PlainFormatter(logging.Formatter):
    _TINTS = {logging.WARNING: AMBER, logging.ERROR: RED, logging.DEBUG: "\x1b[90m"}
    _MARKS = {"√": BRIGHT, "×": RED, "·": DIM}      # what the doctor puts before a finding

    def __init__(self, colour, stamped):
        super().__init__("%(asctime)s  %(message)s" if stamped else "%(message)s", datefmt="%H:%M:%S")
        self._colour = colour

    def format(self, record):
        line = super().format(record)
        if not self._colour:
            return line
        mark, text = line[1:2], line[2:]
        if mark in self._MARKS:
            return " %s%s" % (_ink(self._MARKS[mark], mark),
                              text if mark == "√" else _ink(DIM if mark == "·" else AMBER, text))
        tint = self._TINTS.get(record.levelno)
        return _ink(tint, line) if tint else line


def _can_colour():
    return (config.USE_COLOR and "NO_COLOR" not in os.environ and sys.stdout is not None
            and sys.stdout.isatty() and system.enable_ansi())


def banner():
    """The title in block letters, as lines to print. None of it without colours."""
    if not _can_colour():
        return []
    lines = [""]
    for row in range(3):
        lines.append(" " + "   ".join(_ink(_title_style(word, row), rows[row])
                                      for word, rows in enumerate(_TITLE_ROWS)))
    return lines + [""]


def can_draw():
    """Whether there is a window the full view can be drawn in."""
    return config.CONSOLE == "full" and _can_colour() and sys.stdin is not None and sys.stdin.isatty()


def _use(handler):
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(logging.DEBUG if config.VERBOSE else logging.INFO)


def use_plain_log(stamped=True):
    """Print the tool's messages one under the other."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(_PlainFormatter(_can_colour(), stamped))
    _use(handler)


def use_scene_log(scene):
    """Send the tool's messages to the screen's own log."""
    _use(JournalHandler(scene))
