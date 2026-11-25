"""
Runs the measurement campaign and stores the results in results/.

Run it from the machine hosting master:
  python3 experiments/run.py --dry-run                                  # list the runs
  python3 experiments/run.py --nodes master,worker1 --sizes 1 --reps 1  # test on 2 VMs
  python3 experiments/run.py --sizes 10 --reps 1 --configs C0,C3-zstd   # calibration
  python3 experiments/run.py --sizes 1,5,10 --reps 5                    # full campaign

Ctrl-C at any time: running the same command again resumes where it stopped.
"""

import argparse
import csv
import json
import random
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from cluster import copy_from, find_spark_app, history_api, read_nodes, ssh

RESULTS = Path(__file__).resolve().parent.parent / "results"
RUNS_CSV = RESULTS / "runs.csv"

JAR = "/home/ubuntu/apps/compression-bench.jar"
APPS = {"sort": "SortApp", "hash": "HashApp", "agg": "AggApp"}
HASH_ROUNDS = 100           # SHA-256 rounds per line: CPU-bound
AGG_ROUNDS = 10             # a few rounds: balanced (see apps/README.md)
OUTPUT = "/out/result"       # written by every app, deleted before each run

CONFIGS = [
    ("C0", "none", "none"),
    ("C1-snappy", "snappy", "none"), ("C2-snappy", "none", "snappy"), ("C3-snappy", "snappy", "snappy"),
    ("C1-zstd", "zstd", "none"), ("C2-zstd", "none", "zstd"), ("C3-zstd", "zstd", "zstd"),
]

IDLE_MARGIN_S = 3            # removed again by analysis/sar.py
PAUSE_BETWEEN_RUNS_S = 5
SUBMIT_TIMEOUT_S = 1200      # a stuck run is killed and marked failed, the campaign goes on

# Drop the page cache, otherwise HDFS reads the data back from RAM after the first run.
# Then read Java, Spark and Hadoop again to put them back in the cache: otherwise the
# JVM startup reads ~700 MB of jars from disk and skews the measured I/O volume.
DROP_CACHES_AND_WARM_JARS = (
    "sync && echo 3 | sudo tee /proc/sys/vm/drop_caches > /dev/null; "
    "cat /usr/lib/jvm/*/lib/modules /opt/spark-*/jars/* /opt/hadoop-*/share/hadoop/*/*.jar "
    "/opt/hadoop-*/share/hadoop/*/lib/*.jar > /dev/null 2>&1; true")

COLUMNS = ["run_id", "status", "error", "app", "sf", "config", "storage_codec", "shuffle_codec", "rep",
           "app_id", "conf_ok", "wall_ms", "app_time_ms", "executor_run_ms", "executor_cpu_ms",
           "input_bytes", "output_bytes", "shuffle_read_bytes", "shuffle_write_bytes", "shuffle_time_ms",
           "dataset_bytes", "output_size_bytes"]


def make_run_id(app, sf, config, rep):
    return f"{app}_sf{sf}_{config}_r{rep}"


def ns_to_ms(ns):
    return round(ns / 1e6)


def spark_confs(run_id, storage, shuffle):
    compress_shuffle = "true" if shuffle != "none" else "false"
    confs = {
        "spark.bench.runId": run_id,
        "spark.shuffle.compress": compress_shuffle,
        "spark.shuffle.spill.compress": compress_shuffle,
    }
    if shuffle != "none":
        confs["spark.io.compression.codec"] = shuffle
    return confs


def spark_submit_command(app, sf, storage, confs):
    input_dir = f"/bench/sf{sf}/{storage}"
    # The storage codec is also the codec of the files written by the app
    app_args = {"sort": f"{input_dir} {OUTPUT} {storage}",
                "hash": f"{input_dir} {OUTPUT} {storage} {HASH_ROUNDS}",
                "agg": f"{input_dir} {OUTPUT} {storage} {AGG_ROUNDS}"}[app]
    options = " ".join(f"--conf {key}={value}" for key, value in confs.items())
    return f"spark-submit {options} --class {APPS[app]} {JAR} {app_args}"


def parse_app_time_ms(stdout):
    """The apps print a line like 'RESULT app=sort input=... time_ms=12345'."""
    for line in stdout.splitlines():
        if line.startswith("RESULT"):
            return int(line.split("time_ms=")[1])
    return ""


def hdfs_size(master_ip, path):
    return int(ssh(master_ip, f"hdfs dfs -du -s {path}").stdout.split()[0])


def on_all_nodes(nodes, function):
    """Calls function(name, ip) for every node at the same time, re-raises the first error."""
    with ThreadPoolExecutor(len(nodes)) as pool:
        futures = [pool.submit(function, name, ip) for name, ip in nodes.items()]
        for future in futures:
            future.result()


# Every step is done on all the nodes at the same time, so that the sar recordings
# of the nodes start and stop together (only IDLE_MARGIN_S of idle time on each side).
def start_monitoring(nodes, run_id):
    on_all_nodes(nodes, lambda name, ip: ssh(ip, DROP_CACHES_AND_WARM_JARS))
    on_all_nodes(nodes, lambda name, ip: ssh(ip, f"sar-start {run_id}"))


def stop_monitoring(nodes, run_id, raw_dir):
    """Stops sar and copies its CSV files to raw_dir/<node>/."""
    on_all_nodes(nodes, lambda name, ip: ssh(ip, f"sar-stop {run_id}"))

    def collect(name, ip):
        copy_from(ip, f"metrics/{run_id}", raw_dir / name)
        ssh(ip, f"rm -rf metrics/{run_id}")
    on_all_nodes(nodes, collect)


def spark_metrics(master_ip, run_id, confs, raw_dir):
    spark_app, properties = find_spark_app(master_ip, run_id)
    stages = history_api(master_ip, f"applications/{spark_app['id']}/stages")
    (raw_dir / "stages.json").write_text(json.dumps(stages, indent=1))

    def total(metric):
        return sum(stage.get(metric) or 0 for stage in stages)

    return {
        "app_id": spark_app["id"],
        "conf_ok": all(properties.get(key) == value for key, value in confs.items()),
        "executor_run_ms": total("executorRunTime"),
        "executor_cpu_ms": ns_to_ms(total("executorCpuTime")),
        "input_bytes": total("inputBytes"),
        "output_bytes": total("outputBytes"),
        "shuffle_read_bytes": total("shuffleReadBytes"),
        "shuffle_write_bytes": total("shuffleWriteBytes"),
        "shuffle_time_ms": ns_to_ms(total("shuffleWriteTime")) + total("shuffleFetchWaitTime"),
    }


def run_one(nodes, app, sf, config, storage, shuffle, rep):
    run_id = make_run_id(app, sf, config, rep)
    master = nodes["master"]
    raw_dir = RESULTS / "raw" / run_id
    shutil.rmtree(raw_dir, ignore_errors=True)
    raw_dir.mkdir(parents=True)

    confs = spark_confs(run_id, storage, shuffle)
    command = spark_submit_command(app, sf, storage, confs)
    ssh(master, f"hdfs dfs -rm -r -f -skipTrash {OUTPUT}")   # saveAsTextFile fails if it exists

    start_monitoring(nodes, run_id)
    time.sleep(IDLE_MARGIN_S)
    start = time.time()
    result = ssh(master, f"timeout {SUBMIT_TIMEOUT_S} {command}", check=False)
    wall_ms = round((time.time() - start) * 1000)
    time.sleep(IDLE_MARGIN_S)
    stop_monitoring(nodes, run_id, raw_dir)

    (raw_dir / "submit.log").write_text(command + "\n\n" + result.stdout + "\n" + result.stderr)
    if result.returncode == 124:     # exit code of timeout
        raise RuntimeError(f"spark-submit killed after {SUBMIT_TIMEOUT_S} s, see {raw_dir / 'submit.log'}")
    if result.returncode != 0:
        raise RuntimeError(f"spark-submit failed, see {raw_dir / 'submit.log'}")

    row = {
        "run_id": run_id, "status": "ok", "app": app, "sf": sf, "config": config,
        "storage_codec": storage, "shuffle_codec": shuffle, "rep": rep,
        "wall_ms": wall_ms,
        "app_time_ms": parse_app_time_ms(result.stdout),
        **spark_metrics(master, run_id, confs, raw_dir),
        "dataset_bytes": hdfs_size(master, f"/bench/sf{sf}/{storage}"),
    }
    row["output_size_bytes"] = hdfs_size(master, OUTPUT)
    return row


def runs_already_done():
    if not RUNS_CSV.exists():
        return set()
    with RUNS_CSV.open() as f:
        return {row["run_id"] for row in csv.DictReader(f) if row["status"] == "ok"}


def save_row(row):
    # Keep the columns of an existing file, so a runs.csv started with an older
    # version of this script stays consistent.
    if RUNS_CSV.exists():
        with RUNS_CSV.open() as f:
            columns = next(csv.reader(f))
    else:
        columns = COLUMNS
    with RUNS_CSV.open("a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns, restval="", extrasaction="ignore")
        if f.tell() == 0:
            writer.writeheader()
        writer.writerow(row)


def check_ready(nodes, sizes):
    for ip in nodes.values():
        ssh(ip, "command -v sar-start")
    ssh(nodes["master"], f"test -f {JAR}")
    for sf in sizes:
        for codec in ["none", "snappy", "zstd"]:
            ssh(nodes["master"], f"hdfs dfs -test -d /bench/sf{sf}/{codec}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--nodes", help="e.g. master,worker1 (default: every VM of group_vars/all.yml)")
    parser.add_argument("--sizes", default="1", help="TPC-H scale factors, e.g. 1,5,10,20")
    parser.add_argument("--reps", type=int, default=5, help="repetitions of each run")
    parser.add_argument("--apps", default=",".join(APPS), help="subset of the apps, e.g. sort,hash")
    parser.add_argument("--configs", default=",".join(c[0] for c in CONFIGS),
                        help="subset of the configurations, e.g. C0,C3-zstd")
    parser.add_argument("--dry-run", action="store_true", help="list the runs without running them")
    args = parser.parse_args()

    nodes = read_nodes()
    if args.nodes:
        nodes = {name: nodes[name] for name in args.nodes.split(",")}
    sizes = args.sizes.split(",")
    apps = args.apps.split(",")
    configs = [c for c in CONFIGS if c[0] in args.configs.split(",")]
    unknown = (set(apps) - set(APPS)) | (set(args.configs.split(",")) - {c[0] for c in CONFIGS})
    if unknown:
        parser.error(f"unknown app or configuration: {', '.join(sorted(unknown))}")

    done = runs_already_done()
    todo = [(app, sf, config, storage, shuffle, rep)
            for app in apps
            for sf in sizes
            for config, storage, shuffle in configs
            for rep in range(1, args.reps + 1)
            if make_run_id(app, sf, config, rep) not in done]
    # Random order: a drift of the network or of a machine during the campaign
    # doesn't always penalize the same configuration
    random.shuffle(todo)

    print(f"{len(todo)} runs to do ({len(done)} already done) on {', '.join(nodes)}")
    if args.dry_run:
        for app, sf, config, _, _, rep in todo:
            print(" ", make_run_id(app, sf, config, rep))
        return

    check_ready(nodes, sizes)
    RESULTS.mkdir(exist_ok=True)
    for i, (app, sf, config, storage, shuffle, rep) in enumerate(todo, 1):
        run_id = make_run_id(app, sf, config, rep)
        print(f"[{i}/{len(todo)}] {run_id} ...", end=" ", flush=True)
        try:
            row = run_one(nodes, app, sf, config, storage, shuffle, rep)
            warning = "" if row["conf_ok"] else " WARNING: different Spark config"
            print(f"ok ({row['wall_ms'] / 1000:.0f} s){warning}")
        except Exception as error:
            row = {"run_id": run_id, "status": "failed", "error": str(error),
                   "app": app, "sf": sf, "config": config, "rep": rep}
            print(f"FAILED: {error}")
        save_row(row)
        time.sleep(PAUSE_BETWEEN_RUNS_S)


if __name__ == "__main__":
    main()
