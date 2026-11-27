# results

- `runs.csv`: one line per run of the campaign (`experiments/run.py`)
- `raw/<run_id>/<node>/{cpu,mem,disk,net}.csv`: sar samples of each node during the run, one per second
- `codec_bench.csv`: codec micro-benchmark (`CodecBench`, see `apps/README.md`)
- `campaign.log`: console output of the campaign

| `runs.csv` column | Meaning |
| --- | --- |
| `run_id`, `app`, `sf`, `config`, `rep` | app, TPC-H scale factor, configuration, repetition |
| `start_ms`, `end_ms` | start and end of the app (epoch ms, printed by the app, JVM startup not included) |
| `cpu_ms` | CPU time of all the Spark tasks (`executorCpuTime`) |
| `shuffle_time_ms` | shuffle write time + time spent waiting for shuffle data, summed over the tasks |
| `dataset_bytes` | HDFS size of the input dataset |

Tables and figures: `analysis/analyze.py`.
