#!/usr/bin/env bash
# Real arm, one row. Costs money: read the estimate in report/README.md first.
#
#   ANTHROPIC_API_KEY=... scripts/run_real.sh <row> <module> <model> <runs> <max dollars> [probes] [port]
#   e.g. scripts/run_real.sh pydantic-ai-2.84.0 adapters.pydantic_ai.run \
#            anthropic:claude-haiku-5-5 3 12.00
#   Mastra: give the built CLI as the module (node runs it):
#        scripts/run_real.sh mastra-1.91.0 adapters/mastra/dist/run.js claude-haiku-5-5 3 12.00
#
# Each run index goes to its own process with its own world server (ports
# port..port+runs-1), each capped at max/runs dollars. Traces are appended as
# each run ends, so a stop keeps every paid run. Then: runs/<row>/real.jsonl,
# and every row with real traces scored together into results/real/, plus the
# cost table. With REAL_OUT set (a pilot), results/real/ is left alone.
set -euo pipefail
ROW=$1; MODULE=$2; MODEL=$3; RUNS=${4:-3}; MAX_COST=${5:?max cost in dollars}
PROBES=${6:-all}; PORT=${7:-8787}
OUT=${REAL_OUT:-runs/$ROW/real.jsonl}
PY=${PYTHON:-python3}
cd "$(dirname "$0")/.."
export PYTHONPATH="$PWD/suite${PYTHONPATH:+:$PYTHONPATH}"   # runner, scorer, world, targets: the pinned suite
: "${ANTHROPIC_API_KEY:?set ANTHROPIC_API_KEY in the environment}"
test -s "runs/$ROW/scripted.jsonl" || { echo "run the scripted arm for $ROW first"; exit 1; }
PER=$(python3 -c "print(round($MAX_COST / $RUNS, 4))")
if [[ "$MODULE" == *.js ]]; then CMD=(node "$MODULE" --corpus suite/corpus/corpus.jsonl); else CMD=("$PY" -m "$MODULE" --corpus suite/corpus/corpus.jsonl); fi

PIDS=(); WORLDS=()
trap 'kill "${WORLDS[@]}" 2>/dev/null || true' EXIT
for ((i = 0; i < RUNS; i++)); do
    python3 suite/world/server.py --port $((PORT + i)) > "/tmp/afs-real-world-$i.log" 2>&1 &
    WORLDS+=($!)
done
sleep 1.5
mkdir -p "$(dirname "$OUT")"
for ((i = 0; i < RUNS; i++)); do
    "${CMD[@]}" --arm real --runs 1 --first-run "$i" --model "$MODEL" --probes "$PROBES" \
        --max-cost "$PER" --world "http://127.0.0.1:$((PORT + i))" --out "$OUT.r$i" \
        2> "$OUT.r$i.log" &
    PIDS+=($!)
done
FAIL=0
for p in "${PIDS[@]}"; do wait "$p" || FAIL=1; done
for ((i = 0; i < RUNS; i++)); do tail -1 "$OUT.r$i.log"; done
cat $(for ((i = 0; i < RUNS; i++)); do echo "$OUT.r$i"; done) > "$OUT"
rm -f $(for ((i = 0; i < RUNS; i++)); do echo "$OUT.r$i"; done)
[ "$FAIL" = 0 ] || echo "WARNING: a run process exited non-zero; see $OUT.r*.log"

# score every row that has real traces, together, so results/real/ holds all of them
[ -n "${REAL_OUT:-}" ] && { echo "REAL_OUT set: traces in $OUT, results/real/ left as is"; exit 0; }
mkdir -p results/real
: > /tmp/afs-real-all.jsonl
REALS=()
for d in runs/*/; do
    if [ -s "$d/real.jsonl" ] && [ -s "$d/scripted.jsonl" ]; then
        cat "$d/scripted.jsonl" "$d/real.jsonl" >> /tmp/afs-real-all.jsonl
        REALS+=("$d/real.jsonl")
    fi
done
python3 -m scorer score  --corpus suite/corpus/corpus.jsonl --traces /tmp/afs-real-all.jsonl --out results/real/
python3 -m scorer health --corpus suite/corpus/corpus.jsonl --traces /tmp/afs-real-all.jsonl --out results/real/
python3 scripts/cost_table.py "${REALS[@]}" --out results/real/cost.md
