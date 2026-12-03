#!/bin/bash

# NLSAS LEGACY — not runnable on DRAGO.
# Combined Weaviate + Ollama starter for the retired NLSAS tree
# (/mnt/lustre/scratch/nlsas/..., /mnt/netapp1/..., `module load cesga/2025`).
# On DRAGO use the split starters, which share services.env:
#   sbatch deploy/slurm/rag-services-cpu.sbatch   (Weaviate, apptainer, port 8090)
#   sbatch deploy/slurm/rag-ollama-cpu.sbatch     (Ollama, CPU)
#   sbatch deploy/slurm/rag-ollama.sbatch         (Ollama, GPU)
# Kept only as the historical reference for the module/singularity quirks.

set -e

# ============================================================
# IDEArq RAG - Weaviate + Ollama
# ============================================================

# ------------------------------------------------------------
# 1. Cargar módulos CESGA
# ------------------------------------------------------------

module load cesga/2025
# Pin the version that exists on the 2025 stack. A bare "module load
# singularity" can inherit the 4.2.2 default from cesga/2020 and Lmod
# then fails with set -e (that is what killed job 9916180).
module load singularity/4.3.3
module load cuda

# ------------------------------------------------------------
# 2. Rutas
# ------------------------------------------------------------

WEAVIATE_IMAGE="$STORE/idearq-rag/weaviate-1.33.0.sif"
WEAVIATE_DATA="$STORE/idearq-rag/vectordb"

OLLAMA_HOME="$LUSTRE/idearq-rag/ollama"
OLLAMA_MODELS="$STORE/idearq-rag/ollama/models"
OLLAMA_BIN="$OLLAMA_HOME/bin/ollama"

export OLLAMA_HOME
export OLLAMA_MODELS

# ------------------------------------------------------------
# 3. Detectar nodo actual
# ------------------------------------------------------------

NODE_HOST=$(hostname -s)

WEAVIATE_URL="http://${NODE_HOST}:8080"
OLLAMA_URL="http://${NODE_HOST}:11434"

export OLLAMA_HOST="0.0.0.0:11434"

# ------------------------------------------------------------
# 4. Comprobar archivos/directorios
# ------------------------------------------------------------

if [ ! -f "$WEAVIATE_IMAGE" ]; then
    echo "ERROR: No existe la imagen de Weaviate:"
    echo "$WEAVIATE_IMAGE"
    exit 1
fi

if [ ! -d "$WEAVIATE_DATA" ]; then
    echo "ERROR: No existe el directorio de datos:"
    echo "$WEAVIATE_DATA"
    exit 1
fi

if [ ! -x "$OLLAMA_BIN" ]; then
    echo "ERROR: No existe Ollama:"
    echo "$OLLAMA_BIN"
    exit 1
fi

mkdir -p "$OLLAMA_MODELS"

# ------------------------------------------------------------
# 5. Arrancar Weaviate
# ------------------------------------------------------------

echo
echo "========================================"
echo "Iniciando Weaviate"
echo "========================================"
echo
echo "Nodo: $NODE_HOST"
echo "URL:  $WEAVIATE_URL"
echo

singularity exec \
  --bind "$WEAVIATE_DATA:/var/lib/weaviate:rw" \
  --env PERSISTENCE_DATA_PATH=/var/lib/weaviate \
  --env CLUSTER_HOSTNAME=node1 \
  --env AUTHENTICATION_ANONYMOUS_ACCESS_ENABLED=true \
  --env QUERY_DEFAULTS_LIMIT=25 \
  --env ENABLE_API_BASED_MODULES=true \
  "$WEAVIATE_IMAGE" \
  /bin/weaviate \
  --host 0.0.0.0 \
  --port 8080 \
  --scheme http \
  > "$LUSTRE/idearq-rag/weaviate.log" 2>&1 &

WEAVIATE_PID=$!

echo "Weaviate PID: $WEAVIATE_PID"

# ------------------------------------------------------------
# 6. Esperar a que Weaviate esté disponible
# ------------------------------------------------------------

echo
echo "Esperando a que Weaviate esté disponible..."

for i in {1..30}; do
    # Primero NUESTRO proceso: un curl a ciegas daría el visto bueno
    # si otra instancia ajena ocupa el puerto (caso real: t4-3).
    if ! kill -0 "$WEAVIATE_PID" 2>/dev/null; then
        echo "ERROR: Weaviate se ha detenido (¿puerto 8080 ocupado?)."
        echo
        echo "Últimas líneas del log:"
        tail -30 "$LUSTRE/idearq-rag/weaviate.log"
        exit 1
    fi

    if curl -s --connect-timeout 2 "$WEAVIATE_URL/v1/schema" > /dev/null 2>&1; then
        echo "Weaviate disponible."
        break
    fi

    sleep 1
done

if ! kill -0 "$WEAVIATE_PID" 2>/dev/null; then
    echo "ERROR: Weaviate se ha detenido (¿puerto 8080 ocupado?)."
    echo
    echo "Últimas líneas del log:"
    tail -30 "$LUSTRE/idearq-rag/weaviate.log"
    exit 1
fi

if ! curl -s --connect-timeout 2 "$WEAVIATE_URL/v1/schema" > /dev/null 2>&1; then
    echo "ERROR: Weaviate no responde después de 30 segundos."
    echo
    echo "Últimas líneas del log:"
    tail -30 "$LUSTRE/idearq-rag/weaviate.log"
    exit 1
fi

# ------------------------------------------------------------
# 7. Arrancar Ollama
# ------------------------------------------------------------

echo
echo "========================================"
echo "Iniciando Ollama"
echo "========================================"
echo
echo "Nodo: $NODE_HOST"
echo "URL:  $OLLAMA_URL"
echo

# NOTA: n_threads de llama.cpp se fija con PARAMETER num_thread en el Modelfile
# (ver model-patch.sbatch); taskset NO sirve porque el número de hilos viene de
# la topología del nodo (64), no de la afinidad. Sin parchear: 64 hilos dentro
# del cpuset del job = 0.06 tok/s. Con num_thread = CPUs del job: ~4-5 tok/s
# por cada 4 CPUs.
"$OLLAMA_BIN" serve \
  > "$LUSTRE/idearq-rag/ollama.log" 2>&1 &

OLLAMA_PID=$!

echo "Ollama PID: $OLLAMA_PID"

# ------------------------------------------------------------
# 8. Esperar a que Ollama esté disponible
# ------------------------------------------------------------

echo
echo "Esperando a que Ollama esté disponible..."

for i in {1..30}; do
    # Primero NUESTRO proceso: un curl a ciegas daría el visto bueno
    # si otra instancia ajena ocupa el 11434 (caso real: t4-3).
    if ! kill -0 "$OLLAMA_PID" 2>/dev/null; then
        echo "ERROR: Ollama se ha detenido."
        echo
        echo "Últimas líneas del log:"
        tail -30 "$LUSTRE/idearq-rag/ollama.log"
        exit 1
    fi

    if curl -s --connect-timeout 2 "$OLLAMA_URL/api/tags" > /dev/null 2>&1; then
        echo "Ollama disponible."
        break
    fi

    sleep 1
done

if ! kill -0 "$OLLAMA_PID" 2>/dev/null; then
    echo "ERROR: Ollama se ha detenido."
    echo
    echo "Últimas líneas del log:"
    tail -30 "$LUSTRE/idearq-rag/ollama.log"
    exit 1
fi

if ! curl -s --connect-timeout 2 "$OLLAMA_URL/api/tags" > /dev/null 2>&1; then
    echo "ERROR: Ollama no responde después de 30 segundos."
    echo
    echo "Últimas líneas del log:"
    tail -30 "$LUSTRE/idearq-rag/ollama.log"
    exit 1
fi

# Identidad: el servidor que responde debe ser NUESTRO (misma etiqueta de modelo).
if ! curl -s --connect-timeout 2 "$OLLAMA_URL/api/tags" | grep -q "Qwen3-4B-Instruct"; then
    echo "ERROR: el 11434 responde pero no es nuestro Ollama (instancia ajena en el nodo)."
    echo "Etiquetas devueltas:"
    curl -s --connect-timeout 2 "$OLLAMA_URL/api/tags" | head -c 600; echo
    echo
    echo "Últimas líneas de nuestro intento:"
    tail -10 "$LUSTRE/idearq-rag/ollama.log"
    exit 1
fi

# ------------------------------------------------------------
# 9. Guardar configuración del nodo
# ------------------------------------------------------------

SERVICES_ENV="$LUSTRE/idearq-rag/services.env"

cat > "$SERVICES_ENV" <<EOF
export IDEARQ_SERVICES_NODE="$NODE_HOST"
export WEAVIATE_HOST="$NODE_HOST"
export WEAVIATE_URL="$WEAVIATE_URL"
export OLLAMA_HOST="$NODE_HOST:11434"
export OLLAMA_URL="$OLLAMA_URL"
export WEAVIATE_PID="$WEAVIATE_PID"
export OLLAMA_PID="$OLLAMA_PID"
EOF

# ------------------------------------------------------------
# 10. Información final
# ------------------------------------------------------------

echo
echo "========================================"
echo "SERVICIOS INICIADOS CORRECTAMENTE"
echo "========================================"
echo
echo "Nodo:"
echo "  $NODE_HOST"
echo
echo "Weaviate:"
echo "  $WEAVIATE_URL"
echo
echo "Ollama:"
echo "  $OLLAMA_URL"
echo
echo "Weaviate PID:"
echo "  $WEAVIATE_PID"
echo
echo "Ollama PID:"
echo "  $OLLAMA_PID"
echo
echo "Configuración:"
echo "  $SERVICES_ENV"
echo
echo "Logs:"
echo "  $LUSTRE/idearq-rag/weaviate.log"
echo "  $LUSTRE/idearq-rag/ollama.log"
echo
echo "Pruebas:"
echo "  curl $WEAVIATE_URL/v1/schema"
echo "  curl $OLLAMA_URL/api/tags"
echo
echo "Para detener:"
echo "  kill $WEAVIATE_PID $OLLAMA_PID"
echo
echo "========================================"

# ------------------------------------------------------------
# 11. Auto-lanzar el smoke del notebook (opcional)
# ------------------------------------------------------------
# Solo dentro del job rag-services y salvo desactivación explícita
# (export RAG_NO_AUTO_SMOKE=1). El smoke arranca cuando los servicios
# YA están listos, así no espera a la GPU con un nodo asignado.
# Nunca falla el script: los servicios ya están vivos aquí.
if [ "${SLURM_JOB_NAME:-}" = "rag-services" ] && [ -z "${RAG_NO_AUTO_SMOKE:-}" ]; then
    if command -v sbatch >/dev/null 2>&1; then
        SQ_USER="${USER:-$(whoami)}"
        if [ -n "$(squeue -h -J smoke-notebook -u "$SQ_USER" 2>/dev/null)" ]; then
            echo "Auto-smoke: ya hay un smoke-notebook en cola; no se lanza otro."
        else
            echo "Auto-smoke: lanzando smoke-notebook.sbatch ..."
            sbatch "$LUSTRE/idearq-rag/smoke-notebook.sbatch" \
                || echo "Auto-smoke: sbatch falló (no crítico)."
        fi
    else
        echo "Auto-smoke: sbatch no disponible; se omite."
    fi
fi
