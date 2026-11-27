# InfraCloud-project-USTH

Experimental evaluation of data compression in Spark (subject: `ProjectUSTH.pdf`): compression of
the files stored in HDFS and compression of the shuffle, with snappy and zstd, on a 4-VM cluster
spread over two PCs.

Group: LACOTTE Luc, BERTIN Côme, ROURE Antoine

## Stack

- Ubuntu Server 26.04 cloud image (https://cloud-images.ubuntu.com/releases/resolute/release/)
- Java 17, Hadoop 3.5.0 (HDFS only), Spark 3.5.9 standalone
- Terraform (libvirt provider) and Ansible for the deployment, sysstat for the system metrics
- Dataset: TPC-H `lineitem` table generated with DuckDB, scale factors 1, 5 and 10 (0.77, 3.9 and 7.9 GB of text)

## Repository

```
infra/        Terraform + Ansible: VMs, HDFS, Spark, monitoring scripts
apps/         Spark applications (Java) and data generation
experiments/  campaign script: runs every configuration and collects the measurements
results/      raw measurements
analysis/     statistics and figures
report/       report
```

## Reproducing the results

1. Deploy the cluster: `infra/README.md`
2. Generate the datasets on master: `~/apps/get-data.sh 1`, then 5 and 10 (`apps/README.md`)
3. Run the campaign from the X13: `python3 -u experiments/run.py 2>&1 | tee -a results/campaign.log` (315 runs, ~7 h)
4. Run the codec micro-benchmark (`apps/README.md`)
5. Compute the tables and figures: `python3 analysis/analyze.py` (`analysis/README.md`)

The X13 is Côme's laptop (ThinkPad X13): it hosts master and worker1. The Windows PC hosts worker2 and worker3.
