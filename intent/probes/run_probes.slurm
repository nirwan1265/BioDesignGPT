#!/bin/bash
#SBATCH --job-name=intent-probe
#SBATCH --output=logs/intent-probe.%j.out
#SBATCH --error=logs/intent-probe.%j.err
#SBATCH --partition=gpu_partners
#SBATCH --qos=short_gpu
#SBATCH --gres=gpu:rtx_6000_pro:1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=48G
#SBATCH --time=00:30:00
# Runs the served intent model (r4) on a probe file of typed questions and prints each reading next to the expected one.
#   SET=intent/probes/user_2026-12-03.jsonl sbatch --exclude=gpu42 intent/probes/run_probes.slurm
# Probe files are typed questions to look at, never training data.
set -euo pipefail
BASE=${BASE:-/gpfs_common/share01/maize/ntanduk}
export HF_HOME=$BASE/hf HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 VLLM_NO_USAGE_STATS=1
module load cuda 2>/dev/null || true
if command -v nvcc >/dev/null; then export CUDA_HOME=$(dirname "$(dirname "$(command -v nvcc)")"); fi
export VLLM_USE_FLASHINFER_SAMPLER=0
PY=${CONDA_PREFIX:?activate the biodes conda env before sbatch}/bin/python
cd "$SLURM_SUBMIT_DIR"; mkdir -p logs intent/results
SET=${SET:?SET=<probe jsonl>}
RUN=${RUN:-r4}
W=$BASE/intent_work/Qwen2.5-1.5B-Instruct_$RUN
$PY intent/eval_intent.py --set "$SET" --model Qwen/Qwen2.5-1.5B-Instruct --adapter "$W/adapter" --name "Qwen2.5-1.5B-Instruct-intent-$RUN" --out intent/results
P=$(ls -t intent/results/Qwen2.5-1.5B-Instruct-intent-${RUN}_$(basename "$SET" .jsonl)_*_preds.jsonl | head -1)
$PY - "$P" <<'PY'
import json, sys
for l in open(sys.argv[1]):
    r = json.loads(l); p = r.get("pred") or {}; g = r["gold"]
    terms = "; ".join(f"{t.get('factor')} ({t.get('role')}: {t.get('evidence')!r})" for t in p.get("goal_terms") or [])
    print(f"\n{r['id']}: {r['question']}\n  model:    {p.get('analysis_goal')} {p.get('unsupported_label') or ''} | {terms} | response {(p.get('response') or {}).get('name')}\n  expected: {g['analysis_goal']}")
PY
echo "== DONE: push $P"
