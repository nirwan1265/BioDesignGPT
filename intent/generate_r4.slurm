#!/bin/bash
#SBATCH --job-name=intent-r4
#SBATCH --output=logs/intent-r4.%j.out
#SBATCH --error=logs/intent-r4.%j.err
#SBATCH --partition=gpu_partners
#SBATCH --qos=short_gpu
#SBATCH --gres=gpu:rtx_6000_pro:1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=96G
#SBATCH --time=01:55:00
# Round 4 data: finding a gene (crossing, mating or a panel; the trait is the response) against testing one
# (mutant vs wild type). The teacher writes one question per reading of the "find" cue from paper contexts and labels
# each blind with the v4 instructions; kept only when the blind goal is the reading's goal and, for mapping, the trait
# is the response and not a factor. Then the r3 1.5B is scored on hand-written v4 with its own v3 prompt (before-numbers).
# Outputs: intent/generated/confusable4_<role>_<source>_<jobid>.jsonl, never overwritten.
#   JOB=$(sbatch --parsable --exclude=gpu42 intent/generate_r4.slurm)
#   RUN=r4 sbatch --exclude=gpu42 --dependency=afterok:$JOB intent/train_student.slurm
#   LIMIT_CUE=2 sbatch --exclude=gpu42 intent/generate_r4.slurm      quick check (2 contexts)
set -euo pipefail
BASE=${BASE:-/gpfs_common/share01/maize/ntanduk}
export HF_HOME=$BASE/hf HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 VLLM_NO_USAGE_STATS=1
module load cuda 2>/dev/null || true
if command -v nvcc >/dev/null; then export CUDA_HOME=$(dirname "$(dirname "$(command -v nvcc)")"); fi
export VLLM_USE_FLASHINFER_SAMPLER=0
PY=${CONDA_PREFIX:?activate the biodes conda env before sbatch}/bin/python
cd "$SLURM_SUBMIT_DIR"; mkdir -p logs intent/generated intent/results
nvidia-smi --query-gpu=name,memory.total --format=csv
EXTRA=(); [ -n "${TEACHER:-}" ] && EXTRA+=(--model "$TEACHER"); [ -n "${TP:-}" ] && EXTRA+=(--tp "$TP")
$PY -c "import sys; sys.path.insert(0, 'intent'); import common; assert common.INSTRUCTIONS_VERSION == 'v4', common.INSTRUCTIONS_VERSION"
$PY intent/generate_confusable.py ${EXTRA[@]+"${EXTRA[@]}"} --cues find --prefix confusable4 --source dev --role dev \
    --per-cue ${LIMIT_CUE:-16} --out intent/generated
$PY intent/generate_confusable.py ${EXTRA[@]+"${EXTRA[@]}"} --cues find --prefix confusable4 --source train --role train \
    --per-cue ${LIMIT_CUE:-150} --out intent/generated
echo "== before-numbers: r3 1.5B on hand-written v4 (its own v3 prompt)"
W=$BASE/intent_work/Qwen2.5-1.5B-Instruct_r3
[ -s "$W/adapter/adapter_config.json" ] && $PY intent/eval_intent.py --set intent/handwritten/handwritten_v4.jsonl \
    --model Qwen/Qwen2.5-1.5B-Instruct --adapter "$W/adapter" --instructions v3 --name Qwen2.5-1.5B-Instruct-intent-r3 --out intent/results
ls -la intent/generated | tail -5
echo "== DONE: push intent/generated/confusable4_* and intent/results/*handwritten_v4*"
