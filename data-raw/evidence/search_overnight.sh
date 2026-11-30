#!/bin/bash
# Every target of search_targets.tsv in its own tmux window (one species or one analysis per window), on the
# login node (compute nodes have no internet). Resumable: run it again and each window continues where it stopped.
#
#   cd /gpfs_common/share01/maize/ntanduk/BioDesignGPT/data-raw/evidence
#   Rscript search_papers.R --count all          # optional: hits per target first
#   bash search_overnight.sh                     # every target
#   bash search_overnight.sh human mouse field_trial      # only these
#   tmux attach -t papers                        # watch; Ctrl-b n / p moves between windows, Ctrl-b d leaves
#
# Output: $OUT/<target>/ (methods_text/, papers.tsv, by_study.tsv, study_methods.tsv); logs in $OUT/_logs/.
# The existing evidence ($HAVE) is only read, to skip papers we already have.
#
# On a laptop (no cluster folders, maybe no tmux):
#   OUT=~/evidence_search HAVE_LIST=~/have_pmcids.txt caffeinate -i bash search_overnight.sh
# Without tmux each target runs as its own background process (one log per target); keep the laptop awake and plugged in.
set -euo pipefail
BASE=${BASE:-/gpfs_common/share01/maize/ntanduk}
OUT=${OUT:-$BASE/design/evidence_search}
HAVE=${HAVE:-$BASE/design/evidence}
SESSION=${SESSION:-papers}
cd "$(dirname "$0")"
mkdir -p "$OUT/_logs"
if [ $# -gt 0 ]; then TARGETS="$*"; else TARGETS=$(awk -F'\t' 'NR>1{print $1}' search_targets.tsv); fi
HL=(); [ -n "${HAVE_LIST:-}" ] && HL=(--have-list "$HAVE_LIST")
if ! command -v tmux >/dev/null; then
  echo "no tmux: one background process per target"
  for t in $TARGETS; do
    nohup Rscript search_papers.R --target "$t" --out "$OUT" --have "$HAVE" ${HL[@]+"${HL[@]}"} >> "$OUT/_logs/$t.log" 2>&1 &
    echo "  $t: pid $!"; sleep 2
  done
  echo "status: tail -n 2 $OUT/_logs/*.log      stop all: pkill -f search_papers.R"
  wait
  exit 0
fi
tmux has-session -t "$SESSION" 2>/dev/null || tmux new-session -d -s "$SESSION" -n main "echo targets: $TARGETS; bash"
for t in $TARGETS; do
  if tmux list-windows -t "$SESSION" -F '#W' | grep -qx "$t"; then echo "window $t already running"; continue; fi
  tmux new-window -t "$SESSION" -n "$t" \
    "Rscript search_papers.R --target $t --out '$OUT' --have '$HAVE' ${HAVE_LIST:+--have-list '$HAVE_LIST'} 2>&1 | tee -a '$OUT/_logs/$t.log'; echo; echo '== $t finished'; bash"
  sleep 2      # stagger the starts so Europe PMC is not hit by every window at once
done
echo "started: $TARGETS"
echo "watch:   tmux attach -t $SESSION      (Ctrl-b n / p: next / previous window, Ctrl-b d: leave it running)"
echo "status:  tail -n 2 $OUT/_logs/*.log"
