"""Static game data: what the log strings mean, and how trial ids read out.

Everything here was read out of a captured OPP.log, the profile save, the
game's own session file, the message templates inside the game's executable
or the official patch notes; FINDINGS.md says what was checked against what.
"""

import re

# Substring found in a log line -> the event it announces. The first match on
# a line wins, so the specific markers come before the loose ones.
#
# Plain substring tests are used rather than one big alternation regex: over a
# 10 MB log the substring pass is roughly twenty times faster.
markers = {
    # phase changes
    "GameStageInfo changed": "stage_info",
    # A note about the server, not a change of phase: it has to come before
    # the marker below, which its text contains.
    "Server GamePhase changed to ": "server_note",
    "GamePhase changed to ": "game_phase",
    "/Game/Maps/": "world",
    "Find match request is ": "matchmaking",
    "Find match failed": "matchmaking_failed",
    "Loading screen : hiding": "loaded",
    "Loading screen: We're an invader": "invader",
    "Loading screen: Invader waiting": "invader",
    "Loading screen: Player is leaving": "leaving",
    "RB:  Scoring: ": "scoring",
    # context picked up along the way
    "Variator Active: ": "variator",
    "LogRBLobbyGames": "lobby_game",
    "Pushing menu page: ": "menu_push",
    "Popping menu page: ": "menu_pop",
    "UpdateInputMode: Switching to game input mode": "input_game",
    "matchmaking configuration name is: ": "build",
    "LogInit: Build: ": "build",
    "New Audio Language : ": "audio_language",
    "Player Init Replicated. Player Id = ": "player_init",
    "Keeping ": "region",
    "LogQos: Display: Current: ": "qos_region",
    " Datacenter: ": "qos_ping",
}

# The trial server's own state machine, as logged by
# "GamePhase changed to StageStarted from StageReady.", in the order it runs.
# The list is the game's own EGamePhase, read out of its executable. Everything
# before StageStarted is the intro: players load in and sit down in the wagon,
# and the stage is generated during the ride. The value is the strings.py key
# wording that stretch, None where the presence has its own way to say it.
STAGE_STARTED = "StageStarted"
ROUND_OVER = "RoundCompleting"      # Hunt only: one of its two rounds is over
stage_phases = {
    "None": None,
    "WaitingForPlayers": "waiting_players",
    "WaitingForPlayersSitting": "waiting_players",
    "LoadingStage": "wagon",
    "Populating": "wagon",
    "WaitingForClientsPopulate": "wagon",
    "StageReady": "wagon",
    STAGE_STARTED: None,
    "StageEnding": None,
    ROUND_OVER: None,
    "StageReset": None,
    "StageSuccess": None,
    "StageFailed": None,
    "ReturnToLobby": None,
    "PostGameExitTimeout": None,
}

# The phases that say how the trial ended.
COMPLETED = "completed"
FAILED = "failed"
trial_results = {
    "StageSuccess": COMPLETED,
    "StageFailed": FAILED,
    "StageFail": FAILED,
}

# "?Source=..." in the travel URL says where the player comes from. The names
# are the game's own EClientTravelSource. "ExperimentFail" is not taken for a
# failure: leaving early writes it too, and a trial that was really lost has
# gone through StageFailed before.
SOURCE_CHAINED = "TrialChaining"    # Escalation: straight on to the next trial

# The Sleep Room's two-player tables, logged as
# "LogRBLobbyGames: Verbose:  Chess: Player: Sam Entered game".
#
# Chess is the only table the game reports. Profile-*.sav also holds reward
# icons for an arm wrestling table and a Stroop test
# ("player_icon_minigame_armwrestling_01", "_stroop_01"), but sitting at
# either writes nothing at all: checked on 2026-11-01 by recording every new
# line shape across every log category while using all three in turn, with
# chess as the control. They are therefore not listed - an entry for them
# could never fire, and would only suggest the presence covers them.
#
# `lobby_game_key` still matches loosely, so a renamed or re-cased table keeps
# working, and one it cannot place is shown under the log's own name.
#
# Sitting down is logged, standing up is not, at any verbosity. Leaving the
# table instead shows up as a lone "Switching to game input mode"; closing a
# menu writes the same line but within milliseconds of its "Popping menu
# page", which is how the two are told apart. See LEAVE_GRACE in GameInfo.
lobby_games = {
    "chess": "game_chess",
}

_SLUG = re.compile(r"[^a-z0-9]")
_MIN_PARTIAL = 5        # shorter overlaps than this are coincidence, not a name


def lobby_game_key(name):
    """The strings.py key for a table name as the log spells it, or None.

    Case and punctuation are ignored, and either name may be part of the
    other, so "ArmWrestling", "Arm_Wrestling" and "ArmWrestlingTable" all
    reach the same wording without anyone having to guess which one the game
    writes.
    """
    slug = _SLUG.sub("", name.lower())
    if not slug:
        return None
    if slug in lobby_games:
        return lobby_games[slug]
    for known, key in lobby_games.items():
        shorter = min(len(known), len(slug))
        if shorter >= _MIN_PARTIAL and (known in slug or slug in known):
            return key
    return None


# Menu widget name fragment -> the strings.py key describing what it is.
# Matched against the widget in "Pushing menu page: <Widget>_C_2147478701".
# Anything not listed here simply leaves the presence alone.
#
# The names are the widgets' own, not what is on screen, each checked by
# opening the screen with the tool running: "CharacterSheet" is the Terminal
# (trial, loadout, tasks, catalogs, store), "CustomizationMenu" the cell
# decoration, and "NPCMenu" every staff station alike (the Director,
# Prescriptions, Rigs, Amps) - the log never says which. Only the Director
# gives himself away, through the "EastermanDetailedMenu" sub page his
# records, badges, evidence and newspapers open.
menu_pages = {
    "SplashScreen": "page_splash",
    "CharacterSheet": "page_terminal",
    "CustomizationMenu": "page_customization",
    "EastermanDetailedMenu": "page_director",
    "NPCMenu": "page_staff",
    "Invasion": "page_invasion",
    "RewardMenu": "page_rewards",
    "LobbyNewsMenu": "page_news",
    "Announcement": "page_news",        # a sale, an anniversary, a welcome back
    "MenuTutorials": "page_tutorials",
    "SeasonalVideo": "page_season",
    "TwitchAccountLinking": "page_twitch",
}

# Pages whose wording is only a stand-in until a sub page says which station
# it is; the sub page's wording then sticks to them until they close.
placeholder_pages = {"NPCMenu"}

# The regions the game pings on startup, as they appear in
# "OnlineCoreLogs: Keeping us-east-1 - 26".
regions = {
    "us-east-1": "US East",
    "us-west-2": "US West",
    "eu-central-1": "Europe",
    "sa-east-1": "South America",
    "me-south-1": "Middle East",
    "ap-northeast-2": "Asia Northeast",
    "ap-southeast-1": "Asia Southeast",
    "ap-southeast-2": "Oceania",
}

# "Program ID: programCorePF" -> what to add to the presence. The Core
# programs are the ordinary trials and add nothing; the map already says which
# one. The keys leave out what the ids wrap around a name: "program" in front,
# a W for a weekly (now "Routine") therapy, a number for each new edition. So
# next year's programChristmas3 already reads "Winter Kills". A full key such
# as "Chemical2" wins over the bare name, and an id without an entry is shown
# by its own name, so a new program is visible without being mis-named.
HUNT = "Hunt"
ESCALATION = "Escalation"
INVASION = "Invasion"
programs = {
    "CHAIN": ESCALATION,
    "INVASION": INVASION,
    "CREATOR": "Trial Maker",
    "Hunt": HUNT,
    "Reborn": "Rebirth",
    "Chemical": "Chemical Leak",
    "Chemical2": "Chemical Leak (Part II)",  # read off the screen, 2026-09-19
    "Christmas": "Winter Kills",
    "Prime": "Prime Time",
    "Quiet": "Be Quiet",
    # Mirror and Classified were announced together (2026-05-19), and the save
    # holds programWMirror and programWMystery: the second one is Classified,
    # "multiple secret variators".
    "Mirror": "Mirror",
    "Mystery": "Classified",
}

_PROGRAM_PREFIX = "program"
_CORE_PROGRAM = "Core"
_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")


def program_label(program_id):
    """Wording for a program id, or None when there is nothing worth adding."""
    name = program_id or ""
    if name.startswith(_PROGRAM_PREFIX):
        name = name[len(_PROGRAM_PREFIX):]
    if not name or name == "None" or name.startswith(_CORE_PROGRAM):
        return None
    if name in programs:
        return programs[name]
    name = name.rstrip("0123456789") or name
    if name[0] == "W" and name[1:2].isupper():
        name = name[1:]
    return programs.get(name) or _CAMEL.sub(" ", name)


# "Stage: PrisonFarm" -> the map as the game names it. MK-Challenges run in a
# part of a map and say so ("CourthouseJudicial", "ResortSpa"), which is why
# only the beginning of the stage has to match.
stages = {
    "PoliceStation": "Police Station",
    "Orphanage": "Orphanage",
    "FunPark": "Fun Park",
    "Courthouse": "Courthouse",
    "ToyFactory": "Toy Factory",
    "Docks": "Docks",
    "Downtown": "Downtown",
    "Suburb": "Suburbs",
    "ShoppingMall": "Shopping Mall",
    "Resort": "Resort",
    "TelevisionStudio": "Television Studio",
    "PrisonFarm": "Prison Farm",
    "Bunker": "Bunker Laboratory",
    "WasteTunnel": "Waste Tunnel",
    "Mansion": "Mansion",
}


def stage_name(stage):
    """The stage in words. Exact for every map name known so far."""
    return _CAMEL.sub(" ", stage) if stage else None


def _stage_map(stage):
    lowered = (stage or "").lower()
    for start, name in stages.items():
        if lowered.startswith(start.lower()):
            return name
    return None


def map_for(trial_id, stage=None):
    """The map of a trial, from the best source the log gives.

    The log's own map name beats the trial id, which is a fallback for a map
    this file does not know and for logs that do not carry one.
    """
    trial_id = trial_id or ""
    return (_stage_map(stage) or trial_places.get(canonical_trial(trial_id))
            or trial_maps.get(trial_id[:2].upper()) or stage_name(stage))


# Trial id -> display name.
# Can be found from fmodel: OPP/Content/Text/Program_Trials.json
#
# Each trial also has a video named after it in OPP/Content/Movies, which is
# not encrypted. The ids of season 8 come from there: BL_T01.bk2, which the log
# confirmed to be BL_Trial, PFC_MT01.bk2 and RES_MT03.bk2.
trial_names = {
    # Mansion
    "TrialMansion": "Welcome",
    "TrialRelease01": "Farewell",
    # Police Station
    "PS_Trial": "Kill the Snitch",
    "PSB_MT01": "Cancel the Autopsy",
    "PSB_MT02": "Sabotage the Lockdown",
    "PSB_MT03": "Eliminate the Past",
    "PSO_MT01": "Release the Prisoners",
    "PSO_MT02": "Seize the Narcotics",
    "PSA_MT01": "Teach the Police Officer",
    # Orphanage
    "OR_Trial": "Cleanse the Orphans",
    "ORS_MT01": "Feed the Children",
    "ORS_MT02": "Foster the Orphans",
    "ORS_MT03": "Reunite the Family",
    "ORI_MT01": "Gather the Children of God",
    "ORI_MT02": "Compel the Children",
    # Fun Park
    "FP_Trial": "Grind the Bad Apples",
    "FPB_MT01": "Punish the Miscreants",
    "FPB_MT02": "Open the Gates",
    "FPB_MT03": "Deface the Futtermans",
    "FPC_MT01": "Drill the Futterman",
    "FPC_MT02": "Redeem Your Freedom",
    "FPI_MT01": "Beguile the Children",
    "FPI_MT02": "Win the Truth",
    # Courthouse
    "CH_Trial": "Vindicate the Guilty",
    "CHA_MT01": "Escape the Courthouse",
    "CHA_MT02": "Destroy the Evidence",
    "CHA_MT03": "Fuel the Release",
    "CHJ_MT01": "Tilt the Scales of Justice",
    "CHJ_MT02": "Sentence the Prosecuted",
    "CHJ_MT03": "Bribe the Judges",
    # Toy Factory
    "TF_Trial": "Pervert the Futterman",
    "ToyFactory": "Pervert the Futterman",  # the 45 min Toy Factory id
    "TFS_MT01": "Crush the Sex Toys",
    "TFS_MT02": "Incinerate the Sex Toys",
    "TFS_MT03": "Fumigate the Factory",
    "TFW_MT01": "Shutdown the Factory",
    "TFW_MT02": "Flatten the Foreman",
    "TFW_MT03": "Sanitize the Factory",
    # Docks
    "MH_Trial": "Poison the Medicine",
    "MHS_MT01": "Empty the Vault",
    "MHS_MT02": "Poison the Cattle",
    "MHS_MT03": "Stash the Contraband",
    "MHS_MT04": "Cook the Informant",
    # Downtown
    "DT_Trial": "Pleasure the Prosecutor",
    "DTS_MT01": "Kidnap the Mistress",
    "DTS_MT02": "Spread the Disease",
    "DTS_MT03": "Traffick the Product",
    # Suburbs
    "SR_Trial": "Liquidate the Union",
    "SRR_MT01": "Get Out the Vote",
    "SRR_MT02": "Disrupt the Neighborhood",
    "SRR_MT03": "Eliminate the Legacy",
    # Shopping Mall
    "SM_Trial": "Kill the Politician",
    "SMC_MT01": "Investigate the Minotaur",
    "SMC_MT02": "Fabricate the Scandal",
    "SMC_MT03": "Fund the Campaign",
    # Resort
    "RE_Trial": "Despoil the Auction",
    "RES_MT01": "Solve the Murder",
    "RES_MT02": "Incinerate the Relic",
    "RES_MT03": "Escape the Beloved",
    # Television Studio
    "TS_Trial": "Silence the Idol",
    "TSR_MT01": "Cancel the Broadcast",
    "TSR_MT02": "Change the Program",
    # Prison Farm
    "PF_Trial": "Locksock the Warden",
    "PFC_MT01": "Exfiltrate the Prison",
    # Bunker Laboratory
    "BL_Trial": "Defile the Blood Bag",
    # Amelia's escapes
    "Escape_Amelia": "Escape, 1960",
    "TrialRelease_AE": "Escape",
    "AET_MT01": "Escape the Lies",
    "AET_MT02": "Escape, 1961",
}

_BY_LOWER = {trial_id.lower(): trial_id for trial_id in trial_names}


def canonical_trial(trial_id):
    """The trial_names key for an id however the log cases it, or None."""
    return _BY_LOWER.get((trial_id or "").lower())


# First two characters of a trial id, in capitals -> map name.
trial_maps = {
    "PS": "Police Station",
    "OR": "Orphanage",
    "FP": "Fun Park",
    "CH": "Courthouse",
    "TF": "Toy Factory",
    "TO": "Toy Factory",            # ToyFactory
    "MH": "Docks",
    "DT": "Downtown",
    "SR": "Suburbs",
    "SM": "Shopping Mall",
    "RE": "Resort",
    "TS": "Television Studio",
    "PF": "Prison Farm",
    "BL": "Bunker Laboratory",
    "AE": "Waste Tunnel",
}

# The trials whose id does not start with their map.
trial_places = {
    "TrialMansion": "Mansion",
    "TrialRelease01": "Mansion",
    "Escape_Amelia": "Waste Tunnel",
    "TrialRelease_AE": "Waste Tunnel",
    "AET_MT02": "Sinyala Facility",
}

# "Program difficulty: Insane" -> the strings.py key naming it as the game does
# on screen. These are the EProgramDifficulty enum values, also in the save.
difficulty = {
    "Easy": "difficulty_easy",
    "Normal": "difficulty_normal",
    "Hard": "difficulty_hard",
    "Insane": "difficulty_insane",
}

# --- Artwork ---------------------------------------------------------------

# What the Discord application holds for the presence. An image that is not
# there leaves a hole in the card, so only these are ever asked for. Add a name
# here when you upload one: "xx_mt01" is found by itself for trial XX_MT01.
artwork = set("""
    murkoff reagent impostor
    trialmansion trialrelease01 trialrelease_ae escape_amelia
    ae_trial aet_mt01
    ch_trial cha_mt01 cha_mt02 cha_mt03 chj_mt01 chj_mt02
    dt_trial dts_mt01 dts_mt02 dts_mt03
    fp_trial fpb_mt01 fpb_mt02 fpb_mt03 fpc_mt01 fpc_mt02 fpi_mt01
    mh_trial mhs_mt01 mhs_mt02 mhs_mt03 mhs_mt04
    or_trial ors_mt01 ors_mt02 ors_mt03 ori_mt01
    ps_trial psa_mt01 psb_mt01 psb_mt02 psb_mt03 pso_mt01 pso_mt02
    re_trial res_mt01
    sm_trial smc_mt01 smc_mt02
    sr_trial srr_mt01 srr_mt02 srr_mt03
    tfs_mt01 tfs_mt02 tfs_mt03 tfw_mt01 tfw_mt0 toyfactory
    ts_trial
""".split())

# The trials whose artwork goes by another name.
artwork_names = {
    "TF_Trial": "toyfactory",
    "TFW_MT02": "tfw_mt0",          # uploaded under a cut-off name
}

# What stands in for a trial without artwork: the main trial of its map.
map_artwork = {
    "Police Station": "ps_trial",
    "Orphanage": "or_trial",
    "Fun Park": "fp_trial",
    "Courthouse": "ch_trial",
    "Toy Factory": "toyfactory",
    "Docks": "mh_trial",
    "Downtown": "dt_trial",
    "Suburbs": "sr_trial",
    "Shopping Mall": "sm_trial",
    "Resort": "re_trial",
    "Television Studio": "ts_trial",
    "Waste Tunnel": "ae_trial",
    "Mansion": "trialmansion",
}


def artwork_for(trial_id, map_name, default):
    """The uploaded image that suits a trial best."""
    own = artwork_names.get(canonical_trial(trial_id)) or (trial_id or "").lower()
    if own in artwork:
        return own
    return map_artwork.get(map_name, default)


# --- Variators -------------------------------------------------------------

# "Variator Active: ExitRush" -> the rule as the game words it. Only the ones
# listed are shown: the log also carries internal ids that mean nothing to a
# player ("invasion_global", "HudImmersion_Escalation").
#
# Wording from https://github.com/kadrxy/translations, MIT licence, copyright
# (c) 2026 OutlastTrialsStats; the notice is in THIRD_PARTY.md.
variators = {
    "BadTrip1": "Bad Trip",
    "BadTrip2": "Bad Trip II",
    "BarricadedDoors": "Boarded-Up Doors",
    "Bleeding": "Bleeding",
    "BlockedDoors": "Blocked Doors",
    "BombStrapped": "Bomb Countdown",
    "BreakTVs": "Break the Televisions",
    "ColdMines": "Frost Mines",
    "ColdSnap": "Cold Snap",
    "ColdTrial": "Permafrost",
    "CollectFromCorpses": "Harvest Organ Samples",
    "CollectGenericSchematics": "Collect Schematics",
    "CollectGifts": "Collect the Gifts",
    "CollectRats": "Collect the Rats",
    "DamageDisableRigs": "Damage Disables Rig",
    "DeadlyPrimeAsset": "Deadly Prime Asset",
    "DeadlyTraps": "Deadly Traps",
    "DeepBurn": "Deep Burn",
    "EnragedEnemies": "Enraged Enemies",
    "ExitRush": "Exit Rush",
    "FindTheRadio": "Find the Radio",
    "FindTheTelevision": "Locate the Broadcast",
    "FireMines": "Fire Mines",
    "FlameThrowerTraps": "Flame Throwers",
    "FrancoTime": "Franco Barbi",
    "GenericCollectBoxesSecondaryObjective": "Collect Evidence Boxes",
    "GenericFrequencyMatchSecondaryObjective": "Decypher Broadcast",
    "GlassDamage": "Sharp Glass",
    "HealthSickness": "Health Sickness",
    "HighDoorVariators": "Unreliable Doors",
    "HighEnemyDensity": "High Enemy Density",
    "HudImmersion": "No Player Names",
    "Insane_TrialMaker": "Psychosurgery",
    "Inventory_Minus1": "Limited Inventory",
    "Inventory_Minus2": "Limited Inventory II",
    "Jaeger": "Jaeger",
    "KressTime": "Kress Twins",
    "LevelOne": "Level One",
    "LiliyaTime": "Liliya Bogomolova",
    "LimitedItems": "Limited Items",
    "LockedItems": "Locked Items",
    "LowEnemyDensity": "Low Enemy Density",
    "MandatorySecondaryObjective": "Mandatory Secondary Objective",
    "MorePushers": "More Pushers",
    "MoreTraps2": "Extra Traps II",
    "NauseaTraps": "Nausea Traps",
    "NoIntel": "No Intel",
    "NoItems": "No Items in Trial",
    "NoPlaceToHide": "Limited Hidespots",
    "NoPlaceToHide2": "Limited Hidespots II",
    "NoPlayerUpgrades": "No Prescriptions",
    "NoRadio": "Limited Voice",
    "NoRunning": "No Running",
    "NoTechItems": "No Technical Items",
    "PadLockedDoors": "Padlocked Doors",
    "PermanentDamage": "Permanent Damage",
    "PermanentHallucinations": "Hallucinations?",
    "PrimeTime": "Prime Time",
    "PsychosisDamage": "Psychosis Damage",
    "Psychosis_Hard": "Extreme Psychosis",
    "Rigs_InfiniteCooldown": "Limited Rig",
    "RollingGates_CloseAfterPassage": "Gates Lockdown",
    "RollingGates_Unlockable": "Remote Control Gates",
    "SanitizationProcess": "Toxic Shock",
    "SoundTraps": "Extra Sound Traps",
    "StrongerEnemies2": "Stronger Enemies II",
    "TogetherWeAreStronger": "Stay Together",
    "TrappedDoors": "Extra Door Traps",
    "VoiceDisturbance": "Voice Disturbance",
}
