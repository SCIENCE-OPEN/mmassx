#!/bin/sh
# Starts the AppImage on a host other than the one it was built on and
# checks that mMassX is still running after a while, with no Python
# traceback. Meant for an ubuntu:22.04 container: older harfbuzz (2.7) and
# glibc (2.35) than the Debian 12 build, so libraries the bundle wrongly
# takes from the host show up here.
#
# Usage (as root in the container): sh appimage/smoke-test.sh path/to/mMassX-*.AppImage
set -eu

appimage=$(readlink -f "$1")

# What a desktop provides: the libraries on the AppImage exclude list that
# the bundle links against, plus an X server to run under.
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends \
    xvfb xauth fonts-dejavu-core libgl1 libegl1 libglapi-mesa libfontconfig1 libfreetype6 \
    libharfbuzz0b libfribidi0 libxkbcommon0 libdbus-1-3 libwayland-client0 libdrm2 \
    libsm6 libice6 libexpat1 libx11-xcb1 libxcb-dri2-0 libxcb-dri3-0 libreadline8 >/dev/null
. /etc/os-release
echo "host: $PRETTY_NAME, glibc $(ldd --version | head -1 | awk '{print $NF}'), harfbuzz $(dpkg-query -W -f '${Version}' libharfbuzz0b)"

work=$(mktemp -d)
cd "$work"
# Extract rather than mount: containers have no FUSE.
"$appimage" --appimage-extract >/dev/null
mkdir home

set +e
HOME=$work/home timeout 20 xvfb-run -a squashfs-root/AppRun > log.txt 2>&1
rc=$?
set -e
cat log.txt

if [ "$rc" -ne 124 ]; then
    echo "FAIL: mMassX exited with status $rc within 20 s"
    exit 1
fi
if grep -q 'Traceback' log.txt; then
    echo "FAIL: Python traceback"
    exit 1
fi
test -f home/.mmass/compounds.xml || { echo "FAIL: ~/.mmass not set up"; exit 1; }
echo "smoke test ok: still running after 20 s, ~/.mmass set up"
