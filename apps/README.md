# apps

Spark applications, built into `compression-bench.jar` on master by Ansible (`apps` role, copied to `/home/ubuntu/apps`).
They follow the WordCount of the labs: `JavaSparkContext`, `textFile`, `mapToPair`, `reduceByKey` / `sortByKey`, `saveAsTextFile`.

Data: the TPC-H `lineitem` table as text, one line per row, fields separated by `|`
(field 0 `l_orderkey`, 1 `l_partkey`, 5 `l_extendedprice`, 14 `l_shipmode`, 15 `l_comment`).

| Class | Profile | What it does | Usage |
| --- | --- | --- | --- |
| `SortApp` | I/O-bound | sorts every line by `l_partkey` and writes them back | `SortApp <inputDir> <outputDir> <codec>` |
| `HashApp` | CPU-bound | N times SHA-256 on `l_comment`, sum per `l_shipmode` | `HashApp <inputDir> <outputDir> <codec> <rounds>` |
| `AggApp` | Balanced | total price + checksum of `l_comment` (a few SHA-256 rounds) per order (`reduceByKey`) | `AggApp <inputDir> <outputDir> <codec> <rounds>` |
| `PrepareApp` | (data) | rewrites the raw file into N files with a codec | `PrepareApp <rawFile> <outputDir> <codec> <nbFiles>` |

`<codec>` = `none`, `snappy` or `zstd`: codec of the files written by the app (storage compression of the output).
The input codec is chosen by the data directory: `/bench/sf<SF>/{none,snappy,zstd}`.
Each app prints `RESULT app=... time_ms=...`.

Rounds used by `experiments/run.py`: HashApp 100, AggApp 10. Measured at SF10 without compression (C0),
share of the executor time spent on CPU: SortApp ~38 %, AggApp ~63 %, HashApp ~96 %
(with C3-zstd: ~73 %, ~76 %, ~96 %: compression adds CPU).

Shuffle compression is off by default (`spark-defaults.conf`) and enabled per run with `--conf`.

- `build.sh`: `src/*.java` -> `compression-bench.jar`
- `get-data.sh <SF>`: generates `lineitem` with DuckDB, then one copy per codec in HDFS, each cut into
  `12 x SF` files of ~60 MB. A text file compressed with snappy or zstd cannot be split (one file = one task),
  so every copy has the same number of files, hence the same number of tasks.
- `check-profile.sh <appId>`: CPU usage of an app, per stage

```bash
cd ~/apps
./get-data.sh 1
spark-submit --conf spark.shuffle.compress=true \
  --conf spark.shuffle.spill.compress=true \
  --conf spark.io.compression.codec=zstd \
  --class SortApp compression-bench.jar /bench/sf1/zstd /out/result zstd
hdfs dfs -rm -r -skipTrash /out/result     # saveAsTextFile fails if the directory exists
```

## Checking an app's profile by hand

**Spark side**: `./check-profile.sh <appId>` (last finished app by default) reads the
History Server (http://master:18080) per stage. CPU-bound -> `cpu%` close to 100, I/O-bound -> low `cpu%` with large volumes.

**System side**, on a worker while the app runs (`sysstat`):

```bash
sar -u 1          # %user high + %iowait ~0 -> CPU-bound, %iowait high -> waiting for the disk
iostat -x 1       # %util of the disk close to 100% -> disk-bound
```
