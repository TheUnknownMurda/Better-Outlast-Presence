"""Runs the tool for real, against a made-up game log and a stand-in Discord.

Run with `python -m unittest`. Every shared name, file and pipe is the test's
own: neither the user's Discord, statistics or settings, nor a copy of the
tool that is running, are touched.
"""

import ctypes
import ctypes.wintypes as wt
import json
import logging
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import uuid
import winreg
from unittest import mock

os.environ["BETTER_OUTLAST_INSTANCE"] = "BetterOutlastTest-" + uuid.uuid4().hex

import config                                       # noqa: E402
import console                                      # noqa: E402
import demo                                         # noqa: E402
import game_constants                               # noqa: E402
import main                                         # noqa: E402
import presence                                     # noqa: E402
import strings                                      # noqa: E402
import system                                       # noqa: E402
import tray                                         # noqa: E402
from fake_discord import FakeDiscord                # noqa: E402
from GameInfo import GameInfo                       # noqa: E402
from stats import Stats                             # noqa: E402
from test_presence import (HIDING, LOBBY_WORLD, PROFILE, SESSION_LOG, STARTED,   # noqa: E402
                           TRIAL_WORLD, Quiet, feed, line, phase, replay, score,
                           stage_info, world)

HERE = os.path.dirname(os.path.abspath(__file__))
CLOSED = "[2026.08.26-05.00.00:000][  0]Log file closed, 08/26/26 05:00:00\n"


def eventually(condition, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.01)
    return bool(condition())


class Folder(Quiet):
    """A folder of its own, and a fast clock."""

    def setUp(self):
        super().setUp()
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = temporary.name
        config.LOG_PATH = self.path("OPP.log")
        config.STATS_FILE = self.path("stats.json")
        config.SETTINGS_FILE = self.path("config.json")
        config.UNKNOWN_TRIALS_FILE = self.path("unknown_trials.txt")
        config.JOURNAL_FILE = self.path("presence.log")
        config.LOG_POLL_INTERVAL = config.LOG_POLL_MAX_INTERVAL = 0.02
        config.CLIENT_POLL_INTERVAL = 0.05
        config.RPC_MIN_INTERVAL = 0.01
        config.RECONNECT_DELAY = 0.1

    def path(self, name):
        return os.path.join(self.folder, name)

    def write(self, *lines, name="OPP.log"):
        with open(self.path(name), "a", encoding="utf-8", newline="") as f:
            f.writelines(lines)


class Reading(Folder):
    def test_only_whole_lines_until_nothing_more_comes(self):
        self.write("one\r\ntw")
        with main.LogReader(config.LOG_PATH) as reader:
            self.assertEqual(reader.lines(), ["one\r"])
            self.write("o\nthree")
            self.assertEqual(reader.lines(), ["two"])
            self.assertEqual(reader.lines(), ["three"])     # the game paused in the middle of it
            self.assertEqual(reader.lines(), [])

    def test_a_path_is_shown_without_the_name_of_the_user(self):
        folders = {"LOCALAPPDATA": "C:\\Users\\Miles\\AppData\\Local", "USERPROFILE": "C:\\Users\\Miles"}
        with mock.patch.dict(os.environ, folders):
            for path, shown in (("c:\\users\\miles\\AppData\\Local\\OPP\\OPP.log", "%LOCALAPPDATA%\\OPP\\OPP.log"),
                                ("C:\\Users\\Miles\\OPP.log", "%USERPROFILE%\\OPP.log"),
                                ("C:\\Users\\MilesUpshur\\OPP.log", "C:\\Users\\MilesUpshur\\OPP.log"),
                                ("D:\\OPP.log", "D:\\OPP.log")):
                self.assertEqual(system.short_path(path), shown)

    def test_the_game_can_set_its_log_aside_while_it_is_read(self):
        self.write("one\n")
        with main.LogReader(config.LOG_PATH) as reader:
            self.assertFalse(reader.replaced())
            os.rename(config.LOG_PATH, self.path("OPP-backup.log"))
            self.assertTrue(reader.replaced())
            self.write("a new and longer session\n")
            self.assertTrue(reader.replaced())

    def test_an_emptied_log_is_noticed(self):
        self.write("one\ntwo\n")
        with main.LogReader(config.LOG_PATH) as reader:
            reader.lines()
            with open(config.LOG_PATH, "w"):
                pass
            self.assertTrue(reader.replaced())

    def test_the_last_line_tells_a_finished_session(self):
        self.assertIsNone(main.is_closed(config.LOG_PATH))
        self.write(*SESSION_LOG)
        self.assertFalse(main.is_closed(config.LOG_PATH))
        self.write(CLOSED)
        self.assertTrue(main.is_closed(config.LOG_PATH))

    def test_the_log_clock_is_mapped_onto_real_time(self):
        self.write(*SESSION_LOG)
        os.utime(config.LOG_PATH, (5000.0, 5000.0))
        with main.LogReader(config.LOG_PATH) as reader:
            stamp = main.parse_log_time(SESSION_LOG[-1])
            self.assertAlmostEqual(reader.clock_offset() + stamp, 5000.0, places=3)
            self.assertEqual(len(list(reader.history())), len(SESSION_LOG))


class Running(Folder):
    """The whole loop, in a thread of the test."""

    def setUp(self):
        super().setUp()
        self.process = False
        window, asked = presence.BURST_WINDOW, system.running
        presence.BURST_WINDOW = 0.05
        system.running = lambda: self.process

        def restore():
            presence.BURST_WINDOW, system.running = window, asked
        self.addCleanup(restore)
        self.discord = FakeDiscord()
        self.addCleanup(self.discord.stop)

    def start(self, *arguments):
        self.instance = system.Instance()
        self.client = presence.PresenceClient(presence.Pipe(self.discord.prefix))
        self.stats = Stats()
        self.scene = console.Scene(self.stats)
        self.app = main.App(self.instance, self.client, self.stats, self.scene,
                            main.parse_args(["--log-path", config.LOG_PATH, *arguments]))
        self.thread = threading.Thread(target=self.app.run, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)

    def stop(self):
        self.instance.stop()
        self.thread.join(5)
        self.assertFalse(self.thread.is_alive())
        self.client.close()

    def shows(self, **expected):
        def matches():
            card = self.discord.last if self.discord.linked.is_set() else None
            return card and all(card.get(key) == value for key, value in expected.items())
        self.assertTrue(eventually(matches), "%r, wanted %r" % (self.discord.last, expected))
        return self.discord.last

    def test_a_session_from_launch_to_exit(self):
        self.start()
        time.sleep(0.1)
        self.assertEqual(self.discord.connections, 0)       # nothing to show, nobody bothered
        self.process = True
        self.write(*SESSION_LOG[:17])
        self.shows(details="In the Sleep Room", state="US East (31 ms)")
        self.write(*SESSION_LOG[17:33])
        card = self.shows(details="Kill the Snitch", state="Police Station - Standard")
        self.assertEqual(card["party"]["size"], [3, 4])
        self.assertEqual(card["assets"]["large_image"], "ps_trial")
        self.assertLess(abs(card["timestamps"]["start"] - time.time()), 5)
        self.assertEqual(card["buttons"], config.BUTTONS)
        self.assertEqual(self.scene.view["site"], "Police Station")
        self.write(*[line("45.00:%03d" % i, 0, text) for i, text in enumerate(
            score(PROFILE, "APlus (1.0)") + [phase("StageSuccess", "StageEnding")])])
        self.shows(state="Completed in 13:52 - Grade A+")
        self.write(CLOSED)
        self.assertTrue(self.discord.left.wait(3))
        self.assertTrue(eventually(lambda: self.scene.view is None and not self.scene.game))
        self.assertEqual(Stats().total["outcomes"], {"completed": 1})
        # The next launch sets the log aside and starts a new one.
        os.rename(config.LOG_PATH, self.path("OPP-backup.log"))
        self.write(*SESSION_LOG[:1])
        self.shows(details="In the main menu")

    def test_started_in_the_middle_of_a_trial(self):
        self.process = True
        self.write(*SESSION_LOG[:33])
        self.write(line("41.07:074", 0, "LogTemp: ten minutes later"))
        self.start()
        card = self.shows(details="Kill the Snitch")
        self.assertAlmostEqual(time.time() - card["timestamps"]["start"], 600, delta=5)
        self.assertEqual(len(self.discord.cards), 1)        # the past is not played back

    def test_trials_finished_before_the_start_are_counted_once(self):
        self.process = True
        self.write(*SESSION_LOG)
        self.start()
        self.shows(details="In the main menu")
        self.assertEqual(self.stats.total["trials"], 1)
        self.stop()
        self.start()
        self.assertTrue(eventually(lambda: self.scene.view))
        self.assertEqual(self.stats.total["trials"], 1)

    def test_a_trial_during_which_the_tool_restarts_is_counted_once(self):
        self.process = True
        self.write(*SESSION_LOG[:33])
        self.start()
        self.shows(details="Kill the Snitch")
        self.stop()                                         # an update, or a window taking over
        self.assertEqual(self.stats.total["trials"], 0)
        self.start()
        self.shows(details="Kill the Snitch")
        self.write(line("45.00:000", 0, phase("StageSuccess", "StageEnding")))
        self.shows(state="Completed in 13:52")
        self.assertTrue(eventually(lambda: self.stats.total["trials"]))
        self.assertEqual(self.stats.total["outcomes"], {"completed": 1})

    def test_a_crash_takes_the_card_down(self):
        self.process = True
        self.write(*SESSION_LOG[:33], line("41.07:074", 0, "LogTemp: ten minutes later"))
        self.start()
        self.shows(details="Kill the Snitch")
        self.process = False                                # and no goodbye in the log
        self.assertTrue(self.discord.left.wait(3))
        self.assertTrue(eventually(lambda: not self.scene.game))
        self.assertEqual(self.stats.total["outcomes"], {"unfinished": 1})
        time.sleep(0.2)
        self.assertEqual(self.discord.connections, 1)       # it does not come back

    def test_a_log_left_by_an_old_crash_is_not_a_game(self):
        self.write(*SESSION_LOG[:33])
        os.utime(config.LOG_PATH, (time.time() - 3600,) * 2)
        self.start()
        time.sleep(0.3)
        self.assertEqual(self.discord.connections, 0)

    def test_a_game_by_another_name_is_followed_through_its_log(self):
        self.write(*SESSION_LOG[:17])                       # no known process, a fresh log
        self.start()
        self.shows(details="In the Sleep Room")

    def test_a_line_that_breaks_the_parser_is_skipped(self):
        self.process = True
        self.write(*SESSION_LOG[:17])
        self.start()
        self.shows(details="In the Sleep Room")
        broken = GameInfo._HANDLERS["menu_push"]
        GameInfo._HANDLERS["menu_push"] = lambda *_: 1 / 0
        self.addCleanup(GameInfo._HANDLERS.__setitem__, "menu_push", broken)
        self.write(*SESSION_LOG[17:33])
        self.shows(details="Kill the Snitch")

    def test_settings_apply_while_running(self):
        self.process = True
        self.write(*SESSION_LOG[:33])
        self.start()
        self.shows(state="Police Station - Standard")
        with open(config.SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump({"language": "fr", "show_party_size": False, "log_poll_interval": 0.02}, f)
        card = self.shows(details="Kill the Snitch", state="Police Station - Standard")
        self.assertTrue(eventually(lambda: "party" not in (self.discord.last or {"party": 1})))
        self.write(line("50.00:000", 0, "LogLoad: LoadMap: /Game/Maps/Global/MainMenu"))
        self.shows(details="Dans le menu principal")
        self.assertIn("party", card)

    def test_discord_can_come_late_leave_and_come_back(self):
        self.process = True
        self.write(*SESSION_LOG[:17])
        self.discord.stop()
        self.start()
        self.assertTrue(eventually(lambda: self.client.status == presence.MISSING))
        self.discord = FakeDiscord(prefix=self.discord.prefix)
        self.addCleanup(self.discord.stop)
        self.shows(details="In the Sleep Room")
        self.discord.kick()
        self.assertTrue(eventually(lambda: self.discord.connections == 2))
        self.shows(details="In the Sleep Room")

    def test_the_demo_goes_through_every_phase(self):
        self.start()
        self.stop()
        seen = []
        self.app.pause = lambda seconds: seen.append(
            self.scene.view and self.scene.view["phase"]) or len(seen) > 400
        self.app.instance = system.Instance()
        self.app.instance.stopping = lambda: len(seen) > 200
        self.client = self.app.client = presence.PresenceClient(presence.DryPipe("demo"))
        demo.play(self.app)
        self.assertLessEqual({"Menu", "Connecting", "Lobby", "Matchmaking", "Loading trial",
                              "Trial intro", "In trial", "Results", None}, set(seen))
        self.assertEqual(self.discord.connections, 0)
        self.assertFalse(os.path.exists(config.UNKNOWN_TRIALS_FILE))


class Linked(Quiet):
    """What reaches Discord, and when."""

    def setUp(self):
        super().setUp()
        config.RPC_MIN_INTERVAL, config.RECONNECT_DELAY = 0.01, 0.1

    def link(self, **behaviour):
        discord = FakeDiscord(**behaviour)
        client = presence.PresenceClient(presence.Pipe(discord.prefix))
        self.addCleanup(discord.stop)
        self.addCleanup(client.close)
        return discord, client

    def test_the_shape_discord_wants(self):
        activity = presence.to_activity({
            "details": "  Kill the Snitch ", "state": None, "large_image": "ps_trial",
            "large_text": "x" * 200, "small_text": "-", "start": 12, "party_id": "otp-trial",
            "party_size": [3, 4], "buttons": None, "status_display_type": 2})
        self.assertEqual(activity, {
            "type": 0, "details": "Kill the Snitch", "status_display_type": 2,
            "timestamps": {"start": 12}, "party": {"id": "otp-trial", "size": [3, 4]},
            "assets": {"large_image": "ps_trial", "large_text": "x" * 128}})

    def test_the_same_card_is_sent_once(self):
        discord, client = self.link()
        for _ in range(3):
            client.set({"details": "abc"})
            self.assertTrue(discord.wait_for(1))
        time.sleep(0.1)
        self.assertEqual(len(discord.cards), 1)
        self.assertEqual(discord.app_id, config.APP_ID)

    def test_a_burst_ends_on_the_last_card(self):
        window, presence.BURST_WINDOW = presence.BURST_WINDOW, 1.0
        self.addCleanup(setattr, presence, "BURST_WINDOW", window)
        discord, client = self.link()
        for number in range(30):
            client.set({"details": "card %d" % number})
            time.sleep(0.02)
        self.assertLessEqual(len(discord.cards), presence.BURST)
        self.assertTrue(eventually(lambda: discord.last["details"] == "card 29", 3))
        self.assertGreaterEqual(discord.cards[presence.BURST][0] - discord.cards[0][0], 0.95)

    def test_hiding_takes_the_card_down_and_remembers_it(self):
        discord, client = self.link()
        client.set({"details": "first"})
        self.assertTrue(discord.wait_for(1))
        client.hidden = True
        self.assertTrue(discord.left.wait(2))
        client.set({"details": "second"})
        time.sleep(0.1)
        self.assertEqual(len(discord.cards), 1)
        client.hidden = False
        self.assertTrue(discord.wait_for(2))
        self.assertEqual(discord.last["details"], "second")

    def test_a_refused_application_and_a_refused_card(self):
        discord, client = self.link(refuse=True)
        client.set({"details": "abc"})
        self.assertTrue(eventually(lambda: client.status == presence.REFUSED))
        discord, client = self.link(reject=True)
        client.set({"details": "abc"})
        self.assertTrue(discord.wait_for(1))
        time.sleep(0.2)
        self.assertEqual((len(discord.cards), client.status), (1, presence.LINKED))
        client.set({"details": "another"})
        self.assertTrue(discord.wait_for(2))

    def test_pings_are_answered(self):
        discord, client = self.link()
        client.set({"details": "abc"})
        self.assertTrue(discord.wait_for(1))
        discord.ping()
        self.assertTrue(eventually(lambda: discord.pongs == 1))

    def test_the_doctor_only_says_hello(self):
        discord = FakeDiscord()
        self.addCleanup(discord.stop)
        self.assertEqual(presence.probe("1", discord.prefix), "Tester")
        self.assertEqual(discord.cards, [])
        with self.assertRaises(presence.NotRunning):
            presence.probe("1", r"\\.\pipe\better-outlast-nobody-")


class HandingBack(Folder):
    """What becomes of the background copy when the window closes."""

    def run_until(self, stop, *arguments):
        """Run the tool in a window that `stop` closes. Returns what it left running."""
        started, instances = [], []

        class Watched(system.Instance):
            def __init__(self):
                super().__init__()
                instances.append(self)

        discord = FakeDiscord()
        self.addCleanup(discord.stop)
        for module, name, value in ((system, "start_background", lambda *a: started.append(a) or True),
                                    (system, "Instance", Watched), (system, "running", lambda: False),
                                    (presence, "PIPES", discord.prefix),
                                    (tray, "_notify", lambda *_: False),        # no icon for real
                                    (system, "starts_with_windows", lambda: self.startup)):
            self.addCleanup(setattr, module, name, getattr(module, name))
            setattr(module, name, value)
        thread = threading.Thread(target=main.main, args=(["--plain", "--log-path", config.LOG_PATH,
                                                           *arguments],))
        thread.start()
        self.assertTrue(eventually(lambda: instances and instances[0]._flags is not None
                                   and system.is_running()))
        time.sleep(0.2)
        stop(instances[0])
        thread.join(5)
        self.assertFalse(thread.is_alive() or system.is_running())
        return started

    def test_it_goes_on_in_the_background_only_if_it_starts_with_windows(self):
        self.startup = True
        self.assertEqual(self.run_until(lambda copy: copy.stop()), [()])
        self.assertEqual(self.run_until(lambda copy: copy.stop(), "--hidden"), [("--hidden",)])
        self.assertEqual(self.run_until(lambda copy: copy.stop(by_user=False)), [])
        self.assertEqual(self.run_until(lambda copy: system.request_stop()), [])
        self.startup = False
        self.assertEqual(self.run_until(lambda copy: copy.stop()), [])
        self.assertTrue(os.path.exists(self.path("config.json")))       # left there to be filled in


class Icon(Folder):
    """The icon next to the clock. The taskbar, the menu's screen and the console are stand-ins."""

    def setUp(self):
        super().setUp()
        self.taskbar = True         # whether there is one to hear us
        self.tip = None             # what the icon says, while it is there
        self.menu, self.pick = None, None       # the last one shown; the words to choose in the next
        self.done, self.startup = [], False
        for module, name, stand_in in (
                (tray, "LOOK", 0.02), (tray, "_notify", self.notify), (tray, "_choose", self.choose),
                (system, "running", lambda: False),
                (system, "open_console", lambda: self.done.append("console")),
                (system, "show_console", lambda: self.done.append("shown")),
                (system, "open_notepad", self.done.append),
                (system, "starts_with_windows", lambda: self.startup),
                (system, "start_with_windows", lambda wanted: setattr(self, "startup", wanted))):
            patch = mock.patch.object(module, name, stand_in)
            patch.start()
            self.addCleanup(patch.stop)
        self.scene = console.Scene()

    def notify(self, order, data):
        """As strict as the real taskbar."""
        there = self.tip is not None
        if not self.taskbar or there != (order != tray._ADD):
            return False
        self.assertEqual((data.cbSize, data.uVersion, bool(data.hIcon)), (ctypes.sizeof(data), 4, True))
        if order != tray._SET_VERSION:
            self.tip = None if order == tray._DELETE else data.szTip
        return True

    def choose(self, window, menu, x, y):
        self.menu, chosen = [], 0
        u32 = ctypes.WinDLL("user32")
        default = u32.GetMenuDefaultItem(wt.HMENU(menu), False, 0)
        for position in range(u32.GetMenuItemCount(wt.HMENU(menu))):
            words = ctypes.create_unicode_buffer(200)
            u32.GetMenuStringW(wt.HMENU(menu), position, words, 200, 0x400)
            state = u32.GetMenuState(wt.HMENU(menu), position, 0x400)
            number = u32.GetMenuItemID(wt.HMENU(menu), position)
            if words.value and words.value == self.pick:
                chosen, self.pick = number, None
            self.menu.append("---" if state & tray._LINE else "%s%s%s" % (
                "√" if state & tray._TICKED else "", words.value,
                "*" if number == default else " (greyed)" if state & tray._GREYED else ""))
        self.at = x, y
        return chosen

    def show(self):
        icon = tray.Tray(self.scene, lambda: setattr(self.scene, "hidden", not self.scene.hidden),
                         lambda: self.done.append("stop"))
        icon.start()
        self.addCleanup(icon.close)
        self.assertTrue(icon._ready.wait(5))
        return icon

    @staticmethod
    def send(icon, message, wparam=0, lparam=0):
        """Once this returns, the icon has dealt with it."""
        ctypes.WinDLL("user32").SendMessageW(wt.HWND(icon._window), message, wt.WPARAM(wparam),
                                             wt.LPARAM(lparam))

    def right_click(self, icon, pick=None, x=1800, y=1040):
        self.pick = pick
        self.send(icon, tray._WM_ICON, (y & 0xFFFF) << 16 | x & 0xFFFF, 1 << 16 | tray._WM_CONTEXTMENU)
        self.assertIsNone(self.pick, "not in the menu: %s" % self.menu)
        self.assertEqual(self.at, (x, y))
        return self.menu

    def test_it_says_what_the_card_shows(self):
        self.assertEqual(tray.headline(self.scene), "Waiting for The Outlast Trials to start")
        self.scene.game = True
        self.assertEqual(tray.headline(self.scene), "Game running, waiting for its first screen")
        self.scene.look(replay(SESSION_LOG[:33])[0])
        self.assertEqual(tray.headline(self.scene), "Kill the Snitch | Police Station - Standard")
        self.scene.link = presence.MISSING
        self.assertEqual(tray.headline(self.scene), "Discord is not running")
        self.scene.link = presence.REFUSED
        self.assertEqual(tray.headline(self.scene), "Discord refuses the connection")
        self.scene.hidden = True
        self.assertEqual(tray.headline(self.scene), "Card hidden")

    def test_it_is_there_for_as_long_as_the_tool_runs(self):
        icon = self.show()
        self.assertEqual(self.tip, "Better Outlast Presence\nWaiting for The Outlast Trials to start")
        self.scene.look(replay(SESSION_LOG[:17])[0])
        self.assertTrue(eventually(lambda: self.tip == "Better Outlast Presence\n"
                                                       "In the Sleep Room | US East (31 ms)"))
        icon.close()
        self.assertIsNone(self.tip)
        self.assertFalse(icon._thread.is_alive())

    def test_it_waits_for_the_taskbar_and_comes_back_with_a_new_one(self):
        self.taskbar = False                # Windows is still starting
        icon = self.show()
        self.assertIsNone(self.tip)
        self.taskbar = True
        self.assertTrue(eventually(lambda: self.tip))
        self.tip = None                     # Explorer crashed, and its icons with it
        self.send(icon, ctypes.WinDLL("user32").RegisterWindowMessageW("TaskbarCreated"))
        self.assertTrue(self.tip)
        self.assertTrue(icon._there)

    def test_a_tooltip_is_never_too_long(self):
        config.TEXT_OVERRIDES = {"lobby": "\U0001f480" * 100}
        self.scene.look(replay(SESSION_LOG[:17])[0])
        self.show()
        self.assertEqual(self.tip, "Better Outlast Presence\n" + "\U0001f480" * 51)

    def test_a_click_opens_the_console_once(self):
        icon = self.show()
        for event in (tray._SELECTED, tray._SELECTED, tray._KEY_SELECTED):
            self.send(icon, tray._WM_ICON, 0, 1 << 16 | event)
        self.assertEqual(self.done, ["console"])
        icon._opening_until = 0
        self.right_click(icon, "Open the console")
        self.assertEqual(self.done, ["console"] * 2)

    def test_the_menu(self):
        icon = self.show()
        self.assertEqual(self.right_click(icon, x=-300, y=12),
                         ["Waiting for The Outlast Trials to start (greyed)", "---", "Open the console*",
                          "Hide the card", "---", "Start with Windows", "Settings", "---", "Quit"])
        self.right_click(icon, "Hide the card")
        self.assertIn("Card hidden", self.tip)              # at once, not at the next look
        self.assertEqual(self.right_click(icon, "Show the card")[0], "Card hidden (greyed)")
        self.assertNotIn("Card hidden", self.tip)
        self.right_click(icon, "Start with Windows")
        self.assertTrue(eventually(lambda: self.startup))
        self.right_click(icon, "Settings")
        self.assertEqual(self.done, [config.SETTINGS_FILE])
        self.assertTrue(os.path.exists(config.SETTINGS_FILE))
        strings.set_console_language("fr")
        self.assertEqual(self.right_click(icon),
                         ["En attente de The Outlast Trials (greyed)", "---", "Ouvrir la console*",
                          "Cacher la carte", "---", "√Démarrer avec Windows", "Réglages", "---", "Quitter"])

    def test_every_way_to_end_it(self):
        for end in (lambda icon: self.right_click(icon, "Quit"),
                    lambda icon: self.send(icon, tray._WM_CLOSE),               # taskkill
                    lambda icon: self.send(icon, tray._WM_ENDSESSION, 1)):      # Windows closing
            icon = self.show()
            self.send(icon, tray._WM_ENDSESSION, 0)         # it is not closing after all
            self.assertEqual((bool(self.tip), self.done), (True, []))
            end(icon)
            self.assertEqual((self.tip, self.done), (None, ["stop"]))
            icon._thread.join(5)
            self.assertFalse(icon._thread.is_alive())
            self.done.clear()

    def test_it_can_be_turned_off_while_it_runs(self):
        config.TRAY_ICON = False
        icon = self.show()
        self.assertIsNone(self.tip)
        config.TRAY_ICON = True
        self.assertTrue(eventually(lambda: self.tip))
        config.TRAY_ICON = False
        self.assertTrue(eventually(lambda: self.tip is None))
        self.assertTrue(icon._thread.is_alive())

    def test_an_error_in_its_menu_ends_nothing(self):
        icon = self.show()
        with mock.patch.object(system, "open_notepad", mock.Mock(side_effect=OSError)):
            self.right_click(icon, "Settings")
        self.right_click(icon, "Hide the card")
        self.assertTrue(self.scene.hidden)

    def run_the_tool_from_it(self, window, opened):
        icons = []

        class Watched(tray.Tray):
            def __init__(self, *arguments, **named):
                super().__init__(*arguments, **named)
                icons.append(self)

        discord = FakeDiscord()
        self.addCleanup(discord.stop)
        self.addCleanup(system.request_stop)
        self.write(*SESSION_LOG[:17])               # a fresh log is taken for a game
        self.startup = True
        with mock.patch.object(presence, "PIPES", discord.prefix), \
                mock.patch.object(system, "windows_language", lambda: "en-US"), \
                mock.patch.object(main, "Tray", Watched), \
                mock.patch.object(system, "start_background", self.done.append):
            tool = threading.Thread(target=main.main, daemon=True,
                                    args=([window, "--log-path", config.LOG_PATH],))
            tool.start()
            self.assertTrue(discord.wait_for(1))
            self.assertTrue(eventually(lambda: "In the Sleep Room" in (self.tip or "")))
            self.right_click(icons[0], "Hide the card")
            self.assertTrue(discord.left.wait(5))
            self.assertTrue(system.flagged("hidden"))
            self.right_click(icons[0], "Show the card")
            self.assertTrue(discord.wait_for(2))
            for _ in range(2):
                self.send(icons[0], tray._WM_ICON, 0, 1 << 16 | tray._SELECTED)
            self.right_click(icons[0], "Quit")
            self.assertIsNone(self.tip)
            tool.join(5)
        self.assertFalse(tool.is_alive() or system.is_running())
        self.assertEqual(self.done, opened)         # and nothing took over

    def test_the_tool_without_a_window_is_run_from_it(self):
        self.run_the_tool_from_it("--background", ["console"])

    def test_the_tool_with_a_window_is_run_from_it_too(self):
        self.run_the_tool_from_it("--plain", ["shown", "shown"])

    def test_the_console_opens_through_the_shortcut_of_the_installer(self):
        mock.patch.stopall()
        with mock.patch.object(os, "startfile", self.done.append, create=True), \
                mock.patch.object(subprocess, "Popen", lambda command, **_: self.done.append(command)):
            with mock.patch.object(system, "installed", lambda: {"StartMenuFolder": self.folder}):
                system.open_console()               # someone deleted it
                self.write(name=system.LINK_NAME)
                system.open_console()
            system.open_console()                   # this copy was not installed
        program = [os.path.join(os.path.dirname(sys.executable), "python.exe"), system.MAIN]
        self.assertEqual(self.done, [program, self.path(system.LINK_NAME), program])


class Settings(Folder):
    def load(self, text):
        with open(config.SETTINGS_FILE, "w", encoding="utf-8") as f:
            f.write(text)
        return [key for key, _ in config.load()]

    def test_good_values_apply_and_bad_ones_are_named(self):
        self.assertEqual(self.load('{"language": "fr", "SHOW_REGION": false, "_note": 1}'), [])
        self.assertEqual((config.LANGUAGE, config.SHOW_REGION), ("fr", False))
        problems = self.load('{"max_party_size": "four", "show_regoin": false, "version": "2",'
                             ' "status_display": "big", "text_overrides": {"lobby": 3},'
                             ' "buttons": [{"label": "x", "url": "javascript:alert(1)"}]}')
        self.assertEqual(sorted(problems), ["settings_invalid"] * 4 + ["settings_unknown"] * 2)
        self.assertEqual((config.MAX_PARTY_SIZE, config.LANGUAGE), (4, "auto"))

    def test_the_readme_lists_every_setting(self):
        with open(os.path.join(HERE, "README.md"), encoding="utf-8") as f:
            listed = re.findall(r"^\| `([a-z_]+)` \|", f.read(), re.MULTILINE)
        self.assertEqual(sorted(listed), sorted(name.lower() for name in config._DEFAULTS))

    def test_a_half_saved_file_changes_nothing(self):
        self.load('{"language": "fr"}')
        self.assertEqual(self.load('{"language": "e'), ["settings_unreadable"])
        self.assertEqual(config.LANGUAGE, "fr")

    def test_the_command_line_wins(self):
        self.load('{"language": "fr", "console": "full"}')
        main.load_settings(main.parse_args(["--language", "en", "--plain"]))
        self.assertEqual((config.LANGUAGE, config.CONSOLE), ("en", "plain"))

    def test_the_console_speaks_the_language_of_windows(self):
        for windows, spoken in (("en-US", "quit"), ("en-GB", "quit"), ("fr-FR", "quitter"),
                                ("fr-CA", "quitter"), ("de-DE", "quit"), ("ja-JP", "quit")):
            with mock.patch.object(system, "windows_language", lambda: windows):
                main.load_settings(main.parse_args([]))
                self.assertEqual(strings.ui("key_quit"), spoken, windows)
                self.load('{"console_language": "fr"}')
                main.load_settings(main.parse_args([]))
                self.assertEqual(strings.ui("key_quit"), "quitter")
                self.load("{}")

    def test_a_rehearsal_leaves_nothing_behind(self):
        copy = system.Instance()
        copy.flag("hidden")                 # it is not the running copy: it says nothing
        self.assertFalse(system.flagged("hidden"))
        self.assertTrue(copy.acquire())
        self.addCleanup(copy.release)
        copy.flag("hidden")
        self.assertTrue(system.flagged("hidden"))

    def test_the_first_file_is_valid_and_never_overwritten(self):
        config.create_settings_file()
        self.assertEqual(config.load(), [])
        self.load('{"language": "fr"}')
        config.create_settings_file()
        config.load()
        self.assertEqual(config.LANGUAGE, "fr")


class Copies(Folder):
    """Two copies of the program, as the user would start them."""

    def setUp(self):
        super().setUp()
        self.discord = FakeDiscord()
        self.addCleanup(self.discord.stop)
        self.write(*SESSION_LOG[:17])           # a fresh log is taken for a game
        self.write('{"tray_icon": false}', name="config.json")      # not next to the user's own clock
        self.environment = dict(os.environ, BETTER_OUTLAST_DATA=self.folder,
                                BETTER_OUTLAST_DISCORD_PIPE=self.discord.prefix,
                                BETTER_OUTLAST_INSTANCE="BetterOutlastTest-" + uuid.uuid4().hex,
                                APPDATA=self.folder, PYTHONIOENCODING="utf-8")

    def start(self, *arguments, program=sys.executable):
        copy = subprocess.Popen([program, os.path.join(HERE, "main.py"), "--log-path",
                                 config.LOG_PATH, *arguments], cwd=self.folder, env=self.environment,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                creationflags=subprocess.CREATE_NO_WINDOW)
        self.addCleanup(copy.stdout.close)
        self.addCleanup(copy.wait, 5)
        self.addCleanup(lambda: copy.poll() is None and copy.kill())
        return copy

    def test_background_stop_and_only_one(self):
        first = self.start("--background", program=system.pythonw())
        self.assertTrue(self.discord.wait_for(1, 15))
        second = self.start("--background")
        self.assertEqual(second.wait(15), 0)                # it leaves the first one alone
        self.assertIsNone(first.poll())
        stop = self.start("--stop")
        self.assertEqual(stop.wait(15), 0)
        self.assertEqual(first.poll(), 0)                   # ended, not only about to
        self.assertTrue(self.discord.left.wait(3))
        self.assertEqual(self.discord.last["details"], "In the Sleep Room")
        with open(self.path("presence.log"), encoding="utf-8") as f:
            journal = f.read()
        self.assertIn("In the Sleep Room", journal)
        self.assertEqual(len(re.findall(" INFO (Stopped|Arrêté)$", journal, re.MULTILINE)), 1, journal)
        self.assertNotIn(PROFILE, journal)

    def test_the_copy_without_a_window_keeps_a_journal(self):
        self.addCleanup(lambda: self.start("--stop").wait(15))
        with mock.patch.dict(os.environ, self.environment):
            self.assertTrue(system.start_background("--log-path", config.LOG_PATH))
        self.assertTrue(self.discord.wait_for(1, 15))
        with open(self.path("presence.log"), encoding="utf-8") as f:
            self.assertIn("In the Sleep Room", f.read())

    def test_a_window_takes_over(self):
        first = self.start("--background")
        self.assertTrue(self.discord.wait_for(1, 15))
        second = self.start("--plain")
        self.assertEqual(first.wait(15), 0)
        self.assertTrue(self.discord.wait_for(2, 15))
        self.assertIsNone(second.poll())
        self.assertEqual(self.start("--stop").wait(15), 0)
        said = second.communicate(timeout=10)[0]
        self.assertEqual(second.returncode, 0, said)
        self.assertIn("In the Sleep Room", said)
        # Asked to stop by someone else, it does not start the first one again.
        time.sleep(1)
        self.assertEqual(self.discord.connections, 2)

    def test_a_dry_run_keeps_to_itself(self):
        first = self.start("--background")
        self.assertTrue(self.discord.wait_for(1, 15))
        dry = self.start("--dry-run")
        said = dry.stdout.readline()
        while '"details": "In the Sleep Room"' not in said:
            said = dry.stdout.readline()
            self.assertTrue(said, "it ended without a card")
        dry.kill()
        self.assertIsNone(first.poll())
        self.assertEqual(self.discord.connections, 1)
        self.assertEqual(self.start("--stop").wait(15), 0)

    def test_the_doctor_finds_everything(self):
        doctor = self.start("--doctor")
        said = doctor.communicate(timeout=20)[0]
        self.assertEqual(doctor.returncode, 0, said)
        self.assertIn("Tester", said)
        self.assertIn(" 7)", said)                          # the season, read in the log
        self.discord.stop()
        os.remove(config.LOG_PATH)
        doctor = self.start("--doctor")
        said = doctor.communicate(timeout=20)[0]
        self.assertEqual(doctor.returncode, 1, said)
        self.assertEqual(said.count("×"), 2, said)


class Uninstalling(Folder):
    """installer/uninstall.py, in a folder that looks like an installed copy."""

    def setUp(self):
        super().setUp()
        self.app, self.menu = self.path("app"), self.path("menu")
        os.mkdir(self.app)
        os.mkdir(self.menu)
        for name in [name for name in os.listdir(HERE) if name.endswith(".py")] + ["LICENSE"]:
            shutil.copy(os.path.join(HERE, name), self.app)
        shutil.copy(os.path.join(HERE, "installer", "uninstall.py"), self.app)
        self.yours = ["config.json", "stats.json", "unknown_trials.txt"]
        for name in self.yours + ["presence.log", "presence.log.1", "a file of mine.doc"]:
            self.write("{}", name=os.path.join("app", name))
        for name in ("Tool.lnk", "Help.url"):
            self.write("", name=os.path.join("menu", name))
        self.write("", name="startup.lnk")
        self.key = "Software\\BetterOutlastTest-" + uuid.uuid4().hex
        self.addCleanup(self.forget)
        self.note(self.app)

    def forget(self):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, self.key)
        except FileNotFoundError:
            pass

    def note(self, folder):
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self.key) as key:
            for name, value in (("InstallLocation", folder), ("StartMenuFolder", self.menu),
                                ("StartupLink", self.path("startup.lnk")),
                                ("DesktopLink", self.path("never made.lnk"))):
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)

    def noted(self):
        try:
            winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.key))
        except FileNotFoundError:
            return False
        return True

    def uninstall(self, option):
        return subprocess.run(
            [sys.executable, "-B", os.path.join(self.app, "uninstall.py"), option], timeout=30,
            env=dict(os.environ, BETTER_OUTLAST_UNINSTALL_KEY=self.key), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW).returncode

    def test_the_settings_stay_unless_told_otherwise(self):
        self.assertEqual(self.uninstall("--yes"), 0)
        self.assertEqual(sorted(os.listdir(self.app)),
                         sorted(self.yours + ["a file of mine.doc", "uninstall.py"]))
        self.assertFalse(os.path.exists(self.menu) or os.path.exists(self.path("startup.lnk")))
        self.assertFalse(self.noted())

    def test_the_settings_can_go_too(self):
        self.assertEqual(self.uninstall("--all"), 0)
        self.assertEqual(sorted(os.listdir(self.app)), ["a file of mine.doc", "uninstall.py"])

    def test_anything_but_the_installed_copy_is_left_alone(self):
        self.note(self.path("somewhere else"))
        before = sorted(os.listdir(self.app))
        self.assertEqual(self.uninstall("--all"), 1)
        self.assertEqual(sorted(os.listdir(self.app)), before)
        self.assertTrue(self.noted() and os.path.exists(self.menu))


SGR = re.compile(r"\x1b\[[\d;]*m")


class Drawing(Quiet):
    """The console view, at every size and in every situation."""

    def scenes(self):
        stats = Stats(os.devnull)
        trial, _ = replay(SESSION_LOG[:33])
        lobby, _ = replay(SESSION_LOG[:33])
        feed(lobby, *score(PROFILE, "APlus (1.0)"), phase("StageSuccess", "StageEnding"),
             world(LOBBY_WORLD), clock="45.%02d:000")
        config.TRACK_STATS = True
        stats.save = lambda: None
        stats.record(lobby.finished)
        busy = GameInfo()
        feed(busy, "LogInit: Build: release-8-0-CL-1", world(TRIAL_WORLD),
             "RB:  Loading screen: We're an invader and stage is not started yet.",
             *["RB:  Variator Active: " + v for v in game_constants.variators],
             stage_info("programCHAIN", "XX_MT09", "SomewhereWithAVeryLongNameThatNeverEnds", "Insane", 4),
             HIDING, STARTED)
        busy.player_name = "\u6b7b\u4ea1\u904a\u6232 \U0001f480 e\u0301"
        for session in (None, trial, lobby, busy):
            for hidden in (False, True):
                for page in (False, True):
                    scene = console.Scene(stats)
                    scene.game, scene.hidden, scene.show_stats = session is not None, hidden, page
                    scene.look(session)
                    scene.journal.append((time.time(), logging.WARNING, "a message " * 30))
                    for _ in range(12):
                        scene.heard(random.randrange(30))
                        scene.step()
                    yield scene

    def test_every_size_and_situation(self):
        config.SHOW_PLAYER_NAME = True
        for language in ("en", "fr"):
            strings.set_console_language(language)
            for scene in self.scenes():
                for width, height in ((1, 1), (20, 5), (46, 12), (61, 19), (62, 20), (80, 25),
                                      (99, 30), (100, 30), (120, 30), (200, 60)):
                    canvas = console.Canvas(width, height)
                    console.draw(canvas, scene)
                    for y in range(height):
                        row = SGR.sub("", canvas.row(y))
                        self.assertEqual(console.measure(row), width, repr(row))

    def test_the_default_window_shows_what_matters(self):
        trial, _ = replay(SESSION_LOG[:33])
        scene = console.Scene()
        scene.game = True
        scene.look(trial)
        scene.step()
        canvas = console.Canvas(120, 30)
        console.draw(canvas, scene)
        shown = canvas.text()
        for text in ("REC", "Kill the Snitch", "Police Station - Standard", "3 of 4", "US East (31 ms)",
                     "Get this presence", "LIVE CARD", "SUBJECT FILE", "TRIAL", "[Q] quit"):
            self.assertIn(text, shown)
        self.assertNotIn("Reagent One", shown)              # redacted unless asked for

    def test_only_glyphs_a_plain_windows_console_has(self):
        consolas = os.path.join(os.environ.get("WINDIR", ""), "Fonts", "consola.ttf")
        try:
            from PIL import ImageFont
            font = ImageFont.truetype(consolas, 40)
        except (ImportError, OSError):
            self.skipTest("needs Pillow and Consolas")
        missing = font.getmask("\uffff").getbbox(), bytes(font.getmask("\uffff"))
        used = set("√×·")
        for language in ("en", "fr"):
            strings.set_console_language(language)
            used |= set("".join(strings.STRINGS[language].values()))
            for scene in self.scenes():
                canvas = console.Canvas(120, 34)
                console.draw(canvas, scene)
                used |= set(canvas.text())
        for char in used - set("\n ?\u6b7b\u4ea1\u904a\u6232"):
            mask = font.getmask(char)
            self.assertNotEqual((mask.getbbox(), bytes(mask)), missing, "U+%04X %s" % (ord(char), char))

    def test_text_is_cut_and_wrapped_by_columns(self):
        self.assertEqual(console.fit("abcdef", 4), "abc…")
        self.assertEqual(console.fit("abc", 3), "abc")
        self.assertEqual(console.measure("\u6b7b\u4ea1"), 4)
        self.assertEqual(console.fit("\u6b7b\u4ea1\u904a", 5), "\u6b7b\u4ea1…")
        self.assertEqual(console.wrap("one two three four", 9, 2), ["one two", "three fo…"])
        self.assertEqual(console.wrap("", 9, 2), [""])


class Wording(Quiet):
    def test_every_text_the_code_asks_for_exists(self):
        """And nothing is translated that is never shown."""
        asked = set()
        code = ""
        for name in [*os.listdir(HERE), os.path.join("installer", "uninstall.py")]:
            if name.endswith(".py") and not name.startswith(("test_", "strings", "fake_")):
                with open(os.path.join(HERE, name), encoding="utf-8") as f:
                    code += f.read()
        for key in strings.STRINGS["en"]:
            if '"%s"' % key in code:
                asked.add(key)
        built = ("result_completed", "result_failed", "outcome_", "link_", "field_", "msg_startup_")
        unused = {key for key in set(strings.STRINGS["en"]) - asked if not key.startswith(built)}
        self.assertEqual(unused, set())
        for key in re.findall(r'\b(?:ui|say|strings\.text|strings\.ui)\("(\w+)"', code):
            if not key.endswith("_"):
                self.assertIn(key, strings.STRINGS["en"])


if __name__ == "__main__":
    unittest.main()
