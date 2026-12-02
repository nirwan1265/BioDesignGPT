#!/bin/bash
#SBATCH --job-name=corpus-relevance
#SBATCH --output=logs/corpus-relevance_%j.out
#SBATCH --error=logs/corpus-relevance_%j.err
#SBATCH --no-requeue
#SBATCH --partition=gpu_partners
#SBATCH --qos=short_gpu
#SBATCH --gres=gpu:rtx_6000_pro:1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=96G
#SBATCH --time=01:55:00
# Screen corpus papers with the pinned 72B teacher (training/corpus/relevance.py).
#   MANIFEST=/path/corpus_v1_.../manifest.jsonl LIMIT=300 sbatch training/corpus/relevance.slurm   # sample first
#   MANIFEST=... SHARD=0/8 sbatch training/corpus/relevance.slurm                                  # then shards
set -euo pipefail
BASE=${BASE:-/gpfs_common/share01/maize/ntanduk}
export HF_HOME="$BASE/hf" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1 VLLM_NO_USAGE_STATS=1
export PYTHONDONTWRITEBYTECODE=1 TOKENIZERS_PARALLELISM=false VLLM_USE_FLASHINFER_SAMPLER=0
PY=/usr/local/usrapps/maize/ntanduk/biodes-gpu/bin/python
module load cuda 2>/dev/null || true
if command -v nvcc >/dev/null; then export CUDA_HOME=$(dirname "$(dirname "$(command -v nvcc)")"); fi
cd "${SLURM_SUBMIT_DIR:?submit from BioDesignGPT root}"
: "${MANIFEST:?set MANIFEST to the corpus manifest.jsonl}"
ARGS=(--manifest "$MANIFEST" --out-root "${OUT_ROOT:-$BASE/corpus_runs}" --job-id "$SLURM_JOB_ID")
[ -n "${LIMIT:-}" ] && ARGS+=(--limit "$LIMIT" --seed "${SEED:-1}")
[ -n "${SHARD:-}" ] && ARGS+=(--shard "$SHARD")
nvidia-smi --query-gpu=name,memory.total --format=csv
"$PY" training/corpus/relevance.py "${ARGS[@]}"
