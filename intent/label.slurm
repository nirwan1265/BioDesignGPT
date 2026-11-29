#!/bin/bash
#SBATCH --job-name=intent-label
#SBATCH --output=logs/intent-label.%j.out
#SBATCH --error=logs/intent-label.%j.err
#SBATCH --partition=gpu_partners
#SBATCH --qos=short_gpu
#SBATCH --gres=gpu:rtx_6000_pro:1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=96G
#SBATCH --time=01:55:00
# Teacher labels for the intent extractor: Qwen2.5-32B reads train, dev and dev2 twice (intent/label_teacher.py).
# Outputs: intent/labels/teacher_<instructions version>_<split>_<jobid>.jsonl, never overwritten.
# Offline: the model is already in $BASE/hf from retrieval/setup_cluster.sh. Other cards work too:
#   sbatch --gres=gpu:h200:1 intent/label.slurm        sbatch --gres=gpu:h100:1 intent/label.slurm
# If short_gpu is full (squeue reason QOSGrpGRES), use the plain gpu partition with two L40S and split the
# 32B model across them:
#   TP=2 LIMIT=50 SPLITS=dev sbatch --partition=gpu --qos=normal --gres=gpu:l40s:2 intent/label.slurm
# SPLITS / OUT / TEACHER / TP override the defaults, e.g. a quick check first:
#   LIMIT=50 SPLITS=dev sbatch intent/label.slurm
set -euo pipefail
BASE=${BASE:-/gpfs_common/share01/maize/ntanduk}
export HF_HOME=$BASE/hf HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 VLLM_NO_USAGE_STATS=1
module load cuda 2>/dev/null || true
if command -v nvcc >/dev/null; then export CUDA_HOME=$(dirname "$(dirname "$(command -v nvcc)")"); fi
export VLLM_ATTENTION_BACKEND=${VLLM_ATTENTION_BACKEND:-FLASH_ATTN} VLLM_USE_FLASHINFER_SAMPLER=0
PY=${CONDA_PREFIX:?activate the biodes conda env before sbatch}/bin/python
cd "$SLURM_SUBMIT_DIR"; mkdir -p logs
nvidia-smi --query-gpu=name,memory.total --format=csv
SPLITS=${SPLITS:-"dev train dev2"}
OUT=${OUT:-intent/labels}
EXTRA=(); [ -n "${TEACHER:-}" ] && EXTRA+=(--model "$TEACHER"); [ -n "${LIMIT:-}" ] && EXTRA+=(--limit "$LIMIT")
[ -n "${TP:-}" ] && EXTRA+=(--tp "$TP")
$PY intent/label_teacher.py ${EXTRA[@]+"${EXTRA[@]}"} --splits $SPLITS --out "$OUT"
ls -la "$OUT"
