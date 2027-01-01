#!/bin/sh
# Installs the .deb on a clean system, the way a user would, and checks that
# mMassX starts and keeps running, and that the package can be removed.
#
# Usage (as root, in a fresh container of the distribution it was built for):
#   sh debian/install-test.sh path/to/mmassx_*.deb
set -eu

deb=$(realpath "$1")

fail() { echo "FAIL: $*"; exit 1; }

export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
# apt takes what mMassX needs from the distribution
apt-get install -y -qq --no-install-recommends "$deb" xvfb xauth >/dev/null
. /etc/os-release
echo "installed $(dpkg-query -W -f '${Package} ${Version}' mmassx) on $PRETTY_NAME"

# The C extension loads with the distribution's Python
(cd /usr/lib/mmassx && python3 -c 'import mspy.calculations')
mmassx-precompute-ions --help >/dev/null

# The HMDB library (CC BY-NC) is not in the package, see debian/copyright
if grep -q '<compound ' /usr/lib/mmassx/configs/compounds.xml; then
    fail "the package contains a compound library"
fi

# Help > User's Guide opens the PDF next to the configs folder
test -f "/usr/lib/mmassx/User Guide.pdf" || fail "User Guide.pdf is missing"

work=$(mktemp -d)
mkdir "$work/home"
set +e
HOME=$work/home timeout 20 xvfb-run -a mmassx > "$work/log.txt" 2>&1
rc=$?
set -e
cat "$work/log.txt"

[ "$rc" -eq 124 ] || fail "mMassX exited with status $rc within 20 s"
if grep -q 'Traceback' "$work/log.txt"; then
    fail "Python traceback"
fi
test -f "$work/home/.mmass/compounds.xml" || fail "~/.mmass was not set up"

apt-get purge -y -qq mmassx >/dev/null
test ! -e /usr/lib/mmassx || fail "files left in /usr/lib/mmassx after removal"

echo "install test ok: still running after 20 s, ~/.mmass set up, removed cleanly"
