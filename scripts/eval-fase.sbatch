#!/bin/bash
#SBATCH -J eval-fase
#SBATCH -p generic
#SBATCH -N 1
#SBATCH -n 1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH -o /lustre/home/cchs/eaguayo/idearq-rag/logs/eval-fase-%j.out
#SBATCH -e /lustre/home/cchs/eaguayo/idearq-rag/logs/eval-fase-%j.err

# ============================================================
# IDEArq RAG — one evaluation phase (run_fase.py) on Slurm.
#
# DRAGO layout: one tree under $HOME (/lustre/home/cchs/eaguayo), so STORE
# and LUSTRE share the same prefix and the venv lives in
# $HOME/envs/idearq-rag. Partitions available: generic (15d), long (30d),
# express (10h). There is no short/medium/viz partition on DRAGO.
#
# --time is NOT fixed here: override at submit time, e.g.
#   sbatch --time=02:00:00 scripts/eval-fase.sbatch
# DRAGO has no JobSubmitPlugins, so QOS/partition is NOT derived from --time:
# keep -p on a partition that exists (generic|long|express) and never pass
# --qos by hand. --mem stays explicit on purpose.
#
# Phase knobs — export before submit (or edit defaults below):
#   export FASE=A SMOKE=1 RESUME=1
#   export BASE_STRATEGY=hybrid_0.5 GRAPH=0 WORKERS=1
# ============================================================

set -uo pipefail

export HOME="${HOME:-/lustre/home/cchs/eaguayo}"
export STORE="${STORE:-/lustre/home/cchs/eaguayo}"
export LUSTRE="${LUSTRE:-/lustre/home/cchs/eaguayo}"

# Modules (same pattern as rag-services.sbatch; harmless if already loaded).
if ! type module >/dev/null 2>&1; then
    # shellcheck disable=SC1091
    source /etc/profile.d/modules.sh 2>/dev/null || true
fi

mkdir -p "$LUSTRE/idearq-rag/logs"

log() { echo "[$(date -Is)] $*"; }

log "=========================================================="
log "eval-fase: node=$(hostname -s) job=${SLURM_JOB_ID:-?}"
log "STORE=$STORE"
log "LUSTRE=$LUSTRE"
log "FASE=${FASE:-A} SMOKE=${SMOKE:-0} RESUME=${RESUME:-0}"
log "BASE_STRATEGY=${BASE_STRATEGY:-} GRAPH=${GRAPH:-} WORKERS=${WORKERS:-1}"
log "=========================================================="

# ------------------------------------------------------------
# Persistent services: do NOT start_rag.sh here.
# Weaviate + Ollama are kept alive by rag-services.sbatch (7d long job).
# Starting a second Weaviate on the same vectordb would corrupt it.
# Residual Weaviate guard: run_fase.py health-checks WEAVIATE_URL and
# refuses to start while it is not ready; it prints remediation
# (scancel the residual non-persistent job) and does NOT scancel by
# itself unless you pass --kill-residual-weaviate with a stale PID.
# ------------------------------------------------------------
SERVICES_ENV="$HOME/services/config/services.env"
if [ -f "$SERVICES_ENV" ]; then
    # shellcheck disable=SC1090
    source "$SERVICES_ENV"
    log "services.env: WEAVIATE_URL=${WEAVIATE_URL:-?} OLLAMA_URL=${OLLAMA_URL:-?}"
else
    log "WARN: $SERVICES_ENV missing — run_fase.py will fall back to env/.env"
fi

# ------------------------------------------------------------
# Python: the project virtualenv on Lustre (falls back to STORE copy).
# ------------------------------------------------------------
PY="$HOME/envs/idearq-rag/bin/python"
if [ ! -x "$PY" ]; then
    log "ERROR: venv python not found under $LUSTRE or $STORE (expected $HOME/envs/idearq-rag)"
    exit 2
fi

# Ronda 3: Q33 necesita la tabla de capitales para «capital de Jaén».
export GEO_USE_CITY_COORDS="${GEO_USE_CITY_COORDS:-1}"
export GEO_CITY_COORDS_FILE="${GEO_CITY_COORDS_FILE:-$STORE/idearq-rag/data/geo/capitales_provincias.csv}"

ARGS=(--fase "${FASE:-A}")
if [ "${SMOKE:-0}" = "1" ]; then
    ARGS+=(--smoke)
fi
if [ "${RESUME:-0}" = "1" ]; then
    ARGS+=(--resume)
fi
if [ -n "${BASE_STRATEGY:-}" ]; then
    ARGS+=(--base-strategy "$BASE_STRATEGY")
fi
# GRAPH only applies to fase G: 1 = --graph, 0 = --no-graph, unset = both.
case "${GRAPH:-}" in
    1) ARGS+=(--graph) ;;
    0) ARGS+=(--no-graph) ;;
    *) : ;;
esac
if [ -n "${WORKERS:-}" ]; then
    ARGS+=(--workers "$WORKERS")
fi

log "exec: $PY $STORE/idearq-rag/scripts/run_fase.py ${ARGS[*]}"
exec "$PY" "$STORE/idearq-rag/scripts/run_fase.py" "${ARGS[@]}"
