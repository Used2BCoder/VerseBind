# VerseBind 1.5.3: start here

*The Linux tools my keyboard and mouse makers never bothered to write.*

VerseBind gives a **Corsair K100 RGB** keyboard and a **Razer Naga Left-Handed Edition** mouse their Star Citizen binds on Bazzite Linux, the way iCUE and Synapse do on Windows. It also has an anti-AFK feature like Move Mouse. Keys and buttons change **only while Star Citizen is the focused window**. The rest of the time everything works normally.

**Version:** 1.5.3 (build 1.5.3, December 2, 2026)

**Author:** Used2BCoder · **Licence:** MIT (Copyright (c) 2026 Used2BCoder) · **Project page:** https://github.com/Used2BCoder/VerseBind

VerseBind is a personal project, shared as-is with no warranty and no promise of support. It was built for and tested on **one** PC: Bazzite (KDE Plasma, Wayland), a Corsair K100 RGB through ckb-next, and a Razer Naga Left-Handed Edition (USB 1532:008D). On other hardware or desktops it needs adapting; the customizing guide (`CUSTOMIZING.md` in the source) lists the places to change.

## Where things are

Keep the installer (`versebind_install_1.5.3.py`) and its double-click launcher (`Install VerseBind 1.5.3`) together in one folder; this guide uses `~/VerseBind/Version 1.5.3`, as the author does. When you run the installer, it puts these documents in `~/VerseBind/Version 1.5.3/User Documentation` (or under the main folder you choose). The PDFs are in the folder itself; the Word copies are in its **docx User Docs** sub-folder and the Markdown copies in **md User Docs**:

| File | What it is |
|---|---|
| `START HERE - VerseBind 1.5.3` | This page |
| `VerseBind rebuild guide` | The full step-by-step setup for a new or reinstalled Bazzite, with a check at the end of every step |
| `Hardware setup by hand` | Every Naga, K100, KDE and Linux setting VerseBind needs, written out. Use it if a saved profile won't import |
| `Terminal commands` | Every `versebind` command, the same list as Help > Terminal commands, for when the window won't open |

Every document comes as a PDF, a Word file (.docx) and a Markdown file (.md). Open the PDFs in **Okular** on Bazzite, or in any PDF viewer; the .docx files in LibreOffice Writer or Word; the .md files in **KWrite**. The button **Open User Documentation folder** (on each app page's Keyboard part, and at the end of the installer) opens this folder.

## What's new in 1.5.3

- **Privacy clean-up of the tests.** The source's test files no longer hold any of the author's personal details: the
  privacy test reads what to look for from a file kept only on the author's PC
  (`~/.config/versebind-dev/personal-patterns.txt`, or the file named in `VERSEBIND_PRIVACY_PATTERNS`) and skips
  with a note when it isn't there; the ckb-next sample in the keyboard tests uses made-up IDs.
- **Delete page message.** Deleting an app page now points to **Settings › General › Backup and restore** to get it
  back (it used to mention Export, which was replaced by backups in 1.4).
- Nothing else changed from 1.5.2.

## What's new in 1.5.2 (the first public build)

- **Writing to the mouse's memory is off by default.** VerseBind's commands that store things on the Naga (its button
  layout, DPI stages, polling rate, adding, deleting or resetting profiles) were worked out on one Razer Naga
  Left-Handed Edition (USB 1532:008D) and could damage a profile slot on another model. **Settings › Mouse (Naga) ›
  Writing to the mouse's memory** turns them on, after a warning you confirm. VerseBind also refuses to write to a
  mouse whose USB ID isn't 1532:008D, unless a second, separate setting allows it (again after a warning). Use at your
  own risk. With writing off, VerseBind still reads the mouse and sends DPI and lighting live (nothing stored); the
  integrity check reports any difference instead of repairing it, and the Danger zone buttons are greyed out.
  An install that has already written to its mouse (it has mouse backups) keeps writing switched on when it updates.
- **No personal details:** the double-click launcher finds the installer next to itself, so the two work from any
  folder; Help › About names the author (Used2BCoder), the MIT licence and the project page; texts that pointed to a
  private chat now say to keep the report for a help request.
- **"Remove other profiles…"** (was "Remove Windows profiles…") in the Danger zone; other on-board profiles are
  called "Other" on the Test screen.
- **For people adapting it:** every hardware-specific setting is marked *HARDWARE-SPECIFIC* in the source, in four
  places, listed in `CUSTOMIZING.md`; the source comes with the MIT `LICENSE`.

## What was new in 1.5.1

Tweaks to things already there; no new features.

- **Status › Right now:** the first line is now **Application** (VerseBind works with any app, not only games). Every
  app you have a page for has its own line saying whether it's running: the app in use is first (in green), then the
  others, most recently used first; closed ones are greyed. When none is running it says **No active application**.
- **The mouse profile integrity check shows the date with the time** (for example 2026-12-01 14:12): on Status, on
  Settings › Mouse (Naga), in `versebind status` and in the setup check.
- **Backup and restore moved to Settings › General**, because it backs up everything, not just the app pages. All apps
  is back to app pages only.
- **Settings › Keyboard (K100):** the explanation of the G key outlines folds up under a button, **What the G key
  outlines mean**, below the G keys. Click it to open, again to close.
- **Test screen:** **Test the VerseBind bound keys** (with Flash the key lights) is now in the Keyboard test, under K100
  special keys. **Last press** has a title: *Last key or button pressed (mouse or keyboard)*.
- **Settings › Mouse (Naga) › Danger zone:** the three buttons sit at the bottom of the box like the other boxes.
- **Themes:** picking Sci-fi cockpit, Hangar or Black Hole plays its start effect right away. No dark box behind the
  open Settings and Help lists in KDE native, Cosmos and Planetfall (and no dark bar behind the chosen entry in Cosmos
  and Planetfall); in Aurora Drift the box behind Settings now matches the one behind Help. **Widget-like** goes clear
  on Status after 4 seconds without needing a click first, picking it fades the title bar and menu once as a preview,
  and its scroll bar is thin and fades with the frame.
- **Documents:** narrow margins (0.5 inch) in the Word and PDF copies, so less wasted space; START HERE now has a Word
  copy too; the PDFs are in the User Documentation folder itself and the Word and Markdown copies in sub-folders.
- **The app's tooltip** reads *Keybinding and anti-AFK platform*; the button is now **Open User Documentation folder**.

## What was new in 1.5

- **Every theme has something of its own** (Settings › Themes › **Theme effects**, on by default; one tick box turns
  them all off). Nothing moves while Star Citizen is focused, so it never costs the game anything.
  - **KDE native** follows KDE's own colour scheme (light or dark) and accent colour, within about a second.
  - **Gaming:** the window's edge glows in your K100's colour along the top and the Naga's along the bottom.
  - **Sci-fi cockpit:** boots up (panels flicker on with a scan line) every time the window appears; a device that
    drops out flashes **SIGNAL LOST** round its panel (amber **NO SIGNAL FROM ckb-next** if only ckb-next stopped).
  - **Hangar:** blast doors open every time the window appears; an amber beacon turns on the Anti-AFK card while
    anti-AFK is on; the hazard stripe flashes red on an emergency stop.
  - **Cosmos:** the sky follows the time of day (sun 6 AM to 6 PM, moon at night); a saved backup sends a big
    shooting star across. The comet every 9 seconds stays.
  - **Planetfall:** a day on the planet by the session clock (4 hours: 2 of daylight, from sunrise on the left to
    sunset on the right, then 2 of night); shooting stars at night, a UFO by day. The fixed sun on the horizon is gone.
  - **Black Hole:** the disk spins faster and brighter while anti-AFK is on. **Quit VerseBind** pulls the window into
    the black hole; opening it from the tray brings it back out. The ✕ (hide to the tray) has no effect.
  - **Supernova:** each Settings change sends a shock wave from the star, sized by the change; a profile switch, a
    saved backup or a restore flashes the star with two big rings.
  - **Widget-like** (new, the tenth theme): looks like Plasma's own desktop widgets. On the Status page the window is
    see-through between the boxes, and after 4 seconds without a click only the boxes stay; a click on a box brings
    the window back, a click between them goes to whatever is behind.
  - Help › **Themes and their effects** explains them all.
- **Double-click installer.** Next to the installer is **Install VerseBind 1.5.3**: double-click it in Dolphin and it
  installs in its own window, no terminal, and ends with the setup check's result (see *Installing* below).
- **The setup check no longer fails on KDE's pointer acceleration.** It's yours to set (the game has its own
  sensitivity): the check shows your settings for information and always passes that line.
- **Status page:** both session clocks are centred; the **Keyboard** box has shorter lamps and four lines like the
  Mouse box (Status, Keyboard profile, Active app, Lighting: the ckb-next profile's effect in its main colour); the
  Anti-AFK card dims and says "Not allowed in" and the app's name while an app page that doesn't allow anti-AFK is in front.
- **DPI:** the message is simply "MOUSE DPI 1600"; the stage number is gone from the Status page, the live tester and
  the Test screen (the log keeps it).
- **Star Citizen page:** "Anti-AFK is allowed" is always ticked (greyed out).
- **Click again to close:** the K100 / Naga choice and **When it is used…** on app pages close on a second click.
  Greyed-out tick boxes look greyed out in every theme.
- **Number boxes** have arrows in the theme's colour in every theme.
- **Smaller:** Settings › Keyboard (K100) has a heading over the G keys and the outline explanation under them; All
  apps has clearer headings and spacing (Kept in: folder, number of backups, notes on their own lines); "Open
  VerseBind user documentation folder"; the app page's "saved automatically" note says what follows the page; Help ›
  If something goes wrong folds its answers up when you leave it; Help › What a key or button can do has room for
  its name and a blank line between points; the left column is as wide as its longest entry.

## What was new in 1.4

- **Backups in one place.** A **Backup and restore** panel (on Settings › Apps in 1.4 and 1.5; on Settings › General since 1.5.2). A backup is one
  file with everything: every app page (keyboard and mouse parts), VerseBind's own settings, ckb-next's profiles and a
  copy of the newest Naga memory backup. VerseBind makes one by itself a minute after you change something, when
  ckb-next's profiles change, and when a new version first starts (a short message in the window says so; the newest
  10 are kept). **Make a full backup now** makes one any time (never deleted). They're in `~/VerseBind/Backups`.
  **Restore…** asks what to bring back (everything, the keyboard, the mouse, single app pages, VerseBind's settings),
  shows what will change, and backs up how things are now first, so **Undo the last restore** can put it back. The old
  Export / Import buttons (on the Mouse page and each app page) are gone, and so is Duplicate (Add an app › Copy
  settings from does that).
- **Four new things a key or button can do**, on every app page, for the K100 keys and the Naga buttons: hold a key
  until pressed again (auto-run), repeat a key while held, type a sequence of keys with pauses, and one thing on a quick
  tap with another when held. Help › **What a key or button can do** lists every choice.
- **Sprint and Click & Hold are set on the app page.** When a key does *Sprint on / off*, you choose right there which
  keys it holds (Star Citizen: Up arrow + Right Shift, as before); Click & Hold likewise. Settings › Keyboard (K100) no
  longer has "Keys VerseBind sends".
- **Settings › Keyboard (K100)** has a **Keyboard** status box (connected, ckb-next profile, active app, key lights,
  last special key), and shows all six G keys as ckb-next has them (read from ckb-next, never changed), outlined by who
  decides what they do, with a boxed explanation of each outline. The app page's Special keys panel explains its
  outlines the same way.
- **App pages:** a page now opens with neither Keyboard nor Mouse lit (before, Keyboard stayed lit from the page you
  looked at before). On the **Desktop** page, pressing a mouse button no longer selects it (your click on a tile was
  itself a left-button press, so the editor jumped to Left); a line under the tester says so. On other pages, pressing a
  keypad button or tilt still selects it.
- **Test screen:** plainer text at the top; **Flash the key lights** keeps flashing until you click it again (it's lit
  meanwhile, and stops when you leave the Test screen); **Last press** shows the real key or combination, such as
  Shift+A (on screen only, never in the log).
- **Help › If something goes wrong:** larger headings; click one to open its answer, again to close it. **Help › Log
  file** says how big the log gets (1 MB, 3 old logs kept, about 4 MB at most) and what's in it.
- **Smaller:** the left column's Settings and Help lists close when you click Status; "Active app page" is now
  "Active app"; the Pick window gives you 10 seconds and shows its whole message; "Send a Linux test notification in 10
  seconds"; seconds are spelled out everywhere; ADD AND OPEN PAGE moved down a little; the window's short messages
  never cut off a second line.
- **ckb-next at login:** if only ckb-next's background part (its daemon) is running 30 seconds after you log in,
  VerseBind starts ckb-next once and notes it in the log (seen once after booting from another system).
- New terminal commands: `versebind backup`, `versebind backup list`, `versebind backup undo` (and `versebind mouse
  export` / `import` are gone).

## What was new in 1.3

- **Keyboard and Mouse on every app page.** An app page opens on two big choices, **Keyboard (K100)** and
  **Mouse (Naga)**. Mouse has its own tabs underneath: Buttons, DPI and polling, Lighting. **When it is used…** (page
  name, window name, anti-AFK) is a button on the right, because it's for the whole page.
- **The K100 keys per app.** On the Keyboard part you choose the ckb-next profile for that app and what NumLk, G2, G3,
  G4 and G5 do in it, with the same choices as the mouse buttons. G1, G6 and F10 are set in ckb-next and say so. G2 and
  G5 need one step in ckb-next first (Help › Keyboard and ckb-next, and *Hardware setup by hand*).
- **Apps** in the left column opens the **All apps** page (no sub-menu): every app, and Add an app.
- **A new app page started clean** shows every button as "Choose what this button does…"; the second choice under it
  stays greyed until you pick one. The second choice is indented under the first everywhere.
- **Numbers only:** the repeat speed and the DPI stages are small number boxes with "per second" and "DPI" after them.
- **"Changes are saved automatically"** on every app page, at the top and under the settings.
- **Status page:** Device health is gone. The K100 line moved to the bottom of **Keyboard** (was Key lights), switch
  wear moved to the **Mouse** panel, and the three panels share the width. **Last button** now shows every mouse
  button, including the main buttons, the wheel, the DPI buttons and the profile button.
- **Settings › General:** "Show the Anti-AFK badge in the title bar" (on by default; off takes it away completely).
- **Test screen:** G2 and G5 greyed out until they're set up; "Last press" stands out; a large Keyboard / Mouse switch;
  **Flash the key lights** flashes NumLk, G3 and G4 together three times; the mouse's profile table shows every
  profile without scrolling.
- **Planetfall and Supernova:** no dark box behind the open menu.
- **Login check:** it waits for VerseBind to finish connecting to the mouse (about a second) and tries once more before
  showing a notification, which now says what is wrong. Before, it sometimes reported "Naga is on its VerseBind
  profile" as a problem at every boot.
- Help: a new topic, **Keyboard and ckb-next**; Terminal commands no longer shows a box behind a command in a
  sentence.

## The Mouse control update (1.2)

- **VerseBind looks after the Naga itself.** It keeps the mouse on its **red VerseBind profile**, writes its own
  button layout onto that profile, and checks it at every start (the **mouse profile integrity check**). If another
  program (Synapse on Windows, say) changed it, VerseBind puts it back (since 1.5.2 only when writing to the mouse is
  allowed). Only the VerseBind profile is checked; the other profiles are never touched. Before writing anything to the mouse's memory it saves a backup of the mouse.
- **App pages** (Settings > Apps): every Naga button, the DPI stages and the lighting, per app. The **Desktop** page is
  used everywhere; the **Star Citizen** page while the game is focused (it does what 1.1 did: scroll buttons, Tab, a
  held middle click on the tilts). **Add an app** makes a page for another app, copied from a page or clean.
- **DPI and lighting follow the app** that has focus, through the mouse's live settings (nothing saved to its memory).
- **Settings** opens in the left column: General, Keyboard (K100), Mouse (Naga), Apps, Themes. **Help** opens there
  too, with four new topics (Mouse and its profile, App pages, Finding an app's window name, Backing up app settings).
- **Status page:** a **Mouse** panel (mouse profile in its colour, active app page, lighting, last button, DPI), and
  "Mouse profile integrity check" under Right now. If the mouse was on another profile, a yellow message says
  VerseBind switched it back (it closes after 5 seconds).
- **Test screen:** two tabs, Keyboard (K100) and Mouse (Naga). The Mouse tab lists the profiles stored on the mouse
  and runs the **mouse self-test**.
- **Live button tester** on each app page; **lighting by state** (logo pulses amber while anti-AFK is on; every zone
  pulses red after an emergency stop); **export / import** of the app pages for after a reinstall (replaced in 1.4 by Backup and restore).
- The setup check also looks at the Naga's USB access, OpenRGB, the mouse profile and **KDE's pointer acceleration**
  (since 1.5 for information only: set it as you like).

## What you need

- Bazzite (KDE Plasma, Wayland), with **ckb-next** and **python3-pyside6** added (rebuild guide step 3).
- Your user in the **input** group, and input-remapper turned off (rebuild guide step 4).
- KDE activities named **Main** and **Gaming**, and nothing on F13 to F17 (step 5).
- The Naga with a profile in on-board place 2 (red) (step 6). VerseBind sets up the rest once you allow writing to the mouse's memory (Settings › Mouse (Naga), off by default). KDE's pointer acceleration is yours to choose.
- ckb-next profiles named exactly **Desktop** and **Star Citizen** (step 7).

## Installing

**On a fresh Bazzite:** follow the rebuild guide from step 1 to step 9. Installing VerseBind itself is step 8.

**Updating, or reinstalling on a PC that's already set up (the easy way, new in 1.5):**

1. Open **Dolphin** and go to the folder with the installer and its launcher (here: your home folder › **VerseBind** › **Version 1.5.3**).
2. Double-click **Install VerseBind 1.5.3** (the icon with the box and arrow).
3. The first time, KDE may ask whether to run it, because the launcher isn't marked as a program yet. Choose the
   button that **runs** or **executes** it (not "Open"). If it only offers to open the file as text, close that,
   right-click the launcher › **Properties** › **Permissions**, tick **Is executable** (or "Allow executing file as
   program"), click **OK** and double-click it again.
4. A window called **Install VerseBind 1.5.3** shows the install as it runs (about half a minute) and ends with the
   setup check's result: green when all is well. If the check found a problem, click **Fix the problems…**: each fix is
   explained and asks first, and anything that needs your password asks in KDE's normal password box.
5. Click **Close**. **Open User Documentation folder** opens this folder.

The launcher starts the `versebind_install_1.5.3.py` next to it, so keep the two together in one folder.

**The same in Konsole** (as before): run the installer from its version folder:

```
python3 ~/VerseBind/"Version 1.5.3"/versebind_install_1.5.3.py
```

(If you copied the installer into **Downloads** instead: `python3 ~/Downloads/versebind_install_1.5.3.py`.)

Run it as your normal user, never with sudo. Your settings and app pages are kept. In Konsole it first asks where to keep these documents: press Enter for `~/VerseBind`, or type another main folder (the installer puts them in `Version 1.5.3/User Documentation` inside it; the double-click installer uses the folder you chose last time). At the end it runs a setup check. If anything fails, it asks whether to go through the fixes right away; press Enter to do that.

## Everyday use

- VerseBind starts by itself at login. Its window opens on your **Gaming** activity (or waits in the system tray, if you turned that on).
- Click into Star Citizen. The keyboard turns blue and **NumLk** (held click), **G3** (sprint) and **G4** (anti-AFK) work (or whatever the Star Citizen page's Keyboard part says), and the Naga follows the Star Citizen page. Alt-Tab out and everything is normal again.
- **The X** closes only the window (or hides it to the tray). VerseBind keeps running; reopen the window from the KDE menu (**VerseBind**) or the tray icon.
- **Quit VerseBind** (in the window, or the tray icon's menu) stops it completely.
- **Ctrl+Shift+Esc** is the emergency stop. It stops everything at once and puts the keyboard back on its Desktop profile.
- The window's **Help** page explains every bind, the anti-AFK settings, the themes and troubleshooting.

## Commands (in Konsole)

| Command | What it does |
|---|---|
| `versebind status` | What VerseBind sees right now (game, keyboard profile, devices) |
| `versebind start` | Start VerseBind and open its window |
| `versebind window` | Open the window |
| `versebind quit` | Stop VerseBind normally |
| `versebind stop` | Emergency stop (same as Ctrl+Shift+Esc) |
| `versebind check` | Check the PC setup: PASS, FAIL or CHECK BY EYE for every part |
| `versebind check --fix` | Explain each problem and offer the safe fixes, asking first |
| `versebind check --full` | The check, then a guided test of every key and button (about 5 minutes) |
| `versebind log` | The last 40 lines of VerseBind's log |
| `versebind mouse` | The Naga: profiles, integrity check, live DPI and lighting |
| `versebind backup` | Make a full backup now (`versebind backup list` lists them, `versebind backup undo` undoes the last restore) |

The full list is in `Terminal commands`. If `versebind` says "command not found", open a new Konsole window, or use `~/.local/bin/versebind` instead.

## If something stops working

VerseBind checks its own setup at every login. If something broke (often after a Bazzite update), a notification appears with a **Show me how to fix it** button. You can also run `versebind check --fix` yourself at any time. Each failure names the step of the rebuild guide to redo. The report from every check is saved in `~/.local/state/versebind/check-report.txt`.

## Removing VerseBind

```
python3 ~/VerseBind/"Version 1.5.3"/versebind_install_1.5.3.py --uninstall
```

This removes the program, its settings and its log. It puts Ctrl+Shift+Esc back as it was and leaves the keyboard on its Desktop profile. These documents, the mouse backups and VerseBind's full backups (`~/VerseBind/Backups`) are kept.
