#!/bin/sh
# VerseBind: systemd gave up restarting the engine (R44: two restarts within a minute).
D="$HOME/.local/share/versebind"
LOG="$HOME/.local/state/versebind/versebind.log"
sh "$D/versebind_desktop_profile.sh"
if systemctl --user is-failed --quiet versebind-engine.service; then
    echo "$(date '+%Y-%m-%d %H:%M:%S')  The engine kept failing; systemd stopped restarting it. Start VerseBind from the KDE menu." >> "$LOG"
    gdbus call --session --dest org.freedesktop.Notifications --object-path /org/freedesktop/Notifications \
      --method org.freedesktop.Notifications.Notify "VerseBind" 0 "versebind" "VerseBind stopped" \
      "It stopped after repeated problems and won't restart on its own. Your keyboard is back in the Desktop profile. Open VerseBind from the KDE menu to start it again." \
      "[]" "{'urgency': <byte 2>, 'desktop-entry': <'versebind'>}" 0 >/dev/null 2>&1
fi
exit 0
