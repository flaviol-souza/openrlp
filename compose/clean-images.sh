#!/usr/bin/env bash
# clean-images.sh — removes the images of THIS project so that the next compose/up.sh builds every image from its
# Dockerfile, starting from a fresh download of the pinned base images. Images of other projects are not touched.
#
#   ./compose/clean-images.sh            dry run: lists what would be removed, changes nothing
#   ./compose/clean-images.sh --yes      removes it
#   ./compose/clean-images.sh --pulled --yes   also removes the pulled, not built, images (free5GC v4.3.0, mongo:4.4),
#                                        so the next up.sh downloads them again
#
# Removed by default:
#   1. built images: every image labelled com.docker.compose.project=free5gc-compose (cell, drone, gcs and their
#      old untagged builds) and c2-host-tools:1 (host/Dockerfile);
#   2. the pinned base images named in the FROM lines of images/*/Dockerfile and host/Dockerfile
#      (px4io/px4-sitl-gazebo, python:3.12-slim, ubuntu:22.04), so their layers are downloaded again;
#   3. the Docker build cache. Docker cannot limit this to one project: it also drops the cache of other builds on
#      this host. No data is lost: caches are rebuilt on demand.
# Never removed: containers, volumes (MongoDB: compose/down.sh --purge), results/, kernel modules (gtp5g DKMS).
# The stack must be down first (compose/down.sh); the script refuses while a container of the project runs.
#
# For experiments: apt and pip versions inside the images are NOT pinned (VERSIONS.md). A rebuild from scratch can
# change them. After the next up.sh, run tools/image-manifest.sh and compare data/manifests/images/ with git diff
# before measuring; record any change in logbook.md.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
YES=0; PULLED=0
for a in "$@"; do
  case "$a" in --yes) YES=1 ;; --pulled) PULLED=1 ;; -h|--help) sed -n 2,24p "$0"; exit 0 ;; *) echo "unknown option $a"; exit 1 ;; esac
done
PROJECT=free5gc-compose

running=$(docker ps -q --filter "label=com.docker.compose.project=$PROJECT")
[ -z "$running" ] || { echo "the stack is running ($(echo "$running" | wc -l) containers): run ./compose/down.sh first"; exit 1; }

declare -A SEEN; TARGETS=()
add() {  # add <image id or ref> <why>
  local id; id=$(docker image inspect -f '{{.Id}}' "$1" 2>/dev/null) || return 0
  [ -z "${SEEN[$id]:-}" ] || return 0
  SEEN[$id]=1; TARGETS+=("$id")
  printf '  %-14s %-8s %s\n' "${id#sha256:}" "$(docker image inspect -f '{{.Size}}' "$id" | awk '{printf "%.0fMB", $1/1e6}')" "$2"
}

echo "Images of this project to remove:"
while read -r id; do
  [ -n "$id" ] || continue
  add "$id" "built: $(docker image inspect -f '{{index .Config.Labels "com.docker.compose.service"}} {{.RepoTags}}' "$id")"
done < <(docker image ls -aq --no-trunc --filter "label=com.docker.compose.project=$PROJECT")
add c2-host-tools:1 "built: host/Dockerfile [c2-host-tools:1]"
while read -r ref; do
  add "$ref" "base image (FROM): $ref"
  add "${ref%@*}" "base image (FROM): ${ref%@*}"
done < <(grep -h '^FROM' "$ROOT"/images/*/Dockerfile "$ROOT"/host/Dockerfile | awk '{print $2}' | sort -u)
if [ "$PULLED" = 1 ]; then
  while read -r ref; do add "$ref" "pulled: $ref"; done \
    < <(docker image ls --format '{{.Repository}}:{{.Tag}}' | grep -E '^free5gc/[a-z0-9-]+:v4\.3\.0$|^mongo:4\.4$' | sort)
fi
[ "${#TARGETS[@]}" -gt 0 ] || echo "  (none)"
echo "Build cache (all builds on this host): $(docker system df --format '{{.Type}} {{.Size}}' | awk '$1=="Build" {print $3}')"

if [ "$YES" != 1 ]; then
  echo "Dry run: nothing removed. Run again with --yes to remove the images above and the build cache."
  exit 0
fi
if [ "${#TARGETS[@]}" -gt 0 ]; then
  docker image rm -f "${TARGETS[@]}" >/dev/null
fi
docker builder prune -af >/dev/null
echo "Removed ${#TARGETS[@]} images and the build cache. The next ./compose/up.sh builds everything from the Dockerfiles."
echo "Before measuring: ./tools/image-manifest.sh && git diff --stat data/manifests/images/"
docker system df
