#!/bin/bash
#SBATCH --job-name=intent-gen
#SBATCH --output=logs/intent-gen.%j.out
#SBATCH --error=logs/intent-gen.%j.err
#SBATCH --partition=gpu_partners
#SBATCH --qos=short_gpu
#SBATCH --gres=gpu:rtx_6000_pro:1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=96G
#SBATCH --time=01:55:00
# Explicit-intent minimal pairs written from the paper questions and checked blind (intent/generate_variants.py).
# Outputs: intent/generated/variants_<role>_<source>_<jobid>.jsonl, never overwritten.
# Train variants from train, selection variants from dev, the minimal-pair test from test_draw5 (never trained on).
# The test_draw5 source needs teacher labels first; this job writes them (label_teacher.py --files ...).
#   sbatch intent/generate.slurm                 all three
#   ROLES="dev" sbatch intent/generate.slurm     one (train | dev | eval)
#   LIMIT=30 ROLES="dev" sbatch intent/generate.slurm     quick check
# If short_gpu is full: TP=2 sbatch --partition=gpu --gres=gpu:l40s:2 intent/generate.slurm
set -euo pipefail
BASE=${BASE:-/gpfs_common/share01/maize/ntanduk}
export HF_HOME=$BASE/hf HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 VLLM_NO_USAGE_STATS=1
module load cuda 2>/dev/null || true
if command -v nvcc >/dev/null; then export CUDA_HOME=$(dirname "$(dirname "$(command -v nvcc)")"); fi
export VLLM_USE_FLASHINFER_SAMPLER=0
PY=${CONDA_PREFIX:?activate the biodes conda env before sbatch}/bin/python
cd "$SLURM_SUBMIT_DIR"; mkdir -p logs
nvidia-smi --query-gpu=name,memory.total --format=csv
ROLES=${ROLES:-"dev train"}   # eval: the minimal-pair test (already made in job 2144753; add "eval" to make a new one)
EXTRA=(); [ -n "${TEACHER:-}" ] && EXTRA+=(--model "$TEACHER"); [ -n "${LIMIT:-}" ] && EXTRA+=(--limit "$LIMIT"); [ -n "${TP:-}" ] && EXTRA+=(--tp "$TP")
for role in $ROLES; do
  case $role in
    train) src=train ;;
    dev)   src=dev ;;
    eval)  src=test_draw5
           ls intent/labels/teacher_*_test_draw5_*.jsonl intent/labels/test_draw5.jsonl >/dev/null 2>&1 || \
             $PY intent/label_teacher.py ${EXTRA[@]+"${EXTRA[@]}"} --splits --files training/paper_questions/splits/test_draw5.jsonl --out intent/labels ;;
  esac
  $PY intent/generate_variants.py ${EXTRA[@]+"${EXTRA[@]}"} --source $src --role $role --out intent/generated
  # questions for the rare goals (survival, regression, ranking, heritability, GWAS, microbiome, ...): train and dev only
  case $role in
    train) $PY intent/generate_goals.py ${EXTRA[@]+"${EXTRA[@]}"} --source train --role train --per-goal ${PER_GOAL:-120} --out intent/generated ;;
    dev)   $PY intent/generate_goals.py ${EXTRA[@]+"${EXTRA[@]}"} --source dev --role dev --per-goal ${PER_GOAL_DEV:-15} --out intent/generated ;;
  esac
done
ls -la intent/generated
