"""
Runtime path resolution for WotR Voice Mod Builder.

When running as a PyInstaller bundle (sys.frozen == True), all resources that
were bundled land under sys._MEIPASS.  In development they sit at the project
root (two levels above this file).
"""

from __future__ import annotations

import sys
from pathlib import Path


def get_base_dir() -> Path:
    """Return the directory that contains the ``tools/`` and ``mappings/`` folders."""
    if getattr(sys, "frozen", False):
        # Running inside a PyInstaller bundle – _MEIPASS is the extraction root.
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    # Running from source – project root is two levels up from this file.
    return Path(__file__).resolve().parent.parent
