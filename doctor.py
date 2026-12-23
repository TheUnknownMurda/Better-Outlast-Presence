"""`python main.py --doctor`: is everything in place for the card to show?

It asks Discord whether it would take the card, without showing one, and looks
at the game's log. Nothing is changed.
"""

import logging
import os
import platform
import time

import check
import config
import console
import strings
import system
from GameInfo import GameInfo
from presence import NotRunning, probe
from stats import duration

log = logging.getLogger(__name__)
ui = strings.ui


def _settings(problems):
    return ([(False, ui(key, **fields)) for key, fields in problems]
            or [(True, ui("doc_settings" if config.settings_stamp() else "doc_no_settings"))])


def _data():
    return [(False, issue) for issue in check.problems()] or [(True, ui("doc_data"))]


def _discord():
    try:
        user = probe(config.APP_ID)
    except NotRunning:
        return [(False, ui("doc_no_discord"))]
    except (OSError, ValueError) as exc:
        return [(False, ui("doc_refused", error=exc))]
    return [(True, ui("doc_discord", user=" (%s)" % user if user else "")),
            (None, ui("doc_sharing"))]


def _age(seconds):
    days = int(seconds // 86400)
    return ui("doc_days", count=days) if days > 1 else duration(seconds)


def _game():
    try:
        written_at = os.stat(config.LOG_PATH).st_mtime
        session = GameInfo()
        with system.open_shared(config.LOG_PATH) as f:
            session.clock_offset = 0.0      # a replay: nothing to say about it
            for line in f:
                session.consume(line.decode("utf-8", "replace"))
    except OSError:
        return [(False, ui("doc_no_log", path=system.short_path(config.LOG_PATH)))]
    if session.season is None and session.game_phase is None:
        found = [(False, ui("doc_empty_log"))]
    else:
        found = [(True, ui("doc_log", age=_age(time.time() - written_at),
                           season=session.season or ui("unknown")))]
    return found + [(None, ui("doc_game_on" if system.running() else "doc_game_off"))]


def _background():
    return [(None, ui("doc_background_on" if system.is_running() else "doc_background_off")),
            (None, ui("doc_startup_on" if system.starts_with_windows() else "doc_startup_off"))]


def report(settings=()):
    """Print the findings, starting with what config.load() found wrong.

    Returns how many of them need attention.
    """
    for line in console.banner():
        log.info("%s", line)
    log.info("%s", ui("doc_title"))
    log.info("%s", ui("doc_version", version=config.VERSION, python=platform.python_version()))
    log.info("")
    bad = 0
    language = strings.language()
    for findings in (_settings(settings), _data(), _discord(), _game(), _background()):
        for good, text in findings:
            mark = {True: "√", False: "×", None: "·"}[good]
            log.log(logging.WARNING if good is False else logging.INFO, " %s %s", mark, text)
            bad += good is False
    strings.set_language(language)
    log.info("")
    log.info("%s", ui("doc_bad", count=bad) if bad else ui("doc_good"))
    return bad
