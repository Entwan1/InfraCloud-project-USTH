# InfraCloud-project-USTH

Compression in Hadoop/Spark: experimental evaluation. Subject: `ProjectUSTH.pdf`.

### Group
* LACOTTE Luc
* BERTIN Côme
* ROURE Antoine

### Tools
* Ubuntu Server 26.04 LTS
url="https://cloud-images.ubuntu.com/releases/resolute/release"
img="ubuntu-26.04-server-cloudimg-amd64.img"
* Java 17
* Hadoop 3.5
* Spark 3.5
* Snappy & Zstd compression

### Repository
```
infra/        Terraform + Ansible (cluster deployment)
apps/         Spark applications
experiments/  scripts to run the measurements
results/      raw results and figures
analysis/     graphs
report/       report
slides/       presentation
```

### Notes
X13 refer to "Thinkpad X13", Côme's laptop, hosting the master node
spark.executor.memory = spark_worker_memory (set in spark-defaults.conf by Ansible)
