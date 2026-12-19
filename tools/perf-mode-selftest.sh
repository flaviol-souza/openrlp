#!/usr/bin/env bash
# perf-mode-selftest.sh — `host/perf-mode.sh status` must succeed on a machine without cpufreq/cpuidle
# (a VM or a container), printing n/a. Before the 2026-12-19 fix it exited 1 silently there, which made
# tools/run-meta.sh and every run script under set -e stop in 1 s with an empty log (artifact closing run 2).
# Reads only a fake sysfs tree in a temporary directory; changes nothing on the host.
#
# Usage: tools/perf-mode-selftest.sh      (exit 0 = all cases pass)
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
FAIL=0
check() {  # $1 name, $2 fake sysfs dir, $3 expected governor line
  local out rc
  out="$(C2_SYSFS_CPU="$2" "$ROOT/host/perf-mode.sh" status 2>&1)"; rc=$?
  if [ "$rc" -eq 0 ] && grep -qx "$3" <<<"$out"; then echo "ok   $1"
  else echo "FAIL $1 (exit $rc)"; printf "     %s\n" "$out"; FAIL=1; fi
}

# 1. VM: cpu dirs exist, no cpufreq, no cpuidle
mkdir -p "$T/vm/cpu0" "$T/vm/cpu1"
check "no cpufreq, no cpuidle (VM)" "$T/vm" "governor=n/a"

# 2. empty sysfs dir
mkdir -p "$T/empty"
check "empty cpu dir" "$T/empty" "governor=n/a"

# 3. physical-like: 2 CPUs on performance, one C-state
for c in 0 1; do mkdir -p "$T/hw/cpu$c/cpufreq"; echo performance > "$T/hw/cpu$c/cpufreq/scaling_governor"; done
mkdir -p "$T/hw/cpu0/cpuidle/state0"; echo POLL > "$T/hw/cpu0/cpuidle/state0/name"
echo 0 > "$T/hw/cpu0/cpuidle/state0/latency"; echo 0 > "$T/hw/cpu0/cpuidle/state0/disable"
check "cpufreq present" "$T/hw" "governor=performance x2 "

[ "$FAIL" = 0 ] && echo "perf-mode selftest: PASS" || echo "perf-mode selftest: FAIL"
exit "$FAIL"
