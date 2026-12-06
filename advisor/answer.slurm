#!/bin/bash
#SBATCH --job-name=advisor
#SBATCH --output=logs/advisor_%j.out
#SBATCH --error=logs/advisor_%j.err
#SBATCH --no-requeue
#SBATCH --partition=gpu_partners
#SBATCH --qos=short_gpu
#SBATCH --gres=gpu:rtx_6000_pro:1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=96G
#SBATCH --time=01:55:00
# BioCore advisor test (advisor/answer.py): retrieve methods passages for each question and have the pinned 72B
# teacher write a sourced answer; code checks every quote. See advisor/README.md.
#   QUESTIONS=advisor/questions/maize_nitrogen.txt sbatch --exclude=gpu42 advisor/answer.slurm
set -euo pipefail
BASE=${BASE:-/gpfs_common/share01/maize/ntanduk}
export HF_HOME="$BASE/hf" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1 VLLM_NO_USAGE_STATS=1
export PYTHONDONTWRITEBYTECODE=1 TOKENIZERS_PARALLELISM=false VLLM_USE_FLASHINFER_SAMPLER=0
PY=/usr/local/usrapps/maize/ntanduk/biodes-gpu/bin/python
module load cuda 2>/dev/null || true
if command -v nvcc >/dev/null; then export CUDA_HOME=$(dirname "$(dirname "$(command -v nvcc)")"); fi
cd "${SLURM_SUBMIT_DIR:?submit from the BioDesignGPT root}"
mkdir -p logs
: "${QUESTIONS:?set QUESTIONS to a question file}"
# the newest stemmed index (corpus_v2_<job>, corpus_v3_<stamp>, ...) unless INDEX is given
INDEX=${INDEX:-$(ls -dt $BASE/advisor_index/corpus_v[0-9]* 2>/dev/null | head -1)}
[ -s "$INDEX/tf.npz" ] || { echo "no index at '$INDEX' (set INDEX=...)"; exit 1; }
echo "index: $INDEX"
nvidia-smi --query-gpu=name,memory.total --format=csv
"$PY" advisor/answer.py --index "$INDEX" --questions "$QUESTIONS" --out-root "${OUT_ROOT:-$BASE/advisor_runs}" --job-id "$SLURM_JOB_ID"
