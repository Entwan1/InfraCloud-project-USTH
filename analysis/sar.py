"""Reads the system measurements (sar) of a run: results/raw/<run_id>/<node>/*.csv"""

import pandas as pd

IDLE_MARGIN_S = 3   # must match IDLE_MARGIN_S in experiments/run.py


def read_sar_csv(path):
    """Reads a CSV written by sar-stop: ';' separator, header on the 1st line after '# '."""
    with path.open() as f:
        columns = f.readline().lstrip("# ").strip().split(";")
    df = pd.read_csv(path, sep=";", comment="#", names=columns)
    start, end = df["timestamp"].min() + IDLE_MARGIN_S, df["timestamp"].max() - IDLE_MARGIN_S
    return df[(df["timestamp"] >= start) & (df["timestamp"] <= end)]


def node_metrics(node_dir):
    """Metrics of one node during the run."""
    cpu = read_sar_csv(node_dir / "cpu.csv")
    disk = read_sar_csv(node_dir / "disk.csv")
    net = read_sar_csv(node_dir / "net.csv")

    # Whole disks only: a partition (vda1) is already counted in its disk (vda)
    whole_disks = disk[disk["DEV"].str.fullmatch(r"(vd|sd)[a-z]")]
    real_interfaces = net[net["IFACE"] != "lo"]

    def volume_bytes(df, kb_per_s_column):
        return (df[kb_per_s_column] * df["interval"]).sum() * 1024

    return {
        "cpu_busy_pct": 100 - cpu["%idle"].mean(),
        "iowait_pct": cpu["%iowait"].mean(),
        "disk_read_bytes": volume_bytes(whole_disks, "rkB/s"),
        "disk_write_bytes": volume_bytes(whole_disks, "wkB/s"),
        "net_sent_bytes": volume_bytes(real_interfaces, "txkB/s"),
    }


def run_metrics(run_dir):
    """System metrics of a run, over all the nodes.

    - CPU (%): average of the workers (master mostly does coordination)
    - disk and network volumes: sum over all the nodes
      (each byte sent on the network by a node is received by another one: we count the sending side)
    """
    nodes = {d.name: node_metrics(d) for d in run_dir.iterdir() if d.is_dir()}
    workers = [m for name, m in nodes.items() if name != "master"]
    return {
        "cpu_busy_pct": sum(m["cpu_busy_pct"] for m in workers) / len(workers),
        "iowait_pct": sum(m["iowait_pct"] for m in workers) / len(workers),
        "disk_read_bytes": sum(m["disk_read_bytes"] for m in nodes.values()),
        "disk_write_bytes": sum(m["disk_write_bytes"] for m in nodes.values()),
        "net_sent_bytes": sum(m["net_sent_bytes"] for m in nodes.values()),
    }
