#!/bin/bash
#SBATCH --job-name=reading-72cmp
#SBATCH --output=logs/reading-stage1_teacher72_v0.1_%j.out
#SBATCH --error=logs/reading-stage1_teacher72_v0.1_%j.err
#SBATCH --open-mode=append
#SBATCH --no-requeue
#SBATCH --partition=gpu_partners
#SBATCH --qos=short_gpu
#SBATCH --gres=gpu:rtx_6000_pro:1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=96G
#SBATCH --time=01:55:00
# Owner submits from BioDesignGPT root. No downloads on compute nodes.
set -euo pipefail
BASE=${BASE:-/gpfs_common/share01/maize/ntanduk}
export HF_HOME="$BASE/hf" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1 VLLM_NO_USAGE_STATS=1
export PYTHONDONTWRITEBYTECODE=1 TOKENIZERS_PARALLELISM=false VLLM_USE_FLASHINFER_SAMPLER=0
PY=/usr/local/usrapps/maize/ntanduk/biodes-gpu/bin/python
module load cuda 2>/dev/null || true
if command -v nvcc >/dev/null; then export CUDA_HOME=$(dirname "$(dirname "$(command -v nvcc)")"); fi
cd "${SLURM_SUBMIT_DIR:?submit from BioDesignGPT root}"
RUN_ID=${SLURM_JOB_ID:?SLURM job ID required}
OUT_ROOT=${READING_OUT_ROOT:-$BASE/reading_runs}
BASELINE_RUN_DIR=${BASELINE_RUN_DIR:-$BASE/reading_runs/reading_stage1_0.1_2200530}
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv
"$PY" reading/stage1_compare72/compare_72.py --out-root "$OUT_ROOT" --job-id "$RUN_ID" --baseline-run-dir "$BASELINE_RUN_DIR"
echo "Human review pending; 60-question pilot blocked. Return $OUT_ROOT/reading_stage1_teacher72_v0.1_$RUN_ID plus both logs."
