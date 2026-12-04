#!/bin/bash
#SBATCH --job-name=intent-student
#SBATCH --output=logs/intent-student.%j.out
#SBATCH --error=logs/intent-student.%j.err
#SBATCH --partition=gpu_partners
#SBATCH --qos=short_gpu
#SBATCH --gres=gpu:rtx_6000_pro:1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=96G
#SBATCH --time=01:55:00
# The student intent model: a small instruct model with LoRA, trained on intent/build_sets.py, then scored on the
# held-out sets next to today's rules.
#
# Once, on the LOGIN node (compute nodes have no internet), download the base model:
#   HF_HOME=/gpfs_common/share01/maize/ntanduk/hf hf download Qwen/Qwen2.5-1.5B-Instruct
#   (older CLI: huggingface-cli download Qwen/Qwen2.5-1.5B-Instruct)
# Then:
#   sbatch intent/train_student.slurm
#   STUDENT=Qwen/Qwen2.5-7B-Instruct sbatch intent/train_student.slurm      # a bigger student, for comparison
# Resumable: if the time limit stops training, submit the same command again; it continues from the last checkpoint.
# Once the adapter exists, submitting again only re-scores (a few minutes), e.g. after adding hand-written questions.
# Work folder (sets, checkpoints, adapter): $BASE/intent_work/<model>; scores: intent/results/ (commit those).
set -euo pipefail
BASE=${BASE:-/gpfs_common/share01/maize/ntanduk}
export HF_HOME=$BASE/hf HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 VLLM_NO_USAGE_STATS=1
module load cuda 2>/dev/null || true
if command -v nvcc >/dev/null; then export CUDA_HOME=$(dirname "$(dirname "$(command -v nvcc)")"); fi
export VLLM_USE_FLASHINFER_SAMPLER=0
PY=${CONDA_PREFIX:?activate the biodes conda env before sbatch}/bin/python
cd "$SLURM_SUBMIT_DIR"; mkdir -p logs intent/results
nvidia-smi --query-gpu=name,memory.total --format=csv
STUDENT=${STUDENT:-Qwen/Qwen2.5-1.5B-Instruct}
SHORT=$(basename "$STUDENT")
RUN=${RUN:-r2}          # r1 = minimal pairs only; r2 adds varied phrasing and the rare goals; r3 adds the confusable cue words (v3 instructions); r4 adds finding vs testing a gene (v4)
WORK=${WORK:-$BASE/intent_work/${SHORT}_$RUN}
[ "$RUN" = r1 ] && WORK=${WORK_R1:-$BASE/intent_work/$SHORT}
INSTR=(); case $RUN in r1|r2) INSTR=(--instructions v2) ;; r3) INSTR=(--instructions v3) ;; r4) INSTR=(--instructions v4) ;; esac   # each run is scored with the instructions it was trained with (r5: v5, the current)
DEADLINE=$(( $(date +%s) + 100 * 60 ))   # training stops by then; the rest of the 2 h is for scoring

echo "== sets ($WORK)"
[ -s "$WORK/train.jsonl" ] || $PY intent/build_sets.py --out "$WORK"
cat "$WORK/sets.json" | head -40

if [ ! -s "$WORK/adapter/adapter_config.json" ]; then
  echo "== LoRA training: $STUDENT"
  set +e
  $PY llm/train_lora.py --base "$STUDENT" --work "$WORK" --epochs ${EPOCHS:-2} --lr ${LR:-2e-4} --batch ${BATCH:-8} --accum ${ACCUM:-2} \
      --max-len 2048 --save-steps 100 --deadline "$DEADLINE"
  rc=$?; set -e
  if [ $rc -eq 3 ]; then echo "== time limit reached during training: submit the same command again to continue"; exit 0; fi
  [ $rc -eq 0 ] || { echo "!! training failed ($rc)"; exit $rc; }
fi

echo "== scores on the held-out sets"
for s in eval_dev eval_test; do
  $PY intent/eval_intent.py --set "$WORK/$s.jsonl" --model "$STUDENT" --adapter "$WORK/adapter" ${INSTR[@]+"${INSTR[@]}"} --name "${SHORT}-intent-$RUN" --out intent/results
  [ -f "intent/labels/rules_$s.tsv" ] && $PY intent/eval_intent.py --set "$WORK/$s.jsonl" --rules "intent/labels/rules_$s.tsv" --name rules --out intent/results
done
# hand-written questions (labelled by a person, not by the teacher): the real test of new wording
for h in intent/handwritten/*.jsonl; do
  hn=$(basename "$h" .jsonl)
  $PY intent/eval_intent.py --set "$h" --model "$STUDENT" --adapter "$WORK/adapter" ${INSTR[@]+"${INSTR[@]}"} --name "${SHORT}-intent-$RUN" --out intent/results
  [ -f "intent/labels/rules_$hn.tsv" ] && $PY intent/eval_intent.py --set "$h" --rules "intent/labels/rules_$hn.tsv" --name rules --out intent/results
done
ls -la intent/results
echo "== DONE: copy intent/results/ to the Mac and push"
