# Customizing VerseBind for your own setup

VerseBind was built for one PC: **Bazzite (KDE Plasma, Wayland)**, a **Corsair K100 RGB** run by ckb-next, and a **Razer Naga Left-Handed Edition** (USB `1532:008D`). This guide is for people who want to adapt it to other hardware or another desktop. It assumes you're comfortable editing Python. It isn't a promise that VerseBind will work once you've changed these things: you'll be testing on your own machine.

`CUSTOMIZING.md` in the source is the short technical map. This guide follows the same four places and says what to change in each.

## How VerseBind is organized

Most of VerseBind doesn't care which device sent a key. The engine works with **named actions**: sprint, click and hold, anti-AFK, the app pages, and so on. The parts tied to particular hardware or a particular desktop are kept in **four places**. Each one is marked with a `HARDWARE-SPECIFIC` comment, so you can find them all with:

```
grep -rn "HARDWARE-SPECIFIC" src/
```

| File | Job |
|---|---|
| `src/versebind_core.py` | Settings, the hardware tables, the rules (what a key does, when) |
| `src/versebind_engine.py` | The background service: reads the devices, sends keys through a virtual keyboard/mouse (uinput), D-Bus |
| `src/versebind_naga.py`, `src/versebind_razer.py` | Talking to the Razer mouse: profiles, DPI, lighting, on-board memory |
| `src/versebind_window.py` | The Qt window (Status, Settings, app pages, Help, Test screen) |
| `src/versebind_focus.js` | The KWin script that reports the focused window |
| `src/versebind_check.py` | The setup check |
| `build.py`, `installer_template.py` | Build the single-file installer |

Settings are kept per user. The engine runs as a systemd **user** service. VerseBind reads input devices through evdev (so your user must be in the `input` group) and sends keys through uinput.

## Before you change anything

1. **Make a backup** of your current VerseBind settings, if you already run it (Settings › General › Backup and restore, or `versebind backup`).
2. **Leave writing to the mouse's memory off** (the default) until everything else works. See the end of this guide.
3. **Find out what your devices actually send.** Run `sudo evtest` (it's in most distros' repositories) and pick your keyboard or mouse. Press each key or button and note its **code** (for example `KEY_F13` is 183). For the USB IDs, run `lsusb`: a line like `ID 1532:008d` is vendor `1532`, product `008d`.

## Place 1: the keyboard (`KEYBOARD` in `src/versebind_core.py`)

This table describes the keyboard, and how its special keys reach VerseBind.

**How it works on the original PC.** ckb-next has two modes. On that PC they're named **Desktop** and **Star Citizen**, after the game VerseBind was first written for. Those names are only examples, and you can change them: they're set once, as `PROFILE_DESKTOP` and `PROFILE_SC` near the top of `versebind_core.py`, and they must match your ckb-next mode names exactly. In the in-app mode, the K100's special keys send spare function keys that no game uses: NumLk sends F15, G3 sends F13, G4 sends F14, G2 sends F16 and G5 sends F17. VerseBind listens for those F keys from the keyboard and turns them into actions. It also switches the ckb-next mode with `ckb-next -m <mode name>`.

**What to change:**

| Entry | What it is | Change it to |
|---|---|---|
| `"vendor"` | USB vendor ID that identifies the keyboard (`1b1c` is Corsair) | Your keyboard's vendor ID from `lsusb` |
| `"name_prefix"` | Or a device name starting with this (ckb-next's virtual keyboard is called `ckb…`) | The start of your keyboard's device name in `evtest` |
| `"profiles"` | The two ckb-next mode names (`PROFILE_DESKTOP`, `PROFILE_SC`, set near the top of the file) | Your mode names, or your software's profile names |
| `"switch_command"` | The command that switches the keyboard's mode | Your keyboard software's command, or remove the switching if it has none |
| `"action_keys"` | Each special key: what it sends, which VerseBind action, and the light pipe that lights it | The keys your keyboard can send. Use spare keys (F13 to F24) so games and the desktop never react to them |
| `"chords"`, `"tiles"` | What the Test screen shows for each special key | Your keys, so the Test screen matches your keyboard |

**Tips:**
- **Any keyboard that can send F13 to F24** (through its own software, or a remapping tool such as keyd) can drive VerseBind the same way. Without ckb-next, there are no per-mode lights or mode switching. Leave the light pipe as `None`.
- Nothing on your desktop should use F13 to F17 as a shortcut (KDE: System Settings › Shortcuts).

## Place 2: the mouse (`MOUSE` in `src/versebind_core.py`, and `src/versebind_naga.py`)

**`MOUSE` in `versebind_core.py`:**

| Entry | What it is |
|---|---|
| `"usb"` | Vendor and product ID: `("1532", "008d")`. `versebind_naga.py` reads `PID` from this |
| `"keypad"` | Side button number → the key code it sends (buttons 1–12 send F13–F24 on the VerseBind profile) |
| `"tilt"` | What the wheel tilt left/right sends (two keys a US keyboard doesn't have) |
| `"keypad_old"` | What the factory layout sends (1–9, 0, -, =), still recognised |
| `"vb_profile"`, `"profile_colours"` | Which on-board slot is VerseBind's (2, red) and each slot's colour |
| `"tab_button"` | The side button that gives Tab in the game |
| `"other_profiles"` | How VerseBind recognises the mouse's other profiles by what they send |

**In `versebind_naga.py`:** `THUMB_IDS`, `LAYOUT` and `FACTORY_BUTTONS` are the Naga's internal button numbers, the layout VerseBind stores on the mouse, and a factory profile's contents. These are only used for writing to the mouse's memory. The Razer vendor ID (`1532`) is `RAZER_VID` in `versebind_razer.py`.

**What to change:**
- **Another Naga or Razer mouse:** set `"usb"` to your mouse's ID. Then use `evtest` to see what each side button sends **on the profile you'll use**, and set `"keypad"` and `"tilt"` to match. The easiest setup is to make your side buttons send F13 to F24 (with Synapse on Windows, or a tool such as OpenRazer/Polychromatic or input-remapper on Linux). Then the existing keypad table works unchanged.
- **A mouse from another maker:** the key handling (Place 2's `keypad` and `tilt`, and Place 3) can still work if its side buttons send keys. The on-board memory, profile and lighting features in `versebind_naga.py` and `versebind_razer.py` are Razer-only and will need to be switched off or replaced.
- **Don't change the layout tables** unless you know your mouse's internal button numbers. They only matter when writing to its memory.

## Place 3: the buttons and keys the app pages offer

**In `src/versebind_core.py`:**

- `NAGA_BTNS`: every mouse button the app pages list, as (id, name, short name). The 12 thumb buttons, tilt, wheel, DPI buttons and the left/right buttons.
- `K100_BTNS`: the keyboard keys an app page can set (NumLk, G2–G5), each with the F key ckb-next makes it send.
- `K100_CKB_KEYS`: keys set inside ckb-next itself (G1, G6, F10). The page shows them but can't change them.

**In `src/versebind_window.py`, class `AppPage`:**

- `KBD_KEYS`: the keys shown on an app page's Keyboard part.
- `KBD_CKB`: the explanation shown for each key that ckb-next handles.

**What to change:** match these lists to your devices. If your mouse has 6 side buttons, list 6. If your keyboard has other macro keys, list those, with the key each one sends (the same keys as in Place 1).

## Place 4: knowing which window has focus (`src/versebind_focus.js`)

VerseBind needs to know which window you're using, so it can switch app pages. On KDE Plasma, this is a **KWin script**. The engine loads it into KWin while it runs and unloads it when it stops.

The script calls the engine's D-Bus method **`org.versebind.Engine.Report`** (service `org.versebind.Engine`, path `/Engine`) with one JSON string, such as:

```json
{"kind": "activated", "w": {"caption": "…", "resourceClass": "…", "resourceName": "…", "pid": 1234}, "load": 1700000000000, "seq": 1}
```

`kind` is `activated` when a window gets focus and `removed` when one closes. `load` is when the script started and `seq` counts up with each report. The script also places VerseBind's own window, which apps can't do themselves on Wayland. That part is optional.

**Other desktops:**
- **GNOME:** write a small GNOME Shell extension that watches `global.display` `notify::focus-window` and calls the same D-Bus method.
- **Hyprland:** listen to the `activewindow` events on Hyprland's event socket (`socat`, or a few lines of Python) and call the method.
- **sway:** subscribe to `window` events with `swaymsg -t subscribe '["window"]'` (or i3ipc-python) and call the method.

The engine matches the **window class** (`resourceClass`) against each app page's window name. On the original PC, the example game page uses `starcitizen.exe` (the `game_class` setting). That's only an example: every page's window name is set in the app, on the page itself. The window's Help › *Finding an app's window name* explains how to find yours.

## Writing to the mouse's memory

The commands that store things on the mouse (button layout, DPI stages, polling rate, adding, deleting or resetting profiles) were worked out by testing on **one** Naga Left-Handed Edition. **They can damage a profile slot on another model.** All of them go through one gate, `may_write()` in `src/versebind_naga.py`:

- It is **off** unless the user turns on **Settings › Mouse (Naga) › Writing to the mouse's memory** (setting `mouse_write_memory`), after a warning.
- Even then, it refuses any mouse whose USB product ID isn't `0x008D` (`TESTED_PID`), unless a second setting, `mouse_write_any_model`, allows it.

Reading the mouse, switching its active profile, and live DPI and lighting (nothing stored) always work.

**If you adapt VerseBind to another Razer mouse, leave writing off.** Get everything else working first. Don't allow any model unless you've checked the protocol for your mouse yourself, and **back up your mouse first** (VerseBind saves a mouse backup before every write). The libratbag project has said Razer's licence terms stop it from reverse engineering this protocol. This is not legal advice.

## Other things you may want to change

- **The example game page:** VerseBind comes with a Desktop page and one example game page, for the game it was first written for. The example page can be changed or deleted (**Delete page…** on the page). Any app or game can have its own page (Settings › Apps › Add an app). The example's defaults are `game_class` and `game_process` near the top of `versebind_core.py`.
- **KDE activities:** at login VerseBind switches back to the activity named in `login_activity` (`Main`), and the setup check looks for one called **Gaming**. Rename your activities to match, or change these.
- **The setup check** (`versebind_check.py`) checks for Bazzite-specific things (rpm-ostree packages, ckb-next, the Naga). On another system, expect it to report some failures that don't matter for you, and adjust it as needed.

## Testing your changes

1. Rebuild the installer with `python3 build.py` and install the result from `dist/` (your settings are kept on update).
2. Use the window's **Test** screen: every key and button you press shows up under **Last press**.
3. `versebind log` shows the last 40 lines of the log. `versebind status` shows what VerseBind sees.
4. Keep **Ctrl+Shift+Esc** (emergency stop) in mind while testing key toggles.

## Sharing your version

VerseBind is MIT-licensed, so you're welcome to fork it and publish your adaptation. Please keep the copyright line in `LICENSE`. If you've adapted it for another keyboard, mouse or desktop, you're welcome to say so in an issue so others can find your fork.
