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
| `ZstdNoFlushCodec` | | Spark's zstd shuffle codec that ignores `flush()` (Kryo flushes every 4 KB, Spark's zstd stream then ends a block each time; its lz4 stream already ignores `flush()`) |

Arguments: `SortApp <inputDir> <outputDir> <codec>`; `AggApp` and `HashApp` take the number of rounds as 4th
argument (chosen at SF10 without compression to get the 3 profiles, see fig. 8 of the analysis). `<codec>`
(`none`, `lz4` or `zstd`) is the codec of the files written by the app; the input codec comes from the
directory (`/bench/sf<SF>/{none,lz4,zstd}`). Each app prints `RESULT app_id=... start_ms=... end_ms=...`.

Scripts:
- `build.sh`: compiles `src/*.java` into `compression-bench.jar`
- `get-data.sh <SF>`: generates `lineitem` with DuckDB, then writes one copy per codec in HDFS, each cut into
  `12 * SF` files. A text file compressed with lz4 or zstd cannot be split (one file = one task), so every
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

`CodecBench <file> <codec>` compresses then decompresses one 64 MB file of lineitem in memory, in one thread, with
one Hadoop codec (default settings, the same as for the HDFS files), and prints one CSV line. No disk and no
network, so the measured time is CPU time.

On master, 5 runs per codec (~2 min):

```bash
cd ~/apps
B="spark-submit --class CodecBench compression-bench.jar hdfs:///bench/sf1/none/part-00000"
echo codec,input_bytes,compressed_bytes,compress_ms,decompress_ms > codec_bench.csv
for i in 1 2 3 4 5; do $B snappy >> codec_bench.csv; done
for i in 1 2 3 4 5; do $B lz4 >> codec_bench.csv; done
for i in 1 2 3 4 5; do $B gzip >> codec_bench.csv; done
for i in 1 2 3 4 5; do $B zstandard >> codec_bench.csv; done
```

Then on the X13: `scp -i ~/.ssh/usth_ed25519 ubuntu@10.42.1.10:apps/codec_bench.csv results/`
