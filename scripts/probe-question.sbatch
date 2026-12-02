#!/bin/bash
#SBATCH -J probe-question
#SBATCH -p gpu
#SBATCH -t 00:30:00
#SBATCH -N 1
#SBATCH -n 1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --gres=gpu:a100:1
#SBATCH -o /lustre/home/cchs/eaguayo/idearq-rag/logs/probe-question-%j.out
#SBATCH -e /lustre/home/cchs/eaguayo/idearq-rag/logs/probe-question-%j.err
#SBATCH --export=ALL

set -uo pipefail
export HOME="${HOME:-/lustre/home/cchs/eaguayo}"
export STORE="${STORE:-/lustre/home/cchs/eaguayo}"
export LUSTRE="${LUSTRE:-/lustre/home/cchs/eaguayo}"
ROOT="$LUSTRE/idearq-rag"
REPO="$STORE/idearq-rag"
LOG="$ROOT/logs"
mkdir -p "$LOG"

if ! type module >/dev/null 2>&1; then
  source /etc/profile.d/modules.sh 2>/dev/null || true
fi
module load cesga/2025 2>/dev/null || true
module load cuda/12.8.0 2>/dev/null || true

export HF_HOME="$REPO/huggingface"
export HF_HUB_CACHE="$HF_HOME/hub"
export TRANSFORMERS_OFFLINE=1
export HF_HUB_OFFLINE=1

export OLLAMA_HOME="${TMPDIR:-/tmp}/ollama-probe-${SLURM_JOB_ID:-manual}"
export OLLAMA_MODELS="$HOME/services/ollama/models"
export OLLAMA_HOST="127.0.0.1:11435"
export OLLAMA_VULKAN=false
export OLLAMA_MAX_LOADED_MODELS=2
export OLLAMA_NUM_PARALLEL=1
export OLLAMA_KEEP_ALIVE=10m
mkdir -p "$OLLAMA_HOME"

"$HOME/services/ollama/bin/ollama" serve > "$LOG/ollama-probe-${SLURM_JOB_ID:-manual}.log" 2>&1 &
OLLAMA_PID=$!
trap 'kill "$OLLAMA_PID" 2>/dev/null || true' EXIT

for _ in $(seq 1 60); do
  if curl -sf --max-time 2 http://127.0.0.1:11435/api/tags >/dev/null 2>&1; then
    break
  fi
  sleep 2
done
if ! curl -sf --max-time 3 http://127.0.0.1:11435/api/tags >/dev/null 2>&1; then
  echo "ERROR: private ollama not ready"; tail -60 "$LOG/ollama-probe-${SLURM_JOB_ID:-manual}.log"; exit 1
fi

source "$HOME/services/config/services.env"
export GEO_WEAVIATE_URL="${GEO_WEAVIATE_URL:-$WEAVIATE_URL}"
export GEO_USE_CITY_COORDS=1
export GEO_CITY_COORDS_FILE="${GEO_CITY_COORDS_FILE:-$REPO/data/geo/capitales_provincias.csv}"

echo "[$(date -Is)] node=$(hostname -s) weaviate=$WEAVIATE_URL geo=$GEO_WEAVIATE_URL"
echo "[$(date -Is)] models=$OLLAMA_MODELS city_table=$GEO_CITY_COORDS_FILE"
echo "[$(date -Is)] question=${PROBE_QUESTION:-default}"

"$HOME/envs/idearq-rag/bin/python" "$REPO/scripts/probe_question.py"
