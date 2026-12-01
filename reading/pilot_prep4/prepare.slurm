#!/bin/bash
#SBATCH --job-name=reading-prep
#SBATCH --output=logs/reading-prep_v0.1.4_prep4_%j.out
#SBATCH --error=logs/reading-prep_v0.1.4_prep4_%j.err
#SBATCH --open-mode=append
#SBATCH --no-requeue
#SBATCH --partition=gpu_partners
#SBATCH --qos=short_gpu
#SBATCH --gres=gpu:rtx_6000_pro:1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=96G
#SBATCH --time=01:55:00
# Owner submits this from the BioDesignGPT root, after mkdir -p logs.
# Step 1 tokens must pass before step 2 compile/enforcement and six dev answers.
# No 60-question pilot, training, downloads, git operations or automatic retries.
set -euo pipefail
BASE=${BASE:-/gpfs_common/share01/maize/ntanduk}
export HF_HOME="$BASE/hf" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1 VLLM_NO_USAGE_STATS=1
export PYTHONDONTWRITEBYTECODE=1 TOKENIZERS_PARALLELISM=false
export VLLM_USE_FLASHINFER_SAMPLER=0
PY=/usr/local/usrapps/maize/ntanduk/biodes-gpu/bin/python
test -x "$PY"
module load cuda 2>/dev/null || true
if command -v nvcc >/dev/null; then export CUDA_HOME=$(dirname "$(dirname "$(command -v nvcc)")"); fi
cd "${SLURM_SUBMIT_DIR:?submit from BioDesignGPT}"
RUN_ID=${SLURM_JOB_ID:?SLURM job ID required}
OUT_ROOT=${READING_OUT_ROOT:-$BASE/reading_runs}
EXTRA=()
if [ -n "${R3_TOKENIZER_DIR:-}" ]; then EXTRA+=(--r3-tokenizer-dir "$R3_TOKENIZER_DIR"); fi
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv
"$PY" reading/pilot_prep4/verify_selection.py
"$PY" reading/pilot_prep4/measure_tokens_prep4.py --pack-root "$BASE/intent_pack" \
    --out-root "$OUT_ROOT" --run-id "$RUN_ID" "${EXTRA[@]}"
"$PY" reading/pilot_prep4/dry_run_prep4.py --out-root "$OUT_ROOT" --run-id "$RUN_ID"
echo "Technical checks finished. Human review is still pending; the 60-question pilot is not authorized."
echo "Return: $OUT_ROOT/reading_prep_v0.1.4_prep4_$RUN_ID and both logs/reading-prep_v0.1.4_prep4_$RUN_ID logs."
