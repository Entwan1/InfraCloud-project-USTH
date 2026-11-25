"""Cluster access: SSH to the VMs and REST API of the Spark History Server."""

import json
import re
import shlex
import subprocess
import time
import urllib.request
from pathlib import Path

HISTORY_SERVER_TIMEOUT_S = 180

GROUP_VARS = Path(__file__).resolve().parent.parent / "infra/ansible/group_vars/all.yml"
SSH_KEY = Path("~/.ssh/usth_ed25519").expanduser()
SSH_OPTIONS = ["-i", str(SSH_KEY), "-o", "StrictHostKeyChecking=no",
               "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR",
               # Give up after ~1 min without an answer (Wi-Fi drop) instead of hanging forever
               "-o", "ConnectTimeout=15", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=4"]


def read_nodes():
    """Reads the VM IPs from the cluster_hosts section of group_vars/all.yml.

    Returns for example {"master": "10.42.1.10", "worker1": "10.42.1.11", ...}.
    """
    nodes = {}
    in_section = False
    for line in GROUP_VARS.read_text().splitlines():
        if line.startswith("cluster_hosts:"):
            in_section = True
        elif in_section and line.startswith("  "):
            name, ip = line.split(":", 1)
            ip = ip.split("#")[0].strip()
            ip_is_filled_in = re.fullmatch(r"[\d.]+", ip)     # not CHANGE_ME
            if ip_is_filled_in:
                nodes[name.strip()] = ip
        elif in_section:
            break
    return nodes


def ssh(ip, command, check=True):
    """Runs a command on a VM and returns the result (stdout, stderr, returncode).

    Goes through "bash -l" to get the full PATH (hdfs, spark-submit).
    """
    result = subprocess.run(["ssh", *SSH_OPTIONS, f"ubuntu@{ip}", "bash -lc " + shlex.quote(command)],
                            capture_output=True, text=True)
    if check and result.returncode != 0:
        raise RuntimeError(f"{ip}: '{command}' failed: {result.stderr.strip()}")
    return result


def copy_from(ip, remote_dir, local_dir):
    """Copies a directory from a VM to this machine."""
    subprocess.run(["scp", "-r", "-q", *SSH_OPTIONS, f"ubuntu@{ip}:{remote_dir}", str(local_dir)], check=True)


def history_api(master_ip, path):
    """Calls the REST API of the Spark History Server (port 18080 on master)."""
    with urllib.request.urlopen(f"http://{master_ip}:18080/api/v1/{path}", timeout=15) as response:
        return json.load(response)


def find_spark_app(master_ip, run_id):
    """Finds the Spark application of a run thanks to its spark.bench.runId property.

    The History Server can take ~10 s to see a finished application, hence the retries.
    """
    deadline = time.time() + HISTORY_SERVER_TIMEOUT_S
    while time.time() < deadline:
        for app in history_api(master_ip, "applications?status=completed&limit=5"):
            env = history_api(master_ip, f"applications/{app['id']}/environment")
            properties = dict(env["sparkProperties"])
            if properties.get("spark.bench.runId") == run_id:
                return app, properties
        time.sleep(5)
    raise TimeoutError(f"application of run {run_id} not found in the History Server")
