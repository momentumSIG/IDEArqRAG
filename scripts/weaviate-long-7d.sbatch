#!/bin/bash

# NLSAS LEGACY — not runnable on DRAGO.
# DRAGO has exactly one supported way to start Weaviate:
#   sbatch deploy/slurm/rag-services-cpu.sbatch
#   (-> ~/services/weaviate/start_weaviate.sh, port 8090, data ~/idearq-rag/vectordb)
# This file still points at /mnt/lustre/... and /mnt/netapp1/...; converting it
# would create a fourth competing starter and risk two instances on one vectordb.
#SBATCH -J weaviate-long
#SBATCH -p long
#SBATCH -t 7-00:00:00
#SBATCH -N 1
#SBATCH -n 1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH -o /mnt/lustre/scratch/nlsas/home/csic/usi/eag/idearq-rag/logs/weaviate-long7d-%j.out
#SBATCH -e /mnt/lustre/scratch/nlsas/home/csic/usi/eag/idearq-rag/logs/weaviate-long7d-%j.err
#SBATCH --export=ALL

# Long-lived Weaviate for evaluation rounds. CPU-only on purpose: the GPU is
# reserved for the private Ollama of the eval job. Only one Weaviate may write
# the vectordb at a time; start this only after the previous one has stopped.

set -uo pipefail
export HOME="${HOME:-/home/csic/usi/eag}"
export STORE="${STORE:-/mnt/netapp1/Store_CSIC/home/csic/usi/eag}"
export LUSTRE="${LUSTRE:-/mnt/lustre/scratch/nlsas/home/csic/usi/eag}"

if ! type module >/dev/null 2>&1; then
  source /etc/profile.d/modules.sh 2>/dev/null || true
fi
module load cesga/2025
module load singularity/4.3.3

WEAVIATE_IMAGE="$STORE/idearq-rag/weaviate-1.33.0.sif"
WEAVIATE_DATA="$STORE/idearq-rag/vectordb"
NODE_HOST="$(hostname -s)"
URL="http://${NODE_HOST}:8080"
ENV_FILE="$LUSTRE/idearq-rag/services-weaviate.env"

echo "[$(date -Is)] node=$NODE_HOST url=$URL"
echo "[$(date -Is)] data=$WEAVIATE_DATA image=$WEAVIATE_IMAGE"

singularity exec \
  --bind "$WEAVIATE_DATA:/var/lib/weaviate:rw" \
  --env PERSISTENCE_DATA_PATH=/var/lib/weaviate \
  --env CLUSTER_HOSTNAME=node1 \
  --env AUTHENTICATION_ANONYMOUS_ACCESS_ENABLED=true \
  --env QUERY_DEFAULTS_LIMIT=25 \
  --env ENABLE_API_BASED_MODULES=true \
  "$WEAVIATE_IMAGE" \
  /bin/weaviate --host 0.0.0.0 --port 8080 --scheme http \
  > "$LUSTRE/idearq-rag/weaviate-long7d.log" 2>&1 &
PID=$!

for _ in $(seq 1 90); do
  if ! kill -0 "$PID" 2>/dev/null; then
    echo "ERROR: weaviate died"
    tail -60 "$LUSTRE/idearq-rag/weaviate-long7d.log"
    exit 1
  fi
  if curl -sf --max-time 2 "$URL/v1/.well-known/ready" >/dev/null 2>&1; then
    break
  fi
  sleep 2
done

if ! curl -sf --max-time 3 "$URL/v1/.well-known/ready" >/dev/null 2>&1; then
  echo "ERROR: weaviate not ready"
  tail -60 "$LUSTRE/idearq-rag/weaviate-long7d.log"
  kill "$PID" 2>/dev/null || true
  exit 1
fi

cat > "$ENV_FILE" <<EOF
export WEAVIATE_HOST="$NODE_HOST"
export WEAVIATE_URL="$URL"
export WEAVIATE_PID="$PID"
EOF

echo "[$(date -Is)] ready pid=$PID env=$ENV_FILE"
wait "$PID"
