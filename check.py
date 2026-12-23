"""Audit of the data tables, run with `python main.py --check`.

Nothing here talks to the game or to Discord. It only looks for the kinds of
mistake that are easy to make by hand and impossible to notice at runtime: a
trial whose map cannot be resolved, a name typed two different ways, a
language missing half its strings.

Findings are split into problems, which will visibly affect the presence, and
notes, which are things worth double checking against the game itself.
"""

import os
import re

import config
import game_constants as gc
import strings

_PLACEHOLDER = re.compile(r"{(\w*)}")


def problems():
    found = []
    wording = strings.STRINGS[strings.FALLBACK]

    for table, what in ((gc.menu_pages, "menu page"), (gc.lobby_games, "lobby game"),
                        (gc.stage_phases, "game phase"), (gc.difficulty, "difficulty")):
        for name, key in table.items():
            if key is not None and key not in wording:
                found.append("%s %r points at unknown string %r" % (what, name, key))
    if gc.STAGE_STARTED not in gc.stage_phases:
        found.append("stage_phases does not list %r" % gc.STAGE_STARTED)

    for table, what in ((gc.programs, "program"), (gc.stages, "stage"),
                        (gc.regions, "region"), (gc.trial_names, "trial"),
                        (gc.variators, "variator")):
        for key, value in table.items():
            if not value or not value.strip():
                found.append("%s %s has an empty label" % (what, key))

    for code, table in strings.STRINGS.items():
        missing = sorted(set(wording) - set(table))
        if missing:
            found.append("language %r is missing %d strings: %s"
                         % (code, len(missing), ", ".join(missing[:6])))
        for key in sorted(set(table) & set(wording)):
            # A placeholder with a typo would only fail once the line is shown.
            if set(_PLACEHOLDER.findall(table[key])) != set(_PLACEHOLDER.findall(wording[key])):
                found.append("language %r: %r does not have the same {fields}" % (code, key))

    lost = sorted(t for t in gc.trial_names if gc.map_for(t) is None)
    if lost:
        found.append("no map for: %s" % ", ".join(lost))

    for name in list(gc.artwork_names.values()) + list(gc.map_artwork.values()):
        if name not in gc.artwork:
            found.append("artwork %r is used but not listed as uploaded" % name)

    if config.LANGUAGE != "auto" and config.LANGUAGE not in strings.STRINGS:
        found.append("language is %r, which strings.py does not define"
                     % config.LANGUAGE)

    return found


def notes():
    found = []

    borrowed = sorted(t for t in gc.trial_names
                      if t not in gc.artwork_names and t.lower() not in gc.artwork)
    if borrowed:
        found.append("%d trials have no artwork of their own and show their map's: %s"
                     % (len(borrowed), ", ".join(borrowed)))

    # The same wording typed two ways, which means at least one is a copy error.
    by_lower = {}
    for name in gc.trial_names.values():
        by_lower.setdefault(name.lower(), set()).add(name)
    for spellings in by_lower.values():
        if len(spellings) > 1:
            found.append("same name spelled several ways: %s"
                         % " / ".join(sorted(spellings)))

    # The game writes "the" in lower case and a capital on the last word. The
    # names that do not are usually hand-typed, so they are worth re-checking.
    odd = sorted(n for n in gc.trial_names.values()
                 if " The " in n or (len(n.split()) > 1 and n.split()[-1].islower()))
    if odd:
        found.append("%d names are capitalised unlike the rest: %s"
                     % (len(odd), " / ".join(odd)))

    duplicates = {}
    for trial_id, name in gc.trial_names.items():
        duplicates.setdefault(name, []).append(trial_id)
    for name, ids in sorted(duplicates.items()):
        if len(ids) > 1:
            found.append("%r is used by %s" % (name, " and ".join(sorted(ids))))

    pending = unnamed_trials()
    if pending:
        found.append("%s lists %d id(s) still unnamed: %s"
                     % (os.path.basename(config.UNKNOWN_TRIALS_FILE),
                        len(pending), ", ".join(pending)))
    return found


def unnamed_trials():
    """The ids met in the log that game_constants.py still has no name for."""
    try:
        with open(config.UNKNOWN_TRIALS_FILE, encoding="utf-8") as f:
            seen = {line.split("\t")[1] for line in f if "\t" in line}
    except OSError:
        return []
    return sorted(t for t in seen if gc.canonical_trial(t) is None)


def report(log):
    """Print the audit. Returns the number of real problems found."""
    log.info("Data check")
    log.info("  %d trials, %d with their own artwork, %d maps, %d variators, "
             "%d game phases, %d languages", len(gc.trial_names),
             sum(t in gc.artwork_names or t.lower() in gc.artwork for t in gc.trial_names),
             len(set(gc.stages.values()) | set(gc.trial_places.values())),
             len(gc.variators), len(gc.stage_phases), len(strings.STRINGS))

    issues = problems()
    if issues:
        log.info("")
        log.warning("  %d problem(s):", len(issues))
        for item in issues:
            log.warning("    - %s", item)
    else:
        log.info("  No problems found")

    remarks = notes()
    if remarks:
        log.info("")
        log.info("  %d thing(s) worth verifying against the game:", len(remarks))
        for item in remarks:
            log.info("    - %s", item)

    return len(issues)
