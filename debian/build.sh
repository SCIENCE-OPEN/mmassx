#!/bin/sh
# Build the mMassX .deb locally, inside a container of the distribution it
# is for, then install and start it in a fresh one.
#
# Usage: debian/build.sh [IMAGE]    (needs docker; output lands in dist/)
#   IMAGE is debian:trixie (default), ubuntu:24.04 or ubuntu:26.04
#
# CI runs the same two scripts, see .github/workflows/build-deb.yml.
set -eu

image=${1:-debian:trixie}
repo=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$repo/dist"

# built in a folder of its own, so the test gets exactly this package
out=$(mktemp -d "$repo/dist/deb.XXXXXX")
trap 'rm -rf "$out"' EXIT

docker run --rm \
    -v "$repo:/src:ro" \
    -v "$out:/out" \
    -e HOST_UID="$(id -u)" -e HOST_GID="$(id -g)" \
    -e SNAPSHOT="${SNAPSHOT:-}" \
    "$image" sh /src/debian/build-in-container.sh

docker run --rm \
    -v "$repo/debian:/debian:ro" \
    -v "$out:/out:ro" \
    "$image" sh -c 'sh /debian/install-test.sh /out/*.deb'

mv "$out"/*.deb "$repo/dist/"
