"""
Minimal audio player widget for previewing OGG and MP3 files inside the app.
Uses Qt Multimedia (QMediaPlayer) as the primary backend.
"""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QUrl
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
from PyQt6.QtWidgets import QHBoxLayout, QPushButton, QSizePolicy, QWidget


class AudioPlayer(QWidget):
    """Compact play/stop widget. Embed inside table cells or the build panel."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._player = QMediaPlayer(self)
        self._audio_output = QAudioOutput(self)
        self._player.setAudioOutput(self._audio_output)
        self._audio_output.setVolume(0.8)
        self._current_path: Path | None = None
        self._player.playbackStateChanged.connect(self._on_playback_state_changed)
        self._build_ui()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def play(self, file_path: str | Path) -> None:
        """Load and play the given audio file, stopping any current playback."""
        self._current_path = Path(file_path)
        self._player.setSource(QUrl.fromLocalFile(str(self._current_path)))
        self._player.play()

    def stop(self) -> None:
        """Stop any current playback."""
        self._player.stop()

    @property
    def is_playing(self) -> bool:
        return self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._btn = QPushButton("▶ Play")
        self._btn.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        self._btn.clicked.connect(self._on_play_stop_clicked)
        layout.addWidget(self._btn)

    def _on_play_stop_clicked(self) -> None:
        if self.is_playing:
            self.stop()
        elif self._current_path and self._current_path.is_file():
            self._player.play()

    def _on_playback_state_changed(self, state: QMediaPlayer.PlaybackState) -> None:
        if state == QMediaPlayer.PlaybackState.PlayingState:
            self._btn.setText("■ Stop")
        else:
            self._btn.setText("▶ Play")

