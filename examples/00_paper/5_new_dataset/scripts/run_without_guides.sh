#!/bin/bash
# The snow drought index without the method guides (ns_nh_swe_1..3): the three sessions in parallel under
# examples.00_paper.common.isolation (no-MCP mode), unlocked as soon as all have finished.
set -u
ROOT=<data>/Paper2EarthData
cd "$ROOT"
PY=<conda_envs>/seismoagent/bin/python
export PYTHONPATH="$ROOT"
RUNS=examples/00_paper/5_new_dataset/data/3_drought_index_without_guides/runs
LABELS="ns_nh_swe_1 ns_nh_swe_2 ns_nh_swe_3"
mkdir -p examples/00_paper/launch/logs
LOG=examples/00_paper/launch/logs/ns_control_$(date +%m%d_%H%M).log
log() { echo "$(date '+%F %H:%M:%S') $*" | tee -a "$LOG"; }
# the no-MCP lock covers the code (paper2earthdata/, examples/00_paper/common/) itself, so its entries are restored from the state file before the isolation module can be imported
unlock() {
  "$PY" -c "import json, os
for p, m in json.load(open('examples/00_paper/launch/lock_state.json'))['changed']:
    if any(f'/Paper2EarthData/{d}/' in p for d in ('paper2earthdata', 'examples/00_paper/common')): os.chmod(p, m)" && "$PY" -m examples.00_paper.common.isolation unlock >> "$LOG" 2>&1
}

for l in $LABELS; do
  [ -e "$RUNS/$l/started" ] && { log "$l already started; not launched"; exit 1; }
done
"$PY" -m examples.00_paper.common.isolation lock "$(echo $LABELS | tr ' ' ',')" >> "$LOG" 2>&1 || { log "lock failed"; exit 1; }
log "locked"
examples/00_paper/launch/run_sessions.sh drought_without_guides --parallel >> "$LOG" 2>&1
log "launched ($LABELS)"
t=0
while :; do
  n=0
  for l in $LABELS; do [ -e "$RUNS/$l/finished" ] && n=$((n + 1)); done
  [ $n -eq 3 ] && break
  if [ $t -ge 7200 ]; then log "not finished after 2 h ($n/3); unlocking"; unlock; exit 1; fi
  sleep 60; t=$((t + 60))
done
unlock && log "finished and unlocked"
for l in $LABELS; do log "$l events $(wc -l < "$RUNS/$l/events.jsonl" 2>/dev/null || echo 0)"; done
