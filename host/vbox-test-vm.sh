#!/usr/bin/env bash
# vbox-test-vm.sh — a VirtualBox VM on this host for the clean-VM install test (docs/vm-install-test.md, item 4).
# Not part of the testbed itself: it only creates, snapshots, restores and removes the test VM.
#
#   host/vbox-test-vm.sh create <ubuntu-22.04.5-*.iso>   create the VM (4 vCPU, 8 GB, 60 GB dynamic disk, NAT,
#                                                       SSH on host port 2222) and boot the installer
#   host/vbox-test-vm.sh snapshot                       after the OS install: power off and take snapshot clean-os
#   host/vbox-test-vm.sh restore                        power off and go back to clean-os (start of every attempt)
#   host/vbox-test-vm.sh start                          boot the VM (headless; use the SSH port or the GUI)
#   host/vbox-test-vm.sh status                         state, snapshots, CPU flags seen by VirtualBox
#   host/vbox-test-vm.sh destroy --yes                  power off, unregister and DELETE the VM and its disk
#
# Sizing (env): VM_NAME=uas-c2-install-test VM_CPUS=4 VM_MEM_MB=8192 VM_DISK_GB=60 VM_SSH_PORT=2222
# Inside the VM, after the install:  ssh -p 2222 <user>@127.0.0.1   (tick "Install OpenSSH server" in the installer)
# Do not run the VM during a measurement session on this host: it takes CPU from the testbed.
set -euo pipefail
VM="${VM_NAME:-uas-c2-install-test}"
CPUS="${VM_CPUS:-4}"; MEM="${VM_MEM_MB:-8192}"; DISK_GB="${VM_DISK_GB:-60}"; SSH_PORT="${VM_SSH_PORT:-2222}"
command -v VBoxManage >/dev/null || { echo "VBoxManage not found (install VirtualBox)"; exit 1; }
vbm() { VBoxManage "$@"; }
exists() { vbm list vms | grep -q "^\"$VM\" "; }
running() { vbm list runningvms | grep -q "^\"$VM\" "; }
poweroff() { if running; then vbm controlvm "$VM" acpipowerbutton || true; for _ in $(seq 1 60); do running || return 0; sleep 1; done; vbm controlvm "$VM" poweroff; sleep 2; fi; }
folder() { vbm showvminfo "$VM" --machinereadable | awk -F= '$1=="CfgFile" {gsub(/"/,"",$2); sub(/\/[^\/]*$/,"",$2); print $2}'; }

case "${1:-}" in
  create)
    ISO="${2:?usage: vbox-test-vm.sh create <ubuntu-22.04.5-*.iso>}"
    [ -f "$ISO" ] || { echo "ISO not found: $ISO"; exit 1; }
    case "$(basename "$ISO")" in ubuntu-22.04.5-*amd64.iso) ;; *) echo "expected an Ubuntu 22.04.5 amd64 ISO, got $(basename "$ISO")"; exit 1 ;; esac
    ! exists || { echo "VM $VM exists: use restore, or destroy --yes first"; exit 1; }
    lsmod | awk '$1=="kvm_intel" || $1=="kvm_amd" {print $3}' | grep -qv '^0$' \
      && echo "WARNING: KVM is in use by another VM; VirtualBox may fail with VERR_VMX_IN_VMX_ROOT_MODE"
    vbm createvm --name "$VM" --ostype Ubuntu_64 --register >/dev/null
    vbm modifyvm "$VM" --cpus "$CPUS" --memory "$MEM" --vram 32 --graphicscontroller vmsvga \
      --ioapic on --pae on --nestedpaging on --largepages on --hwvirtex on \
      --nic1 nat --natpf1 "ssh,tcp,127.0.0.1,$SSH_PORT,,22" --audio none --usb off --boot1 dvd --boot2 disk
    DIR="$(folder)"
    vbm createmedium disk --filename "$DIR/$VM.vdi" --size $((DISK_GB * 1024)) --format VDI --variant Standard >/dev/null
    vbm storagectl "$VM" --name SATA --add sata --controller IntelAhci --portcount 2
    vbm storageattach "$VM" --storagectl SATA --port 0 --device 0 --type hdd --medium "$DIR/$VM.vdi"
    vbm storageattach "$VM" --storagectl SATA --port 1 --device 0 --type dvddrive --medium "$ISO"
    echo "VM $VM created: $CPUS vCPU, $MEM MB, ${DISK_GB} GB dynamic disk, NAT, SSH on 127.0.0.1:$SSH_PORT"
    vbm startvm "$VM" --type gui >/dev/null
    echo "The installer is booting in a VirtualBox window. Minimal install; on the server ISO tick 'Install OpenSSH server'."
    echo "When the OS is installed and rebooted once: host/vbox-test-vm.sh snapshot"
    ;;
  snapshot)
    exists || { echo "no VM $VM"; exit 1; }
    poweroff
    vbm storageattach "$VM" --storagectl SATA --port 1 --device 0 --type dvddrive --medium emptydrive || true
    vbm snapshot "$VM" take clean-os --description "fresh Ubuntu 22.04.5, before any test command" >/dev/null
    echo "snapshot clean-os taken. Start an attempt: host/vbox-test-vm.sh restore && host/vbox-test-vm.sh start"
    ;;
  restore)
    exists || { echo "no VM $VM"; exit 1; }
    poweroff
    vbm snapshot "$VM" restore clean-os >/dev/null
    echo "VM $VM is back at clean-os (powered off)"
    ;;
  start)
    exists || { echo "no VM $VM"; exit 1; }
    running || vbm startvm "$VM" --type headless >/dev/null
    echo "VM $VM running. SSH: ssh -p $SSH_PORT <user>@127.0.0.1   (GUI: VirtualBox Manager, Show)"
    ;;
  status)
    exists || { echo "no VM $VM"; exit 0; }
    vbm showvminfo "$VM" --machinereadable | grep -E '^(VMState|cpus|memory)='
    vbm snapshot "$VM" list 2>/dev/null || echo "no snapshots"
    echo "host CPU flags seen by VirtualBox (AVX must be there for MongoDB): $(grep -m1 -o -w -E 'avx2?' /proc/cpuinfo | sort -u | tr '\n' ' ')"
    ;;
  destroy)
    exists || { echo "no VM $VM"; exit 0; }
    [ "${2:-}" = "--yes" ] || { echo "this deletes VM $VM and its disk; run: host/vbox-test-vm.sh destroy --yes"; exit 1; }
    poweroff
    vbm unregistervm "$VM" --delete
    echo "VM $VM deleted"
    ;;
  *) sed -n 2,17p "$0"; exit 1 ;;
esac
