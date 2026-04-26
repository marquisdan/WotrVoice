# -*- mode: python ; coding: utf-8 -*-
#
# PyInstaller spec for WotR Voice Mod Builder
#
# Run from the project root with:
#   py -3 -m PyInstaller build.spec
#
# Output: dist\WotrVoiceModBuilder\WotrVoiceModBuilder.exe  (one-folder build)
#         dist\WotrVoiceModBuilder.exe                      (one-file build, slower start)
#
# The 'tools/' and 'mappings/' directories are bundled as data so that
# get_base_dir() -> sys._MEIPASS resolves them at runtime.

import os
from pathlib import Path

ROOT = Path(SPECPATH)

# ---------------------------------------------------------------------------
# Collect data directories
# ---------------------------------------------------------------------------

# tools/ – executables and support files (bnkextr, ffmpeg, ww2ogg, revorb,
#           soundbank.py, packed_codebooks_aoTuV_603.bin)
# mappings/ – CSV voice mapping files

datas = []

tools_dir = ROOT / "tools"
if tools_dir.exists():
    datas.append((str(tools_dir), "tools"))

mappings_dir = ROOT / "mappings"
if mappings_dir.exists():
    datas.append((str(mappings_dir), "mappings"))

# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=[
        # PyQt6 plugins that PyInstaller may miss
        "PyQt6.QtMultimedia",
        "PyQt6.QtMultimediaWidgets",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

# ---------------------------------------------------------------------------
# One-folder EXE (faster startup; recommended for distribution)
# ---------------------------------------------------------------------------

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="WotrVoiceModBuilder",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,   # no console window
    icon=None,       # replace with a .ico path to add an icon
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="WotrVoiceModBuilder",
)
