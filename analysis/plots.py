"""Figures of the report. Each function takes the summary table (see analyze.py) and writes a PNG"""

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

APPS = ["sort", "joinagg", "hash"]
APP_NAMES = {"sort": "SortApp (I/O-bound)", "joinagg": "JoinAggApp (balanced)", "hash": "HashApp (CPU-bound)"}
CONFIGS = ["C0", "C1-snappy", "C2-snappy", "C3-snappy", "C1-zstd", "C2-zstd", "C3-zstd"]
COMPRESSED_CONFIGS = [c for c in CONFIGS if c != "C0"]

# Below this, the ratio is meaningless: the codec headers weigh more than the data (HashApp)
MIN_SHUFFLE_FOR_RATIO_BYTES = 10e6

# Color = codec, marker = type of compression
COLORS = {"none": "grey", "snappy": "tab:blue", "zstd": "tab:red"}
MARKERS = {"C0": "o", "C1": "s", "C2": "^", "C3": "D"}


def codec(config):
    return config.split("-")[1] if "-" in config else "none"


def config_type(config):
    return config.split("-")[0]


def at_largest_size(summary):
    return summary[summary["sf"] == summary["sf"].max()]


def value_of(summary, app, config, column):
    """Value of one (app, config) line, NaN if that config was not run (partial campaign)."""
    rows = summary[(summary["app"] == app) & (summary["config"] == config)][column]
    return rows.iloc[0] if len(rows) else float("nan")


def plot_vs_size(summary, metric, ylabel, title, filename, types=("C0", "C1", "C2", "C3")):
    """Figures 1 to 4: a metric vs the dataset size.

    One column per app, one row per codec (snappy, zstd): each panel only has
    C0 plus the 3 compression types of one codec, so at most 4 curves.
    """
    type_colors = {"C0": "black", "C1": "tab:blue", "C2": "tab:orange", "C3": "tab:green"}
    type_names = {"C0": "C0: no compression", "C1": "C1: storage",
                  "C2": "C2: shuffle", "C3": "C3: storage + shuffle"}
    codecs = ["snappy", "zstd"]
    fig, axes = plt.subplots(len(codecs), 3, figsize=(15, 8), sharex=True, sharey="col")
    for row, c in enumerate(codecs):
        for col, app in enumerate(APPS):
            ax = axes[row][col]
            for config_t in types:
                config = "C0" if config_t == "C0" else f"{config_t}-{c}"
                d = summary[(summary["app"] == app) & (summary["config"] == config)].sort_values("sf")
                ax.errorbar(d["sf"], d[f"{metric}_mean"], yerr=d[f"{metric}_ci95"], capsize=3,
                            color=type_colors[config_t], marker=MARKERS[config_t],
                            linestyle="--" if config_t == "C0" else "-", label=type_names[config_t])
            if row == 0:
                ax.set_title(APP_NAMES[app])
            if col == 0:
                ax.set_ylabel(f"{c}\n{ylabel}")
            if row == len(codecs) - 1:
                ax.set_xlabel("Dataset size (TPC-H scale factor, ~ GB)")
            ax.set_xticks(sorted(summary["sf"].unique()))
            ax.set_ylim(bottom=0)
            ax.grid(alpha=0.3)
    handles, labels = axes[0][0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=len(types))
    fig.suptitle(title + "\n(top row: snappy, bottom row: zstd)")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(filename, dpi=150)
    plt.close(fig)


def plot_compression_ratio(summary, filename):
    """Figure 5: compression ratio of each codec, on storage and on the shuffle."""
    largest = at_largest_size(summary)

    def value(app, config, metric):
        return value_of(largest, app, config, f"{metric}_mean")

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.5))

    for i, c in enumerate(["snappy", "zstd"]):
        ratio = value("sort", "C0", "dataset_bytes") / value("sort", f"C1-{c}", "dataset_bytes")
        ax1.bar(i, ratio, color=COLORS[c])
        if ratio == ratio:      # not NaN
            ax1.text(i, ratio, f"×{ratio:.2f}", ha="center", va="bottom")
    ax1.set_xticks([0, 1], ["snappy", "zstd"])
    ax1.set_title("Storage: dataset size without / with compression")

    for i, c in enumerate(["snappy", "zstd"]):
        ratios = []
        for app in APPS:
            without = value(app, "C0", "shuffle_write_bytes")
            with_codec = value(app, f"C2-{c}", "shuffle_write_bytes")
            ratios.append(without / with_codec if without > MIN_SHUFFLE_FOR_RATIO_BYTES else 0)
        ax2.bar([j + 0.4 * i for j in range(3)], ratios, 0.4, color=COLORS[c], label=c)
    for j, app in enumerate(APPS):
        if value(app, "C0", "shuffle_write_bytes") <= MIN_SHUFFLE_FOR_RATIO_BYTES:
            ax2.text(j + 0.2, 0.1, "n/a\n(tiny shuffle)", ha="center", fontsize=8)
    ax2.set_xticks([0.2, 1.2, 2.2], [APP_NAMES[a] for a in APPS], fontsize=8)
    ax2.set_title("Shuffle: volume without / with compression\n(not shown when the shuffle is < 10 MB)")
    ax2.legend()

    for ax in (ax1, ax2):
        ax.set_ylabel("Compression ratio")
        ax.axhline(1, color="black", linewidth=0.8)
        ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(filename, dpi=150)
    plt.close(fig)


def plot_time_vs_config(summary, filename):
    """Figure 6: execution time of each config, at the largest size."""
    largest = at_largest_size(summary)
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.5))
    for ax, app in zip(axes, APPS):
        d = largest[largest["app"] == app].set_index("config").reindex(CONFIGS)
        ax.bar(range(len(CONFIGS)), d["time_s_mean"], yerr=d["time_s_ci95"], capsize=3,
               color=[COLORS[codec(c)] for c in CONFIGS])
        ax.set_xticks(range(len(CONFIGS)), CONFIGS, rotation=45)
        ax.set_title(APP_NAMES[app])
        ax.set_ylabel("Execution time (s)")
        ax.grid(axis="y", alpha=0.3)
    fig.suptitle(f"Execution time per configuration (SF {summary['sf'].max():g})\n"
                 "C1 = storage compressed, C2 = shuffle compressed, C3 = both")
    fig.tight_layout()
    fig.savefig(filename, dpi=150)
    plt.close(fig)


def plot_time_vs_workload(summary, filename):
    """Figure 7: time gained or lost compared to C0, per workload type.

    Negative = faster than without compression, positive = slower.
    """
    largest = at_largest_size(summary)
    width = 0.8 / len(COMPRESSED_CONFIGS)
    fig, ax = plt.subplots(figsize=(11, 4.5))
    for i, config in enumerate(COMPRESSED_CONFIGS):
        values = [value_of(largest, app, config, "time_vs_c0_pct") for app in APPS]
        ax.bar([j - 0.4 + width * (i + 0.5) for j in range(3)], values, width, label=config,
               color=COLORS[codec(config)], hatch={"C1": "", "C2": "//", "C3": "xx"}[config_type(config)],
               edgecolor="white")
    ax.axhline(0, color="black", linewidth=0.8)
    ax.set_xticks(range(3), [APP_NAMES[a] for a in APPS])
    ax.set_ylabel("Execution time vs C0 (%)\nnegative = faster with compression")
    ax.set_title(f"Effect of compression per workload type (SF {summary['sf'].max():g})")
    ax.legend(ncol=2, fontsize=8)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(filename, dpi=150)
    plt.close(fig)


def plot_characterization(summary, filename):
    """Figure 8: profile of the 3 apps without compression (C0), to justify I/O-bound / CPU-bound."""
    largest = at_largest_size(summary)
    c0 = largest[largest["config"] == "C0"].set_index("app")
    panels = [("spark_cpu_pct", "Spark tasks: CPU time / run time (%)"),
              ("cpu_busy_pct", "Workers CPU busy (%)"),
              ("iowait_pct", "Workers CPU iowait (%)"),
              ("disk_mb_per_s", "Disk throughput (MB/s)"),
              ("net_mb_per_s", "Network throughput (MB/s)")]
    fig, axes = plt.subplots(1, len(panels), figsize=(17, 4))
    for ax, (metric, title) in zip(axes, panels):
        ax.bar(range(3), [c0.loc[app, f"{metric}_mean"] for app in APPS],
               color=["tab:orange", "tab:purple", "tab:green"])
        ax.set_xticks(range(3), ["Sort", "JoinAgg", "Hash"])
        ax.set_title(title, fontsize=9)
        ax.grid(axis="y", alpha=0.3)
    fig.suptitle(f"Workload characterization without compression (C0, SF {summary['sf'].max():g})")
    fig.tight_layout()
    fig.savefig(filename, dpi=150)
    plt.close(fig)
