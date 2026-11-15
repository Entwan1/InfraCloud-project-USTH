#!/bin/bash
# Compile src/*.java into compression-bench.jar (on master).
# Run by Ansible (apps role) when a source changes.
set -euo pipefail
cd "$(dirname "$0")"

rm -rf build
mkdir build
javac -cp "$SPARK_HOME/jars/*" -d build src/*.java
jar cf compression-bench.jar -C build .
echo "OK : compression-bench.jar"
