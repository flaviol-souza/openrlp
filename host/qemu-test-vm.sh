#!/usr/bin/env bash
# qemu-test-vm.sh — a QEMU/KVM VM on this host for the clean-VM install test (docs/vm-install-test.md, item 4).
# Not part of the testbed itself: it only creates, snapshots, restores and removes the test VM.
# (VirtualBox 6.1 crashed in the BIOS on this host's 6.8 kernel; QEMU/KVM uses the kernel's own hypervisor.)
#
#   host/qemu-test-vm.sh create <ubuntu-22.04.5-*.iso>   create the disk and boot the installer in a window
#   host/qemu-test-vm.sh snapshot                       after the OS is installed: power off, snapshot clean-os
#   host/qemu-test-vm.sh restore                        power off and go back to clean-os (start of every attempt)
#   host/qemu-test-vm.sh start [--gui]                  boot the installed VM (headless by default; SSH port 2222)
#   host/qemu-test-vm.sh stop                           ACPI power off (forced after 60 s)
#   host/qemu-test-vm.sh status                         running or not, disk size, snapshots
#   host/qemu-test-vm.sh destroy --yes                  power off and DELETE the VM disk and its snapshots
#
# Sizing (env): VM_NAME=uas-c2-install-test VM_CPUS=4 VM_MEM_MB=8192 VM_DISK_GB=60 VM_SSH_PORT=2222
#               VM_DIR=~/qemu-vms/<name>  VM_DISPLAY=gtk (window for create / start --gui; 'none' = no window)
# Inside the VM, after the install:  ssh -p 2222 <user>@127.0.0.1   (tick "Install OpenSSH server" in the installer)
# Needs /dev/kvm and no other hypervisor holding VT-x (a running VirtualBox VM blocks KVM).
# Do not run the VM during a measurement session on this host: it takes CPU from the testbed.
set -euo pipefail
VM="${VM_NAME:-uas-c2-install-test}"
CPUS="${VM_CPUS:-4}"; MEM="${VM_MEM_MB:-8192}"; DISK_GB="${VM_DISK_GB:-60}"; SSH_PORT="${VM_SSH_PORT:-2222}"
DIR="${VM_DIR:-$HOME/qemu-vms/$VM}"; DISPLAY_KIND="${VM_DISPLAY:-gtk}"
DISK="$DIR/$VM.qcow2"; PIDF="$DIR/qemu.pid"; MON="$DIR/monitor.sock"; LOG="$DIR/qemu.log"
for c in qemu-system-x86_64 qemu-img python3; do command -v "$c" >/dev/null || { echo "$c not found"; exit 1; }; done

running() { [ -f "$PIDF" ] && kill -0 "$(cat "$PIDF")" 2>/dev/null; }
monitor() { python3 - "$MON" "$1" <<'EOF'
import socket, sys, time
s = socket.socket(socket.AF_UNIX); s.connect(sys.argv[1]); time.sleep(0.2); s.recv(4096)
s.sendall((sys.argv[2] + "\n").encode()); time.sleep(0.5); s.close()
EOF
}
stop_vm() {
  running || { rm -f "$PIDF"; return 0; }
  monitor system_powerdown || true
  for _ in $(seq 1 60); do running || { rm -f "$PIDF"; return 0; }; sleep 1; done
  echo "no ACPI shutdown after 60 s: forcing power off"; monitor quit || kill "$(cat "$PIDF")"; sleep 2; rm -f "$PIDF"
}
check_kvm() {
  [ -r /dev/kvm ] && [ -w /dev/kvm ] || { echo "/dev/kvm not accessible (add yourself to group kvm)"; exit 1; }
  pgrep -x VBoxHeadless >/dev/null || pgrep -x VirtualBoxVM >/dev/null \
    && { echo "a VirtualBox VM is running and holds VT-x: stop it first"; exit 1; } || true
}
boot() {  # $1 = display, rest = extra args
  local disp="$1"; shift
  check_kvm
  setsid qemu-system-x86_64 -name "$VM" -accel kvm -cpu host -smp "$CPUS" -m "$MEM" -machine q35 \
    -drive file="$DISK",if=virtio,format=qcow2,discard=unmap \
    -nic user,model=virtio-net-pci,hostfwd=tcp:127.0.0.1:"$SSH_PORT"-:22 \
    -display "$disp" -vga std -monitor unix:"$MON",server,nowait -pidfile "$PIDF" "$@" \
    >"$LOG" 2>&1 < /dev/null &
  for _ in $(seq 1 20); do running && return 0; sleep 0.5; done
  echo "QEMU did not start; see $LOG:"; tail -5 "$LOG"; exit 1
}

case "${1:-}" in
  create)
    ISO="${2:?usage: qemu-test-vm.sh create <ubuntu-22.04.5-*.iso>}"
    [ -f "$ISO" ] || { echo "ISO not found: $ISO"; exit 1; }
    case "$(basename "$ISO")" in ubuntu-22.04.5-*amd64.iso) ;; *) echo "expected an Ubuntu 22.04.5 amd64 ISO, got $(basename "$ISO")"; exit 1 ;; esac
    [ ! -e "$DISK" ] || { echo "VM disk exists ($DISK): use restore, or destroy --yes first"; exit 1; }
    mkdir -p "$DIR"
    qemu-img create -q -f qcow2 "$DISK" "${DISK_GB}G"
    boot "$DISPLAY_KIND" -cdrom "$(realpath "$ISO")" -boot once=d
    echo "VM $VM: $CPUS vCPU, $MEM MB, ${DISK_GB} GB qcow2 at $DISK, SSH on 127.0.0.1:$SSH_PORT"
    echo "The installer is booting in a QEMU window. Minimal install; tick 'Install OpenSSH server'; nothing else."
    echo "At the end choose 'Reboot Now'; log in once, run 'uname -r' INSIDE the VM, then: host/qemu-test-vm.sh snapshot"
    ;;
  snapshot)
    [ -e "$DISK" ] || { echo "no VM disk at $DISK"; exit 1; }
    stop_vm
    used=$(qemu-img info --output=json "$DISK" | python3 -c 'import json,sys; print(json.load(sys.stdin)["actual-size"]//2**20)')
    [ "$used" -ge 1024 ] || { echo "the disk holds only ${used} MB: the OS is not installed yet. No snapshot taken."; exit 1; }
    qemu-img snapshot -l "$DISK" | grep -qw clean-os && { echo "snapshot clean-os already exists"; exit 1; }
    qemu-img snapshot -c clean-os "$DISK"
    echo "snapshot clean-os taken (${used} MB used). Each attempt: host/qemu-test-vm.sh restore && host/qemu-test-vm.sh start"
    ;;
  restore)
    [ -e "$DISK" ] || { echo "no VM disk at $DISK"; exit 1; }
    stop_vm
    qemu-img snapshot -a clean-os "$DISK"
    echo "VM $VM is back at clean-os (powered off)"
    ;;
  start)
    [ -e "$DISK" ] || { echo "no VM disk at $DISK"; exit 1; }
    if running; then echo "VM $VM already running"; else
      if [ "${2:-}" = "--gui" ]; then boot "$DISPLAY_KIND"; else boot none; fi
    fi
    echo "VM $VM running. SSH (wait ~30 s for boot): ssh -p $SSH_PORT <user>@127.0.0.1"
    ;;
  stop) stop_vm; echo "VM $VM powered off" ;;
  status)
    [ -e "$DISK" ] || { echo "no VM $VM (no disk at $DISK)"; exit 0; }
    if running; then echo "running (pid $(cat "$PIDF"))"; else echo "powered off"; fi
    qemu-img info -U "$DISK" | grep -E '^(virtual size|disk size)'
    qemu-img snapshot -U -l "$DISK" 2>/dev/null | grep -q clean-os && qemu-img snapshot -U -l "$DISK" || echo "no snapshots"
    ;;
  screenshot)  # for remote checks: dump the screen to a PPM file
    running || { echo "not running"; exit 1; }
    monitor "screendump ${2:?usage: screenshot <file.ppm>}"; echo "screen saved to $2"
    ;;
  destroy)
    [ -e "$DISK" ] || [ -d "$DIR" ] || { echo "no VM $VM"; exit 0; }
    [ "${2:-}" = "--yes" ] || { echo "this deletes $DIR (VM disk and snapshots); run: host/qemu-test-vm.sh destroy --yes"; exit 1; }
    stop_vm
    rm -f "$DISK" "$PIDF" "$MON" "$LOG"; rmdir "$DIR" 2>/dev/null || true
    echo "VM $VM deleted"
    ;;
  *) sed -n 2,19p "$0"; exit 1 ;;
esac
