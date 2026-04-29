from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QLabel, QScrollArea, QVBoxLayout


class ImagePreviewDialog(QDialog):
    def __init__(self, image_path: Path, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(image_path.name)
        self.resize(960, 720)

        layout = QVBoxLayout(self)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)

        label = QLabel()
        label.setAlignment(Qt.AlignCenter)
        label.setStyleSheet("background: #111827; padding: 16px;")

        pixmap = QPixmap(str(image_path))
        label.setPixmap(pixmap)
        scroll.setWidget(label)
        layout.addWidget(scroll)
