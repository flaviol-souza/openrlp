# Clean-VM install test (v1 checklist item 4)

**Goal.** A person who has never seen this repository goes from a fresh Ubuntu 22.04 VM to `ALL OK` and a flying smoke test in **under 60 minutes**, by following only the README. This is the first thing an artifact evaluator will try. The test finds every dependency that exists on the lab host but is not written down.

The acceptance criteria are fixed in `logbook.md` (entry of 2026-12-18, "clean-VM install test") before the first attempt.

## 0. When to use the VM

Day-to-day work and every measurement happen on the lab host. The clean VM is used only at a release point, about 30 min each time (install and artifact test from `clean-os`, on one pushed commit):
- a change to `host/install-ubuntu2204.sh`, to a Dockerfile or a base image, or to the Ubuntu release;
- a fix for a defect that only the VM showed (for example, no `cpufreq` in sysfs: logbook, 2026-12-19);
- before each version (v1, a submission).

`restore` reverts the disk to `clean-os` and erases everything done since. **Copy `results/` out whole** before any `restore` or `destroy`; `stop` only powers off and keeps the disk.

## 1. The VM

| Item | Value | Why |
|---|---|---|
| Hypervisor | KVM/libvirt (virt-manager), VirtualBox or VMware: any **full** VM | `gtp5g` is a kernel module: WSL2, Docker Desktop and containers do not work |
| CPU | 8 vCPU, CPU model **host-passthrough** (VirtualBox: default is fine if AVX shows in the guest) | MongoDB 4.4 needs AVX; the README sizing is 8 vCPU / 16 GB |
| RAM | 16 GB | README sizing |
| Disk | 80 GB, thin | ~10 GB of images, build cache and results; the installer refuses < 20 GB free and warns < 40 GB; a 60 GB disk is the tested minimum |
| Network | NAT with Internet access | ~4.5 GB of downloads (the PX4 image alone is 2.2 GB) |
| ISO | Ubuntu **22.04.5** (desktop or server), minimal install, no extra packages | the installer needs only what the ISO brings |
| Kernel | the 22.04 **HWE 6.8** kernel. The 22.04.5 desktop ISO installs it. On a server install, check `uname -r`: if it is 5.15, the installer installs the HWE kernel and asks for one reboot | `host/dkms.conf` builds gtp5g with gcc-12, the compiler of the HWE 6.8 kernel |

Take a **snapshot right after the OS install** (`clean-os`). Every attempt starts from that snapshot, so a second attempt never benefits from the first.

### 1a. On the lab host with QEMU/KVM (no second machine needed)

The lab host has hardware virtualization (`/dev/kvm`), QEMU and enough free resources. `host/qemu-test-vm.sh` creates the test VM with the minimum sizing: 4 vCPU, 8 GB, a 60 GB qcow2 disk under `~/qemu-vms/`, user-mode NAT, and SSH forwarded to `127.0.0.1:2222`. With 4 vCPU and 8 GB, the installer prints sizing WARNINGs; that is expected and is not a manual step. VirtualBox 6.1 is not used: on this host's 6.8 kernel it crashed in the BIOS at every boot (logbook, 2026-12-18).

1. Download the ISO and check it against Ubuntu's `SHA256SUMS`. The **server** ISO is smaller and lets you SSH in from a host terminal, which makes copy and paste easy:
   ```bash
   cd ~/Downloads
   wget https://releases.ubuntu.com/22.04.5/ubuntu-22.04.5-live-server-amd64.iso https://releases.ubuntu.com/22.04.5/SHA256SUMS
   sha256sum -c --ignore-missing SHA256SUMS
   ```
2. Create the VM: `host/qemu-test-vm.sh create ~/Downloads/ubuntu-22.04.5-live-server-amd64.iso`. The installer opens in a QEMU window. Choose a minimal install, create your user, and tick **Install OpenSSH server**; add no other package. **Wait until the install finishes**, choose "Reboot Now", log in, and run `uname -r` **inside the VM**. The Server installer's default LVM layout leaves about half of the disk unused (the installer's preflight then fails: 19 GB free on a 60 GB disk); extend it before the snapshot: `sudo lvextend -r -l +100%FREE /dev/ubuntu-vg/ubuntu-lv`, then `df -h /`. Nothing else: no `git clone`, no `apt`. If it shows 5.15, the attempt also exercises the HWE kernel stage (one extra reboot, counted in the time).
3. Snapshot the clean system: `host/qemu-test-vm.sh snapshot`. It powers the VM off first, and it refuses if the disk holds less than 1 GB, i.e. if the OS was not installed.
4. For each attempt: `host/qemu-test-vm.sh restore && host/qemu-test-vm.sh start`, wait about 30 s, then `ssh -p 2222 <user>@127.0.0.1`, and follow section 2. `start --gui` shows the console instead.
5. Copy **all** results out before any `restore` or `destroy` (`restore` erases them): `mkdir -p ~/vm-results && scp -r -P 2222 '<user>@127.0.0.1:uas-c2-5g-testbed/results/*' ~/vm-results/`. The pattern `artifact_*` alone misses the `DESCARTADA_*` runs. Then archive what is evidence (install logs, the artifact summary) under `data/manifests/`; note that `.gitignore` ignores `*.log`, so add logs with `git add -f`.
6. When item 4 is closed: `host/qemu-test-vm.sh destroy --yes`.

Do not run the VM during a measurement session. KVM and VirtualBox cannot hold VT-x at the same time; the script refuses to start while a VirtualBox VM runs.

## 2. The attempt (what to do, what to time)

1. Revert to `clean-os`, boot, log in as a normal user with sudo rights. **Start the clock** when you type the first command below.
2. Follow only the README. Today that is:
   ```bash
   sudo apt-get update && sudo apt-get install -y git
   git clone --recurse-submodules https://github.com/flaviol-souza/uas-c2-5g-testbed.git
   cd uas-c2-5g-testbed
   ./host/install-ubuntu2204.sh
   ```
3. If the installer says `REBOOT NEEDED`: `sudo reboot`, log in again, `cd uas-c2-5g-testbed`, run `./host/install-ubuntu2204.sh` again. The reboot counts in the time.
4. **Stop the clock** when the installer prints `RESULT: PASS` (it ends with `ALL OK` and `SMOKE TEST PASSED`).
5. Copy out `results/install_*.log` (one file per invocation) and record what is listed in section 4.

Do **not** fix anything by hand without writing it down. Every manual step, error message or README ambiguity is a finding, even if the attempt ends in PASS.

## 3. Pass criteria (item 4 is closed when all hold in one attempt)

- (a) `RESULT: PASS` in the last installer log: `ALL OK` from `compose/check.sh` and `SMOKE TEST PASSED` from the smoke test.
- (b) Wall-clock time from the first command to `RESULT: PASS` **< 60 min**, reboot included.
- (c) **No manual step** beyond the README commands, plus the one reboot the installer asks for. Typing the sudo password is allowed.
- (d) The installer log shows the versions of `VERSIONS.md`: kernel 6.8.x HWE, gtp5g 0.9.5, free5gc-compose submodule at v4.3.0 (`887b9a1`). Docker and Compose may be newer than on the lab host (the Docker apt repository is not pinned); record them.

If (a) holds but (b) fails only because of download time, record the download speed. In that case the fix is to tell the evaluator what to expect, not to change the code. If (c) fails, fix the script or the README and repeat **from the snapshot**.

## 4. What to record (in `logbook.md`)

- Hypervisor, VM sizing, ISO and kernel before and after the installer, download speed (for example, from the time of `docker pull` of the PX4 image in the log).
- Total time and the per-stage times (`stage_s` lines in the log).
- Every finding: what happened, the exact message, the fix (commit), and whether the attempt was repeated.
- The final installer log goes to `data/manifests/install/` (it holds no secrets: user name and paths only).

## 5. Known risks to watch on the first attempt

These are guesses, not findings:
- **AVX in the guest.** With a generic CPU model, MongoDB exits at once and `check.sh` reports the `mongodb` container restarting. The preflight catches this before anything is installed.
- **5.15 kernel on a server install.** The HWE install and reboot add about 5 minutes.
- **Docker rate limits** on anonymous pulls from Docker Hub (free5GC, mongo, PX4, python images). If a pull fails with `toomanyrequests`, wait or `docker login`; record it.
- **First-boot apt locks** (`unattended-upgrades` running). The installer fails at stage 2 with a lock message; wait and run it again; record it.
- **gtp5g build** inside the privileged container: needs `linux-headers-$(uname -r)` on the host, which the installer installs, and network access to clone gtp5g from GitHub.
