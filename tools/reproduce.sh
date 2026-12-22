#!/usr/bin/env bash
# reproduce.sh — from the published data to every paper figure and table, in one command (docs/REPRODUCE.md).
#
#   tools/reproduce.sh [--only L|I|all] [--dest DIR]
#
# 1. tools/fetch-data.sh downloads only the releases the figures need and checks every tarball against
#    data/releases.sha256 and the release, and every run against its manifest in data/manifests/
#    (claim L: data-m3 rep and ctl 1..5, data-m3b rep and byp 1..5, about 120 MB; the ctl and byp runs
#    only feed the descriptive columns of tab_outliers; claim I: data-stepC, about 160 MB; --only all also
#    data-r3b2, about 60 MB, for the actuator start delay in numbers.tex).
# 2. tools/figures/make_all.py draws the figures and writes the tables into <DEST>/figures/.
# DEST defaults to results/; runs already there that verify are used as they are, nothing is overwritten.
# Needs: bash, curl, tar, sha256sum, python3 with matplotlib. No Docker, no 5G stack, no login.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ONLY=all; DEST="$ROOT/results"
while [ $# -gt 0 ]; do
  case "$1" in
    --only) ONLY="$2"; shift 2 ;;
    --dest) DEST="$(mkdir -p "$2" && cd "$2" && pwd)"; shift 2 ;;
    *) echo "usage: $0 [--only L|I|all] [--dest DIR]" >&2; exit 2 ;;
  esac
done
python3 -c 'import matplotlib' 2>/dev/null || { echo "python3 with matplotlib is needed (pip install matplotlib)" >&2; exit 1; }
export C2_DATA_DEST="$DEST" C2_RESULTS="$DEST"
mkdir -p "$DEST/figures"   # a fresh clone has no results/figures/ (gate 6-5, first attempt)
if [ "$ONLY" = L ] || [ "$ONLY" = all ]; then
  "$ROOT/tools/fetch-data.sh" data-m3 data-m3-rep-{1,2,3,4,5}.tar.gz data-m3-ctl-{1,2,3,4,5}.tar.gz   # boot 1 (2026-12-04)
  "$ROOT/tools/fetch-data.sh" data-m3b data-m3b-rep-{1,2,3,4,5}.tar.gz data-m3b-byp-{1,2,3,4,5}.tar.gz  # boot 2 (2026-12-19, item 8)
fi
if [ "$ONLY" = I ] || [ "$ONLY" = all ]; then
  "$ROOT/tools/fetch-data.sh" data-stepC
fi
if [ "$ONLY" = all ]; then
  "$ROOT/tools/fetch-data.sh" data-r3b2 data-r3b2.tar.gz   # actuator start delay for numbers.tex (make_numbers.py), about 60 MB
fi
if [ "$ONLY" = I ] || [ "$ONLY" = all ]; then
  # Claim I needs the gap analysis. It is recomputed here from the raw one-way streams with the current
  # tools/c2-gaps.py: the analysis/ shipped in data-stepC was made by its 2026-12-15 version (before e960fa5) and
  # is kept as published, not used. Same violation table; some D differ by up to ~0.2 ms (window assignment).
  mapfile -t GAPRUNS < <(find "$DEST" -maxdepth 1 -type d -name 'm4a_gap_c1_*_t*_[0-9]*' ! -name '*_down_*' | sort)
  [ "${#GAPRUNS[@]}" -gt 0 ] || { echo "no step-C run in $DEST" >&2; exit 1; }
  python3 "$ROOT/tools/c2-gaps.py" "${GAPRUNS[@]}" --out-root "$DEST/figures/c2gaps" > "$DEST/figures/c2gaps.log"
  export C2_C2GAPS="$DEST/figures/c2gaps"
fi
python3 "$ROOT/tools/figures/make_all.py" --only "$ONLY" --out "$DEST/figures"
echo "[reproduce] figures and tables in $DEST/figures (list: python3 tools/figures/make_all.py --list)"
