#!/bin/bash

# NLSAS LEGACY — not runnable on DRAGO.
# This file describes the retired NLSAS/CESGA layout
# (/mnt/lustre/scratch/nlsas/..., /mnt/netapp1/...). On DRAGO use
#   deploy/slurm/rag-services-cpu.sbatch  (Weaviate via apptainer)
#   deploy/slurm/rag-ollama.sbatch        (Ollama on -p gpu)
# Two full-stack starters in one tree would race for the same vectordb.
#SBATCH -J viz-geo-check
#SBATCH -p viz
#SBATCH -N 1
#SBATCH -n 1
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=08:00:00
#SBATCH -o /mnt/lustre/scratch/nlsas/home/csic/usi/eag/idearq-rag/logs/viz-geo-check-%j.out
#SBATCH -e /mnt/lustre/scratch/nlsas/home/csic/usi/eag/idearq-rag/logs/viz-geo-check-%j.err

# ============================================================
# IDEArq RAG — verification run of the GeoJSON filter route.
#
# What it checks, end to end, on a compute node:
#   * the five GeoJSON questions route to filter:<kind> instead of top-k;
#   * the three PDF/bibliographic control questions stay on top-k;
#   * hit@k and MRR (deterministic, no LLM) against data/eval_gold_labels.py;
#   * faithfulness + answer_correctness as answer-level sanity;
#   * graph context still appended (GRAPH_CONTEXT=True).
#
# Runs against all-MiniLM-L6-v2 -> collection IdearqMiniLM_800_50_v2, which is the
# collection carrying the geo enrichment (bp_*, periodo, region). The evaluation
# collection (IdearqGTE_800_50_v2) is still un-backfilled on purpose.
#
# Does NOT start Weaviate/Ollama: it waits for the persistent services job.
# ============================================================

set -uo pipefail

export HOME="${HOME:-/home/csic/usi/eag}"
export STORE="${STORE:-/mnt/netapp1/Store_CSIC/home/csic/usi/eag}"
export LUSTRE="${LUSTRE:-/mnt/lustre/scratch/nlsas/home/csic/usi/eag}"

if ! type module >/dev/null 2>&1; then
    # shellcheck disable=SC1091
    source /etc/profile.d/modules.sh 2>/dev/null || true
fi

LOGS="$LUSTRE/idearq-rag/logs"
mkdir -p "$LOGS"

log() { echo "[$(date -Is)] $*"; }

NOTEBOOK="$STORE/idearq-rag/notebooks/evaluation/viz-geo-check.ipynb"
OUT_NB="$LOGS/viz-geo-check-${SLURM_JOB_ID:-manual}.ipynb"
SERVICES_ENV="$LUSTRE/idearq-rag/services.env"
JUPYTER="$LUSTRE/idearq-rag/env_rag/bin/jupyter"

log "=========================================================="
log "viz-geo-check: node=$(hostname -s) job=${SLURM_JOB_ID:-?}"
log "notebook=$NOTEBOOK"
log "output=$OUT_NB"
log "=========================================================="

if [ ! -x "$JUPYTER" ]; then
    log "ERROR: env_rag jupyter not found under $LUSTRE/idearq-rag"
    exit 2
fi
if [ ! -f "$NOTEBOOK" ]; then
    log "ERROR: notebook not found: $NOTEBOOK"
    exit 2
fi

# ---- persistent services must be READY before we touch Weaviate ----
WEAVIATE_URL=""; OLLAMA_URL=""
if [ -f "$SERVICES_ENV" ]; then
    # shellcheck disable=SC1090
    ( set +u; source "$SERVICES_ENV" ) >/dev/null 2>&1 || true
    WEAVIATE_URL="$( ( set +u; source "$SERVICES_ENV" 2>/dev/null; eval echo "\${WEAVIATE_URL:-}" ) )"
    OLLAMA_URL="$(   ( set +u; source "$SERVICES_ENV" 2>/dev/null; eval echo "\${OLLAMA_URL:-}" ) )"
fi
log "services: WEAVIATE_URL=${WEAVIATE_URL:-<unset>} OLLAMA_URL=${OLLAMA_URL:-<unset>}"

# -------------------------------------------------------------------
# Persistent services: do NOT run start_rag.sh here. Weaviate + Ollama
# are kept alive by rag-services.sbatch; a second Weaviate on the same
# vectordb would corrupt it.
# -------------------------------------------------------------------

# The notebook derives PROJECT_ROOT from the kernel cwd: without src/ next to
# it, "from src..." fails, so execute from notebooks/evaluation/.
cd "$STORE/idearq-rag/notebooks/evaluation" || { log "ERROR: cannot cd"; exit 2; }

# Cell 1 resolves the Ollama node from services.env; if that file is stale the
# notebook raises and we would waste the whole allocation, so sanity-check it.
if ! grep -q 'OLLAMA_URL=' "$SERVICES_ENV" 2>/dev/null; then
    log "WARN: no OLLAMA_URL in $SERVICES_ENV - notebook will resolve it or fail fast"
fi

log "exec: jupyter nbconvert --execute -> $OUT_NB"
"$JUPYTER" nbconvert \
    --to notebook \
    --execute "$NOTEBOOK" \
    --ExecutePreprocessor.timeout=25200 \
    --output "$OUT_NB" \
    --ExecutePreprocessor.cwd="$STORE/idearq-rag/notebooks/evaluation" 2>&1
rc=$?

log "nbconvert exit=$rc"
if [ "$rc" -eq 0 ]; then
    log "OK: finished -> $OUT_NB"
    log "CSV: $STORE/idearq-rag/data/results/eval_ablation_retrieval_viz_geocheck_*.csv"
else
    log "FAILED (rc=$rc). Inspect: $OUT_NB and $LOGS/viz-geo-check-${SLURM_JOB_ID:-?}.*"
fi
exit "$rc"