# VerseBind 1.5: terminal commands

The same commands as Help > Terminal commands in the VerseBind window, kept here so you have them even when the window won't open. Type them in a terminal (Konsole). If `versebind` isn't found, use `~/.local/bin/versebind` instead.

If VerseBind won't start at all: try `versebind start`, then `versebind check --fix`, and keep `versebind log 200` for a help request.

## Everyday

| Command | What it does |
|---|---|
| `versebind status` | What VerseBind sees right now: game, keyboard profile, Click & Hold, sprint, anti-AFK, devices, Naga keypad, screen lock and sleep, theme, version. |
| `versebind start` | Start VerseBind and open its window (also after an emergency stop, or after it gave up restarting). |
| `versebind stop` | Emergency stop, same as Ctrl+Shift+Esc: lets go of everything and puts the keyboard back in the Desktop profile. |
| `versebind quit` | Stop VerseBind normally, like the Quit VerseBind button. |
| `versebind window` | Open the VerseBind window (same as the KDE menu entry). |
| `versebind antiafk on` | Turn anti-AFK on, like the button on the Status page. |
| `versebind antiafk off` | Turn anti-AFK off. |

## Mouse (Naga)

| Command | What it does |
|---|---|
| `versebind mouse` | The Naga: the profiles stored on it, which one is active, the mouse profile integrity check, and the DPI and lighting VerseBind sent for the app in front. |
| `versebind mouse check` | Runs the mouse profile integrity check now: if the VerseBind profile's layout was changed (by Synapse, for example), VerseBind puts it back when writing to the mouse's memory is allowed (Settings > Mouse (Naga)); otherwise it reports the difference. |
| `versebind mouse backup` | Saves everything stored on the mouse to a file in ~/.local/share/versebind/naga-backups. |

## Backups

| Command | What it does |
|---|---|
| `versebind backup` | Makes a full backup now (every app page, VerseBind's settings, ckb-next's profiles and a copy of the Naga's own memory) in ~/VerseBind/Backups. Restoring is done in the window: Settings › General › Backup and restore. |
| `versebind backup list` | The backups in ~/VerseBind/Backups, newest first. |
| `versebind backup undo` | Undoes the last restore (puts things back as they were just before it). |

## Checking and fixing

| Command | What it does |
|---|---|
| `versebind log 200` | The last 200 lines of the log. Change the number for more or fewer; leave it out for 40. |
| `versebind check` | Checks the PC setup and prints PASS, FAIL or CHECK BY EYE for each part, with the rebuild-guide step to redo. Saves a report you can include in a help request. |
| `versebind check --fix` | The same check, then each problem explained step by step, with the safe fixes offered (it asks before changing anything). |
| `versebind check --full` | After a rebuild: the check, then a guided test of every K100 key in both profiles, the key lights, the Naga keypad and tilt (about 5 minutes). |
| `versebind reload-focus` | Reloads the focus script into KDE, if the game isn't being recognised. |
| `versebind help` | The list of commands. |

## Tests (used while building VerseBind)

| Command | What it does |
|---|---|
| `versebind notify-test` | A test notification after 10 seconds (add a number for another delay). |
| `versebind crash-test` | Kills the engine, like a real crash; it restarts by itself (add a number of seconds to wait first). |
| `versebind window-crash-test` | Force-closes the window; the engine keeps running. |
| `versebind freeze-test` | Freezes the engine on purpose; the watchdog closes and restarts it. |
| `versebind restart-limit-test` | Crashes it repeatedly until it stops restarting (then use the `versebind start` command to start it again). |

## Installing

| Command | What it does |
|---|---|
| `python3 ~/VerseBind/"Version 1.5.3"/versebind_install_1.5.3.py` | Install or update (settings are kept). Each version's installer has its version in its name and comes in its own Version folder (if you copied it into Downloads instead, use ~/Downloads/ in front of its name). |
| `python3 ~/VerseBind/"Version 1.5.3"/versebind_install_1.5.3.py --check` | Check the setup only. |
| `python3 ~/VerseBind/"Version 1.5.3"/versebind_install_1.5.3.py --uninstall` | Remove VerseBind completely. |

Version 1.5, build 1.5.3, 12-02-2026.
