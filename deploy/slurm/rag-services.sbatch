#!/bin/bash

# NLSAS LEGACY — not runnable on DRAGO.
# This file describes the retired NLSAS/CESGA layout
# (/mnt/lustre/scratch/nlsas/..., /mnt/netapp1/...). On DRAGO use
#   deploy/slurm/rag-services-cpu.sbatch  (Weaviate via apptainer)
#   deploy/slurm/rag-ollama.sbatch        (Ollama on -p gpu)
# Two full-stack starters in one tree would race for the same vectordb.
#SBATCH -J rag-services
#SBATCH -p long
#SBATCH -t 7-00:00:00
#SBATCH -N 1
#SBATCH -n 1
# CESGA rule: CPUs must be nodes * gpus/node * 32 → 1 GPU ⇒ 32 CPUs.
#SBATCH --cpus-per-task=32
# 64G: el job 10408916 murió por OOM a 32G (MaxRSS 31.6G) y el 10744402
# también (MaxRSS 33.3G). 64G deja margen para Weaviate + Ollama.
#SBATCH --mem=64G
#SBATCH --gres=gpu:a100:1
#SBATCH -o /mnt/lustre/scratch/nlsas/home/csic/usi/eag/idearq-rag/logs/rag-services-%j.out
#SBATCH -e /mnt/lustre/scratch/nlsas/home/csic/usi/eag/idearq-rag/logs/rag-services-%j.err

# ============================================================
# IDEArq RAG — Weaviate + Ollama de larga duración
#
# Motivo: los servicios arrancados dentro de un job "short"
# mueren con él (ProctrackType=proctrack/cgroup). Este job
# mantiene los servicios vivos hasta TimeLimit.
#
# Seguridad: NO arranca hasta que el Weaviate anterior (el del
# job que nos precede) haya desaparecido, para no tener dos
# instancias sobre el mismo vectordb.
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
log "rag-services: nodo=$(hostname -s) job=${SLURM_JOB_ID:-?}"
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
