from __future__ import annotations

import logging
import shutil
import traceback
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, QThread, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..services.codex_status_service import CodexStatus, detect_status
from ..services.image_generation_service import GenerationResult, generate_image
from ..services.prompt_optimizer import PromptOptimizationResult, optimize_prompt
from ..utils.logging_utils import configure_logging
from ..utils.paths import ensure_runtime_dirs, make_default_output_path
from .image_preview_dialog import ImagePreviewDialog


APP_QSS = """
QMainWindow, QWidget {
    background: #f5f4f0;
    color: #141414;
    font-family: "Microsoft YaHei UI", "PingFang SC", "Segoe UI";
    font-size: 13px;
}
QFrame#Shell {
    background: #f5f4f0;
}
QFrame#TopBar, QFrame#Panel, QFrame#PanelDark {
    background: #fbfbf8;
    border: 1px solid #e8e5de;
    border-radius: 20px;
}
QFrame#PanelDark {
    background: #f7f6f2;
}
QLabel#BrandOverline {
    color: #6b7280;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1px;
}
QLabel#BrandTitle {
    color: #101010;
    font-family: "Georgia", "Times New Roman", serif;
    font-size: 24px;
    font-weight: 700;
}
QLabel#BrandSub {
    color: #6b7280;
    font-size: 13px;
}
QLabel#SectionTitle {
    color: #141414;
    font-size: 17px;
    font-weight: 700;
}
QLabel#SectionDesc {
    color: #6b7280;
    font-size: 13px;
}
QLabel#MetaLabel {
    color: #818181;
    font-size: 11px;
    font-weight: 700;
}
QLabel#MetaValue {
    color: #111111;
    font-size: 14px;
    font-weight: 700;
}
QLabel#StatusReady, QLabel#StatusWarn, QLabel#StatusError, QLabel#StatusIdle {
    padding: 7px 14px;
    border-radius: 13px;
    font-size: 12px;
    font-weight: 700;
}
QLabel#StatusReady {
    background: #e8f7ec;
    color: #17603a;
    border: 1px solid #ccebd6;
}
QLabel#StatusWarn {
    background: #fbf1da;
    color: #8b5a13;
    border: 1px solid #f2deaf;
}
QLabel#StatusError {
    background: #fde8e8;
    color: #9b1c1c;
    border: 1px solid #f6c9c9;
}
QLabel#StatusIdle {
    background: #f0efea;
    color: #5f5b53;
    border: 1px solid #e0ddd6;
}
QTextEdit {
    background: #ffffff;
    border: 1px solid #ddd9d0;
    border-radius: 16px;
    padding: 12px 14px;
    selection-background-color: #111111;
    selection-color: #ffffff;
}
QTextEdit:focus {
    border: 1px solid #111111;
}
QPlainTextEdit {
    background: #ffffff;
    border: 1px solid #ddd9d0;
    border-radius: 16px;
    padding: 12px 14px;
    selection-background-color: #111111;
    selection-color: #ffffff;
}
QPlainTextEdit:focus {
    border: 1px solid #111111;
}
QPushButton {
    background: #ffffff;
    color: #171717;
    border: 1px solid #d8d4cc;
    border-radius: 15px;
    padding: 10px 16px;
    font-weight: 700;
}
QPushButton:hover {
    background: #f7f7f4;
}
QPushButton:pressed {
    background: #f1f0ec;
}
QPushButton:disabled {
    color: #9b978f;
    background: #f4f3ef;
    border-color: #e2ddd4;
}
QPushButton#PrimaryButton {
    background: #121212;
    color: #ffffff;
    border: 1px solid #121212;
}
QPushButton#PrimaryButton:hover {
    background: #262626;
}
QPushButton#AccentButton {
    background: #ece9e1;
    color: #171717;
    border: 1px solid #d8d4cc;
}
QLabel#PreviewPanel {
    background: #f8f7f3;
    border: 1px dashed #d7d2c9;
    border-radius: 20px;
    color: #7a746c;
    padding: 20px;
}
QLabel#PathValue {
    color: #5f5b53;
}
"""


class ClickableLabel(QLabel):
    clicked = Signal()

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class WorkerSignals(QObject):
    finished = Signal(object)
    error = Signal(str)
    progress = Signal(str)


class WorkerThread(QThread):
    def __init__(self, fn, *args, **kwargs) -> None:
        super().__init__()
        self._fn = fn
        self._args = args
        self._kwargs = kwargs
        self.signals = WorkerSignals()

    def run(self) -> None:
        try:
            result = self._fn(*self._args, progress=self.signals.progress.emit, **self._kwargs)
        except TypeError:
            try:
                result = self._fn(*self._args, **self._kwargs)
            except Exception:
                self.signals.error.emit(traceback.format_exc())
            else:
                self.signals.finished.emit(result)
            return
        except Exception:
            self.signals.error.emit(traceback.format_exc())
            return
        self.signals.finished.emit(result)


@dataclass(slots=True)
class GenerationPayload:
    optimization: PromptOptimizationResult
    generation: GenerationResult


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        ensure_runtime_dirs()
        configure_logging()
        self.setWindowTitle("Codex 出图")
        self.resize(1420, 900)
        self.setMinimumSize(1180, 760)
        self.setStyleSheet(APP_QSS)

        self.current_image_path: Path | None = None
        self.current_optimization: PromptOptimizationResult | None = None
        self._active_thread: WorkerThread | None = None

        self._build_ui()
        self._bind_events()
        QTimer.singleShot(0, self.refresh_status)

    def _build_ui(self) -> None:
        root = QFrame()
        root.setObjectName("Shell")
        outer = QVBoxLayout(root)
        outer.setContentsMargins(16, 16, 16, 16)
        outer.setSpacing(14)

        outer.addWidget(self._build_top_bar())
        outer.addWidget(self._build_status_bar())

        work = QHBoxLayout()
        work.setSpacing(14)
        work.addWidget(self._build_left_column(), 5)
        work.addWidget(self._build_right_column(), 7)
        outer.addLayout(work, 1)

        self.setCentralWidget(root)

    def _build_top_bar(self) -> QWidget:
        card = self._card("TopBar")
        layout = QHBoxLayout(card)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(16)

        left = QVBoxLayout()
        left.setSpacing(2)
        overline = QLabel("COMMERCIAL IMAGE TOOL")
        overline.setObjectName("BrandOverline")
        title = QLabel("Codex 出图")
        title.setObjectName("BrandTitle")
        subtitle = QLabel("一屏完成输入、优化、生成与预览")
        subtitle.setObjectName("BrandSub")
        left.addWidget(overline)
        left.addWidget(title)
        left.addWidget(subtitle)

        right = QHBoxLayout()
        right.setSpacing(10)
        right.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        self.codex_status_pill = QLabel("正在检查")
        self.codex_status_pill.setObjectName("StatusIdle")
        self.codex_status_pill.setAlignment(Qt.AlignCenter)
        self.codex_status_pill.setMinimumWidth(240)

        self.job_status_pill = QLabel("空闲")
        self.job_status_pill.setObjectName("StatusIdle")
        self.job_status_pill.setAlignment(Qt.AlignCenter)
        self.job_status_pill.setMinimumWidth(92)

        self.refresh_button = QPushButton("重新检测")
        self.refresh_button.setObjectName("PrimaryButton")
        self.refresh_button.setMinimumWidth(118)

        right.addWidget(self.codex_status_pill)
        right.addWidget(self.job_status_pill)
        right.addWidget(self.refresh_button)

        layout.addLayout(left, 1)
        layout.addLayout(right)
        return card

    def _build_status_bar(self) -> QWidget:
        card = self._card("PanelDark")
        layout = QGridLayout(card)
        layout.setContentsMargins(18, 12, 18, 12)
        layout.setHorizontalSpacing(20)
        layout.setVerticalSpacing(6)

        self.connect_value = self._meta_pair("当前连接", "未检测")
        self.auth_value = self._meta_pair("登录痕迹", "未检测")
        self.path_value = self._meta_pair("命令路径", "未识别")
        self.assets_value = self._meta_pair("本地资源", "未检测")
        self.codex_status_detail = QLabel("这里会显示更详细的 Codex 检测结果。")
        self.codex_status_detail.setObjectName("SectionDesc")
        self.codex_status_detail.setWordWrap(True)

        layout.addWidget(self.connect_value["wrap"], 0, 0, 1, 1)
        layout.addWidget(self.auth_value["wrap"], 0, 1, 1, 1)
        layout.addWidget(self.path_value["wrap"], 0, 2, 1, 2)
        layout.addWidget(self.assets_value["wrap"], 0, 4, 1, 1)
        layout.addWidget(self.codex_status_detail, 1, 0, 1, 5)
        return card

    def _build_left_column(self) -> QWidget:
        column = QWidget()
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(self._build_input_card())
        layout.addWidget(self._build_optimization_card())
        layout.addWidget(self._build_log_card(), 1)
        return column

    def _build_right_column(self) -> QWidget:
        column = QWidget()
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(self._build_result_card(), 1)
        return column

    def _build_input_card(self) -> QWidget:
        card = self._card("Panel")
        card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        title = QLabel("输入需求")
        title.setObjectName("SectionTitle")
        desc = QLabel("在这个输入框里直接写你想要的画面。按钮固定在外部，不会挡住内容。")
        desc.setObjectName("SectionDesc")
        desc.setWordWrap(True)

        self.raw_prompt_edit = QTextEdit()
        self.raw_prompt_edit.setFixedHeight(120)
        self.raw_prompt_edit.setPlaceholderText(
            "例如：一只穿宇航服的柴犬站在月球边缘，背后是地球升起，电影海报感，冷暖对比，超清细节。"
        )

        actions = QHBoxLayout()
        actions.setSpacing(10)
        self.optimize_button = QPushButton("优化提示词")
        self.optimize_button.setObjectName("AccentButton")
        self.generate_button = QPushButton("优化后生成")
        self.generate_button.setObjectName("PrimaryButton")
        self.generate_raw_button = QPushButton("直接生成")

        actions.addWidget(self.optimize_button)
        actions.addWidget(self.generate_button)
        actions.addWidget(self.generate_raw_button)
        actions.addStretch(1)

        layout.addWidget(title)
        layout.addWidget(desc)
        layout.addWidget(self.raw_prompt_edit)
        layout.addLayout(actions)
        card.setFixedHeight(250)
        return card

    def _build_optimization_card(self) -> QWidget:
        card = self._card("Panel")
        card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        title = QLabel("优化提示词")
        title.setObjectName("SectionTitle")
        desc = QLabel("左侧中文，右侧英文。你可以手动改完，再点生成。")
        desc.setObjectName("SectionDesc")
        desc.setWordWrap(True)

        row = QHBoxLayout()
        row.setSpacing(12)

        left = QVBoxLayout()
        left_label = QLabel("中文")
        left_label.setObjectName("MetaLabel")
        self.optimized_zh_edit = QTextEdit()
        self.optimized_zh_edit.setFixedHeight(118)
        left.addWidget(left_label)
        left.addWidget(self.optimized_zh_edit)

        right = QVBoxLayout()
        right_label = QLabel("English")
        right_label.setObjectName("MetaLabel")
        self.optimized_en_edit = QTextEdit()
        self.optimized_en_edit.setFixedHeight(118)
        right.addWidget(right_label)
        right.addWidget(self.optimized_en_edit)

        row.addLayout(left, 1)
        row.addLayout(right, 1)

        layout.addWidget(title)
        layout.addWidget(desc)
        layout.addLayout(row)
        card.setFixedHeight(235)
        return card

    def _build_result_card(self) -> QWidget:
        card = self._card("Panel")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        title = QLabel("生成结果")
        title.setObjectName("SectionTitle")
        desc = QLabel("生成成功后缩略图会显示在这里。点击图片即可放大。")
        desc.setObjectName("SectionDesc")
        desc.setWordWrap(True)

        self.image_label = ClickableLabel("缩略图会显示在这里")
        self.image_label.setObjectName("PreviewPanel")
        self.image_label.setAlignment(Qt.AlignCenter)
        self.image_label.setMinimumHeight(460)
        self.image_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        bottom = QHBoxLayout()
        bottom.setSpacing(12)

        path_box = QVBoxLayout()
        path_label = QLabel("图片路径")
        path_label.setObjectName("MetaLabel")
        self.image_path_label = QLabel("暂无")
        self.image_path_label.setObjectName("PathValue")
        self.image_path_label.setWordWrap(True)
        path_box.addWidget(path_label)
        path_box.addWidget(self.image_path_label)

        action_box = QHBoxLayout()
        action_box.setSpacing(10)
        self.preview_button = QPushButton("放大预览")
        self.preview_button.setObjectName("PrimaryButton")
        self.open_folder_button = QPushButton("打开文件夹")
        self.save_as_button = QPushButton("另存为")
        action_box.addWidget(self.preview_button)
        action_box.addWidget(self.open_folder_button)
        action_box.addWidget(self.save_as_button)

        bottom.addLayout(path_box, 1)
        bottom.addLayout(action_box)

        layout.addWidget(title)
        layout.addWidget(desc)
        layout.addWidget(self.image_label, 1)
        layout.addLayout(bottom)
        return card

    def _build_log_card(self) -> QWidget:
        card = self._card("Panel")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(10)

        title = QLabel("运行信息")
        title.setObjectName("SectionTitle")
        self.log_edit = QPlainTextEdit()
        self.log_edit.setReadOnly(True)
        self.log_edit.setMinimumHeight(88)
        self.log_edit.setMaximumBlockCount(6)

        layout.addWidget(title)
        layout.addWidget(self.log_edit, 1)
        return card

    def _meta_pair(self, label_text: str, value_text: str) -> dict[str, QWidget]:
        wrap = QWidget()
        layout = QVBoxLayout(wrap)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        label = QLabel(label_text)
        label.setObjectName("MetaLabel")
        value = QLabel(value_text)
        value.setObjectName("MetaValue")
        value.setWordWrap(True)
        layout.addWidget(label)
        layout.addWidget(value)
        return {"wrap": wrap, "value": value}

    def _card(self, object_name: str) -> QFrame:
        card = QFrame()
        card.setObjectName(object_name)
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(22)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(30, 30, 30, 18))
        card.setGraphicsEffect(shadow)
        return card

    def _bind_events(self) -> None:
        self.refresh_button.clicked.connect(self.refresh_status)
        self.optimize_button.clicked.connect(self.optimize_prompt_only)
        self.generate_button.clicked.connect(self.generate_with_optimized_prompt)
        self.generate_raw_button.clicked.connect(self.generate_with_raw_prompt)
        self.preview_button.clicked.connect(self.open_preview)
        self.open_folder_button.clicked.connect(self.open_output_folder)
        self.save_as_button.clicked.connect(self.save_as)
        self.image_label.clicked.connect(self.open_preview)

    def log(self, message: str) -> None:
        self.log_edit.appendPlainText(message)
        logging.info(message)

    def _set_job_pill(self, text: str, tone: str = "idle") -> None:
        self.job_status_pill.setText(text)
        self.job_status_pill.setObjectName(
            {"ready": "StatusReady", "warn": "StatusWarn", "error": "StatusError"}.get(
                tone, "StatusIdle"
            )
        )
        self._refresh_styles()

    def refresh_status(self) -> None:
        if self._active_thread:
            return
        self._set_job_pill("检测中", "warn")
        self.log("正在检查 Codex 状态...")
        self._run_worker(
            detect_status,
            on_success=self._on_status_ready,
            on_error=self._on_worker_error,
        )

    def optimize_prompt_only(self) -> None:
        raw_text = self.raw_prompt_edit.toPlainText().strip()
        if not raw_text:
            QMessageBox.warning(self, "提示", "请先输入你的出图需求。")
            return
        try:
            optimization = optimize_prompt(raw_text)
        except ValueError as exc:
            QMessageBox.warning(self, "提示", str(exc))
            return
        self.current_optimization = optimization
        self.optimized_zh_edit.setPlainText(optimization.optimized_prompt_zh)
        self.optimized_en_edit.setPlainText(optimization.optimized_prompt_en)
        self.log("提示词优化完成。")

    def generate_with_optimized_prompt(self) -> None:
        raw_text = self.raw_prompt_edit.toPlainText().strip()
        if not raw_text:
            QMessageBox.warning(self, "提示", "请先输入你的出图需求。")
            return
        self._start_generation(use_optimized=True)

    def generate_with_raw_prompt(self) -> None:
        raw_text = self.raw_prompt_edit.toPlainText().strip()
        if not raw_text:
            QMessageBox.warning(self, "提示", "请先输入你的出图需求。")
            return
        self._start_generation(use_optimized=False)

    def _start_generation(self, use_optimized: bool) -> None:
        if self._active_thread:
            QMessageBox.information(self, "提示", "当前已有任务在运行，请稍候。")
            return

        raw_text = self.raw_prompt_edit.toPlainText().strip()
        optimization = self.current_optimization or optimize_prompt(raw_text)
        self.current_optimization = optimization
        self.optimized_zh_edit.setPlainText(optimization.optimized_prompt_zh)
        self.optimized_en_edit.setPlainText(optimization.optimized_prompt_en)

        prompt_to_use = self.optimized_en_edit.toPlainText().strip() if use_optimized else raw_text
        if not prompt_to_use:
            QMessageBox.warning(self, "提示", "没有可用于生成的提示词。")
            return

        output_path = make_default_output_path()
        self._set_job_pill("生成中", "warn")
        self.log("开始生成图片...")

        def task(progress=None):
            generation = generate_image(prompt_to_use, out_path=output_path, progress=progress)
            return GenerationPayload(optimization=optimization, generation=generation)

        self._run_worker(
            task,
            on_success=self._on_generation_finished,
            on_error=self._on_worker_error,
        )

    def _run_worker(self, fn, on_success, on_error) -> None:
        self._set_buttons_enabled(False)
        self._active_thread = WorkerThread(fn)
        self._active_thread.signals.progress.connect(self.log)
        self._active_thread.signals.finished.connect(on_success)
        self._active_thread.signals.finished.connect(self._cleanup_thread)
        self._active_thread.signals.error.connect(on_error)
        self._active_thread.signals.error.connect(self._cleanup_thread)
        self._active_thread.start()

    def _cleanup_thread(self, *_args) -> None:
        if self._active_thread:
            self._active_thread.wait(500)
        self._active_thread = None
        self._set_buttons_enabled(True)

    def _set_buttons_enabled(self, enabled: bool) -> None:
        self.refresh_button.setEnabled(enabled)
        self.optimize_button.setEnabled(enabled)
        self.generate_button.setEnabled(enabled)
        self.generate_raw_button.setEnabled(enabled)

    def _on_status_ready(self, status: CodexStatus) -> None:
        self.connect_value["value"].setText(status.summary)
        self.auth_value["value"].setText("已检测到" if status.auth_exists else "未检测到")
        self.path_value["value"].setText(status.codex_command or "未识别")

        resource_bits = []
        if status.sessions_exists:
            resource_bits.append("sessions")
        if status.generated_images_exists:
            resource_bits.append("generated_images")
        self.assets_value["value"].setText(" / ".join(resource_bits) if resource_bits else "无")

        self.codex_status_detail.setText(status.detail)
        self.log(f"Codex 状态：{status.summary}")

        tone = "ready" if status.state == "ready" else "warn" if status.state in {"blocked", "warning", "timeout"} else "error"
        self.codex_status_pill.setText(status.summary)
        self.codex_status_pill.setObjectName(
            {"ready": "StatusReady", "warn": "StatusWarn", "error": "StatusError"}.get(
                tone, "StatusIdle"
            )
        )
        self._set_job_pill("空闲", "idle")
        self._refresh_styles()

    def _on_generation_finished(self, payload: GenerationPayload) -> None:
        result = payload.generation
        self.current_image_path = result.output_path
        self.image_path_label.setText(str(result.output_path))
        self._render_thumbnail(result.output_path)
        self._set_job_pill("完成", "ready")
        self.log(f"图片已生成：{result.output_path}")

    def _on_worker_error(self, error_text: str) -> None:
        self._set_job_pill("失败", "error")
        self.log(error_text)
        QMessageBox.critical(self, "执行失败", error_text)

    def _render_thumbnail(self, image_path: Path) -> None:
        pixmap = QPixmap(str(image_path))
        if pixmap.isNull():
            self.image_label.setPixmap(QPixmap())
            self.image_label.setText("图片已生成，但缩略图加载失败。")
            return
        scaled = pixmap.scaled(920, 620, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.image_label.setText("")
        self.image_label.setPixmap(scaled)

    def open_preview(self) -> None:
        if not self.current_image_path or not self.current_image_path.exists():
            QMessageBox.information(self, "提示", "当前还没有可预览的图片。")
            return
        dialog = ImagePreviewDialog(self.current_image_path, self)
        dialog.exec()

    def open_output_folder(self) -> None:
        if self.current_image_path and self.current_image_path.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.current_image_path.parent)))
            return
        QMessageBox.information(self, "提示", "当前还没有生成图片。")

    def save_as(self) -> None:
        if not self.current_image_path or not self.current_image_path.exists():
            QMessageBox.information(self, "提示", "当前还没有可保存的图片。")
            return
        target, _ = QFileDialog.getSaveFileName(
            self,
            "另存为",
            str(self.current_image_path),
            "Images (*.png *.jpg *.jpeg *.webp)",
        )
        if not target:
            return
        shutil.copy2(self.current_image_path, target)
        self.log(f"图片已另存为：{target}")

    def _refresh_styles(self) -> None:
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def closeEvent(self, event) -> None:  # type: ignore[override]
        if self._active_thread and self._active_thread.isRunning():
            self._active_thread.quit()
            self._active_thread.wait(800)
        super().closeEvent(event)
