"""
Tables and figures of the report, from results/runs.csv, the sar files of results/raw/
and results/codec_bench.csv. Written to analysis/output/.

  python3 analysis/analyze.py     (needs pandas and matplotlib)
"""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

RESULTS = Path(__file__).resolve().parent.parent / "results"
OUTPUT = Path(__file__).resolve().parent / "output"
APPS = {"sort": "SortApp (I/O-bound)", "agg": "AggApp (balanced)", "hash": "HashApp (CPU-bound)"}
CONFIGS = ["C0", "C1-lz4", "C2-lz4", "C3-lz4", "C1-zstd", "C2-zstd", "C3-zstd"]
WORKERS = ["worker1", "worker2", "worker3"]
METRICS = ["time_s", "time_vs_c0_pct", "cpu_s", "cpu_pct", "disk_gb", "disk_mb_s", "net_gb", "net_mb_s",
           "shuffle_time_s", "dataset_gb"]


def sar(run, node, name):
    """sar samples (one per second) of one node, recorded while the app was running."""
    df = pd.read_csv(RESULTS / "raw" / run.run_id / node / f"{name}.csv", sep=";")
    return df[(df.timestamp >= run.start_ms / 1000) & (df.timestamp <= run.end_ms / 1000)]


def system_metrics(run):
    """CPU use of the workers (%), disk and network volumes of the 4 nodes (GB)."""
    disk_kb = net_kb = 0
    for node in ["master"] + WORKERS:
        disk = sar(run, node, "disk")
        disk = disk[disk.DEV.str.fullmatch("[vs]d[a-z]")]    # whole disks: a partition is counted in its disk
        net = sar(run, node, "net")
        net = net[net.IFACE != "lo"]
        # kB/s x interval (s) = kB. Network: bytes sent only, every byte sent is received by another node
        disk_kb += ((disk["rkB/s"] + disk["wkB/s"]) * disk.interval).sum()
        net_kb += (net["txkB/s"] * net.interval).sum()
    # Workers only: master runs no Spark task
    cpu_pct = sum(100 - sar(run, w, "cpu")["%idle"].mean() for w in WORKERS) / len(WORKERS)
    return pd.Series({"cpu_pct": cpu_pct, "disk_gb": disk_kb * 1024 / 1e9, "net_gb": net_kb * 1024 / 1e9})


def load_runs():
    runs = pd.read_csv(RESULTS / "runs.csv")
    runs = runs.join(runs.apply(system_metrics, axis=1))
    runs["time_s"] = (runs.end_ms - runs.start_ms) / 1000
    runs["cpu_s"] = runs.cpu_ms / 1000
    runs["disk_mb_s"] = runs.disk_gb * 1000 / runs.time_s
    runs["net_mb_s"] = runs.net_gb * 1000 / runs.time_s
    runs["shuffle_time_s"] = runs.shuffle_time_ms / 1000
    runs["dataset_gb"] = runs.dataset_bytes / 1e9
    # Time of each run compared to the mean time of C0 for the same app and size
    c0_time = runs[runs.config == "C0"].groupby(["app", "sf"]).time_s.mean().rename("c0_time_s")
    runs = runs.join(c0_time, on=["app", "sf"])
    runs["time_vs_c0_pct"] = 100 * (runs.time_s / runs.c0_time_s - 1)
    return runs


def mean_std(df, keys, metrics):
    """Mean and standard deviation of each metric over the repetitions."""
    table = df.groupby(keys)[metrics].agg(["mean", "std"])
    table.columns = [f"{metric}_{stat}" for metric, stat in table.columns]
    return table.reset_index()


def save(fig, name):
    fig.tight_layout()
    fig.savefig(OUTPUT / name, dpi=120)
    plt.close(fig)


def plot_vs_size(summary, metric, ylabel, name):
    """Figures 1 to 4: one panel per (codec, app), one curve per configuration."""
    fig, axes = plt.subplots(2, 3, figsize=(15, 8))
    for row, codec in enumerate(["lz4", "zstd"]):
        for col, app in enumerate(APPS):
            ax = axes[row, col]
            for config in ["C0", f"C1-{codec}", f"C2-{codec}", f"C3-{codec}"]:
                d = summary[(summary.app == app) & (summary.config == config)]
                ax.errorbar(d.sf, d[f"{metric}_mean"], yerr=d[f"{metric}_std"], marker="o", capsize=3, label=config)
            ax.set(title=f"{APPS[app]}, {codec}", xlabel="Dataset size (TPC-H scale factor)", ylabel=ylabel,
                   xticks=[1, 5, 10])
            ax.set_ylim(bottom=0)
            ax.grid(alpha=0.3)
            ax.legend()
    fig.suptitle(f"{ylabel} vs dataset size\nC1 = storage compressed, C2 = shuffle compressed, C3 = both. "
                 "Error bars: standard deviation over the repetitions")
    save(fig, name)


def plot_codecs(name):
    """Figure 5: compression ratio and speed of each codec (micro-benchmark), mean over the runs."""
    bench = pd.read_csv(RESULTS / "codec_bench.csv")
    bench["ratio"] = bench.input_bytes / bench.compressed_bytes
    bench["compress_mb_s"] = bench.input_bytes / 1000 / bench.compress_ms        # bytes/ms / 1000 = MB/s
    bench["decompress_mb_s"] = bench.input_bytes / 1000 / bench.decompress_ms
    codecs = mean_std(bench, ["codec"], ["ratio", "compress_mb_s", "decompress_mb_s"])
    codecs.round(2).to_csv(OUTPUT / "codecs.csv", index=False)

    fig, axes = plt.subplots(1, 3, figsize=(14, 4))
    titles = {"ratio": "Compression ratio (original / compressed)", "compress_mb_s": "Compression speed (MB/s)",
              "decompress_mb_s": "Decompression speed (MB/s)"}
    for ax, (metric, title) in zip(axes, titles.items()):
        bars = ax.bar(codecs.codec, codecs[f"{metric}_mean"], yerr=codecs[f"{metric}_std"], capsize=3)
        ax.bar_label(bars, fmt="%.1f")
        ax.set_title(title)
    fig.suptitle("Codec micro-benchmark: 64 MB of lineitem, in memory, one thread "
                 "(error bars: standard deviation over the runs)")
    save(fig, name)


def plot_time_vs_config(summary, name):
    """Figure 6: execution time of each configuration, at the largest size."""
    largest = summary[summary.sf == summary.sf.max()]
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.5))
    for ax, app in zip(axes, APPS):
        d = largest[largest.app == app].set_index("config").loc[CONFIGS]
        ax.bar(CONFIGS, d.time_s_mean, yerr=d.time_s_std, capsize=3,
               color=["grey"] + ["tab:blue"] * 3 + ["tab:red"] * 3)
        ax.set(title=APPS[app], ylabel="Execution time (s)")
        ax.tick_params(axis="x", rotation=45)
    fig.suptitle(f"Execution time per configuration, SF{summary.sf.max()} (error bars: standard deviation)")
    save(fig, name)


def plot_time_vs_workload(summary, name):
    """Figure 7: execution time compared to C0, per workload type, at the largest size."""
    largest = summary[summary.sf == summary.sf.max()]
    mean = largest.pivot(index="app", columns="config", values="time_vs_c0_pct_mean").loc[list(APPS), CONFIGS[1:]]
    std = largest.pivot(index="app", columns="config", values="time_vs_c0_pct_std").loc[list(APPS), CONFIGS[1:]]
    fig, ax = plt.subplots(figsize=(11, 4.5))
    mean.plot.bar(yerr=std, capsize=2, ax=ax)
    ax.axhline(0, color="black", linewidth=0.8)
    ax.set_xticklabels(list(APPS.values()), rotation=0)
    ax.set(xlabel="", ylabel="Execution time vs C0 (%)\nnegative = faster",
           title=f"Effect of compression per workload type, SF{summary.sf.max()} (error bars: standard deviation)")
    save(fig, name)


def plot_workloads(summary, name):
    """Figure 8: CPU, disk and network profile of the 3 apps without compression, at the largest size."""
    c0 = summary[(summary.sf == summary.sf.max()) & (summary.config == "C0")].set_index("app").loc[list(APPS)]
    fig, axes = plt.subplots(1, 3, figsize=(13, 4))
    titles = {"cpu_pct": "CPU use of the workers (%)", "disk_mb_s": "Disk throughput, 4 nodes (MB/s)",
              "net_mb_s": "Network throughput, 4 nodes (MB/s)"}
    for ax, (metric, title) in zip(axes, titles.items()):
        ax.bar(["Sort", "Agg", "Hash"], c0[f"{metric}_mean"], yerr=c0[f"{metric}_std"], capsize=3)
        ax.set_title(title)
    fig.suptitle(f"Workload characterization: C0 (no compression), SF{summary.sf.max()}")
    save(fig, name)


def main():
    OUTPUT.mkdir(exist_ok=True)
    summary = mean_std(load_runs(), ["app", "sf", "config"], METRICS)
    summary.round(3).to_csv(OUTPUT / "summary.csv", index=False)

    plot_vs_size(summary, "time_s", "Execution time (s)", "fig1_time_vs_size.png")
    plot_vs_size(summary, "cpu_s", "CPU time of the Spark tasks (s)", "fig2_cpu_vs_size.png")
    plot_vs_size(summary, "disk_gb", "Disk read + write, 4 nodes (GB)", "fig3_disk_vs_size.png")
    plot_vs_size(summary, "net_gb", "Network traffic, 4 nodes (GB)", "fig4_network_vs_size.png")
    plot_codecs("fig5_codecs.png")
    plot_time_vs_config(summary, "fig6_time_vs_config.png")
    plot_time_vs_workload(summary, "fig7_time_vs_workload.png")
    plot_workloads(summary, "fig8_workloads.png")


if __name__ == "__main__":
    main()
