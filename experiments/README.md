# experiments

`run.py` runs the measurement campaign from the X13 (SSH to the VMs, History Server on master:18080) and
appends one line per run to `results/runs.csv`.

It needs `site.yml` deployed (`sar-start` / `sar-stop` on the VMs, jar on master) and the datasets in HDFS
(`~/apps/get-data.sh <SF>` on master).

```bash
python3 -u experiments/run.py 2>&1 | tee -a results/campaign.log                  # full campaign
python3 experiments/run.py --sizes 1 --reps 1 --apps sort --configs C0,C3-zstd     # quick test
```

Full campaign: 3 apps x 3 sizes (SF1, SF5, SF10) x 7 configurations x 5 repetitions = 315 runs, in a random
order. The runs already in `runs.csv` are skipped: after a stop or a crash, run the same command again.

## Configurations

| Config | HDFS files compressed (input and output) | Shuffle compressed |
| --- | --- | --- |
| `C0` | no | no |
| `C1-<codec>` | yes | no |
| `C2-<codec>` | no | yes |
| `C3-<codec>` | yes | yes |

Codecs: lz4 (fastest, Spark's default shuffle codec) and zstd (best ratio among the codecs Spark
can use for the shuffle), the two ends of the codec micro-benchmark (`apps/README.md`).

## One run

1. On the 4 nodes: empty the page cache, read the jars back into it, `sar-start <run_id>` (one sample per second)
2. `spark-submit` on master. The app prints its Spark id and its start and end times
3. On the 4 nodes: `sar-stop`, then the CSV files are copied to `results/raw/<run_id>/<node>/`
4. Spark metrics of the app from the History Server, one line appended to `results/runs.csv`
