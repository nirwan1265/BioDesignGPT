#!/bin/bash
#SBATCH --job-name=intent-r5
#SBATCH --output=logs/intent-r5.%j.out
#SBATCH --error=logs/intent-r5.%j.err
#SBATCH --partition=gpu_partners
#SBATCH --qos=short_gpu
#SBATCH --gres=gpu:rtx_6000_pro:1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=96G
#SBATCH --time=01:55:00
# Round 5 data, in three parts (PART=new|corpus|relabel), each its own job so none runs out of time:
#   new      the round-5 cues from the screened paper corpus: population block, an interaction with one named factor,
#            population structure (unsupported) -> generated/confusable5_<role>_corpus_<job>.jsonl
#   corpus   the earlier cues again, now written from the 14k corpus contexts -> generated/corpus5_<role>_corpus_<job>.jsonl
#   relabel  earlier mapping questions that state numbers, relabelled with v5 so they carry a population block
#            -> generated/repop5_<role>_relabel_<job>.jsonl
# Every question is labelled blind with the v5 instructions and kept only when the label passes common.check and
# has the reading's goal. Outputs are never overwritten.
#   for P in new corpus relabel; do PART=$P sbatch --exclude=gpu42 intent/generate_r5.slurm; done
#   LIMIT_CUE=2 PART=new sbatch --exclude=gpu42 intent/generate_r5.slurm     quick check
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
$PY -c "import sys; sys.path.insert(0, 'intent'); import common; assert common.INSTRUCTIONS_VERSION == 'v5', common.INSTRUCTIONS_VERSION"
OLD_CUES="gene best consistent predict fast change only find related smaller enriched"
case ${PART:?PART=new|corpus|relabel} in
  new)
    for R in dev train; do
      N=${LIMIT_CUE:-$([ $R = dev ] && echo 16 || echo 150)}
      $PY intent/generate_confusable.py ${EXTRA[@]+"${EXTRA[@]}"} --source corpus --role $R --cues population interacting ancestry \
          --prefix confusable5 --per-cue $N --out intent/generated --tag $SLURM_JOB_ID
    done ;;
  corpus)
    for R in dev train; do
      N=${LIMIT_CUE:-$([ $R = dev ] && echo 4 || echo 40)}
      $PY intent/generate_confusable.py ${EXTRA[@]+"${EXTRA[@]}"} --source corpus --role $R --cues $OLD_CUES \
          --prefix corpus5 --per-cue $N --out intent/generated --tag $SLURM_JOB_ID
    done ;;
  relabel)
    for R in dev train; do
      $PY intent/relabel_population.py ${EXTRA[@]+"${EXTRA[@]}"} --role $R --out intent/generated --tag $SLURM_JOB_ID
    done ;;
  *) echo "PART must be new, corpus or relabel"; exit 1 ;;
esac
ls -la intent/generated | tail -4
echo "== DONE: push intent/generated/*5_*_$SLURM_JOB_ID.jsonl"
