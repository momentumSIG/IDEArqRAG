#!/bin/bash
#SBATCH -J rag-weaviate
#SBATCH -p generic
#SBATCH -t 7-00:00:00
#SBATCH -N 1
#SBATCH -n 1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH -o /lustre/home/cchs/eaguayo/services/logs/rag-weaviate-%j.out
#SBATCH -e /lustre/home/cchs/eaguayo/services/logs/rag-weaviate-%j.err

set -Eeuo pipefail

START_SCRIPT="$HOME/services/weaviate/start_weaviate.sh"
SERVICES_ENV="$HOME/services/config/weaviate.env"
LOG_FILE="$HOME/services/logs/weaviate.log"

log() {
    echo "[$(date -Is)] $*"
}

log "Inicio del trabajo Slurm ${SLURM_JOB_ID:-?}"
log "Nodo: $(hostname -s)"

# Evitar iniciar otra instancia si Weaviate ya responde en este nodo.
if [[ -f "$SERVICES_ENV" ]]; then
    # Leer únicamente el host registrado; no cargar variables antiguas.
    OLD_HOST="$(sed -n 's/^export WEAVIATE_HOST="\([^"]*\)".*/\1/p' \
        "$SERVICES_ENV" | tail -1)"

    if [[ -n "$OLD_HOST" ]] &&
       curl -fsS --connect-timeout 2 --max-time 3 \
       "http://${OLD_HOST}:8080/v1/.well-known/ready" >/dev/null 2>&1; then
        log "ERROR: ya responde Weaviate en ${OLD_HOST}:8080."
        log "No se inicia otra instancia sobre el mismo directorio de datos."
        exit 1
    fi
fi

bash "$START_SCRIPT"

[[ -f "$SERVICES_ENV" ]] || {
    log "ERROR: no se generó $SERVICES_ENV"
    exit 1
}

# Cargar el estado específico de Weaviate.
# shellcheck disable=SC1090
source "$SERVICES_ENV"

[[ -n "${WEAVIATE_PID:-}" ]] || {
    log "ERROR: falta WEAVIATE_PID"
    exit 1
}

cleanup() {
    log "Finalizando el trabajo."
    if kill -0 "$WEAVIATE_PID" 2>/dev/null; then
        kill "$WEAVIATE_PID" 2>/dev/null || true
    fi
}
trap cleanup EXIT TERM INT

log "Weaviate PID=$WEAVIATE_PID"
log "Weaviate URL=$WEAVIATE_URL"

while true; do
    if ! kill -0 "$WEAVIATE_PID" 2>/dev/null; then
        log "ERROR: el proceso de Weaviate ha terminado."
        tail -40 "$LOG_FILE" 2>/dev/null || true
        exit 1
    fi

    if ! curl -fsS --connect-timeout 3 --max-time 5 \
        "$WEAVIATE_URL/v1/.well-known/ready" >/dev/null 2>&1; then
        log "AVISO: Weaviate no responde al endpoint de disponibilidad."
    fi

    sleep 30
done
