#!/bin/bash
#SBATCH -J probe-question
#SBATCH -p viz
#SBATCH -A csic_viz
#SBATCH -t 00:30:00
#SBATCH -N 1
#SBATCH -n 1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --gres=gpu:t4:1
#SBATCH -o /mnt/lustre/scratch/nlsas/home/csic/usi/eag/idearq-rag/logs/probe-question-%j.out
#SBATCH -e /mnt/lustre/scratch/nlsas/home/csic/usi/eag/idearq-rag/logs/probe-question-%j.err
#SBATCH --export=ALL

set -uo pipefail
export HOME="${HOME:-/home/csic/usi/eag}"
export STORE="${STORE:-/mnt/netapp1/Store_CSIC/home/csic/usi/eag}"
export LUSTRE="${LUSTRE:-/mnt/lustre/scratch/nlsas/home/csic/usi/eag}"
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
export OLLAMA_MODELS="$REPO/ollama/models"
export OLLAMA_HOST="127.0.0.1:11435"
export OLLAMA_VULKAN=false
export OLLAMA_MAX_LOADED_MODELS=2
export OLLAMA_NUM_PARALLEL=1
export OLLAMA_KEEP_ALIVE=10m
mkdir -p "$OLLAMA_HOME"

"$ROOT/ollama/bin/ollama" serve > "$LOG/ollama-probe-${SLURM_JOB_ID:-manual}.log" 2>&1 &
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

source "$ROOT/services-weaviate.env"
export GEO_WEAVIATE_URL="${GEO_WEAVIATE_URL:-$WEAVIATE_URL}"
export GEO_USE_CITY_COORDS=1
export GEO_CITY_COORDS_FILE="${GEO_CITY_COORDS_FILE:-$REPO/data/geo/capitales_provincias.csv}"

echo "[$(date -Is)] node=$(hostname -s) weaviate=$WEAVIATE_URL geo=$GEO_WEAVIATE_URL"
echo "[$(date -Is)] models=$OLLAMA_MODELS city_table=$GEO_CITY_COORDS_FILE"
echo "[$(date -Is)] question=${PROBE_QUESTION:-default}"

"$ROOT/env_rag/bin/python" "$REPO/scripts/probe_question.py"
