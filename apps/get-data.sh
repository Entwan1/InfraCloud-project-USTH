#!/bin/bash
# Generates the TPC-H lineitem table of one scale factor and stores it in HDFS as text,
# one copy per codec: /bench/sf<SF>/{none,snappy,zstd}/part-*
# Usage (on master): ~/apps/get-data.sh <scaleFactor>
set -e

SF=$1
FILES=$((12 * SF))     # 12 x SF files of ~60 MB: one file = one HDFS block = one task
LOCAL_DIR=$HOME/tpch-work/sf$SF
OUT=/bench/sf$SF
JAR=$HOME/apps/compression-bench.jar

echo "== 1. TPC-H SF$SF with DuckDB, lineitem exported as text"
rm -rf "$LOCAL_DIR"
mkdir -p "$LOCAL_DIR"
# memory_limit: master has ~2 GB free, DuckDB defaults to 80% of the RAM and gets OOM-killed
# from SF5 on. Above the limit it spills to disk.
duckdb "$LOCAL_DIR/tpch.db" -c "SET memory_limit='1GB'; INSTALL tpch; LOAD tpch; CALL dbgen(sf=$SF);"
duckdb "$LOCAL_DIR/tpch.db" -c "SET memory_limit='1GB';
    COPY lineitem TO '$LOCAL_DIR/lineitem.tbl' (FORMAT csv, DELIMITER '|', HEADER false);"

echo "== 2. Raw file to HDFS"
hdfs dfs -mkdir -p "$OUT"
hdfs dfs -put -f "$LOCAL_DIR/lineitem.tbl" "$OUT/raw.tbl"
rm -rf "$LOCAL_DIR"

echo "== 3. One copy per codec (PrepareApp)"
for CODEC in none snappy zstd; do
    hdfs dfs -rm -r -f "$OUT/$CODEC"
    spark-submit --class PrepareApp "$JAR" "$OUT/raw.tbl" "$OUT/$CODEC" $CODEC $FILES
done
hdfs dfs -rm "$OUT/raw.tbl"
hdfs dfs -du -h "$OUT"
