#!/bin/bash
#SBATCH --job-name=intent-r3
#SBATCH --output=logs/intent-r3.%j.out
#SBATCH --error=logs/intent-r3.%j.err
#SBATCH --partition=gpu_partners
#SBATCH --qos=short_gpu
#SBATCH --gres=gpu:rtx_6000_pro:1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=96G
#SBATCH --time=01:55:00
# Round 3 data: confusable cue-word questions (intent/generate_confusable.py), dev then train, labelled blind by the
# teacher with the v3 instructions; then the r2 1.5B and 7B students scored on hand-written v3 (with their own v2
# prompt) as the before-numbers. Outputs: intent/generated/confusable_<role>_<source>_<jobid>.jsonl, never overwritten.
#   JOB=$(sbatch --parsable intent/generate_r3.slurm)
#   RUN=r3 sbatch --dependency=afterok:$JOB intent/train_student.slurm
#   LIMIT_CUE=2 sbatch intent/generate_r3.slurm      quick check (2 contexts per cue)
# If short_gpu is full: TP=2 sbatch --partition=gpu --gres=gpu:l40s:2 intent/generate_r3.slurm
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
$PY intent/generate_confusable.py ${EXTRA[@]+"${EXTRA[@]}"} --source dev --role dev --per-cue ${LIMIT_CUE:-8} --out intent/generated
$PY intent/generate_confusable.py ${EXTRA[@]+"${EXTRA[@]}"} --source train --role train --per-cue ${LIMIT_CUE:-60} --out intent/generated
echo "== before-numbers: r2 students on hand-written v3 (their own v2 prompt)"
for S in Qwen/Qwen2.5-1.5B-Instruct Qwen/Qwen2.5-7B-Instruct; do
  W=$BASE/intent_work/$(basename $S)_r2
  [ -s "$W/adapter/adapter_config.json" ] && $PY intent/eval_intent.py --set intent/handwritten/handwritten_v3.jsonl --model $S \
      --adapter "$W/adapter" --instructions v2 --name "$(basename $S)-intent-r2" --out intent/results
done
$PY intent/eval_intent.py --set intent/handwritten/handwritten_v3.jsonl --rules intent/labels/rules_handwritten_v3.tsv --name rules --out intent/results
ls -la intent/generated | tail -5
echo "== DONE: copy intent/generated/confusable_* and intent/results/*handwritten_v3* to the Mac and push"
