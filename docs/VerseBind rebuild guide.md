# VerseBind rebuild guide

Dec 2, 2026 (VerseBind 1.5.3)

## 1. Before you start

Follow this guide top to bottom to set VerseBind up on Bazzite: the first time, after reinstalling Bazzite, on a new PC, or after a reset of the K100 or the Naga. It describes the setup VerseBind was built on (a Corsair K100 RGB and a Razer Naga Left-Handed Edition); with other hardware, see `CUSTOMIZING.md` in the source first. Expect about 1.5–2 hours, most of it waiting for reboots. Every step ends with a **Check**, so you know it worked before moving on. The setup checker (step 9) points back to these step numbers when something fails.

**Have these on hand:**

- Your **backups**, if you have any (see step 2). With none, you can still do every step by hand from the tables in this guide.
- The newest **installer**, `versebind_install_<version>.py`, and its double-click launcher `Install VerseBind <version>.desktop`, from the project page (https://github.com/Used2BCoder/VerseBind, Releases). Its name carries the version (for example versebind_install_1.5.3.py): use the name of the one you have in the commands below. This guide assumes you keep them in `~/VerseBind/Version <version>/`, as the author does; any folder works.
- A second screen to read this guide on, such as your phone, since you'll reboot several times.

**Order matters.** Do the steps in this order. Some depend on earlier ones: the installer needs PySide6 (step 3) and looks for the Gaming activity (step 5), and the keyboard steps need ckb-next (step 3).

1. Before you start (this section)
2. Find your backups
3. Bazzite: packages, reboot
4. Bazzite: input group and input-remapper
5. KDE: activities and shortcuts
6. Naga mouse
7. K100 keyboard
8. Install VerseBind
9. Check everything

**Terminal basics.** Open **Konsole** from the KDE menu. To paste a command there, use **Ctrl+Shift+V**, then press Enter. A command starting with `sudo` asks for your password; nothing shows while you type it, which is normal. Run every other command **without** sudo.

**How the checks work.** VerseBind checks its own setup in three ways, all with the same list of checks:

- **When you install:** the installer first makes sure the Python parts are there (step 3). After installing, it runs the full setup check. If anything fails, it asks "Go through the problems and fix them now?" and walks you through each fix, asking before each one.
- **Any time, by hand:** in Konsole, `versebind check` gives PASS, FAIL or CHECK BY EYE for every part; `versebind check --fix` explains each problem and offers the safe fixes; `versebind check --full` is a guided test of every key and button (about 5 minutes). The checker runs separately from the app, so it works even when VerseBind's window won't open.
- **At every login:** it runs by itself. If all is well, nothing shows. If something broke (for example after a Bazzite update), a notification appears with a **Show me how to fix it** button, which opens Konsole with the fixer.

Every failure names the step of this guide to redo; step 9 has the full table.

## 2. Find your backups

If VerseBind ran on this PC (or another) before, put back what you saved. If you have nothing saved, every step can be done by hand from the tables in this guide.

| Backup | Normally kept in | Goes back to (on Bazzite) | Used in step |
| --- | --- | --- | --- |
| VerseBind full backups (1.4.0 on: app pages, settings, ckb-next profiles, a copy of the Naga's memory) | `~/VerseBind/Backups/` (copy that folder to a USB stick or cloud storage now and then) | `~/VerseBind/Backups/`, then Settings › General › Backup and restore › Restore… | 8 |
| VerseBind settings on their own | `~/.config/versebind/settings.json` | The same place | 8 |
| ckb-next profiles (Desktop and Star Citizen) | `~/.config/ckb-next/` | The same place | 7 |
| Naga memory backups | `~/.local/share/versebind/naga-backups/` (after an uninstall: `~/VerseBind/Naga backups/`) | Reference only: VerseBind writes its own layout again when writing to the mouse is allowed | 6 |
| KWin focus script, emergency-stop script | Inside VerseBind | Nothing to restore: the installer puts them back; you set the key in step 8 | 8 |
| VerseBind installer | The release you downloaded (installer and its double-click launcher) | Any folder you like, the two files together | 8 |

**Check:** you know where each backup you have is (or that you have none).

## 3. Bazzite: packages

Bazzite's core system is read-only, so two packages are "layered" on top of it with `rpm-ostree`. Layered packages stay through Bazzite updates. You need ckb-next (the K100's software) and PySide6 (the window's toolkit, which the November 17, 2026 update removed from Bazzite).

1. Let Bazzite finish any update it is doing, and reboot if it asks.
2. In Konsole:

```
rpm-ostree install ckb-next python3-pyside6
```

3. Reboot when it finishes: `systemctl reboot`.
4. Turn on ckb-next's background service, which talks to the keyboard:

```
sudo systemctl enable --now ckb-next-daemon
```

**Check:** both commands below print something, and neither says "not found" or "No module":

```
ckb-next --version
python3 -c "import PySide6; print('PySide6 OK')"
```

If `rpm-ostree` says a package is already installed, that's fine: skip to the reboot.

## 4. Bazzite: input group and input-remapper

VerseBind reads the keyboard and mouse and makes its own virtual mouse, so your user must be in the **input** group. On Bazzite the group first has to be copied into `/etc/group`.

1. Copy the group, then add yourself to it:

```
grep -E '^input:' /usr/lib/group | sudo tee -a /etc/group
sudo usermod -aG input $USER
```

2. Turn off input-remapper. It grabs the Naga before VerseBind can, so it must stay off:

```
sudo systemctl disable --now input-remapper
```

3. Reboot: `systemctl reboot`.

**Check:**

- `id` shows `input` in your list of groups.
- `systemctl is-enabled input-remapper` says `disabled` (or that it doesn't exist, which is also fine).

Run the first line only once. If you're not sure whether you already did, `grep '^input:' /etc/group` tells you: if it prints a line, skip the first line and only run `usermod`.

## 5. KDE: activities and shortcuts

VerseBind's window opens on your **Gaming** activity, and the keys VerseBind uses (F13–F17) must not do anything in KDE.

**Activities**

1. Open **System Settings** and search for **Activities**.
2. Make sure there are two activities named exactly **Main** and **Gaming**. Rename the default one to Main if needed, and add Gaming.
3. In System Settings, search for **Shortcuts**, then search the list for **Walk through activities**. Set it to **Meta+Alt+A**, the key combination G6 sends (Meta is the Windows key).

**F13 to F17 free**

1. Still in Shortcuts, search for **Tools**. If an entry uses F13 (often "Launch Tools" or System Settings), select it and remove that shortcut.
2. Do the same for anything else showing F13, F14, F15, F16 or F17.
3. Click **Apply**.

Linux treats F13 as the "Tools" key, so KDE may open System Settings when you press G3 in the game. Clearing it stops that.

**Ctrl+Shift+Esc** (the emergency stop) is set in step 8, after VerseBind is installed, because it runs one of VerseBind's files.

**Check:** switch activities a couple of times with Meta+Alt+A. Step 8's check reports any shortcut left on F13–F17, so you'll find out there if one was missed.

## 6. Naga mouse

The Naga keeps its profiles in its own memory, so a Bazzite reinstall doesn't touch them. Since VerseBind 1.2 the
mouse stays on its **red VerseBind profile** (on-board profile 2) under Linux. VerseBind writes its own button
layout onto that profile (only once you allow writing to the mouse's memory in Settings > Mouse (Naga), which is
off by default and was tested on the Naga Left-Handed Edition only) and keeps the mouse on it; you don't set
anything up in Synapse for Linux. Nothing needs
installing for the Naga on Linux: Bazzite's built-in driver is enough, and OpenRazer isn't used.

**6a. Check the light.** The light should be **red**. Once VerseBind is installed (step 8) it switches the mouse
back to red by itself at every start, after a replug and after sleep, so if it isn't red now, just carry on.

**6b. KDE's pointer settings for the Naga: yours to choose** (since 1.5.0, Nov 29: the game has its own
sensitivity, and the desktop is set the way you like it). VerseBind works with any of them.

1. Open **System Settings > Mouse & Touchpad > Mouse**.
2. At the top, pick the device: **Razer Naga Left Handed Edition**, and (once VerseBind runs, after step 8) the
   **VerseBind virtual mouse**, which carries the pointer while an app page changes a main button or the wheel.
3. Set **Pointer speed** and **Pointer acceleration** as you like them. Leave left-handed mode, middle-click emulation
   and scroll-on-button off.
4. Click **Apply**.

The setup check shows the Naga's settings on its "KDE pointer settings for the Naga" line for information only;
that line always passes.

**6c. Only if the VerseBind profile is gone (mouse reset or a new Naga).** The mouse needs a profile in place 2
(red). Either:

- In Synapse on Windows, save a profile to on-board profile 2 (red); or
- After step 8, in VerseBind: allow writing to the mouse's memory (**Settings > Mouse (Naga)**, read the warning),
  then **Danger zone > Add a factory profile…** until place 2 exists.

You don't need to set any buttons: with writing allowed, at its next start VerseBind runs the **mouse profile
integrity check** and writes its own layout onto profile 2 (a backup of the mouse is saved first, in
`~/.local/share/versebind/naga-backups`). With writing off, the check only reports what differs.

**Check (after step 8):** the setup check's Naga lines pass (`versebind check`), including "Naga is on its VerseBind
profile" and "Naga: mouse profile integrity check".
VerseBind's Test screen, **Mouse (Naga)** tab, shows every keypad button sending F13 to F24 and the tilts sending
"102nd key" and "keypad =" (once VerseBind's layout is on the mouse).

**What VerseBind's layout is** (for reference; VerseBind writes it when allowed and checks it, you never set it by hand):

| Button | The VerseBind profile sends | Then VerseBind turns it into |
| --- | --- | --- |
| Side keypad 1–12 | F13 to F24 | What the focused app's page says (Settings > Apps) |
| Tilt left / right | 102nd key / keypad = (keys the K100 doesn't have) | The same |
| Wheel, wheel click, left and right buttons | Unchanged | Unchanged, unless an app page changes them |
| DPI buttons behind the wheel | DPI up / down (inside the mouse) | The app page's DPI stages |

## 7. K100 keyboard

The K100 needs two ckb-next profiles (ckb-next calls them "modes"), named exactly **Desktop** and **Star Citizen**. VerseBind switches between them by name, so a different spelling breaks the switching.

**7a. Restore the profiles from a backup (quickest).**

1. Quit ckb-next if it's open (right-click its tray icon > Quit), then copy your saved `ckb-next` folder into
   `~/.config/` (a VerseBind full backup also brings them back, in step 8).
2. Start ckb-next again from the KDE menu.
3. In ckb-next's **Settings**, turn on starting ckb-next at login. This adds the autostart entry that runs `ckb-next --background`.

If you have no backup, set the two profiles up by hand in ckb-next using the tables in 7b.

**7b. What the profiles must contain** (also what to check after a restore):

| Key | Desktop | Star Citizen |
| --- | --- | --- |
| NumLk | Normal Num Lock | **F15** (held-click toggle) |
| G1 | Ctrl+Shift+M (a mute shortcut) | Ctrl+Shift+M (a mute shortcut) |
| G2 | Nothing | Nothing yet; **F16** once you give it a job (see 7c) |
| G3 | Nothing | **F13** (sprint toggle) |
| G4 | Nothing | **F14** (anti-AFK toggle) |
| G5 | Nothing | Nothing yet; **F17** once you give it a job (see 7c) |
| G6 | Meta+Alt+A (switch activity) | Meta+Alt+A (switch activity) |
| F10 | Normal F10 | **Right Alt + N** (Call for Landing; Left Alt doesn't reach the game) |
| Windows key | Normal | Off (unbound) |

| Lighting | Desktop | Star Citizen |
| --- | --- | --- |
| Every key | White | Blue #407DFF, light bar too |
| Red keys | G1 | F10, the apostrophe key, G1, G2 |
| Dark keys | None | G5 (G6 any colour) |
| Pipe effects | None | One **Pipe** effect each on NumLk, G3 and G4, numbered 1, 2 and 3 (they become /tmp/ckbpipe001, 002 and 003) |

Since VerseBind 1.3.0, what NumLk (F15), G3 (F13) and G4 (F14) do in a game is set on each app page (Settings > Apps > the app > Keyboard (K100)); ckb-next only makes them send those keys. The table above gives them their usual jobs (held click, sprint, anti-AFK). Since 1.4.0 the keys Sprint holds and the button Click & Hold holds are chosen on the app page too.

**7c. G2 and G5 (only when you want to use them).** In ckb-next, in **both** profiles, set G2 to send **F16** and G5 to send **F17** (Binding > the key > Function keys, or type the key). Then press G2 and G5 once each with VerseBind running: VerseBind notes that they're set up, and you can choose what they do on each app page (Keyboard (K100)). Until then they show "Not set up" there and on the Test screen. G1, G6 and F10 stay macros typed by the keyboard itself; to let VerseBind handle one per app instead, make it send a spare key the same way.

In both profiles, leave ckb-next's own automatic profile switching **off** (no program set to switch to that profile). VerseBind does the switching; the two would fight.

**Check:** in Konsole, switch the profiles by name and watch the keyboard:

```
ckb-next -m "Star Citizen"
ckb-next -m "Desktop"
```

The first turns the keyboard blue with red F10, apostrophe, G1 and G2; the second turns it white with a red G1. If either does nothing, the profile name isn't spelled exactly right. VerseBind lights NumLk, G3 and G4 itself once it's installed.

## 8. Install VerseBind

The installer puts everything inside your home folder and changes nothing in Bazzite's read-only system. It also sets up starting at login, the KDE menu entry, the window rule for the Gaming activity, the KWin focus script and the emergency-stop script.

**8a. Put your settings back first** (skip if you have no backup). The installer keeps settings it finds, so copy your saved `settings.json` into `~/.config/versebind/` (make the folder if it isn't there).

**8b. Run the installer.** Put the version folder `Version 1.5.3` (the installer, its launcher **Install VerseBind 1.5.3** and the source zip) in `~/VerseBind`.

*The easy way (1.5.0 on):* in Dolphin, open `~/VerseBind/Version 1.5.3` and double-click **Install VerseBind 1.5.3**. If KDE asks whether to run it, choose the button that runs (executes) it; if it only opens as text, right-click it › Properties › Permissions › tick **Is executable** › OK, and double-click again. A window shows the install and ends with the setup check's result; **Fix the problems…** goes through any fixes (each asks first; a password is asked in KDE's password box). It keeps the user documents where you chose last time (`~/VerseBind` on a fresh install).

*In Konsole:*

```
python3 ~/VerseBind/"Version 1.5.3"/versebind_install_1.5.3.py
```

(If you only have the installer, copy it into **Downloads** and run `python3 ~/Downloads/versebind_install_1.5.3.py` instead.)

In Konsole it first asks where to keep the user documents (press Enter for ~/VerseBind, or type another main folder; the installer puts them in `Version 1.5.3/User Documentation` inside it), then prints one line per part and runs a setup check. If anything fails, it asks "Go through the problems and fix them now?": press Enter, and it explains each problem and asks before each fix. If it stops with "These Python parts are missing", go back to step 3. The VerseBind window should open on your Gaming activity.

**8c. Set the emergency stop (Ctrl+Shift+Esc).** If the installer printed `Ctrl+Shift+Esc -> NOT FOUND`, which is normal on a fresh install, set it by hand:

1. System Settings > **Keyboard** > **Shortcuts** > **Add New** > **Command or Script**.
2. Command: the path the installer printed, which is `/home/<your user name>/.local/share/versebind/versebind_estop.sh`.
3. Give it the shortcut **Ctrl+Shift+Esc** and click **Apply**.
4. Make sure nothing else uses Ctrl+Shift+Esc; two commands on one key clash.

**Check:**

1. Press **Ctrl+Shift+Esc**. A notification says VerseBind stopped.
2. Start VerseBind again from the KDE menu (**VerseBind**).
3. Run `python3 ~/VerseBind/"Version 1.5.3"/versebind_install_1.5.3.py --check` (or `versebind check` in a new Konsole window). Every line should say **PASS; a CHECK BY EYE line tells you what to look at yourself**.
4. Start Star Citizen and click into the game: the keyboard turns blue, and NumLk, G3 and G4 light red; the Status page's Mouse panel shows the Star Citizen page. Alt-Tab out: it turns white again and the Mouse panel shows the Desktop page.
5. **Put your app pages back** if you have a VerseBind full backup (1.4.0 on): copy it into `~/VerseBind/Backups`, then Settings > General > **Backup and restore** > **Restore…**, choose it, tick **Everything** (or just what you need) and click **Restore what's ticked**. It also puts ckb-next's profiles back. Without a backup, VerseBind starts with a Desktop and a Star Citizen page made from your settings.

If you ever need to remove VerseBind completely: `python3 ~/VerseBind/"Version 1.5.3"/versebind_install_1.5.3.py --uninstall`. That puts Ctrl+Shift+Esc back as it was, leaves the keyboard on its Desktop profile and keeps the mouse backups (in the main documents folder, `~/VerseBind/Naga backups`).

## 9. Check everything

VerseBind is rebuilt when its setup check passes on every line and the game test in step 8 works.

**Run the check:**

```
versebind check
```

If it says "command not found", use `~/.local/bin/versebind check`. Each line says **PASS**, **FAIL** or **CHECK BY EYE**. VerseBind will also run this check by itself at login and after each Bazzite update, and shows a notification only if something fails; its "Show me how to fix it" button opens the fixer.

**If a line fails, redo the step it belongs to:**

| Check says | Redo step |
| --- | --- |
| Python part missing (PySide6, dbus, gi) | 3 |
| ckb-next is running / profile named exactly "Desktop" or "Star Citizen" | 3, then 7 |
| Your user is in the input group | 4 |
| input-remapper is off | 4 |
| No KDE shortcut on F13 to F17 | 5 |
| KDE window rule: VerseBind opens on the Gaming activity | 5, then 8 |
| Naga keypad part found / taken over / settings (USB, hidraw) / OpenRGB / VerseBind profile / integrity check | 6 |
| KDE pointer settings for the Naga (information only, always passes) | 6b, if you want to change them |
| K100: ckb-next virtual keyboard readable | 7 |
| Ctrl+Shift+Esc runs VerseBind's emergency stop | 8c |
| Engine, services, focus script, menu entry, icon or fonts | 8b (run the installer again) |

**Still stuck?** Keep the whole output of `versebind check` and VerseBind's log (in `~/.local/state/versebind/`; the app's Help page shows where it is) for a help request. VerseBind is a personal project shared as-is: answers aren't promised, but the project page (https://github.com/Used2BCoder/VerseBind) is the place to ask.

**When everything passes,** make a fresh full backup (Settings › General › Backup and restore › **Make a full backup now**) and copy `~/VerseBind/Backups` somewhere safe.

**Two more ways to run it** (VerseBind 0.12.0 and later):

- `versebind check --fix` explains each failure step by step and offers the safe, known fixes, asking before each one.
- `versebind check --full` is the final test after a rebuild. It walks you through pressing every K100 key in both profiles, checks the key lights and colours, then Naga buttons 1–12 and both tilts (about 5 minutes). The mouse self-test (profiles, light colours, replug, switch time) is on VerseBind's Test screen, Mouse (Naga) tab. The rebuild is done when it ends with "Everything passes. VerseBind is ready."

The report from every run is in `~/.local/state/versebind/check-report.txt`.
