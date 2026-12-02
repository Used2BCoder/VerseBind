#!/bin/bash
# VerseBind emergency stop (Ctrl+Shift+Esc, R30). KDE runs this itself, so it works
# even when VerseBind is frozen. Stops the engine (systemd kills it after 2 s if it
# doesn't stop), closes the window, puts the keyboard in the Desktop profile.
# Stopping the engine also gives the Naga keypad and tilt straight back to the mouse, and the
# Naga's lights pulse red until VerseBind starts again (1.2.0, if "Light by state" is on).
# It does not restart: start VerseBind again from the KDE menu.
D="$HOME/.local/share/versebind"
LOG="$HOME/.local/state/versebind/versebind.log"
mkdir -p "$(dirname "$LOG")"
echo "$(date '+%Y-%m-%d %H:%M:%S')  EMERGENCY STOP (Ctrl+Shift+Esc or the stop button)" >> "$LOG"
systemctl --user stop versebind-engine.service
sh "$D/versebind_desktop_profile.sh"
# 1.5.0: tell the window, so the Hangar theme can flash its hazard stripe red (about 2 s) before it closes.
# Everything is already released by now; the window closes at once in every other theme, and after 3 s at most.
if pkill -USR1 -f versebind_window.py; then
  for _ in $(seq 30); do
    pgrep -f versebind_window.py >/dev/null || break
    sleep 0.1
  done
fi
systemctl --user stop versebind-window.service
pkill -f versebind_window.py
# 1.2.0: the Naga's lights pulse red (light by state; the mouse's live settings, nothing saved)
timeout 4 python3 "$D/versebind_naga.py" estop-light >/dev/null 2>&1
gdbus call --session --dest org.freedesktop.Notifications --object-path /org/freedesktop/Notifications \
  --method org.freedesktop.Notifications.Notify "VerseBind" 0 "versebind" "VerseBind stopped" \
  "Emergency stop: everything released, keyboard back to the Desktop profile. Start VerseBind again from the KDE menu." \
  "[]" "{'urgency': <byte 2>, 'desktop-entry': <'versebind'>}" 8000 >/dev/null 2>&1
echo "$(date '+%Y-%m-%d %H:%M:%S')  Emergency stop finished" >> "$LOG"
exit 0
