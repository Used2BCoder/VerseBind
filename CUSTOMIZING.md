# Where VerseBind is tied to its hardware

VerseBind was built for one PC: Bazzite (KDE Plasma, Wayland), a **Corsair K100 RGB** run by ckb-next, and a
**Razer Naga Left-Handed Edition** (USB `1532:008D`). Everything that depends on that hardware or desktop is in the
four places below, each marked `HARDWARE-SPECIFIC` in the source (search for that word). The rest of VerseBind works
with named actions (sprint, held click, anti-AFK, app pages) and doesn't care which device sent the key.

This is a map for people adapting VerseBind, not a promise that it works elsewhere. The project page
(https://github.com/Used2BCoder/VerseBind) has the full customizing guide.

| # | Where | What it holds | Change it when |
|---|---|---|---|
| 1 | `src/versebind_core.py`, `KEYBOARD` | The keyboard: USB vendor (Corsair `1b1c`), the ckb-next profile names (`Desktop`, `Star Citizen`), the special keys and the spare F keys ckb-next makes them send (NumLk → F15, G3 → F13, G4 → F14, G2 → F16, G5 → F17), and what each special key sends for the Test screen | You have another keyboard, other ckb-next mode names, or other spare keys |
| 2 | `src/versebind_core.py`, `MOUSE`; `src/versebind_naga.py`, `PID` and the layout tables (`THUMB_IDS`, `LAYOUT`, `FACTORY_BUTTONS`) | The mouse: USB ID (`MOUSE["usb"]`, which `versebind_naga.PID` reads), which keys the side keypad and tilt send, the VerseBind profile's place (2, red) and the profile colours; in `versebind_naga.py` the button ids and the layout VerseBind stores on the mouse | You have another Razer mouse (another Naga, say) |
| 3 | `src/versebind_core.py`, `NAGA_BTNS`, `K100_BTNS`, `K100_CKB_KEYS`; `src/versebind_window.py`, `KBD_KEYS` / `KBD_CKB` (class `AppPage`) | The buttons and keys the app pages offer, and the Keyboard page's key list with its ckb-next macro notes | Your devices have other buttons or keys |
| 4 | `src/versebind_focus.js` | The KWin script that tells the engine which window has focus (and places VerseBind's own window) | You use another desktop: GNOME needs a Shell extension, Hyprland and sway their IPC; each must call the engine's D-Bus method `org.versebind.Engine.Report` the same way |

## Writing to the mouse's memory

The commands that store things on the mouse (button layout, DPI stages, polling rate, adding, deleting or resetting
profiles) were reverse-engineered on one Naga Left-Handed Edition and **can damage a profile slot on another
model**. In 1.5.2 they are switched off by default and pass through one gate, `may_write()` in
`src/versebind_naga.py`:

- `mouse_write_memory` (Settings › Mouse (Naga) › *Allow writing to the mouse's memory*, after a warning) turns
  them on;
- even then VerseBind refuses a mouse whose USB product ID isn't `0x008D`, unless `mouse_write_any_model` (a second
  tick box, its own warning) allows it.

Reading the mouse, switching its active profile and the live DPI and lighting (nothing stored) always work. Use the
write commands on another model at your own risk. Note that the libratbag project has said Razer's licence terms
stop it reverse engineering this protocol; this is not legal advice.

## Building

`python3 build.py` (in this folder) writes `dist/versebind_install_<version>.py` and its double-click launcher
`dist/Install VerseBind <version>.desktop`. It needs pandoc and LibreOffice for the user documents (`build_docs.py`).
The tests are in `tests/` (see `tests/README.md`; they were written alongside the build and some are out of date).

## Licence

VerseBind is MIT-licensed (`LICENSE`, Copyright (c) 2026 Used2BCoder). The fonts in `src/fonts` keep their own
licences (SIL Open Font License, and Apache 2.0 for Syncopate), whose files are next to them.
