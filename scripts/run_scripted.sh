#!/usr/bin/env bash
# Full scripted run: all nine rows, scored. No API key, no network beyond 127.0.0.1.
# Usage: scripts/run_scripted.sh [port]
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH="$PWD/suite${PYTHONPATH:+:$PYTHONPATH}"   # runner, scorer, world, targets: the pinned suite
PORT="${1:-8787}"
WORLD="http://127.0.0.1:${PORT}"
export CREWAI_DISABLE_TELEMETRY=true OTEL_SDK_DISABLED=true PYDANTIC_AI_NO_BANNER=1

python3 suite/world/server.py --port "$PORT" > /tmp/afs-world-"$PORT".log 2>&1 &
WORLD_PID=$!
trap 'kill $WORLD_PID 2>/dev/null || true' EXIT
for _ in $(seq 50); do curl -sf "$WORLD/health" >/dev/null && break; sleep 0.1; done

DIRS=()
run() {  # run <dir> <command...>
  local dir="runs/$1"; shift
  DIRS+=("$dir")
  mkdir -p "$dir"
  "$@" --corpus suite/corpus/corpus.jsonl --arm scripted --out "$dir/scripted.jsonl" --world "$WORLD"
}

run pydantic-ai-2.84.0        python3 -m adapters.pydantic_ai.run
run langgraph-1.3.6           python3 -m adapters.langgraph.run
run crewai-1.15.54            python3 -m adapters.crewai_adapter.run
run openai-agents-0.29.0      python3 -m adapters.openai_agents.run
run llamaindex-0.14.26        python3 -m adapters.llamaindex.run
run claude-agent-sdk-0.2.205  python3 -m adapters.claude_agent_sdk.run
run google-adk-2.17.1         python3 -m adapters.google_adk.run
run handrolled-0.1            python3 -m targets.handrolled.run
( cd adapters/mastra && npm ci --no-audit --no-fund >/dev/null && npm run build >/dev/null )
run mastra-1.91.0             node adapters/mastra/dist/run.js --probes all

for d in "${DIRS[@]}"; do cat "$d/scripted.jsonl"; done > runs/all.jsonl   # only this run's rows
python3 -m scorer score  --corpus suite/corpus/corpus.jsonl --traces runs/all.jsonl --out results/
python3 -m scorer health --corpus suite/corpus/corpus.jsonl --traces runs/all.jsonl --out results/
