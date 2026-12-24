# Findings

What the presence relies on, where each fact comes from and how it was checked.
Names, ids and addresses in the examples are made up.

| Source | Date | What it covers |
| --- | --- | --- |
| Game 8.0 (CL-281694) on this project's PC | 2026-12-22 | title screen, connecting, Sleep Room, Terminal, tutorials, news, season trailer, chess, region, looking for a trial, loading Defile the Blood Bag and Locksock the Warden, waiting for players, giving up on a trial, closing the game. Followed live, with the card accepted by the Discord app |
| Logs of 7.2 (CL-267112) | 2026-11-01 | the same places, and the test of the three Sleep Room tables |
| Logs of 7.0 | 2026-09-19 | two trials, from the search to `ExperimentFail` |
| The game's executable, 7.2 and 8.0 | 2026-12-22 | names of the phases and travel sources, templates of the messages |
| Recorded lines published with [kadrxy/toto](https://github.com/kadrxy/toto) | December 2026 | end of a trial, grades, Escalation, Hunt, joining in progress. Only the facts were used: it has no license |
| A player's card on Discord | 2026-12-23 | the end of a trial: `Disrupt the Neighborhood`, its time and its grade |
| [Patch notes](https://store.steampowered.com/news/app/1304930/view/683020539207355663), [wiki](https://outlast.fandom.com/wiki/Category:Trials) | December 2026 | names of the trials and maps |

**Not seen in a log of this PC yet:** a trial on 8.0 past its shuttle, an
Escalation, a Hunt, an Invasion and the results. They are covered by the tests,
with lines in the recorded format.

## The log

`%LOCALAPPDATA%\OPP\Saved\Logs\OPP.log`. The game starts a new one at each
launch and sets the previous one aside as `OPP-backup-<date>.log`; it deletes
those after a few days. The last line of a session holds `Log file closed`. After
a crash it does not, so the list of running programs
(`TOTClient-Win64-Shipping.exe`) settles whether the game is on.

The log is opened so that the game can still rename it. When the tool starts
during a game it reads what is already there, and maps the log's own clock onto
real time through the date of the file: the counter is right even in the middle
of a trial.

| Line | What it gives |
| --- | --- |
| `LoadMap: /Game/Maps/Global/MainMenu` | the main menu. Behind an address it is only where the travel starts |
| `Find match request is searching` (`queued`, `placing`) | a search: for the Sleep Room from the main menu, for a trial from the Sleep Room |
| `Find match failed due to a cancellation` (`time out`, `generic failure`) | back to where the search started |
| `Level: /Game/Maps/Lobby/Lobby_Persistent` | the Sleep Room |
| `Level: /Game/Maps/Global/OPP_Persistent` | a trial is loading |
| `GameStageInfo changed. Program ID: ..., Trial ID: ..., Program difficulty: ..., Stage: ..., Mission: ..., EffectiveNumberOfPlayers: ...` | everything about the trial |
| `GamePhase changed to <phase> from <phase>` | how far the trial has got |
| `Server GamePhase changed to <phase> but forcing populating state` | a note about the server while this player still loads: ignored |
| `Loading screen : hiding` | the trial is on screen |
| `Loading screen: We're an invader...`, `Invader waiting...` | the player is the Imposter |
| `Loading screen: Player is leaving` | the player is on the way out of the trial. It took 45 seconds to reach the Sleep Room, and the phases of the trial were still logged meanwhile |
| `Variator Active: <id>` | a variator, written before the trial's own line |
| `Scoring: Player ..., profile <id>, Team1, grade AMinus (0.846)` | the grades. The player's own is found by the profile, which is never kept |
| `?Source=<source>` in the travel address | where the player comes from |
| `Pushing menu page: <widget>`, `Popping menu page: <widget>` | the screens that open and close |
| `LogRBLobbyGames: ... Chess: Player: <name> Entered game` | sitting down at the chess table |
| `Keeping us-east-1 - 26` | the region and its ping |
| `Selected matchmaking configuration name is: release-8-0-...` | the season |
| `New Audio Language : Francais` | the language of the game |
| `[local] Player Init Replicated. Player Id = ... IsLocallyControlled = Yes` | the player's own name and profile |

## A trial

The phases are the game's own `EGamePhase`, the same fifteen in 7.2 and 8.0:

`WaitingForPlayers`, `WaitingForPlayersSitting` (players load in and sit down),
`LoadingStage`, `Populating`, `WaitingForClientsPopulate`, `StageReady` (the
ride), `StageStarted` (the doors open), `StageEnding`, then `StageSuccess` or
`StageFailed` about nine seconds later, `ReturnToLobby`. `RoundCompleting` and
`StageReset` belong to Hunt. An unknown phase is reported once and leaves the
card as it was.

- The travel sources are `EClientTravelSource`: `Lobby`, `MainMenu`,
  `Experiment`, `ExperimentFail`, `Release`, `ReleaseFail`, `TrialChaining`,
  `Tutorial`. **Leaving early is `ExperimentFail` as well**: seen on 2026-12-22,
  by going back to the Sleep Room before the doors had opened. It is therefore
  not taken for a failure: a trial really lost goes through `StageFailed` first.
  The trial of the 7.0 capture, long read as failed, has no such line and was
  left early.
- **Escalation** (`programCHAIN`) goes from one trial straight to the next, with
  `Source=TrialChaining` and no Sleep Room in between.
- **Hunt** (`programHunt`, new in 8.0) has two rounds: `RoundCompleting`, then
  the stage is set up again and `StageStarted` comes a second time. The log names
  no winner.
- **Rebirth** has a `Trial ID` or a `Mission` that is not a trial: the one of the
  two with a name is used.
- MK-Challenges take place in a part of a map (`CourthouseJudicial`,
  `ResortSpa`), so the beginning of `Stage` is compared.

## Ids

**Trials.** 54 ids are in the save of this PC (`Profile-*.sav`), others in the
names of the videos in `OPP\Content\Movies`, which are not encrypted. Season 8
added `BL_T01.bk2`, `PFC_MT01.bk2` and `RES_MT03.bk2` there. MK-Challenges have a
video of the same name as their id, and main trials follow `XX_T01` for
`XX_Trial`. The first is confirmed by the log: `Program ID: programCoreBL, Trial
ID: BL_Trial, Stage: BunkerLaboratory`. Names come from the patch notes and the
wiki, matched by map and by date.

**Programs.** `programCorePF` is an ordinary trial. Others lose `program`, a W for
the weekly ones and the number of their edition: `programChristmas3` reads
Winter Kills. `programWMystery` as Classified is a deduction: both were announced
or found together with Mirror.

**Variators.** The wording is that of
[kadrxy/translations](https://github.com/kadrxy/translations) (MIT). Ids without
a wording there are internal and are not shown.

**Artwork.** These trials have no image of their own on the Discord application
and show their map's, or the logo: `AET_MT02`, `BL_Trial`, `CHJ_MT03`,
`FPI_MT02`, `ORI_MT02`, `PFC_MT01`, `PF_Trial`, `RES_MT02`, `RES_MT03`,
`SMC_MT03`, `TFW_MT03`, `TSR_MT01`, `TSR_MT02`.

## Region and ping

On the way to the main menu the game pings its regions:
`LogQos: ... Datacenter: us-east-1 32ms (100.00%) Success`. When no answer comes
(`9999ms (0.00%) Invalid`, seen on 2026-12-22) it times web requests instead and
writes that in the same `Keeping us-east-1 - 281`. That is several times the real
ping, 24 to 32 ms on this PC, so the card then leaves the ping out.

## Sleep Room

Sitting down at the chess table is logged; **standing up is not**, at any
verbosity (`LogRBLobbyGames=VeryVerbose` in `Engine.ini` adds nothing). It shows
up as a lone `UpdateInputMode: Switching to game input mode`. Closing a menu
writes that same line, so the two are told apart by the gap to the preceding
`Popping menu page`: 8 ms for a menu, 20 seconds for a chair. Anything within
`LEAVE_GRACE` (one second) is a menu.

**Chess is the only table the game reports.** The save holds rewards for an arm
wrestling table and a Stroop test, but sitting at either writes nothing at all.
Checked on 2026-11-01 by recording every new kind of line across every category
while using the three tables in turn: chess was logged, the other two gave 54
seconds of silence.

The staff stations (Director, Prescriptions, Rigs, Amps) all open `NPCMenu` and
the log never says which. Only the Director gives himself away, through the
`EastermanDetailedMenu` his records open.

## Discord

The app listens on `\\.\pipe\discord-ipc-0` to `9`. It drops what comes faster
than five updates in twenty seconds and refuses a whole card over one text
shorter than 2 or longer than 128 characters. Cards are therefore checked,
compared and held back before they are sent, and only the last one of a burst
goes out.

## The icon next to the clock

- Windows 11 puts a new icon behind the `^` arrow, and only the user can take it
  out of there. It remembers that for each program: once for `pythonw.exe`, which
  has no window, and once for `python.exe`, which has the console.
- When Explorer restarts it says `TaskbarCreated` to every window, and the icon is
  put back. When the taskbar is not there yet, as when Windows starts, it is tried
  again every two seconds.
- The menu is dark like Windows through function 135 of `uxtheme.dll`, which
  Microsoft does not document. Without it the menu is light.
- Any other way to end the program is taken as **Quit**: `taskkill` without `/f`,
  and Windows closing.

Checked on this PC on 2026-12-23, from the source and installed: the icon and its
menu in both languages, each entry, the console opened from it and the icon that
comes back once it is closed. The tooltip and the left click were tried with the
mouse, the menu by sending the icon the message Windows sends for a right click.

## Antivirus

Tried with Avast on 2026-12-22 and 23, each time with files it had never seen:

- **Installing** opens one or two windows, "suspicious file detected", for the
  installer and its temporary copy. It analyses each for a few seconds, up to
  half a minute, then lets it go on. Only signing the installer would avoid it.
- **The icon** opens none.
- **Uninstalling** used to open one for Inno Setup's `unins000.exe`, an unknown
  program without a signature. There is no such program any more: Windows runs
  `uninstall.bat`, which only needs `cmd.exe` and the Python that came along, both
  signed. No window opened, neither with `--yes` nor by hand.
- In a folder protected against ransomware, such as the desktop, deleting
  `python313.zip` raised an alert: the installer names it `python313.pyz`.

## Cost

Measured over 35 seconds, on 2026-12-23, with a log growing by ten lines a second:

| | Processor (of one core) | Memory |
| --- | --- | --- |
| Without a window, waiting | under 0.01 % | 30 MB |
| Without a window, during a game | 0.5 % | 30 MB |
| With the console, during a game | 2 %, and 1 to 2 % for its window | 30 MB, and 10 MB |

The icon adds 1 MB and no processor time that could be measured.
