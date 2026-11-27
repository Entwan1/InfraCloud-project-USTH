#!/bin/bash
# sar-start <run_id>: records the system activity every second in ~/metrics/<run_id>/sar.bin
# until sar-stop is called. experiments/run.py calls it on every node before each run.
set -eu
dir=$HOME/metrics/$1

# Only one run at a time: a sadc still running was left by an interrupted run
pkill -u "$(id -u)" -x sadc || true
rm -rf "$dir"
mkdir -p "$dir"

# sadc is the collector behind sar. -S XALL adds the per-disk statistics.
nohup /usr/libexec/sysstat/sadc -S XALL 1 "$dir/sar.bin" > /dev/null 2>&1 &

# Fail now (and not at the end of the run) if sadc did not start
sleep 1.5
pgrep -u "$(id -u)" -x sadc > /dev/null
