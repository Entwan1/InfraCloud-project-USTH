"""
Measurement campaign, run from the X13: runs every (app, size, configuration, repetition) in a
random order and appends one line per run to results/runs.csv.

  python3 -u experiments/run.py 2>&1 | tee -a results/campaign.log                  # 315 runs, ~7 h
  python3 experiments/run.py --sizes 1 --reps 1 --apps sort --configs C0,C3-zstd     # quick test

The runs already in runs.csv are skipped: after a stop or a crash, run the same command again.
"""

import argparse
import json
import random
import shlex
import subprocess
import time
import urllib.request
from pathlib import Path

RUNS_CSV = Path(__file__).resolve().parent.parent / "results/runs.csv"
RAW = RUNS_CSV.parent / "raw"
SSH_OPTIONS = ["-i", str(Path.home() / ".ssh/usth_ed25519"), "-o", "StrictHostKeyChecking=no"]
# Same IPs as infra/ansible/group_vars/all.yml
NODES = {"master": "10.42.1.10", "worker1": "10.42.1.11", "worker2": "192.168.122.24", "worker3": "192.168.122.25"}
MASTER = NODES["master"]
JAR = "/home/ubuntu/apps/compression-bench.jar"

# Spark class and last argument of each app (SHA-256 rounds per line, see apps/README.md)
APPS = {"sort": ("SortApp", ""), "agg": ("AggApp", "10"), "hash": ("HashApp", "100")}

# Configuration: (storage codec, shuffle codec)
CONFIGS = {"C0": ("none", "none"),
           "C1-lz4": ("lz4", "none"), "C2-lz4": ("none", "lz4"), "C3-lz4": ("lz4", "lz4"),
           "C1-zstd": ("zstd", "none"), "C2-zstd": ("none", "zstd"), "C3-zstd": ("zstd", "zstd")}
# Spark codec used for the shuffle. zstd: Spark's codec without flush(), see apps/src/ZstdNoFlushCodec.java
SHUFFLE_CODECS = {"lz4": "lz4", "zstd": "ZstdNoFlushCodec"}

# On every node before a run: delete the sar files of the previous run (already copied), empty the page
# cache (otherwise HDFS reads the data from RAM), then read the Java / Spark / Hadoop jars back into the
# cache so that starting the JVMs is not counted as disk I/O
BEFORE_RUN = ("rm -rf metrics; sync; echo 3 | sudo tee /proc/sys/vm/drop_caches > /dev/null; "
              "cat /usr/lib/jvm/*/lib/modules /opt/spark-*/jars/* /opt/hadoop-*/share/hadoop/*/*.jar "
              "/opt/hadoop-*/share/hadoop/*/lib/*.jar > /dev/null")


def ssh(ip, command):
    """Runs a command on a VM and returns its output ("bash -l" puts hdfs and spark-submit in the PATH)."""
    result = subprocess.run(["ssh", *SSH_OPTIONS, f"ubuntu@{ip}", "bash -lc " + shlex.quote(command)],
                            capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"{ip}: {command}\n{result.stderr}")
    return result.stdout


def on_all_nodes(command):
    """Runs a command on the 4 nodes at the same time."""
    processes = [subprocess.Popen(["ssh", *SSH_OPTIONS, f"ubuntu@{ip}", command]) for ip in NODES.values()]
    if any([p.wait() for p in processes]):
        raise RuntimeError(f"{command} failed")


def history(path):
    """REST API of the Spark History Server, on master."""
    with urllib.request.urlopen(f"http://{MASTER}:18080/api/v1/{path}") as response:
        return json.load(response)


def make_run_id(app, sf, config, rep):
    return f"{app}_sf{sf}_{config}_r{rep}"


def run_one(app, sf, config, rep):
    run_id = make_run_id(app, sf, config, rep)
    storage, shuffle = CONFIGS[config]
    spark_class, rounds = APPS[app]
    data = f"/bench/sf{sf}/{storage}"
    confs = ""
    if shuffle != "none":      # shuffle compression is off in spark-defaults.conf
        confs = ("--conf spark.shuffle.compress=true --conf spark.shuffle.spill.compress=true "
                 f"--conf spark.io.compression.codec={SHUFFLE_CODECS[shuffle]}")

    ssh(MASTER, "hdfs dfs -rm -r -f /out/result")       # saveAsTextFile fails if the directory exists
    on_all_nodes(f"{BEFORE_RUN}; sar-start {run_id}")
    output = ssh(MASTER, f"spark-submit {confs} --class {spark_class} {JAR} {data} /out/result {storage} {rounds}")
    on_all_nodes(f"sar-stop {run_id}")
    for name, ip in NODES.items():
        node_dir = RAW / run_id / name
        node_dir.mkdir(parents=True, exist_ok=True)
        subprocess.run(["scp", "-q", *SSH_OPTIONS, f"ubuntu@{ip}:metrics/{run_id}/*.csv", node_dir], check=True)

    # The app prints "RESULT app_id=... start_ms=... end_ms=..."
    line = next(l for l in output.splitlines() if l.startswith("RESULT"))
    result = dict(field.split("=") for field in line.split()[1:])

    # Spark metrics, summed over the stages. The History Server lists the app a few seconds after its end.
    while result["app_id"] not in [a["id"] for a in history("applications?status=completed&limit=5")]:
        time.sleep(5)
    stages = history(f"applications/{result['app_id']}/stages")
    cpu_ms = sum(stage["executorCpuTime"] for stage in stages) // 10**6        # ns -> ms
    shuffle_time_ms = (sum(stage["shuffleWriteTime"] for stage in stages) // 10**6       # ns -> ms
                       + sum(stage["shuffleFetchWaitTime"] for stage in stages))         # already in ms
    dataset_bytes = ssh(MASTER, f"hdfs dfs -du -s {data}").split()[0]

    with RUNS_CSV.open("a") as f:
        f.write(f"{run_id},{app},{sf},{config},{rep},{result['start_ms']},{result['end_ms']},"
                f"{cpu_ms},{shuffle_time_ms},{dataset_bytes}\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sizes", default="1,5,10", help="TPC-H scale factors")
    parser.add_argument("--reps", type=int, default=5)
    parser.add_argument("--apps", default=",".join(APPS))
    parser.add_argument("--configs", default=",".join(CONFIGS))
    args = parser.parse_args()

    done = [line.split(",")[0] for line in RUNS_CSV.read_text().splitlines()]
    todo = [(app, sf, config, rep)
            for app in args.apps.split(",")
            for sf in args.sizes.split(",")
            for config in args.configs.split(",")
            for rep in range(1, args.reps + 1)
            if make_run_id(app, sf, config, rep) not in done]
    # Random order: if the cluster gets slower during the campaign, it does not always hit the same configuration
    random.shuffle(todo)

    for i, run in enumerate(todo, 1):
        print(f"[{i}/{len(todo)}] {make_run_id(*run)}")
        run_one(*run)


if __name__ == "__main__":
    main()
