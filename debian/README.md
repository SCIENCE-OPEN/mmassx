# mMassX packages for Debian and Ubuntu

`.deb` packages that install mMassX with apt, which also brings in what it
needs (Python, wxPython and numpy from the distribution). Download the file
for your system and install it:

    sudo apt install ./mmassx_*_debian13_amd64.deb

| File name contains | For |
|---|---|
| `debian13` | Debian 13 (trixie) |
| `ubuntu24.04` | Ubuntu 24.04 LTS |
| `ubuntu26.04` | Ubuntu 26.04 LTS |

Then start mMassX from the applications menu, or run `mmassx`.
`sudo apt remove mmassx` removes it; your settings in `~/.mmass` stay.

The packages start with an empty compound library. The one in `configs/` is
data from the Human Metabolome Database (HMDB), whose license (CC BY-NC 4.0)
does not fit Debian's main archive. Import a library with
`Libraries > Compounds...`; how the HMDB and KEGG ones are made is in
[docs/compound-datasets.md](../docs/compound-datasets.md).

## Building

    debian/build.sh                  # Debian 13; needs docker
    debian/build.sh ubuntu:24.04     # or another image

The package lands in `dist/`. GitHub Actions builds all three on every push to
master and every pull request (as workflow artifacts) and attaches them to
each published release (`.github/workflows/build-deb.yml`).

## How it works

- `build-in-container.sh` copies the source, reads the version from
  `gui/config.py`, writes a changelog entry for the distribution and runs
  `dpkg-buildpackage`. That compiles the C extension and runs the tests. For a
  new release nothing in this folder needs to be changed.
- `install-test.sh` installs the result on a clean system, starts mMassX on a
  virtual screen, and removes it again.
- mMassX goes into its own folder, `/usr/lib/mmassx`. A normal Python
  installation would add packages called `gui` and `mspy` for every program on
  the system, and `gui` is too general a name for that.

To add a distribution, add its image to both `image` lists in the workflow and
a row to the table above.

## Towards Debian itself

The same files are meant for an upload to Debian, as the successor of the
`mmass` package that Debian carried until 2019. The intent to package is
[bug 1147163](https://bugs.debian.org/1147163).
