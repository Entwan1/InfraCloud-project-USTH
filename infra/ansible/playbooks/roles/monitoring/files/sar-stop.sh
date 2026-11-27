#!/bin/bash
# sar-stop <run_id>: stops the recording started by sar-start and converts it to CSV
# (';' separator, timestamp = epoch seconds UTC).
set -eu
cd "$HOME/metrics/$1"
pkill -u "$(id -u)" -x sadc && sleep 1 || true

sadf -d -U sar.bin -- -u       > cpu.csv    # %user %system %iowait %idle
sadf -d -U sar.bin -- -r       > mem.csv    # memory used, cache
sadf -d -U sar.bin -- -d -p    > disk.csv   # per disk: rkB/s wkB/s %util
sadf -d -U sar.bin -- -n DEV   > net.csv    # per interface: rxkB/s txkB/s
