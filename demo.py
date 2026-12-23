"""`python main.py --demo`: a made-up session, to see the console at work.

The lines go through the same parser as the game's own log. Nothing is sent to
Discord and nothing is counted in the statistics.
"""

import random

import config
import system
from GameInfo import GameInfo

_HOST = "LogLoad: LoadMap: 203.0.113.1:7777"
_TRIAL = _HOST + "/Game/Maps/Global/OPP_Persistent?Source="
_LOBBY = _HOST + "/Game/Maps/Lobby/Lobby_Persistent?Source="
_HIDING = "RB:  Loading screen : hiding."
_SEARCH = "OnlineCoreLogs: Find match request is searching."
_ME = "00000000-0000-4000-8000-000000000001"


def _stage(program, trial, stage, difficulty, players):
    return ("RB:  GameStageInfo changed. Program ID: %s, Trial ID: %s, Program difficulty: %s, "
            "Stage: %s, Mission: %s, Seed: 1, EffectiveNumberOfPlayers: %d"
            % (program, trial, difficulty, stage, trial, players))


def _phase(name):
    return "RB:  GamePhase changed to %s from None." % name


def _score(grade):
    return "RB:  Scoring:   Player Reagent, profile %s, Team1, grade %s (0.9)" % (_ME, grade)


# (seconds it stays on screen, minutes on the log's clock, line)
_SESSION = [
    (0, 0, "LogInit: Build: release-8-0-CL-000000"),
    (3, 0, "LogLoad: LoadMap: /Game/Maps/Global/MainMenu?Name=Player"),
    (0, 0, "OnlineCoreLogs: Keeping eu-central-1 - 31"),
    (3, 1, _SEARCH),
    (3, 1, _LOBBY + "MainMenu"),
    (0, 1, "RB:  [local] Player Init Replicated. Player Id = Reagent [AAAAA] [%s],  Player Slot = 0, "
           "IsLocallyControlled = Yes " % _ME),
    (3, 1, "RB:  Pushing menu page: CharacterSheet_C_1"),
    (2, 2, "RB:  Popping menu page: CharacterSheet_C_1"),
    (4, 3, "LogRBLobbyGames: Verbose:  Chess: Player: Reagent Entered game"),
    (4, 5, _SEARCH),
    # an ordinary trial
    (0, 6, _TRIAL + "Lobby"),
    (3, 6, _stage("programCorePS", "PS_Trial", "PoliceStation", "Normal", 3)),
    (0, 6, _phase("WaitingForPlayers")),
    (2, 6, _HIDING),
    (3, 7, _phase("LoadingStage")),
    (9, 8, _phase("StageStarted")),
    (0, 26.4, _score("APlus")),
    (6, 26.4, _phase("StageSuccess")),
    (4, 27, _LOBBY + "Experiment"),
    # an Escalation, lost on its second trial
    (3, 28, _SEARCH),
    (0, 29, _TRIAL + "Lobby"),
    (0, 29, "RB:  Variator Active: ExitRush"),
    (0, 29, "RB:  Variator Active: NoPlaceToHide"),
    (2, 29, _stage("programCHAIN", "FPB_MT02", "FunPark", "Insane", 4)),
    (0, 29, _phase("LoadingStage")),
    (2, 29, _HIDING),
    (7, 30, _phase("StageStarted")),
    (4, 38.2, _phase("StageSuccess")),
    (0, 39, _TRIAL + "TrialChaining"),
    (0, 39, "RB:  Variator Active: ColdSnap"),
    (0, 39, "RB:  Variator Active: BreakTVs"),
    (2, 39, _stage("programCHAIN", "TFS_MT03", "ToyFactory", "Insane", 4)),
    (0, 39, _phase("LoadingStage")),
    (2, 39, _HIDING),
    (7, 40, _phase("StageStarted")),
    (6, 45.6, _phase("StageFailed")),
    (3, 46, _LOBBY + "ExperimentFail"),
    # invading someone else's trial
    (3, 47, _SEARCH),
    (0, 48, _TRIAL + "Lobby"),
    (0, 48, "RB:  Loading screen: We're an invader and stage is not started yet."),
    (2, 48, _stage("programCoreSR", "SR_Trial", "Suburb", "Hard", 2)),
    (0, 48, _phase("StageReady")),
    (0, 48, _HIDING),
    (7, 48, _phase("StageStarted")),
    (4, 57, _phase("StageSuccess")),
    # a Hunt, in two rounds
    (0, 58, _LOBBY + "Experiment"),
    (2, 58, _SEARCH),
    (0, 59, _TRIAL + "Lobby"),
    (2, 59, _stage("programHunt", "SMC_Hunt", "ShoppingMallCarrefour", "Normal", 8)),
    (0, 59, _phase("StageReady")),
    (0, 59, _HIDING),
    (5, 60, _phase("StageStarted")),
    (0, 70, _phase("RoundCompleting")),
    (3, 70, _phase("WaitingForClientsPopulate")),
    (5, 71, _phase("StageStarted")),
    (0, 81, _score("B")),
    (5, 81, _phase("StageSuccess")),
    (4, 82, _LOBBY + "Experiment"),
]


def play(app):
    """Go through the session again and again, until asked to stop."""
    app.pause(2)
    while not app.instance.stopping():
        session = GameInfo()
        if config.LANGUAGE == "auto":
            session.game_language = system.windows_language()
            session.use_language()
        app.scene.game = True
        for seconds, minutes, text in _SESSION:
            hour, rest = divmod(minutes, 60)
            stamp = "[2026.12.08-%02d.%02d.%02d:000][  0]" % (18 + hour, rest, minutes * 60 % 60)
            if app.consume(session, stamp + text):
                app.announce(session)
            for _ in range(seconds):
                app.scene.heard(random.choice((0, 2, 4, 9, 20)))
                if app.pause(1):
                    return
        app.scene.game = False
        app.scene.look(None)
        app.client.set(None)
        app.pause(5)
