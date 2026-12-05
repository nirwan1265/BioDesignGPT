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
#   STEP=answer QUESTIONS=advisor/questions/maize_nitrogen.txt sbatch --exclude=gpu42 advisor/paths.slurm
set -euo pipefail
BASE=${BASE:-/gpfs_common/share01/maize/ntanduk}
export HF_HOME="$BASE/hf" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1 VLLM_NO_USAGE_STATS=1
export PYTHONDONTWRITEBYTECODE=1 TOKENIZERS_PARALLELISM=false VLLM_USE_FLASHINFER_SAMPLER=0
PY=/usr/local/usrapps/maize/ntanduk/biodes-gpu/bin/python
module load cuda 2>/dev/null || true
if command -v nvcc >/dev/null; then export CUDA_HOME=$(dirname "$(dirname "$(command -v nvcc)")"); fi
cd "${SLURM_SUBMIT_DIR:?submit from the BioDesignGPT root}"
mkdir -p logs
INDEX=${INDEX:-$(ls -dt $BASE/advisor_index/corpus_v2* 2>/dev/null | head -1)}
[ -s "$INDEX/tf.npz" ] || { echo "no index at '$INDEX' (set INDEX=...)"; exit 1; }
echo "index: $INDEX"
nvidia-smi --query-gpu=name,memory.total --format=csv
case ${STEP:?STEP=cards|answer} in
  cards)
    : "${ABSTRACTS:?set ABSTRACTS (advisor/fetch_abstracts.py output)}"
    "$PY" advisor/paths.py --index "$INDEX" --abstracts "$ABSTRACTS" --out "$BASE/advisor_index/paths_$(basename "$ABSTRACTS" .jsonl | sed 's/^abstracts_//')_$SLURM_JOB_ID.jsonl" ;;
  answer)
    : "${QUESTIONS:?set QUESTIONS}"
    CARDS=${CARDS:-$(ls -t $BASE/advisor_index/paths_*.jsonl 2>/dev/null | head -1)}
    [ -s "$CARDS" ] || { echo "no path cards (run STEP=cards first, or set CARDS=...)"; exit 1; }
    echo "cards: $CARDS"
    "$PY" advisor/advise.py --paths "$CARDS" --index "$INDEX" --questions "$QUESTIONS" --out-root "${OUT_ROOT:-$BASE/advisor_runs}" --job-id "$SLURM_JOB_ID" ;;
  *) echo "STEP must be cards or answer"; exit 1 ;;
esac
