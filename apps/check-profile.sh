#!/bin/bash
# ./check-profile.sh <appId>
# Le total affiche le pourcentage d'utilisation CPU pondéré par la durée de chaque étape
API=http://localhost:18080/api/v1/applications

APP=${1:-$(curl -s "$API?limit=1" | python3 -c 'import json,sys; print(json.load(sys.stdin)[0]["id"])')}
echo "App: $APP"

curl -s "$API/$APP/stages" | python3 -c '
import json, sys
print("stage  time(s)  cpu%    in(MB)   out(MB)  shufR(MB) shufW(MB)")
run_tot = cpu_tot = 0
for s in sorted(json.load(sys.stdin), key=lambda s: s["stageId"]):
    run = s["executorRunTime"] / 1000          # ms -> s
    cpu = s["executorCpuTime"] / 1e9           # ns -> s
    run_tot += run; cpu_tot += cpu
    mb = [s[k] / 2**20 for k in ("inputBytes", "outputBytes", "shuffleReadBytes", "shuffleWriteBytes")]
    print("%5d %8.1f %4.0f%% %9.0f %9.0f %9.0f %9.0f" % (s["stageId"], run, 100 * cpu / max(run, 0.001), *mb))
print("TOTAL %8.1f %4.0f%%" % (run_tot, 100 * cpu_tot / max(run_tot, 0.001)))'
