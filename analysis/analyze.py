"""
Campaign analysis: reads results/runs.csv and the sar measurements of results/raw/,
writes the tables and the figures to analysis/output/.

  pip install pandas matplotlib scipy
  python3 analysis/analyze.py
"""

import math
from pathlib import Path

import pandas as pd
from scipy.stats import t

import plots
from sar import run_metrics

REPO = Path(__file__).resolve().parent.parent
RESULTS = REPO / "results"
OUTPUT = REPO / "analysis/output"

METRICS_TO_SUMMARIZE = ["time_s", "cpu_s", "spark_cpu_pct", "shuffle_write_bytes", "dataset_bytes",
           "cpu_busy_pct", "iowait_pct", "disk_gb", "net_gb", "disk_mb_per_s", "net_mb_per_s"]


def load_runs():
    """One line per successful run, with the Spark (runs.csv) and system (sar) metrics."""
    if not (RESULTS / "runs.csv").exists():
        raise SystemExit("No results/runs.csv: run experiments/run.py first")
    runs = pd.read_csv(RESULTS / "runs.csv")
    runs = runs[runs["status"] == "ok"].drop_duplicates("run_id", keep="last")

    system = pd.DataFrame([run_metrics(RESULTS / "raw" / run_id) for run_id in runs["run_id"]])
    runs = pd.concat([runs.reset_index(drop=True), system], axis=1)

    # The time printed by the app, not wall_ms: it excludes the JVM startup,
    # which is the same for every configuration.
    runs["time_s"] = runs["app_time_ms"] / 1000
    runs["cpu_s"] = runs["executor_cpu_ms"] / 1000
    runs["spark_cpu_pct"] = 100 * runs["executor_cpu_ms"] / runs["executor_run_ms"]

    disk_bytes = runs["disk_read_bytes"] + runs["disk_write_bytes"]
    wall_s = runs["wall_ms"] / 1000
    runs["disk_gb"] = disk_bytes / 1e9
    runs["net_gb"] = runs["net_sent_bytes"] / 1e9
    runs["disk_mb_per_s"] = disk_bytes / 1e6 / wall_s
    runs["net_mb_per_s"] = runs["net_sent_bytes"] / 1e6 / wall_s
    return runs


def confidence_interval_95(values):
    """Half-width of the 95 % confidence interval of the mean (Student's t)."""
    n = len(values)
    if n < 2:
        return 0
    return t.ppf(0.975, n - 1) * values.std() / math.sqrt(n)


def summarize(runs):
    """One line per (app, size, config): mean, standard deviation and 95 % CI over the repetitions."""
    rows = []
    for (app, sf, config), group in runs.groupby(["app", "sf", "config"]):
        row = {"app": app, "sf": sf, "config": config, "n": len(group)}
        for metric in METRICS_TO_SUMMARIZE:
            values = group[metric]
            row[f"{metric}_mean"] = values.mean()
            row[f"{metric}_std"] = values.std()
            row[f"{metric}_ci95"] = confidence_interval_95(values)
        rows.append(row)
    summary = pd.DataFrame(rows)

    c0_time = summary[summary["config"] == "C0"].set_index(["app", "sf"])["time_s_mean"]
    summary["time_vs_c0_pct"] = [100 * (row.time_s_mean / c0_time[(row.app, row.sf)] - 1)
                                 for row in summary.itertuples()]
    return summary


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    runs = load_runs()
    summary = summarize(runs)
    runs.to_csv(OUTPUT / "runs_enriched.csv", index=False)
    summary.to_csv(OUTPUT / "summary.csv", index=False)

    plots.plot_vs_size(summary, "time_s", "Execution time (s)",
                       "Execution time vs dataset size", OUTPUT / "fig1_time_vs_size.png")
    plots.plot_vs_size(summary, "cpu_s", "CPU time of the Spark tasks (s)",
                       "CPU consumption vs dataset size", OUTPUT / "fig2_cpu_vs_size.png")
    plots.plot_vs_size(summary, "disk_gb", "Disk read + write, all nodes (GB)",
                       "Disk I/O vs dataset size (storage compression)", OUTPUT / "fig3_disk_vs_size.png",
                       types=("C0", "C1"))
    plots.plot_vs_size(summary, "net_gb", "Network traffic, all nodes (GB)",
                       "Network traffic vs dataset size (shuffle compression)", OUTPUT / "fig4_network_vs_size.png",
                       types=("C0", "C2"))
    plots.plot_compression_ratio(summary, OUTPUT / "fig5_compression_ratio.png")
    plots.plot_time_vs_config(summary, OUTPUT / "fig6_time_vs_config.png")
    plots.plot_time_vs_workload(summary, OUTPUT / "fig7_time_vs_workload.png")
    plots.plot_characterization(summary, OUTPUT / "fig8_characterization.png")

    print(f"{len(runs)} runs analyzed, results in {OUTPUT}")


if __name__ == "__main__":
    main()
