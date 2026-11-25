# experiments

Measurement campaign. Run it **from the machine hosting master** (it needs SSH access to the VMs and the History Server on master:18080).

| File | Role |
| --- | --- |
| `run.py` | runs every (app × size × configuration × repetition) and writes `results/runs.csv` |
| `cluster.py` | helpers: SSH to the VMs, History Server API |

## Configurations

| Config | Storage compressed (HDFS input + SortApp output) | Shuffle compressed |
| --- | --- | --- |
| `C0` | no | no |
| `C1-<codec>` | yes | no |
| `C2-<codec>` | no | yes |
| `C3-<codec>` | yes | yes |

Codecs: snappy and zstd, so 7 configurations. Parameters (apps, configs, HashApp rounds) are constants at the top of `run.py`.

## Usage

Prerequisites: `site.yml` deployed (it installs `sar-start` / `sar-stop` on the VMs) and the data in HDFS for each size (`~/apps/get-data.sh <SF>` on master). `run.py` checks both before starting.

```bash
python3 experiments/run.py --dry-run                                   # list the runs
python3 experiments/run.py --nodes master,worker1 --sizes 1 --reps 1   # quick test on 2 VMs
python3 experiments/run.py --sizes 5,10 --reps 1 --configs C0,C3-zstd  # calibration: duration per app and size
python3 experiments/run.py --sizes 1,5,10,20 --reps 5                  # full campaign
```

Ctrl-C at any time: running the same command again skips the runs already `ok` in `results/runs.csv` (failed runs are retried). Runs are executed in a shuffled order (always the same). A `spark-submit` still running after 20 min (`SUBMIT_TIMEOUT_S`) is killed and the run marked failed.

## What one run does

Steps 1, 2 and 4 are done on all the nodes at the same time, so their sar recordings start and stop together.

1. Drops the page cache on every node, then reloads Java / Spark / Hadoop into it (so that only the HDFS data is read from disk)
2. `sar-start <run_id>` on every node (one system sample per second)
3. `spark-submit` on master with the configuration's `--conf`, plus `spark.bench.runId=<run_id>` to find the app in the History Server
4. `sar-stop`, sysstat CSV copied to `results/raw/<run_id>/<node>/`
5. Spark metrics of the app from the History Server, one line appended to `results/runs.csv`

## `results/runs.csv`

| Column | Meaning |
| --- | --- |
| `status`, `error` | ok / failed, and why |
| `conf_ok` | the Spark configuration actually applied matches the requested one |
| `wall_ms` | whole `spark-submit`, measured by run.py |
| `app_time_ms` | time printed by the app on its `RESULT` line |
| `executor_run_ms`, `executor_cpu_ms` | run time and CPU time summed over all Spark tasks |
| `input_bytes`, `output_bytes` | read from / written to HDFS |
| `shuffle_read_bytes`, `shuffle_write_bytes` | shuffle volume (compressed size when shuffle compression is on) |
| `shuffle_time_ms` | shuffle write time + time waiting for shuffle data |
| `dataset_bytes`, `sort_output_bytes` | HDFS size of the input, and of the SortApp output |
