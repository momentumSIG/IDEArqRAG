#!/bin/bash
#SBATCH -J rag-pilot-worker
#SBATCH -p generic
#SBATCH -t 7-00:00:00
#SBATCH -N 1
#SBATCH -n 1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH -o /lustre/home/cchs/eaguayo/services/logs/rag-pilot-worker-%j.out
#SBATCH -e /lustre/home/cchs/eaguayo/services/logs/rag-pilot-worker-%j.err

# Worker de la cola Upstash del piloto Vercel (odd/tasks/vercel-pilot.md S8).
# NO arranca Weaviate ni Ollama: lee sus URLs de services.env.
# Nunca imprimir secretos: sin `set -x`, el token no se hace echo.

set -Eeuo pipefail
set +x

REPO="$HOME/idearq-rag"
VENV="/lustre/home/cchs/eaguayo/envs/idearq-rag"
SERVICES_ENV="$HOME/services/config/services.env"
PILOT_ENV="$HOME/services/config/pilot.env"
HEARTBEAT_KEY="pilot:worker:heartbeat"

log() {
    echo "[$(date -Is)] $*"
}

log "Inicio del trabajo Slurm ${SLURM_JOB_ID:-?}"
log "Nodo: $(hostname -s)"

[[ -f "$PILOT_ENV" ]] || {
    log "ERROR: falta $PILOT_ENV (UPSTASH_REDIS_REST_URL/TOKEN); créalo a mano."
    exit 1
}
[[ -f "$SERVICES_ENV" ]] || {
    log "ERROR: falta $SERVICES_ENV (servicios Weaviate/Ollama no iniciados)."
    exit 1
}

# shellcheck disable=SC1090
source "$SERVICES_ENV"
# shellcheck disable=SC1090
source "$PILOT_ENV"

: "${UPSTASH_REDIS_REST_URL:?falta UPSTASH_REDIS_REST_URL en pilot.env}"
: "${UPSTASH_REDIS_REST_TOKEN:?falta UPSTASH_REDIS_REST_TOKEN en pilot.env}"
export UPSTASH_REDIS_REST_URL UPSTASH_REDIS_REST_TOKEN

# Un solo worker: si el latido en Redis es más joven que 30 s (clave con
# EX 30), ya hay otro worker vivo. La cabecera se pasa por stdin (curl -K -) para
# que el token no aparezca en la lista de procesos ni en logs.
HB="$(printf 'header = "Authorization: Bearer %s"\n' "$UPSTASH_REDIS_REST_TOKEN" |
    curl -fsS --connect-timeout 5 --max-time 10 -K - \
        -X POST -H 'Content-Type: application/json' \
        -d "[\"GET\",\"${HEARTBEAT_KEY}\"]" \
        "$UPSTASH_REDIS_REST_URL" 2>/dev/null)" || {
    log "ERROR: no se pudo consultar el latido en Redis (red o credenciales)."
    exit 1
}
if [[ "$HB" =~ \"result\"[[:space:]]*:[[:space:]]*\"[^\"]+\" ]]; then
    log "ERROR: ya hay un worker con latido activo ($HEARTBEAT_KEY)."
    log "No se inicia otro; espera 30 s tras cancelar el anterior."
    exit 1
fi

# Entorno Python / HF sin red (modelos en caché local).
# shellcheck disable=SC1091
source "$VENV/bin/activate"
export HF_HOME="$HOME/idearq-rag/huggingface"
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export HF_DATASETS_OFFLINE=1
export TOKENIZERS_PARALLELISM=false

cd "$REPO"
log "Weaviate URL=${WEAVIATE_URL:-?}"
log "Ollama URL=${OLLAMA_URL:-?}"
log "Arrancando worker"

# SIGTERM (scancel) -> el worker termina el bucle de forma limpia.
python -u -m src.pilot_worker &
WORKER_PID=$!
trap 'log "Señal recibida; deteniendo worker."; kill -TERM "$WORKER_PID" 2>/dev/null || true' TERM INT

set +e
wait "$WORKER_PID"
RC=$?
if [[ $RC -gt 128 ]]; then   # wait interrumpido por la señal: espera al worker
    wait "$WORKER_PID"
    RC=$?
fi
set -e
log "Worker finalizado rc=$RC"
exit "$RC"
