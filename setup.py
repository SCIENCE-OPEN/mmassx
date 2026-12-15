# Builds mMassX.
#
# A normal build (pip install ., python -m build) compiles the mspy
# calculations C extension and installs the mmassx command; the package
# metadata is in pyproject.toml.
#
# The older platform bundles are kept: `python setup.py py2exe` on
# Windows (the release .exe is now built with PyInstaller, see
# mmassx.spec) and `python setup.py py2app` on macOS.

import sys

# make win32 distribution
if 'py2exe' in sys.argv:
    from gui.config import version, nightbuild
    if nightbuild:
        version = '%s (%s)' % (version, nightbuild)
    #from distutils.core import setup
    from setuptools import setup
    import py2exe
    
    # list additional files
    additionalFiles = [
        ("configs",[
            "configs/monomers.xml",
            "configs/compounds.xml",
            "configs/config.xml",
            "configs/enzymes.xml",
            "configs/mascot.xml",
            "configs/modifications.xml",
            "configs/presets.xml",
            "configs/references.xml",
        ]),
        ("",[
            "license.txt",
            "readme.txt",
            "User Guide.pdf",
        ]),
    ]
    
    # py2exe options
    py2exe_options = dict(
        bundle_files = 1,
        compressed = True,
        optimize = 2,
        excludes = ["Tkconstants","Tkinter","tcl"],
    )
    
    # main setup
    setup(
        name = "mMass",
        version = version,
        description = "mMass - Open Source Mass Spectrometry Tool",
        author = "Martin Strohalm",
        url = 'http://www.mmass.org/',
        license = 'GNU General Public License',
        windows = [
            {
                "script": "mmass.py",
                "icon_resources": [(1, "gui/images/msw/icon.ico")]
            }],
        data_files = additionalFiles,
        options = dict(py2exe = py2exe_options),
        zipfile = None
    )


# make OSX distribution
elif 'py2app' in sys.argv:
    from gui.config import version, nightbuild
    if nightbuild:
        version = '%s (%s)' % (version, nightbuild)
    from setuptools import setup
    import py2app
    
    # list additional files
    additionalFiles = [
                "gui/images/mac/icon_doc_msd.icns",
                "gui/images/mac/icon_doc_mzdata.icns",
                "gui/images/mac/icon_doc_mzxml.icns",
                "gui/images/mac/icon_doc_mzml.icns",
                "gui/images/mac/icon_doc_fid.icns",
                "configs",
                "User Guide.pdf"
    ]
    
    # py2app options
    py2appOptions = dict(
        iconfile = 'gui/images/mac/icon.icns',
        argv_emulation = 1,
        compressed = 1,
        optimize = 1,
        plist=dict(
            CFBundleName = "mMass",
            CFBundleDisplayName = "mMass",
            CFBundleExecutable = "mMass",
            CFBundleSignature = "mMass",
            CFBundleIdentifier = "org.mmass",
            CFBundlePackageType = "APPL",
            CFBundleShortVersionString = version,
            CFBundleVersion = version,
            CFBundleGetInfoString = "mMass - Open Source Mass Spectrometry Tool",
            CFBundleIconFile = "icon.icns",
            NSHumanReadableCopyright = "(c) 2005-2013 Martin Strohalm",
            LSHasLocalizedDisplayName = False,
            NSAppleScriptEnabled = False,
            CFBundleDocumentTypes = [
                dict(
                    CFBundleTypeExtensions = ["msd"],
                    CFBundleTypeName = "mMass Spectrum Document",
                    CFBundleTypeIconFile = "icon_doc_msd.icns",
                    CFBundleTypeOSTypes = ["TEXT"],
                    CFBundleTypeRole = "Editor",
                    NSDocumentClass = "MyDocument",
                ),
                dict(
                    CFBundleTypeExtensions = ["mzdata"],
                    CFBundleTypeName = "mzData Mass Spectrum Document",
                    CFBundleTypeIconFile = "icon_doc_mzdata.icns",
                    CFBundleTypeOSTypes = ["TEXT"],
                    CFBundleTypeRole = "Viewer",
                    NSDocumentClass = "MyDocument",
                ),
                dict(
                    CFBundleTypeExtensions = ["mzxml"],
                    CFBundleTypeName = "mzXML Mass Spectrum Document",
                    CFBundleTypeIconFile = "icon_doc_mzxml.icns",
                    CFBundleTypeOSTypes = ["TEXT"],
                    CFBundleTypeRole = "Viewer",
                    NSDocumentClass = "MyDocument",
                ),
                dict(
                    CFBundleTypeExtensions = ["mzml"],
                    CFBundleTypeName = "mzML Mass Spectrum Document",
                    CFBundleTypeIconFile = "icon_doc_mzml.icns",
                    CFBundleTypeOSTypes = ["TEXT"],
                    CFBundleTypeRole = "Viewer",
                    NSDocumentClass = "MyDocument",
                ),
                dict(
                    CFBundleTypeExtensions = ["mgf"],
                    CFBundleTypeName = "Mascot Generic Format",
                    CFBundleTypeIconFile = "icon_doc_mgf.icns",
                    CFBundleTypeOSTypes = ["TEXT"],
                    CFBundleTypeRole = "Viewer",
                    NSDocumentClass = "MyDocument",
                ),
            ],
        ),
    )
    
    # main setup
    setup(
        app = ['mmass.py'],
        setup_requires=["py2app"],
        name = "mMass",
        author = "Martin Strohalm",
        url = 'http://www.mmass.org/',
        license = 'GNU General Public License',
        options = dict(py2app = py2appOptions),
        data_files = additionalFiles,
    )


# normal build: the C extension; everything else is in pyproject.toml
else:
    import numpy
    from setuptools import setup, Extension
    
    # calculations.c includes "arrayobject.h" (needs the numpy/ subfolder)
    # and that includes "numpy/ndarrayobject.h" (needs its parent)
    numpyInclude = numpy.get_include()
    
    setup(
        ext_modules = [
            Extension(
                'mspy.calculations',
                sources = ['mspy/calculations.c'],
                include_dirs = [numpyInclude, numpyInclude + '/numpy'],
            ),
        ],
    )
