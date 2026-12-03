#!/bin/bash
#SBATCH -J rag-ollama
#SBATCH -p gpu
#SBATCH -t 7-00:00:00
#SBATCH -N 1
#SBATCH -n 1
#SBATCH --cpus-per-task=16
#SBATCH --mem=64G
#SBATCH --gres=gpu:a100:1        # también válido: gpu:h200:1 (DRAGO: a100:4 / h200:8)
#SBATCH -o /lustre/home/cchs/eaguayo/services/logs/rag-ollama-%j.out
#SBATCH -e /lustre/home/cchs/eaguayo/services/logs/rag-ollama-%j.err

set -Eeuo pipefail

START_SCRIPT="$HOME/services/ollama/start_ollama.sh"
SERVICES_ENV="$HOME/services/config/ollama.env"
LOG_FILE="$HOME/services/logs/ollama.log"

log() {
    echo "[$(date -Is)] $*"
}

log "Inicio del trabajo Slurm ${SLURM_JOB_ID:-?}"
log "Nodo: $(hostname -s)"

# Evitar iniciar otra instancia si Ollama ya responde en este nodo.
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

bash "$START_SCRIPT"
rc=$?
if [ "$rc" -ne 0 ]; then
    log "ERROR: start_ollama.sh devolvió $rc"
    tail -40 "$LOG_FILE" || true
    exit "$rc"
fi

# Mantener el job vivo mientras Ollama siga respondiendo.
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
