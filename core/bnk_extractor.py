"""
Extracts .wem audio files from a Wwise .bnk soundbank using bnkextr.exe.

bnkextr.exe must be placed in the tools/ directory at the project root.
When invoked with a .bnk path as its sole argument, bnkextr creates a folder
named after the .bnk file (without extension) in the same directory as the .bnk,
containing all extracted .wem files.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from core.paths import get_base_dir

_TOOLS_DIR = get_base_dir() / "tools"


class ExtractionError(Exception):
    """Raised when bnkextr.exe fails or produces no output."""


def get_bnkextr_path() -> Path:
    """
    Return the path to the bundled bnkextr.exe.

    Raises:
        FileNotFoundError: If bnkextr.exe is not found in tools/.
    """
    exe = _TOOLS_DIR / "bnkextr.exe"
    if not exe.is_file():
        raise FileNotFoundError(
            f"bnkextr.exe not found. Place it in: {_TOOLS_DIR}"
        )
    return exe


def extract_wem_files(bnk_path: str | Path, output_dir: str | Path | None = None) -> Path:
    """
    Run bnkextr.exe on bnk_path and return the folder containing extracted .wem files.

    bnkextr places the output folder next to the .bnk file, named after the
    .bnk stem (e.g. PC_Male_Aggressive_GVR_ENG/).  If output_dir is supplied,
    the folder is moved there afterwards.

    Args:
        bnk_path:   Path to the .bnk soundbank file.
        output_dir: Optional directory to move the extracted folder into.
                    If None, the folder is left next to the .bnk file.

    Returns:
        Path to the folder containing the extracted .wem files.

    Raises:
        FileNotFoundError: If bnk_path or bnkextr.exe does not exist.
        ExtractionError:   If extraction produces no .wem files or the process fails.
    """
    bnk_path = Path(bnk_path).resolve()
    if not bnk_path.is_file():
        raise FileNotFoundError(f"Soundbank not found: {bnk_path}")

    bnkextr = get_bnkextr_path()

    # bnkextr writes its output folder next to the .bnk file
    expected_output = bnk_path.parent / bnk_path.stem

    result = subprocess.run(
        [str(bnkextr), str(bnk_path)],
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        raise ExtractionError(
            f"bnkextr.exe exited with code {result.returncode}.\n"
            f"stderr: {result.stderr.strip()}"
        )

    if not expected_output.is_dir():
        raise ExtractionError(
            f"bnkextr.exe ran successfully but the expected output folder "
            f"was not created: {expected_output}"
        )

    wem_files = list(expected_output.glob("*.wem"))
    if not wem_files:
        raise ExtractionError(
            f"bnkextr.exe produced no .wem files in: {expected_output}"
        )

    # Optionally relocate the output folder
    if output_dir is not None:
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        dest = output_dir / expected_output.name
        if dest.exists():
            shutil.rmtree(dest)
        shutil.move(str(expected_output), str(dest))
        return dest

    return expected_output


def list_wem_files(wem_dir: str | Path) -> list[Path]:
    """
    Return a sorted list of all .wem files in wem_dir.

    Sorting is by numeric stem value when the stem is a pure integer
    (as WotR WEM files are), falling back to lexicographic order.

    Args:
        wem_dir: Directory produced by extract_wem_files().

    Returns:
        Sorted list of Path objects for each .wem file.
    """
    wem_dir = Path(wem_dir)

    def _key(p: Path) -> tuple[int, str]:
        try:
            return (int(p.stem), "")
        except ValueError:
            return (0, p.stem)

    return sorted(wem_dir.glob("*.wem"), key=_key)
