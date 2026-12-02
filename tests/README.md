# VerseBind tests (Claude's side)

Run from the `versebind-src` folder (needs Python with dbus-python, PyGObject; PySide6 for the window shots; Node for the KWin mocks). The source files sit in a `src/` subfolder when building (`build.py` reads `src/`); the project keeps them flat.

| File | What it checks | Run |
|---|---|---|
| test_core.py | Focus, profile, devices, KDE config and settings rules (1a-1); toggle, anti-AFK, settings-range and Test screen rules (1b-1); Naga keypad, scrolling, stuttering button 12, Tab, tilt in the game and on the desktop, terminals, slot warnings, device parts sorted by what they send, and a made-up second keyboard and mouse (2-1, R53): 94 tests | `python3 tests/test_core.py` |
| integration.py + fakes.py | The real engine against fake KWin, notifications, screen saver, ckb-next, game process, light pipes, K100 and Naga (FIFOs, with capability bitmaps) and a recording virtual mouse/keyboards/Naga keypad; take-overs (grabs) recorded to a file: 1a and 1b checks plus 26 Stage 2 checks (108) | `dbus-run-session -- python3 tests/integration.py` |
| kwin_bring_front_mock.js | R52 in the focus script: bring the game forward once after an activity switch, only when the engine says so (9 cases) | `node tests/kwin_bring_front_mock.js` |
| kwin_window_place_mock.js | The focus script's window-position save/restore in a mock KWin (5 cases; from 0.1.5) | `node tests/kwin_window_place_mock.js` |
| kwin_tall_mock.js | Full-height stretch on every page but Status (0.2.15) | `node tests/kwin_tall_mock.js` |
| sleep_wake_test.py + fake_logind.py | Watchdog paused before sleep and restored on wake; delay lock retaken (from 0.1.7) | start a second dbus-daemon, set DBUS_SYSTEM_BUS_ADDRESS to it, then `dbus-run-session -- python3 tests/sleep_wake_test.py` |
| login_activity_test.py + fake_activity_manager.py | Switch back to Main only on the first engine start since login (from 0.1.3) | `dbus-run-session -- python3 tests/login_activity_test.py` |
| shot.py | Renders every window page off-screen to PNGs against the real engine with fakes (dark KDE palette forced) | `QT_QPA_PLATFORM=offscreen dbus-run-session -- python3 tests/shot.py [outdir]` |

Test-only switches in the engine (never set on the PC): `VERSEBIND_DEV_DIR` (fake device nodes), `VERSEBIND_FAKE_UINPUT` (a file that records what the virtual devices send), `VERSEBIND_FAKE_GRAB` (a file that records take-overs of the Naga keypad instead of doing them), `VERSEBIND_INPUT_DEVICES`, `VERSEBIND_TEST_AS_ROOT`.

The KWin mocks, sleep/wake and login-activity tests were not re-run for 0.3 (Stage 2): that code is unchanged, apart from the sleep handler now also letting go of the Naga keypad. Stage 2's window pages were checked by rendering Status, Settings, Keys and buttons and Help off-screen with a canned status.

## 1.2.0 (Mouse control update, Nov 25, 2026)

| File | What it checks | Run |
|---|---|---|
| fake_naga.py | A pretend Naga that answers the Razer feature reports the way the real one did in the Nov 23–25 tests (state in a JSON file). Used by `VERSEBIND_FAKE_NAGA=<file>`. Anything proven only against it is marked UNTESTED in versebind_naga.py | (used by the tests) |
| integration.py | Stage 2 checks redone for VerseBind's layout and the app pages, plus the mouse over USB: integrity check writes the layout (backup first, other profiles never written, names never written), page lighting and DPI on the live profile, put back on the VerseBind profile with the 5 s message, a thumb bound to DPI, the pointer part taken over only while a page binds a pointer button (movement passed on unchanged), Remove Windows profiles, Add a factory profile, the emergency-stop light. 140 pass; the 2 that fail need a system bus (as before) | `dbus-run-session -- python3.12 tests/integration.py` |
| test_check.py | + MouseChecks: KDE acceleration, hidraw access, VerseBind profile, integrity check, OpenRGB (31 tests) | `python3 tests/test_check.py` |
| test_stage3.py | NagaMapper with the pages made from the 1.1.2 settings (scroll, Tab, tilts, blips) | `QT_QPA_PLATFORM=offscreen python3 tests/test_stage3.py` |
| shot120.py | Renders Status, Settings > General / Keyboard / Mouse / Apps / an app page (all four tabs) / Themes, Keys and buttons, Test screen (Mouse tab) and the new Help topics in every theme | `QT_QPA_PLATFORM=offscreen python3 tests/shot120.py OUTDIR [theme ...]` |

test_core.py was already out of date before 1.2.0 (it stops on `MOUSE["other_slots"]`, gone since 1.0); its keypad and slot-warning parts now test classes that 1.2.0 removed (NagaKeypad, SlotWatch).

## 1.5.3 (privacy test, Dec 2, 2026)

| File | What it checks | Run |
|---|---|---|
| test_152.py › Privacy | `test_no_home_paths` (always): no `/home/<name>` path in any shipped file, Word file, PDF or built installer. `test_no_personal_details`: the same files against your own list of strings, one regular expression per line, read from the file named in `VERSEBIND_PRIVACY_PATTERNS` or `~/.config/versebind-dev/personal-patterns.txt`. That file is never shipped; without it the test is skipped with a note. Put your name, user name, hostname and device serials in it before you share a build | `python3 tests/test_152.py` (after `python3 build.py`, so dist/ is scanned too) |
