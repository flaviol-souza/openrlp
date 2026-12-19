#!/usr/bin/env bash
# demo-switch.sh — cell switches for the QGC demo (item 10b). NOT a measurement. Needs tools/demo-up.sh --cells 2.
#
#   tools/demo-switch.sh plan [--t-ho 0.3]   (if the UE is in cell 2, first a T_HO = 0 switch back to cell 1)
#                                            the step C cell plan and MODELLED signal (tools/traces/plan_stepC.csv,
#                                            signal_stepC.csv): 90 s, 8 switches at t = 10, 20, ..., 80 s. The
#                                            trajectory is SYNTHETIC: the flight in QGC does not cause the switches.
#   tools/demo-switch.sh long [--t-ho S]     one switch to the other cell. Default window: COM_DL_LOSS_T of the
#                                            running PX4 + 2 s (outside the standard), so that the PX4
#                                            data-link-loss failsafe can trigger. --t-ho 0.3: one short switch.
# Logs go to the running demo folder results/demo_*/: switch_plan.csv, signal.csv, switch_long_<n>.csv (cellctl formats),
# read by tools/demo/c2-monitor.py. Before each run it writes plan_pending.txt / switch_long_<n>.pending (start on
# CLOCK_MONOTONIC), so that the monitor can draw the PLANNED switches live: cellctl writes its logs only at the end. Both cells run at 100 Mb/s, so the only effect of a switch is its window.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
say() { echo "[demo-switch $(date +%H:%M:%S)] $*"; }
die() { say "STOP: $*"; exit 1; }
MODE="${1:-}"; shift || true
T_HO=""
while [ $# -gt 0 ]; do
  case "$1" in --t-ho) T_HO="${2:?}"; shift 2 ;; *) die "unknown option $1" ;; esac
done
docker exec gcs test -e /tmp/demo_on 2>/dev/null || die "the demo is not on (tools/demo-up.sh --cells 2)"
DEMO=$(docker exec gcs cat /tmp/demo_dir 2>/dev/null || true)     # written by demo-up for the running demo
[ -n "$DEMO" ] && [ -f "$ROOT/results/$DEMO/serving_cell" ] || die "the running demo has no 2 cells (tools/demo-up.sh --cells 2)"
D="$ROOT/results/$DEMO"; CD="/results/$DEMO"
exec 9> "$D/.switch.lock"                       # one switch run at a time (terminal and monitor buttons)
flock -n 9 || die "another demo-switch is running in $DEMO"
UE_RAN_IP=$(docker exec ue ip -4 -o addr show eth0 | awk '{split($4,a,"/"); print a[1]}')
CUR=$(cat "$D/serving_cell")

case "$MODE" in
  plan)
    T_HO="${T_HO:-0.3}"
    if [ "$CUR" != 1 ]; then
      # the plan starts in cell 1 (plan_stepC.csv); after a long switch the UE is in cell 2: bring it back with a
      # switch of zero drop window (T_HO = 0; step C measured 5.4-6.9 ms of reconfiguration gap for it). Logged.
      N=1; while [ -e "$D/switch_reset_$N.csv" ]; do N=$((N + 1)); done
      sleep 2                               # let the previous switch's gap window close first
      say "UE in cell $CUR: back to cell 1 first (T_HO 0, logged as switch_reset_$N.csv)"
      docker exec cell python3 /tools/cellctl.py switch --ue-ip "$UE_RAN_IP" --to 1 --t-ho 0 \
        --log "$CD/switch_reset_$N.csv" > "$D/switch_reset_$N.txt" 2>&1 || die "switch back to cell 1 failed"
      echo 1 > "$D/serving_cell"; CUR=1
      sleep 2
    fi
    printf 't_s,down_bps,up_bps\n0,100000000,100000000\n' > "$D/trace_100M.csv"
    say "plan: 90 s, 8 switches at t = 10..80 s, T_HO $T_HO s (synthetic trajectory, MODELLED signal)"
    # live marker for the monitor: cellctl writes its logs only at the end of the run. CLOCK_MONOTONIC is one clock
    # for the host and every container (same kernel); the true t0 is in cell_run.txt afterwards.
    if [ -e "$D/switch_plan.csv" ]; then    # a second plan in the same demo: keep the first one's logs, never overwrite
      K=1; while [ -e "$D/plan_prev_$K" ]; do K=$((K + 1)); done
      mkdir "$D/plan_prev_$K"
      for f in plan_pending.txt switch_plan.csv signal.csv cell_run.txt cell_updates.csv cell_updates_B.csv; do
        [ -e "$D/$f" ] && mv "$D/$f" "$D/plan_prev_$K/"
      done
      say "previous plan logs kept in results/$DEMO/plan_prev_$K/"
    fi
    echo "start_ns=$(python3 -c 'import time; print(time.monotonic_ns())') t_ho_s=$T_HO plan=/tools/traces/plan_stepC.csv signal=/tools/traces/signal_stepC.csv" > "$D/plan_pending.txt"
    docker exec cell python3 /tools/cellctl.py run --trace "$CD/trace_100M.csv" --cell 1 --out "$CD/cell_updates.csv" \
      --cell-trace "2:$CD/trace_100M.csv:$CD/cell_updates_B.csv" \
      --plan /tools/traces/plan_stepC.csv --plan-ue "$UE_RAN_IP" --t-ho "$T_HO" --switch-log "$CD/switch_plan.csv" \
      --signal /tools/traces/signal_stepC.csv --signal-log "$CD/signal.csv" --signal-alert-dbm -100 \
      --duration 90 --dt 0.1 > "$D/cell_run.txt" 2>&1 || die "cellctl run failed (results/$DEMO/cell_run.txt)"
    LAST=$(tail -1 "$ROOT/tools/traces/plan_stepC.csv" | cut -d, -f2)
    echo "$LAST" > "$D/serving_cell"
    say "done: $(($(wc -l < "$D/switch_plan.csv") - 1)) switches; UE in cell $LAST"
    ;;
  long)
    if [ -z "$T_HO" ]; then
      DL=$(docker exec drone /opt/px4-gazebo/bin/px4-param show COM_DL_LOSS_T 2>/dev/null \
           | awk '/COM_DL_LOSS_T/ {for (i=1;i<=NF;i++) if ($i ~ /^-?[0-9]+(\.[0-9]+)?$/) v=$i} END {print v}')
      [ -n "$DL" ] || die "could not read COM_DL_LOSS_T from PX4; give --t-ho"
      T_HO=$(python3 -c "print(float('$DL') + 2)")
      say "COM_DL_LOSS_T = $DL s (read from PX4) -> T_HO $T_HO s"
      echo "com_dl_loss_t_s=$DL" >> "$D/demo.txt"
    fi
    TO=$((3 - CUR)); N=1; while [ -e "$D/switch_long_$N.csv" ]; do N=$((N + 1)); done
    say "single switch $CUR -> $TO, T_HO $T_HO s$(python3 -c "print(' (long: outside the standard)' if float('$T_HO') >= 1 else '')")"
    echo "start_ns=$(python3 -c 'import time; print(time.monotonic_ns())') from=$CUR to=$TO t_ho_s=$T_HO" > "$D/switch_long_$N.pending"
    docker exec cell python3 /tools/cellctl.py switch --ue-ip "$UE_RAN_IP" --to "$TO" --t-ho "$T_HO" \
      --log "$CD/switch_long_$N.csv" > "$D/switch_long_$N.txt" 2>&1 || die "switch failed (results/$DEMO/switch_long_$N.txt)"
    echo "$TO" > "$D/serving_cell"
    say "done: UE in cell $TO"
    ;;
  *) echo "usage: $0 plan [--t-ho S] | long [--t-ho S]" >&2; exit 2 ;;
esac
