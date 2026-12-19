#!/usr/bin/env bash
# fetch-data.sh — download published data, check every byte, unpack into results/.
#
#   tools/fetch-data.sh <tag> [asset.tar.gz ...]     all assets of <tag> listed in data/releases.sha256, or only those
#   tools/fetch-data.sh --list                       the tags and assets this repository knows
#
# Checks, in order (any failure stops before anything is written to results/):
#   1. the tarball's SHA-256 against data/releases.sha256 (in git: what was published)
#   2. the tarball's SHA-256 against the release's own <asset>.sha256 (what GitHub serves next to it)
#   3. after unpacking into a temporary directory: `sha256sum -c <manifest>` for every run directory that has one,
#      data/manifests/<run>/SHA256SUMS (measurement runs) or data/manifests/artifact/<run>/SHA256SUMS (artifact
#      test runs); top-level entries without a manifest are covered by checks 1-2 only
# Then each top-level entry is moved into results/. Nothing in results/ is ever overwritten (docs/DATA.md rule):
#   - a run already there whose manifest verifies is kept as it is;
#   - a directory without a manifest (e.g. analysis/) is merged file by file: a missing file is added, an
#     identical file is left, a different file stops the script before anything of that asset is written;
#   - an identical file is left; anything else already there stops the script.
#
# Options (environment): C2_DATA_FROM=<dir>  read the tarballs from a local directory instead of GitHub
#                        C2_DATA_DEST=<dir>  unpack there instead of results/ (used by the reproduction test)
# Needs: curl (or C2_DATA_FROM), tar, sha256sum. No login: the releases are public.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_URL="${C2_REPO_URL:-https://github.com/flaviol-souza/uas-c2-5g-testbed}"
LIST="$ROOT/data/releases.sha256"
DEST="${C2_DATA_DEST:-$ROOT/results}"
FROM="${C2_DATA_FROM:-}"
say() { echo "[fetch] $*"; }
die() { echo "[fetch] ERROR: $*" >&2; exit 1; }

[ -f "$LIST" ] || die "missing $LIST"
if [ "${1:-}" = "--list" ]; then
  awk '{split($2,a,"/"); print a[1], a[2]}' "$LIST" | awk '{t[$1]=t[$1]" "$2} END {for (k in t) print k":"t[k]}' | sort
  exit 0
fi
TAG="${1:?usage: fetch-data.sh <tag> [asset.tar.gz ...] | --list}"; shift
if [ $# -gt 0 ]; then ASSETS=("$@")
else mapfile -t ASSETS < <(awk -v t="$TAG" '{split($2,a,"/"); if (a[1]==t) print a[2]}' "$LIST"); fi
[ "${#ASSETS[@]}" -gt 0 ] || die "no asset of tag $TAG in $LIST (tools/fetch-data.sh --list)"

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
mkdir -p "$DEST"
TOTAL_RUNS=0
manifest() {  # $1 = entry name -> path of its manifest, or nothing
  local m
  for m in "$ROOT/data/manifests/$1/SHA256SUMS" "$ROOT/data/manifests/artifact/$1/SHA256SUMS"; do
    [ -f "$m" ] && { echo "$m"; return; }
  done
}
for A in "${ASSETS[@]}"; do
  WANT=$(awk -v k="$TAG/$A" '$2==k {print $1}' "$LIST")
  [ -n "$WANT" ] || die "$TAG/$A is not in $LIST"
  if [ -n "$FROM" ]; then
    cp "$FROM/$A" "$TMP/$A" 2>/dev/null || die "not found: $FROM/$A"
    cp "$FROM/$A.sha256" "$TMP/$A.sha256" 2>/dev/null || die "not found: $FROM/$A.sha256"
  else
    say "downloading $TAG/$A"
    curl -fsSL -o "$TMP/$A" "$REPO_URL/releases/download/$TAG/$A" || die "download failed: $TAG/$A"
    curl -fsSL -o "$TMP/$A.sha256" "$REPO_URL/releases/download/$TAG/$A.sha256" || die "download failed: $TAG/$A.sha256"
  fi
  GOT=$(sha256sum "$TMP/$A" | cut -d' ' -f1)
  [ "$GOT" = "$WANT" ] || die "$A: SHA-256 $GOT, data/releases.sha256 says $WANT"
  REL=$(cut -d' ' -f1 "$TMP/$A.sha256")
  [ "$GOT" = "$REL" ] || die "$A: SHA-256 $GOT, the release's $A.sha256 says $REL"
  say "$A: SHA-256 matches git and the release ($GOT)"

  X="$TMP/x_${A%.tar.gz}"; mkdir -p "$X"
  tar -C "$X" -xzf "$TMP/$A" || die "$A: tar failed"
  NRUN=0; NOMAN=0
  for E in "$X"/*; do
    N=$(basename "$E")
    M=$(manifest "$N")
    if [ -d "$E" ] && [ -n "$M" ]; then
      (cd "$E" && sha256sum --quiet -c "$M") || die "$A: $N does not match ${M#"$ROOT"/}"
      NRUN=$((NRUN + 1))
    else NOMAN=$((NOMAN + 1)); fi
  done
  SKIP=" "; MERGE=" "
  for E in "$X"/*; do   # all checks passed; first make sure nothing would be overwritten
    N=$(basename "$E")
    [ -e "$DEST/$N" ] || continue
    M=$(manifest "$N")
    if [ -d "$E" ] && [ -n "$M" ]; then
      (cd "$DEST/$N" && sha256sum --quiet -c "$M") >/dev/null 2>&1 \
        || die "$DEST/$N exists and does not verify: nothing of $A was written (move it aside yourself)"
      say "$N already in $DEST and verifies: kept, not overwritten"; SKIP="$SKIP$N "; continue
    fi
    if [ -f "$E" ] && [ -f "$DEST/$N" ] && cmp -s "$E" "$DEST/$N"; then SKIP="$SKIP$N "; continue; fi
    { [ -d "$E" ] && [ -d "$DEST/$N" ]; } || die "$DEST/$N exists: nothing of $A was written (move it aside yourself)"
    while IFS= read -r f; do
      [ ! -e "$DEST/$N/$f" ] || cmp -s "$E/$f" "$DEST/$N/$f" \
        || die "$DEST/$N/$f exists and differs: nothing of $A was written (move it aside yourself)"
    done < <(cd "$E" && find . -type f | sed 's#^\./##')
    MERGE="$MERGE$N "
  done
  for E in "$X"/*; do
    N=$(basename "$E")
    case "$SKIP" in *" $N "*) continue ;; esac
    case "$MERGE" in
      *" $N "*) (cd "$E" && find . -type f | sed 's#^\./##') | while IFS= read -r f; do
                  [ -e "$DEST/$N/$f" ] && continue
                  mkdir -p "$(dirname "$DEST/$N/$f")" && mv "$E/$f" "$DEST/$N/$f"
                done; say "$N: merged into $DEST/$N (existing identical files left as they were)" ;;
      *) mv "$E" "$DEST/$N" ;;
    esac
  done
  say "$A: $NRUN run(s) verified against their manifests, $NOMAN other entr(y/ies) covered by the tarball hash"
  TOTAL_RUNS=$((TOTAL_RUNS + NRUN))
done
say "done: ${#ASSETS[@]} asset(s) of $TAG in $DEST, $TOTAL_RUNS run manifest(s) verified"
