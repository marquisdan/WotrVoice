"""
Main application window.

Layout (top-to-bottom):
  - Toolbar row: game directory, voice profile dropdown, mapping CSV, Extract button
  - MappingTable (central, takes remaining space)
  - BuildPanel (bottom strip)
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from core.bnk_extractor import ExtractionError, extract_wem_files, list_wem_files
from core.audio_converter import ConversionError, batch_wem_to_ogg
from core.mapping_loader import (
    MappingLoadError,
    guess_mapping_for_profile,
    list_available_mappings,
    load_mapping,
)
from core.project import ProjectError, load_project, save_project
from ui.build_panel import BuildPanel
from ui.mapping_table import MappingTable

# Relative path from game root to the soundbanks folder
_SOUNDBANKS_SUBPATH = Path("Wrath_Data") / "StreamingAssets" / "Audio" / "GeneratedSoundBanks" / "Windows"
from core.paths import get_base_dir

_MAPPINGS_DIR = get_base_dir() / "mappings"


class MainWindow(QMainWindow):
    """Top-level window that wires all UI components together."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("WotR Voice Mod Builder")
        self.resize(1100, 700)

        self._game_dir: Path | None = None
        self._bnk_path: Path | None = None
        self._mapping: dict[str, str] = {}
        self._wem_dir: Path | None = None
        self._ogg_dir: Path | None = None
        # temp dir kept alive for the session
        self._temp_dir = tempfile.mkdtemp(prefix="wotr_voice_")

        self._build_ui()

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(8, 8, 8, 8)
        root_layout.setSpacing(6)

        # ── Row 1: game directory ────────────────────────────────────
        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Game Dir:"))
        self._game_dir_edit = QLineEdit()
        self._game_dir_edit.setPlaceholderText("Path to Pathfinder: WotR install folder…")
        self._game_dir_edit.setReadOnly(True)
        row1.addWidget(self._game_dir_edit, stretch=1)
        gog_btn = QPushButton("GOG Default")
        gog_btn.setToolTip(r"C:\Program Files (x86)\GOG Galaxy\Games\Pathfinder Wrath of the Righteous")
        gog_btn.clicked.connect(self._on_set_gog_default)
        row1.addWidget(gog_btn)
        browse_game_btn = QPushButton("Browse…")
        browse_game_btn.clicked.connect(self._on_browse_game_dir)
        row1.addWidget(browse_game_btn)
        root_layout.addLayout(row1)

        # ── Row 2: voice profile ─────────────────────────────────────
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Voice Profile:"))
        self._profile_combo = QComboBox()
        self._profile_combo.setMinimumWidth(320)
        self._profile_combo.currentIndexChanged.connect(self._on_profile_changed)
        row2.addWidget(self._profile_combo)
        row2.addStretch()
        root_layout.addLayout(row2)

        # ── Row 3: mapping CSV ───────────────────────────────────────
        row3 = QHBoxLayout()
        row3.addWidget(QLabel("Mapping CSV:"))
        self._mapping_edit = QLineEdit()
        self._mapping_edit.setPlaceholderText("Voice mapping CSV (auto-detected or browse)…")
        self._mapping_edit.setReadOnly(True)
        row3.addWidget(self._mapping_edit, stretch=1)
        browse_csv_btn = QPushButton("Browse…")
        browse_csv_btn.clicked.connect(self._on_browse_mapping_csv)
        row3.addWidget(browse_csv_btn)
        self._extract_btn = QPushButton("Extract")
        self._extract_btn.setEnabled(False)
        self._extract_btn.clicked.connect(self._on_extract)
        row3.addWidget(self._extract_btn)
        root_layout.addLayout(row3)

        # ── Row 4: project save/load ─────────────────────────────────
        row4 = QHBoxLayout()
        self._save_btn = QPushButton("Save Progress…")
        self._save_btn.setEnabled(False)
        self._save_btn.clicked.connect(self._on_save_project)
        row4.addWidget(self._save_btn)
        self._load_btn = QPushButton("Load Progress…")
        self._load_btn.setEnabled(False)
        self._load_btn.clicked.connect(self._on_load_project)
        row4.addWidget(self._load_btn)
        self._save_load_hint = QLabel("Extract a soundbank first to enable save / load.")
        self._save_load_hint.setStyleSheet("color: #888; font-style: italic;")
        row4.addWidget(self._save_load_hint)
        row4.addStretch()
        root_layout.addLayout(row4)

        # ── Central: mapping table ───────────────────────────────────
        self._table = MappingTable()
        root_layout.addWidget(self._table, stretch=1)

        # ── Bottom: build panel ──────────────────────────────────────
        self._build_panel = BuildPanel()
        self._build_panel.build_requested.connect(self._on_build_requested)
        self._build_panel.auto_fill_requested.connect(self._on_auto_fill_requested)
        root_layout.addWidget(self._build_panel)

    # ------------------------------------------------------------------
    # Slots
    # ------------------------------------------------------------------

    _GOG_DEFAULT_PATH = Path(r"C:\Program Files (x86)\GOG Galaxy\Games\Pathfinder Wrath of the Righteous")

    def _on_set_gog_default(self) -> None:
        game_dir = self._GOG_DEFAULT_PATH
        soundbanks_dir = game_dir / _SOUNDBANKS_SUBPATH
        if not soundbanks_dir.is_dir():
            QMessageBox.warning(
                self,
                "GOG Path Not Found",
                f"Default GOG path does not exist or soundbanks folder is missing:\n{soundbanks_dir}\n\n"
                "Use Browse… to locate your install manually.",
            )
            return
        self._game_dir = game_dir
        self._game_dir_edit.setText(str(game_dir))
        self._populate_profiles(soundbanks_dir)

    def _on_browse_game_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self, "Select Pathfinder: WotR Install Folder", ""
        )
        if not path:
            return
        game_dir = Path(path)
        soundbanks_dir = game_dir / _SOUNDBANKS_SUBPATH
        if not soundbanks_dir.is_dir():
            QMessageBox.warning(
                self,
                "Directory Not Found",
                f"Could not find the soundbanks folder:\n{soundbanks_dir}\n\n"
                "Make sure you selected the game root (the folder containing Wrath_Data/).",
            )
            return
        self._game_dir = game_dir
        self._game_dir_edit.setText(str(game_dir))
        self._populate_profiles(soundbanks_dir)

    def _populate_profiles(self, soundbanks_dir: Path) -> None:
        self._profile_combo.blockSignals(True)
        self._profile_combo.clear()
        bnk_files = sorted(soundbanks_dir.glob("PC_*.bnk"))
        for bnk in bnk_files:
            self._profile_combo.addItem(bnk.stem, userData=bnk)
        self._profile_combo.blockSignals(False)
        if self._profile_combo.count():
            self._on_profile_changed(0)
            self._extract_btn.setEnabled(True)

    def _on_profile_changed(self, index: int) -> None:
        if index < 0:
            return
        bnk_path: Path | None = self._profile_combo.itemData(index)
        if bnk_path is None:
            return
        self._bnk_path = bnk_path
        self._build_panel.set_game_bnk_target(bnk_path)

        # Try to auto-match a mapping CSV
        guess = guess_mapping_for_profile(bnk_path.stem, _MAPPINGS_DIR)
        if guess:
            self._mapping_edit.setText(str(guess))
            self._load_mapping(guess)
        else:
            self._mapping_edit.clear()
            self._mapping = {}

    def _on_browse_mapping_csv(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Voice Mapping CSV",
            str(_MAPPINGS_DIR),
            "CSV Files (*.csv);;All Files (*)",
        )
        if not path:
            return
        csv_path = Path(path)
        self._mapping_edit.setText(str(csv_path))
        self._load_mapping(csv_path)

    def _load_mapping(self, csv_path: Path) -> None:
        try:
            self._mapping = load_mapping(csv_path)
        except (FileNotFoundError, MappingLoadError) as exc:
            QMessageBox.warning(self, "Mapping Load Error", str(exc))
            self._mapping = {}

    def _on_extract(self) -> None:
        if self._bnk_path is None:
            return

        self._extract_btn.setEnabled(False)
        self._extract_btn.setText("Extracting…")
        self.repaint()

        try:
            wem_output = Path(self._temp_dir) / "wem"
            self._wem_dir = extract_wem_files(self._bnk_path, wem_output)
            wem_files = list_wem_files(self._wem_dir)

            ogg_output = Path(self._temp_dir) / "ogg"
            ogg_output.mkdir(parents=True, exist_ok=True)
            self._ogg_dir = ogg_output
            ogg_previews: dict[str, Path] = {}
            preview_error: str = ""

            try:
                produced = batch_wem_to_ogg(self._wem_dir, ogg_output)
                for ogg in produced:
                    ogg_previews[ogg.stem] = ogg
            except Exception as exc:
                preview_error = str(exc)

            self._table.populate(wem_files, self._mapping, ogg_previews)
            self._build_panel.set_wem_dir(self._wem_dir)

            self._save_btn.setEnabled(True)
            self._load_btn.setEnabled(True)
            self._save_load_hint.setVisible(False)


            if preview_error:
                QMessageBox.warning(
                    self,
                    "Preview Conversion Failed",
                    f"Could not generate audio previews:\n\n{preview_error}\n\n"
                    "Check that ww2ogg.exe, revorb.exe, and packed_codebooks_aoTuV_603.bin "
                    "are all present in the tools/ folder.",
                )
            elif not ogg_previews:
                QMessageBox.warning(
                    self,
                    "No Previews Generated",
                    f"Extracted {len(wem_files)} WEM files but ww2ogg produced no OGG output.\n\n"
                    "Check that ww2ogg.exe, revorb.exe, and packed_codebooks_aoTuV_603.bin "
                    "are all present in the tools/ folder.",
                )

        except (FileNotFoundError, ExtractionError) as exc:
            QMessageBox.critical(self, "Extraction Failed", str(exc))
        finally:
            self._extract_btn.setEnabled(True)
            self._extract_btn.setText("Extract")

    def _on_build_requested(
        self, assignments: dict[str, Path | None], output_path: Path
    ) -> None:
        """Triggered by BuildPanel when the user clicks Build Mod."""
        if self._bnk_path is None:
            return
        self._build_panel.start_build(
            original_bnk=self._bnk_path,
            assignments=assignments,
            output_path=output_path,
            temp_dir=Path(self._temp_dir) / "build",
        )

    def _on_auto_fill_requested(self, mp3_files: list[Path]) -> None:
        self._table.auto_fill_unassigned(mp3_files)

    def _on_save_project(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Progress", "", "WotR Voice Project (*.wotrvoice)"
        )
        if not path:
            return
        if not path.endswith(".wotrvoice"):
            path += ".wotrvoice"
        try:
            save_project(path, self._bnk_path, self._table.get_assignments())
        except Exception as exc:
            QMessageBox.critical(self, "Save Failed", str(exc))

    def _on_load_project(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Load Progress", "", "WotR Voice Project (*.wotrvoice)"
        )
        if not path:
            return
        try:
            bnk_path, assignments = load_project(path)
        except ProjectError as exc:
            QMessageBox.critical(self, "Load Failed", str(exc))
            return

        # Warn about missing MP3 files
        missing = [
            str(mp3) for mp3 in assignments.values()
            if mp3 is not None and not mp3.is_file()
        ]
        if missing:
            preview = "\n".join(missing[:5])
            if len(missing) > 5:
                preview += f"\n… and {len(missing) - 5} more"
            QMessageBox.warning(
                self,
                "Missing MP3 Files",
                f"The following assigned MP3s could not be found and were skipped:\n\n{preview}",
            )
            assignments = {fid: (mp3 if mp3 is None or mp3.is_file() else None)
                           for fid, mp3 in assignments.items()}

        # Apply assignments into the table
        for file_id, mp3_path in assignments.items():
            if mp3_path is not None:
                self._table._assign(file_id, mp3_path)
        self._table._mark_duplicates()

