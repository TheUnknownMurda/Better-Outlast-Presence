"""
Better Outlast Presence - Discord Rich Presence for The Outlast Trials.

The game ships no presence API, so this reads the Unreal Engine log the game
writes to and reacts to the markers it contains. Run it while you play, or let
it wait in the background; --dry-run shows what it would publish.
"""

import argparse
import logging
import os
import sys
import threading
import time
from logging.handlers import RotatingFileHandler

import check
import config
import console
import demo
import doctor
import strings
import system
from GameInfo import GameInfo, parse_log_time
from presence import DryPipe, PresenceClient
from stats import Stats, duration
from tray import Tray

log = logging.getLogger("outlast")
ui = strings.ui

CLOSED_MARKER = "Log file closed"
TAIL_BYTES = 4096
MAX_ELAPSED = 24 * 3600     # longest believable "elapsed" reading
FRESH_LOG = 120.0           # a log written this recently belongs to a running game
CHUNK = 1 << 20


# --- the game's log ----------------------------------------------------------

class LogReader:
    """Follows the game's log, without ever standing in the game's way."""

    def __init__(self, path):
        self._path = path
        self._file = system.open_shared(path)
        self._half = b""            # a line the game had not finished writing

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self._file.close()

    def lines(self):
        """What was written since the last call, up to a chunk of it."""
        data = self._file.read(CHUNK)
        if data:
            *whole, self._half = (self._half + data).split(b"\n")
        else:
            # Nothing came after that half line since the last look: take it.
            whole, self._half = [self._half] if self._half else [], b""
        return [line.decode("utf-8", "replace") for line in whole]

    def history(self):
        """Every line that is already there."""
        while True:
            lines = self.lines()
            if not lines:
                return
            yield from lines

    def replaced(self):
        """True once the game set this log aside, or emptied it, for a new session."""
        mine = os.fstat(self._file.fileno())
        try:
            return (not os.path.samestat(os.stat(self._path), mine)
                    or mine.st_size < self._file.tell())
        except OSError:
            return True

    def clock_offset(self):
        """Shift that maps the log's own clock onto real time.

        The log's newest line was written at the file's modification time, so
        anchoring the two turns every earlier timestamp into a real one. Only
        the distance between log lines is ever used, which means it does not
        matter whether Unreal stamps in local time or in UTC. Returns 0.0 if
        the log carries no usable timestamp; `clamp_start` catches that case.
        """
        found = os.fstat(self._file.fileno())
        at = self._file.tell()
        self._file.seek(max(0, found.st_size - TAIL_BYTES))
        tail = self._file.read().decode("utf-8", "replace")
        self._file.seek(at)
        stamps = [parse_log_time(line) for line in tail.splitlines()]
        stamps = [stamp for stamp in stamps if stamp is not None]
        return found.st_mtime - stamps[-1] if stamps else 0.0


def is_closed(path):
    """Whether the game that wrote this log said goodbye in its last line.

    None when the log cannot be read. Only the tail is looked at: loading the
    whole file for its final line costs as much as replaying it.
    """
    try:
        with system.open_shared(path) as f:
            f.seek(max(0, os.fstat(f.fileno()).st_size - TAIL_BYTES))
            lines = [line for line in f.read().splitlines() if line.strip()]
    except OSError:
        return None
    return not lines or CLOSED_MARKER.encode() in lines[-1]


def clamp_start(session):
    """Keep the elapsed counter believable if the log clock made no sense."""
    now = time.time()
    if not now - MAX_ELAPSED <= session.phase_started_at <= now:
        session.phase_started_at = now


# --- the tool ------------------------------------------------------------------

class App:
    """Waits for the game, follows its log and keeps the card up to date."""

    def __init__(self, instance, client, stats, scene, args):
        self.instance = instance
        self.client = client
        self.stats = stats
        self.scene = scene
        self._args = args
        self._session = None
        self._said = None
        self._settings = config.settings_stamp()
        self._knows_process = False     # the game was seen among the running programs
        self._bad_lines = 0

    def run(self):
        """Until asked to stop."""
        waiting = False
        while not self.instance.stopping():
            try:
                if self._game_is_on():
                    waiting = False
                    self._watch()
                    continue
            except Exception:
                log.exception("%s", ui("msg_error"))
                self.client.set(None)
            if not waiting:
                waiting = True
                log.info("%s", ui("msg_waiting"))
                system.set_title(config.NAME)
            self.pause(config.CLIENT_POLL_INTERVAL)

    def pause(self, seconds):
        """Wait, unless asked to stop. Saved settings are picked up here."""
        stamp = config.settings_stamp()
        if stamp != self._settings:
            self._settings = stamp
            complain(load_settings(self._args))
            log.info("%s", ui("msg_reloaded"))
            if self._session:
                self._session.use_language()
                self.announce(self._session)
        return self.instance.wait(seconds)

    def _game_is_on(self):
        """Whether there is a game to follow.

        A log that was not closed is not enough: a crash leaves one behind.
        The list of running programs settles it, unless the game goes by a
        name we do not know; then a log being written to is taken as proof.
        """
        try:
            written_at = os.stat(config.LOG_PATH).st_mtime
        except OSError:
            return False
        if system.running():
            self._knows_process = True
        elif self._knows_process or time.time() - written_at > FRESH_LOG:
            return False
        return is_closed(config.LOG_PATH) is False

    def _watch(self):
        """Follow one game session from launch to exit."""
        try:
            reader = LogReader(config.LOG_PATH)
        except OSError as exc:
            log.warning("%s", ui("msg_unreadable", error=exc))
            self.pause(config.CLIENT_POLL_INTERVAL)
            return
        log.info("%s", ui("msg_detected"))
        session = self._session = GameInfo()
        self.scene.game = True
        try:
            with reader:
                self._catch_up(session, reader)
                self._follow(session, reader)
        finally:
            # When it is us who leave, the trial goes on: the next copy, be it a
            # window or an update, finds it in the log and counts it.
            if not self.instance.stopping():
                session.abandon()
            self.stats.record(session.take_finished())
            self._session = self._said = None
            self.scene.game = False
            self.scene.look(None)
            self.client.set(None)
        if not self.instance.stopping():
            log.info("%s", ui("msg_closed"))

    def _catch_up(self, session, reader):
        """Replay what was logged before we looked.

        Discord is left alone meanwhile: only the final state is worth
        publishing, and one update per matching line would go straight
        through its rate limit. Phase starts are read from the lines' own
        clock, so the elapsed counter is right even when the tool is launched
        in the middle of a trial.
        """
        session.clock_offset = reader.clock_offset()
        for line in reader.history():
            self.consume(session, line)
        session.clock_offset = None
        self.stats.record(session.take_finished())
        if session.game_phase:
            clamp_start(session)
            self.announce(session)
        else:
            log.info("%s", ui("msg_starting"))

    def _follow(self, session, reader):
        """Read the log as the game writes it; return once the game is gone.

        The wait between reads grows while the log is silent and drops back
        the moment anything is written.
        """
        wait, gone = config.LOG_POLL_INTERVAL, 0
        look_at = time.monotonic() + config.CLIENT_POLL_INTERVAL
        while not self.pause(wait):
            lines = reader.lines()
            self.scene.heard(len(lines))
            for line in lines:
                if CLOSED_MARKER in line:
                    return
                if self.consume(session, line):
                    self.announce(session)
            self.stats.record(session.take_finished())
            if lines:
                wait = config.LOG_POLL_INTERVAL
            else:
                # Nothing is arriving, so anything that expires on a clock
                # rather than on a log line gets its chance here.
                if session.tick():
                    self.announce(session)
                if reader.replaced():
                    return
                wait = min(wait * 1.5, max(wait, config.LOG_POLL_MAX_INTERVAL))
            if time.monotonic() >= look_at:
                look_at = time.monotonic() + config.CLIENT_POLL_INTERVAL
                if system.running():
                    self._knows_process, gone = True, 0
                elif self._knows_process:
                    gone += 1           # twice, in case the list was caught half made
                    if gone > 1:
                        return

    def consume(self, session, line):
        """One line of the log. A line we stumble over must not end the session."""
        if session.clock_offset is None:
            log.debug("%s", line.rstrip())
        try:
            return session.consume(line)
        except Exception:
            self._bad_lines += 1
            if self._bad_lines == 1:
                log.exception("%s", ui("msg_error"))
            return False

    def announce(self, session):
        self.client.set(session.build_payload())
        self.scene.look(session)
        said = str(session)
        if said != self._said:          # a tooltip changing is not news
            self._said = said
            log.info("%s", said)
            system.set_title("%s - %s" % (said.split(" | ")[0], config.NAME))


# --- settings and messages -------------------------------------------------------

def load_settings(args):
    """config.json, then the command line, which wins. Returns what is wrong with the file."""
    problems = config.load()
    if args.verbose:
        config.VERBOSE = True
    if args.no_stats or args.dry_run or args.demo:
        config.TRACK_STATS = False
    if args.log_path:
        config.LOG_PATH = args.log_path
    if args.language:
        config.LANGUAGE = args.language
    if args.plain or args.dry_run or args.verbose:
        config.CONSOLE = "plain"
    if config.LANGUAGE != "auto":
        strings.set_language(config.LANGUAGE)
    strings.set_console_language(system.windows_language() if config.CONSOLE_LANGUAGE == "auto"
                                 else config.CONSOLE_LANGUAGE)
    return problems


def complain(problems):
    for key, fields in problems:
        log.warning("%s", ui(key, **fields))


def keep_journal():
    """Also write the messages to presence.log, for when nobody was looking."""
    try:
        handler = RotatingFileHandler(config.JOURNAL_FILE, maxBytes=256 * 1024, backupCount=1,
                                      encoding="utf-8", delay=True)
    except OSError:
        return
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    # Never the game's own lines, which --verbose prints: they hold addresses
    # and the names of other players.
    handler.setLevel(logging.INFO)
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(min(root.level, logging.INFO))    # nothing set it without a window


def print_stats(stats):
    rows = stats.summary()
    if rows:
        log.info("")
    for row in rows:
        log.info("%s", row)
    return bool(rows)


# --- the ways to run it ------------------------------------------------------------

def run(args, problems=()):
    """The presence itself, in a window or without one."""
    instance = system.Instance()
    rehearsal = args.dry_run or args.demo       # nothing of it reaches Discord
    hidden, resume, replaced = args.hidden, False, False
    if not rehearsal:
        if not instance.acquire():
            if args.background:
                log.info("%s", ui("msg_already"))
                return 0
            hidden = hidden or system.flagged("hidden")
            resume = replaced = system.flagged("background")
            if not instance.take_over():
                log.error("%s", ui("msg_busy"))
                return 1
        instance.flag("background", args.background)
        resume = not args.background and (resume or system.starts_with_windows())

    stats = Stats()
    scene = console.Scene(stats)
    scene.resumes = resume
    view = icon = None
    draws = not args.background and console.can_draw()
    if draws:
        console.use_scene_log(scene)
    elif not args.background:
        console.use_plain_log()
    if not rehearsal:
        keep_journal()
        config.create_settings_file()
    complain(problems)
    if replaced:
        log.info("%s", ui("msg_took_over"))
    if args.dry_run:
        log.info("%s", ui("msg_dry_run"))
    log.info("%s", ui("msg_demo") if args.demo else ui("msg_log", path=system.short_path(config.LOG_PATH)))
    if not os.getenv("LOCALAPPDATA") and not args.log_path:
        log.warning("%s", ui("msg_no_localappdata"))
    if config.TRACK_STATS and stats.total["trials"]:
        log.info("%s", ui("msg_played", count=stats.total["trials"],
                          time=duration(stats.total["seconds"])))

    pipe = (DryPipe("demo") if args.demo else DryPipe("dry", say=True) if args.dry_run else None)
    client = PresenceClient(pipe)
    client.hidden = hidden
    instance.flag("hidden", hidden)

    def toggle_card():
        client.hidden = not client.hidden
        instance.flag("hidden", client.hidden)

    def toggle_stats():
        scene.show_stats = not scene.show_stats

    def refresh():
        scene.link, scene.hidden = client.status, client.hidden

    finished = threading.Event()
    guard = system.CloseGuard(instance.stop, finished) if not args.background else None
    if draws:
        view = console.Console(scene, {"h": toggle_card, "s": toggle_stats, "q": instance.stop},
                               refresh)
        view.start()
    if args.background or not rehearsal:
        # Its "Quit" ends everything, even when closing the window would not.
        icon = Tray(scene, toggle_card, lambda: instance.stop(by_user=False), refresh,
                    has_console=not args.background)
        icon.start()
    try:
        app = App(instance, client, stats, scene, args)
        if args.demo:
            demo.play(app)
        else:
            app.run()
    finally:
        if icon:
            icon.close()
        client.close()
        instance.release()
        # Whoever has it in the background expects the presence to go on after
        # closing the window. Another copy asking us to stop does not.
        handed_back = (resume and instance.ended_by_user
                       and system.start_background(*(["--hidden"] if client.hidden else [])))
        finished.set()
        if view:
            view.close()
            console.use_plain_log(stamped=False)
        if guard:
            log.info("%s", ui("msg_handed_back" if handed_back else "msg_stopped"))
            print_stats(stats)
            guard.remove()
        else:
            log.info("%s", ui("msg_stopped"))       # in the journal
    return 0


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog=config.NAME, description="Discord Rich Presence for The Outlast Trials.")
    parser.add_argument("--background", action="store_true",
                        help="run without a window, as an icon next to the clock")
    parser.add_argument("--stop", action="store_true",
                        help="stop the copy that is running, and exit")
    parser.add_argument("--startup", choices=["on", "off"],
                        help="start with Windows, or not, and exit")
    parser.add_argument("--doctor", action="store_true",
                        help="check Discord, the game and the settings, and exit")
    parser.add_argument("--demo", action="store_true",
                        help="play a made-up session in the console, contact nobody")
    parser.add_argument("--dry-run", action="store_true",
                        help="print what would be published, contact nobody")
    parser.add_argument("--stats", action="store_true",
                        help="print the play statistics and exit")
    parser.add_argument("--check", action="store_true",
                        help="audit the trial and language tables, then exit")
    parser.add_argument("--no-stats", action="store_true",
                        help="do not record play statistics this run")
    parser.add_argument("--plain", action="store_true",
                        help="print one line per event instead of the full view")
    parser.add_argument("--language", metavar="CODE", choices=["auto"] + strings.available(),
                        help="presence language (default: follow the game)")
    parser.add_argument("--log-path", metavar="PATH",
                        help="override where the game log is read from")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="also print every line of the game log")
    parser.add_argument("--hidden", action="store_true", help=argparse.SUPPRESS)
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if sys.stdout is not None:          # None without a window
        try:                            # trial names and the code page do not always agree
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
        console.use_plain_log(stamped=False)

    asks = args.check or args.doctor or args.stats or args.stop or args.startup
    try:
        code = answer(args) if asks else run(args, load_settings(args))
    except Exception:
        log.exception("%s", ui("msg_crashed"))
        code = 1
    if (code or asks) and not args.background and system.owns_window():
        # Started from a shortcut: the window would close before it was read.
        log.info("")
        try:
            input(ui("msg_press_enter"))
        except (EOFError, KeyboardInterrupt):
            pass
    return code


def answer(args):
    """The options that print something and are done."""
    problems = load_settings(args)
    if args.doctor:
        return 1 if doctor.report(problems) else 0
    complain(problems)
    if args.check:
        return 1 if check.report(log) else 0
    if args.stats:
        if not print_stats(Stats()):
            log.info("%s", ui("stat_none"))
        return 0
    if args.stop:
        if not system.is_running():
            log.info("%s", ui("msg_not_running"))
            return 0
        stopped = system.stop_running()
        log.info("%s", ui("msg_stopped" if stopped else "msg_busy"))
        return 0 if stopped else 1
    error = system.start_with_windows(args.startup == "on")
    if error:
        log.error("%s", ui("msg_startup_failed", error=error))
        return 1
    log.info("%s", ui("msg_startup_" + args.startup))
    return 0


if __name__ == "__main__":
    sys.exit(main())
