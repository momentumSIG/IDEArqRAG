#!/bin/bash

# NLSAS LEGACY — not runnable on DRAGO.
# This file describes the retired NLSAS/CESGA layout
# (/mnt/lustre/scratch/nlsas/..., /mnt/netapp1/...). On DRAGO use
#   deploy/slurm/rag-services-cpu.sbatch  (Weaviate via apptainer)
#   deploy/slurm/rag-ollama.sbatch        (Ollama on -p gpu)
# Two full-stack starters in one tree would race for the same vectordb.
#SBATCH -J rag-services
#SBATCH -p viz
#SBATCH -A csic_viz
#SBATCH -t 8:00:00
#SBATCH -N 1
#SBATCH -n 1
# Variante en la partición viz (account csic_viz, qos=viz, 8 h máx.).
# Motivo: la cola A100 está bloqueada (9968397, AssocGrpGRES) y la cola
# CPU `long` tenía ETA de horas; la cuenta csic_viz NO tiene GrpTRES y
# la partición viz tiene nodos idle → servicios arriba en minutos.
# Nota: límite 8 h por partición; si vence, reenviar (services.env +
# guard §1 evitan solapes con el job GPU cuando llegue a ejecutarse).
# 16 CPU = PARAMETER num_thread=16 parcheado en los modelos (model-patch.sbatch).
#SBATCH --cpus-per-task=16
# 64G: los servicios murieron por OOM a 32G (MaxRSS 33.3G en el job 10744402).
#SBATCH --mem=64G
#SBATCH -o /mnt/lustre/scratch/nlsas/home/csic/usi/eag/idearq-rag/logs/rag-services-%j.out
#SBATCH -e /mnt/lustre/scratch/nlsas/home/csic/usi/eag/idearq-rag/logs/rag-services-%j.err

# ============================================================
# IDEArq RAG — Weaviate + Ollama de larga duración (viz, CPU)
#
# Igual que rag-services-cpu.sbatch, solo que en -p viz -A csic_viz.
# El script start_rag.sh no necesita nvidia-smi: `module load cuda`
# funciona y Ollama cae a inferencia CPU.
#
# Handoff: 9968397 (variante GPU) sigue en cola. Si llega a
# ejecutarse, su paso 1 espera a que este Weaviate deje de
# responder antes de arrancar: nunca dos instancias sobre el
# mismo vectordb.
# ============================================================

set -uo pipefail

export HOME="${HOME:-/home/csic/usi/eag}"
export STORE="${STORE:-/mnt/netapp1/Store_CSIC/home/csic/usi/eag}"
export LUSTRE="${LUSTRE:-/mnt/lustre/scratch/nlsas/home/csic/usi/eag}"

# módulos disponibles también en sbatch no interactivo
if ! type module >/dev/null 2>&1; then
    # shellcheck disable=SC1091
    source /etc/profile.d/modules.sh 2>/dev/null || true
fi

mkdir -p "$LUSTRE/idearq-rag/logs"

log() { echo "[$(date -Is)] $*"; }

log "=========================================================="
log "rag-services (viz): nodo=$(hostname -s) job=${SLURM_JOB_ID:-?}"
log "STORE=$STORE"
log "LUSTRE=$LUSTRE"
log "cpus=$SLURM_CPUS_PER_TASK mem=${SLURM_MEM_PER_NODE:-?}"
log "=========================================================="

SERVICES_ENV="$LUSTRE/idearq-rag/services.env"

# ------------------------------------------------------------
# 1. Esperar a que muera el Weaviate anterior
# ------------------------------------------------------------
# El deadline solo es un techo de espera para el caso en que la
# comprobación por red no se pueda hacer. A partir de esa fecha NO
# se arranca a ciegas: si el Weaviate anterior sigue respondiendo,
# se sigue esperando (evita dos instancias sobre el mismo vectordb).
WAIT_UNTIL="${RAG_SERVICES_WAIT_UNTIL:-2026-09-22T14:48:00}"
OLD_HOST=""
if [ -f "$SERVICES_ENV" ]; then
    # shellcheck disable=SC1090
    OLD_HOST="$(sed -n 's/^export WEAVIATE_HOST="\([^"]*\)".*/\1/p' "$SERVICES_ENV" | tail -1)"
fi

log "Weaviate anterior: host=${OLD_HOST:-desconocido}"
log "Fecha límite de espera: $WAIT_UNTIL"

deadline_epoch="$(date -d "$WAIT_UNTIL" +%s 2>/dev/null || echo 0)"
deadline_hit=0
misses=0
while :; do
    now_epoch="$(date +%s)"

    if [ "$deadline_epoch" -gt 0 ] && [ "$now_epoch" -ge "$deadline_epoch" ] && [ "$deadline_hit" -eq 0 ]; then
        deadline_hit=1
        log "Límite alcanzado: si el anterior responde, seguimos esperando (sin solape)."
    fi

    if [ -n "$OLD_HOST" ]; then
        if curl -s --connect-timeout 2 --max-time 3 \
             "http://${OLD_HOST}:8080/v1/.well-known/ready" >/dev/null 2>&1; then
            misses=0
        else
            misses=$((misses + 1))
            # 6 fallos seguidos (~3 min) => el anterior ya no está
            if [ "$misses" -ge 6 ]; then
                log "El Weaviate anterior dejó de responder (6 fallos seguidos). Arrancando."
                break
            fi
        fi
    else
        # sin host anterior conocido: no hay con qué solaparse
        break
    fi

    sleep 30
done

# ------------------------------------------------------------
# 2. Arrancar Weaviate + Ollama (script propio del proyecto)
# ------------------------------------------------------------
log "Ejecutando start_rag.sh ..."
bash "$LUSTRE/idearq-rag/start_rag.sh"
rc=$?
if [ "$rc" -ne 0 ]; then
    log "ERROR: start_rag.sh devolvió $rc"
    exit "$rc"
fi

# ------------------------------------------------------------
# 3. Mantener el job vivo y vigilar los servicios
# ------------------------------------------------------------
# shellcheck disable=SC1090
source "$SERVICES_ENV"
log "Weaviate PID=${WEAVIATE_PID:-?}  Ollama PID=${OLLAMA_PID:-?}"
log "Weaviate URL=${WEAVIATE_URL:-?}"
log "Ollama  URL=${OLLAMA_URL:-?}"

while :; do
    alive=1
    if [ -n "${WEAVIATE_PID:-}" ] && ! kill -0 "$WEAVIATE_PID" 2>/dev/null; then
        log "ERROR: Weaviate (PID $WEAVIATE_PID) ha muerto."
        alive=0
    fi
    if [ -n "${OLLAMA_PID:-}" ] && ! kill -0 "$OLLAMA_PID" 2>/dev/null; then
        log "ERROR: Ollama (PID $OLLAMA_PID) ha muerto."
        alive=0
    fi
    if [ "$alive" -eq 0 ]; then
        log "Últimas líneas de weaviate.log:"
        tail -20 "$LUSTRE/idearq-rag/weaviate.log" 2>/dev/null || true
        log "Últimas líneas de ollama.log:"
        tail -20 "$LUSTRE/idearq-rag/ollama.log" 2>/dev/null || true
        exit 1
    fi
    sleep 60
done
