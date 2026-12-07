#!/bin/sh
# Builds the mMassX AppImage. Runs inside debian:bookworm: locally through
# appimage/build.sh, in CI as a container job. Debian 12 is deliberate: its
# glibc (2.36) is old enough that the result runs on most current
# distributions. Python, wxPython, numpy and pandas come from Debian's own
# packages, copied into an AppDir with their dependencies.
#
# SRC is the mMassX source tree (read only), OUT where the AppImage goes.
set -eu

SRC=${SRC:-/src}
OUT=${OUT:-/out}

export DEBIAN_FRONTEND=noninteractive
APPDIR=/build/AppDir
USR=$APPDIR/usr

apt-get update -qq
apt-get install -y -qq --no-install-recommends \
    ca-certificates curl patch gcc python3-dev python3-setuptools file squashfs-tools desktop-file-utils \
    python3 python3-wxgtk4.0 python3-numpy python3-pandas python3-joblib python3-distro \
    libglib2.0-bin libgdk-pixbuf2.0-bin librsvg2-common shared-mime-info \
    adwaita-icon-theme dconf-gsettings-backend

# Source: a clean copy of the tree, with the C extension built.
rm -rf /build/src && mkdir -p /build && cp -a "$SRC" /build/src && cd /build/src
rm -rf build dist .git
(cd mspy && python3 setup.py -q build_ext --inplace && rm -rf build)

# Dependency closure of the runtime packages, minus what the host must
# provide (libc and friends; the exclude list below handles the libraries).
roots="python3 python3-wxgtk4.0 python3-numpy python3-pandas python3-joblib python3-distro \
    librsvg2-common shared-mime-info adwaita-icon-theme dconf-gsettings-backend libgdk-pixbuf2.0-bin"
pkgs=$(apt-cache depends --recurse --no-recommends --no-suggests --no-conflicts \
    --no-breaks --no-replaces --no-enhances $roots | grep '^\w' | sort -u)
for p in $pkgs; do
    dpkg -s "$p" >/dev/null 2>&1 || continue
    case $p in
        libc6|libc-bin|dpkg|debconf|perl-base|base-files|tzdata) continue ;;
    esac
    dpkg -L "$p" | while read -r f; do
        case $f in /usr/*) ;; *) continue ;; esac
        case $f in /usr/share/doc/*|/usr/share/man/*|/usr/share/locale/*|/usr/share/lintian/*|/usr/include/*) continue ;; esac
        if [ -f "$f" ] || [ -L "$f" ]; then
            mkdir -p "$APPDIR$(dirname "$f")"
            cp -a "$f" "$APPDIR$f"
        fi
    done
done

# Debian reaches libblas.so.3 and liblapack.so.3 (needed by numpy) through
# update-alternatives symlinks, which dpkg -L does not list, so the copy
# above only has the real files in blas/ and lapack/, where the loader never
# looks. Link them where it does, or numpy fails to import on any host
# without its own BLAS.
lib=lib/x86_64-linux-gnu
for l in blas/libblas.so.3 lapack/liblapack.so.3; do
    test -e "$USR/$lib/$l"
    ln -sf "$l" "$USR/$lib/$(basename "$l")"
done

# The application itself: /usr/lib/mmassx, as in the Debian package.
mkdir -p "$USR/lib/mmassx"
cp -a mmass.py precompute_ions_cache.py mspy gui configs readme.md changelog.md license.txt "User Guide.pdf" "$USR/lib/mmassx/"
rm -f "$USR/lib/mmassx/mspy/calculations.pyd" "$USR/lib/mmassx/mspy/calculations.c" "$USR/lib/mmassx/mspy/setup.py"
rm -rf "$USR/lib/mmassx/gui/images/msw" "$USR/lib/mmassx/gui/images/mac"

# Generated data the packages normally build in postinst/triggers.
glib-compile-schemas "$USR/share/glib-2.0/schemas"
# Without the compiled MIME database GTK cannot tell its theme's SVG assets
# are SVG ("Could not load a pixbuf from .../check-symbolic.svg").
update-mime-database "$USR/share/mime"
# The loader cache is written by a package trigger, so dpkg -L misses it.
# It keeps /usr/ paths; AppRun rewrites them to the mount point at runtime.
pixbuf=lib/x86_64-linux-gnu/gdk-pixbuf-2.0/2.10.0
cp /usr/$pixbuf/loaders.cache "$USR/$pixbuf/loaders.cache"

# Libraries the host is expected to provide (AppImage community exclude list),
# except libharfbuzz: we bundle Debian 12's pango, which needs harfbuzz 4.0
# or newer, and hosts such as Ubuntu 22.04 (harfbuzz 2.7) fail with
# "libpango-1.0.so.0: undefined symbol:
# hb_ot_layout_get_horizontal_baseline_tag_for_script". The exclude list
# itself documents that error next to its pango entry.
curl -fsSL https://raw.githubusercontent.com/AppImageCommunity/pkg2appimage/master/excludelist \
    | sed 's/#.*//' | awk 'NF{print $1}' | grep -v '^libharfbuzz\.so\.0$' > /build/excludelist
while read -r lib; do
    find "$USR/lib" -name "$lib" -print -delete
done < /build/excludelist | sed 's/^/excluded: /'

# Trim. Setuid/setgid helpers (passwd, chsh, dbus launch helper) come in
# with the dependency closure; they cannot work from an AppImage.
find "$USR" -name __pycache__ -type d -prune -exec rm -rf {} +
find "$APPDIR" -type f -perm /6000 -print -delete | sed 's/^/removed setuid: /'
rm -rf "$USR/lib/python3.11/test" "$USR/lib/python3/dist-packages/pandas/tests" \
    "$USR/lib/python3/dist-packages/numpy/tests"

# The app opens links and the user guide through xdg-open, directly or via
# Python's webbrowser module. Those are host programs and must not see the
# bundle's libraries, so put a shim first on PATH that undoes AppRun's
# LD_LIBRARY_PATH.
cat > "$USR/bin/xdg-open" <<'SHIM'
#!/bin/sh
if [ -n "${APPIMAGE_ORIG_LD_LIBRARY_PATH:-}" ]; then
    export LD_LIBRARY_PATH=$APPIMAGE_ORIG_LD_LIBRARY_PATH
else
    unset LD_LIBRARY_PATH
fi
PATH=/usr/local/bin:/usr/bin:/bin
exec xdg-open "$@"
SHIM
chmod +x "$USR/bin/xdg-open"

# Desktop integration.
cp "$SRC/appimage/AppRun" "$APPDIR/AppRun"
chmod +x "$APPDIR/AppRun"
cp "$SRC/linux/mmassx.desktop" "$APPDIR/mmassx.desktop"
cp "$SRC/gui/images/gtk/icon_256.png" "$APPDIR/mmassx.png"
for s in 16 32 48 128 256; do
    mkdir -p "$USR/share/icons/hicolor/${s}x${s}/apps"
    cp "$SRC/gui/images/gtk/icon_$s.png" "$USR/share/icons/hicolor/${s}x${s}/apps/mmassx.png"
done
desktop-file-validate "$APPDIR/mmassx.desktop"

# Self-check with the bundled Python only (no host Python on the path):
# the C extension, numpy, pandas and wx load, and a digest gives the right
# masses.
env -i HOME=/tmp PATH=/usr/bin:/bin LD_LIBRARY_PATH="$USR/lib/x86_64-linux-gnu:$USR/lib" \
    PYTHONHOME="$USR" PYTHONPATH="$USR/lib/python3/dist-packages:$USR/lib/python3.11:$USR/lib/mmassx" \
    PYTHONNOUSERSITE=1 "$USR/bin/python3" - <<'PY'
import numpy, pandas, wx
import mspy.calculations
from mspy import mod_proteo
from mspy.obj_sequence import sequence
from gui import config, libs
peptides = mod_proteo.digest(sequence('AAKGGRPLLKCCR'), 'Trypsin')
masses = {''.join(p.chain): round(p.mz(1)[0], 4) for p in peptides}
# expected: residue masses + water + proton, worked out independently
assert masses == {'AAK': 289.187, 'GGRPLLK': 740.4777, 'CCR': 381.1373}, masses
assert len(libs.compounds) > 0
print('self-check ok: mMassX', config.version, 'wx', wx.version(), 'numpy', numpy.__version__)
PY

version=$(sed -n "s/^version = '\(.*\)'/\1/p" "$SRC/gui/config.py")
curl -fsSL -o /build/appimagetool \
    https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
chmod +x /build/appimagetool
mkdir -p "$OUT"
out=$OUT/mMassX-$version-x86_64.AppImage
ARCH=x86_64 /build/appimagetool --appimage-extract-and-run --no-appstream "$APPDIR" "$out"
chown "${HOST_UID:-0}:${HOST_GID:-0}" "$out"
ls -lh "$out"
