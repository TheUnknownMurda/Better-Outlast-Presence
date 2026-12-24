"""Turns Outlast Trials log lines into the state shown on Discord."""

import logging
import re
import time
from datetime import datetime

import config
import strings
from game_constants import (COMPLETED, ESCALATION, FAILED, HUNT, INVASION,
                            ROUND_OVER, SOURCE_CHAINED, STAGE_STARTED,
                            artwork_for, canonical_trial, difficulty,
                            lobby_game_key, map_for, markers, menu_pages,
                            placeholder_pages, program_label, regions,
                            stage_phases, trial_names, trial_results,
                            variators)

log = logging.getLogger(__name__)

MENU = "Menu"
CONNECTING = "Connecting"   # from the main menu to a Sleep Room
LOBBY = "Lobby"
MATCHMAKING = "Matchmaking"
LOADING = "Loading trial"
INTRO = "Trial intro"       # in the trial world, but the doors are not open yet
IN_TRIAL = "In trial"
RESULTS = "Results"         # it is over, and the Sleep Room is not there yet
LEAVING = "Leaving"         # gave up on it, and the Sleep Room is not there yet

TRIAL_PHASES = (LOADING, INTRO, IN_TRIAL, RESULTS)
_OUT_OF_TRIAL = (MENU, CONNECTING, LOBBY, MATCHMAKING, LEAVING)
# Searching does not leave the world the player is in, so its menus stay open.
_SAME_WORLD = ({MENU, CONNECTING}, {LOBBY, MATCHMAKING})

# How a trial can end, next to COMPLETED and FAILED.
UNFINISHED = "unfinished"   # left, disconnected or the game was closed
VERSUS = "played"           # against other players: the log names no winner

IMPOSTER = "imposter"
HUNT_PLAYERS = 8            # up to 4v4

# Tuple rather than a dict view: this is scanned once per log line.
_MARKERS = tuple(markers.items())

# Discord's own numbers for config.STATUS_DISPLAY.
_STATUS_DISPLAY = {"name": 0, "state": 1, "details": 2}

_MAX_TOOLTIP = 128          # longer ones are refused by Discord

# [2026.07.31-16.19.32:284][  0]LogLoad: ...
_LOG_TIME = re.compile(r"\[(\d{4})\.(\d{2})\.(\d{2})-(\d{2})\.(\d{2})\.(\d{2}):(\d{3})\]")
# "Selected matchmaking configuration name is: release-7-0-shipping-250521-hub"
# "LogInit: Build: release-7-2-CL-267112"
_BUILD = re.compile(r"release-(\d+)-(\d+)")
# "Pushing menu page: CharacterSheet_C_2147478701"
_WIDGET_SUFFIX = re.compile(r"_C_\d+\s*$")
# "GamePhase changed to StageStarted from StageReady."
_GAME_PHASE = re.compile(r"GamePhase changed to (\w+)")
# "Welcomed by server (Level: /Game/Maps/Lobby/Lobby_Persistent, Game: ...)"
# "LogLoad: LoadMap: 203.0.113.42:7781/Game/Maps/Global/OPP_Persistent?..."
_WORLD = re.compile(r"(?:\(Level: |LoadMap: )([^/\s]*)/Game/Maps/"
                    r"(Global/MainMenu|Lobby/Lobby_Persistent|Global/OPP_Persistent)\b")
# "...?Source=ExperimentFail?ProgramId=programCorePF?Stage=PrisonFarm..."
_SOURCE = re.compile(r"\?Source=(\w+)")
# "Player Id = 'Name' [7APhO] [<profile id>],  Player Slot = 0, IsLocallyControlled = Yes"
_PLAYER_INIT = re.compile(
    r"Player Id = (.+?) \[[^\]\s]+\] \[([0-9a-fA-F-]{36})\],\s*"
    r"Player Slot = \d+, IsLocallyControlled = (Yes|No)")
# "Scoring:   Player Name, profile <profile id>, Team1, grade AMinus (0.846)"
_SCORE = re.compile(r"profile ([0-9a-fA-F-]{36}), .*?\bgrade ([A-Z])(Plus|Minus)?\b")
# "RB:  Variator Active: ExitRush"
_VARIATOR = re.compile(r"Variator Active: (\w+)")
# "Datacenter: us-east-1 32ms (100.00%) Success", or "9999ms (0.00%) Invalid"
_QOS_PING = re.compile(r"Datacenter: ([\w-]+) (\d+)ms \([\d.]+%\) (\w+)")
# "LogRBLobbyGames: Verbose:  Chess: Player: Sam Entered game"
_LOBBY_GAME = re.compile(r"([A-Za-z][A-Za-z_ -]*?): Player: (.+?) Entered game")

_GRADE_SIGN = {"Plus": "+", "Minus": "-", None: ""}

# Closing a menu logs "Switching to game input mode" within milliseconds of
# its "Popping menu page" - measured at 8 ms. Standing up from a table logs
# the same line on its own, seconds away from any pop. One second tells the
# two apart with room to spare.
LEAVE_GRACE = 1.0

_unknown_trials = set()
_unknown_phases = set()


def parse_log_time(line):
    """Epoch seconds for a log line's own timestamp, or None."""
    match = _LOG_TIME.match(line)
    if not match:
        return None
    year, month, day, hour, minute, second, ms = (int(g) for g in match.groups())
    try:
        stamp = datetime(year, month, day, hour, minute, second, ms * 1000)
    except ValueError:
        return None
    return stamp.timestamp()


def clock(seconds):
    """3725 -> '1:02:05', the way a stopwatch shows it."""
    minutes, secs = divmod(int(max(0, seconds)), 60)
    hours, minutes = divmod(minutes, 60)
    return "%d:%02d:%02d" % (hours, minutes, secs) if hours else "%d:%02d" % (minutes, secs)


# The facts below are worded twice, once for the card and once for the console,
# which speak different languages. `say` is strings.text or strings.ui.

def result_text(outcome, seconds, grade, say=strings.text):
    """'Completed in 12:41 - Grade A+', with whatever of it is known."""
    if outcome == VERSUS:
        said = say("result_over")
    elif outcome in (COMPLETED, FAILED):
        key = "result_" + outcome
        timed = {COMPLETED: "_in", FAILED: "_after"}[outcome]
        said = say(key + timed, time=clock(seconds)) if seconds else say(key)
    else:
        said = None
    marks = say("grade", grade=grade) if grade else None
    return " - ".join(part for part in (said, marks) if part) or None


def level_text(level, say=strings.text):
    """'Psychosurgery' for "Insane", or the game's own word for one we do not know."""
    key = difficulty.get(level)
    return say(key) if key else level


def _field(line, key):
    """Read `key: value,` out of a log line without ever raising."""
    _, found, rest = line.partition(key)
    if not found:
        return None
    value = rest.split(",", 1)[0].strip()
    return value if value and value != "None" else None


def _after(line, key):
    """Everything following `key`, trimmed of trailing punctuation."""
    _, found, rest = line.partition(key)
    if not found:
        return None
    return rest.strip().rstrip(".").strip() or None


def _page_key(widget):
    for fragment, key in menu_pages.items():
        if fragment in widget:
            return key
    return None


class GameInfo:
    def __init__(self):
        # where the player is
        self.game_phase = None
        self.activity = None          # strings.py key for a menu sub page
        self._pages = []              # open menu pages as [widget, key], innermost last
        self.phase_started_at = time.time()
        self._before_search = None    # (phase, start) to go back to if it fails
        # While an existing log is replayed, the shift from its clock to real
        # time, so phase starts are taken from the lines themselves. None
        # means lines arrive as the game writes them.
        self.clock_offset = None
        # what they are playing
        self._forget_trial()
        self.streak = 0               # trials since the last Sleep Room, Escalation chains them
        self._source = None           # where the travel URL says they come from
        # what they have played: one record per trial that ended, for the
        # statistics, and the last one that got a result
        self.finished = []
        self.last_trial = None
        # the Sleep Room table they are sitting at, see lobby_games
        self.lobby_game = None
        self.lobby_game_at = None
        self._popped_at = None        # when a menu page last closed
        # picked up along the way
        self.region = None
        self.ping = None
        self._qos_region = None
        self._unpinged = set()        # regions the game got no answer from
        self.season = None
        self.game_language = None
        self.player_name = None
        # Only there to find our own line in the end of trial scores. It is
        # never shown, logged or written anywhere.
        self._profile = None

    def _forget_trial(self):
        self.stage_phase = None       # the trial server's own phase, see stage_phases
        self.trial_id = None
        self.trial_name = None
        self.trial_map = None
        self._difficulty = None
        self.program = None           # wording for a non-standard program
        self.player_count = None
        self.variators = []           # ids, as logged
        self.role = None              # IMPOSTER when invading others
        self.round = 0                # a Hunt has two
        self.trial_result = None      # COMPLETED, FAILED or VERSUS, set as it ends
        self.trial_seconds = 0.0      # time played, once the clock has stopped
        self.grade = None
        self.large_image = config.DEFAULT_IMAGE
        self._clock_from = None       # log time the doors opened, while they are open
        self._open = False            # started, and not recorded as finished yet

    def __str__(self):
        """What the presence reads, on one line."""
        payload = self.build_payload()
        if payload is None:
            return "Unknown"
        return " | ".join(payload[k] for k in ("details", "state") if payload.get(k))

    def _say(self, level, key, **fields):
        """Tell the player, except about the past an old log is made of."""
        if self.clock_offset is None:
            log.log(level, "%s", strings.ui(key, **fields))

    # -- readable facts ------------------------------------------------------

    def difficulty_text(self, say=strings.text):
        return level_text(self._difficulty, say)

    @property
    def variator_names(self):
        return [variators[v] for v in self.variators if v in variators]

    @property
    def program_text(self):
        """The program worth naming: an Imposter is on Invasion whatever trial he entered."""
        return self.program or (INVASION if self.role == IMPOSTER else None)

    @property
    def server(self):
        if not self.region:
            return None
        if self.ping is None:
            return self.region
        return strings.text("ping", region=self.region, ping=self.ping)

    def last_trial_text(self, say=strings.text):
        if not self.last_trial:
            return None
        last = self.last_trial
        facts = (last["name"], level_text(last["level"], say),
                 result_text(last["outcome"], last["seconds"], last["grade"], say))
        return " - ".join(fact for fact in facts if fact)

    # -- log parsing --------------------------------------------------------

    def consume(self, line):
        """Feed one log line. Returns True when the presence has to change."""
        for marker, event in _MARKERS:
            if marker in line:
                return self._HANDLERS[event](self, line)
        return False

    def take_finished(self):
        """The trials that ended since the last call, for the statistics."""
        done, self.finished = self.finished, []
        return done

    # the worlds

    def _read_world(self, line):
        """A map is loading, or the server says which one it runs."""
        source = _SOURCE.search(line)
        if source:
            self._source = source.group(1)
        world = _WORLD.search(line)
        if not world:
            return False
        host, name = world.groups()
        if name == "Global/MainMenu":
            # Behind a server address it is only the map the travel starts from.
            return self._set_phase(MENU, line) if not host else False
        if name == "Lobby/Lobby_Persistent":
            return self._set_phase(LOBBY, line)
        return self._enter_trial_world(line)

    def _enter_trial_world(self, line):
        if self.game_phase == LOADING:
            return False           # the same load is logged twice
        chained = self.game_phase in TRIAL_PHASES
        if chained:
            # An Escalation run goes from one trial straight to the next, and
            # only after winning it.
            won = self._source == SOURCE_CHAINED
            self._close_trial(self.trial_result or (COMPLETED if won else UNFINISHED), line)
            self._forget_trial()
        self.streak = self.streak + 1 if chained else 1
        return self._set_phase(LOADING, line)

    def _read_matchmaking(self, line):
        if self.game_phase in TRIAL_PHASES:
            return False           # looking for the way back, we are still playing
        if self.game_phase in (CONNECTING, MATCHMAKING, LEAVING):
            return False           # queued, searching, placing: the same search
        # From the main menu the only thing to look for is a Sleep Room.
        phase = CONNECTING if self.game_phase == MENU else MATCHMAKING
        if self.game_phase is not None:
            self._before_search = (self.game_phase, self.phase_started_at)
        return self._set_phase(phase, line)

    def _read_matchmaking_failed(self, line):
        """Cancelled, timed out or failed: back to where it was started."""
        if self.game_phase not in (CONNECTING, MATCHMAKING):
            return False
        phase, started_at = self._before_search or (LOBBY, self._now(line))
        self._set_phase(phase, line)
        self.phase_started_at = started_at
        return True

    # the trial

    def _read_leaving(self, line):
        """The loading screen says the player is on the way out of the trial."""
        if self.game_phase not in (LOADING, INTRO, IN_TRIAL):
            return False           # it was over: its result stays on the card
        return self._set_phase(LEAVING, line)

    def _read_stage_info(self, line):
        # RB:  GameStageInfo changed. Program ID: programCorePF, Trial ID: PF_Trial,
        #      Program difficulty: Insane, Stage: PrisonFarm, Mission: PF_Trial,
        #      Seed: 594594, EffectiveNumberOfPlayers: 1
        # The two ids are the same but in a Rebirth, where only one of them is
        # a trial with a name.
        reported = [i for i in (_field(line, "Trial ID:"), _field(line, "Mission:")) if i]
        known = [canonical_trial(i) for i in reported]
        trial_id = next((i for i in known if i), None) or (reported[0] if reported else None)
        stage = _field(line, "Stage:")
        if not (trial_id or stage) or self.game_phase == LEAVING:
            return False           # emptied on the way out, not a new trial
        players = (_field(line, "EffectiveNumberOfPlayers:")
                   or _field(line, "Players:"))
        before = self._facts()

        self.trial_map = map_for(trial_id or self.trial_id, stage)
        if trial_id and trial_id != self.trial_id:
            self.trial_id = trial_id
            self.trial_name = trial_names.get(trial_id)
        self._difficulty = _field(line, "difficulty:") or self._difficulty
        if self._difficulty == "Undefined":
            self._difficulty = None
        self.program = program_label(_field(line, "Program ID:"))
        if players and players.isdigit():
            self.player_count = int(players)
        # Only artwork that was uploaded, otherwise the presence shows a hole.
        self.large_image = artwork_for(self.trial_id, self.trial_map, config.DEFAULT_IMAGE)
        if trial_id and trial_id not in trial_names and self.program != HUNT:
            self._note_unnamed(trial_id, stage)

        if self.game_phase not in TRIAL_PHASES:
            self._set_phase(LOADING, line)
            return True
        return self._facts() != before

    def _facts(self):
        return (self.trial_id, self.trial_map, self._difficulty, self.program,
                self.player_count, self.large_image)

    def _note_unnamed(self, trial_id, stage):
        """Remember a trial this version has no id for, on disk.

        You are usually mid-trial when this happens and will never see the
        console, so it is also kept in a file you can read afterwards.
        """
        if trial_id in _unknown_trials:
            return
        _unknown_trials.add(trial_id)
        self._say(logging.WARNING, "msg_unknown_trial", trial=trial_id)
        try:
            with open(config.UNKNOWN_TRIALS_FILE, "a+", encoding="utf-8") as f:
                f.seek(0)
                if any(trial_id in row.split("\t") for row in f):
                    return
                f.write("%s\t%s\t%s\t%s\n" % (
                    time.strftime("%Y-%m-%d %H:%M"), trial_id,
                    self.trial_map or "unknown map", stage or ""))
        except OSError:
            pass

    def _read_variator(self, line):
        match = _VARIATOR.search(line)
        if (not match or self.game_phase not in TRIAL_PHASES
                or match.group(1) in self.variators):
            return False
        self.variators.append(match.group(1))
        return (config.SHOW_VARIATORS and match.group(1) in variators
                and self.game_phase in (INTRO, IN_TRIAL))

    def _read_invader(self, line):
        """The loading screen says it is waiting because we are the invader."""
        if self.game_phase not in TRIAL_PHASES or self.role == IMPOSTER:
            return False
        self.role = IMPOSTER
        return self.game_phase in (INTRO, IN_TRIAL)

    def _read_server_note(self, line):
        # "Server GamePhase changed to StageStarted but forcing populating
        # state.": what the server does, while this player is still loading.
        return False

    def _read_game_phase(self, line):
        match = _GAME_PHASE.search(line)
        if not match or match.group(1) == self.stage_phase or self.game_phase == LEAVING:
            return False           # on the way out, the trial goes on without us
        phase = match.group(1)
        if phase not in stage_phases and phase not in _unknown_phases:
            _unknown_phases.add(phase)
            self._say(logging.INFO, "msg_unknown_phase", phase=phase)
        before = self._stage_text()
        self.stage_phase = phase
        if phase == STAGE_STARTED:
            return self._start_trial(line)
        if phase in trial_results:
            return self._end_trial(trial_results[phase], line)
        if phase == ROUND_OVER:
            self._stop_clock(line)
            return False           # the next phase tells if another round follows
        if self.game_phase == RESULTS or not stage_phases.get(phase):
            return False
        if self.game_phase == IN_TRIAL:
            # Back to setting the stage up: the next round of a Hunt.
            self.role = None
            return self._set_phase(INTRO, line)
        if self.game_phase not in TRIAL_PHASES:
            # The trial server is up whether or not its welcome line was seen.
            return self._set_phase(LOADING, line)
        return self.game_phase == INTRO and self._stage_text() != before

    def _read_loaded(self, line):
        # The loading screen dropping is the moment the player actually sees
        # the trial world. Whether that is the intro or the trial itself
        # depends on how far the server has got; with no phase logged at all
        # the trial is assumed to be on, as older builds behaved.
        if self.game_phase != LOADING:
            return False
        if self.stage_phase is None:
            return self._start_trial(line)
        return self._set_phase(INTRO, line)

    def _start_trial(self, line):
        """The doors are open. In a Hunt that happens once per round."""
        self._clock_from = self._log_clock(line)
        self._open = True
        self.round += 1
        if not self._set_phase(IN_TRIAL, line):
            self.phase_started_at = self._now(line)
        return True

    def _stop_clock(self, line=None):
        if self._clock_from is None:
            return
        until = parse_log_time(line) if line else None
        played = (until - self._clock_from if until is not None
                  else time.time() - self.phase_started_at)
        self.trial_seconds += max(0.0, played)
        self._clock_from = None

    def _end_trial(self, result, line):
        if self.game_phase not in TRIAL_PHASES or self.game_phase == RESULTS:
            return False
        versus = self.program == HUNT or self.role == IMPOSTER
        self.trial_result = VERSUS if versus else result
        self._close_trial(self.trial_result, line, on_card=config.SHOW_RESULT)
        return self._set_phase(RESULTS, line) if config.SHOW_RESULT else False

    def _close_trial(self, outcome, line=None, on_card=False):
        """Keep what was just played. Does nothing if the doors never opened."""
        if not self._open:
            return
        self._stop_clock(line)
        self._open = False
        name = self.trial_name or self.program_text or self.trial_map or self.trial_id
        record = {
            "name": name, "map": self.trial_map, "program": self.program_text,
            "level": self._difficulty if self.program != HUNT else None,    # a match has none
            # In one language whatever the presence speaks, or the statistics
            # would count the same difficulty twice.
            "difficulty": strings.STRINGS[strings.FALLBACK].get(
                difficulty.get(self._difficulty), self._difficulty),
            "seconds": self.trial_seconds, "outcome": outcome,
            "grade": self.grade, "image": self.large_image,
            "ended_at": self._now(line),
        }
        self.finished.append(record)
        trial = name or strings.ui("unknown_trial")
        if outcome == UNFINISHED:
            self._say(logging.INFO, "msg_left", trial=trial)
            return
        self.last_trial = record
        if not on_card:                 # the card says it, and is logged too
            self._say(logging.INFO, "msg_ended", trial=trial,
                      result=result_text(outcome, self.trial_seconds, self.grade, strings.ui))

    def abandon(self):
        """The game is gone: a trial still running was not finished."""
        self._close_trial(self.trial_result or UNFINISHED)

    def _read_scoring(self, line):
        # The block opens with "Scoring: End of trial ..., mode Standard" and
        # holds one line per player, then one per scoring event.
        if "End of trial" in line:
            self.grade = None
            return False
        match = _SCORE.search(line)
        if not match or not self._profile or match.group(1).lower() != self._profile:
            return False
        self.grade = match.group(2) + _GRADE_SIGN[match.group(3)]
        if self.game_phase != RESULTS:
            return False           # the result that follows shows it
        if self.last_trial:
            self.last_trial["grade"] = self.grade
        return True

    # the Sleep Room

    def _read_lobby_game(self, line):
        match = _LOBBY_GAME.search(line)
        if not match:
            return False
        game, who = match.group(1), match.group(2).strip()
        # Everyone at the table is logged, so only the local player counts.
        # Before the lobby names him there is nobody else to confuse him with.
        if self.player_name and who != self.player_name:
            return False
        if lobby_game_key(game) is None:
            self._say(logging.INFO, "msg_unknown_table", game=game)
        self.lobby_game = game
        self.lobby_game_at = self._now(line)
        # The counter then reads how long this game has been going, rather
        # than how long they have been in the Sleep Room.
        self.phase_started_at = self.lobby_game_at
        return config.SHOW_LOBBY_GAME and self.game_phase in (MENU, LOBBY)

    def _read_input_game(self, line):
        """A lone switch back to game input is the player leaving the table.

        Standing up is not logged at any verbosity, so this is the signal.
        A menu closing writes the same line, which is why a pop that has just
        happened rules it out.
        """
        if not self.lobby_game:
            return False
        if (self._popped_at is not None
                and self._log_clock(line) - self._popped_at < LEAVE_GRACE):
            return False
        return self._clear_lobby_game(self._now(line))

    def _clear_lobby_game(self, when=None):
        if self.lobby_game is None:
            return False
        self.lobby_game = None
        self.lobby_game_at = None
        self.phase_started_at = when if when is not None else time.time()
        return config.SHOW_LOBBY_GAME and self.game_phase in (MENU, LOBBY)

    def tick(self):
        """Drop what the player never logged leaving. True if redrawn."""
        now = time.time()
        if (self.lobby_game_at is not None
                and now - self.lobby_game_at >= config.LOBBY_GAME_HOLD):
            self._say(logging.INFO, "msg_hold", minutes=round(config.LOBBY_GAME_HOLD / 60))
            return self._clear_lobby_game()
        if (self.game_phase == MATCHMAKING
                and now - self.phase_started_at >= config.MATCHMAKING_HOLD):
            self._say(logging.INFO, "msg_hold", minutes=round(config.MATCHMAKING_HOLD / 60))
            return self._set_phase(LOBBY, None)
        return False

    def _read_menu_push(self, line):
        widget = _after(line, "Pushing menu page: ")
        if not widget:
            return False
        widget = _WIDGET_SUFFIX.sub("", widget)
        key = _page_key(widget)
        # A sub page can say which station a generic one is: the wording then
        # outlives the sub page, so closing the Director's records does not
        # demote him back to "staff".
        if key and self._pages and self._pages[-1][0] in placeholder_pages:
            self._pages[-1][1] = key
        self._pages.append([widget, key])
        return self._refresh_activity()

    def _read_menu_pop(self, line):
        self._popped_at = self._log_clock(line)
        widget = _after(line, "Popping menu page: ")
        if not widget:
            return False
        widget = _WIDGET_SUFFIX.sub("", widget)
        for index in range(len(self._pages) - 1, -1, -1):
            if self._pages[index][0] == widget:
                del self._pages[index]
                break
        return self._refresh_activity()

    def _refresh_activity(self):
        """The activity is the innermost open page we have wording for."""
        key = None
        for _, page_key in reversed(self._pages):
            if page_key:
                key = page_key
                break
        if key == self.activity:
            return False
        self.activity = key
        return config.SHOW_MENU_ACTIVITY and self.game_phase in (MENU, LOBBY)

    # picked up along the way

    def _read_region(self, line):
        value = _after(line, "Keeping ")
        if not value or " - " not in value:
            return False
        name, _, ping = value.partition(" - ")
        # Without an answer to its pings the game goes by how long a web request
        # takes, which is several times longer: 281 ms instead of some 30.
        measured = ping.strip().isdigit() and name.strip() not in self._unpinged
        return self._set_region(name, int(ping) if measured else None)

    def _read_qos_region(self, line):
        # Measured on the way to the main menu, long before "Keeping" is
        # written, so the region is known from the first screen.
        self._qos_region = (_after(line, "Current: ") or "").lower()
        return self._set_region(self._qos_region) if self.region is None else False

    def _read_qos_ping(self, line):
        match = _QOS_PING.search(line)
        if not match:
            return False
        name, ping, result = match.groups()
        if result != "Success":
            self._unpinged.add(name)
            return False
        self._unpinged.discard(name)
        if name != self._qos_region or self.ping is not None:
            return False
        return self._set_region(name, int(ping))

    def _set_region(self, name, ping=None):
        region = regions.get(name.strip())
        if region is None or (region, ping) == (self.region, self.ping):
            return False        # the game re-pings; do not redraw for nothing
        self.region = region
        self.ping = ping
        return config.SHOW_REGION and self.game_phase is not None

    def _read_build(self, line):
        match = _BUILD.search(line)
        if not match:
            return False
        season = int(match.group(1))
        if season == self.season:
            return False
        self.season = season
        return config.SHOW_SEASON and self.game_phase is not None

    def _read_language(self, line):
        value = _after(line, "New Audio Language : ")
        if not value:
            return False
        self.game_language = value
        return self.use_language()

    def use_language(self):
        """Word the card as the settings say. True when that changed it."""
        before = strings.language()
        return strings.set_language(self.game_language if config.LANGUAGE == "auto"
                                    else config.LANGUAGE) != before

    def _read_player_init(self, line):
        # Every player in the room is logged this way; only the local one is
        # ours. The sleep room's "reflection capture" lines name the other
        # players' rooms as well, which is why they are not used.
        match = _PLAYER_INIT.search(line)
        if not match or match.group(3) != "Yes":
            return False
        self._profile = match.group(2).lower()
        name = match.group(1).strip().strip("'").strip()
        if not name or name == "[NULL]" or name == self.player_name:
            return False
        self.player_name = name
        return config.SHOW_PLAYER_NAME and self.game_phase is not None

    _HANDLERS = {
        "world": _read_world,
        "stage_info": _read_stage_info,
        "server_note": _read_server_note,
        "game_phase": _read_game_phase,
        "leaving": _read_leaving,
        "loaded": _read_loaded,
        "invader": _read_invader,
        "variator": _read_variator,
        "scoring": _read_scoring,
        "matchmaking": _read_matchmaking,
        "matchmaking_failed": _read_matchmaking_failed,
        "menu_push": _read_menu_push,
        "menu_pop": _read_menu_pop,
        "lobby_game": _read_lobby_game,
        "input_game": _read_input_game,
        "region": _read_region,
        "qos_region": _read_qos_region,
        "qos_ping": _read_qos_ping,
        "build": _read_build,
        "audio_language": _read_language,
        "player_init": _read_player_init,
    }

    def _now(self, line):
        """When this line happened: its own clock while replaying, else now."""
        if self.clock_offset is not None and line:
            stamp = parse_log_time(line)
            if stamp is not None:
                return stamp + self.clock_offset
        return time.time()

    def _log_clock(self, line):
        """A line's own timestamp, for measuring the gap to another line.

        `_now` answers "when is this for the presence", which live is simply
        now. That is useless for comparing two lines: a whole poll's worth of
        them is consumed within microseconds, so the gap the log records
        would read as zero. This answers "when did the game write it".
        """
        stamp = parse_log_time(line) if line else None
        return stamp if stamp is not None else time.time()

    def _set_phase(self, phase, line):
        if phase == self.game_phase:
            return False
        before, self.game_phase = self.game_phase, phase
        if phase in _OUT_OF_TRIAL:
            self._close_trial(self.trial_result or UNFINISHED, line)
            self._forget_trial()
            self.streak = 0
        self.lobby_game = None
        self.lobby_game_at = None
        self.phase_started_at = self._now(line)
        if not any({before, phase} <= world for world in _SAME_WORLD):
            # A new world, and the menu pages went with the old one.
            self._pages = []
            self.activity = None
        return True

    # -- Discord payload ----------------------------------------------------

    def _party(self):
        # An Imposter is not one of the group the log counts.
        if (not (config.SHOW_PARTY_SIZE and self.player_count)
                or (self.role == IMPOSTER and self.program != HUNT)):
            return None
        most = HUNT_PLAYERS if self.program == HUNT else config.MAX_PARTY_SIZE
        return [self.player_count, max(self.player_count, most)]

    def _server(self):
        return self.server if config.SHOW_REGION else None

    def _trial_lines(self):
        """(details, state, leftover): the trial's facts, each written once.

        Line 1 is the trial. Line 2 takes the two most telling of program,
        difficulty and map, in that order of preference, written in reading
        order; the map is the one to drop since the artwork already shows it.
        Whatever is left over goes into the artwork tooltip.
        """
        program = self.program_text if config.SHOW_PROGRAM else None
        if program == HUNT:
            # A match rather than a trial: there is no name nor difficulty,
            # but there are two rounds.
            state = [self.trial_map]
            if self.round:
                state.append(strings.text("round", number=self.round))
            return program, " - ".join(s for s in state if s) or None, []
        level = self.difficulty_text()
        facts = [f for f in (program, level, self.trial_map) if f]
        if self.trial_name:
            details = self.trial_name
        elif self.trial_map:
            details = self.trial_map
            facts.remove(self.trial_map)
        else:
            details = strings.text("in_trial")
        shown, leftover = facts[:2], facts[2:]
        state = " - ".join(f for f in (program, self.trial_map, level)
                           if f in shown) or None
        return details, state, leftover

    def _lobby_game_text(self):
        if not (config.SHOW_LOBBY_GAME and self.lobby_game):
            return None
        key = lobby_game_key(self.lobby_game)
        if key and strings.has(key):
            return strings.text(key)
        return strings.text("minigame", game=self.lobby_game)

    def _stage_text(self):
        key = stage_phases.get(self.stage_phase)
        if key and self.round:
            key = "switching_sides"     # between the two rounds of a Hunt
        return strings.text(key) if key else None

    def _hover(self, leftover=()):
        """Tooltip of the large image: what the two lines could not fit."""
        parts = list(leftover) or [strings.text("game")]
        if config.SHOW_SEASON and self.season:
            parts.append(strings.text("season", number=self.season))
        if config.SHOW_PLAYER_NAME and self.player_name:
            parts.append(self.player_name)
        if self.program == ESCALATION and self.streak > 1 and config.SHOW_PROGRAM:
            parts.append(strings.text("streak", count=self.streak))
        if config.SHOW_VARIATORS:
            room = _MAX_TOOLTIP - len(" - ".join(parts)) - len(" - ")
            parts.append(self._variator_text(room))
        return " - ".join(part for part in parts if part)

    def _variator_text(self, room):
        """As many variators as there is room for, and how many more."""
        names = self.variator_names
        for shown in range(len(names), 0, -1):
            rest = len(names) - shown
            line = ", ".join(names[:shown]) + (" +%d" % rest if rest else "")
            if len(line) <= room:
                return line
        return None

    def build_payload(self):
        """What to show on Discord, or None when nothing is known yet."""
        if self.game_phase is None:
            return None

        payload = {
            "large_image": self.large_image,
            "large_text": self._hover(),
            "status_display_type": _STATUS_DISPLAY[config.STATUS_DISPLAY],
        }
        if config.SHOW_ELAPSED_TIME:
            payload["start"] = int(self.phase_started_at)
        if config.BUTTONS:
            payload["buttons"] = config.BUTTONS

        if self.game_phase in (MENU, LOBBY):
            default = "menu" if self.game_phase == MENU else "lobby"
            shown = self.activity if config.SHOW_MENU_ACTIVITY else None
            # An open menu is the more immediate thing to say; the table is
            # what they go back to once it closes.
            payload["details"] = (strings.text(shown) if shown
                                  else self._lobby_game_text()
                                  or strings.text(default))
            payload["state"] = self._server()
            if self.game_phase == LOBBY and self.last_trial and config.SHOW_LAST_TRIAL:
                payload["small_image"] = self.last_trial["image"]
                payload["small_text"] = strings.text("last_trial", trial=self.last_trial_text())

        elif self.game_phase in (CONNECTING, MATCHMAKING, LEAVING):
            payload["details"] = strings.text({
                CONNECTING: "connecting", MATCHMAKING: "matchmaking",
                LEAVING: "leaving"}[self.game_phase])
            payload["state"] = self._server()
            payload["small_image"] = config.DEFAULT_IMAGE
            payload["small_text"] = strings.text("brand")
            if self.game_phase != MATCHMAKING:
                payload.pop("start", None)

        elif self.game_phase == LOADING:
            details, state, _ = self._trial_lines()
            payload["details"] = strings.text("loading")
            # Nothing is known until the server says what it is running, and
            # "Unknown trial" would only flash for a second before it does.
            if not self.trial_id:
                payload["state"] = None
            elif self.trial_name or self.trial_map:
                payload["state"] = details
            else:
                payload["state"] = strings.text("unknown_trial")
            payload["small_image"] = config.DEFAULT_IMAGE
            payload["small_text"] = state or strings.text("brand")
            payload.pop("start", None)  # a loading screen stopwatch is just noise

        else:
            details, state, leftover = self._trial_lines()
            small_text = self._server() or strings.text("brand")
            if self.game_phase == INTRO:
                # Line 2 says what the wagon is doing, so the trial facts move
                # to the small image until the doors open.
                small_text = state or small_text
                state = self._stage_text()
            elif self.game_phase == RESULTS:
                # The same for the result, and there is nothing left to time.
                small_text = state or small_text
                state = result_text(self.trial_result, self.trial_seconds, self.grade)
                payload.pop("start", None)
            payload["details"] = details
            payload["state"] = state
            payload["large_text"] = self._hover(leftover)
            payload["small_image"] = config.DEFAULT_IMAGE
            payload["small_text"] = small_text
            if self.role == IMPOSTER:
                payload["small_image"] = "impostor"
                payload["small_text"] = strings.text("imposter")
            party = self._party()
            if party:
                payload["party_id"] = "otp-trial"
                payload["party_size"] = party

        return payload
