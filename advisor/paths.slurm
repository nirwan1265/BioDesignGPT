#!/bin/bash
#SBATCH --job-name=advisor-paths
#SBATCH --output=logs/advisor_paths_%j.out
#SBATCH --error=logs/advisor_paths_%j.err
#SBATCH --no-requeue
#SBATCH --partition=gpu_partners
#SBATCH --qos=short_gpu
#SBATCH --gres=gpu:h200:1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=96G
#SBATCH --time=01:55:00
# Study paths (advisor/README.md). STEP=cards builds one path card per paper in ABSTRACTS; STEP=answer answers
# QUESTIONS from the newest cards (or CARDS=...).
#   STEP=cards ABSTRACTS=$BASE/advisor_index/abstracts_maize_v1.jsonl sbatch --exclude=gpu42 advisor/paths.slurm
#   all papers in 24 shards (cards v2; each shard is its own job; outputs paths_<abstracts>_s<K>of<N>_<job>.jsonl):
#   for K in $(seq 0 23); do STEP=cards SHARD=$K/24 ABSTRACTS=$BASE/advisor_index/abstracts_all_v1.jsonl sbatch --exclude=gpu42 advisor/paths.slurm; done
#   STEP=answer QUESTIONS=advisor/questions/maize_nitrogen.txt CARDS="file1 file2 ..." sbatch --exclude=gpu42 advisor/paths.slurm
#   STEP=relabel CARDS="$(ls $BASE/advisor_index/paths_all_v1_s*of24_*[0-9].jsonl)" sbatch --exclude=gpu42 advisor/paths.slurm
set -euo pipefail
BASE=${BASE:-/gpfs_common/share01/maize/ntanduk}
export HF_HOME="$BASE/hf" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1 VLLM_NO_USAGE_STATS=1
export PYTHONDONTWRITEBYTECODE=1 TOKENIZERS_PARALLELISM=false VLLM_USE_FLASHINFER_SAMPLER=0
PY=/usr/local/usrapps/maize/ntanduk/biodes-gpu/bin/python
module load cuda 2>/dev/null || true
if command -v nvcc >/dev/null; then export CUDA_HOME=$(dirname "$(dirname "$(command -v nvcc)")"); fi
cd "${SLURM_SUBMIT_DIR:?submit from the BioDesignGPT root}"
mkdir -p logs
INDEX=${INDEX:-$(ls -dt $BASE/advisor_index/corpus_v[0-9]* 2>/dev/null | head -1)}
[ -s "$INDEX/tf.npz" ] || { echo "no index at '$INDEX' (set INDEX=...)"; exit 1; }
echo "index: $INDEX"
nvidia-smi --query-gpu=name,memory.total --format=csv
case ${STEP:?STEP=cards|answer|relabel} in
  cards)
    : "${ABSTRACTS:?set ABSTRACTS (advisor/fetch_abstracts.py output)}"
    TAG=$(basename "$ABSTRACTS" .jsonl | sed 's/^abstracts_//')
    if [ -n "${SHARD:-}" ]; then
      # a shard has one file named by shard, written every 256 papers; resubmitting the same shard after a
      # timeout adds only the missing papers (cards v3)
      OUT="$BASE/advisor_index/paths_${TAG}_s${SHARD%/*}of${SHARD#*/}_v3.jsonl"
      "$PY" advisor/paths.py --index "$INDEX" --abstracts "$ABSTRACTS" --shard "$SHARD" --out "$OUT" --resume
    elif [ -n "${PMCIDS:-}" ]; then
      # only the papers listed (e.g. cards that failed); answers read this file last so its cards win
      "$PY" advisor/paths.py --index "$INDEX" --abstracts "$ABSTRACTS" --pmcids "$PMCIDS" --out "$BASE/advisor_index/paths_${TAG}_redo_$SLURM_JOB_ID.jsonl"
    else
      "$PY" advisor/paths.py --index "$INDEX" --abstracts "$ABSTRACTS" --out "$BASE/advisor_index/paths_${TAG}_$SLURM_JOB_ID.jsonl"
    fi ;;
  answer)
    : "${QUESTIONS:?set QUESTIONS}"
    CARDS=${CARDS:-$(ls -t $BASE/advisor_index/paths_*.jsonl 2>/dev/null | head -1)}
    for f in $CARDS; do [ -s "$f" ] || { echo "no path cards at '$f' (run STEP=cards first, or set CARDS=...)"; exit 1; }; done
    echo "cards: $CARDS"
    ONT=$(ls $BASE/ontologies/*.obo 2>/dev/null | tr '\n' ' ')
    "$PY" advisor/advise.py --paths $CARDS ${ONT:+--ontology $ONT} --index "$INDEX" --questions "$QUESTIONS" --out-root "${OUT_ROOT:-$BASE/advisor_runs}" --job-id "$SLURM_JOB_ID" ;;
  relabel)
    # assays and analyses of existing cards re-labelled with the current techniques.tsv kinds (relabel.py)
    "$PY" advisor/relabel.py --cards ${CARDS:?CARDS=\"file1 file2 ...\"} ;;
  *) echo "STEP must be cards, answer or relabel"; exit 1 ;;
esac
