# -*- mode: python ; coding: utf-8 -*-
#
# PyInstaller spec for PYRUN.
#
# Build:
#   poetry run pyinstaller pyrun.spec --clean
#
# Output lands in dist/PYRUN.exe (onefile) or dist/PYRUN/ (onedir).
# Toggle ONE_FILE below to switch modes.
#
# Note on user scripts:
#   PYRUN loads arbitrary .py files at runtime via importlib. Only packages
#   that PyInstaller can detect statically will be bundled. If a user script
#   imports something not listed in hiddenimports below, it will fail inside
#   the packaged exe. Add any commonly needed packages there.

ONE_FILE = True  # False = faster startup, True = single portable .exe

a = Analysis(
    ["app.py"],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[
        # pandas is listed as a project dependency — include it so user
        # scripts can import it. Remove if you don't need it (saves ~40 MB).
        "pandas",
        "pandas._libs.tslibs.np_datetime",
        "pandas._libs.tslibs.nattype",
        "pandas._libs.tslibs.timedeltas",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Keep the bundle lean — strip test/notebook infrastructure.
        "pytest",
        "IPython",
        "jupyter",
        "matplotlib",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

if ONE_FILE:
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        name="PYRUN",
        debug=False,
        strip=False,
        upx=True,
        upx_exclude=[],
        runtime_tmpdir=None,
        console=False,      # no terminal window
        icon=None,          # replace with "assets/icon.ico" when you have one
    )
else:
    # onedir: faster cold start, easier to inspect
    exe = EXE(
        pyz,
        a.scripts,
        [],
        name="PYRUN",
        debug=False,
        strip=False,
        upx=True,
        upx_exclude=[],
        console=False,
        icon=None,
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=True,
        upx_exclude=[],
        name="PYRUN",
    )
