# -*- coding: utf-8 -*-
import os
import sys
import shutil
import webbrowser
from pathlib import Path

import vlc
from PyQt6.QtCore import QEvent, QRect, Qt, QTimer, QUrl
from PyQt6.QtGui import QAction, QBrush, QDesktopServices, QKeySequence, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QKeySequenceEdit,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QStyle,
    QStyleOptionSlider,
    QVBoxLayout,
    QWidget,
)

from config import APP_NAME, APP_VERSION, IMAGE_EXTS, SUPPORTED_EXTS, VIDEO_EXTS, load_config, save_config


class MediaWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.resize(900, 580)
        self.setMinimumSize(1, 1)

        self.config = load_config()
        self.current_folder = Path(self.config["last_folder"]) if self.config.get("last_folder") else None
        self.filter_target_folder = Path(self.config["filter_target_folder"]) if self.config.get("filter_target_folder") else None
        self.filter2_target_folder = Path(self.config["filter2_target_folder"]) if self.config.get("filter2_target_folder") else None
        self.current_mode = ""
        self.playlist: list[Path] = []
        self.current_index = -1
        self.current_path: Path | None = None
        self.current_pixmap = QPixmap()
        self.fit_to_window = True
        self.zoom_percent = 100
        self.playlist_select_mode = False
        self.is_user_dragging_video = False
        self.is_viewer_maximized = False
        self.normal_splitter_sizes: list[int] = []
        self.is_muted = False
        self.is_dragging_image = False
        self.image_drag_start_position = None
        self.image_drag_start_h = 0
        self.image_drag_start_v = 0

        self.drag_start_position = None
        self.resize_border_width = 24
        self.resize_edges = set()
        self.is_resizing_window = False
        self.resize_start_position = None
        self.resize_start_geometry = None

        vlc_args = ["--quiet"]
        if getattr(sys, "frozen", False):
            frozen_root = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
            bundled_plugins = frozen_root / "plugins"
            if bundled_plugins.exists():
                vlc_args.append(f"--plugin-path={bundled_plugins}")
        self.vlc_instance = vlc.Instance(vlc_args)
        self.media_player = self.vlc_instance.media_player_new()
        try:
            self.media_player.video_set_mouse_input(False)
            self.media_player.video_set_key_input(False)
        except Exception:
            pass

        self.video_timer = QTimer(self)
        self.video_timer.setInterval(500)
        self.video_timer.timeout.connect(self.update_video_progress)

        self.slideshow_timer = QTimer(self)
        self.slideshow_timer.timeout.connect(self.show_next_media)

        self.toast_timer = QTimer(self)
        self.toast_timer.setSingleShot(True)
        self.toast_timer.timeout.connect(self.hide_toast)

        self._build_ui()
        self._build_shortcuts()
        self.installEventFilter(self)
        QApplication.instance().installEventFilter(self)
        self.apply_window_border_style()
        self.restore_last_folder()
        self.video_timer.start()

    def _build_ui(self):
        self.central_root = QWidget()
        self.central_root.setObjectName("mainRoot")
        root_layout = QVBoxLayout(self.central_root)
        root_layout.setContentsMargins(16, 14, 16, 16)
        root_layout.setSpacing(8)
        self.setCentralWidget(self.central_root)

        self.toast_label = QLabel(self.central_root)
        self.toast_label.setObjectName("toastLabel")
        self.toast_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.toast_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.toast_label.hide()
        self.toast_label.setStyleSheet(
            """
            QLabel#toastLabel {
                background: rgba(22, 163, 74, 128);
                color: white;
                border-radius: 14px;
                font-size: 32px;
                font-weight: 700;
                padding: 26px 48px;
            }
            """
        )

        self.title_bar = QFrame()
        self.title_bar.setObjectName("titleBar")
        self.title_bar.setFixedHeight(44)
        self.title_bar.mousePressEvent = self.title_bar_mouse_press
        self.title_bar.mouseMoveEvent = self.title_bar_mouse_move
        self.title_bar.mouseDoubleClickEvent = self.title_bar_double_click
        self.title_bar.setStyleSheet(
            """
            QFrame#titleBar {
                background: #f4f6f8;
                border: 1px solid #d7dde5;
                border-radius: 6px;
            }
            """
        )
        title_layout = QHBoxLayout(self.title_bar)
        title_layout.setContentsMargins(12, 0, 8, 0)
        title_layout.setSpacing(8)

        title = QLabel(f"{APP_NAME} v{APP_VERSION}")
        title.setStyleSheet("font-size: 18px; font-weight: 700; color: #1f2937;")
        title_layout.addWidget(title)

        website = QLabel('<a href="https://www.xuzhichao.com">www.xuzhichao.com</a>')
        website.setOpenExternalLinks(False)
        website.setStyleSheet(
            """
            QLabel {
                font-size: 18px;
                font-weight: 700;
                color: #0b63ce;
            }
            QLabel:hover {
                color: #064a9b;
            }
            """
        )
        website.linkActivated.connect(lambda _url: webbrowser.open("https://www.xuzhichao.com"))
        title_layout.addWidget(website)
        title_layout.addStretch(1)

        self.min_button = QPushButton("一")
        self.max_button = QPushButton("□")
        self.close_button = QPushButton("×")
        self.min_button.clicked.connect(self.showMinimized)
        self.max_button.clicked.connect(self.toggle_max_restore)
        self.close_button.clicked.connect(self.close)
        for button, color, hover in (
            (self.min_button, "#f6c343", "#e7ad18"),
            (self.max_button, "#36b37e", "#249766"),
            (self.close_button, "#e5534b", "#c9362f"),
        ):
            button.setFixedSize(30, 30)
            button.setStyleSheet(
                f"""
                QPushButton {{
                    background: {color};
                    color: white;
                    border: none;
                    border-radius: 6px;
                    font-size: 16px;
                    font-weight: 700;
                }}
                QPushButton:hover {{ background: {hover}; }}
                """
            )
            title_layout.addWidget(button)
        root_layout.addWidget(self.title_bar)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        root_layout.addWidget(self.splitter, stretch=1)

        self.left_panel = QWidget()
        left_layout = QVBoxLayout(self.left_panel)
        left_layout.setContentsMargins(0, 0, 8, 0)
        left_layout.setSpacing(8)

        self.viewer_stack = QStackedWidget()
        self.video_frame = QFrame()
        self.video_frame.setStyleSheet("background: black; border-radius: 6px;")
        self.video_frame.setMinimumSize(0, 0)
        self.video_frame.mouseDoubleClickEvent = self.viewer_double_click
        self.image_frame = QFrame()
        self.image_frame.setStyleSheet("background: #0b0f19; border-radius: 6px;")
        self.image_frame.setMinimumSize(0, 0)
        self.image_frame.mouseDoubleClickEvent = self.viewer_double_click
        self.image_frame.wheelEvent = self.image_frame_wheel
        image_layout = QVBoxLayout(self.image_frame)
        image_layout.setContentsMargins(0, 0, 0, 0)
        self.image_scroll_area = QScrollArea()
        self.image_scroll_area.setWidgetResizable(False)
        self.image_scroll_area.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.image_scroll_area.setStyleSheet("background: #0b0f19;")
        self.image_label = QLabel("打开媒体文件后在这里预览")
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setStyleSheet("color: #cbd5e1; font-size: 18px;")
        self.image_label.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.image_label.mousePressEvent = self.image_mouse_press
        self.image_label.mouseMoveEvent = self.image_mouse_move
        self.image_label.mouseReleaseEvent = self.image_mouse_release
        self.image_label.wheelEvent = self.image_frame_wheel
        self.image_scroll_area.viewport().wheelEvent = self.image_frame_wheel
        self.image_scroll_area.setWidget(self.image_label)
        image_layout.addWidget(self.image_scroll_area)
        self.viewer_stack.addWidget(self.video_frame)
        self.viewer_stack.addWidget(self.image_frame)
        self.viewer_stack.setCurrentWidget(self.image_frame)
        left_layout.addWidget(self.viewer_stack, stretch=1)

        self.file_label = QLabel("未打开媒体文件")
        self.file_label.setMinimumWidth(0)
        self.file_label.setStyleSheet("font-weight: 700; color: #1f2937;")
        left_layout.addWidget(self.file_label)

        self.video_progress_row = QWidget()
        video_progress_layout = QHBoxLayout(self.video_progress_row)
        video_progress_layout.setContentsMargins(0, 0, 0, 0)
        self.video_progress_slider = QSlider(Qt.Orientation.Horizontal)
        self.video_progress_slider.setRange(0, 1000)
        self.video_progress_slider.sliderPressed.connect(lambda: setattr(self, "is_user_dragging_video", True))
        self.video_progress_slider.sliderReleased.connect(self.seek_video_to_slider)
        self.video_progress_slider_default_mouse_press = self.video_progress_slider.mousePressEvent
        self.video_progress_slider.mousePressEvent = self.video_progress_mouse_press
        self.video_time_label = QLabel("00:00 / 00:00")
        self.video_time_label.setMinimumWidth(105)
        video_progress_layout.addWidget(self.video_progress_slider, stretch=1)
        video_progress_layout.addWidget(self.video_time_label)
        left_layout.addWidget(self.video_progress_row)

        self.image_zoom_row = QWidget()
        image_zoom_layout = QHBoxLayout(self.image_zoom_row)
        image_zoom_layout.setContentsMargins(0, 0, 0, 0)
        self.zoom_slider = QSlider(Qt.Orientation.Horizontal)
        self.zoom_slider.setRange(10, 400)
        self.zoom_slider.setValue(100)
        self.zoom_slider.valueChanged.connect(self.set_zoom)
        self.zoom_label = QLabel("适应窗口")
        self.zoom_label.setMinimumWidth(82)
        self.zoom_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        image_zoom_layout.addWidget(QLabel("缩放"))
        image_zoom_layout.addWidget(self.zoom_slider, stretch=1)
        image_zoom_layout.addWidget(self.zoom_label)
        left_layout.addWidget(self.image_zoom_row)

        self.controls_container = QWidget()
        controls_row = QHBoxLayout(self.controls_container)
        controls_row.setContentsMargins(0, 0, 0, 0)
        controls_row.setSpacing(8)
        self.open_button = QPushButton("打开媒体")
        self.prev_button = QPushButton("上一项")
        self.play_pause_button = QPushButton("播放/暂停")
        self.next_button = QPushButton("下一项")
        self.delete_current_button = QPushButton("删除")
        self.fit_button = QPushButton("适应窗口")
        self.original_button = QPushButton("原始大小")
        for button in [
            self.open_button,
            self.prev_button,
            self.play_pause_button,
            self.next_button,
            self.delete_current_button,
            self.fit_button,
            self.original_button,
        ]:
            controls_row.addWidget(button)
        left_layout.addWidget(self.controls_container)

        self.secondary_container = QWidget()
        secondary_row = QHBoxLayout(self.secondary_container)
        secondary_row.setContentsMargins(0, 0, 0, 0)
        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setFixedWidth(150)
        self.volume_slider.setValue(int(self.config.get("volume", 70)))
        self.mute_button = QPushButton("静音")
        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(1, 60)
        self.interval_spin.setValue(int(self.config.get("interval_seconds", 3)))
        self.interval_spin.setSuffix(" 秒")
        secondary_row.addWidget(QLabel("音量"))
        secondary_row.addWidget(self.volume_slider)
        secondary_row.addWidget(self.mute_button)
        secondary_row.addStretch(1)
        secondary_row.addSpacing(12)
        secondary_row.addWidget(QLabel("图片间隔"))
        secondary_row.addWidget(self.interval_spin)
        left_layout.addWidget(self.secondary_container)

        self.filter_container = QWidget()
        filter_row = QHBoxLayout(self.filter_container)
        filter_row.setContentsMargins(0, 0, 0, 0)
        filter_row.setSpacing(8)
        self.filter_folder_button = QPushButton("选择保存位置")
        self.filter_copy_checkbox = QCheckBox("复制当前文件到")
        self.filter_move_checkbox = QCheckBox("剪切当前文件到")
        self.filter_execute_button = QPushButton("执行操作")
        self.filter_shortcut_edit = QKeySequenceEdit()
        self.filter_shortcut_edit.setFixedWidth(120)
        filter_shortcut = self.config.get("filter_execute_shortcut", "1")
        shortcut_migrated = False
        if filter_shortcut in ("", "Ctrl+E"):
            filter_shortcut = "1"
            self.config["filter_execute_shortcut"] = filter_shortcut
            shortcut_migrated = True
        self.filter_shortcut_edit.setKeySequence(QKeySequence(filter_shortcut))
        self.filter_open_folder_button = QPushButton("打开文件夹")
        self.filter_target_label = QLabel(self.filter_target_text(self.filter_target_folder))
        self.filter_target_label.setMinimumWidth(0)
        self.filter_target_label.setWordWrap(False)
        self.filter_copy_checkbox.setChecked(True)
        filter_row.addWidget(QLabel("分拣1号"))
        filter_row.addWidget(self.filter_folder_button)
        filter_row.addWidget(self.filter_copy_checkbox)
        filter_row.addWidget(self.filter_move_checkbox)
        filter_row.addWidget(self.filter_execute_button)
        filter_row.addWidget(QLabel("快捷键"))
        filter_row.addWidget(self.filter_shortcut_edit)
        filter_row.addWidget(self.filter_open_folder_button)
        filter_row.addWidget(self.filter_target_label, stretch=1)
        left_layout.addWidget(self.filter_container)

        self.filter2_container = QWidget()
        filter2_row = QHBoxLayout(self.filter2_container)
        filter2_row.setContentsMargins(0, 0, 0, 0)
        filter2_row.setSpacing(8)
        self.filter2_folder_button = QPushButton("选择保存位置")
        self.filter2_copy_checkbox = QCheckBox("复制当前文件到")
        self.filter2_move_checkbox = QCheckBox("剪切当前文件到")
        self.filter2_execute_button = QPushButton("执行操作")
        self.filter2_shortcut_edit = QKeySequenceEdit()
        self.filter2_shortcut_edit.setFixedWidth(120)
        filter2_shortcut = self.config.get("filter2_execute_shortcut", "2")
        if filter2_shortcut in ("", "Ctrl+Shift+E", "Backspace"):
            filter2_shortcut = "2"
            self.config["filter2_execute_shortcut"] = filter2_shortcut
            shortcut_migrated = True
        self.filter2_shortcut_edit.setKeySequence(QKeySequence(filter2_shortcut))
        if shortcut_migrated:
            save_config(self.config)
        self.filter2_open_folder_button = QPushButton("打开文件夹")
        self.filter2_target_label = QLabel(self.filter_target_text(self.filter2_target_folder))
        self.filter2_target_label.setMinimumWidth(0)
        self.filter2_target_label.setWordWrap(False)
        self.filter2_copy_checkbox.setChecked(True)
        filter2_row.addWidget(QLabel("分拣2号"))
        filter2_row.addWidget(self.filter2_folder_button)
        filter2_row.addWidget(self.filter2_copy_checkbox)
        filter2_row.addWidget(self.filter2_move_checkbox)
        filter2_row.addWidget(self.filter2_execute_button)
        filter2_row.addWidget(QLabel("快捷键"))
        filter2_row.addWidget(self.filter2_shortcut_edit)
        filter2_row.addWidget(self.filter2_open_folder_button)
        filter2_row.addWidget(self.filter2_target_label, stretch=1)
        left_layout.addWidget(self.filter2_container)

        for button, color, hover in (
            (self.open_button, "#2563eb", "#1d4ed8"),
            (self.prev_button, "#7c3aed", "#6d28d9"),
            (self.play_pause_button, "#16a34a", "#15803d"),
            (self.next_button, "#0891b2", "#0e7490"),
            (self.delete_current_button, "#e5534b", "#c9362f"),
            (self.fit_button, "#f59e0b", "#d97706"),
            (self.original_button, "#64748b", "#475569"),
            (self.mute_button, "#475569", "#334155"),
            (self.filter_folder_button, "#0f766e", "#115e59"),
            (self.filter_execute_button, "#9333ea", "#7e22ce"),
            (self.filter_open_folder_button, "#2563eb", "#1d4ed8"),
            (self.filter2_folder_button, "#0f766e", "#115e59"),
            (self.filter2_execute_button, "#9333ea", "#7e22ce"),
            (self.filter2_open_folder_button, "#2563eb", "#1d4ed8"),
        ):
            self.style_control_button(button, color, hover)

        self.apply_slider_style(self.video_progress_slider, "#1976d2")
        self.apply_slider_style(self.zoom_slider, "#1976d2")
        self.apply_slider_style(self.volume_slider, "#28a745")

        self.right_panel = QWidget()
        self.right_panel.setMinimumWidth(0)
        right_layout = QVBoxLayout(self.right_panel)
        right_layout.setContentsMargins(8, 0, 0, 0)
        right_layout.setSpacing(8)

        playlist_header = QWidget()
        playlist_header_layout = QHBoxLayout(playlist_header)
        playlist_header_layout.setContentsMargins(0, 0, 0, 0)
        playlist_header_layout.setSpacing(6)
        self.playlist_title = QLabel("当前文件夹媒体列表")
        self.playlist_title.setStyleSheet("font-size: 15px; font-weight: 700;")
        playlist_header_layout.addWidget(self.playlist_title, stretch=1)
        self.playlist_select_button = QPushButton("选择")
        self.playlist_remove_selected_button = QPushButton("移除所选")
        self.playlist_delete_selected_button = QPushButton("删除所选")
        for button, color, hover in (
            (self.playlist_select_button, "#2563eb", "#1d4ed8"),
            (self.playlist_remove_selected_button, "#f59e0b", "#d97706"),
            (self.playlist_delete_selected_button, "#e5534b", "#c9362f"),
        ):
            self.style_control_button(button, color, hover)
            playlist_header_layout.addWidget(button)
        self.playlist_remove_selected_button.hide()
        self.playlist_delete_selected_button.hide()
        right_layout.addWidget(playlist_header)

        self.playlist_widget = QListWidget()
        self.playlist_widget.setMinimumWidth(0)
        self.playlist_widget.setAlternatingRowColors(True)
        self.playlist_widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.playlist_widget.customContextMenuRequested.connect(self.show_playlist_context_menu)
        right_layout.addWidget(self.playlist_widget, stretch=1)

        self.folder_label = QLabel("未打开文件夹")
        self.folder_label.setMinimumWidth(0)
        self.folder_label.setWordWrap(True)
        right_layout.addWidget(self.folder_label)

        self.splitter.addWidget(self.left_panel)
        self.splitter.addWidget(self.right_panel)
        self.splitter.setSizes([760, 300])

        self.statusBar().showMessage("准备就绪")
        self.open_button.clicked.connect(self.open_media)
        self.prev_button.clicked.connect(self.show_previous_media)
        self.play_pause_button.clicked.connect(self.toggle_play_pause)
        self.next_button.clicked.connect(self.show_next_media)
        self.delete_current_button.clicked.connect(self.delete_current_media)
        self.fit_button.clicked.connect(self.fit_image)
        self.original_button.clicked.connect(self.show_original_size)
        self.mute_button.clicked.connect(self.toggle_mute)
        self.volume_slider.valueChanged.connect(self.set_volume)
        self.interval_spin.valueChanged.connect(self.save_interval)
        self.filter_folder_button.clicked.connect(self.choose_filter_target_folder)
        self.filter_copy_checkbox.toggled.connect(self.on_filter_copy_toggled)
        self.filter_move_checkbox.toggled.connect(self.on_filter_move_toggled)
        self.filter_execute_button.clicked.connect(self.execute_filter_current_file)
        self.filter_shortcut_edit.editingFinished.connect(self.save_filter_execute_shortcut)
        self.filter_open_folder_button.clicked.connect(self.open_filter_target_folder)
        self.filter2_folder_button.clicked.connect(self.choose_filter2_target_folder)
        self.filter2_copy_checkbox.toggled.connect(self.on_filter2_copy_toggled)
        self.filter2_move_checkbox.toggled.connect(self.on_filter2_move_toggled)
        self.filter2_execute_button.clicked.connect(self.execute_filter2_current_file)
        self.filter2_shortcut_edit.editingFinished.connect(self.save_filter2_execute_shortcut)
        self.filter2_open_folder_button.clicked.connect(self.open_filter2_target_folder)
        self.playlist_widget.itemDoubleClicked.connect(self.on_playlist_double_clicked)
        self.playlist_widget.itemClicked.connect(self.on_playlist_clicked)
        self.playlist_select_button.clicked.connect(self.toggle_playlist_select_mode)
        self.playlist_remove_selected_button.clicked.connect(self.remove_checked_playlist_items)
        self.playlist_delete_selected_button.clicked.connect(self.delete_checked_playlist_files)
        self.set_volume(self.volume_slider.value())
        self.update_mode_controls()

    def _build_shortcuts(self):
        for key, handler in [
            ("F11", self.toggle_fullscreen),
            ("Esc", self.exit_fullscreen),
            ("Space", self.toggle_play_pause),
            ("Return", self.toggle_play_pause),
        ]:
            action = QAction(self)
            action.setShortcut(QKeySequence(key))
            action.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
            action.triggered.connect(handler)
            self.addAction(action)
        self.filter_execute_action = QAction(self)
        self.filter_execute_action.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
        self.filter_execute_action.triggered.connect(self.execute_filter_current_file)
        self.addAction(self.filter_execute_action)
        self.apply_filter_execute_shortcut()
        self.filter2_execute_action = QAction(self)
        self.filter2_execute_action.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
        self.filter2_execute_action.triggered.connect(self.execute_filter2_current_file)
        self.addAction(self.filter2_execute_action)
        self.apply_filter2_execute_shortcut()

    def open_media(self):
        start_dir = str(self.current_folder) if self.current_folder and self.current_folder.exists() else str(Path.home())
        path, _ = QFileDialog.getOpenFileName(
            self,
            "打开媒体文件",
            start_dir,
            "媒体文件 (*.mp4 *.mkv *.avi *.mov *.webm *.m4v *.flv *.wmv *.jpg *.jpeg *.png *.bmp *.gif *.webp *.tif *.tiff);;所有文件 (*.*)",
        )
        if path:
            self.open_path(Path(path))

    def open_path(self, path: Path):
        selected = Path(path)
        if not selected.exists() or not selected.is_file():
            QMessageBox.warning(self, APP_NAME, "媒体文件不存在。")
            return
        mode = self.mode_for_path(selected)
        if not mode:
            QMessageBox.warning(self, APP_NAME, "暂不支持这个文件类型。")
            return
        self.load_folder_playlist(selected.parent, mode)
        self.show_media(selected)
        self.save_last_folder(selected.parent)

    def load_folder_playlist(self, folder: Path, mode: str):
        self.current_folder = folder
        self.current_mode = mode
        exts = VIDEO_EXTS if mode == "video" else IMAGE_EXTS
        self.playlist = sorted(
            [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in exts],
            key=lambda p: p.name.lower(),
        )
        self.playlist_widget.clear()
        for path in self.playlist:
            item = QListWidgetItem(path.name)
            item.setToolTip(str(path))
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            self.apply_playlist_item_select_state(item)
            self.playlist_widget.addItem(item)
        label = "视频" if mode == "video" else "图片"
        self.playlist_title.setText(f"当前文件夹{label}列表")
        self.folder_label.setText(f"文件夹：{folder}")
        self.statusBar().showMessage(f"已读取 {len(self.playlist)} 个{label}文件")
        self.set_playlist_select_mode(False)

    def show_media(self, path: Path):
        mode = self.mode_for_path(path)
        if mode == "video":
            self.show_video(path)
        elif mode == "image":
            self.show_image(path)

    def show_video(self, path: Path):
        if not path.exists():
            QMessageBox.warning(self, APP_NAME, "视频文件不存在。")
            return
        self.slideshow_timer.stop()
        self.current_path = path
        self.current_mode = "video"
        self.viewer_stack.setCurrentWidget(self.video_frame)
        try:
            self.current_index = self.playlist.index(path)
        except ValueError:
            self.current_index = -1
        media = self.vlc_instance.media_new(str(path))
        self.media_player.set_media(media)
        self.bind_vlc_to_video_frame()
        self.media_player.play()
        self.media_player.audio_set_volume(self.volume_slider.value())
        self.file_label.setText(f"正在播放：{path.name}")
        self.statusBar().showMessage(str(path))
        self.highlight_current_item()
        self.update_mode_controls()

    def show_image(self, path: Path):
        if not path.exists():
            QMessageBox.warning(self, APP_NAME, "图片文件不存在。")
            return
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            QMessageBox.warning(self, APP_NAME, "图片无法读取。")
            return
        self.media_player.stop()
        self.current_path = path
        self.current_mode = "image"
        self.current_pixmap = pixmap
        self.viewer_stack.setCurrentWidget(self.image_frame)
        try:
            self.current_index = self.playlist.index(path)
        except ValueError:
            self.current_index = -1
        self.file_label.setText(f"正在查看：{path.name}")
        self.statusBar().showMessage(str(path))
        self.update_image_view()
        self.highlight_current_item()
        self.update_mode_controls()

    def bind_vlc_to_video_frame(self):
        window_id = int(self.video_frame.winId())
        if sys.platform.startswith("win"):
            self.media_player.set_hwnd(window_id)
        elif sys.platform.startswith("linux"):
            self.media_player.set_xwindow(window_id)
        elif sys.platform == "darwin":
            self.media_player.set_nsobject(window_id)

    def toggle_play_pause(self):
        if self.current_mode == "image":
            self.toggle_slideshow()
            return
        if self.media_player.get_media() is None:
            self.open_media()
            return
        if self.media_player.is_playing():
            self.media_player.pause()
            self.statusBar().showMessage("已暂停")
        else:
            self.media_player.play()
            self.statusBar().showMessage("正在播放")

    def toggle_slideshow(self):
        if self.slideshow_timer.isActive():
            self.slideshow_timer.stop()
            self.play_pause_button.setText("播放/暂停")
            self.statusBar().showMessage("幻灯片已暂停")
            return
        if not self.playlist:
            self.open_media()
            return
        self.slideshow_timer.start(self.interval_spin.value() * 1000)
        self.play_pause_button.setText("暂停")
        self.statusBar().showMessage("幻灯片播放中")

    def stop_current(self):
        if self.current_mode == "video":
            self.media_player.stop()
            self.video_progress_slider.setValue(0)
            self.video_time_label.setText("00:00 / 00:00")
            self.statusBar().showMessage("已停止")
        else:
            self.slideshow_timer.stop()
            self.play_pause_button.setText("播放/暂停")
            self.statusBar().showMessage("幻灯片已停止")

    def delete_current_media(self):
        if self.current_path is None:
            QMessageBox.information(self, APP_NAME, "当前没有正在播放或查看的媒体文件。")
            return
        path = self.current_path
        reply = QMessageBox.question(
            self,
            APP_NAME,
            f"确定删除当前媒体文件？\n\n{path}\n\n此操作会从磁盘删除文件。",
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self.delete_paths([path])

    def show_previous_media(self):
        if not self.playlist:
            return
        self.current_index = len(self.playlist) - 1 if self.current_index <= 0 else self.current_index - 1
        self.show_media(self.playlist[self.current_index])

    def show_next_media(self):
        if not self.playlist:
            return
        self.current_index = 0 if self.current_index < 0 or self.current_index >= len(self.playlist) - 1 else self.current_index + 1
        self.show_media(self.playlist[self.current_index])

    def handle_navigation_key(self, key: int) -> bool:
        if key == Qt.Key.Key_Delete:
            self.delete_current_media()
            return True
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Up):
            self.show_previous_media()
            return True
        if key in (Qt.Key.Key_Right, Qt.Key.Key_Down):
            self.show_next_media()
            return True
        return False

    def on_playlist_clicked(self, item: QListWidgetItem):
        if self.playlist_select_mode:
            return
        self.show_media(Path(item.data(Qt.ItemDataRole.UserRole)))

    def on_playlist_double_clicked(self, item: QListWidgetItem):
        if self.playlist_select_mode:
            return
        self.show_media(Path(item.data(Qt.ItemDataRole.UserRole)))

    def update_image_view(self):
        if self.current_pixmap.isNull():
            return
        if self.fit_to_window:
            target_size = self.image_scroll_area.viewport().size()
            scaled = self.current_pixmap.scaled(
                target_size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self.image_label.setPixmap(scaled)
            self.image_label.resize(scaled.size())
            self.zoom_label.setText("适应窗口")
        else:
            width = max(1, int(self.current_pixmap.width() * self.zoom_percent / 100))
            height = max(1, int(self.current_pixmap.height() * self.zoom_percent / 100))
            scaled = self.current_pixmap.scaled(
                width,
                height,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self.image_label.setPixmap(scaled)
            self.image_label.resize(scaled.size())
            self.zoom_label.setText(f"{self.zoom_percent}%")

    def set_zoom(self, value: int):
        self.zoom_percent = value
        self.fit_to_window = False
        self.image_label.setCursor(Qt.CursorShape.OpenHandCursor)
        self.update_image_view()

    def image_frame_wheel(self, event):
        if self.current_mode != "image" or self.current_pixmap.isNull():
            event.ignore()
            return
        step = 10 if event.angleDelta().y() > 0 else -10
        value = max(self.zoom_slider.minimum(), min(self.zoom_slider.maximum(), self.zoom_slider.value() + step))
        self.fit_to_window = False
        self.zoom_slider.setValue(value)
        event.accept()

    def image_mouse_press(self, event):
        if self.current_mode != "image" or self.fit_to_window or self.current_pixmap.isNull():
            event.ignore()
            return
        if event.button() != Qt.MouseButton.LeftButton:
            event.ignore()
            return
        self.is_dragging_image = True
        self.image_drag_start_position = event.globalPosition().toPoint()
        self.image_drag_start_h = self.image_scroll_area.horizontalScrollBar().value()
        self.image_drag_start_v = self.image_scroll_area.verticalScrollBar().value()
        self.image_label.setCursor(Qt.CursorShape.ClosedHandCursor)
        event.accept()

    def image_mouse_move(self, event):
        if not self.is_dragging_image or self.image_drag_start_position is None:
            event.ignore()
            return
        delta = event.globalPosition().toPoint() - self.image_drag_start_position
        self.image_scroll_area.horizontalScrollBar().setValue(self.image_drag_start_h - delta.x())
        self.image_scroll_area.verticalScrollBar().setValue(self.image_drag_start_v - delta.y())
        event.accept()

    def image_mouse_release(self, event):
        if self.is_dragging_image:
            self.is_dragging_image = False
            self.image_drag_start_position = None
            self.image_label.setCursor(Qt.CursorShape.OpenHandCursor if not self.fit_to_window else Qt.CursorShape.ArrowCursor)
            event.accept()
            return
        event.ignore()

    def fit_image(self):
        self.fit_to_window = True
        self.image_label.setCursor(Qt.CursorShape.ArrowCursor)
        self.update_image_view()

    def show_original_size(self):
        self.fit_to_window = False
        self.zoom_percent = 100
        self.zoom_slider.setValue(100)
        self.image_label.setCursor(Qt.CursorShape.OpenHandCursor)
        self.update_image_view()

    def seek_video_to_slider(self):
        self.is_user_dragging_video = False
        if self.media_player.get_media() is None:
            return
        self.media_player.set_position(self.video_progress_slider.value() / 1000.0)

    def video_progress_mouse_press(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            self.video_progress_slider_default_mouse_press(event)
            return
        if self.current_mode != "video" or self.media_player.get_media() is None:
            self.video_progress_slider_default_mouse_press(event)
            return

        option = QStyleOptionSlider()
        self.video_progress_slider.initStyleOption(option)
        handle_rect = self.video_progress_slider.style().subControlRect(
            QStyle.ComplexControl.CC_Slider,
            option,
            QStyle.SubControl.SC_SliderHandle,
            self.video_progress_slider,
        )
        if handle_rect.contains(event.position().toPoint()):
            self.video_progress_slider_default_mouse_press(event)
            return

        value = QStyle.sliderValueFromPosition(
            self.video_progress_slider.minimum(),
            self.video_progress_slider.maximum(),
            int(event.position().x()),
            max(1, self.video_progress_slider.width()),
            self.video_progress_slider.invertedAppearance(),
        )
        self.video_progress_slider.setValue(value)
        self.seek_video_to_slider()
        event.accept()

    def update_video_progress(self):
        if self.current_mode != "video" or self.media_player.get_media() is None:
            return
        if not self.is_user_dragging_video:
            position = self.media_player.get_position()
            if position >= 0:
                self.video_progress_slider.setValue(int(position * 1000))
        length_ms = self.media_player.get_length()
        current_ms = self.media_player.get_time()
        self.video_time_label.setText(f"{self.format_time(current_ms)} / {self.format_time(length_ms)}")
        try:
            if self.media_player.get_state() == vlc.State.Ended:
                self.show_next_media()
        except Exception:
            pass

    def update_mode_controls(self):
        is_image = self.current_mode == "image"
        self.image_zoom_row.setVisible(is_image and not self.is_viewer_maximized)
        self.fit_button.setVisible(is_image)
        self.original_button.setVisible(is_image)
        self.video_progress_row.setVisible(not is_image and not self.is_viewer_maximized)
        self.volume_slider.setEnabled(not is_image)
        self.mute_button.setEnabled(not is_image)
        self.interval_spin.setEnabled(is_image)
        if not is_image and self.slideshow_timer.isActive():
            self.slideshow_timer.stop()
        if not self.slideshow_timer.isActive():
            self.play_pause_button.setText("播放/暂停")

    def show_playlist_context_menu(self, position):
        item = self.playlist_widget.itemAt(position)
        if item is None:
            return
        self.playlist_widget.setCurrentItem(item)
        menu = QMenu(self)
        open_action = menu.addAction("打开")
        remove_action = menu.addAction("移出播放列表")
        menu.addSeparator()
        copy_action = menu.addAction("复制到...")
        move_action = menu.addAction("剪切到...")
        menu.addSeparator()
        delete_action = menu.addAction("删除本地文件")
        selected_action = menu.exec(self.playlist_widget.mapToGlobal(position))
        if selected_action == open_action:
            self.show_media(Path(item.data(Qt.ItemDataRole.UserRole)))
        elif selected_action == remove_action:
            self.remove_playlist_paths(self.context_playlist_paths(item))
        elif selected_action == copy_action:
            self.copy_playlist_paths_to_folder(self.context_playlist_paths(item))
        elif selected_action == move_action:
            self.move_playlist_paths_to_folder(self.context_playlist_paths(item))
        elif selected_action == delete_action:
            self.delete_playlist_paths_with_confirm(self.context_playlist_paths(item))

    def toggle_playlist_select_mode(self):
        self.set_playlist_select_mode(not self.playlist_select_mode)

    def set_playlist_select_mode(self, enabled: bool):
        self.playlist_select_mode = enabled
        self.playlist_select_button.setText("取消" if enabled else "选择")
        self.playlist_remove_selected_button.setVisible(enabled)
        self.playlist_delete_selected_button.setVisible(enabled)
        for i in range(self.playlist_widget.count()):
            self.apply_playlist_item_select_state(self.playlist_widget.item(i))

    def apply_playlist_item_select_state(self, item: QListWidgetItem):
        if self.playlist_select_mode:
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Unchecked)
        else:
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
            item.setData(Qt.ItemDataRole.CheckStateRole, None)

    def checked_playlist_paths(self) -> list[Path]:
        paths: list[Path] = []
        for i in range(self.playlist_widget.count()):
            item = self.playlist_widget.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                paths.append(Path(item.data(Qt.ItemDataRole.UserRole)))
        return paths

    def context_playlist_paths(self, item: QListWidgetItem) -> list[Path]:
        checked_paths = self.checked_playlist_paths() if self.playlist_select_mode else []
        if checked_paths:
            return checked_paths
        return [Path(item.data(Qt.ItemDataRole.UserRole))]

    def remove_checked_playlist_items(self):
        paths = self.checked_playlist_paths()
        if not paths:
            QMessageBox.information(self, APP_NAME, "请先勾选要移除的项目。")
            return
        self.remove_playlist_paths(paths)

    def delete_checked_playlist_files(self):
        paths = self.checked_playlist_paths()
        if not paths:
            QMessageBox.information(self, APP_NAME, "请先勾选要删除的项目。")
            return
        self.delete_playlist_paths_with_confirm(paths)

    def remove_playlist_item(self, item: QListWidgetItem):
        path = Path(item.data(Qt.ItemDataRole.UserRole))
        self.remove_playlist_paths([path])

    def remove_playlist_paths(self, paths: list[Path]):
        for path in list(paths):
            self._remove_playlist_path(path, self.row_for_playlist_path(path))
        count = len(paths)
        self.statusBar().showMessage(f"已从播放列表移出 {count} 个文件" if count > 1 else f"已从播放列表移出：{paths[0].name}")

    def delete_playlist_file(self, item: QListWidgetItem):
        path = Path(item.data(Qt.ItemDataRole.UserRole))
        self.delete_playlist_paths_with_confirm([path])

    def delete_playlist_paths_with_confirm(self, paths: list[Path]):
        if not paths:
            return
        if len(paths) == 1:
            message = f"确定删除本地文件？\n\n{paths[0]}\n\n此操作会从磁盘删除文件。"
        else:
            message = f"确定删除选中的 {len(paths)} 个本地文件？\n\n此操作会从磁盘删除文件。"
        reply = QMessageBox.question(self, APP_NAME, message)
        if reply != QMessageBox.StandardButton.Yes:
            return
        self.delete_paths(paths)

    def choose_filter_target_folder(self):
        start_folder = str(self.filter_target_folder or self.current_folder or Path.home())
        folder = QFileDialog.getExistingDirectory(self, "选择筛选文件保存位置", start_folder)
        if not folder:
            return
        self.filter_target_folder = Path(folder)
        self.filter_target_label.setText(self.filter_target_text(self.filter_target_folder))
        self.config["filter_target_folder"] = str(self.filter_target_folder)
        save_config(self.config)

    def choose_filter2_target_folder(self):
        start_folder = str(self.filter2_target_folder or self.current_folder or Path.home())
        folder = QFileDialog.getExistingDirectory(self, "选择分拣2号保存位置", start_folder)
        if not folder:
            return
        self.filter2_target_folder = Path(folder)
        self.filter2_target_label.setText(self.filter_target_text(self.filter2_target_folder))
        self.config["filter2_target_folder"] = str(self.filter2_target_folder)
        save_config(self.config)

    @staticmethod
    def filter_target_text(folder: Path | None) -> str:
        return folder.name if folder else "未选择保存位置"

    def on_filter_copy_toggled(self, checked: bool):
        if checked:
            self.filter_move_checkbox.setChecked(False)
        elif not self.filter_move_checkbox.isChecked():
            self.filter_copy_checkbox.setChecked(True)

    def on_filter_move_toggled(self, checked: bool):
        if checked:
            self.filter_copy_checkbox.setChecked(False)
        elif not self.filter_copy_checkbox.isChecked():
            self.filter_move_checkbox.setChecked(True)

    def on_filter2_copy_toggled(self, checked: bool):
        if checked:
            self.filter2_move_checkbox.setChecked(False)
        elif not self.filter2_move_checkbox.isChecked():
            self.filter2_copy_checkbox.setChecked(True)

    def on_filter2_move_toggled(self, checked: bool):
        if checked:
            self.filter2_copy_checkbox.setChecked(False)
        elif not self.filter2_copy_checkbox.isChecked():
            self.filter2_move_checkbox.setChecked(True)

    def execute_filter_current_file(self):
        if self.current_path is None:
            QMessageBox.information(self, APP_NAME, "当前没有正在播放或查看的媒体文件。")
            return
        if self.filter_target_folder is None:
            QMessageBox.information(self, APP_NAME, "请先选择保存文件的位置。")
            return
        move = self.filter_move_checkbox.isChecked()
        self.transfer_playlist_paths([self.current_path], self.filter_target_folder, move=move)

    def execute_filter2_current_file(self):
        if self.current_path is None:
            QMessageBox.information(self, APP_NAME, "当前没有正在播放或查看的媒体文件。")
            return
        if self.filter2_target_folder is None:
            QMessageBox.information(self, APP_NAME, "请先选择分拣2号保存位置。")
            return
        move = self.filter2_move_checkbox.isChecked()
        self.transfer_playlist_paths([self.current_path], self.filter2_target_folder, move=move)

    def open_filter_target_folder(self):
        if self.filter_target_folder is None:
            QMessageBox.information(self, APP_NAME, "请先选择保存文件的位置。")
            return
        if not self.filter_target_folder.exists() or not self.filter_target_folder.is_dir():
            QMessageBox.warning(self, APP_NAME, "保存位置不存在，请重新选择。")
            return
        self.open_folder_in_explorer(self.filter_target_folder)

    def open_filter2_target_folder(self):
        if self.filter2_target_folder is None:
            QMessageBox.information(self, APP_NAME, "请先选择分拣2号保存位置。")
            return
        if not self.filter2_target_folder.exists() or not self.filter2_target_folder.is_dir():
            QMessageBox.warning(self, APP_NAME, "分拣2号保存位置不存在，请重新选择。")
            return
        self.open_folder_in_explorer(self.filter2_target_folder)

    def open_folder_in_explorer(self, folder: Path):
        try:
            folder = folder.resolve()
            opened = QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
            if not opened and sys.platform.startswith("win"):
                os.startfile(str(folder))
        except Exception as exc:
            QMessageBox.warning(self, APP_NAME, f"打开文件夹失败：\n{exc}")

    def save_filter_execute_shortcut(self):
        sequence = self.filter_shortcut_edit.keySequence().toString(QKeySequence.SequenceFormat.PortableText)
        self.config["filter_execute_shortcut"] = sequence
        save_config(self.config)
        self.apply_filter_execute_shortcut()

    def apply_filter_execute_shortcut(self):
        sequence = self.filter_shortcut_edit.keySequence()
        self.filter_execute_action.setShortcut(sequence)
        text = sequence.toString(QKeySequence.SequenceFormat.NativeText)
        self.filter_execute_button.setToolTip(f"快捷键：{text}" if text else "未设置快捷键")

    def save_filter2_execute_shortcut(self):
        sequence = self.filter2_shortcut_edit.keySequence().toString(QKeySequence.SequenceFormat.PortableText)
        self.config["filter2_execute_shortcut"] = sequence
        save_config(self.config)
        self.apply_filter2_execute_shortcut()

    def apply_filter2_execute_shortcut(self):
        sequence = self.filter2_shortcut_edit.keySequence()
        self.filter2_execute_action.setShortcut(sequence)
        text = sequence.toString(QKeySequence.SequenceFormat.NativeText)
        self.filter2_execute_button.setToolTip(f"快捷键：{text}" if text else "未设置快捷键")

    def copy_playlist_paths_to_folder(self, paths: list[Path]):
        target_folder = self.choose_transfer_target_folder("选择复制到的文件夹")
        if target_folder is None:
            return
        self.transfer_playlist_paths(paths, target_folder, move=False)

    def move_playlist_paths_to_folder(self, paths: list[Path]):
        target_folder = self.choose_transfer_target_folder("选择剪切到的文件夹")
        if target_folder is None:
            return
        self.transfer_playlist_paths(paths, target_folder, move=True)

    def choose_transfer_target_folder(self, title: str) -> Path | None:
        start_folder = str(self.current_folder or Path.home())
        folder = QFileDialog.getExistingDirectory(self, title, start_folder)
        return Path(folder) if folder else None

    def transfer_playlist_paths(self, paths: list[Path], target_folder: Path, move: bool):
        if not paths:
            return
        if not target_folder.exists() or not target_folder.is_dir():
            QMessageBox.warning(self, APP_NAME, "目标文件夹不存在。")
            return
        same_folder_paths = [path for path in paths if path.parent.resolve() == target_folder.resolve()]
        if same_folder_paths:
            QMessageBox.information(self, APP_NAME, "目标文件夹和原文件夹相同，请选择其他文件夹。")
            return

        conflicts = [target_folder / path.name for path in paths if (target_folder / path.name).exists()]
        overwrite = False
        if conflicts:
            reply = QMessageBox.question(
                self,
                APP_NAME,
                f"目标文件夹中已有 {len(conflicts)} 个同名文件，是否覆盖？",
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
            overwrite = True

        if move and self.current_path in paths:
            self.stop_current()
            try:
                self.media_player.set_media(None)
            except Exception:
                pass
            self.current_pixmap = QPixmap()
            self.image_label.clear()
            self.file_label.setText("未打开媒体文件")

        completed: list[Path] = []
        failed: list[str] = []
        for source in paths:
            target = target_folder / source.name
            try:
                if not source.exists():
                    raise FileNotFoundError("源文件不存在")
                if target.exists() and overwrite:
                    target.unlink()
                if move:
                    shutil.move(str(source), str(target))
                else:
                    shutil.copy2(source, target)
                completed.append(source)
            except Exception as exc:
                failed.append(f"{source.name}：{exc}")

        if move:
            for path in completed:
                self._remove_playlist_path(path, self.row_for_playlist_path(path))

        action_text = "剪切" if move else "复制"
        if failed:
            QMessageBox.warning(self, APP_NAME, f"部分文件{action_text}失败：\n" + "\n".join(failed[:8]))
        self.statusBar().showMessage(f"已{action_text} {len(completed)} 个文件到：{target_folder}")
        if completed:
            self.show_toast(f"{action_text}到 {target_folder.name} 成功")

    def delete_paths(self, paths: list[Path]):
        if self.current_path in paths:
            self.stop_current()
            try:
                self.media_player.set_media(None)
            except Exception:
                pass
            self.current_pixmap = QPixmap()
            self.image_label.clear()
            self.file_label.setText("未打开媒体文件")

        deleted: list[Path] = []
        failed: list[str] = []
        for path in paths:
            try:
                path.unlink()
                deleted.append(path)
            except Exception as exc:
                failed.append(f"{path.name}：{exc}")
        for path in deleted:
            self._remove_playlist_path(path, self.row_for_playlist_path(path))
        if failed:
            QMessageBox.warning(self, APP_NAME, "部分文件删除失败：\n" + "\n".join(failed[:8]))
        self.statusBar().showMessage(f"已删除 {len(deleted)} 个本地文件")

    def _remove_playlist_path(self, path: Path, row: int):
        was_current = self.current_index >= 0 and self.current_index < len(self.playlist) and self.playlist[self.current_index] == path
        if path in self.playlist:
            removed_index = self.playlist.index(path)
            self.playlist.pop(removed_index)
            if was_current:
                self.current_index = -1
            elif self.current_index > removed_index:
                self.current_index -= 1
        if 0 <= row < self.playlist_widget.count():
            self.playlist_widget.takeItem(row)
        self.highlight_current_item()

    def row_for_playlist_path(self, path: Path) -> int:
        for i in range(self.playlist_widget.count()):
            item = self.playlist_widget.item(i)
            if Path(item.data(Qt.ItemDataRole.UserRole)) == path:
                return i
        return -1

    def highlight_current_item(self):
        for i in range(self.playlist_widget.count()):
            item = self.playlist_widget.item(i)
            path = Path(item.data(Qt.ItemDataRole.UserRole))
            if self.current_path and path == self.current_path:
                item.setSelected(True)
                self.playlist_widget.setCurrentItem(item)
                item.setBackground(Qt.GlobalColor.darkCyan)
                item.setForeground(Qt.GlobalColor.white)
            else:
                item.setSelected(False)
                item.setBackground(QBrush())
                item.setForeground(QBrush())

    def set_volume(self, value: int):
        if self.is_muted:
            self.is_muted = False
            self.apply_mute_state()
        else:
            self.media_player.audio_set_volume(value)
        self.config["volume"] = value
        save_config(self.config)

    def toggle_mute(self):
        self.is_muted = not self.is_muted
        self.apply_mute_state()

    def apply_mute_state(self):
        self.mute_button.setText("取消静音" if self.is_muted else "静音")
        try:
            self.media_player.audio_set_mute(self.is_muted)
        except Exception:
            self.media_player.audio_set_volume(0 if self.is_muted else self.volume_slider.value())
        if not self.is_muted:
            self.media_player.audio_set_volume(self.volume_slider.value())

    def save_interval(self, value: int):
        self.config["interval_seconds"] = value
        save_config(self.config)
        if self.slideshow_timer.isActive():
            self.slideshow_timer.start(value * 1000)

    def restore_last_folder(self):
        last = self.config.get("last_folder")
        if last:
            folder = Path(last)
            if folder.exists() and folder.is_dir():
                self.current_folder = folder

    def save_last_folder(self, folder: Path):
        self.config["last_folder"] = str(folder)
        save_config(self.config)

    def apply_window_border_style(self, fullscreen: bool = False):
        if fullscreen:
            self.central_root.setStyleSheet("QWidget#mainRoot { border: none; border-radius: 0; background: #000000; }")
        else:
            self.central_root.setStyleSheet(
                "QWidget#mainRoot { border: 6px solid #2f80ed; border-radius: 8px; background: #ffffff; }"
            )

    def style_control_button(self, button: QPushButton, color: str, hover_color: str):
        button.setStyleSheet(
            f"""
            QPushButton {{
                background: {color};
                color: white;
                border: none;
                border-radius: 6px;
                font-weight: 700;
                padding: 6px 8px;
            }}
            QPushButton:hover {{ background: {hover_color}; }}
            QPushButton:pressed {{ background: {hover_color}; padding-top: 8px; }}
            """
        )

    def apply_slider_style(self, slider: QSlider, color: str):
        slider.setStyleSheet(
            f"""
            QSlider::groove:horizontal {{
                height: 8px;
                border-radius: 4px;
                background: #d6dbe3;
            }}
            QSlider::sub-page:horizontal {{
                background: {color};
                border-radius: 4px;
            }}
            QSlider::handle:horizontal {{
                background: #ffffff;
                border: 2px solid {color};
                width: 18px;
                margin: -6px 0;
                border-radius: 9px;
            }}
            """
        )

    def title_bar_mouse_press(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_start_position = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def title_bar_mouse_move(self, event):
        if self.drag_start_position is not None and event.buttons() & Qt.MouseButton.LeftButton and not self.isMaximized():
            self.move(event.globalPosition().toPoint() - self.drag_start_position)
            event.accept()

    def title_bar_double_click(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.toggle_max_restore()

    def toggle_max_restore(self):
        if self.isMaximized():
            self.showNormal()
            self.max_button.setText("□")
        else:
            self.showMaximized()
            self.max_button.setText("❐")

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.KeyPress and self.isActiveWindow():
            if event.modifiers() in (Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.KeypadModifier):
                if self.handle_navigation_key(event.key()):
                    event.accept()
                    return True
        if watched is self:
            if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                edges = self.detect_resize_edges(event.globalPosition().toPoint())
                if edges:
                    self.is_resizing_window = True
                    self.resize_edges = edges
                    self.resize_start_position = event.globalPosition().toPoint()
                    self.resize_start_geometry = QRect(self.geometry())
                    event.accept()
                    return True
            if event.type() == QEvent.Type.MouseMove:
                global_pos = event.globalPosition().toPoint()
                if self.is_resizing_window and self.resize_start_position and self.resize_start_geometry:
                    self.resize_window_to(global_pos)
                    event.accept()
                    return True
                self.update_resize_cursor(self.detect_resize_edges(global_pos))
            if event.type() == QEvent.Type.MouseButtonRelease and self.is_resizing_window:
                self.is_resizing_window = False
                self.resize_edges = set()
                self.resize_start_position = None
                self.resize_start_geometry = None
                self.unsetCursor()
                event.accept()
                return True
        return super().eventFilter(watched, event)

    def detect_resize_edges(self, global_pos):
        if self.isMaximized() or self.isFullScreen():
            return set()
        rect = self.frameGeometry()
        border = self.resize_border_width
        edges = set()
        if abs(global_pos.x() - rect.left()) <= border:
            edges.add("left")
        elif abs(global_pos.x() - rect.right()) <= border:
            edges.add("right")
        if abs(global_pos.y() - rect.top()) <= border:
            edges.add("top")
        elif abs(global_pos.y() - rect.bottom()) <= border:
            edges.add("bottom")
        if not rect.adjusted(-border, -border, border, border).contains(global_pos):
            return set()
        return edges

    def update_resize_cursor(self, edges):
        if {"left", "top"}.issubset(edges) or {"right", "bottom"}.issubset(edges):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        elif {"right", "top"}.issubset(edges) or {"left", "bottom"}.issubset(edges):
            self.setCursor(Qt.CursorShape.SizeBDiagCursor)
        elif "left" in edges or "right" in edges:
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif "top" in edges or "bottom" in edges:
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        else:
            self.unsetCursor()

    def resize_window_to(self, global_pos):
        delta = global_pos - self.resize_start_position
        geometry = QRect(self.resize_start_geometry)
        min_width = 1
        min_height = 1
        if "left" in self.resize_edges:
            geometry.setLeft(min(geometry.left() + delta.x(), geometry.right() - min_width + 1))
        if "right" in self.resize_edges:
            geometry.setRight(max(geometry.right() + delta.x(), geometry.left() + min_width - 1))
        if "top" in self.resize_edges:
            geometry.setTop(min(geometry.top() + delta.y(), geometry.bottom() - min_height + 1))
        if "bottom" in self.resize_edges:
            geometry.setBottom(max(geometry.bottom() + delta.y(), geometry.top() + min_height - 1))
        self.setGeometry(geometry)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.toast_label.isVisible():
            self.position_toast()
        if self.current_mode == "image" and self.fit_to_window:
            self.update_image_view()

    def show_toast(self, message: str, duration_ms: int = 1200):
        self.toast_label.setText(message)
        self.toast_label.adjustSize()
        self.position_toast()
        self.toast_label.raise_()
        self.toast_label.show()
        self.toast_timer.start(duration_ms)

    def hide_toast(self):
        self.toast_label.hide()

    def position_toast(self):
        viewer_pos = self.viewer_stack.mapTo(self.central_root, self.viewer_stack.rect().topLeft())
        x = viewer_pos.x() + max(0, (self.viewer_stack.width() - self.toast_label.width()) // 2)
        y = viewer_pos.y() + max(0, (self.viewer_stack.height() - self.toast_label.height()) // 2)
        self.toast_label.move(x, y)

    def viewer_double_click(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.toggle_viewer_maximized()
            event.accept()

    def toggle_viewer_maximized(self):
        self.set_viewer_maximized(not self.is_viewer_maximized)

    def set_viewer_maximized(self, enabled: bool):
        self.is_viewer_maximized = enabled
        if enabled:
            self.normal_splitter_sizes = self.splitter.sizes()
        self.title_bar.setVisible(not enabled)
        self.file_label.setVisible(not enabled)
        self.video_progress_row.setVisible(not enabled and self.current_mode != "image")
        self.image_zoom_row.setVisible(not enabled and self.current_mode == "image")
        self.controls_container.setVisible(not enabled)
        self.secondary_container.setVisible(not enabled)
        self.filter_container.setVisible(not enabled)
        self.filter2_container.setVisible(not enabled)
        self.right_panel.setVisible(not enabled)
        self.statusBar().setVisible(not enabled)
        if enabled:
            self.splitter.setSizes([1, 0])
        elif self.normal_splitter_sizes:
            self.splitter.setSizes(self.normal_splitter_sizes)
        self.apply_window_border_style(fullscreen=enabled)
        if self.current_mode == "image" and self.fit_to_window:
            self.update_image_view()

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.exit_fullscreen()
            return
        if self.is_viewer_maximized:
            self.set_viewer_maximized(False)
        self.showFullScreen()
        self.apply_window_border_style(fullscreen=True)
        self.title_bar.hide()
        self.statusBar().hide()

    def exit_fullscreen(self):
        if self.is_viewer_maximized:
            self.set_viewer_maximized(False)
            return
        if self.isFullScreen():
            self.showNormal()
            self.title_bar.show()
            self.statusBar().show()
            self.apply_window_border_style(fullscreen=False)

    def closeEvent(self, event):
        self.video_timer.stop()
        self.slideshow_timer.stop()
        self.media_player.stop()
        super().closeEvent(event)

    @staticmethod
    def mode_for_path(path: Path) -> str:
        suffix = path.suffix.lower()
        if suffix in VIDEO_EXTS:
            return "video"
        if suffix in IMAGE_EXTS:
            return "image"
        return ""

    @staticmethod
    def format_time(ms: int) -> str:
        if ms is None or ms < 0:
            return "00:00"
        seconds = int(ms / 1000)
        minutes = seconds // 60
        seconds = seconds % 60
        hours = minutes // 60
        minutes = minutes % 60
        if hours:
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        return f"{minutes:02d}:{seconds:02d}"


def main():
    app = QApplication(sys.argv)
    window = MediaWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
