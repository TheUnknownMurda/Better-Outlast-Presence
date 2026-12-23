"""Play statistics, kept between runs in a small JSON file.

A trial is counted when it ends. Those that ended before the tool was started
are found in the log of the running game and counted too; what tells them from
the ones already counted is the time they ended at.
"""

import json
import logging
import os
import time

import config
import strings
from game_constants import trial_names

log = logging.getLogger(__name__)

FORMAT_VERSION = 1
MIN_TRIAL_SECONDS = 30       # shorter is a bounce back to the lobby, not a trial

# The same ending is timed by the wall clock when watched live and by the
# log's own clock when found in it later, and the two differ by a few seconds.
# No two trials can end this close to each other.
SAME_ENDING = 45.0


def duration(seconds):
    """3725 -> '1h 02m'. Short, and never shows a bare '0m' for a real trial."""
    seconds = int(max(0, seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return "%dh %02dm" % (hours, minutes)
    if minutes:
        return "%dm %02ds" % (minutes, secs)
    return "%ds" % secs


def _blank():
    return {"trials": 0, "seconds": 0.0, "maps": {}, "difficulties": {},
            "names": {}, "outcomes": {}, "grades": {}, "longest": 0.0}


def _count(table, key):
    if key:
        table[key] = table.get(key, 0) + 1


def _top(table):
    return max(table.items(), key=lambda kv: kv[1]) if table else None


# How a trial is spelled now, whatever an earlier version of this tool wrote.
_SPELLING = {name.lower(): name for name in trial_names.values()}


def _usable(stored):
    """The totals of a file someone may have edited, minus what makes no sense."""
    clean = _blank()
    for key, default in clean.items():
        value = stored.get(key)     # newer keys are simply absent from an older file
        if isinstance(default, dict):
            if isinstance(value, dict):
                clean[key] = {k: v for k, v in value.items()
                              if isinstance(v, int) and not isinstance(v, bool)}
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            clean[key] = value
    names, clean["names"] = clean["names"], {}
    for name, count in names.items():
        name = _SPELLING.get(name.lower(), name)
        clean["names"][name] = clean["names"].get(name, 0) + count
    return clean


class Stats:
    def __init__(self, path=None):
        self.path = path or config.STATS_FILE
        self.total = _blank()
        self.session = _blank()
        self.first_seen = time.time()
        self.counted_until = 0.0     # when the last trial counted ended
        self.load()

    # -- persistence --------------------------------------------------------

    def load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            # A file from before "counted_until" was saved as a trial ended.
            saved_at = os.path.getmtime(self.path)
        except (OSError, ValueError):
            return                       # missing or corrupt, start clean
        if not isinstance(data, dict) or data.get("version") != FORMAT_VERSION:
            return
        if isinstance(data.get("total"), dict):
            self.total = _usable(data["total"])
        for key, default in (("first_seen", self.first_seen), ("counted_until", saved_at)):
            value = data.get(key)
            setattr(self, key, value if isinstance(value, (int, float)) else default)

    def save(self):
        payload = {"version": FORMAT_VERSION, "first_seen": self.first_seen,
                   "counted_until": self.counted_until, "total": self.total}
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)
            os.replace(tmp, self.path)   # atomic, never leaves a half file
        except OSError as exc:
            log.debug("Could not save stats: %s", exc)

    # -- recording ----------------------------------------------------------

    def record(self, trials):
        """Count trials that ended, as GameInfo.take_finished() hands them out."""
        counted = 0
        for trial in trials:
            if (not config.TRACK_STATS or trial["seconds"] < MIN_TRIAL_SECONDS
                    or trial["ended_at"] <= self.counted_until + SAME_ENDING):
                continue
            for bucket in (self.total, self.session):
                self._add(bucket, trial)
            self.counted_until = trial["ended_at"]
            counted += 1
        if counted:
            self.save()
        return counted

    @staticmethod
    def _add(bucket, trial):
        bucket["trials"] += 1
        bucket["seconds"] += trial["seconds"]
        bucket["longest"] = max(bucket["longest"], trial["seconds"])
        _count(bucket["maps"], trial["map"])
        _count(bucket["difficulties"], trial["difficulty"])
        _count(bucket["names"], trial["name"])
        _count(bucket["outcomes"], trial["outcome"])
        _count(bucket["grades"], trial["grade"])

    # -- reporting ----------------------------------------------------------

    @staticmethod
    def _outcomes(table):
        parts = []
        for key, count in sorted(table.items(), key=lambda kv: -kv[1]):
            label = strings.ui("outcome_" + key) if strings.has("outcome_" + key) else key
            parts.append("%d %s" % (count, label))
        return ", ".join(parts)

    @staticmethod
    def _grades(table):
        """Best first: S before A, A+ before A before A-."""
        def rank(grade):
            letter = -1 if grade[:1] == "S" else ord(grade[:1] or "z")
            return letter, {"+": 0, "": 1, "-": 2}.get(grade[1:], 3)
        return "  ".join("%s x%d" % (grade, table[grade]) for grade in sorted(table, key=rank))

    def rows(self, bucket):
        """(label, value) pairs for one set of figures, empty before the first trial."""
        if not bucket["trials"]:
            return []
        rows = [(strings.ui("stat_trials"), str(bucket["trials"])),
                (strings.ui("stat_time"), duration(bucket["seconds"]))]
        if bucket["longest"]:
            rows.append((strings.ui("stat_longest"), duration(bucket["longest"])))
        if bucket["outcomes"]:
            rows.append((strings.ui("stat_outcomes"), self._outcomes(bucket["outcomes"])))
        if bucket["grades"]:
            rows.append((strings.ui("stat_grades"), self._grades(bucket["grades"])))
        for key, table in (("stat_favourite", bucket["maps"]),
                           ("stat_favourite_trial", bucket["names"])):
            best = _top(table)
            if best:
                rows.append((strings.ui(key), "%s (%d)" % best))
        return rows

    def summary(self):
        lines = []
        for title, bucket in (("stat_session", self.session), ("stat_total", self.total)):
            rows = self.rows(bucket)
            if rows:
                lines.append("  %s" % strings.ui(title))
                lines += ["    %-22s %s" % row for row in rows]
        return lines
