# mMassX AppImage

A single file, `mMassX-<version>-x86_64.AppImage`, that runs on most
current x86_64 Linux distributions without installing anything:

    chmod +x mMassX-*-x86_64.AppImage
    ./mMassX-*-x86_64.AppImage [file ...]

## Building

    appimage/build.sh        # needs docker; output lands in dist/

GitHub Actions builds it on every push to master (as a workflow artifact)
and attaches it to each published release
(`.github/workflows/build-appimage.yml`).

## How it works

- `build-in-container.sh` runs in `debian:bookworm`. Debian 12 is
  deliberate: its glibc is old enough for most current distributions.
  Python 3.11, wxPython 4.2, numpy and pandas are Debian's own packages.
- It builds the `calculations` C extension, copies the runtime package
  closure into an AppDir, drops the libraries on the AppImage community
  exclude list (the host provides those) except libharfbuzz, which the
  bundled pango needs in version 4.0 or newer, links libblas and liblapack
  where the loader finds them (Debian reaches them through
  update-alternatives), compiles the MIME database, drops the setuid
  helpers that come along, runs a self-check with the bundled Python (imports, a tryptic
  digest with known masses, the compound library), and packs the AppDir
  with appimagetool.
- `AppRun` points Python and GTK at the bundle and starts `mmass.py`.
- A shim `usr/bin/xdg-open` restores the host `LD_LIBRARY_PATH`, so links
  and the User Guide open with host tools instead of the bundled
  libraries. `AppRun` likewise runs host tools (`mktemp`, `sed`) before it
  sets `LD_LIBRARY_PATH`, because the bundled libraries are older than
  the host's.

## Tested

CI starts every build on Ubuntu 22.04 (glibc 2.35, harfbuzz 2.7) under
Xvfb (`smoke-test.sh`, run as root in an `ubuntu:22.04` container) and
fails if mMassX exits or prints a traceback within 20 seconds. The same
test passes locally on Ubuntu 24.04. Ubuntu 20.04 and other distributions
with glibc older than 2.35 are not supported.

Under X11 (Xvfb) on Ubuntu 26.04: starts with an empty home folder, sets
up `~/.mmass` with the default libraries, and opens an mzML file given on
the command line. An earlier build of the same recipe was used on Ubuntu
26.04 under Wayland. Not yet tried on other distributions or with input
methods (ibus, fcitx). x86_64 only; `libstdc++` comes from the host, so a
distribution from about 2022 or newer is needed.
