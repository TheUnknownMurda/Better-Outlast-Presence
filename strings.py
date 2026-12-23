"""Everything the tool words, per language.

Two readers are served here, each in their own language. The presence is read
by everyone on Discord and follows the game (`text`). The console is only read
by the player and follows Windows (`ui`). Any line missing from a language
falls back to English, and `text_overrides` in config.json wins over all of it
so a user can reword a single line of the presence.
"""

import config

STRINGS = {
    "en": {
        # --- presence ---
        "menu": "In the main menu",
        "connecting": "Connecting to the Sleep Room",
        "leaving": "Returning to the Sleep Room",
        "lobby": "In the Sleep Room",
        "matchmaking": "Looking for a trial",
        "loading": "Loading trial...",
        "waiting_players": "Waiting for players",
        "wagon": "Heading to the trial",
        "switching_sides": "Switching sides",
        "in_trial": "In a trial",
        "unknown_trial": "Unknown trial",
        "minigame": "Playing {game}",
        "game_chess": "Playing chess",
        "brand": "Murkoff Corporation",
        "game": "The Outlast Trials",
        "season": "Season {number}",
        "ping": "{region} ({ping} ms)",
        "difficulty_easy": "Introductory",
        "difficulty_normal": "Standard",
        "difficulty_hard": "Intensive",
        "difficulty_insane": "Psychosurgery",
        "round": "Round {number}",
        "streak": "{count} trials in a row",
        "imposter": "Playing as the Imposter",
        "result_completed": "Completed",
        "result_completed_in": "Completed in {time}",
        "result_failed": "Failed",
        "result_failed_after": "Failed after {time}",
        "result_over": "Match over",
        "grade": "Grade {grade}",
        "last_trial": "Last trial: {trial}",
        "page_splash": "At the title screen",
        "page_terminal": "At the Terminal",
        "page_customization": "In the customisation menu",
        "page_staff": "With the Murkoff staff",
        "page_director": "With the Director",
        "page_invasion": "Browsing Invasion",
        "page_rewards": "Claiming rewards",
        "page_news": "Reading the news",
        "page_tutorials": "In the tutorials",
        "page_season": "Watching the season trailer",
        "page_twitch": "Linking their Twitch account",
        # --- statistics ---
        "stat_trials": "Trials played",
        "stat_time": "Time in trials",
        "stat_longest": "Longest trial",
        "stat_session": "This session",
        "stat_total": "All time",
        "stat_favourite": "Most played map",
        "stat_favourite_trial": "Most played trial",
        "stat_outcomes": "Outcomes",
        "stat_grades": "Grades",
        "stat_none": "No trials recorded yet",
        "outcome_completed": "completed",
        "outcome_failed": "failed",
        "outcome_unfinished": "left early",
        "outcome_played": "versus",
        # --- console: the screen ---
        "ui_terminal": "OBSERVATION TERMINAL",
        "ui_feed": "LIVE CARD",
        "ui_file": "SUBJECT FILE",
        "ui_stats": "STATISTICS",
        "ui_pulse": "GAME LOG ACTIVITY",
        "ui_journal": "OBSERVATION LOG",
        "ui_no_signal": "NO SIGNAL",
        "ui_hidden": "FEED CUT",
        "ui_nothing": "Nothing is shown on Discord",
        "ui_waiting": "Start The Outlast Trials",
        "ui_hidden_note": "Press H to show your card again",
        "ui_elapsed": "{time} elapsed",
        "ui_party": "{count} of {most}",
        "ui_rate": "{count} lines/s",
        "ui_flat": "FLATLINE",
        "ui_standby": "STANDBY",
        "ui_battery": "BATTERY",
        "ui_mains": "MAINS",
        "site_menu": "Main menu",
        "site_lobby": "Sleep Room",
        "track_lobby": "SLEEP ROOM",
        "track_search": "SEARCH",
        "track_loading": "LOADING",
        "track_wagon": "SHUTTLE",
        "track_trial": "TRIAL",
        "track_results": "RESULTS",
        "field_subject": "SUBJECT",
        "field_site": "SITE",
        "field_therapy": "THERAPY",
        "field_program": "PROGRAM",
        "field_group": "GROUP",
        "field_variators": "VARIATORS",
        "field_server": "SERVER",
        "field_season": "SEASON",
        "field_last": "LAST TRIAL",
        "link_discord": "DISCORD",
        "link_game": "GAME",
        "link_on": "LINKED",
        "link_wait": "STANDBY",
        "link_missing": "NOT RUNNING",
        "link_refused": "REFUSED",
        "link_dry": "DRY RUN",
        "link_demo": "DEMO",
        "link_running": "RUNNING",
        "link_closed": "CLOSED",
        "key_hide": "hide the card",
        "key_show": "show the card",
        "key_stats": "statistics",
        "key_file": "subject file",
        "key_quit": "quit",
        "key_back": "to the background",
        # --- console: the messages ---
        "msg_log": "Reading {path}",
        "msg_waiting": "Waiting for The Outlast Trials to start",
        "msg_detected": "Game detected",
        "msg_starting": "Game running, waiting for its first screen",
        "msg_closed": "Game closed",
        "msg_unreadable": "Cannot read the game log ({error})",
        "msg_no_localappdata": "LOCALAPPDATA is not set: give the log's path as \"log_path\" in config.json",
        "msg_ended": "{trial}: {result}",
        "msg_left": "{trial}: left early",
        "msg_unknown_trial": "Trial {trial} has no name yet, showing its map instead",
        "msg_unknown_phase": "Unknown game phase {phase}: the card keeps its wording",
        "msg_unknown_table": "Table {game} has no wording yet, showing its own name",
        "msg_hold": "No news for {minutes} min, back to the Sleep Room",
        "msg_connected": "Connected to Discord",
        "msg_no_discord": "Discord is not running, trying again in {seconds} s",
        "msg_lost": "Lost the Discord connection, trying again in {seconds} s",
        "msg_refused": "Discord refused the connection: {error}",
        "msg_rejected": "Discord refused the card: {error}",
        "msg_cleared": "Card cleared",
        "msg_hidden": "Card hidden",
        "msg_shown": "Card shown again",
        "msg_dry_run": "Dry run: Discord will not be contacted",
        "msg_demo": "Demo: a made-up session, nothing is sent to Discord",
        "msg_would_send": "Would send {card}",
        "msg_played": "{count} trials so far, {time} in trials",
        "msg_reloaded": "config.json applied",
        "settings_unreadable": "config.json cannot be read ({error}), settings unchanged",
        "settings_unknown": "config.json: there is no setting called \"{name}\"",
        "settings_invalid": "config.json: {value} does not suit \"{name}\", default kept",
        "msg_took_over": "Took over from the copy running in the background",
        "msg_handed_back": "The background copy is watching again",
        "msg_busy": "Another copy is running and does not answer. Close it and try again.",
        "msg_already": "Already running in the background",
        "msg_not_running": "It was not running",
        "msg_stopped": "Stopped",
        "msg_error": "Unexpected error, carrying on",
        "msg_crashed": "Unexpected error, it cannot go on",
        "msg_press_enter": "Press Enter to close this window. ",
        "msg_startup_on": "It will start with Windows",
        "msg_startup_off": "It will no longer start with Windows",
        "msg_startup_failed": "The startup shortcut could not be created: {error}",
        # --- doctor ---
        "doc_title": "Checking that everything works",
        "doc_version": "Better Outlast Presence {version}, Python {python}",
        "doc_settings": "config.json is fine",
        "doc_no_settings": "No config.json, default settings in use",
        "doc_data": "Trial and language tables are consistent",
        "doc_discord": "Discord is running and accepts the card{user}",
        "doc_no_discord": "The Discord app is not running. Open it: Discord in a browser cannot show games.",
        "doc_refused": "Discord refuses the application: {error}",
        "doc_sharing": "In Discord, Settings > Activity Privacy must allow sharing your activity",
        "doc_log": "Game log found, last written {age} ago (season {season})",
        "doc_days": "{count} days",
        "doc_no_log": "No game log at {path}. Start the game once, then run this again.",
        "doc_empty_log": "The game log holds nothing this tool understands: the game may have changed",
        "doc_game_on": "The Outlast Trials is running",
        "doc_game_off": "The Outlast Trials is not running, which is fine: the card shows once it is",
        "doc_background_on": "A copy is running in the background",
        "doc_background_off": "No copy is running in the background",
        "doc_startup_on": "It starts with Windows",
        "doc_startup_off": "It does not start with Windows",
        "doc_good": "Everything is in order.",
        "doc_bad": "{count} thing(s) to look at, marked with a cross above.",
        "unknown": "unknown",
        # --- uninstalling ---
        "un_intro": "This removes Better Outlast Presence from this computer. The game is not touched.",
        "un_go": "Uninstall it?",
        "un_data": "Also delete your settings and your play statistics?",
        "un_keys": "[Y] yes  [N] no ",
        "un_yes": "yes",
        "un_no": "no",
        "un_done": "Better Outlast Presence is uninstalled",
        "un_kept": "Your settings and statistics are still in {path}",
        "un_left": "Could not be deleted: {path}",
        "un_not_installed": "This is not an installed copy: there is nothing to uninstall.",
        "un_close": "Press any key to close this window.",
    },
    "fr": {
        # --- presence ---
        "menu": "Dans le menu principal",
        "connecting": "Rejoint la Salle de Repos",
        "leaving": "Retourne à la Salle de Repos",
        "lobby": "Dans la Salle de Repos",
        "matchmaking": "Recherche d'une épreuve",
        "loading": "Chargement de l'épreuve...",
        "waiting_players": "En attente des joueurs",
        "wagon": "En route vers l'épreuve",
        "switching_sides": "Changement de camp",
        "in_trial": "En épreuve",
        "unknown_trial": "Épreuve inconnue",
        "minigame": "Joue à {game}",
        "game_chess": "Joue aux échecs",
        "brand": "Murkoff Corporation",
        "game": "The Outlast Trials",
        "season": "Saison {number}",
        "ping": "{region} ({ping} ms)",
        "difficulty_easy": "Introduction",
        "difficulty_normal": "Standard",
        "difficulty_hard": "Intensif",
        "difficulty_insane": "Psychochirurgie",
        "round": "Manche {number}",
        "streak": "{count} épreuves d'affilée",
        "imposter": "Joue l'Imposteur",
        "result_completed": "Réussie",
        "result_completed_in": "Réussie en {time}",
        "result_failed": "Échouée",
        "result_failed_after": "Échouée après {time}",
        "result_over": "Partie terminée",
        "grade": "Note {grade}",
        "last_trial": "Dernière épreuve : {trial}",
        "page_splash": "Sur l'écran titre",
        "page_terminal": "Au Terminal",
        "page_customization": "Dans le menu de personnalisation",
        "page_staff": "Avec le personnel Murkoff",
        "page_director": "Avec le Directeur",
        "page_invasion": "Consulte Invasion",
        "page_rewards": "Récupère ses récompenses",
        "page_news": "Lit les actualités",
        "page_tutorials": "Dans les tutoriels",
        "page_season": "Regarde la bande-annonce",
        "page_twitch": "Lie son compte Twitch",
        # --- statistics ---
        "stat_trials": "Épreuves jouées",
        "stat_time": "Temps en épreuve",
        "stat_longest": "Plus longue épreuve",
        "stat_session": "Cette session",
        "stat_total": "Depuis toujours",
        "stat_favourite": "Carte la plus jouée",
        "stat_favourite_trial": "Épreuve la plus jouée",
        "stat_outcomes": "Résultats",
        "stat_grades": "Notes",
        "stat_none": "Aucune épreuve enregistrée",
        "outcome_completed": "réussie(s)",
        "outcome_failed": "échouée(s)",
        "outcome_unfinished": "abandonnée(s)",
        "outcome_played": "en versus",
        # --- console: the screen ---
        "ui_terminal": "TERMINAL D'OBSERVATION",
        "ui_feed": "CARTE EN DIRECT",
        "ui_file": "DOSSIER DU SUJET",
        "ui_stats": "STATISTIQUES",
        "ui_pulse": "ACTIVITÉ DU JOURNAL DU JEU",
        "ui_journal": "JOURNAL D'OBSERVATION",
        "ui_no_signal": "AUCUN SIGNAL",
        "ui_hidden": "IMAGE COUPÉE",
        "ui_nothing": "Rien n'est affiché sur Discord",
        "ui_waiting": "Lance The Outlast Trials",
        "ui_hidden_note": "Appuie sur H pour réafficher ta carte",
        "ui_elapsed": "{time} écoulées",
        "ui_party": "{count} sur {most}",
        "ui_rate": "{count} lignes/s",
        "ui_flat": "TRACÉ PLAT",
        "ui_standby": "EN VEILLE",
        "ui_battery": "BATTERIE",
        "ui_mains": "SECTEUR",
        "site_menu": "Menu principal",
        "site_lobby": "Salle de Repos",
        "track_lobby": "SALLE DE REPOS",
        "track_search": "RECHERCHE",
        "track_loading": "CHARGEMENT",
        "track_wagon": "NAVETTE",
        "track_trial": "ÉPREUVE",
        "track_results": "RÉSULTATS",
        "field_subject": "SUJET",
        "field_site": "LIEU",
        "field_therapy": "THÉRAPIE",
        "field_program": "PROGRAMME",
        "field_group": "GROUPE",
        "field_variators": "VARIATEURS",
        "field_server": "SERVEUR",
        "field_season": "SAISON",
        "field_last": "DERNIÈRE",
        "link_discord": "DISCORD",
        "link_game": "JEU",
        "link_on": "RELIÉ",
        "link_wait": "EN VEILLE",
        "link_missing": "FERMÉ",
        "link_refused": "REFUSÉ",
        "link_dry": "À BLANC",
        "link_demo": "DÉMO",
        "link_running": "EN COURS",
        "link_closed": "FERMÉ",
        "key_hide": "cacher la carte",
        "key_show": "montrer la carte",
        "key_stats": "statistiques",
        "key_file": "dossier",
        "key_quit": "quitter",
        "key_back": "en arrière-plan",
        # --- console: the messages ---
        "msg_log": "Lecture de {path}",
        "msg_waiting": "En attente de The Outlast Trials",
        "msg_detected": "Jeu détecté",
        "msg_starting": "Le jeu démarre, en attente de son premier écran",
        "msg_closed": "Jeu fermé",
        "msg_unreadable": "Impossible de lire le journal du jeu ({error})",
        "msg_no_localappdata": "LOCALAPPDATA n'est pas défini : indique le chemin du journal dans \"log_path\" (config.json)",
        "msg_ended": "{trial} : {result}",
        "msg_left": "{trial} : quittée avant la fin",
        "msg_unknown_trial": "L'épreuve {trial} n'a pas encore de nom, sa carte est affichée à la place",
        "msg_unknown_phase": "Phase de jeu inconnue ({phase}) : la carte garde son texte",
        "msg_unknown_table": "La table {game} n'a pas encore de texte, son propre nom est affiché",
        "msg_hold": "Aucune nouvelle depuis {minutes} min, retour à la Salle de Repos",
        "msg_connected": "Connecté à Discord",
        "msg_no_discord": "Discord n'est pas ouvert, nouvel essai dans {seconds} s",
        "msg_lost": "Connexion à Discord perdue, nouvel essai dans {seconds} s",
        "msg_refused": "Discord refuse la connexion : {error}",
        "msg_rejected": "Discord refuse la carte : {error}",
        "msg_cleared": "Carte effacée",
        "msg_hidden": "Carte cachée",
        "msg_shown": "Carte de nouveau visible",
        "msg_dry_run": "Essai à blanc : Discord n'est pas contacté",
        "msg_demo": "Démo : une session inventée, rien n'est envoyé à Discord",
        "msg_would_send": "Serait envoyé : {card}",
        "msg_played": "{count} épreuves jusqu'ici, {time} en épreuve",
        "msg_reloaded": "config.json appliqué",
        "settings_unreadable": "config.json est illisible ({error}), réglages inchangés",
        "settings_unknown": "config.json : aucun réglage ne s'appelle \"{name}\"",
        "settings_invalid": "config.json : {value} ne convient pas à \"{name}\", valeur par défaut gardée",
        "msg_took_over": "Relais pris à la copie qui tournait en arrière-plan",
        "msg_handed_back": "La copie en arrière-plan reprend la surveillance",
        "msg_busy": "Une autre copie tourne et ne répond pas. Ferme-la puis réessaie.",
        "msg_already": "Il tourne déjà en arrière-plan",
        "msg_not_running": "Il ne tournait pas",
        "msg_stopped": "Arrêté",
        "msg_error": "Erreur inattendue, on continue",
        "msg_crashed": "Erreur inattendue, impossible de continuer",
        "msg_press_enter": "Appuie sur Entrée pour fermer cette fenêtre. ",
        "msg_startup_on": "Il démarrera avec Windows",
        "msg_startup_off": "Il ne démarrera plus avec Windows",
        "msg_startup_failed": "Le raccourci de démarrage n'a pas pu être créé : {error}",
        # --- doctor ---
        "doc_title": "Vérification du bon fonctionnement",
        "doc_version": "Better Outlast Presence {version}, Python {python}",
        "doc_settings": "config.json est correct",
        "doc_no_settings": "Pas de config.json, réglages par défaut utilisés",
        "doc_data": "Les tables d'épreuves et de langues sont cohérentes",
        "doc_discord": "Discord est ouvert et accepte la carte{user}",
        "doc_no_discord": "L'application Discord n'est pas ouverte. Ouvre-la : Discord dans un navigateur ne peut pas afficher de jeu.",
        "doc_refused": "Discord refuse l'application : {error}",
        "doc_sharing": "Dans Discord, Paramètres > Confidentialité des activités doit autoriser le partage de ton activité",
        "doc_log": "Journal du jeu trouvé, écrit il y a {age} (saison {season})",
        "doc_days": "{count} jours",
        "doc_no_log": "Pas de journal du jeu dans {path}. Lance le jeu une fois, puis recommence.",
        "doc_empty_log": "Le journal du jeu ne contient rien de connu : le jeu a peut-être changé",
        "doc_game_on": "The Outlast Trials est lancé",
        "doc_game_off": "The Outlast Trials n'est pas lancé, c'est normal : la carte apparaît quand il l'est",
        "doc_background_on": "Une copie tourne en arrière-plan",
        "doc_background_off": "Aucune copie ne tourne en arrière-plan",
        "doc_startup_on": "Il démarre avec Windows",
        "doc_startup_off": "Il ne démarre pas avec Windows",
        "doc_good": "Tout est en ordre.",
        "doc_bad": "{count} point(s) à regarder, marqués d'une croix plus haut.",
        "unknown": "inconnue",
        # --- uninstalling ---
        "un_intro": "Better Outlast Presence va être retiré de cet ordinateur. Le jeu n'est pas touché.",
        "un_go": "Le désinstaller ?",
        "un_data": "Supprimer aussi tes réglages et tes statistiques de jeu ?",
        "un_keys": "[O] oui  [N] non ",
        "un_yes": "oui",
        "un_no": "non",
        "un_done": "Better Outlast Presence est désinstallé",
        "un_kept": "Tes réglages et tes statistiques sont toujours dans {path}",
        "un_left": "Impossible à supprimer : {path}",
        "un_not_installed": "Ce n'est pas une copie installée : il n'y a rien à désinstaller.",
        "un_close": "Appuie sur une touche pour fermer cette fenêtre.",
    },
}

FALLBACK = "en"

# The game writes its audio language in full; map it back to a code.
AUDIO_LANGUAGES = {
    "english": "en",
    "francais": "fr",
    "français": "fr",
    "french": "fr",
}

_active = FALLBACK
_console = FALLBACK


def available():
    return sorted(STRINGS)


def _code(name):
    """The table for a language however it is written, or None."""
    name = (name or "").strip().lower()
    name = AUDIO_LANGUAGES.get(name, name).split("-")[0]     # "en-US" -> "en"
    return name if name in STRINGS else None


def set_language(name):
    """Select the presence language. Unknown ones keep the current one."""
    global _active
    _active = _code(name) or _active
    return _active


def set_console_language(name):
    """Select the console language. Unknown ones mean English."""
    global _console
    _console = _code(name) or FALLBACK
    return _console


def language():
    return _active


def has(key):
    return key in STRINGS[FALLBACK] or key in config.TEXT_OVERRIDES


def _lookup(code, key, fields):
    value = STRINGS[code].get(key)
    if value is None:
        value = STRINGS[FALLBACK].get(key, key)
    return value.format(**fields) if fields else value


def text(key, **fields):
    """A line of the presence, honouring the user's own wording."""
    override = config.TEXT_OVERRIDES.get(key)
    if override is not None:
        try:
            return override.format(**fields) if fields else override
        except (KeyError, IndexError, ValueError):
            pass                # a stray brace must not take the presence down
    return _lookup(_active, key, fields)


def ui(key, **fields):
    """A line of the console, the statistics or the doctor."""
    return _lookup(_console, key, fields)
