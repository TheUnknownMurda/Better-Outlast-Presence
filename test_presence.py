"""Replays scrubbed sessions through GameInfo and checks what Discord gets.

Run with `python -m unittest` (or `python test_presence.py`). Nothing here
touches Discord or the game; the lines below follow real log lines, with every
identifier swapped for a fake one.
"""

import json
import logging
import os
import re
import tempfile
import unittest

import GameInfo as game_info
import check
import config
import game_constants
import strings
from GameInfo import (CONNECTING, IN_TRIAL, INTRO, LOADING, LOBBY, MATCHMAKING,
                      MENU, RESULTS, GameInfo, parse_log_time)
from stats import Stats

# Every kind of secret the log carries. A payload must never contain one.
STEAM_ID = "76561190000000001"
PROFILE = "12345678-abcd-4ef0-9876-0123456789ab"
SESSION = "psess-0b88b4f4-d1c4-4a74-aa51-000000000000"
SERVER_IP = "203.0.113.42"
FRIEND = "OtherReagent"
OTHER_PROFILE = "87654321-dcba-4fe0-6789-ba9876543210"
SECRETS = (STEAM_ID, PROFILE, OTHER_PROFILE, SESSION, SERVER_IP, FRIEND, "EncryptionToken")

T = "[2026.08.26-04.%s][%3d]"


def line(clock, frame, text):
    return "%s%s\n" % (T % (clock, frame), text)


STAGE_INFO = ("RB:  GameStageInfo changed. Program ID: programCorePS, Trial ID: PS_Trial, "
              "Program difficulty: Normal, Stage: PoliceStation, Mission: PS_Trial, "
              "Seed: 395395, EffectiveNumberOfPlayers: 3")

LOCAL_PLAYER = ("RB:  [local] Player Init Replicated. Player Id = 'Reagent One' [7APhO] "
                "[%s],  Player Slot = 0, IsLocallyControlled = Yes " % PROFILE)
REMOTE_PLAYER = ("RB:  [%s] Player Init Replicated. Player Id = %s [yy9NW] "
                 "[%s],  Player Slot = 9, IsLocallyControlled = No " % (FRIEND, FRIEND, PROFILE))

SESSION_LOG = [
    line("22.56:976", 0, "LogLoad: LoadMap: /Game/Maps/Global/MainMenu?Name=Player"),
    line("23.04:000", 0, "LogOnline: Steam ID %s logged in" % STEAM_ID),
    line("23.29:634", 0, "RB:  Pushing menu page: SplashScreen_C_2147482250"),
    line("23.29:700", 0, "RB: Display: New Audio Language : English"),
    line("24.43:181", 681, "RB:  Popping menu page: SplashScreen_C_2147482250"),
    line("24.43:186", 681, "RB:  Pushing menu page: MainMenu_C_2147482250"),
    line("24.46:302", 9, "RB:  Popping menu page: MainMenu_C_2147482250"),
    line("24.46:450", 25, "OnlineCoreLogs: Display: Selected matchmaking configuration name is: release-7-0-shipping-250521-hub"),
    line("24.46:500", 25, "OnlineCoreLogs: Keeping us-east-1 - 31"),
    line("24.49:028", 316, "OnlineCoreLogs: Find match request is searching."),
    line("24.51:049", 516, "LogNet: Browse: %s:7782/Game/Maps/Global/MainMenu?PlayerSessionId=%s?EncryptionToken=abc?Source=MainMenu" % (SERVER_IP, SESSION)),
    line("24.52:794", 682, "LogNet: Welcomed by server (Level: /Game/Maps/Lobby/Lobby_Persistent, Game: /Game/Systems/Global/RBLobbyGameMode_BP.RBLobbyGameMode_BP_C)"),
    line("24.52:794", 682, "LogLoad: LoadMap: %s:7782/Game/Maps/Lobby/Lobby_Persistent?PlayerSessionId=%s?Source=MainMenu" % (SERVER_IP, SESSION)),
    line("25.03:000", 145, "RB:  Updating room reflection capture for '%s'." % FRIEND),
    line("25.03:100", 145, REMOTE_PLAYER),
    line("25.03:200", 145, LOCAL_PLAYER),
    line("25.04:481", 145, "RB:  Loading screen : hiding."),
    line("27.41:748", 574, "RB:  Pushing menu page: CharacterSheet_C_2147478701"),
    line("28.09:296", 628, "RB:  Pushing menu page: InvasionTutorialVideoMenuWidget_C_2147478000"),
    line("28.17:773", 69, "RB:  Popping menu page: InvasionTutorialVideoMenuWidget_C_2147478000"),
    line("29.13:151", 492, "RB:  Popping menu page: CharacterSheet_C_2147478701"),
    line("29.20:410", 987, "OnlineCoreLogs: Find match request is searching."),
    line("29.28:789", 638, "LogNet: Welcomed by server (Level: /Game/Maps/Global/OPP_Persistent, Game: /Game/Systems/Global/RBDefaultGameMode_BP.RBDefaultGameMode_BP_C)"),
    line("29.30:204", 669, "RB:  GamePhase changed to WaitingForPlayers from None."),
    line("29.30:204", 669, STAGE_INFO),
    line("29.32:852", 757, "RB:  Loading screen : hiding."),
    line("29.43:815", 461, "RB:  GamePhase changed to WaitingForPlayersSitting from WaitingForPlayers."),
    line("29.47:469", 658, "RB:  Pushing menu page: Client_InGameMenu_C_2147472662"),
    line("29.54:325", 248, "RB:  GamePhase changed to LoadingStage from WaitingForPlayersSitting."),
    line("30.11:176", 439, "RB:  GamePhase changed to Populating from LoadingStage."),
    line("30.46:188", 728, "RB:  GamePhase changed to WaitingForClientsPopulate from Populating."),
    line("30.58:214", 453, "RB:  GamePhase changed to StageReady from WaitingForClientsPopulate."),
    line("31.07:074", 61, "RB:  GamePhase changed to StageStarted from StageReady."),
    line("45.50:997", 814, "OnlineCoreLogs: Find match request is searching."),
    line("45.53:247", 909, "LogNet: Browse: %s:7781/Game/Maps/Global/MainMenu?PlayerSessionId=%s?EncryptionToken=abc?Source=ExperimentFail?ProgramId=programCorePS?Stage=PoliceStation?Trial=PS_Trial" % (SERVER_IP, SESSION)),
    line("45.54:924", 977, "LogNet: Welcomed by server (Level: /Game/Maps/Lobby/Lobby_Persistent, Game: /Game/Systems/Global/RBLobbyGameMode_BP.RBLobbyGameMode_BP_C)"),
    line("45.54:933", 977, "LogLoad: LoadMap: %s:7781/Game/Maps/Lobby/Lobby_Persistent?PlayerSessionId=%s?Source=ExperimentFail?ProgramId=programCorePS?Stage=PoliceStation?Trial=PS_Trial" % (SERVER_IP, SESSION)),
    line("46.06:720", 463, "RB:  Loading screen : hiding."),
    line("46.14:996", 686, "LogLoad: LoadMap: /Game/Maps/Global/MainMenu"),
]


def replay(lines, session=None):
    """Feed lines and return (session, [(phase, payload) at each change])."""
    session = session or GameInfo()
    changes = []
    for text in lines:
        if session.consume(text):
            changes.append((session.game_phase, session.build_payload()))
    return session, changes


def flatten(payload):
    return json.dumps(payload, default=str)


def feed(session, *texts, clock="10.%02d:000"):
    """Feed bare log messages one second apart; returns the last payload."""
    for second, text in enumerate(texts):
        session.consume(line(clock % second, 0, text))
    return session.build_payload()


def leaving(at):
    return "RB:  Loading screen: Player is leaving. Current Game Phase: (%s)" % at


def stage_info(program, trial, stage, difficulty="Hard", players=2, mission=None):
    return ("RB:  GameStageInfo changed. Program ID: %s, Trial ID: %s, Program difficulty: %s, "
            "Stage: %s, Mission: %s, Seed: 1, EffectiveNumberOfPlayers: %d"
            % (program, trial, difficulty, stage, mission or trial, players))


def phase(new, old):
    return "RB:  GamePhase changed to %s from %s." % (new, old)


def world(name, query=""):
    return "LogLoad: LoadMap: %s:7777/Game/Maps/%s%s" % (SERVER_IP, name, query)


TRIAL_WORLD = "Global/OPP_Persistent"
LOBBY_WORLD = "Lobby/Lobby_Persistent"
HIDING = "RB:  Loading screen : hiding."
STARTED = phase("StageStarted", "StageReady")


def score(profile, grade):
    return ["RB:  Scoring: End of trial programCorePS PS_Trial, mode Standard",
            "RB:  Scoring:   Player Someone, \"Else\", profile %s, Team1, grade F (0.000)" % OTHER_PROFILE,
            "RB:  Scoring:   Player Reagent One, profile %s, Team1, grade %s" % (profile, grade),
            "RB:  Scoring:       CompletedStageAlive \"Trial completed\" x1, score 10000 [0, 10000], xp 200 [0, 200]"]


class Quiet(unittest.TestCase):
    """The default settings, whatever config.json says on this machine."""

    def setUp(self):
        self._saved = {name: getattr(config, name) for name in dir(config) if name.isupper()}
        vars(config).update(config._DEFAULTS)
        config.UNKNOWN_TRIALS_FILE = os.devnull
        strings.set_language("en")
        strings.set_console_language("en")
        logging.disable(logging.CRITICAL)   # the parser's own warnings are expected

    def tearDown(self):
        for key, value in self._saved.items():
            setattr(config, key, value)
        strings.set_language("en")
        strings.set_console_language("en")


class PhaseFlow(Quiet):
    def test_phases_follow_the_session(self):
        _, changes = replay(SESSION_LOG)
        phases = [phase for phase, _ in changes]
        # Collapse repeats: only the order of phases matters here.
        order = [p for i, p in enumerate(phases) if i == 0 or phases[i - 1] != p]
        self.assertEqual(order, [MENU, CONNECTING, LOBBY, MATCHMAKING, LOADING,
                                 INTRO, IN_TRIAL, LOBBY, MENU])

    def test_trial_details(self):
        config.SHOW_PLAYER_NAME = True
        session, changes = replay(SESSION_LOG)
        in_trial = [p for phase, p in changes if phase == IN_TRIAL][0]
        self.assertEqual(in_trial["details"], "Kill the Snitch")
        self.assertEqual(in_trial["state"], "Police Station - Standard")
        self.assertEqual(in_trial["party_size"], [3, 4])
        self.assertEqual(in_trial["large_image"], "ps_trial")
        self.assertEqual(in_trial["small_text"], "US East (31 ms)")
        self.assertIn("Season 7", in_trial["large_text"])
        self.assertIn("Reagent One", in_trial["large_text"])

    def test_intro_is_worded_before_the_trial_starts(self):
        _, changes = replay(SESSION_LOG)
        intro = [p["state"] for phase, p in changes if phase == INTRO]
        self.assertEqual(intro, ["Waiting for players", "Heading to the trial"])
        loading = [p for phase, p in changes if phase == LOADING]
        self.assertIsNone(loading[0]["state"])       # nothing known yet
        self.assertEqual(loading[-1]["state"], "Kill the Snitch")
        self.assertNotIn("start", loading[-1])

    def test_the_map_stands_in_for_a_name_we_do_not_have(self):
        session = GameInfo()
        payload = feed(session, stage_info("programCorePF", "PF_MT07", "PrisonFarm", "Insane"), STARTED)
        self.assertIsNone(session.trial_name)
        self.assertEqual(payload["details"], "Prison Farm")
        self.assertEqual(payload["state"], "Psychosurgery")
        self.assertEqual(payload["large_image"], config.DEFAULT_IMAGE)

    def test_an_emptied_stage_info_is_not_a_trial(self):
        session, _ = replay(SESSION_LOG[:17])
        feed(session, stage_info("None", "None", "None", "Undefined", 0))
        self.assertEqual(session.game_phase, LOBBY)

    def test_unknown_stage_is_split_on_capitals(self):
        session, _ = replay([
            line("00.00:000", 0, "RB:  GameStageInfo changed. Program ID: programINVASION, "
                 "Trial ID: XX_MT09, Program difficulty: Hard, Stage: TelevisionStudio, "
                 "Mission: XX_MT09, Seed: 1, EffectiveNumberOfPlayers: 4")])
        self.assertEqual(session.trial_map, "Television Studio")
        self.assertEqual(session.program, "Invasion")
        session.consume(line("00.01:000", 0, "RB:  GamePhase changed to StageStarted from StageReady."))
        payload = session.build_payload()
        self.assertEqual(payload["details"], "Television Studio")
        self.assertEqual(payload["state"], "Invasion - Intensive")

    def test_special_program_pushes_the_map_into_the_tooltip(self):
        session, _ = replay([
            line("00.00:000", 0, "RB:  GameStageInfo changed. Program ID: programChemical2, "
                 "Trial ID: TS_Trial, Program difficulty: Insane, Stage: TelevisionStudio, "
                 "Mission: TS_Trial, Seed: 1, EffectiveNumberOfPlayers: 1"),
            line("00.01:000", 0, "RB:  GamePhase changed to StageStarted from StageReady."),
        ])
        payload = session.build_payload()
        self.assertEqual(payload["details"], "Silence the Idol")
        self.assertEqual(payload["state"], "Chemical Leak (Part II) - Psychosurgery")
        self.assertTrue(payload["large_text"].startswith("Television Studio"))

    def test_no_fact_is_written_twice(self):
        for program, trial, stage in (("programChemical2", "TS_Trial", "TelevisionStudio"),
                                      ("programCorePS", "PS_Trial", "PoliceStation"),
                                      ("programCorePF", "PF_MT07", "PrisonFarm"),
                                      ("programINVASION", "XX_MT09", "Docks")):
            session, _ = replay([
                line("00.00:000", 0, "RB:  GameStageInfo changed. Program ID: %s, Trial ID: %s, "
                     "Program difficulty: Insane, Stage: %s, Mission: %s, Seed: 1, "
                     "EffectiveNumberOfPlayers: 2" % (program, trial, stage, trial)),
                line("00.01:000", 0, "RB:  GamePhase changed to WaitingForPlayers from None."),
                line("00.02:000", 0, "RB:  Loading screen : hiding."),
            ])
            for _ in range(2):        # once in the intro, once in the trial
                payload = session.build_payload()
                fields = [payload[k] for k in ("details", "state", "large_text", "small_text")
                          if payload.get(k)]
                for fact in (session.trial_name, session.trial_map, session.difficulty_text(),
                             session.program):
                    if fact:
                        hits = sum(fact in field for field in fields)
                        self.assertEqual(hits, 1, "%r appears %d times in %r" % (fact, hits, fields))
                session.consume(line("00.03:000", 0, "RB:  GamePhase changed to StageStarted from StageReady."))

    def test_stage_started_without_a_loading_screen_line(self):
        session, _ = replay([
            line("00.00:000", 0, "OnlineCoreLogs: Find match request is searching."),
            line("00.01:000", 0, "RB:  GamePhase changed to StageStarted from StageReady."),
        ])
        self.assertEqual(session.game_phase, IN_TRIAL)

    def test_loading_screen_alone_still_means_in_trial(self):
        # An older build that never logs GamePhase behaves like before.
        session, _ = replay([
            line("00.00:000", 0, STAGE_INFO),
            line("00.01:000", 0, "RB:  Loading screen : hiding."),
        ])
        self.assertEqual(session.game_phase, IN_TRIAL)

    def test_stale_matchmaking_line_does_not_leave_the_trial(self):
        session, _ = replay(SESSION_LOG[:33])
        self.assertEqual(session.game_phase, IN_TRIAL)
        session.consume(line("40.00:000", 0, "OnlineCoreLogs: Find match request is searching."))
        self.assertEqual(session.game_phase, IN_TRIAL)


class MenuPages(Quiet):
    def test_nested_pages_restore_the_outer_one(self):
        session, changes = replay(SESSION_LOG[:21])
        details = [p["details"] for phase, p in changes if phase == LOBBY]
        self.assertEqual(details[-4:], [
            "At the Terminal", "Browsing Invasion",
            "At the Terminal", "In the Sleep Room"])

    def test_title_screen_then_main_menu(self):
        _, changes = replay(SESSION_LOG[:7])
        details = [p["details"] for _, p in changes]
        self.assertEqual(details, ["In the main menu", "At the title screen",
                                   "In the main menu"])

    def test_staff_and_customisation_pages(self):
        session, _ = replay(SESSION_LOG[:17])
        session.consume(line("26.00:000", 0, "RB:  Pushing menu page: NPCMenu_C_2147478477"))
        self.assertEqual(session.build_payload()["details"], "With the Murkoff staff")
        session.consume(line("26.05:000", 0, "RB:  Popping menu page: NPCMenu_C_2147478477"))
        session.consume(line("26.10:000", 0, "RB:  Pushing menu page: CustomizationMenu_C_2147478000"))
        self.assertEqual(session.build_payload()["details"], "In the customisation menu")

    def test_every_announcement_is_news(self):
        session, _ = replay(SESSION_LOG[:17])
        for widget in ("LobbyNewsMenu", "StoreSaleAnnouncement", "WelcomeBackAnnouncementMenu",
                       "AnniversaryAnnouncementMenu"):
            payload = feed(session, "RB:  Pushing menu page: %s_C_2147479380" % widget)
            self.assertEqual(payload["details"], "Reading the news", widget)
            payload = feed(session, "RB:  Popping menu page: %s_C_2147479380" % widget)
            self.assertEqual(payload["details"], "In the Sleep Room", widget)

    def test_the_director_is_recognised_and_remembered(self):
        session, _ = replay(SESSION_LOG[:17])
        steps = [
            ("Pushing menu page: NPCMenu_C_2147426211", "With the Murkoff staff"),
            ("Pushing menu page: EastermanDetailedMenu_C_2147425979", "With the Director"),
            ("Popping menu page: EastermanDetailedMenu_C_2147425979", "With the Director"),
            ("Popping menu page: NPCMenu_C_2147426211", "In the Sleep Room"),
            ("Pushing menu page: NPCMenu_C_2147424588", "With the Murkoff staff"),
        ]
        for i, (text, expected) in enumerate(steps):
            session.consume(line("27.%02d:000" % i, 0, "RB:  " + text))
            self.assertEqual(session.build_payload()["details"], expected, text)

    def test_menu_activity_can_be_switched_off(self):
        config.SHOW_MENU_ACTIVITY = False
        _, changes = replay(SESSION_LOG[:21])
        self.assertTrue(all(p["details"] in ("In the main menu", "In the Sleep Room",
                                             "Connecting to the Sleep Room", "Looking for a trial")
                            for _, p in changes))


class Identity(Quiet):
    def test_only_the_local_player_is_named(self):
        session, _ = replay(SESSION_LOG)
        self.assertEqual(session.player_name, "Reagent One")

    def test_player_name_is_off_by_default(self):
        _, changes = replay(SESSION_LOG)
        for _, payload in changes:
            self.assertNotIn("Reagent One", flatten(payload))

    def test_no_secret_ever_reaches_a_payload(self):
        config.SHOW_PLAYER_NAME = True
        finished = [line("45.40:%03d" % i, 0, text) for i, text in enumerate(
            [phase("StageEnding", "StageStarted")] + score(PROFILE, "APlus (1.000)")
            + [phase("StageSuccess", "StageEnding")])]
        _, changes = replay(SESSION_LOG[:33] + finished + SESSION_LOG[34:])
        self.assertIn(RESULTS, [phase for phase, _ in changes])
        for _, payload in changes:
            text = flatten(payload)
            for secret in SECRETS:
                self.assertNotIn(secret, text)
            self.assertIsNone(re.search(r"\d+\.\d+\.\d+\.\d+", text), text)


class Wording(Quiet):
    def test_language_follows_the_game(self):
        session, _ = replay(SESSION_LOG[:5])
        self.assertEqual(strings.language(), "en")
        session.consume(line("00.00:000", 0, "RB: Display: New Audio Language : Francais"))
        self.assertEqual(strings.language(), "fr")
        self.assertEqual(session.build_payload()["details"], "Dans le menu principal")

    def test_overrides_win(self):
        config.TEXT_OVERRIDES = {"lobby": "Chilling"}
        _, changes = replay(SESSION_LOG[:17])
        self.assertEqual(changes[-1][1]["details"], "Chilling")

    def test_an_override_with_a_stray_brace_is_ignored(self):
        config.TEXT_OVERRIDES = {"season": "Season {nope}"}
        self.assertEqual(strings.text("season", number=8), "Season 8")

    def test_the_console_keeps_its_own_language(self):
        strings.set_console_language("fr-CA")
        self.assertEqual(strings.ui("lobby"), "Dans la Salle de Repos")
        self.assertEqual(strings.text("lobby"), "In the Sleep Room")
        strings.set_console_language("de-DE")
        self.assertEqual(strings.ui("lobby"), "In the Sleep Room")

    def test_every_language_is_complete(self):
        for code, table in strings.STRINGS.items():
            self.assertEqual(set(table), set(strings.STRINGS[strings.FALLBACK]), code)


class ReplayClock(Quiet):
    def test_phase_start_comes_from_the_log_while_replaying(self):
        session = GameInfo()
        session.clock_offset = 100.0
        session.consume(SESSION_LOG[0])
        self.assertEqual(session.phase_started_at,
                         parse_log_time(SESSION_LOG[0]) + 100.0)

    def test_live_lines_use_the_wall_clock(self):
        session = GameInfo()
        session.consume(SESSION_LOG[0])
        self.assertGreater(session.phase_started_at, parse_log_time(SESSION_LOG[0]) + 3600)


class Endings(Quiet):
    """How a trial ends, and what is said about it."""

    def in_trial(self, *more):
        session, _ = replay(SESSION_LOG[:33])
        self.assertEqual(session.game_phase, IN_TRIAL)
        return session

    def test_completed_with_its_time_and_our_own_grade(self):
        session = self.in_trial()
        payload = feed(session, phase("StageEnding", "StageStarted"), clock="35.%02d:000")
        self.assertEqual(session.game_phase, IN_TRIAL)
        payload = feed(session, *score(PROFILE, "AMinus (0.846)"),
                       phase("StageSuccess", "StageEnding"), clock="35.%02d:400")
        self.assertEqual(session.game_phase, RESULTS)
        self.assertEqual(payload["details"], "Kill the Snitch")
        self.assertEqual(payload["state"], "Completed in 3:57 - Grade A-")   # 31.07:074 -> 35.04:400
        self.assertEqual(payload["small_text"], "Police Station - Standard")
        self.assertNotIn("start", payload)
        # The way out changes nothing until the Sleep Room is there.
        payload = feed(session, phase("ReturnToLobby", "StageSuccess"), leaving("ReturnToLobby"),
                       clock="36.%02d:000")
        self.assertEqual(payload["state"], "Completed in 3:57 - Grade A-")
        payload = feed(session, world(LOBBY_WORLD, "?Source=Experiment"), clock="37.%02d:000")
        self.assertEqual(session.game_phase, LOBBY)
        self.assertEqual(payload["details"], "In the Sleep Room")
        self.assertEqual(payload["small_image"], "ps_trial")
        self.assertEqual(payload["small_text"],
                         "Last trial: Kill the Snitch - Standard - Completed in 3:57 - Grade A-")

    def test_the_last_trial_names_its_difficulty(self):
        for level, english, french in (("Easy", " - Introductory", " - Introduction"),
                                       ("Normal", " - Standard", " - Standard"),
                                       ("Hard", " - Intensive", " - Intensif"),
                                       ("Insane", " - Psychosurgery", " - Psychochirurgie"),
                                       ("Nightmare", " - Nightmare", " - Nightmare"),   # one we do not know
                                       ("Undefined", "", "")):
            session, _ = replay(SESSION_LOG[:17])
            feed(session, world(TRIAL_WORLD), stage_info("programCorePS", "PS_Trial", "PoliceStation", level),
                 HIDING, STARTED, clock="26.%02d:000")
            feed(session, phase("StageFailed", "StageEnding"), clock="28.%02d:003")
            payload = feed(session, world(LOBBY_WORLD, "?Source=ExperimentFail"), clock="29.%02d:000")
            self.assertEqual(payload["small_text"],
                             "Last trial: Kill the Snitch%s - Failed after 1:57" % english)
            # The console says it as well, in its own language.
            strings.set_console_language("fr")
            self.assertEqual(session.last_trial_text(strings.ui),
                             "Kill the Snitch%s - Échouée après 1:57" % french)

    def test_the_longest_last_trial_fits_on_discord(self):
        session = GameInfo()
        for language in strings.available():
            strings.set_language(language)
            for name in set(game_constants.trial_names.values()):
                for level in game_constants.difficulty:
                    session.last_trial = {"name": name, "level": level, "outcome": "failed",
                                          "seconds": 11045, "grade": "A+"}
                    said = strings.text("last_trial", trial=session.last_trial_text())
                    self.assertLessEqual(len(said), 128, said)
                    self.assertIn("3:04:05", said)

    def test_a_grade_that_comes_after_the_result(self):
        session = self.in_trial()
        payload = feed(session, phase("StageSuccess", "StageEnding"), *score(PROFILE, "S (1.2)"),
                       clock="40.%02d:000")
        self.assertEqual(payload["state"], "Completed in 8:52 - Grade S")
        self.assertEqual(session.take_finished()[0]["grade"], "S")

    def test_failed_by_the_phase(self):
        for word in ("StageFailed", "StageFail"):
            session = self.in_trial()
            payload = feed(session, phase(word, "StageEnding"), clock="33.%02d:074")
            self.assertEqual(payload["state"], "Failed after 1:53")

    def test_leaving_early_is_not_a_failure(self):
        # The game writes "ExperimentFail" for it, as seen on 2026-12-22.
        for source in ("ExperimentFail", "Experiment"):
            session = self.in_trial()
            payload = feed(session, world(LOBBY_WORLD, "?Source=" + source), clock="33.%02d:000")
            self.assertEqual(session.take_finished()[0]["outcome"], "unfinished")
            self.assertIsNone(session.last_trial)
            self.assertNotIn("small_image", payload)

    def test_on_the_way_out_of_a_trial(self):
        # Some 45 seconds, during which the trial goes on without the player.
        session = self.in_trial()
        payload = feed(session, leaving("StageStarted"), clock="33.%02d:074")
        self.assertEqual(payload["details"], "Returning to the Sleep Room")
        self.assertEqual(payload["state"], "US East (31 ms)")
        self.assertNotIn("party_size", payload)
        trial, = session.take_finished()
        self.assertEqual((trial["outcome"], round(trial["seconds"])), ("unfinished", 113))
        payload = feed(session, "OnlineCoreLogs: Find match request is searching.",
                       phase("StageEnding", "StageStarted"), phase("StageFailed", "StageEnding"),
                       stage_info("programCorePS", "PS_Trial", "PoliceStation"),
                       leaving("StageFailed"), clock="33.%02d:000")
        self.assertEqual(payload["details"], "Returning to the Sleep Room")
        payload = feed(session, world(LOBBY_WORLD, "?Source=ExperimentFail"), clock="34.%02d:000")
        self.assertEqual(payload["details"], "In the Sleep Room")
        self.assertEqual(session.take_finished(), [])

    def test_giving_up_before_the_doors_open(self):
        session, _ = replay(SESSION_LOG[:26])
        self.assertEqual(session.game_phase, INTRO)
        payload = feed(session, leaving("WaitingForPlayers"),
                       phase("WaitingForPlayersSitting", "WaitingForPlayers"),
                       phase("LoadingStage", "WaitingForPlayersSitting"), clock="30.%02d:000")
        self.assertEqual(payload["details"], "Returning to the Sleep Room")
        feed(session, world(LOBBY_WORLD, "?Source=ExperimentFail"), clock="31.%02d:000")
        self.assertEqual(session.take_finished(), [])
        payload = feed(session, world(TRIAL_WORLD), clock="32.%02d:000")
        self.assertEqual(payload["details"], "Loading trial...")

    def test_results_can_be_switched_off(self):
        config.SHOW_RESULT = config.SHOW_LAST_TRIAL = False
        session = self.in_trial()
        payload = feed(session, phase("StageSuccess", "StageEnding"), clock="35.%02d:000")
        self.assertEqual(payload["state"], "Police Station - Standard")
        payload = feed(session, world(LOBBY_WORLD), clock="36.%02d:000")
        self.assertNotIn("small_image", payload)
        self.assertEqual(session.take_finished()[0]["outcome"], "completed")

    def test_the_searching_line_does_not_end_the_results(self):
        session = self.in_trial()
        feed(session, phase("StageSuccess", "StageEnding"),
             "OnlineCoreLogs: Find match request is searching.", clock="35.%02d:000")
        self.assertEqual(session.game_phase, RESULTS)

    def test_the_game_closing_leaves_the_trial_unfinished(self):
        session = self.in_trial()
        session.abandon()
        session.abandon()
        self.assertEqual([t["outcome"] for t in session.take_finished()], ["unfinished"])


class Therapies(Quiet):
    """The programs that are not one trial after a queue."""

    def test_an_escalation_goes_from_trial_to_trial(self):
        session = GameInfo()
        feed(session, world(TRIAL_WORLD, "?Source=Lobby"), "RB:  Variator Active: Escalation",
             "RB:  Variator Active: ExitRush", stage_info("programCHAIN", "PSB_MT01", "PoliceStation"),
             HIDING, STARTED, "RB:  Variator Active: ExitRush")
        self.assertEqual(session.variator_names, ["Exit Rush"])
        started = session.phase_started_at
        session.phase_started_at -= 100
        payload = feed(session, phase("StageEnding", "StageStarted"),
                       phase("StageSuccess", "StageEnding"), clock="12.%02d:000")
        self.assertEqual(session.game_phase, RESULTS)
        payload = feed(session, world(TRIAL_WORLD, "?Source=TrialChaining"), clock="13.%02d:000")
        self.assertEqual(session.game_phase, LOADING)
        self.assertEqual(session.streak, 2)
        self.assertIsNone(payload["state"])                 # nothing of the last trial is left
        self.assertEqual(session.variators, [])
        payload = feed(session, stage_info("programCHAIN", "FPB_MT02", "FunPark"), HIDING, STARTED,
                       clock="14.%02d:000")
        self.assertEqual(payload["details"], "Open the Gates")
        self.assertEqual(payload["state"], "Escalation - Intensive")
        self.assertEqual(payload["large_text"], "Fun Park - 2 trials in a row")
        self.assertGreaterEqual(session.phase_started_at, started)
        self.assertEqual([t["outcome"] for t in session.take_finished()], ["completed"])
        feed(session, phase("StageFailed", "StageEnding"),
             world(LOBBY_WORLD, "?Source=ExperimentFail"), clock="20.%02d:000")
        self.assertEqual([t["outcome"] for t in session.take_finished()], ["failed"])
        self.assertEqual(session.streak, 0)

    def test_a_chained_trial_was_won_even_without_a_result_line(self):
        session = GameInfo()
        feed(session, world(TRIAL_WORLD), stage_info("programCHAIN", "PSB_MT01", "PoliceStation"),
             HIDING, STARTED, world(TRIAL_WORLD, "?Source=TrialChaining"))
        self.assertEqual([t["outcome"] for t in session.take_finished()], ["completed"])
        self.assertEqual(session.game_phase, LOADING)

    def test_a_hunt_has_two_rounds(self):
        session, _ = replay(SESSION_LOG[:17])
        payload = feed(session, world(TRIAL_WORLD), phase("WaitingForPlayers", "None"),
                       stage_info("programHunt", "SMC_Hunt", "ShoppingMallCarrefour", "Normal", 8),
                       HIDING, STARTED, clock="26.%02d:000")
        self.assertEqual(payload["details"], "Hunt")
        self.assertEqual(payload["state"], "Shopping Mall - Round 1")
        self.assertEqual(payload["party_size"], [8, 8])
        self.assertEqual(payload["large_image"], "sm_trial")
        payload = feed(session, phase("StageEnding", "StageStarted"),
                       phase("RoundCompleting", "StageEnding"),
                       "RB:  Server GamePhase changed to StageReset but forcing populating state.",
                       phase("WaitingForClientsPopulate", "RoundCompleting"), clock="36.%02d:000")
        self.assertEqual(session.game_phase, INTRO)
        self.assertEqual(payload["details"], "Hunt")
        self.assertEqual(payload["state"], "Switching sides")
        payload = feed(session, phase("StageReady", "WaitingForClientsPopulate"), STARTED,
                       clock="37.%02d:000")
        self.assertEqual(payload["state"], "Shopping Mall - Round 2")
        payload = feed(session, phase("StageEnding", "StageStarted"),
                       phase("RoundCompleting", "StageEnding"),
                       "RB:  Scoring: End of trial programHunt SMC_Hunt, mode Hunt",
                       "RB:  Scoring:   Player Reagent One, profile %s, Team1, grade BPlus (0.762)" % PROFILE,
                       "RB:  Scoring:     Round 1, Reagent, grade APlus (1.000)",
                       "RB:  Scoring:     Round 2, Imposter, grade BMinus (0.525)",
                       phase("StageSuccess", "RoundCompleting"), clock="47.%02d:000")
        self.assertEqual(payload["state"], "Match over - Grade B+")
        trials = session.take_finished()
        self.assertEqual(len(trials), 1)
        self.assertEqual((trials[0]["name"], trials[0]["outcome"]), ("Hunt", "played"))
        self.assertEqual(trials[0]["seconds"], 597 + 600)   # both rounds, not the break between
        payload = feed(session, world(LOBBY_WORLD, "?Source=Experiment"), clock="48.%02d:000")
        self.assertEqual(payload["small_text"], "Last trial: Hunt - Match over - Grade B+")

    def test_joining_a_trial_in_progress(self):
        session = GameInfo()
        payload = feed(session, world(TRIAL_WORLD), "RB:  Variator Active: NoJaeger",
                       "RB:  Variator Active: invasion_global",
                       "RB:  Server GamePhase changed to StageStarted but forcing populating state.",
                       phase("WaitingForClientsPopulate", "None"),
                       stage_info("programCoreSM", "SMC_MT02", "ShoppingMallCarrefour", players=4))
        self.assertEqual(session.game_phase, LOADING)     # the server's phase is not ours
        payload = feed(session, HIDING, clock="11.%02d:000")
        self.assertEqual(payload["state"], "Heading to the trial")
        payload = feed(session, phase("StageStarted", "WaitingForClientsPopulate"), clock="12.%02d:000")
        self.assertEqual(payload["details"], "Fabricate the Scandal")
        self.assertEqual(payload["state"], "Shopping Mall - Intensive")
        self.assertIsNone(session.role)                   # that variator proves nothing
        self.assertNotIn("invasion_global", flatten(payload))

    def test_playing_the_imposter(self):
        session = GameInfo()
        feed(session, world(TRIAL_WORLD),
             "RB:  Loading screen: We're an invader and stage is not started yet.",
             stage_info("programCorePS", "PS_Trial", "PoliceStation", players=3))
        payload = feed(session, HIDING, STARTED, clock="11.%02d:000")
        self.assertEqual(payload["details"], "Kill the Snitch")
        self.assertEqual(payload["state"], "Invasion - Intensive")
        self.assertEqual(payload["small_image"], "impostor")
        self.assertEqual(payload["small_text"], "Playing as the Imposter")
        self.assertNotIn("party_size", payload)           # not one of the group the log counts
        payload = feed(session, phase("StageSuccess", "StageEnding"), clock="15.%02d:000")
        self.assertIn("Match over", payload["state"])

    def test_a_rebirth_names_its_trial_in_either_field(self):
        session = GameInfo()
        payload = feed(session, stage_info("programReborn", "release2_saigon_hard", "DowntownSewer",
                                           "Insane", mission="dts_mt03"), STARTED)
        self.assertEqual(payload["details"], "Traffick the Product")
        self.assertEqual(payload["state"], "Rebirth - Psychosurgery")
        self.assertEqual(payload["large_image"], "dts_mt03")
        self.assertTrue(payload["large_text"].startswith("Downtown"))

    def test_a_part_of_a_map_is_that_map(self):
        for stage, name in (("CourthouseJudicial", "Courthouse"), ("ResortSpa", "Resort"),
                            ("PoliceStationBasement", "Police Station"), ("DowntownSewer", "Downtown"),
                            ("ShoppingMallCarrefour", "Shopping Mall"), ("SuburbStreets", "Suburbs")):
            self.assertEqual(game_constants.map_for("XX_MT01", stage), name)

    def test_program_wording(self):
        for program, label in (("programCorePF", None), ("None", None), (None, None),
                               ("programCHAIN", "Escalation"), ("programCREATOR", "Trial Maker"),
                               ("programChristmas3", "Winter Kills"), ("programWMirror2", "Mirror"),
                               ("programChemical2", "Chemical Leak (Part II)"),
                               ("programBloodDrive2", "Blood Drive")):
            self.assertEqual(game_constants.program_label(program), label)

    def test_the_trials_of_season_8(self):
        for trial, stage, name, place in (
                ("BL_Trial", "BunkerLaboratory", "Defile the Blood Bag", "Bunker Laboratory"),
                ("BL_Trial", "SomethingElse", "Defile the Blood Bag", "Bunker Laboratory"),
                ("PFC_MT01", "PrisonFarmYard", "Exfiltrate the Prison", "Prison Farm"),
                ("RES_MT03", "ResortSpa", "Escape the Beloved", "Resort"),
                ("BL_MT07", "BunkerLaboratoryDepths", None, "Bunker Laboratory")):
            session = GameInfo()
            feed(session, stage_info("programCore", trial, stage))
            self.assertEqual((session.trial_name, session.trial_map), (name, place), trial)

    def test_variators_fill_what_room_the_tooltip_has(self):
        session = GameInfo()
        some = ["GenericCollectBoxesSecondaryObjective", "MandatorySecondaryObjective", "BreakTVs",
                "RollingGates_Unlockable", "HighEnemyDensity", "NoPlayerUpgrades", "HudImmersion_Escalation"]
        payload = feed(session, world(TRIAL_WORLD),
                       *["RB:  Variator Active: " + v for v in some],
                       stage_info("programCHAIN", "PSB_MT01", "PoliceStation"), HIDING, STARTED)
        self.assertLessEqual(len(payload["large_text"]), 128)
        self.assertIn("Collect Evidence Boxes, Mandatory Secondary Objective", payload["large_text"])
        self.assertRegex(payload["large_text"], r" \+\d$")
        self.assertNotIn("HudImmersion", payload["large_text"])
        config.SHOW_VARIATORS = False
        self.assertEqual(session.build_payload()["large_text"], "Police Station")


class Searching(Quiet):
    def lobby(self):
        session, _ = replay(SESSION_LOG[:17])
        self.assertEqual(session.game_phase, LOBBY)
        return session

    def test_a_cancelled_search_goes_back_to_the_sleep_room(self):
        session = self.lobby()
        session.phase_started_at = since = 1000.0
        for ending in ("due to a cancellation", "due to a generic failure", "due to a time out"):
            feed(session, "OnlineCoreLogs: Find match request is queued.")
            self.assertEqual(session.game_phase, MATCHMAKING)
            feed(session, "OnlineCoreLogs: Find match request is placing.")
            self.assertEqual(session.game_phase, MATCHMAKING)
            payload = feed(session, "OnlineCoreLogs: Find match failed %s." % ending)
            self.assertEqual(payload["details"], "In the Sleep Room")
            self.assertEqual(payload["start"], since)       # as if they had never left

    def test_failing_to_reach_a_sleep_room(self):
        session, _ = replay(SESSION_LOG[:10])
        self.assertEqual(session.game_phase, CONNECTING)
        payload = session.build_payload()
        self.assertEqual(payload["details"], "Connecting to the Sleep Room")
        self.assertNotIn("start", payload)
        payload = feed(session, "OnlineCoreLogs: Find match failed due to a time out.")
        self.assertEqual(payload["details"], "In the main menu")

    def test_the_menu_opened_before_the_search_is_still_open_after(self):
        session = self.lobby()
        feed(session, "RB:  Pushing menu page: CharacterSheet_C_2147478701",
             "OnlineCoreLogs: Find match request is searching.")
        self.assertEqual(session.build_payload()["details"], "Looking for a trial")
        payload = feed(session, "OnlineCoreLogs: Find match failed due to a cancellation.")
        self.assertEqual(payload["details"], "At the Terminal")

    def test_an_endless_search_is_dropped(self):
        session = self.lobby()
        feed(session, "OnlineCoreLogs: Find match request is searching.")
        self.assertFalse(session.tick())
        session.phase_started_at -= config.MATCHMAKING_HOLD
        self.assertTrue(session.tick())
        self.assertEqual(session.game_phase, LOBBY)

    def test_a_failure_during_a_trial_changes_nothing(self):
        session, _ = replay(SESSION_LOG[:33])
        feed(session, "OnlineCoreLogs: Find match failed due to a time out.")
        self.assertEqual(session.game_phase, IN_TRIAL)


class SleepRoomTables(Quiet):
    SIT = "LogRBLobbyGames: Verbose:  Chess: Player: %s Entered game"
    STAND = "RB: UpdateInputMode: Switching to game input mode"

    def test_chess_from_sitting_down_to_standing_up(self):
        session, _ = replay(SESSION_LOG[:17])
        payload = feed(session, self.SIT % FRIEND, clock="30.%02d:000")
        self.assertEqual(payload["details"], "In the Sleep Room")       # someone else's game
        payload = feed(session, self.SIT % "Reagent One", clock="31.%02d:000")
        self.assertEqual(payload["details"], "Playing chess")
        payload = feed(session, "RB:  Pushing menu page: CharacterSheet_C_1", clock="32.%02d:000")
        self.assertEqual(payload["details"], "At the Terminal")
        payload = feed(session, "RB:  Popping menu page: CharacterSheet_C_1", clock="33.%02d:000")
        payload = feed(session, self.STAND, clock="33.%02d:008")        # the menu's own switch
        self.assertEqual(payload["details"], "Playing chess")
        payload = feed(session, self.STAND, clock="40.%02d:000")
        self.assertEqual(payload["details"], "In the Sleep Room")

    def test_an_unknown_table_goes_by_its_own_name(self):
        session, _ = replay(SESSION_LOG[:17])
        payload = feed(session, "LogRBLobbyGames: Verbose:  Darts: Player: Reagent One Entered game")
        self.assertEqual(payload["details"], "Playing Darts")

    def test_the_table_is_dropped_after_a_while(self):
        session, _ = replay(SESSION_LOG[:17])
        feed(session, self.SIT % "Reagent One")
        session.lobby_game_at -= config.LOBBY_GAME_HOLD
        self.assertTrue(session.tick())
        self.assertEqual(session.build_payload()["details"], "In the Sleep Room")


class Server(Quiet):
    def test_the_first_measure_stands_until_the_game_picks_a_region(self):
        session, _ = replay(SESSION_LOG[:1])
        payload = feed(session, "LogQos: Display: Current: US-EAST-1 ",
                       "LogQos: Display: \t  Datacenter: eu-central-1 98ms (100.00%) Success",
                       "LogQos: Display: \t  Datacenter: us-east-1 32ms (100.00%) Success")
        self.assertEqual(payload["state"], "US East (32 ms)")
        payload = feed(session, "OnlineCoreLogs: Keeping eu-central-1 - 96")
        self.assertEqual(payload["state"], "Europe (96 ms)")
        self.assertFalse(session.consume(line("50.00:000", 0, "LogQos: Display: Current: US-EAST-1 ")))

    def test_a_ping_the_game_could_not_measure_is_left_out(self):
        session, _ = replay(SESSION_LOG[:1])
        payload = feed(session, "LogQos: Display: Current:  ",
                       "LogQos: Display: \t  Datacenter: us-east-1 9999ms (0.00%) Invalid",
                       "OnlineCoreLogs: Matchmaking region latency for us-east-1: 281",
                       "OnlineCoreLogs: Keeping us-east-1 - 281")
        self.assertEqual(payload["state"], "US East")
        payload = feed(session, "LogQos: Display: Current: US-EAST-1 ",
                       "LogQos: Display: \t  Datacenter: us-east-1 29ms (100.00%) Success",
                       "OnlineCoreLogs: Keeping us-east-1 - 29")
        self.assertEqual(payload["state"], "US East (29 ms)")

    def test_the_region_can_be_kept_private(self):
        config.SHOW_REGION = False
        _, changes = replay(SESSION_LOG)
        self.assertNotIn("US East", "".join(flatten(p) for _, p in changes))


class Statistics(Quiet):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "stats.json")

    def test_outcome_and_favourites_are_recorded(self):
        stats = Stats(self.path)
        session, _ = replay(SESSION_LOG)
        self.assertEqual(stats.record(session.take_finished()), 1)
        self.assertEqual(stats.total["trials"], 1)
        self.assertEqual(stats.total["outcomes"], {"unfinished": 1})
        self.assertEqual(stats.total["maps"], {"Police Station": 1})
        self.assertEqual(stats.total["names"], {"Kill the Snitch": 1})
        self.assertGreaterEqual(stats.total["longest"], 600)
        rows = "\n".join(stats.summary())
        self.assertIn("1 left early", rows)
        self.assertIn("Kill the Snitch", rows)
        reloaded = Stats(self.path)
        self.assertEqual(reloaded.total["outcomes"], {"unfinished": 1})

    def test_a_trial_already_counted_is_not_counted_again_from_the_log(self):
        stats = Stats(self.path)
        session, _ = replay(SESSION_LOG)
        trial = session.take_finished()[0]
        self.assertEqual(stats.record([trial]), 1)
        # The tool restarted: the log says it ended a few seconds earlier.
        again = dict(trial, ended_at=trial["ended_at"] - 7)
        later = dict(trial, ended_at=trial["ended_at"] + 600)
        self.assertEqual(Stats(self.path).record([again]), 0)
        self.assertEqual(Stats(self.path).record([again, later]), 1)

    def test_only_the_time_between_the_doors_counts(self):
        session, _ = replay(SESSION_LOG[:31])     # stops before StageStarted
        self.assertEqual(session.game_phase, INTRO)
        session.abandon()
        self.assertEqual(session.take_finished(), [])

    def test_a_bounce_back_is_not_a_trial(self):
        session, _ = replay(SESSION_LOG[:33])
        feed(session, world(LOBBY_WORLD), clock="31.%02d:900")
        stats = Stats(self.path)
        self.assertEqual(stats.record(session.take_finished()), 0)
        self.assertFalse(os.path.exists(self.path))

    def test_a_file_of_the_first_version_is_kept_and_respelled(self):
        old = {"version": 1, "first_seen": 5.0, "total": {
            "trials": 3, "seconds": 900.0, "maps": {"Police Station": 3}, "difficulties": {},
            "names": {"Kill The Snitch": 2, "Kill the Snitch": 1}, "outcomes": {"failed": 3},
            "longest": "oops"}}
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(old, f)
        stats = Stats(self.path)
        self.assertEqual(stats.total["trials"], 3)
        self.assertEqual(stats.total["names"], {"Kill the Snitch": 3})
        self.assertEqual(stats.total["longest"], 0.0)
        self.assertEqual(stats.counted_until, os.path.getmtime(self.path))

    def test_grades_are_listed_best_first(self):
        self.assertEqual(Stats._grades({"B": 2, "A-": 1, "S": 1, "A+": 3, "A": 1}),
                         "S x1  A+ x3  A x1  A- x1  B x2")


class DataTables(Quiet):
    def test_check_finds_no_problem(self):
        self.assertEqual(check.problems(), [])

    def test_only_uploaded_artwork_is_asked_for(self):
        for trial_id in list(game_constants.trial_names) + ["XX_MT01", "SMC_Hunt", None]:
            image = game_constants.artwork_for(trial_id, game_constants.map_for(trial_id), "murkoff")
            self.assertIn(image, game_constants.artwork, trial_id)
        self.assertEqual(game_constants.artwork_for("TFW_MT02", "Toy Factory", "murkoff"), "tfw_mt0")
        self.assertEqual(game_constants.artwork_for("ORI_MT02", "Orphanage", "murkoff"), "or_trial")

    def test_an_unnamed_trial_is_written_down_once(self):
        with tempfile.TemporaryDirectory() as folder:
            config.UNKNOWN_TRIALS_FILE = os.path.join(folder, "unknown.txt")
            for _ in range(2):
                session = GameInfo()
                feed(session, stage_info("programCore", "QQ_MT01", "NewPlace"))
                game_info._unknown_trials.clear()
            with open(config.UNKNOWN_TRIALS_FILE, encoding="utf-8") as f:
                rows = f.read().splitlines()
            self.assertEqual([row.split("\t")[1:] for row in rows], [["QQ_MT01", "New Place", "NewPlace"]])
            self.assertEqual(check.unnamed_trials(), ["QQ_MT01"])


if __name__ == "__main__":
    unittest.main()
