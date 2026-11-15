#!/bin/bash
# Prépare les données TPC-H d'un scale factor
# ./get-data.sh <scaleFactor>
# Sur le master seulement

set -e

WORK_DIR=$HOME/tpch-work

if [ -z "$1" ]; then
    echo "Usage : ./get-data.sh <scaleFactor>"
    exit 1
fi

SF=$1
LOCAL_DIR=$WORK_DIR/sf$SF
DB=$LOCAL_DIR/tpch.db
OUT=/bench/sf$SF

echo "== 1. Génération TPC-H SF$SF avec DuckDB dans $LOCAL_DIR"
rm -rf "$LOCAL_DIR"
mkdir -p "$LOCAL_DIR"
duckdb "$DB" -c "INSTALL tpch; LOAD tpch; CALL dbgen(sf=$SF);"

hdfs dfs -mkdir -p "$OUT"

for CODEC in none snappy zstd; do
    if [ "$CODEC" = "none" ]; then DUCK_CODEC=uncompressed; else DUCK_CODEC=$CODEC; fi

    echo "== 2. Version $CODEC : export Parquet"
    mkdir -p "$LOCAL_DIR/$CODEC/lineitem" "$LOCAL_DIR/$CODEC/orders"
    duckdb "$DB" -c "
        COPY lineitem TO '$LOCAL_DIR/$CODEC/lineitem/data.parquet' (FORMAT parquet, COMPRESSION $DUCK_CODEC);
        COPY orders   TO '$LOCAL_DIR/$CODEC/orders/data.parquet'   (FORMAT parquet, COMPRESSION $DUCK_CODEC);"

    echo "== 2. Version $CODEC : copie dans HDFS puis suppression locale"
    hdfs dfs -put -f "$LOCAL_DIR/$CODEC" "$OUT/"
    rm -rf "$LOCAL_DIR/$CODEC"
done

echo "== 3. Nettoyage"
rm -rf "$LOCAL_DIR"

echo "== Terminé. Tailles obtenues :"
hdfs dfs -du -h "$OUT"