#!/bin/bash
# sar-start <run_id>: starts the sysstat collection (1 sample/s) for a run.
# Samples go to ~/metrics/<run_id>/sar.bin, converted to CSV by sar-stop.
set -euo pipefail
[ $# -eq 1 ] || { echo "Usage: sar-start <run_id>" >&2; exit 1; }
d=$HOME/metrics/$1

# Start from a clean state: a failed or interrupted attempt may have left its sadc
# running (orphan) and its samples in $d (sadc appends to an existing sar.bin).
# Only one run at a time, so every sadc of this user is a leftover.
pkill -u "$(id -u)" -x sadc || true
rm -rf "$d"
mkdir -p "$d"

# sadc directly (not sar -o): a single process, easy to stop cleanly.
# Its location depends on the distribution / sysstat version.
SADC=""
for p in /usr/lib/sysstat/sadc /usr/libexec/sysstat/sadc /usr/lib64/sa/sadc /usr/lib/sa/sadc; do
    if [ -x "$p" ]; then SADC=$p; break; fi
done
[ -n "$SADC" ] || { echo "sar-start: sadc not found (is sysstat installed?)" >&2; exit 1; }

# XALL = every activity, disks included
nohup "$SADC" -S XALL 1 "$d/sar.bin" </dev/null >"$d/sadc.log" 2>&1 &

# Check that sadc is still running and has created its file
sleep 1.5
if ! pgrep -u "$(id -u)" -x sadc >/dev/null || [ ! -s "$d/sar.bin" ]; then
    echo "sar-start: sadc is not running ($SADC)" >&2
    cat "$d/sadc.log" >&2
    exit 1
fi
