# VerseBind hardware setup by hand

Use this if a saved profile can't be imported (new mouse, new keyboard, Synapse or ckb-next changed its format). It records every setting VerseBind depends on, as of December 2, 2026 (VerseBind 1.5.3), on the one PC it was built and tested on. If your keyboard, mouse or desktop is different, see CUSTOMIZING.md in the source for the places to change.

## Razer Naga Left-Handed Edition (USB ID 1532:008d)

Since VerseBind 1.2 **VerseBind can set the Naga up itself** over USB: nothing is done in Synapse for Linux. Since
1.5.2 that needs **Settings > Mouse (Naga) > Allow writing to the mouse's memory**, which is **off by default** and
asks you to confirm a warning: the commands were tested only on this model (USB 1532:008D) and could damage a profile
slot on another. VerseBind refuses to write to a mouse with another USB ID unless a second, separate setting allows it.
With writing off, VerseBind still reads the mouse and sends DPI and lighting live, but stores nothing on it.
VerseBind never touches the mouse's other profiles.

### The VerseBind profile (on-board profile 2, red light): the one used on Bazzite
| Control | Setting (VerseBind writes it, when writing is allowed, and checks it at every start: the mouse profile integrity check) |
|---|---|
| Side keypad 1–12 | Keys **F13 to F24** (HID 0x68–0x73) |
| Tilt **left** (physical) | Key HID 0x64 (Linux KEY_102ND, "102nd key") |
| Tilt **right** (physical) | Key HID 0x67 (Linux KEY_KPEQUAL, "keypad =") |
| Wheel, wheel click, left/right buttons | Unchanged (factory) |
| DPI buttons behind the wheel | Factory: next / previous DPI stage (inside the mouse) |
| Button underneath | Factory: next profile. VerseBind switches back to profile 2 while "Keep the mouse on the VerseBind profile" is on |
| DPI stages, polling | From the focused app page (written to profile 2 only when they differ) |
| DPI now, lighting | From the focused app page, sent to the mouse's **live** settings (nothing saved to its memory) |
| Name | Whatever Synapse gave it ("VerseBind"). **VerseBind never writes names**: a name write damaged the record in the Nov 25 test, and Synapse identifies its places by that record |

What each button then does is set on VerseBind's **app pages** (Settings > Apps): the Desktop page everywhere, the
Star Citizen page while the game is focused, and any page you add for another app.

### The other on-board profiles (never touched by VerseBind)
| Place | Light | Use |
|---|---|---|
| 1 | White | Whatever else is stored (on the author's mouse: profiles made with Synapse on Windows) |
| 2 | **Red** | **VerseBind** (the one VerseBind uses) |
| 3, 4, 5 | Green, Blue, Cyan | Whatever else is stored |

The light colour belongs to the place number. VerseBind's Test screen, **Mouse (Naga)** tab, lists the profiles and
runs the mouse self-test. **Settings > Mouse (Naga) > Danger zone** has "Remove other profiles…", "Reset to
factory…" and "Add a factory profile…" (each saves a backup of the mouse first; they need writing to be allowed).

**If Synapse (on Windows) shows a place as "Select a profile"**, pick the right profile in that row's dropdown in
Synapse's On-Board Memory panel.

**Lighting by state** (Settings > Mouse (Naga)): the logo pulses amber while anti-AFK is on; after an emergency stop
every zone pulses red until VerseBind starts again.

## Corsair K100 RGB (ckb-next on Bazzite)

ckb-next calls these "modes"; VerseBind calls them **profiles**. Names must be **exactly** `Desktop` and `Star Citizen`. ckb-next's own automatic switching stays **off** (VerseBind switches with `ckb-next -m "<name>"`).

| Key | Desktop | Star Citizen |
|---|---|---|
| NumLk | Num Lock (normal) | **F15** (held click toggle) |
| G1 | Macro Ctrl+Shift+M (a mute shortcut) | Macro Ctrl+Shift+M |
| G2 | Nothing | Nothing yet; **F16** to give it a job in VerseBind (below) |
| G3 | Nothing | **F13** (sprint toggle) |
| G4 | Nothing | **F14** (anti-AFK toggle) |
| G5 | Nothing | Nothing yet; **F17** to give it a job in VerseBind (below) |
| G6 | Macro Meta+Alt+A (walk through KDE activities) | **Same** as Desktop |
| F10 | Normal | Macro **RIGHT Alt+N** (Call for Landing). Changed from Left Alt on Nov 12: Left Alt + N did not reach the game; Right Alt + N confirmed working in the game |
| Windows key | Normal | **Off** (unbound) |

**Since VerseBind 1.3.0** ckb-next only makes NumLk, G3 and G4 send their spare keys (F15, F13, F14); what they do in each app is set on the app page (Settings > Apps > the app > Keyboard (K100)). The Star Citizen page gives them their usual jobs (held click, sprint, anti-AFK). Since 1.4.0 the keys Sprint holds (Up arrow + Right Shift) and the button Click & Hold holds (left) are chosen there too, next to the key that uses them. Settings > Keyboard (K100) shows what each G key does as read from ckb-next.

**G2 and G5 (one-time, only when you want to use them):** in ckb-next, in **both** profiles, set G2 to send **F16** and G5 to send **F17**. Then press each once with VerseBind running, so it notes they're set up; after that you can choose what they do on each app page. G1, G6 and F10 stay macros the keyboard types by itself; to let VerseBind handle one per app instead, make it send a spare key the same way.

| Lighting | Desktop | Star Citizen |
|---|---|---|
| All keys | White #FFFFFF | Blue #407DFF (and the light bar) |
| Red keys | G1 | F10, apostrophe ('), G1, G2 |
| Dark | — | G5 (G6 any colour) |
| Pipe effects | — | **NumLk = pipe 1, G3 = pipe 2, G4 = pipe 3** (one Pipe animation per key; files /tmp/ckbpipe001–003). VerseBind lights them itself; `versebind check --full` tests them |

## KDE Plasma on Bazzite
| Setting | Must be |
|---|---|
| Shortcuts on F13 to F17 | None. Remove KDE's "Tools" shortcut on F13 (it opened System Settings). |
| Ctrl+Shift+Esc | Custom shortcut (System Settings → Keyboard → Shortcuts → Add New → Command or Script) running a script file (no quotes in the command): `/home/<your user name>/.local/share/versebind/versebind_estop.sh`, VerseBind's emergency stop. The installer re-points an existing shortcut and keeps a backup; on a fresh install set it by hand (rebuild guide 8c). Run `kbuildsycoca6 --noincremental` after changing it. |
| Activities | "Main" and "Gaming" (VerseBind's window opens on Gaming); G6 sends Meta+Alt+A (walk through activities) |
| VerseBind window rule | KWin rule "VerseBind window" (made by the installer): opens on the Gaming activity. The window's position is remembered by VerseBind's KWin script, not the rule |
| Screen lock / power | Autolock off; dim 15 min; screen off and suspend 90 min (VerseBind blocks idle while anti-AFK is on) |
| Mouse settings (Naga) | Pointer speed and acceleration are **yours to choose** since 1.5.0 (System Settings > Mouse & Touchpad > Mouse, for the Naga and for the "VerseBind virtual mouse"; the setup check shows the Naga's for information only). Left-handed off, no middle-click emulation, no scroll-on-button. The pointer's movement goes through VerseBind only while an app page changes the left, right or middle button or the wheel, and then unchanged |

## Linux
| Setting | Must be |
|---|---|
| Groups | Your user in the **input** group (on Bazzite: copy the group into /etc/group first, then `sudo usermod -aG input $USER`, then log out and in) |
| /dev/uinput | Writable by your user (it was, through an ACL, on the author's Nov 2026 install; check on a new install) |
| input-remapper | Stopped and disabled: `sudo systemctl disable --now input-remapper` (a major Bazzite update could turn it back on) |
| ckb-next | Layered package (`rpm-ostree install ckb-next`); daemon enabled: `sudo systemctl enable --now ckb-next-daemon`; `~/.config/autostart/ckb-next.autostart.desktop` runs `ckb-next --background`. Since 1.4.0, if only the daemon is running 30 seconds after login, VerseBind starts ckb-next once (and logs it) |
| PySide6 | Layered package `python3-pyside6` (the Nov 17, 2026 Bazzite update dropped it from the image). Check: `python3 -c "import PySide6"` |
| VerseBind | Installed by `versebind_install_<version>.py` (1.5.3: `versebind_install_1.5.3.py`, kept in one folder with its double-click launcher `Install VerseBind 1.5.3.desktop`; the author keeps them in `~/VerseBind/Version 1.5.3/`) into `~/.local/share/versebind/` (program), `~/.config/versebind/` (settings), `~/.local/state/versebind/` (log, check reports), `~/.local/bin/versebind` (command), `~/VerseBind/Version <version>/User Documentation/` (user documents: PDFs there, Word copies in `docx User Docs/`, Markdown in `md User Docs/` since 1.5.1; the installer asks for the main folder first), `~/.local/state/versebind/k100-keys-seen.json` (which G keys are set up in ckb-next, 1.3.0), `~/VerseBind/Backups/` (full backups, 1.4.0); user services versebind-engine, -window, -failed and -check |
| Naga driver | Bazzite's built-in `razermouse` kernel module; no OpenRazer daemon, no OpenRGB program running. VerseBind talks to the mouse's settings over hidraw; Bazzite's OpenRGB permission rule (`/usr/lib/udev/rules.d/60-openrgb.rules`) gives the access |
| Other anti-AFK tools | Must not run at login (they would fight VerseBind's anti-AFK) |
| Game window | Star Citizen's window class is `starcitizen.exe` (the launcher is `rsi launcher.exe`) |
| Star Citizen | Installed with the Star Citizen LUG helper into ~/Games/star-citizen (no gamescope) |
