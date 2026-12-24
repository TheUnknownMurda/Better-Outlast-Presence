# Better Outlast Presence

Detailed Discord Rich Presence for **The Outlast Trials**: the trial you are
in, its difficulty, your group, how long you have been at it and how it ended.

**[Download the installer](https://github.com/TheUnknownMurda/Better-Outlast-Presence/releases/latest/download/Better-Outlast-Presence-Setup.exe)**
for Windows 10 and 11 (64-bit). It brings everything it needs.

| Without it | With it |
| --- | --- |
| ![Discord only shows the name of the game](images/1.png) | ![The trial, its map and its difficulty](images/4.png) ![Another trial](images/6.png) |

It comes with a console that shows your card live, as Murkoff would watch you:

![The console during a trial](images/console.png)

It only reads the log the game writes. Nothing is installed in the game, and
nothing in it is changed.

## Installation

You need The Outlast Trials on PC and the Discord **app**: Discord in a browser
cannot show games.

1. Download [Better-Outlast-Presence-Setup.exe](https://github.com/TheUnknownMurda/Better-Outlast-Presence/releases/latest/download/Better-Outlast-Presence-Setup.exe)
   and open it. The installer is not signed, so:
   - if Windows says that it protected your PC, click **More info**, then
     **Run anyway**;
   - if your antivirus wants to look at it first, let it finish. Avast can take
     a minute or two, then the installation goes on by itself.
2. Leave **Start with Windows** ticked and click **Install**. It will wait for
   the game as [an icon next to the clock](#the-icon-next-to-the-clock), using
   next to nothing.
3. Start the game with Discord open. The card shows up by itself.

If it does not, open **Better Outlast Presence > Check that everything works**
in the Start menu: it says what is missing.

The installer and the console speak English or French, after Windows. The card
speaks English or French too, after the game.

**To update**, run the newer installer. Your settings and statistics are kept.

**To uninstall**, go to Windows Settings > Apps > Better Outlast Presence >
Uninstall. It asks whether to delete your settings and statistics as well.

## What is shown

| Where you are | First line | Second line |
| --- | --- | --- |
| Main menu | `In the main menu`, `At the title screen` | `US East (26 ms)` |
| Joining the Sleep Room | `Connecting to the Sleep Room` | `US East (26 ms)` |
| Sleep Room | `In the Sleep Room`, `At the Terminal`, `Playing chess`... | `US East (26 ms)` |
| Looking for a trial | `Looking for a trial` | `US East (26 ms)` |
| Loading | `Loading trial...` | `Kill the Snitch` |
| In the shuttle | `Kill the Snitch` | `Waiting for players`, `Heading to the trial` |
| In a trial | `Kill the Snitch` | `Police Station - Standard` (3 of 4) |
| Escalation, Trial Maker, events | `Open the Gates` | `Escalation - Psychosurgery` (4 of 4) |
| Invasion, as the Imposter | `Liquidate the Union` | `Invasion - Intensive` |
| Hunt | `Hunt` | `Shopping Mall - Round 1` (8 of 8) |
| The end | `Kill the Snitch` | `Completed in 18:24 - Grade A+`, `Failed after 5:36` |
| Leaving early | `Returning to the Sleep Room` | `US East (26 ms)` |

- The counter shows the time spent where you are. During a trial it starts
  when the doors open.
- The large image is the trial's, its map's when it has none of its own, or
  Murkoff's logo. Hovering it shows the season, the active variators, and the
  map when the second line has no room for it.
- Hovering the small image gives the server during a trial. In the Sleep Room the
  small image is your last trial, with its difficulty and its result:
  `Last trial: Kill the Snitch - Standard - Completed in 18:24 - Grade A+`.
- In the Sleep Room the card follows the screen you have open: the Terminal, the
  Director, the staff, the cell decoration, Invasion, the rewards, the news, the
  tutorials.

Some things the game does not write down, so they cannot be shown: which staff
station you are at (other than the Director), and the arm wrestling and Stroop
tables.

## The icon next to the clock

It is there for as long as the program runs. Windows hides new icons behind the
**^** arrow: drag it out of there to keep it in sight.

![The menu of the icon](images/tray.png)

Right-click it to hide your card, to choose whether it starts with Windows, or
to **quit**. A click opens the console, and hovering it says what your card shows.

## The console

Click the icon next to the clock, or open **Better Outlast Presence** in the
Start menu. The console takes over from the copy in the background, and hands
back to it when you close it.

| Key | |
| --- | --- |
| `H` | Hide your card on Discord, or show it again |
| `S` | Your statistics instead of the subject file |
| `Q` | Quit, or go back to the background if it starts with Windows. **Quit** in the menu of the icon ends both |

It adapts to the size of its window. If the effects bother you, set
`"console_effects": false`; `"console": "plain"` prints one line per event
instead.

## Statistics

Each trial you play while it runs is counted: how many, how long, how they
ended, your grades, the map and the trial you play most. Only the time between
the doors opening and the end counts. Press `S` in the console to see them. They
stay on your computer, in `stats.json`.

## Settings

Open **Better Outlast Presence > Settings** in the Start menu, write what you
want to change, and save. It applies at once. For example:

```json
{
  "language": "fr",
  "show_region": false,
  "text_overrides": {"lobby": "Chilling in the Sleep Room"}
}
```

| Setting | Default | What it does |
| --- | --- | --- |
| `language` | `"auto"` | Language of the card: the game's, or `"en"` or `"fr"` |
| `console_language` | `"auto"` | Language of the console: Windows', or `"en"` or `"fr"` |
| `status_display` | `"name"` | What Discord writes next to your name: `"name"` for the game, `"details"` for the first line, `"state"` for the second |
| `buttons` | a link to this page | Up to two buttons, `[{"label": "...", "url": "https://..."}]`, or `null` for none |
| `text_overrides` | `{}` | Your own wording for any line, by its key in `strings.py` |
| `show_elapsed_time` | `true` | The time counter |
| `show_party_size` | `true` | `(3 of 4)` during a trial |
| `show_region` | `true` | The server region and its ping |
| `show_season` | `true` | `Season 8` on the large image |
| `show_program` | `true` | `Escalation`, `Trial Maker`, `Winter Kills`... |
| `show_variators` | `true` | The active variators on the large image |
| `show_result` | `true` | How the trial ended, until you are back in the Sleep Room |
| `show_last_trial` | `true` | Your last trial as the small image in the Sleep Room |
| `show_menu_activity` | `true` | The screen you have open |
| `show_lobby_game` | `true` | `Playing chess` |
| `show_player_name` | `false` | Your name in the game, for everyone who sees your profile |
| `track_stats` | `true` | Count your trials |
| `tray_icon` | `true` | The icon next to the clock |
| `console` | `"full"` | `"plain"` for one line per event |
| `console_effects` | `true` | Static, glitches and movement in the console |
| `use_color` | `true` | Colours. The full console needs them |
| `log_path` | the game's log | Where the log is, if it is not in the usual place |

<details>
<summary>For special cases</summary>

| Setting | Default | What it does |
| --- | --- | --- |
| `app_id` | this project's | The Discord application that holds the images |
| `default_image` | `"murkoff"` | The image shown when there is none for a trial |
| `max_party_size` | `4` | The second number in `(3 of 4)` |
| `lobby_game_hold` | `1800` | Seconds after which `Playing chess` is dropped if you were never seen leaving |
| `matchmaking_hold` | `900` | The same for `Looking for a trial` |
| `log_poll_interval` | `1` | Seconds between two looks at the log |
| `log_poll_max_interval` | `3` | The same while the log is silent |
| `client_poll_interval` | `5` | Seconds between two looks for the game |
| `rpc_min_interval` | `2` | Shortest time between two updates sent to Discord |
| `reconnect_delay` | `15` | Seconds before trying Discord again |
| `verbose` | `false` | Print every line of the game's log |

</details>

## Troubleshooting

Start with **Check that everything works** in the Start menu.

| Problem | Solution |
| --- | --- |
| "Windows protected your PC" | The installer is not signed, a certificate is expensive. **More info**, then **Run anyway**. |
| The antivirus holds the installer back | It looks at any program it has never seen. Let it finish. |
| No icon next to the clock | It is behind the **^** arrow. Windows takes the console for another program: drag its icon out as well. |
| Nothing on Discord | Use the Discord app, not a browser. In Discord, Settings > Activity Privacy must allow sharing your activity. |
| Two activities for the game | Discord also detects the game by itself. In Discord, Settings > Registered Games, turn detection off for The Outlast Trials. |
| No button on your card | Discord does not show you your own buttons. Others see them. |
| The card is in the wrong language | Set `"language"` to `"en"` or `"fr"`. |
| No ping next to the region | The game could not measure it this time. |
| A trial shows its map instead of its name | It is newer than this version. [Tell me](https://github.com/TheUnknownMurda/Better-Outlast-Presence/issues) the id written in `unknown_trials.txt`, in the folder of the program. |

What it did is written in `presence.log`, in
`%LOCALAPPDATA%\Programs\Better Outlast Presence`.

## Privacy

The game's log also holds your Steam ID, your Murkoff profile, the address of
the server and the names of other players. **None of it is ever shown, sent or
written down**, and a test makes sure of it. Your own name in the game is only
shown if you turn on `show_player_name`.

The program talks to the Discord app on your computer and to nothing else.

## Running it from the source

You need Python 3.9 or later, on Windows. There is nothing else to install.
Open `run.bat`, or use the command line:

| Command | |
| --- | --- |
| `python main.py` | The console |
| `--background` | Without a window, as an icon next to the clock |
| `--stop` | Stop the copy that is running |
| `--startup on`, `--startup off` | Start with Windows, or not |
| `--doctor` | Check Discord, the game and the settings |
| `--demo` | A made-up session in the console, sent to nobody |
| `--dry-run` | Print what would be sent to Discord, without sending it |
| `--stats` | Print your statistics |
| `--check` | Look for mistakes in the trial and language tables |
| `--no-stats` | Do not count this session |
| `--plain` | One line per event |
| `--language CODE` | Language of the card, for this time |
| `--log-path PATH` | Another log |
| `-v`, `--verbose` | Also print every line of the game's log |

```
python -m unittest                  run the tests, against a stand-in for Discord
python tools/build_installer.py     build the installer (needs Inno Setup 6)
```

| File | Role |
| --- | --- |
| `main.py` | Follows the log and ties everything together |
| `GameInfo.py` | Turns log lines into a card |
| `game_constants.py` | Trials, maps, programs, variators, log markers |
| `strings.py` | All the wording, per language |
| `config.py` | The settings and their defaults |
| `presence.py` | Talks to Discord |
| `console.py`, `thumbnails.py` | The console and its pictures |
| `tray.py` | The icon next to the clock |
| `stats.py` | The statistics |
| `system.py` | What is asked of Windows |
| `doctor.py`, `check.py`, `demo.py` | `--doctor`, `--check`, `--demo` |
| `installer/`, `tools/` | The installer, its pictures and the tools that build them |
| `test_presence.py`, `test_app.py`, `fake_discord.py` | The tests |

How the game's log works, and what was checked against what, is in
[FINDINGS.md](FINDINGS.md).

### Adding a trial

Add its id and its name to `trial_names` in `game_constants.py`. For its image,
upload one named after the id in lower case to the Discord application, and add
that name to `artwork`. Then run `python main.py --check`.

### Adding a language

Copy the `"en"` block in `strings.py`, key it by the language's code and
translate the values. Add the name the game gives the language in
`New Audio Language : ...` to `AUDIO_LANGUAGES`.

## Credits

[MIT license](LICENSE). The wording of the variators comes from
[kadrxy/translations](https://github.com/kadrxy/translations), and the installer
brings Python: see [THIRD_PARTY.md](THIRD_PARTY.md).

This is a fan project. It is not affiliated with, or endorsed by, Red Barrels.
The Outlast Trials and its artwork belong to Red Barrels.
