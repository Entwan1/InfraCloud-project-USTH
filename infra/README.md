# infra

| VM | Host | IP | vCPU / RAM / disk |
| --- | --- | --- | --- |
| master | X13 (libvirt) | 10.42.1.10 | 2 / 3 GB / 100 GB |
| worker1 | X13 (libvirt) | 10.42.1.11 | 4 / 5 GB / 40 GB |
| worker2 | Windows PC (VMware) | Wi-Fi DHCP | 4 / 5 GB / 40 GB |
| worker3 | Windows PC (VMware) | Wi-Fi DHCP | 4 / 5 GB / 40 GB |

master runs the HDFS NameNode, the Spark Master and the Spark History Server; the jobs are submitted from it.
Each worker runs an HDFS DataNode and a Spark Worker. Login: `ubuntu` / `ubuntu`.

Network:
- X13 VMs: one NIC on the libvirt routed network `usth-route` (10.42.1.0/24), gateway = the X13 (10.42.1.1)
- VMware VMs: bridged on the Wi-Fi, static route to 10.42.1.0/24 via the X13 (set by Ansible)
- Internet for the X13 VMs: one masquerade rule on the X13, for the traffic leaving the Wi-Fi subnet only

## 1. X13 (CachyOS)

`ubuntu-26.04-server-cloudimg-amd64.img` at the repo root.

```fish
sudo pacman -S terraform

cd infra/terraform
terraform init

# the provider needs mkisofs; xorriso (already installed) accepts the same options
mkdir -p ../.generated/bin && ln -sf /usr/bin/xorriso ../.generated/bin/mkisofs
PATH="$PWD/../.generated/bin:$PATH" terraform apply

# VMs -> Wi-Fi and Internet (Wi-Fi -> VMs is opened in step 3)
sudo ufw route allow in on virbr-usth out on wlan0
```

Internet for the VMs, at the top of `/etc/ufw/before.rules`:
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

Same for worker3.

## 3. Ansible

Fill in the IPs in `ansible/group_vars/all.yml`, then on the X13 let only worker2 and worker3 reach the X13 VMs from the Wi-Fi
(HDFS and Spark have no authentication):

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

`site.yml` installs HDFS and Spark and starts them as systemd services (`hdfs-namenode`, `spark-master` and
`spark-history` on master, `hdfs-datanode` and `spark-worker` on the workers), plus the `sar-start` / `sar-stop`
scripts on every VM. A second play (master only) installs DuckDB and builds `apps/` into
`/home/ubuntu/apps/compression-bench.jar`.

Web UIs from the X13: NameNode http://10.42.1.10:9870, Spark http://10.42.1.10:8080,
History Server (finished apps, REST API under `/api/v1`) http://10.42.1.10:18080.

Check, on master:

```bash
hdfs dfsadmin -report | grep "Live datanodes"
hdfs dfs -mkdir -p /test && hdfs dfs -put $HADOOP_HOME/LICENSE.txt /test/
spark-submit --class org.apache.spark.examples.JavaWordCount \
  $SPARK_HOME/examples/jars/spark-examples_*.jar hdfs:///test/LICENSE.txt
```

Logs: `journalctl -u hdfs-datanode` (or `hdfs-namenode`, `spark-master`, `spark-worker`).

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

## Choices

Platform
- Spark standalone, no YARN and no MapReduce: fewer daemons to install and configure.
- HDFS from Hadoop 3.5.0, Spark 3.5.9 "bin-hadoop3". Spark ships its own Hadoop client (3.3.4), which talks to
  our HDFS daemons over RPC without problem. The Hadoop install gives the HDFS daemons and the native library
  (`libhadoop` + `libzstd`) that Spark needs to write zstd text files.
- Java 17: required by Hadoop 3.5, supported by Spark 3.5.
- Same Ubuntu cloud image on libvirt (qcow2) and VMware (OVA), configured by cloud-init in both cases.

Cluster
- HDFS replication = 1: saves disk space, and no replication traffic in the network measurements.
- Spark shuffle files in `/home/ubuntu/spark-local` (`SPARK_LOCAL_DIRS`): `/tmp` is a tmpfs on these VMs,
  shuffle files there would stay in RAM and their disk I/O would not be measured.

Network
- No NAT between the nodes: Hadoop and Spark advertise their own IP (DataNode addresses given by the NameNode,
  driver address given to the executors), so every node must reach the others with their real IP.
  The routed network keeps the real IPs.
- The X13 VMs cannot be bridged on the Wi-Fi: in client mode the access point only accepts frames from the
  laptop's MAC, so a Linux bridge with `wlan0` does not work (VMware gets around it by rewriting the MACs).
- The Wi-Fi router does not know the route to 10.42.1.0/24, so the X13 masquerades the Internet traffic of its
  VMs. The rule excludes the Wi-Fi subnet: cluster traffic is never translated.
- One NIC per X13 VM, matched by name (`en*`; `clus0` is only a netplan ID). Public DNS (1.1.1.1, 9.9.9.9),
  cluster names in `/etc/hosts`.

Automation
- Terraform for the X13 VMs only: there is no simple, maintained Terraform provider for VMware Workstation on
  Windows, so these VMs are imported by hand, with a seed ISO made by Terraform.
- `qemu:///system`: only the system libvirt daemon can create bridges and routed networks.
- Ansible in a venv on the X13, nothing installed system-wide. Each role picks the daemon from the inventory
  group (`workers`: DataNode + Worker, otherwise NameNode + Master), so adding a worker = adding its name in
  `inventory.yml` and its IP in `group_vars/all.yml`.
- Daemons as systemd services rather than `start-dfs.sh` / `start-all.sh`: these scripts need passwordless SSH
  from master to the workers, and do not restart the daemons after a reboot.
- Automatic updates disabled: `apt-daily` and `unattended-upgrades` take the apt lock during provisioning and
  add CPU and network noise during the measurements.