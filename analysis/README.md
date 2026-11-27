# analysis

```bash
python3 -m venv analysis/.venv && source analysis/.venv/bin/activate
pip install pandas matplotlib
python3 analysis/analyze.py
```

Output in `analysis/output/`:

| File | Content |
| --- | --- |
| `summary.csv` | per (app, size, configuration): mean and standard deviation of each metric over the repetitions |
| `codecs.csv` | per codec: compression ratio, compression and decompression speed |
| `fig1_time_vs_size.png` | execution time vs dataset size |
| `fig2_cpu_vs_size.png` | CPU consumption vs dataset size |
| `fig3_disk_vs_size.png` | disk I/O volume vs dataset size |
| `fig4_network_vs_size.png` | network traffic vs dataset size |
| `fig5_codecs.png` | compression ratio, compression and decompression speed of each codec |
| `fig6_time_vs_config.png` | execution time vs configuration (largest size) |
| `fig7_time_vs_workload.png` | execution time compared to C0, per workload type (largest size) |
| `fig8_workloads.png` | CPU, disk and network profile of the 3 apps without compression (largest size) |

Metrics of `summary.csv`:
- `time_s`: `end_ms - start_ms`, printed by the app. `time_vs_c0_pct`: compared to the mean time of C0 (same app
  and size).
- `cpu_s`: CPU time of the Spark tasks. Compression and decompression run inside the tasks.
- `cpu_pct`, `disk_*`, `net_*`: sar samples recorded between `start_ms` and `end_ms`. CPU: average of the 3
  workers (master runs no task). Disk: read + write of the whole disks (`vda`, `sda`) of the 4 nodes. Network:
  bytes sent by the 4 nodes, loopback excluded. Throughput (MB/s) = volume / time.
- `shuffle_time_s`: shuffle write time + time spent waiting for shuffle data, summed over the tasks.
- `dataset_gb`: HDFS size of the input.

Error bars: standard deviation over the repetitions.
