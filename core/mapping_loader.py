"""
Parses 'Player Voices Mapped' CSV files from the Nexus Mods resource.
Each CSV maps a numeric WEM file ID to its in-game action name (e.g. "Attack01").

Expected CSV columns (order-flexible):
  - FileID  / File ID  / file_id
  - ActionName / Action Name / action_name / Action
  - Notes (optional)
"""

from __future__ import annotations

import csv
from pathlib import Path


# Column name candidates, normalised to lowercase for matching
_FILE_ID_CANDIDATES = ("fileid", "file_id", "file id", "filename", "file name", "id")
_ACTION_CANDIDATES = ("actionname", "action_name", "action name", "action")


class MappingLoadError(Exception):
    """Raised when a CSV cannot be parsed as a voice mapping."""


def _find_column(header: list[str], candidates: tuple[str, ...]) -> int | None:
    """
    Return the index of the first header entry that matches any candidate
    (case-insensitive, stripped).  Returns None if nothing matches.
    """
    normalised = [h.strip().lower() for h in header]
    for candidate in candidates:
        try:
            return normalised.index(candidate)
        except ValueError:
            continue
    return None


def load_mapping(csv_path: str | Path) -> dict[str, str]:
    """
    Parse a voice-mapping CSV and return a dict mapping file ID strings to
    human-readable action names.

    Args:
        csv_path: Path to the CSV file.

    Returns:
        Dict of {"123456789": "Attack01", ...}

    Raises:
        FileNotFoundError: If csv_path does not exist.
        MappingLoadError: If required columns cannot be found.
    """
    csv_path = Path(csv_path)
    if not csv_path.exists():
        raise FileNotFoundError(f"Mapping CSV not found: {csv_path}")

    mapping: dict[str, str] = {}

    with csv_path.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.reader(fh)

        # Read header row, skip blank/comment rows at the top
        header: list[str] = []
        for row in reader:
            if any(cell.strip() for cell in row):
                header = row
                break

        if not header:
            raise MappingLoadError(f"CSV appears to be empty: {csv_path}")

        id_col = _find_column(header, _FILE_ID_CANDIDATES)
        action_col = _find_column(header, _ACTION_CANDIDATES)

        if id_col is None:
            raise MappingLoadError(
                f"Could not find a File ID column in '{csv_path.name}'. "
                f"Header was: {header}"
            )
        if action_col is None:
            raise MappingLoadError(
                f"Could not find an Action Name column in '{csv_path.name}'. "
                f"Header was: {header}"
            )

        for row in reader:
            # Skip short or blank rows
            if len(row) <= max(id_col, action_col):
                continue
            file_id = row[id_col].strip()
            action = row[action_col].strip()
            if file_id:
                mapping[file_id] = action

    return mapping


def list_available_mappings(mappings_dir: str | Path) -> list[Path]:
    """
    Return all CSV files found in mappings_dir.

    Args:
        mappings_dir: Directory to search.

    Returns:
        Sorted list of Path objects for each .csv file found.
    """
    mappings_dir = Path(mappings_dir)
    if not mappings_dir.is_dir():
        return []
    return sorted(mappings_dir.glob("*.csv"))


def guess_mapping_for_profile(profile_name: str, mappings_dir: str | Path) -> Path | None:
    """
    Try to find a CSV in mappings_dir whose filename loosely matches profile_name.
    E.g. profile_name="PC_Male_Aggressive_GVR_ENG" matches "Male_Aggressive.csv".

    Matching strategy (highest score wins):
      - Count how many underscore-separated tokens from the profile name appear
        in the CSV filename (case-insensitive).

    Returns:
        Matching Path, or None if no good match is found.
    """
    available = list_available_mappings(mappings_dir)
    if not available:
        return None

    # Tokens from the profile name, lowercased; drop generic suffixes
    _IGNORE = {"pc", "gvr", "eng", "bnk"}
    profile_tokens = {
        t.lower()
        for t in profile_name.replace(".", "_").split("_")
        if t.lower() not in _IGNORE
    }

    best_path: Path | None = None
    best_score = 0

    for csv_path in available:
        stem_tokens = set(csv_path.stem.lower().replace("-", "_").split("_"))
        score = len(profile_tokens & stem_tokens)
        if score > best_score:
            best_score = score
            best_path = csv_path

    # Require at least 2 matching tokens to avoid false positives
    return best_path if best_score >= 2 else None
