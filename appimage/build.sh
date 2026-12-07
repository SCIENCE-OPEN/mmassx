#!/bin/sh
# Build the mMassX AppImage locally, inside a Debian 12 container.
#
# Usage: appimage/build.sh        (needs docker; output lands in dist/)
#
# CI runs appimage/build-in-container.sh directly in a debian:bookworm job,
# see .github/workflows/build-appimage.yml.
set -eu

repo=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$repo/dist"

exec docker run --rm \
    -v "$repo:/src:ro" \
    -v "$repo/dist:/out" \
    -e HOST_UID="$(id -u)" -e HOST_GID="$(id -g)" \
    debian:bookworm \
    sh /src/appimage/build-in-container.sh
