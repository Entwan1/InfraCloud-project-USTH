# apps

Spark applications, built into `compression-bench.jar` on master by Ansible (`apps` role, copied to `/home/ubuntu/apps`).

| Class | Profile | Usage |
| --- | --- | --- |
| `SortApp` | I/O-bound: sort `lineitem` by `l_partkey` | `SortApp <inputDir> <outputDir>` |
| `HashApp` | CPU-bound: N times SHA-256 on `l_comment`, by `l_shipmode` | `HashApp <inputDir> <rounds>` |
| `JoinAggApp` | Balanced: join `lineitem` / `orders`, revenue by (priority, ship mode) | `JoinAggApp <inputDir>` |

Each app prints `RESULT app=... input=... time_ms=...`.

Spark is configured without compression by default. Compression is enabled per run with `--conf` (see `infra/ansible/playbooks/roles/spark/templates/spark-defaults.conf.j2`). The input codec is chosen by the data directory: `/bench/sf<SF>/{none,snappy,zstd}`.

- `build.sh`: `src/*.java` -> `compression-bench.jar`
- `check-profile.sh <appId>`: Check the CPU usage of the apps
- `get-data.sh <SF>`: Generate the TPC-H data with DuckDB as Parquet in HDFS, one copy per codec:
  `/bench/sf<SF>/{none,snappy,zstd}/{lineitem,orders}`

```bash
cd ~/apps
./get-data.sh 1
spark-submit --conf spark.sql.parquet.compression.codec=snappy \
  --conf spark.shuffle.compress=true \
  --conf spark.shuffle.spill.compress=true \
  --conf spark.io.compression.codec=snappy \
  --class SortApp compression-bench.jar /bench/sf5/snappy /out/sort
```

## Checking an app's profile by hand

**Spark side**: `./check-profile.sh <appId>` (last finished app by default) reads the
History Server (http://master:18080) per stage. CPU-bound -> `cpu%` close to 100, I/O-bound -> low `cpu%` with large volumes.

**System side**, on a worker while the app runs (`sysstat`):

```bash
sar -u 1          # %user high + %iowait ~0 -> CPU-bound, %iowait high -> waiting for the disk
iostat -x 1       # %util of the disk close to 100% -> disk-bound
```
