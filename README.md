# VerseBind

**A Linux app for per-application key binds, mouse buttons and anti-AFK, written for a Corsair keyboard and a Razer mouse.**

Corsair and Razer don't make Linux versions of their keyboard and mouse software. VerseBind is a single, independent app written from scratch to cover some of what that software does. It isn't a port or a copy of it. VerseBind gives the keyboard's special keys and the mouse's side buttons their own jobs in each application or game: for example a key for sprint, a held click and anti-AFK. When you switch to another window, everything goes back to normal.

> **Please read this first.** VerseBind was built for **one** PC and is shared as-is. It is **not** meant to work on every system out of the box. Think of it as a starting point that you adapt to your own keyboard, mouse and desktop. The [customizing guide](CUSTOMIZING-GUIDE.md) shows where to start. Issues are open, but answers aren't promised.

## What it does

- **Per-application pages.** Each app gets its own page with what the keyboard's special keys and the mouse's buttons do, its DPI stages and its lighting. VerseBind switches pages by itself when you change windows. There's a Desktop page for everything else. VerseBind comes with one ready-made game page. It's only an example: change it, or delete it with **Delete page…**.
- **Toggles for games:** sprint on/off, click and hold, auto-run, repeat a key while held, key sequences with pauses, tap for one thing and hold for another.
- **Anti-AFK** (like Move Mouse), which only works in the apps you allow it in.
- **The Naga's side keypad, tilt and scroll** handled per app.
- **Optional writing to the mouse's on-board memory**: button layout, DPI stages and profiles. This is **off by default**. See [the warning below](#writing-to-the-mouses-memory).
- **A setup check** that runs at every login and explains how to fix anything a system update broke. It asks before it changes anything.
- **Backups** of all your settings, with restore and undo.
- **Ten themes**, a test screen for every key and button, a tray icon and an emergency stop (**Ctrl+Shift+Esc**).
- **A double-click installer**, so you don't need a terminal.

## What it was built and tested on

Exactly this, and nothing else:

| Part | What |
|---|---|
| Operating system | **Bazzite** (Fedora Atomic), **KDE Plasma** on **Wayland** |
| Keyboard | **Corsair K100 RGB**, run by **ckb-next** |
| Mouse | **Razer Naga Left-Handed Edition** (USB ID `1532:008D`) |
| Applications | Any application or game can have its own page |

It's written in Python with Qt (PySide6). It uses evdev/uinput for input, D-Bus, a KWin script to know which window has focus, and a systemd user service.

**Other hardware or another desktop?** It will need changes. All the hardware-specific parts of the code are in four marked places. The [customizing guide](CUSTOMIZING-GUIDE.md) explains each one.

## What you need before installing

These are all covered step by step in the **rebuild guide** that comes with VerseBind:

1. Bazzite (KDE Plasma, Wayland) with **ckb-next** and **python3-pyside6** added:
   `rpm-ostree install ckb-next python3-pyside6`, then reboot.
2. Your user in the **input** group, and input-remapper turned off.
3. KDE activities named **Main** and **Gaming**, and nothing else using the keys F13 to F17.
4. The Naga with a profile in on-board slot 2 (the red one).
5. Two ckb-next profiles (modes) with the exact names VerseBind expects: one for the desktop and one for in-app use (the rebuild guide gives the names).

## Installing

1. Go to the [**Releases**](https://github.com/Used2BCoder/VerseBind/releases/latest) page. Under **Assets**, download these **two** files:
   - `versebind_install_1.5.3.py` (the installer)
   - `Install.VerseBind.1.5.3.desktop` (the double-click launcher; GitHub turns the spaces in its name into dots)
2. Keep the two files **in the same folder** (your Downloads folder is fine).
3. Open that folder in **Dolphin** and double-click the launcher. Dolphin may show it as **Install VerseBind 1.5.3** or as **Install.VerseBind.1.5.3.desktop**: it's the same file.
4. **KDE will ask before running it**, because a file downloaded from the internet isn't marked as a program. Choose the button that **runs** or **executes** it, not "Open".
   If KDE only offers to open it as text, close that window. Then right-click the launcher › **Properties** › **Permissions**, tick **Is executable** (or "Allow executing file as program"), click **OK** and double-click it again.
5. A window shows the install as it runs (about half a minute). It ends with the setup check: **green** means all is well. If the check found a problem, click **Fix the problems…**. Each fix is explained and asks first.
6. Click **Close**. VerseBind now starts by itself every time you log in.

**Prefer a terminal?** Run this in Konsole, as your normal user (never with sudo):

```
python3 ~/Downloads/versebind_install_1.5.3.py
```

**Checking the download (optional).** Download `SHA256SUMS` into the same folder too, then run `sha256sum -c SHA256SUMS --ignore-missing` there. The installer and the source zip should say **OK**. The launcher is skipped, because SHA256SUMS lists it under its original name with spaces. To check it too, run `sha256sum Install.VerseBind.1.5.3.desktop` and compare the result with the launcher's line in SHA256SUMS.

The installer puts the user documents in `~/VerseBind/Version 1.5.3/User Documentation`, as PDF, Word and Markdown files:

- **START HERE**: what's new and how to use it every day.
- **Rebuild guide**: full setup on a new Bazzite, with a check after every step.
- **Hardware setup by hand**: every keyboard, mouse, KDE and Linux setting, written out.
- **Terminal commands**: every `versebind` command.

## Everyday use

- Click into your game: the app page for that game takes over the keyboard keys and the mouse buttons. Alt-Tab out and everything is normal again.
- The window's **X** only closes the window. VerseBind keeps running. Reopen it from the KDE menu or the tray icon. **Quit VerseBind** stops it completely.
- **Ctrl+Shift+Esc** is the emergency stop.
- `versebind check --fix` in Konsole checks the setup and offers fixes. `versebind status` shows what VerseBind sees right now.

## Removing it

```
python3 ~/Downloads/versebind_install_1.5.3.py --uninstall
```

This removes the program, its settings and its log, and puts Ctrl+Shift+Esc back as it was. Your documents and backups in `~/VerseBind` are kept.

## Writing to the mouse's memory

VerseBind can store a button layout, DPI stages and profiles in the Naga's on-board memory. The commands for this were worked out by testing on **one** Razer Naga Left-Handed Edition. **On another model they could damage a profile slot.** So:

- It is **off by default**. Turn it on in **Settings › Mouse (Naga) › Writing to the mouse's memory**, after a warning you have to confirm.
- Even then, VerseBind refuses any mouse whose USB ID isn't `1532:008D`. A second setting, with its own warning, allows other models.
- With writing off, VerseBind still reads the mouse and switches its profile, and it still sets DPI and lighting live (nothing is stored on the mouse).

**Use it at your own risk.** Also note that the libratbag project has said Razer's licence terms stop it from reverse engineering this protocol. This is not legal advice.

## Building from source

The source code is in this repository and in `versebind-1.5.3-source.zip` on the Releases page. `python3 build.py` creates the installer and its launcher in `dist/`. Rebuilding the user documents also needs **pandoc** and **LibreOffice**. The tests are in `tests/` (see `tests/README.md`). Some of them are out of date.

## Questions and problems

- **Issues are open**, but this is a personal project. Answers aren't promised, and VerseBind won't be adapted to every keyboard, mouse or desktop.
- If you open an issue, include the setup check's report: run `versebind check`, then attach `~/.local/state/versebind/check-report.txt`. Also say which distro, desktop, keyboard and mouse you have.
- Forks and adaptations are very welcome. That's the point of sharing it.

## Licence

**MIT**: see [LICENSE](LICENSE). Copyright (c) 2026 Used2BCoder. You can use, change and share it freely. Please keep the copyright line.
The bundled fonts in `src/fonts` keep their own licences (SIL Open Font License, and Apache 2.0 for Syncopate). Their licence files are next to them.

VerseBind is not affiliated with or endorsed by Corsair, Razer, Cloud Imperium Games, KDE or the Bazzite project. Product names belong to their owners.
