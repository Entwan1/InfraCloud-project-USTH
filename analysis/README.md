# analysis

```bash
python3 -m venv analysis/.venv && source analysis/.venv/bin/activate
pip install pandas matplotlib scipy
python3 analysis/analyze.py
```

| File | Role |
| --- | --- |
| `analyze.py` | loads `results/runs.csv` + sar measurements, computes the statistics, calls the plots |
| `sar.py` | reads the sar CSV of a run (`results/raw/<run_id>/<node>/`) |
| `plots.py` | one function per figure |

Output in `analysis/output/`:

| File | Content |
| --- | --- |
| `runs_enriched.csv` | one line per run, Spark + system metrics |
| `summary.csv` | per (app, size, config): mean, standard deviation and 95 % confidence interval of each metric, time relative to C0 |
| `fig1_time_vs_size.png` | execution time vs dataset size |
| `fig2_cpu_vs_size.png` | CPU consumption vs dataset size |
| `fig3_disk_vs_size.png` | disk I/O volume vs dataset size, C0 vs C1 (storage compression) |
| `fig4_network_vs_size.png` | network traffic vs dataset size, C0 vs C2 (shuffle compression) |
| `fig5_compression_ratio.png` | compression ratio of each codec, storage and shuffle |
| `fig6_time_vs_config.png` | execution time of each configuration |
| `fig7_time_vs_workload.png` | time relative to C0 per workload type (negative = faster with compression) |
| `fig8_characterization.png` | CPU / iowait / disk / network profile of the 3 apps without compression |

Figures 5 to 8 use the largest dataset size.

Definitions:
- error bars = 95 % confidence interval over the repetitions (Student's t: very wide with 2 repetitions, t = 12.7; reasonable with 5, t = 2.78)
- execution time = time printed by the app (`RESULT` line), without the JVM startup
- CPU consumption = CPU time of the Spark tasks
- system metrics (sar): CPU percentages averaged over the workers, disk and network volumes summed over all nodes (network = bytes sent); the 3 idle seconds before and after each run are removed
- disk = whole disks only (`vda`, `sda`...), not partitions
