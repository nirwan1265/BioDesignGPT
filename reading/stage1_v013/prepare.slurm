#!/bin/bash
#SBATCH --job-name=reading-stage1-v013
#SBATCH --output=logs/reading-stage1_0.3_%j.out
#SBATCH --error=logs/reading-stage1_0.3_%j.err
#SBATCH --open-mode=append
#SBATCH --no-requeue
#SBATCH --partition=gpu_partners
#SBATCH --qos=short_gpu
#SBATCH --gres=gpu:rtx_6000_pro:1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=96G
#SBATCH --time=01:55:00
set -euo pipefail
BASE=${BASE:-/gpfs_common/share01/maize/ntanduk}
export HF_HOME="$BASE/hf" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1 VLLM_NO_USAGE_STATS=1
export PYTHONDONTWRITEBYTECODE=1 TOKENIZERS_PARALLELISM=false VLLM_USE_FLASHINFER_SAMPLER=0
PY=/usr/local/usrapps/maize/ntanduk/biodes-gpu/bin/python
module load cuda 2>/dev/null || true
if command -v nvcc >/dev/null; then export CUDA_HOME=$(dirname "$(dirname "$(command -v nvcc)")"); fi
cd "${SLURM_SUBMIT_DIR:?submit from BioDesignGPT root}"
RUN_ID=${SLURM_JOB_ID:?SLURM job ID required}
CASE_SET=${STAGE1_SET:?submit with STAGE1_SET=protocol or fresh}
if [ "$CASE_SET" != protocol ] && [ "$CASE_SET" != fresh ]; then
    echo "Invalid STAGE1_SET: $CASE_SET" >&2
    exit 2
fi
OUT_ROOT=${READING_OUT_ROOT:-$BASE/reading_runs}
if [ -n "${R3_TOKENIZER_DIR:-}" ]; then
    R3_DIR=$R3_TOKENIZER_DIR
else
    shopt -s nullglob
    CANDIDATES=("$BASE"/intent_pack/biodes-intent-1.5b-r3_*/hf)
    if [ "${#CANDIDATES[@]}" -ne 1 ]; then
        echo "Expected one r3 tokenizer directory; set R3_TOKENIZER_DIR explicitly" >&2
        exit 2
    fi
    R3_DIR=${CANDIDATES[0]}
fi
"$PY" reading/stage1_v013/measure_tokens.py --tokenizer-dir "$R3_DIR" --out-root "$OUT_ROOT" --job-id "$RUN_ID" --set "$CASE_SET"
"$PY" reading/stage1_v013/dry_run.py --out-root "$OUT_ROOT" --job-id "$RUN_ID" --set "$CASE_SET"
echo "Human semantic review pending; pilot blocked. Return $OUT_ROOT/reading_stage1_0.3_${CASE_SET}_$RUN_ID and both logs."
