"""
Drag-and-drop assignment table.

Columns:
  0  File ID       – numeric WEM ID (read-only)
  1  Action Name   – from mapping CSV (read-only, may be blank)
  2  Preview       – play button for the extracted OGG
  3  Assigned MP3  – drop target; shows assigned filename
  4  Duplicate     – checkmark when the same MP3 is used more than once
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QColor
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer

_SORTABLE_COLS = {0, 1, 3}  # File ID, Action Name, Assigned MP3
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QMenu,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

_COL_FILE_ID = 0
_COL_ACTION = 1
_COL_PREVIEW = 2
_COL_ASSIGNED = 3
_COL_MP3_PREVIEW = 4
_COL_DUPLICATE = 5

_PALE_YELLOW = QColor(255, 255, 200)
_PALE_GREEN = QColor(200, 240, 200)
_WHITE = QColor(255, 255, 255)
_TEXT_DARK = QColor(20, 20, 20)
_TEXT_DEFAULT = QColor(220, 220, 220)  # readable on dark themes when unassigned


class MappingTable(QTableWidget):
    """Table widget for assigning MP3 source files to WEM voice slots."""

    COLUMNS = ("File ID", "Action Name", "Original ▶", "Assigned MP3", "MP3 ▶", "Duplicate")

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(0, len(self.COLUMNS), parent)
        self._assignments: dict[str, Path | None] = {}
        self._ogg_previews: dict[str, Path] = {}
        self._sort_orders: dict[int, Qt.SortOrder] = {}
        # shared audio player for preview buttons
        self._player = QMediaPlayer(self)
        self._audio_output = QAudioOutput(self)
        self._player.setAudioOutput(self._audio_output)
        self._audio_output.setVolume(0.8)
        self._currently_playing_id: str | None = None

        self._setup_headers()
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DropOnly)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setAlternatingRowColors(True)
        self.verticalHeader().setDefaultSectionSize(28)
        self.cellClicked.connect(self._on_cell_clicked)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def populate(
        self,
        wem_files: list[Path],
        mapping: dict[str, str],
        ogg_previews: dict[str, Path],
    ) -> None:
        self._ogg_previews = ogg_previews
        self._assignments = {}
        self.setRowCount(0)

        for wem in wem_files:
            file_id = wem.stem
            action = mapping.get(file_id, "")
            self._assignments[file_id] = None
            row = self.rowCount()
            self.insertRow(row)

            self.setItem(row, _COL_FILE_ID, _ro_item(file_id))
            self.setItem(row, _COL_ACTION, _ro_item(action))

            # Preview button
            if file_id in ogg_previews:
                btn = QPushButton("▶")
                btn.setFixedWidth(32)
                btn.clicked.connect(lambda _, fid=file_id: self._on_play_preview_id(fid))
                self.setCellWidget(row, _COL_PREVIEW, btn)
            else:
                self.setItem(row, _COL_PREVIEW, _ro_item(""))

            self.setItem(row, _COL_ASSIGNED, _ro_item(""))
            self.setItem(row, _COL_MP3_PREVIEW, _ro_item(""))
            self.setItem(row, _COL_DUPLICATE, _ro_item(""))

    def get_assignments(self) -> dict[str, Path | None]:
        return dict(self._assignments)

    def auto_fill_unassigned(self, mp3_files: list[Path]) -> None:
        if not mp3_files:
            return
        unassigned_ids = [fid for fid, p in self._assignments.items() if p is None]
        for i, file_id in enumerate(unassigned_ids):
            self._assign(file_id, mp3_files[i % len(mp3_files)])
        self._mark_duplicates()

    def unassigned_count(self) -> int:
        return sum(1 for p in self._assignments.values() if p is None)

    # ------------------------------------------------------------------
    # Drag-and-drop
    # ------------------------------------------------------------------

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            urls = event.mimeData().urls()
            if any(u.toLocalFile().lower().endswith((".mp3", ".wav", ".ogg", ".flac", ".m4a", ".aac", ".wem")) for u in urls):
                event.acceptProposedAction()
                return
        event.ignore()

    def dragMoveEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:
        urls = [u for u in event.mimeData().urls()
                if u.toLocalFile().lower().endswith((".mp3", ".wav", ".ogg", ".flac", ".m4a", ".aac", ".wem"))]
        if not urls:
            event.ignore()
            return

        audio_paths = [Path(u.toLocalFile()) for u in urls]
        drop_pos = event.position().toPoint()
        row = self.rowAt(drop_pos.y())

        if row >= 0 and row < self.rowCount():
            # Drop onto a specific row — assign first file to that row
            file_id = self.item(row, _COL_FILE_ID).text()
            self._assign(file_id, audio_paths[0])
            # If multiple files dropped, fill subsequent rows
            for i, audio in enumerate(audio_paths[1:], start=1):
                next_row = row + i
                if next_row < self.rowCount():
                    fid = self.item(next_row, _COL_FILE_ID).text()
                    self._assign(fid, audio)
        else:
            # Drop on empty area — fill from first unassigned
            self.auto_fill_unassigned(audio_paths)

        self._mark_duplicates()
        event.acceptProposedAction()

    # ------------------------------------------------------------------
    # Context menu
    # ------------------------------------------------------------------

    def contextMenuEvent(self, event) -> None:
        row = self.rowAt(event.pos().y())
        menu = QMenu(self)

        assign_all_act = menu.addAction("Auto-fill all unassigned rows…")
        assign_all_act.triggered.connect(self._on_assign_all_unassigned)

        if row >= 0:
            clear_act = menu.addAction("Clear assignment")
            clear_act.triggered.connect(lambda: self._on_clear_row(row))

            file_id = self.item(row, _COL_FILE_ID).text()
            if file_id in self._ogg_previews:
                play_act = menu.addAction("Play preview")
                play_act.triggered.connect(lambda: self._on_play_preview_id(file_id))

        menu.exec(event.globalPos())

    def _on_assign_all_unassigned(self) -> None:
        from PyQt6.QtWidgets import QFileDialog
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Select audio files to auto-fill", "",
            "Audio Files (*.mp3 *.wav *.ogg *.flac *.m4a *.aac *.wem);;All Files (*)"
        )
        if paths:
            self.auto_fill_unassigned([Path(p) for p in paths])

    def _on_clear_row(self, row: int) -> None:
        file_id = self.item(row, _COL_FILE_ID).text()
        self._assign(file_id, None)
        self._mark_duplicates()

    def _on_play_preview_id(self, file_id: str) -> None:
        ogg = self._ogg_previews.get(file_id)
        if ogg is None or not ogg.is_file():
            return
        if self._currently_playing_id == file_id and self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self._player.stop()
            self._currently_playing_id = None
        else:
            self._player.setSource(QUrl.fromLocalFile(str(ogg)))
            self._player.play()
            self._currently_playing_id = file_id

    def _on_play_mp3(self, mp3_path: Path) -> None:
        if not mp3_path.is_file():
            return
        key = f"mp3:{mp3_path}"
        if self._currently_playing_id == key and self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self._player.stop()
            self._currently_playing_id = None
        else:
            self._player.setSource(QUrl.fromLocalFile(str(mp3_path)))
            self._player.play()
            self._currently_playing_id = key

    def _on_cell_clicked(self, row: int, col: int) -> None:
        if col != _COL_DUPLICATE:
            return
        if row == 0:
            return  # no row above to copy from
        above_id_item = self.item(row - 1, _COL_FILE_ID)
        if above_id_item is None:
            return
        above_file_id = above_id_item.text()
        mp3_path = self._assignments.get(above_file_id)
        if mp3_path is None:
            return
        file_id_item = self.item(row, _COL_FILE_ID)
        if file_id_item is None:
            return
        self._assign(file_id_item.text(), mp3_path)
        self._mark_duplicates()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _setup_headers(self) -> None:
        self.setHorizontalHeaderLabels(self.COLUMNS)
        hh = self.horizontalHeader()
        hh.setSectionResizeMode(_COL_FILE_ID, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(_COL_ACTION, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(_COL_PREVIEW, QHeaderView.ResizeMode.Fixed)
        self.setColumnWidth(_COL_PREVIEW, 70)
        hh.setSectionResizeMode(_COL_ASSIGNED, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(_COL_MP3_PREVIEW, QHeaderView.ResizeMode.Fixed)
        self.setColumnWidth(_COL_MP3_PREVIEW, 55)
        hh.setSectionResizeMode(_COL_DUPLICATE, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSortIndicatorShown(True)
        hh.setSectionsClickable(True)
        hh.sectionClicked.connect(self._on_header_clicked)

    def _on_header_clicked(self, col: int) -> None:
        if col not in _SORTABLE_COLS:
            return
        current = self._sort_orders.get(col, Qt.SortOrder.DescendingOrder)
        order = (
            Qt.SortOrder.AscendingOrder
            if current == Qt.SortOrder.DescendingOrder
            else Qt.SortOrder.DescendingOrder
        )
        self._sort_orders[col] = order
        self.sortItems(col, order)
        self.horizontalHeader().setSortIndicator(col, order)
        self._rebuild_preview_widgets()

    def _rebuild_preview_widgets(self) -> None:
        """Re-attach preview buttons after a sort (cell widgets are positional)."""
        for row in range(self.rowCount()):
            file_id_item = self.item(row, _COL_FILE_ID)
            if file_id_item is None:
                continue
            file_id = file_id_item.text()
            if file_id in self._ogg_previews:
                btn = QPushButton("▶")
                btn.setFixedWidth(32)
                btn.clicked.connect(lambda _, fid=file_id: self._on_play_preview_id(fid))
                self.setCellWidget(row, _COL_PREVIEW, btn)
            else:
                self.removeCellWidget(row, _COL_PREVIEW)
                self.setItem(row, _COL_PREVIEW, _ro_item(""))
            mp3_path = self._assignments.get(file_id)
            if mp3_path is not None:
                btn2 = QPushButton("▶")
                btn2.setFixedWidth(32)
                btn2.clicked.connect(lambda _, p=mp3_path: self._on_play_mp3(p))
                self.setCellWidget(row, _COL_MP3_PREVIEW, btn2)
            else:
                self.removeCellWidget(row, _COL_MP3_PREVIEW)
                self.setItem(row, _COL_MP3_PREVIEW, _ro_item(""))

    def _assign(self, file_id: str, mp3_path: Path | None) -> None:
        self._assignments[file_id] = mp3_path
        row = self._row_for_id(file_id)
        if row is None:
            return
        label = mp3_path.name if mp3_path else ""
        item = self.item(row, _COL_ASSIGNED)
        if item is None:
            item = QTableWidgetItem()
            self.setItem(row, _COL_ASSIGNED, item)
        item.setText(label)
        bg = _PALE_GREEN if mp3_path else _WHITE
        fg = _TEXT_DARK if mp3_path else _TEXT_DEFAULT
        item.setBackground(bg)
        item.setForeground(fg)
        for col in range(self.columnCount()):
            it = self.item(row, col)
            if it:
                it.setBackground(bg)
                it.setForeground(fg)
        # Update MP3 preview button
        if mp3_path is not None:
            btn = QPushButton("▶")
            btn.setFixedWidth(32)
            btn.clicked.connect(lambda _, p=mp3_path: self._on_play_mp3(p))
            self.setCellWidget(row, _COL_MP3_PREVIEW, btn)
        else:
            self.removeCellWidget(row, _COL_MP3_PREVIEW)
            self.setItem(row, _COL_MP3_PREVIEW, _ro_item(""))

    def _mark_duplicates(self) -> None:
        counts = Counter(str(p) for p in self._assignments.values() if p is not None)
        for file_id, mp3_path in self._assignments.items():
            row = self._row_for_id(file_id)
            if row is None:
                continue
            dup_item = self.item(row, _COL_DUPLICATE)
            if dup_item is None:
                dup_item = QTableWidgetItem()
                self.setItem(row, _COL_DUPLICATE, dup_item)
            is_dup = mp3_path is not None and counts[str(mp3_path)] > 1
            dup_item.setText("✓" if is_dup else "")
            if is_dup:
                for col in range(self.columnCount()):
                    it = self.item(row, col)
                    if it:
                        it.setBackground(_PALE_YELLOW)
                        it.setForeground(_TEXT_DARK)

    def _row_for_id(self, file_id: str) -> int | None:
        for row in range(self.rowCount()):
            it = self.item(row, _COL_FILE_ID)
            if it and it.text() == file_id:
                return row
        return None


def _ro_item(text: str) -> QTableWidgetItem:
    item = QTableWidgetItem(text)
    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
    return item

