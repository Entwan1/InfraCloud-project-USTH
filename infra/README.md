# infra

| VM | Host | IP | vCPU / RAM / disk |
| --- | --- | --- | --- |
| master | X13 (libvirt) | 10.42.1.10 | 2 / 3 GB / 100 GB |
| worker1 | X13 (libvirt) | 10.42.1.11 | 4 / 5 GB / 40 GB |
| worker2 | Windows PC (VMware) | Wi-Fi DHCP | 4 / 5 GB / 40 GB |
| worker3 | Windows PC (VMware) | Wi-Fi DHCP | 4 / 5 GB / 40 GB |

Login: `ubuntu` / `ubuntu`.

Testing without the X13: 2-VM local copy of the cluster on one Windows PC, see [local/README.md](local/README.md).

Network:
- X13 VMs: one NIC on the routed network `usth-route` (10.42.1.0/24), gateway = the X13 (10.42.1.1)
- Internet for the X13 VMs: one masquerade rule on the X13 (for out of wifi subnet traffic)
- VMware VMs: bridged on the Wi-Fi, static route to 10.42.1.0/24 (set by Ansible)

## 1. Master machine (example of Thinkpad X13 on CachyOS)

`ubuntu-26.04-server-cloudimg-amd64.img` at the repo root.

```fish
sudo pacman -S terraform

cd infra/terraform
terraform init

# mkisofs is needed by the provider but I already have xorriso which provides it, otherwise get mkisofs and skip that
mkdir -p ../.generated/bin && ln -sf /usr/bin/xorriso ../.generated/bin/mkisofs
PATH="$PWD/../.generated/bin:$PATH" terraform apply

# VMs -> Wi-Fi and Internet (Wi-Fi -> VMs opened in step 3)
sudo ufw route allow in on virbr-usth out on wlan0
```

Internet for the VMs: `/etc/ufw/before.rules`
```
*nat
:POSTROUTING ACCEPT [0:0]
-A POSTROUTING -s 10.42.1.0/24 -o wlan0 ! -d 192.168.122.0/24 -j MASQUERADE
COMMIT
```

```fish
# seed ISOs for the Windows PC
virsh -c qemu:///system vol-download --pool default usth-worker2-seed.iso ../.generated/worker2-seed.iso
virsh -c qemu:///system vol-download --pool default usth-worker3-seed.iso ../.generated/worker3-seed.iso
```

## 2. Windows PC (worker2, worker3)

1. Download `ubuntu-26.04-server-cloudimg-amd64.ova` from
   https://cloud-images.ubuntu.com/releases/resolute/release/
2. VMware: File > Open > the `.ova`, name it `worker2`
3. Settings: 4 CPU, 5120 MB, disk expanded to 40 GB, network **Bridged**,
   CD/DVD = `worker2-seed.iso` (connect at power on)
4. Virtual Network Editor: VMnet0 bridged to the Wi-Fi adapter
5. Boot, log in, get the IP with `ip -br a`

## 3. Ansible

Fill in the IPs in `ansible/group_vars/all.yml`, then on the X13 let **only** worker2 and worker3 reach the X13 VMs from the Wi-Fi:

```fish
sudo ufw route allow in on wlan0 out on virbr-usth from 192.168.122.24   # worker2
sudo ufw route allow in on wlan0 out on virbr-usth from 192.168.122.25   # worker3

python3 -m venv infra/.venv
source infra/.venv/bin/activate.fish
pip install ansible-core

cd infra/ansible
ansible-playbook playbooks/site.yml
ansible-playbook playbooks/ping.yml
```

`site.yml` installs HDFS and Spark standalone and starts them as systemd services (`hdfs-namenode` + `spark-master` + `spark-history` on master, `hdfs-datanode` + `spark-worker` on the workers).
A second play (`apps` role, master only) installs DuckDB and builds the apps of `apps/` into `/home/ubuntu/apps/compression-bench.jar`.

Web UIs (from the X13): NameNode http://10.42.1.10:9870, Spark http://10.42.1.10:8080, Spark History Server (metrics of finished apps, REST API under `/api/v1`) http://10.42.1.10:18080.

Check (on master):

```bash
hdfs dfsadmin -report | grep "Live datanodes"
hdfs dfs -mkdir -p /test && hdfs dfs -put $HADOOP_HOME/LICENSE.txt /test/
spark-submit --class org.apache.spark.examples.JavaWordCount \
  $SPARK_HOME/examples/jars/spark-examples_*.jar hdfs:///test/LICENSE.txt
```

Logs: `journalctl -u hdfs-datanode` (or `hdfs-namenode`, `spark-master`, `spark-worker`).
Text output compressed with zstd needs the full codec class name:
`.option("compression", "org.apache.hadoop.io.compress.ZStandardCodec")`.

## Teardown

```fish
cd infra/terraform && terraform destroy
sudo ufw route delete allow in on wlan0 out on virbr-usth from 192.168.122.24
sudo ufw route delete allow in on wlan0 out on virbr-usth from 192.168.122.25
sudo ufw route delete allow in on virbr-usth out on wlan0
# then remove the *nat ... COMMIT block from /etc/ufw/before.rules and:
sudo ufw reload
```

Windows: delete worker2 and worker3 in VMware.

## Design choices and trade-offs

### Platform

- **Spark standalone, no YARN, no MapReduce**: simpler
- **HDFS from Hadoop 3.5.0, Spark 3.5.9 "bin-hadoop3"**: Spark ships its own Hadoop *client* (3.3.4) and only talks to our HDFS daemons over RPC, which is compatible. The Hadoop install is used for the HDFS daemons and for its native library (`libhadoop` + 'libzstd`), needed by Spark to write zstd-compressed *text* files.
- **Java 17**: required by Hadoop 3.5, supported by Spark 3.5.
- **Ubuntu 26.04 cloud image**: same image on libvirt (qcow2) and VMware (OVA), configured by cloud-init in both cases.

### Cluster layout

- **HDFS replication = 1**: disk space and no replication traffic polluting the network measurements.
- **Spark shuffle files on disk (`SPARK_LOCAL_DIRS=/home/ubuntu/spark-local`)**: `/tmp` is a tmpfs (RAM) on these VMs; shuffle files in RAM would hide the disk I/O we want to measure.

### Network

- **X13 VMs on a libvirt *routed* network (10.42.1.0/24), not bridged on the Wi-Fi**
- **No NAT between nodes**: Hadoop and Spark advertise their own IPs (NameNode -> DataNode addresses, driver address for the executors), so every node must reach every other one by its real IP. The routed network keeps real IPs end to end; the VMware VMs get a static route to 10.42.1.0/24 via the X13 (set by Ansible), the X13 VMs simply use the X13 as default gateway.
- **Not bridged on the Wi-Fi**: Wi-Fi in client mode only accepts frames from the associated MAC, so a Linux bridge with `wlan0` does not work (VMware fakes it by rewriting MACs).
- **Masquerade rule on the X13 for Internet** (`ufw before.rules`): the Wi-Fi router does not know the route to 10.42.1.0/24, so replies from the Internet would never come back. The rule excludes the Wi-Fi subnet, so cluster traffic is never translated. It only rewrites outgoing connections; it opens nothing inbound.
- **One NIC per X13 VM, matched by name (`en*`)**: `clus0` is only a netplan ID. Public DNS (1.1.1.1, 9.9.9.9) so the VMs need no DNS server on the X13; cluster names come from `/etc/hosts`.

### Automation

- **Terraform for the X13 VMs, manual import for VMware**: no simple, maintained Terraform provider for VMware Workstation on Windows -> OVA import + a seed ISO generated by Terraform
- **`mkisofs` shim**: `mkisofs` called to build cloud-init ISOs; `xorriso` (already installed) behaves like mkisofs -> symlink
- **`qemu:///system`**: the system libvirt daemon owns the networks and the `default` storage pool; the user session (`qemu:///session`) cannot create bridges or routed networks.
- **Ansible from a venv on the X13**: no system-wide install; one command configures the 4 VMs.
- **One playbook, 3 roles (`common`, `hadoop`, `spark`), applied to all hosts**: each role picks the daemon from the inventory group (`workers` -> DataNode + Worker, otherwise NameNode + Master), so adding a worker = adding a name in `inventory.yml` and an IP in `group_vars/all.yml`.
- **Daemons as systemd services**: scripts would need passwordless SSH from master to every worker and do not survive a VM reboot whereas systemd starts each daemon locally, restarts it on failure and at boot.
- **Automatic updates disabled**: `apt-daily` / `unattended-upgrades` would take the apt lock during provisioning and add CPU / network noise during measurements.
