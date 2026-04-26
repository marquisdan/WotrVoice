"""
Bottom panel containing build controls, progress reporting, and deployment.
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from PyQt6.QtCore import QObject, QRunnable, QThreadPool, pyqtSignal, pyqtSlot
from PyQt6.QtWidgets import (
    QDoubleSpinBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.audio_converter import mp3_to_wem, ConversionError
from core.bnk_packer import PackingError, repack_bnk


class _BuildSignals(QObject):
    progress = pyqtSignal(int)         # 0-100
    log = pyqtSignal(str)
    finished = pyqtSignal(str)         # output bnk path on success
    error = pyqtSignal(str)


class _BuildWorker(QRunnable):
    """Runs the full MP3→WEM→BNK pipeline off the main thread."""

    def __init__(
        self,
        original_bnk: Path,
        assignments: dict[str, Path | None],
        output_path: Path,
        temp_dir: Path,
        lufs: float = -14.0,
    ) -> None:
        super().__init__()
        self.signals = _BuildSignals()
        self._original_bnk = original_bnk
        self._assignments = assignments
        self._output_path = output_path
        self._temp_dir = temp_dir
        self._lufs = lufs

    @pyqtSlot()
    def run(self) -> None:
        try:
            self._temp_dir.mkdir(parents=True, exist_ok=True)
            wem_out = self._temp_dir / "wem_out"
            wem_out.mkdir(exist_ok=True)

            assigned = {fid: p for fid, p in self._assignments.items() if p is not None}
            total = len(assigned)
            if total == 0:
                self.signals.error.emit("No files assigned — nothing to build.")
                return

            produced_wems: list[Path] = []
            for i, (file_id, src_path) in enumerate(assigned.items()):
                wem_dest = wem_out / f"{file_id}.wem"
                if src_path.suffix.lower() == ".wem":  # pre-encoded, copy directly
                    # Pre-encoded WEM — copy directly, no conversion needed
                    self.signals.log.emit(f"Using {src_path.name} → {file_id}.wem …")
                    import shutil
                    shutil.copy2(str(src_path), str(wem_dest))
                else:
                    self.signals.log.emit(f"Converting {src_path.name} → {file_id}.wem …")
                    mp3_to_wem(src_path, wem_dest, self._temp_dir / "conv_tmp", lufs=self._lufs)
                produced_wems.append(wem_dest)
                self.signals.progress.emit(int((i + 1) / total * 80))

            self.signals.log.emit("Repacking soundbank…")
            repack_bnk(self._original_bnk, produced_wems, self._output_path)
            self.signals.progress.emit(100)
            self.signals.log.emit(f"Done! Output: {self._output_path}")
            self.signals.finished.emit(str(self._output_path))

        except (FileNotFoundError, ConversionError, PackingError, OSError) as exc:
            self.signals.error.emit(str(exc))


class BuildPanel(QWidget):
    """Strip at the bottom of the main window that drives the build pipeline."""

    # Signals to MainWindow
    build_requested = pyqtSignal(dict, Path)          # assignments, output_path
    auto_fill_requested = pyqtSignal(list)            # list[Path]

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._output_bnk: Path | None = None
        self._game_bnk_target: Path | None = None
        self._wem_dir: Path | None = None
        self._lufs: float = -7.0
        self._build_ui()

    # ------------------------------------------------------------------
    # Public API called by MainWindow
    # ------------------------------------------------------------------

    def set_game_bnk_target(self, path: Path) -> None:
        self._game_bnk_target = path

    def set_wem_dir(self, path: Path) -> None:
        self._wem_dir = path

    def set_output_bnk(self, path: Path) -> None:
        self._output_bnk = path
        self._install_btn.setEnabled(True)

    def start_build(
        self,
        original_bnk: Path,
        assignments: dict[str, Path | None],
        output_path: Path,
        temp_dir: Path,
    ) -> None:
        self._set_busy(True)
        self._progress.setValue(0)
        worker = _BuildWorker(original_bnk, assignments, output_path, temp_dir, lufs=self._lufs_spin.value())
        worker.signals.log.connect(self.append_log)
        worker.signals.progress.connect(self._progress.setValue)
        worker.signals.finished.connect(self._on_build_finished)
        worker.signals.error.connect(self._on_build_error)
        QThreadPool.globalInstance().start(worker)

    def append_log(self, message: str) -> None:
        self._log.appendPlainText(message)
        self._log.ensureCursorVisible()

    # ------------------------------------------------------------------
    # Slots
    # ------------------------------------------------------------------

    def _on_auto_fill(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Select audio files for auto-fill", "",
            "Audio Files (*.mp3 *.wav *.ogg *.flac *.m4a *.aac *.wem);;All Files (*)"
        )
        if paths:
            self.auto_fill_requested.emit([Path(p) for p in paths])

    def _on_build(self) -> None:
        # Ask MainWindow (via signal) to trigger the build with current assignments
        # We need the table assignments — fetch via parent chain
        from ui.mapping_table import MappingTable
        table = self.parent()
        while table is not None and not isinstance(table, MappingTable):
            # Walk up to find MainWindow then access its table
            break

        # Resolve through the main window
        main_win = self.window()
        if not hasattr(main_win, "_table"):
            QMessageBox.warning(self, "Error", "Cannot access assignment table.")
            return

        assignments = main_win._table.get_assignments()
        unassigned = sum(1 for v in assignments.values() if v is None)
        if unassigned > 0:
            reply = QMessageBox.question(
                self,
                "Unassigned Slots",
                f"{unassigned} slot(s) have no MP3 assigned and will be skipped.\n"
                "Continue with the build?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        if self._game_bnk_target is None:
            QMessageBox.warning(self, "No Profile", "Please select a voice profile first.")
            return

        output_path = Path(tempfile.mkdtemp()) / self._game_bnk_target.name
        self.build_requested.emit(assignments, output_path)

    def _on_install(self) -> None:
        if self._output_bnk is None or self._game_bnk_target is None:
            return
        reply = QMessageBox.question(
            self,
            "Install to Game",
            f"This will overwrite:\n{self._game_bnk_target}\n\nContinue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        try:
            # Back up the original before overwriting
            backup = self._game_bnk_target.with_suffix(".bnk.bak")
            if self._game_bnk_target.is_file() and not backup.exists():
                shutil.copy2(str(self._game_bnk_target), str(backup))
                self.append_log(f"Backup saved: {backup}")
            shutil.copy2(str(self._output_bnk), str(self._game_bnk_target))
            self.append_log(f"Installed to: {self._game_bnk_target}")
            QMessageBox.information(self, "Installed", "Voice mod installed successfully!")
        except OSError as exc:
            QMessageBox.critical(self, "Install Failed", str(exc))

    def _on_build_finished(self, output_path_str: str) -> None:
        self._set_busy(False)
        self.set_output_bnk(Path(output_path_str))
        self.append_log("Build complete.")

    def _on_build_error(self, message: str) -> None:
        self._set_busy(False)
        self.append_log(f"ERROR: {message}")
        QMessageBox.critical(self, "Build Failed", message)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 4, 0, 0)

        # Button row
        btn_row = QHBoxLayout()
        self._autofill_btn = QPushButton("Auto-fill Unassigned…")
        self._autofill_btn.clicked.connect(self._on_auto_fill)
        btn_row.addWidget(self._autofill_btn)

        btn_row.addWidget(QLabel("Volume (LUFS):"))
        self._lufs_spin = QDoubleSpinBox()
        self._lufs_spin.setRange(-40.0, -1.0)
        self._lufs_spin.setSingleStep(1.0)
        self._lufs_spin.setDecimals(1)
        self._lufs_spin.setValue(-7.0)
        self._lufs_spin.setToolTip(
            "Target loudness for MP3→WAV normalisation.\n"
            "More negative = quieter. Game dialogue is typically around -14 LUFS."
        )
        self._lufs_spin.setFixedWidth(100)
        btn_row.addWidget(self._lufs_spin)

        self._build_btn = QPushButton("Build Mod")
        self._build_btn.setFixedHeight(30)
        self._build_btn.clicked.connect(self._on_build)
        btn_row.addWidget(self._build_btn)

        self._install_btn = QPushButton("Install to Game")
        self._install_btn.setEnabled(False)
        self._install_btn.clicked.connect(self._on_install)
        btn_row.addWidget(self._install_btn)

        btn_row.addStretch()
        outer.addLayout(btn_row)

        # Progress bar
        self._progress = QProgressBar()
        self._progress.setRange(0, 100)
        self._progress.setValue(0)
        outer.addWidget(self._progress)

        # Log output
        self._log = QPlainTextEdit()
        self._log.setReadOnly(True)
        self._log.setMaximumHeight(120)
        self._log.setPlaceholderText("Build log will appear here…")
        outer.addWidget(self._log)

    def _set_busy(self, busy: bool) -> None:
        self._build_btn.setEnabled(not busy)
        self._autofill_btn.setEnabled(not busy)
        self._install_btn.setEnabled(False if busy else self._output_bnk is not None)

