#!/bin/bash
# sar-stop <run_id>: stops the collection and converts the samples to CSV
# (';' separator, timestamp = epoch seconds UTC).
set -euo pipefail
[ $# -eq 1 ] || { echo "Usage: sar-stop <run_id>" >&2; exit 1; }
d=$HOME/metrics/$1
[ -d "$d" ] || { echo "sar-stop: $d does not exist" >&2; exit 1; }

if [ -f "$d/sadc.pid" ]; then
    kill "$(cat "$d/sadc.pid")" 2>/dev/null || true
    rm -f "$d/sadc.pid"
    sleep 1
fi

cd "$d"
[ -s sar.bin ] || { echo "sar-stop: no sar.bin in $d" >&2; cat sadc.log >&2 2>/dev/null; exit 1; }
sadf -d -U sar.bin -- -u        > cpu.csv    # %user %system %iowait %steal %idle
sadf -d -U sar.bin -- -r        > mem.csv    # memory
sadf -d -U sar.bin -- -d -p     > disk.csv   # per disk: rkB/s wkB/s %util ...
sadf -d -U sar.bin -- -n DEV    > net.csv    # per interface: rxkB/s txkB/s ...
sadf -d -U sar.bin -- -b        > io.csv     # global I/O: tps, bread/s, bwrtn/s
