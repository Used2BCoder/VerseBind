#!/bin/sh
# VerseBind: put the K100 in the Desktop profile (R33).
# Only if ckb-next is already running: calling it otherwise would start ckb-next
# inside VerseBind's service.
if pgrep -x ckb-next >/dev/null 2>&1; then
    timeout 5 ckb-next -m "Desktop" >/dev/null 2>&1
fi
exit 0
