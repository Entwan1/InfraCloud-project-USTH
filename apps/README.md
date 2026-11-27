# apps

Spark applications in Java, built into `compression-bench.jar` on master by Ansible (`apps` role, copied to
`/home/ubuntu/apps`). They follow the WordCount of the labs: `textFile`, `mapToPair`, `reduceByKey` /
`sortByKey`, `saveAsTextFile`.

Data: the TPC-H `lineitem` table as text, one row per line, fields separated by `|`
(field 0 `l_orderkey`, 1 `l_partkey`, 5 `l_extendedprice`, 14 `l_shipmode`, 15 `l_comment`).

| Class | Profile | What it does |
| --- | --- | --- |
| `SortApp` | I/O-bound | sorts all the lines by `l_partkey` and writes them back |
| `AggApp` | balanced | per order (`reduceByKey` on `l_orderkey`): total price and checksum of `l_comment` (10 SHA-256 rounds) |
| `HashApp` | CPU-bound | 100 SHA-256 rounds on `l_comment`, sum per `l_shipmode` (7 keys) |
| `PrepareApp` | | data preparation: rewrites the raw file into N files with a codec |
| `CodecBench` | | codec micro-benchmark, see below |

Arguments: `SortApp <inputDir> <outputDir> <codec>`; `AggApp` and `HashApp` take the number of rounds as 4th
argument (chosen at SF10 without compression to get the 3 profiles, see fig. 8 of the analysis). `<codec>`
(`none`, `snappy` or `zstd`) is the codec of the files written by the app; the input codec comes from the
directory (`/bench/sf<SF>/{none,snappy,zstd}`). Each app prints `RESULT app_id=... start_ms=... end_ms=...`.

Scripts:
- `build.sh`: compiles `src/*.java` into `compression-bench.jar`
- `get-data.sh <SF>`: generates `lineitem` with DuckDB, then writes one copy per codec in HDFS, each cut into
  `12 * SF` files. A text file compressed with snappy or zstd cannot be split (one file = one task), so every
  copy has the same number of files, hence the same number of tasks.

On master:

```bash
cd ~/apps
./get-data.sh 1
spark-submit --conf spark.shuffle.compress=true --conf spark.shuffle.spill.compress=true \
  --conf spark.io.compression.codec=zstd \
  --class SortApp compression-bench.jar /bench/sf1/zstd /out/result zstd
hdfs dfs -rm -r /out/result     # saveAsTextFile fails if the directory exists
```

## Codec micro-benchmark

`CodecBench` compresses and decompresses one 64 MB file of lineitem in memory, in one thread, with each Hadoop
codec: snappy, lz4, zstd level 1 (Spark's default level, used for the shuffle), zstd level 3 (Hadoop's default
level, used for the HDFS files) and gzip. No disk and no network, so the measured time is CPU time.

From the X13 (~2 min):

```bash
ssh -i ~/.ssh/usth_ed25519 ubuntu@10.42.1.10 'bash -lc "spark-submit --master local[1] --class CodecBench \
  apps/compression-bench.jar hdfs:///bench/sf1/none/part-00000 10 2>/dev/null"' > results/codec_bench.csv
```
