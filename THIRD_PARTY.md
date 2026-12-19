# Third-party components and licences

This repository's own code is under the MIT licence (`LICENSE`). Its data (`data/` and the GitHub Release assets `data-*`) is under CC BY 4.0 (`LICENSE-DATA`).

**Nothing below is redistributed by this repository or its releases.** The images are pulled from their registries or built from the Dockerfiles in `images/` on the user's machine. The `third_party/free5gc-compose` submodule points to the upstream repository at a fixed commit, and its files are never edited here.

Checked on 2026-12-19, by reading the licence file or package metadata where the "How checked" column says so. Versions are in `VERSIONS.md`.

| Component | Version | Licence | How checked | How this repository uses it |
|---|---|---|---|---|
| [free5GC](https://github.com/free5gc/free5gc), [free5gc-compose](https://github.com/free5gc/free5gc-compose) | v4.3.0 | Apache-2.0 | `third_party/free5gc-compose/LICENSE.txt`; free5GC README | git submodule; images `free5gc/*:v4.3.0` pulled |
| [gtp5g](https://github.com/free5gc/gtp5g) | v0.9.5 | GPL-2.0 | `LICENSE` in the DKMS source (`/usr/src/gtp5g-0.9.5/`) | downloaded and built by DKMS on the user's host (`host/`) |
| [UERANSIM](https://github.com/aligungr/UERANSIM) | image `free5gc/ueransim:v4.3.0` | GPL-3.0, dual-licensed: the upstream README states that commercial use needs a commercial licence | upstream README (the image ships no licence file) | image pulled; gNB and UE containers |
| [MongoDB Community Server](https://www.mongodb.com/legal/licensing/server-side-public-license) | 4.4 (image `mongo:4.4`) | SSPL v1 (not OSI-approved) | MongoDB licensing FAQ: versions released after 2018-10-16 | image pulled by free5gc-compose; free5GC's database |
| [PX4-Autopilot](https://github.com/PX4/PX4-Autopilot) | v1.18.0 (image `px4io/px4-sitl-gazebo`) | BSD-3-Clause | upstream README and PX4 developer docs | base image of `images/drone` |
| [Gazebo Harmonic](https://gazebosim.org) | 8.15.0 (in the PX4 image) | Apache-2.0 | `/usr/share/doc/gz-harmonic/copyright`, `libgz-sim8/copyright` in the drone image | simulator, inside the PX4 image |
| [MAVSDK-Python](https://github.com/mavlink/MAVSDK-Python) | 3.17.4 | BSD-3-Clause (package classifier: BSD) | pip metadata in the gcs image | installed by pip in `images/gcs` |
| [pymavlink](https://github.com/ArduPilot/pymavlink) | 2.4.50 | LGPL-3.0 | pip metadata in the gcs image | installed by pip in `images/gcs`; imported, not modified |
| [pyulog](https://github.com/PX4/pyulog) | 1.4.0 | BSD-3-Clause | pip metadata in the gcs image | installed by pip in `images/gcs` |
| [Wireshark / tshark](https://www.wireshark.org) | 4.4.19 (Debian) | GPL-2.0-or-later | `/usr/share/doc/tshark/copyright` in the gcs image | Debian package in `images/gcs`; run as a separate program |
| [tcpdump](https://www.tcpdump.org) | Debian package | BSD-3-Clause | `/usr/share/doc/tcpdump/copyright` in the gcs image | Debian package; captures |
| iproute2 (`tc`) | Debian package | GPL-2.0 | `/usr/share/doc/iproute2/copyright` | Debian package in `images/cell`, `images/gcs`; run as a separate program |
| Base images | `python:3.12-slim`, `ubuntu:22.04` (digests in `VERSIONS.md`) | the licences of their Debian/Ubuntu packages; Python: PSF-2.0 | — | `FROM` lines of the Dockerfiles |

**Notes**
- The GPL and LGPL components are used as separate programs, kernel modules or unmodified imported libraries, and none is shipped by this repository. The MIT licence of this repository's code is compatible with that use. *This is the authors' reading, not legal advice.*
- **UERANSIM, commercial use:** the upstream README requires a commercial licence for commercial use. This testbed is for research. Anyone who reuses it commercially must check with the UERANSIM author.
- **MongoDB:** the SSPL places conditions on offering MongoDB as a service to third parties. The testbed runs it locally, as free5GC's internal database.
- **3GPP specifications:** the copies in `docs/3gpp/` are git-ignored and not distributed. `docs/3gpp/MANIFEST.md` lists their names and hashes, so the reader can download the same versions from 3GPP.
