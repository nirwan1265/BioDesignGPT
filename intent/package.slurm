#!/bin/bash
#SBATCH --job-name=intent-package
#SBATCH --output=logs/intent-package.%j.out
#SBATCH --error=logs/intent-package.%j.err
#SBATCH --partition=gpu_partners
#SBATCH --qos=short_gpu
#SBATCH --gres=gpu:rtx_6000_pro:1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=00:45:00
# Packs the trained student for CPUs (merged model + GGUF + prompt.json + model card), then re-scores the
# MERGED model on the hand-written sets: it must match the adapter's scores (r2 1.5B: v1 93.8%, v2 79.2%).
#
# Once, on the LOGIN node (compute nodes have no internet):
#   git clone --depth 1 https://github.com/ggml-org/llama.cpp $BASE/llama.cpp
#   (the conversion uses llama.cpp's own gguf-py; if it stops on a missing Python module, pip install it there)
# Then:
#   sbatch intent/package.slurm                              # 1.5B r2 (default)
#   STUDENT=Qwen/Qwen2.5-7B-Instruct sbatch intent/package.slurm
#   RUN=r4 sbatch intent/package.slurm                      # prompt.json carries the instructions that run was trained with
# Output: $BASE/intent_pack/<name>_<jobid>/ (never overwritten). Upload from the LOGIN node (see the log's last lines).
set -euo pipefail
BASE=${BASE:-/gpfs_common/share01/maize/ntanduk}
export HF_HOME=$BASE/hf HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 VLLM_NO_USAGE_STATS=1
module load cuda 2>/dev/null || true
if command -v nvcc >/dev/null; then export CUDA_HOME=$(dirname "$(dirname "$(command -v nvcc)")"); fi
export VLLM_USE_FLASHINFER_SAMPLER=0
PY=${CONDA_PREFIX:?activate the biodes conda env before sbatch}/bin/python
cd "$SLURM_SUBMIT_DIR"; mkdir -p logs intent/results

STUDENT=${STUDENT:-Qwen/Qwen2.5-1.5B-Instruct}
SHORT=$(basename "$STUDENT")
RUN=${RUN:-r2}
WORK=${WORK:-$BASE/intent_work/${SHORT}_$RUN}
SIZE=$(echo "$SHORT" | grep -o '[0-9.]*B' | head -1 | tr 'B' 'b')
NAME=${NAME:-biodes-intent-${SIZE}-${RUN}}
LLAMA=${LLAMA:-$BASE/llama.cpp}
OUT=$BASE/intent_pack/${NAME}_${SLURM_JOB_ID}

[ -s "$WORK/adapter/adapter_config.json" ] || { echo "!! no adapter in $WORK/adapter"; exit 1; }
INSTR=(); case $RUN in r1|r2) INSTR=(--instructions v2) ;; r3) INSTR=(--instructions v3) ;; r4) INSTR=(--instructions v4) ;; esac   # the prompt the run was trained with
$PY intent/package_model.py --base "$STUDENT" --adapter "$WORK/adapter" --out "$OUT" --name "$NAME" --llama "$LLAMA" ${INSTR[@]+"${INSTR[@]}"}

echo "== merged model on the hand-written sets (must match the adapter's scores)"
for h in intent/handwritten/*.jsonl; do
  $PY intent/eval_intent.py --set "$h" --model "$OUT/hf" ${INSTR[@]+"${INSTR[@]}"} --name "${NAME}-merged" --out intent/results
done
ls -la "$OUT"
cat <<EOF
== DONE. Upload from the LOGIN node (once: hf auth login, with a WRITE token from huggingface.co/settings/tokens):
  hf upload nirwan1265/$NAME $OUT . --exclude "hf/*" --commit-message "$NAME (job $SLURM_JOB_ID)"
(one Hugging Face repo per version, so a new round never replaces an old file)
Then copy intent/results/${NAME}-merged_* to the Mac and push.
EOF
