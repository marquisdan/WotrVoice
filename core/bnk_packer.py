"""
Repacks modified .wem files back into a Wwise .bnk soundbank using soundbank.py.

soundbank.py must be placed in the tools/ directory. It is invoked as:
  python tools/soundbank.py <original.bnk> <file1.wem> <file2.wem> ...
and is run from a dedicated temp working directory so that the produced
"changed.bnk" lands in a predictable location without polluting the project root.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from core.paths import get_base_dir

_TOOLS_DIR = get_base_dir() / "tools"


class PackingError(Exception):
    """Raised when soundbank.py fails or produces no output."""


def get_soundbank_script_path() -> Path:
    """
    Return the path to the bundled soundbank.py script.

    Raises:
        FileNotFoundError: If soundbank.py is not found in tools/.
    """
    script = _TOOLS_DIR / "soundbank.py"
    if not script.is_file():
        raise FileNotFoundError(
            f"soundbank.py not found. Place it in: {_TOOLS_DIR}\n"
            "Source: https://github.com/t1f7/soundbank-editor"
        )
    return script


def repack_bnk(
    original_bnk: str | Path,
    wem_files: list[str | Path],
    output_path: str | Path,
) -> Path:
    """
    Replace sound data in original_bnk with the provided wem_files and write
    the result to output_path.

    Runs soundbank.py in a temporary working directory so the produced
    "changed.bnk" is isolated, then moves it to output_path.

    Args:
        original_bnk: Path to the unmodified .bnk file.
        wem_files:    List of replacement .wem files. Each stem must match the
                      numeric ID of the slot it replaces inside the .bnk.
        output_path:  Destination path for the finished .bnk file.

    Returns:
        Path to the finished .bnk file (same as output_path).

    Raises:
        FileNotFoundError: If original_bnk, any wem_file, or soundbank.py
                           cannot be found.
        PackingError:      If soundbank.py exits non-zero or produces no output.
    """
    original_bnk = Path(original_bnk).resolve()
    output_path = Path(output_path)
    wem_files = [Path(w).resolve() for w in wem_files]

    if not original_bnk.is_file():
        raise FileNotFoundError(f"Original .bnk not found: {original_bnk}")
    for wem in wem_files:
        if not wem.is_file():
            raise FileNotFoundError(f"WEM file not found: {wem}")

    soundbank_script = get_soundbank_script_path()

    with tempfile.TemporaryDirectory() as work_dir:
        work_dir_path = Path(work_dir)

        # Copy the .bnk and all .wem files into the work dir so that
        # soundbank.py can reference everything by relative path.
        bnk_copy = work_dir_path / original_bnk.name
        shutil.copy2(original_bnk, bnk_copy)

        wem_copies: list[Path] = []
        for wem in wem_files:
            dest = work_dir_path / wem.name
            shutil.copy2(wem, dest)
            wem_copies.append(dest)

        cmd = (
            [sys.executable, str(soundbank_script), str(bnk_copy)]
            + [str(w) for w in wem_copies]
        )

        result = subprocess.run(
            cmd,
            cwd=str(work_dir_path),
            capture_output=True,
            text=True,
            input="replace\nexit\n",  # soundbank.py prompts twice: action then exit
        )

        if result.returncode != 0:
            raise PackingError(
                f"soundbank.py exited with code {result.returncode}.\n"
                f"stdout: {result.stdout.strip()}\n"
                f"stderr: {result.stderr.strip()}"
            )

        changed_bnk = work_dir_path / "changed.bnk"
        if not changed_bnk.is_file():
            raise PackingError(
                "soundbank.py ran successfully but did not produce 'changed.bnk'.\n"
                f"stdout: {result.stdout.strip()}"
            )

        output_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(changed_bnk), str(output_path))

    return output_path

