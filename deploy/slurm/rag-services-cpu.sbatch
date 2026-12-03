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

# ============================================================
# IDEArq RAG - long-lived Weaviate on DRAGO (apptainer, port 8090).
#
# Self-chaining: every run queues its successor with
# --dependency=afterany:<this job>, so when this job ends for any reason
# (7-day limit, crash, node failure, hung Weaviate) the next one starts and
# Weaviate comes back. afterany guarantees the successor never overlaps this
# job: there is never more than one Weaviate on the same vectordb.
#
# Stop the chain:
#   touch ~/services/config/weaviate.nochain
#   scancel -n rag-weaviate
# Resume it: rm ~/services/config/weaviate.nochain &&
#   sbatch ~/services/weaviate/rag-services-cpu.sbatch
#
# Crash-loop guard: a run that ends in less than CHAIN_MIN_RUN_S counts as a
# fast failure; after CHAIN_MAX_FAST_FAILS in a row the queued successor is
# cancelled and the chain stops (fix the cause, delete the counter file,
# resubmit). A run that lasts longer resets the counter.
# ============================================================

set -Eeuo pipefail

START_SCRIPT="${START_SCRIPT:-$HOME/services/weaviate/start_weaviate.sh}"
CONFIG_DIR="${CONFIG_DIR:-$HOME/services/config}"
SERVICES_ENV="$CONFIG_DIR/weaviate.env"
LOG_FILE="${LOG_FILE:-$HOME/services/logs/weaviate.log}"
# Successors are submitted from an installed copy, not from the repo: the repo
# path changes with the checked-out branch and could vanish or regress.
# Install/update: cp deploy/slurm/rag-services-cpu.sbatch ~/services/weaviate/
CHAIN_SCRIPT="${CHAIN_SCRIPT:-$HOME/services/weaviate/rag-services-cpu.sbatch}"
NOCHAIN_FILE="$CONFIG_DIR/weaviate.nochain"
FAILS_FILE="$CONFIG_DIR/weaviate.chain_fast_failures"
CHAIN_MIN_RUN_S="${CHAIN_MIN_RUN_S:-600}"
CHAIN_MAX_FAST_FAILS="${CHAIN_MAX_FAST_FAILS:-3}"
# Restart a Weaviate whose process is alive but whose ready endpoint fails
# this many checks in a row (30 s apart): 10 -> about 5 minutes.
MAX_UNREADY_CHECKS="${MAX_UNREADY_CHECKS:-10}"

JOB_START_S="$(date +%s)"
SUCCESSOR=""
WEAVIATE_PID=""

log() {
    echo "[$(date -Is)] $*"
}

log "Inicio del trabajo Slurm ${SLURM_JOB_ID:-?}"
log "Nodo: $(hostname -s)"
mkdir -p "$CONFIG_DIR"

# ------------------------------------------------------------
# 1. Never start a second instance over the same data directory.
#    Check the full recorded URL: on DRAGO Weaviate listens on 8090, while
#    8080 belongs to a node agent that answers every request with a 404.
# ------------------------------------------------------------
if [[ -f "$SERVICES_ENV" ]]; then
    OLD_URL="$(sed -n 's/^export WEAVIATE_URL="\([^"]*\)".*/\1/p' \
        "$SERVICES_ENV" | tail -1)"
    if [[ -n "$OLD_URL" ]] &&
       curl -fsS --connect-timeout 2 --max-time 3 \
       "${OLD_URL}/v1/.well-known/ready" >/dev/null 2>&1; then
        log "ERROR: ya responde Weaviate en ${OLD_URL}."
        log "No se inicia otra instancia sobre el mismo directorio de datos."
        exit 1
    fi
fi

# ------------------------------------------------------------
# 2. Queue the successor before starting, so a crash during start-up is
#    covered too. Skip it when the chain is stopped or a successor exists.
# ------------------------------------------------------------
queue_successor() {
    if [[ -f "$NOCHAIN_FILE" ]]; then
        log "Encadenado desactivado ($NOCHAIN_FILE existe): no se encola sucesor."
        return 0
    fi
    if [[ -z "${SLURM_JOB_ID:-}" ]]; then
        log "Fuera de Slurm: no se encola sucesor."
        return 0
    fi
    local pending
    pending="$(squeue -h -u "$USER" -n rag-weaviate -t PENDING -o '%i' 2>/dev/null \
        | grep -v "^${SLURM_JOB_ID}\$" | head -1 || true)"
    if [[ -n "$pending" ]]; then
        log "Ya hay un sucesor en cola ($pending): no se encola otro."
        return 0
    fi
    SUCCESSOR="$(sbatch --parsable --dependency="afterany:${SLURM_JOB_ID}" \
        "$CHAIN_SCRIPT" 2>&1)" || {
        log "AVISO: no se pudo encolar el sucesor: $SUCCESSOR"
        SUCCESSOR=""
        return 0
    }
    SUCCESSOR="${SUCCESSOR%%;*}"
    log "Sucesor encolado: $SUCCESSOR (afterany:${SLURM_JOB_ID})"
}

# ------------------------------------------------------------
# 3. On exit: stop Weaviate and apply the crash-loop guard.
# ------------------------------------------------------------
cleanup() {
    local rc=$?
    trap - EXIT TERM INT
    log "Finalizando el trabajo (rc=$rc)."
    if [[ -n "$WEAVIATE_PID" ]] && kill -0 "$WEAVIATE_PID" 2>/dev/null; then
        kill "$WEAVIATE_PID" 2>/dev/null || true
    fi

    local ran=$(( $(date +%s) - JOB_START_S ))
    if (( ran < CHAIN_MIN_RUN_S )); then
        local fails=0
        [[ -f "$FAILS_FILE" ]] && fails="$(cat "$FAILS_FILE" 2>/dev/null || echo 0)"
        [[ "$fails" =~ ^[0-9]+$ ]] || fails=0
        fails=$(( fails + 1 ))
        echo "$fails" > "$FAILS_FILE"
        log "Fallo rapido $fails/$CHAIN_MAX_FAST_FAILS (duro ${ran}s < ${CHAIN_MIN_RUN_S}s)."
        if (( fails >= CHAIN_MAX_FAST_FAILS )); then
            log "ERROR: $fails fallos rapidos seguidos; se detiene el encadenado."
            if [[ -n "$SUCCESSOR" ]]; then
                scancel "$SUCCESSOR" 2>/dev/null || true
                log "Sucesor $SUCCESSOR cancelado. Revisar $LOG_FILE, borrar $FAILS_FILE y reenviar."
            fi
        fi
    else
        rm -f "$FAILS_FILE"
    fi
    exit "$rc"
}
trap cleanup EXIT
trap 'exit 143' TERM INT

queue_successor

# ------------------------------------------------------------
# 4. Start Weaviate and watch it.
# ------------------------------------------------------------
bash "$START_SCRIPT"

[[ -f "$SERVICES_ENV" ]] || {
    log "ERROR: no se genero $SERVICES_ENV"
    exit 1
}

# shellcheck disable=SC1090
source "$SERVICES_ENV"

[[ -n "${WEAVIATE_PID:-}" ]] || {
    log "ERROR: falta WEAVIATE_PID"
    exit 1
}

log "Weaviate PID=$WEAVIATE_PID"
log "Weaviate URL=$WEAVIATE_URL"

unready=0
while true; do
    if ! kill -0 "$WEAVIATE_PID" 2>/dev/null; then
        log "ERROR: el proceso de Weaviate ha terminado."
        tail -40 "$LOG_FILE" 2>/dev/null || true
        exit 1
    fi

    if curl -fsS --connect-timeout 3 --max-time 5 \
        "$WEAVIATE_URL/v1/.well-known/ready" >/dev/null 2>&1; then
        unready=0
    else
        unready=$(( unready + 1 ))
        log "AVISO: Weaviate no responde ($unready/$MAX_UNREADY_CHECKS)."
        if (( unready >= MAX_UNREADY_CHECKS )); then
            log "ERROR: Weaviate colgado; se termina para que el sucesor lo reinicie."
            exit 1
        fi
    fi

    sleep 30
done
