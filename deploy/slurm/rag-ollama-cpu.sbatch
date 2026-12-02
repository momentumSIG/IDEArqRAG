#!/bin/bash
#SBATCH -J rag-ollama-cpu
#SBATCH -p generic
#SBATCH -t 7-00:00:00
#SBATCH -N 1
#SBATCH -n 1
#SBATCH --cpus-per-task=16
#SBATCH --mem=64G
#SBATCH -o /lustre/home/cchs/eaguayo/services/logs/rag-ollama-%j.out
#SBATCH -e /lustre/home/cchs/eaguayo/services/logs/rag-ollama-%j.err

# ============================================================
# IDEArq RAG - Ollama on DRAGO, CPU-only variant.
#
# Why it exists: on 2026-12-02 the `gpu` partition had every A100 and
# H200 allocated (AllocTRES gres/gpu=4/4 and 8/8) and the GPU submission
# (job 2357860) was given StartTime a week away. Waiting for a GPU only to
# verify the stack is not worth it: a CPU instance answers on the same
# endpoint, so the notebook smoke and any evaluation run unchanged, just
# slower. Slower inference means the same numbers, not different ones.
#
# There is exactly ONE Ollama: never submit this together with
# rag-ollama.sbatch. Both write the same services.env and both bind 11434.
# ============================================================

set -Eeuo pipefail

START_SCRIPT="$HOME/services/ollama/start_ollama.sh"
SERVICES_ENV="$HOME/services/config/ollama.env"
LOG_FILE="$HOME/services/logs/ollama.log"

log() {
    echo "[$(date -Is)] $*"
}

log "Inicio del trabajo Slurm ${SLURM_JOB_ID:-?}"
log "Nodo: $(hostname -s) (CPU only, ${SLURM_CPUS_PER_TASK:-?} cpus)"

# Never start a second instance over the same models.
if [[ -f "$SERVICES_ENV" ]]; then
    OLD_HOST="$(sed -n 's/^export OLLAMA_HOST_NODE="\([^"]*\)".*/\1/p' \
        "$SERVICES_ENV" | tail -1)"

    if [[ -n "$OLD_HOST" ]] &&
       curl -fsS --connect-timeout 2 --max-time 3 \
       "http://${OLD_HOST}:11434/api/tags" >/dev/null 2>&1; then
        log "ERROR: ya responde Ollama en ${OLD_HOST}:11434."
        log "No se inicia otra instancia sobre los mismos modelos."
        exit 1
    fi
fi

# Keep CPU parallelism for inference only; do not oversubscribe the node.
export OLLAMA_NUM_PARALLEL="${OLLAMA_NUM_PARALLEL:-1}"
export OLLAMA_MAX_LOADED_MODELS="${OLLAMA_MAX_LOADED_MODELS:-1}"

bash "$START_SCRIPT"
rc=$?
if [ "$rc" -ne 0 ]; then
    log "ERROR: start_ollama.sh devolvio $rc"
    tail -40 "$LOG_FILE" || true
    exit "$rc"
fi

# shellcheck disable=SC1090
source "$SERVICES_ENV" 2>/dev/null || true
log "Ollama PID=${OLLAMA_PID:-?}  URL=${OLLAMA_URL:-?}"

while :; do
    if [[ -n "${OLLAMA_PID:-}" ]] && ! kill -0 "$OLLAMA_PID" 2>/dev/null; then
        log "ERROR: Ollama (PID $OLLAMA_PID) ha muerto."
        tail -30 "$LOG_FILE" || true
        exit 1
    fi
    sleep 60
done
