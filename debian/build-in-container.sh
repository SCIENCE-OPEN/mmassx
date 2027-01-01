#!/bin/sh
# Builds the mMassX .deb for the distribution it runs on. Runs as root in a
# Debian or Ubuntu container: locally through debian/build.sh, in CI as a
# container job.
#
# SRC is the mMassX source tree (read only), OUT where the .deb goes.
# SNAPSHOT, if set, is added to the version of a build that is not a
# release, e.g. 20270101.8bf22ac gives 6.0.1+git20270101.8bf22ac.
set -eu

SRC=${SRC:-/src}
OUT=${OUT:-/out}
SNAPSHOT=${SNAPSHOT:-}

. /etc/os-release
distribution=$ID$VERSION_ID    # debian13, ubuntu24.04

export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends \
    build-essential debhelper devscripts equivs fakeroot >/dev/null

# Source: a clean copy of the tree, without the files listed under
# Files-Excluded in debian/copyright
rm -rf /build/mmassx
mkdir -p /build
cp -a "$SRC" /build/mmassx
cd /build/mmassx
chown -R root:root .
rm -rf .git dist build mspy/calculations.pyd configs/compounds.xml

# The version is set in one place, gui/config.py
upstream_version=$(sed -n "s/^version = '\(.*\)'$/\1/p" gui/config.py)
test -n "$upstream_version"
version=$upstream_version${SNAPSHOT:+"+git$SNAPSHOT"}

# A changelog entry for this build, on top of the packaging history. The "~"
# makes it older than the same version from Debian itself, should it get there.
maintainer=$(sed -n 's/^Maintainer: //p' debian/control)
{
    printf 'mmassx (%s-1~%s) %s; urgency=medium\n\n' "$version" "$distribution" "$VERSION_CODENAME"
    printf '  * Build of mMassX %s for %s %s.\n\n' "$version" "$NAME" "$VERSION_ID"
    printf ' -- %s  %s\n\n' "$maintainer" "$(date -R)"
    cat debian/changelog
} > /build/changelog
mv /build/changelog debian/changelog

mk-build-deps --install --remove \
    --tool 'apt-get -y -qq --no-install-recommends' debian/control >/dev/null

# Compiles the C extension and runs the tests
dpkg-buildpackage -b -us -uc

# GitHub replaces the "~" in the names of release files, so leave it out
mkdir -p "$OUT"
deb="$OUT/mmassx_${version}_${distribution}_$(dpkg --print-architecture).deb"
cp /build/mmassx_*.deb "$deb"
if [ -n "${HOST_UID:-}" ]; then
    chown "$HOST_UID:$HOST_GID" "$deb"
fi
ls -l "$deb"
