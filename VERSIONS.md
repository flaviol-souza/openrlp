# VERSIONS.md — pinned versions of the testbed

Every version change goes here AND in `logbook.md`. Update only on purpose.

| Component | Version / tag | Commit | Note |
| --- | --- | --- | --- |
| Host OS | Ubuntu 22.04.5 LTS (jammy) | — | roadmap plan B (target was 24.04) |
| Kernel | 6.8.0-149-generic | — | x86_64; headers: `linux-headers-6.8.0-149-generic` 6.8.0-149.149~22.04.1 |
| gtp5g compiler | gcc-12 (Ubuntu 12.3.0-1ubuntu1~22.04.3) | — | the same one the 22.04 HWE 6.8 kernel was built with; other gcc versions may break `modversions` |
| gtp5g | v0.9.5 | 973d001b25832c5a8e8d34f6381eb0c705fb523d | registered in the host's **DKMS** (`gtp5g/0.9.5`); installed at `/lib/modules/<krel>/updates/dkms/gtp5g.ko` |
| SCTP | in-tree kernel module | — | `/lib/modules/6.8.0-149-generic/kernel/net/sctp/sctp.ko` |
| Docker Engine | 29.6.2 | — | daemon on the host, access through the docker group |
| Docker Compose | v5.3.1 | — | plugin v2 |
| free5GC (free5gc-compose) | v4.3.0 | submodule `third_party/free5gc-compose` (source of truth: `git submodule status`) | images `free5gc/*:v4.3.0`; gtp5g 0.9.5 is the only version supported by the UPF |
| UERANSIM (compose image) | v4.3.0 | — (image `free5gc/ueransim:v4.3.0`) | gNB and UE in separate containers |
| PX4 SITL | v1.18.0 | — | image `px4io/px4-sitl-gazebo:v1.18.0` (digest in the Stage 2 section below) |
| Gazebo | Harmonic (8.15.0) | — | included in the PX4 image; world `default`, model `gz_x500` |

## Module loading note (important for reproducibility)

The automation session runs **without sudo** (sandbox with `no_new_privileges`).
Kernel modules (SCTP, gtp5g) are loaded by a **privileged Docker
container** — see `host/load-modules.sh`. gtp5g is managed by **DKMS**
(`host/dkms-register-gtp5g.sh`): new kernels install it automatically
(`AUTOINSTALL=yes`), as long as the new kernel's headers are present.
`host/load-modules.sh` compares the `.ko`'s `vermagic` with `uname -r` and aborts
with a clear message if they differ, instead of letting the UPF fail silently.

Building gtp5g: kernel 6.8.0-149 was built with gcc-12
(x86_64-linux-gnu-gcc-12, Ubuntu 12.3.0); use gcc-12 and have libelf-dev in the
build environment.

## Security note

Belonging to the **docker** group is, in practice, equivalent to having root on the host: any
member can open a privileged container and mount `/`, `/lib/modules`, etc.
That is how the kernel modules were installed without sudo. For a laboratory
testbed this is acceptable. If the host is shared, agree on it with whoever
administers the machine.

## Stage 2 (M2)
| Item | Version |
|---|---|
| PX4 SITL + Gazebo Harmonic | image `px4io/px4-sitl-gazebo:v1.18.0` (digest `sha256:3b8c020d54dc23f508e90ba39566611a2606138aface2a6404991648382e1a52`) |
| World / model | `default` / `gz_x500` |
| MAVSDK-Python | `==3.17.4` (pinned; v4 changed the API) |

## Stage 2 (M2) — tools and images

| Component | Version | Note |
| --- | --- | --- |
| pymavlink | 2.4.50 | GCS image: TIMESYNC cross-check and pcap decoding |
| tshark | 4.4.19 | Debian package in the GCS image; no MAVLink dissector |
| GCS base image | `python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016` | |
| Host scripts base image | `ubuntu:22.04@sha256:1ec65b2719518e27d4d25f104d93f9fac60dc437f81452302406825c46fcc9cb` | local image `c2-host-tools:1` |
| apt/pip packages of the images | not pinned by version | lists recorded in `data/manifests/images/` (`tools/image-manifest.sh`) |

## Image digests of the 5G core and RAN (recorded 2026-12-21, lab host)

The compose files pull these images by tag; the digests below are those present on 2026-12-21 on the lab host that ran the v1 runs (not re-checked against each run). They are a record, not enforced by the compose files. To check a host: `docker image inspect --format '{{index .RepoDigests 0}}' <image>`.

| Image | Digest |
| --- | --- |
| `free5gc/amf:v4.3.0` | `sha256:5035b443fb2d780ba75e576cde6cb7264ba143462945fd84c6b1bb10c0f4eeb2` |
| `free5gc/ausf:v4.3.0` | `sha256:0692a2583bc10700bd4f7e6d02c8a97acaa58acf5a1c707e16a741cfc014f6bd` |
| `free5gc/chf:v4.3.0` | `sha256:844d775d2a29eb99101e543514a23a0c0e343564dfdc3dbd37a9d188573944f6` |
| `free5gc/nrf:v4.3.0` | `sha256:e0c7bf50ca27d2af01ad4bad3f4772f9d07a564b9b280786f9bec9ec0d023751` |
| `free5gc/nssf:v4.3.0` | `sha256:b073ed0b2f918a0d54338a8cedf03b53304d51ad3778f6b5aa739397df37515f` |
| `free5gc/pcf:v4.3.0` | `sha256:035d238081e393294a8c880b1582aab497d75e9a2169a4b65673403c9a27a19c` |
| `free5gc/smf:v4.3.0` | `sha256:8b005eeb6af02fa9f3c5a65b5017ecfc057a53392db1be9fbd3b3fa2ac8ef473` |
| `free5gc/udm:v4.3.0` | `sha256:7bff71f639e1666f315a6059fe99812ff7bfdfceea4cd3b021aa7145cbbe3197` |
| `free5gc/udr:v4.3.0` | `sha256:47d9f8be58b32d6284eff42efe68e868e31c21e0f5372744ddbcab87d46c49b8` |
| `free5gc/ueransim:v4.3.0` | `sha256:93bcf5277024f204d355a2f1a902f02a2c78015f73289f2eb597bc1c8f91126a` |
| `free5gc/upf:v4.3.0` | `sha256:95d890d582c37e1d3e205bb7c21d17bef2d3d4ed673fa9f95956a0c83e8fb568` |
| `free5gc/webui:v4.3.0` | `sha256:425e8d609ce9f34644b4382170ba5f29dbbbb252c7504004688358608c93aadb` |
| `mongo:4.4` | `sha256:4be76f674fc4b27859816811b8baa3c51830eb1dbf4ca81a51e26b79edd662ef` |

## Long-term risks to reproduction

- **Kernel and gtp5g:** the UPF needs the gtp5g kernel module (v0.9.5), built against the host kernel with the matching compiler. A future kernel can break the build; the pinned pair is kernel 6.8.0-149 with gcc-12 (above).
- **Docker Hub:** the images above may be removed or retagged upstream. The digests let a reader detect a change; an archived copy (`docker save`) alongside the final DOI would remove the dependency.
- **apt and pip packages inside the images** are not pinned by version (lists in `data/manifests/images/`).
