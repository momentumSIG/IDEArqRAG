#!/bin/bash
#SBATCH -J eval-bridge
#SBATCH -p gpu
#SBATCH -t 48:00:00
#SBATCH -N 1
#SBATCH -n 1
# DRAGO has no CPUs = GPUs x 32 rule; 32 cores are kept for the private
# Ollama of this job, not because the scheduler demands it.
#SBATCH --cpus-per-task=16
# 16, not 32: DRAGO has no CPUs = GPUs x 32 rule. The 32 came from NLSAS and
# made every GPU job wait for a node with 32 free cores even when a GPU was idle.
#SBATCH --mem=64G
#SBATCH --gres=gpu:h200:1
#SBATCH -o /lustre/home/cchs/eaguayo/idearq-rag/logs/eval-bridge-%j.out
#SBATCH -e /lustre/home/cchs/eaguayo/idearq-rag/logs/eval-bridge-%j.err
#SBATCH --export=ALL

# Bridge: 3 embeddings x 3 LLM x 3 prompts x 3 temps x rerank off/on,
# 34 questions, vector-only, no graph. RAGAS judge + hit@10/MRR.
#
# Submit full:
#   sbatch scripts/eval-bridge.sbatch
# Resume after a timeout:
#   sbatch --export=ALL,RESUME=1 scripts/eval-bridge.sbatch
# One half only:
#   sbatch --export=ALL,RERANK=off scripts/eval-bridge.sbatch
# Smoke (1 question, 2 combos):
#   sbatch --time=01:00:00 --export=ALL,SMOKE=1,LIMIT_QUESTIONS=1,LIMIT_COMBOS=2 scripts/eval-bridge.sbatch

set -uo pipefail
export HOME="${HOME:-/lustre/home/cchs/eaguayo}"
export STORE="${STORE:-/lustre/home/cchs/eaguayo}"
export LUSTRE="${LUSTRE:-/lustre/home/cchs/eaguayo}"

if ! type module >/dev/null 2>&1; then
    source /etc/profile.d/modules.sh 2>/dev/null || true
fi
module load cuda/12.8.0 2>/dev/null || true

ROOT="$LUSTRE/idearq-rag"
REPO="$STORE/idearq-rag"
LOGS="$ROOT/logs"
mkdir -p "$LOGS"

log() { echo "[$(date -Is)] $*"; }

export HF_HOME="${HF_HOME:-$REPO/huggingface}"
export HF_HUB_CACHE="${HF_HUB_CACHE:-$HF_HOME/hub}"
export TRANSFORMERS_OFFLINE=1
export HF_HUB_OFFLINE=1

PY="$HOME/envs/idearq-rag/bin/python"
OLLAMA_BIN="$HOME/services/ollama/bin/ollama"
OLLAMA_MODELS_DIR="$HOME/services/ollama/models"
PORT=11435
OLLAMA_HOME_DIR="${TMPDIR:-/tmp}/ollama-bridge-${SLURM_JOB_ID:-manual}"

# Bridge knobs.
export EVAL_NUM_PREDICT="${EVAL_NUM_PREDICT:-1024}"
export RAGAS_MAX_WORKERS="${RAGAS_MAX_WORKERS:-2}"
export RAGAS_JUDGE="${RAGAS_JUDGE:-hf.co/unsloth/Qwen3-14B-GGUF:Q6_K}"
export RAGAS_JUDGE_NUM_CTX="${RAGAS_JUDGE_NUM_CTX:-32768}"
export RAGAS_JUDGE_NUM_PREDICT="${RAGAS_JUDGE_NUM_PREDICT:-1024}"
export GEO_USE_CITY_COORDS="${GEO_USE_CITY_COORDS:-1}"
export GEO_CITY_COORDS_FILE="${GEO_CITY_COORDS_FILE:-$REPO/data/geo/capitales_provincias.csv}"
export CAP_PER_FILE="${CAP_PER_FILE:-3}"
# Generator reasoning: off for the grid unless overridden (0 off, 1 on).
export GEN_THINK="${GEN_THINK:-0}"
# Judge reasoning off: RAGAS asks for short JSON verdicts and reasoning tokens
# share the judge's num_predict budget, truncating the JSON.
export JUDGE_THINK="${JUDGE_THINK:-0}"
# Comma-separated src.config.LLMS keys; empty = the three historical models.
export BRIDGE_LLMS="${BRIDGE_LLMS:-}"

RERANK="${RERANK:-both}"
RESUME="${RESUME:-0}"
SMOKE="${SMOKE:-0}"
LIMIT_QUESTIONS="${LIMIT_QUESTIONS:-0}"
LIMIT_COMBOS="${LIMIT_COMBOS:-0}"
COMBO_OFFSET="${COMBO_OFFSET:-0}"
COMBO_STRIDE="${COMBO_STRIDE:-1}"
TAG="${TAG:-}"

log "=========================================================="
log "eval-bridge: node=$(hostname -s) job=${SLURM_JOB_ID:-?}"
log "RERANK=$RERANK RESUME=$RESUME SMOKE=$SMOKE LIMIT_QUESTIONS=$LIMIT_QUESTIONS LIMIT_COMBOS=$LIMIT_COMBOS OFFSET=$COMBO_OFFSET STRIDE=$COMBO_STRIDE TAG=$TAG"
log "judge=$RAGAS_JUDGE ctx=$RAGAS_JUDGE_NUM_CTX num_predict=$RAGAS_JUDGE_NUM_PREDICT | llms=${BRIDGE_LLMS:-default} gen_think=$GEN_THINK judge_think=$JUDGE_THINK | gen_num_predict=$EVAL_NUM_PREDICT | ragas_workers=$RAGAS_MAX_WORKERS"
if command -v nvidia-smi >/dev/null 2>&1; then
    log "GPU: $(nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>/dev/null | tr '\n' ';')"
else
    log "ERROR: nvidia-smi unavailable; this bridge requires a GPU"
    exit 2
fi
log "=========================================================="

if [ ! -x "$PY" ] || [ ! -x "$OLLAMA_BIN" ]; then
    log "ERROR: missing $PY or $OLLAMA_BIN"
    exit 2
fi
if [ ! -d "$OLLAMA_MODELS_DIR/manifests" ]; then
    log "ERROR: $OLLAMA_MODELS_DIR/manifests missing"
    exit 2
fi

# Private Ollama: judge and generators on this GPU, never the shared service.
mkdir -p "$OLLAMA_HOME_DIR"
export OLLAMA_HOME="$OLLAMA_HOME_DIR"
export OLLAMA_MODELS="$OLLAMA_MODELS_DIR"
export OLLAMA_HOST="127.0.0.1:$PORT"
export OLLAMA_VULKAN=false
export OLLAMA_MAX_LOADED_MODELS="${OLLAMA_MAX_LOADED_MODELS:-2}"
export OLLAMA_NUM_PARALLEL="${OLLAMA_NUM_PARALLEL:-2}"
export OLLAMA_KEEP_ALIVE="${OLLAMA_KEEP_ALIVE:-30m}"

log "starting private ollama at $OLLAMA_HOST (max_loaded=$OLLAMA_MAX_LOADED_MODELS parallel=$OLLAMA_NUM_PARALLEL)"
"$OLLAMA_BIN" serve > "$LOGS/ollama-bridge-${SLURM_JOB_ID:-manual}.log" 2>&1 &
OPID=$!

ready=0
for _ in $(seq 1 120); do
    if curl -sf --max-time 3 "http://127.0.0.1:$PORT/api/tags" >/dev/null 2>&1; then
        ready=1; break
    fi
    sleep 2
done
if [ "$ready" != "1" ]; then
    log "ERROR: private ollama did not start"
    tail -30 "$LOGS/ollama-bridge-${SLURM_JOB_ID:-manual}.log" || true
    kill "$OPID" 2>/dev/null || true
    exit 3
fi

# Required models: judge tag + tags of the effective BRIDGE_LLMS (from src/config.py).
if ! MODEL_LIST="$(cd "$REPO" && "$PY" - <<'PYEOF'
import os, sys
sys.path.insert(0, ".")
from src.config import LLMS
keys = [k.strip() for k in os.environ.get("BRIDGE_LLMS", "").split(",") if k.strip()]
keys = keys or ["Phi-4-mini", "Qwen3-4B-Instruct-2507", "Llama-3.2-3B-Instruct"]
unknown = [k for k in keys if k not in LLMS]
if unknown:
    sys.exit("unknown BRIDGE_LLMS keys: " + ", ".join(unknown))
tags = [os.environ["RAGAS_JUDGE"]] + [LLMS[k] for k in keys]
print("\n".join(dict.fromkeys(t.split("/", 2)[-1] if t.startswith("hf.co/") else t for t in tags)))
PYEOF
)"; then
    log "ERROR: could not resolve the model list from BRIDGE_LLMS"
    kill "$OPID" 2>/dev/null || true
    exit 2
fi
while IFS= read -r model; do
    [ -n "$model" ] || continue
    if ! curl -s --max-time 5 "http://127.0.0.1:$PORT/api/tags" | grep -qF "$model"; then
        log "ERROR: model not found in $OLLAMA_MODELS: $model"
        kill "$OPID" 2>/dev/null || true
        exit 3
    fi
done <<< "$MODEL_LIST"
log "private ollama ready pid=$OPID"

# Weaviate: on DRAGO the endpoint lives in ~/services/config/services.env,
# written by deploy/slurm/rag-services-cpu.sbatch (port 8090, not 8080).
# The NLSAS files under $ROOT are kept only as a fallback.
WEAVIATE_ENV="$HOME/services/config/services.env"
for candidate in "$WEAVIATE_ENV" "$ROOT/services-weaviate.env" "$ROOT/services.env"; do
    if [ -f "$candidate" ]; then
        WEAVIATE_ENV="$candidate"
        # shellcheck disable=SC1090
        source "$candidate"
        break
    fi
done
log "weaviate env=$WEAVIATE_ENV url=${WEAVIATE_URL:-missing}"

if [ -z "${WEAVIATE_URL:-}" ]; then
    log "ERROR: WEAVIATE_URL missing in $WEAVIATE_ENV / services.env"
    kill "$OPID" 2>/dev/null || true
    exit 3
fi

for _ in $(seq 1 180); do
    if curl -sf --max-time 3 "$WEAVIATE_URL/v1/.well-known/ready" >/dev/null 2>&1; then
        break
    fi
    sleep 5
done
if ! curl -sf --max-time 3 "$WEAVIATE_URL/v1/.well-known/ready" >/dev/null 2>&1; then
    log "ERROR: Weaviate not ready at $WEAVIATE_URL"
    kill "$OPID" 2>/dev/null || true
    exit 4
fi
log "Weaviate ready: $WEAVIATE_URL"
export GEO_WEAVIATE_URL="${GEO_WEAVIATE_URL:-$WEAVIATE_URL}"
log "geo route: url=$GEO_WEAVIATE_URL cities=$GEO_CITY_COORDS_FILE use_city_coords=$GEO_USE_CITY_COORDS cap_per_file=$CAP_PER_FILE"

ARGS=(--weaviate-url "$WEAVIATE_URL" --ollama-url "http://127.0.0.1:$PORT" --rerank "$RERANK"
      --combo-offset "$COMBO_OFFSET" --combo-stride "$COMBO_STRIDE" --tag "$TAG")
if [ "$SMOKE" = "1" ]; then ARGS+=(--smoke); fi
if [ "$RESUME" = "1" ]; then ARGS+=(--resume); fi
if [ "$LIMIT_QUESTIONS" != "0" ]; then ARGS+=(--limit-questions "$LIMIT_QUESTIONS"); fi
if [ "$LIMIT_COMBOS" != "0" ]; then ARGS+=(--limit-combos "$LIMIT_COMBOS"); fi

# GPU_MONITOR=1 samples GPU memory every 10 s (fit check, plan G3).
MON_PID=""
if [ "${GPU_MONITOR:-0}" = "1" ] && command -v nvidia-smi >/dev/null 2>&1; then
    nvidia-smi --query-gpu=timestamp,name,memory.used,memory.total,utilization.gpu \
        --format=csv -l 10 > "$LOGS/gpu-${SLURM_JOB_ID:-manual}.csv" 2>&1 &
    MON_PID=$!
    log "gpu monitor -> $LOGS/gpu-${SLURM_JOB_ID:-manual}.csv"
fi

log "exec: $PY $REPO/scripts/run_bridge.py ${ARGS[*]}"
"$PY" "$REPO/scripts/run_bridge.py" "${ARGS[@]}"
rc=$?
[ -n "$MON_PID" ] && kill "$MON_PID" 2>/dev/null || true
log "run_bridge exit=$rc"
kill "$OPID" 2>/dev/null || true
exit "$rc"
