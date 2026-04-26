"""
Save and load in-progress assignment sessions as JSON project files.

Schema (v1):
{
    "version": 1,
    "bnk": "<absolute path to .bnk>",
    "assignments": {
        "<file_id>": "<absolute path to .mp3> | null",
        ...
    }
}
"""

from __future__ import annotations

import json
from pathlib import Path


class ProjectError(Exception):
    pass


def save_project(
    project_path: str | Path,
    bnk_path: Path | None,
    assignments: dict[str, Path | None],
) -> None:
    """Write current assignments to a .wotrvoice JSON file."""
    data = {
        "version": 1,
        "bnk": str(bnk_path) if bnk_path else None,
        "assignments": {
            fid: str(mp3) if mp3 else None
            for fid, mp3 in assignments.items()
        },
    }
    project_path = Path(project_path)
    project_path.parent.mkdir(parents=True, exist_ok=True)
    project_path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def load_project(project_path: str | Path) -> tuple[Path | None, dict[str, Path | None]]:
    """
    Load a .wotrvoice project file.

    Returns:
        (bnk_path, assignments) where bnk_path may be None if not recorded,
        and assignments maps file_id -> Path | None.

    Raises:
        ProjectError on invalid or unreadable files.
    """
    project_path = Path(project_path)
    try:
        data = json.loads(project_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ProjectError(f"Could not read project file: {exc}") from exc

    if not isinstance(data, dict) or data.get("version") != 1:
        raise ProjectError("Unrecognised project file format.")

    bnk_raw = data.get("bnk")
    bnk_path = Path(bnk_raw) if bnk_raw else None

    raw_assignments = data.get("assignments", {})
    if not isinstance(raw_assignments, dict):
        raise ProjectError("Project file has invalid assignments section.")

    assignments: dict[str, Path | None] = {
        fid: Path(val) if val else None
        for fid, val in raw_assignments.items()
    }

    return bnk_path, assignments
