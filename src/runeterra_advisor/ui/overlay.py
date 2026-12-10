"""PySide6 frameless, translucent, always-on-top tactical overlay for Legends of Runeterra."""

from __future__ import annotations

import html
from typing import Literal

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QKeySequence, QMouseEvent, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSizeGrip,
    QSlider,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from runeterra_advisor.advisor import GeminiAdvisor
from runeterra_advisor.capture import (
    WindowInfo,
    compute_frame_diff,
    find_preferred_window,
    list_windows,
)
from runeterra_advisor.config import AppConfig
from runeterra_advisor.ddragon import CardCatalog
from runeterra_advisor.deck_code import DeckCodeError
from runeterra_advisor.game_tracker import GameTracker
from runeterra_advisor.mock_server import MockRiotServer
from runeterra_advisor.models import GameSnapshot, TacticalAdvice
from runeterra_advisor.ui.workers import (
    AdviceWorker,
    CaptureCheckWorker,
    DDragonSyncWorker,
    LocalApiPollWorker,
)

OVERLAY_STYLESHEET = """
QFrame#RootContainer {
    background-color: rgba(14, 19, 30, 232);
    border: 1px solid rgba(200, 155, 60, 145);
    border-radius: 12px;
}
QLabel {
    color: #EAE4D3;
    font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", sans-serif;
    font-size: 12px;
}
QLabel#TitleLabel {
    color: #F0E6D2;
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 0.4px;
}
QLabel#StatusPill {
    background-color: rgba(10, 200, 185, 45);
    color: #7BF2E8;
    border: 1px solid rgba(10, 200, 185, 110);
    border-radius: 9px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 600;
}
QLabel#SectionHeader {
    color: #C89B3C;
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
}
QPushButton {
    background-color: rgba(34, 43, 62, 220);
    color: #F0E6D2;
    border: 1px solid rgba(200, 155, 60, 90);
    border-radius: 6px;
    padding: 5px 10px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: rgba(48, 60, 86, 240);
    border-color: #C89B3C;
}
QPushButton#PrimaryBtn {
    background-color: #C89B3C;
    color: #0E131E;
    border: 1px solid #E5C168;
    font-weight: 700;
}
QPushButton#PrimaryBtn:hover {
    background-color: #DEB352;
}
QPushButton#PrimaryBtn:disabled {
    background-color: rgba(140, 115, 60, 110);
    color: rgba(230, 220, 200, 120);
}
QPushButton#IconBtn {
    background-color: transparent;
    border: none;
    color: #B9B2A1;
    padding: 2px 6px;
    font-size: 14px;
    font-weight: 700;
}
QPushButton#IconBtn:hover {
    color: #FFFFFF;
}
QComboBox, QLineEdit {
    background-color: rgba(22, 29, 44, 235);
    color: #F0E6D2;
    border: 1px solid rgba(130, 145, 175, 90);
    border-radius: 6px;
    padding: 4px 8px;
    font-size: 12px;
}
QTabWidget::pane {
    border: none;
    background: transparent;
}
QTabBar::tab {
    background: rgba(24, 31, 46, 180);
    color: #A9A292;
    padding: 6px 12px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    margin-right: 3px;
    font-size: 12px;
    font-weight: 600;
}
QTabBar::tab:selected {
    background: rgba(200, 155, 60, 45);
    color: #F0E6D2;
    border-bottom: 2px solid #C89B3C;
}
QTextBrowser, QListWidget {
    background-color: rgba(10, 14, 22, 205);
    color: #EAE4D3;
    border: 1px solid rgba(120, 135, 165, 65);
    border-radius: 8px;
    padding: 6px;
    font-size: 12px;
}
QListWidget::item {
    padding: 4px 6px;
    border-radius: 4px;
}
QListWidget::item:hover {
    background-color: rgba(200, 155, 60, 40);
}
QCheckBox {
    color: #EAE4D3;
    font-size: 12px;
}
"""


class OverlayWindow(QWidget):
    """Floating translucent HUD for real-time Legends of Runeterra coaching."""

    def __init__(self, config: AppConfig, start_mock: bool = False) -> None:
        super().__init__()
        self.config = config
        if start_mock:
            self.config.capture_mode = "mock"

        self.catalog = CardCatalog(cache_dir=config.cache_dir, locale=config.ddragon_locale)
        self.tracker = GameTracker(catalog=self.catalog)
        self.advisor = GeminiAdvisor(
            api_key=config.gemini_api_key, model=config.gemini_model
        )
        self.mock_server: MockRiotServer | None = None

        self._drag_offset: QPoint | None = None
        self._collapsed = False
        self._expanded_height = 610
        self._windows: list[WindowInfo] = []
        self._last_snapshot: GameSnapshot = self.tracker.build_vision_snapshot()
        self._last_watched_png: bytes | None = None

        self._advice_worker: AdviceWorker | None = None
        self._poll_worker: LocalApiPollWorker | None = None
        self._capture_worker: CaptureCheckWorker | None = None
        self._ddragon_worker: DDragonSyncWorker | None = None

        self._configure_window_flags()
        self._build_ui()
        self._setup_timers()
        self._setup_shortcuts()

        # Apply initial mode
        self._apply_mode(self.config.capture_mode)

    def _configure_window_flags(self) -> None:
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window
        if self.config.always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowTitle("Runeterra Advisor")
        self.setWindowOpacity(self.config.overlay_opacity)
        self.resize(395, self._expanded_height)
        self.setMinimumSize(320, 64)

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)

        self.root_frame = QFrame()
        self.root_frame.setObjectName("RootContainer")
        self.root_frame.setStyleSheet(OVERLAY_STYLESHEET)
        outer.addWidget(self.root_frame)

        root_layout = QVBoxLayout(self.root_frame)
        root_layout.setContentsMargins(12, 10, 12, 10)
        root_layout.setSpacing(8)

        # --- Title bar ---
        title_row = QHBoxLayout()
        title_row.setSpacing(6)

        self.title_label = QLabel("RUNETERRA ADVISOR")
        self.title_label.setObjectName("TitleLabel")
        title_row.addWidget(self.title_label)

        self.status_pill = QLabel("Ready")
        self.status_pill.setObjectName("StatusPill")
        title_row.addWidget(self.status_pill)
        title_row.addStretch(1)

        self.collapse_btn = QPushButton("—")
        self.collapse_btn.setObjectName("IconBtn")
        self.collapse_btn.setToolTip("Collapse / Expand HUD")
        self.collapse_btn.clicked.connect(self._toggle_collapse)
        title_row.addWidget(self.collapse_btn)

        close_btn = QPushButton("×")
        close_btn.setObjectName("IconBtn")
        close_btn.setToolTip("Quit Runeterra Advisor")
        close_btn.clicked.connect(self.close)
        title_row.addWidget(close_btn)

        root_layout.addLayout(title_row)

        # --- Collapsible body ---
        self.body_widget = QWidget()
        body_layout = QVBoxLayout(self.body_widget)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(8)
        root_layout.addWidget(self.body_widget, stretch=1)

        self.tabs = QTabWidget()
        body_layout.addWidget(self.tabs, stretch=1)

        self._build_coach_tab()
        self._build_deck_tab()
        self._build_settings_tab()

        # Bottom status + resize grip
        footer_row = QHBoxLayout()
        footer_row.setContentsMargins(0, 0, 0, 0)
        self.footer_label = QLabel("Read-only AI coach • Manual play only")
        self.footer_label.setStyleSheet("color: #8D8B82; font-size: 10px;")
        footer_row.addWidget(self.footer_label)
        footer_row.addStretch(1)
        footer_row.addWidget(QSizeGrip(self))
        body_layout.addLayout(footer_row)

    def _build_coach_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(2, 8, 2, 2)
        layout.setSpacing(8)

        # Source mode selector
        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel("Source:"))
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("iPhone Mirroring (Vision)", "vision")
        self.mode_combo.addItem("Riot Local API (21337)", "local_api")
        self.mode_combo.addItem("Mock Simulator (Demo)", "mock")
        idx = self.mode_combo.findData(self.config.capture_mode)
        if idx >= 0:
            self.mode_combo.setCurrentIndex(idx)
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        mode_row.addWidget(self.mode_combo, stretch=1)
        layout.addLayout(mode_row)

        # Vision window picker controls
        self.vision_controls = QWidget()
        v_layout = QVBoxLayout(self.vision_controls)
        v_layout.setContentsMargins(0, 0, 0, 0)
        v_layout.setSpacing(6)

        win_row = QHBoxLayout()
        self.window_combo = QComboBox()
        win_row.addWidget(self.window_combo, stretch=1)
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.refresh_windows)
        win_row.addWidget(refresh_btn)
        v_layout.addLayout(win_row)

        self.auto_watch_check = QCheckBox("Auto-analyze when board changes")
        self.auto_watch_check.toggled.connect(self._on_auto_watch_toggled)
        v_layout.addWidget(self.auto_watch_check)
        layout.addWidget(self.vision_controls)

        # Mock simulator controls
        self.mock_controls = QWidget()
        m_layout = QHBoxLayout(self.mock_controls)
        m_layout.setContentsMargins(0, 0, 0, 0)
        self.mock_phase_label = QLabel("Mock server stopped")
        m_layout.addWidget(self.mock_phase_label, stretch=1)
        self.mock_next_btn = QPushButton("Next Turn →")
        self.mock_next_btn.clicked.connect(self._advance_mock_phase)
        m_layout.addWidget(self.mock_next_btn)
        layout.addWidget(self.mock_controls)

        # Optional quick prompt + Analyze Now button
        action_row = QHBoxLayout()
        self.question_input = QLineEdit()
        self.question_input.setPlaceholderText("Optional: e.g. Open attack or develop?")
        self.question_input.returnPressed.connect(self.trigger_analysis)
        action_row.addWidget(self.question_input, stretch=1)

        self.analyze_btn = QPushButton("Analyze Now")
        self.analyze_btn.setObjectName("PrimaryBtn")
        self.analyze_btn.setToolTip("Capture & analyze current state (Cmd+Shift+A)")
        self.analyze_btn.clicked.connect(self.trigger_analysis)
        action_row.addWidget(self.analyze_btn)
        layout.addLayout(action_row)

        # Compact detected state strip
        self.state_strip = QLabel("Waiting for capture or Riot Local API...")
        self.state_strip.setWordWrap(True)
        self.state_strip.setStyleSheet(
            "background-color: rgba(25, 34, 52, 200); border-radius: 6px; "
            "padding: 6px 8px; color: #BFD0E8; font-size: 11px;"
        )
        layout.addWidget(self.state_strip)

        # Advice display
        self.advice_browser = QTextBrowser()
        self.advice_browser.setOpenExternalLinks(True)
        self.advice_browser.setHtml(self._welcome_html())
        layout.addWidget(self.advice_browser, stretch=1)

        self.tabs.addTab(tab, "Coach")

    def _build_deck_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(2, 8, 2, 2)
        layout.setSpacing(8)

        paste_row = QHBoxLayout()
        self.deck_code_input = QLineEdit()
        self.deck_code_input.setPlaceholderText("Paste LoR Deck Code (e.g. CECAEA...)")
        paste_row.addWidget(self.deck_code_input, stretch=1)

        load_btn = QPushButton("Load")
        load_btn.setObjectName("PrimaryBtn")
        load_btn.clicked.connect(self._on_load_deck_code)
        paste_row.addWidget(load_btn)
        layout.addLayout(paste_row)

        meta_row = QHBoxLayout()
        self.deck_summary_label = QLabel("No deck loaded")
        meta_row.addWidget(self.deck_summary_label, stretch=1)

        reset_btn = QPushButton("Reset Draws")
        reset_btn.clicked.connect(self._on_reset_draws)
        meta_row.addWidget(reset_btn)
        layout.addLayout(meta_row)

        hint = QLabel("Tip: Click a card to mark 1 copy drawn (right-click via Reset to clear).")
        hint.setStyleSheet("color: #9A988E; font-size: 10px;")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.deck_list = QListWidget()
        self.deck_list.itemClicked.connect(self._on_deck_item_clicked)
        layout.addWidget(self.deck_list, stretch=1)

        self.tabs.addTab(tab, "Deck")

    def _build_settings_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(2, 8, 2, 2)
        layout.setSpacing(8)

        # Gemini settings
        hdr_ai = QLabel("Gemini API")
        hdr_ai.setObjectName("SectionHeader")
        layout.addWidget(hdr_ai)

        self.api_key_input = QLineEdit(self.config.gemini_api_key)
        self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_input.setPlaceholderText("GEMINI_API_KEY (from Google AI Studio)")
        layout.addWidget(self.api_key_input)

        model_row = QHBoxLayout()
        model_row.addWidget(QLabel("Model:"))
        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        for m in ("gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"):
            self.model_combo.addItem(m)
        self.model_combo.setCurrentText(self.config.gemini_model)
        model_row.addWidget(self.model_combo, stretch=1)
        save_ai_btn = QPushButton("Apply")
        save_ai_btn.clicked.connect(self._apply_ai_settings)
        model_row.addWidget(save_ai_btn)
        layout.addLayout(model_row)

        # Riot Local API & Data Dragon
        hdr_riot = QLabel("Riot Local API & Data Dragon")
        hdr_riot.setObjectName("SectionHeader")
        layout.addWidget(hdr_riot)

        self.api_url_input = QLineEdit(self.config.lor_api_base_url)
        self.api_url_input.setPlaceholderText("http://127.0.0.1:21337")
        layout.addWidget(self.api_url_input)

        dd_row = QHBoxLayout()
        self.ddragon_label = QLabel(f"Indexed cards: {len(self.catalog)}")
        dd_row.addWidget(self.ddragon_label, stretch=1)
        self.sync_dd_btn = QPushButton("Sync Data Dragon")
        self.sync_dd_btn.clicked.connect(self._start_ddragon_sync)
        dd_row.addWidget(self.sync_dd_btn)
        layout.addLayout(dd_row)

        # Overlay preferences
        hdr_hud = QLabel("Overlay Display")
        hdr_hud.setObjectName("SectionHeader")
        layout.addWidget(hdr_hud)

        opacity_row = QHBoxLayout()
        opacity_row.addWidget(QLabel("Opacity:"))
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(55, 100)
        self.opacity_slider.setValue(int(self.config.overlay_opacity * 100))
        self.opacity_slider.valueChanged.connect(
            lambda val: self.setWindowOpacity(val / 100.0)
        )
        opacity_row.addWidget(self.opacity_slider, stretch=1)
        layout.addLayout(opacity_row)

        self.top_check = QCheckBox("Keep overlay always on top")
        self.top_check.setChecked(self.config.always_on_top)
        self.top_check.toggled.connect(self._toggle_always_on_top)
        layout.addWidget(self.top_check)

        layout.addStretch(1)
        self.tabs.addTab(tab, "Settings")

    def _setup_timers(self) -> None:
        self.api_timer = QTimer(self)
        self.api_timer.setInterval(self.config.poll_interval_ms)
        self.api_timer.timeout.connect(self._poll_local_api)

        self.vision_timer = QTimer(self)
        self.vision_timer.setInterval(self.config.vision_watch_interval_ms)
        self.vision_timer.timeout.connect(self._watch_vision_frame)

    def _setup_shortcuts(self) -> None:
        analyze_sc = QShortcut(QKeySequence("Ctrl+Shift+A"), self)
        analyze_sc.activated.connect(self.trigger_analysis)

    # --- Window Drag & Collapse ---

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self._drag_offset = None
        event.accept()

    def _toggle_collapse(self) -> None:
        self._collapsed = not self._collapsed
        if self._collapsed:
            self._expanded_height = self.height()
            self.body_widget.hide()
            self.collapse_btn.setText("+")
            self.resize(self.width(), 54)
        else:
            self.body_widget.show()
            self.collapse_btn.setText("—")
            self.resize(self.width(), self._expanded_height)

    def _toggle_always_on_top(self, checked: bool) -> None:
        self.config.always_on_top = checked
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, checked)
        self.show()

    # --- Source Mode Management ---

    def _on_mode_changed(self) -> None:
        mode = str(self.mode_combo.currentData())
        self._apply_mode(mode)

    def _apply_mode(self, mode: str) -> None:
        self.config.capture_mode = mode
        self.api_timer.stop()
        self.vision_timer.stop()
        self._stop_mock_server()

        is_vision = mode == "vision"
        is_mock = mode == "mock"
        self.vision_controls.setVisible(is_vision)
        self.mock_controls.setVisible(is_mock)

        if is_vision:
            self.refresh_windows()
            self._last_snapshot = self.tracker.build_vision_snapshot()
            self._update_deck_view()
            self._set_status("Vision Ready")
            self.state_strip.setText(
                "macOS iPhone Mirroring mode: select the mirrored window & click Analyze Now."
            )
            if self.auto_watch_check.isChecked():
                self.vision_timer.start()
        elif is_mock:
            self._start_mock_server()
            self._set_status("Mock Active")
            self.api_timer.start()
            self._poll_local_api()
        else:
            self._set_status("Polling 21337")
            self.api_timer.start()
            self._poll_local_api()

    def _start_mock_server(self) -> None:
        self.mock_server = MockRiotServer(host="127.0.0.1", port=0)
        self.mock_server.start()
        self.mock_phase_label.setText(self.mock_server.current_label())

    def _stop_mock_server(self) -> None:
        if self.mock_server is not None:
            self.mock_server.stop()
            self.mock_server = None

    def _advance_mock_phase(self) -> None:
        if self.mock_server is not None:
            label = self.mock_server.advance_phase()
            self.mock_phase_label.setText(label)
            self._poll_local_api()

    def refresh_windows(self) -> None:
        self._windows = list_windows()
        self.window_combo.clear()
        if not self._windows:
            self.window_combo.addItem("No capturable windows detected (check permissions)", None)
            return

        preferred = find_preferred_window(self._windows, self.config.preferred_window_name)
        selected_idx = 0
        for i, win in enumerate(self._windows):
            self.window_combo.addItem(win.display_label, win.window_id)
            if preferred is not None and win.window_id == preferred.window_id:
                selected_idx = i
        self.window_combo.setCurrentIndex(selected_idx)

    # --- Local API Polling ---

    def _active_api_url(self) -> str:
        if self.config.capture_mode == "mock" and self.mock_server is not None:
            return self.mock_server.base_url
        return self.api_url_input.text().strip().rstrip("/") or self.config.lor_api_base_url

    def _poll_local_api(self) -> None:
        if self._poll_worker is not None and self._poll_worker.isRunning():
            return
        self._poll_worker = LocalApiPollWorker(base_url=self._active_api_url())
        self._poll_worker.polled.connect(self._on_api_polled)
        self._poll_worker.failed.connect(self._on_api_poll_failed)
        self._poll_worker.start()

    def _on_api_polled(self, decklist: object, rects: object, result: object) -> None:
        source: Literal["local_api", "mock"] = (
            "mock" if self.config.capture_mode == "mock" else "local_api"
        )
        snapshot = self.tracker.update_from_local_api(
            decklist=decklist,  # type: ignore[arg-type]
            rects=rects,  # type: ignore[arg-type]
            result=result,  # type: ignore[arg-type]
            source=source,
        )
        self._last_snapshot = snapshot
        self._set_status(snapshot.game_state)
        self._update_state_strip_from_snapshot(snapshot)
        self._update_deck_view()

    def _on_api_poll_failed(self, error: str) -> None:
        self._set_status("API Offline")
        self.state_strip.setText(
            f"Waiting for LoR Local API ({self._active_api_url()}). "
            "On macOS with iPhone Mirroring, switch Source to Vision mode."
        )

    # --- Vision Auto-Watch & Manual Analysis ---

    def _on_auto_watch_toggled(self, checked: bool) -> None:
        if checked and self.config.capture_mode == "vision":
            self._last_watched_png = None
            self.vision_timer.start()
            self._set_status("Watching")
        else:
            self.vision_timer.stop()
            if self.config.capture_mode == "vision":
                self._set_status("Vision Ready")

    def _watch_vision_frame(self) -> None:
        if self._advice_worker and self._advice_worker.isRunning():
            return
        if self._capture_worker and self._capture_worker.isRunning():
            return
        window_id = self.window_combo.currentData()
        if window_id is None:
            return
        self._capture_worker = CaptureCheckWorker(int(window_id))
        self._capture_worker.captured.connect(self._on_watch_frame_captured)
        self._capture_worker.failed.connect(lambda err: self._set_status("Capture Err"))
        self._capture_worker.start()

    def _on_watch_frame_captured(self, png_bytes: bytes) -> None:
        if self._last_watched_png is None:
            self._last_watched_png = png_bytes
            self._run_advice(screenshot_png=png_bytes)
            return
        diff = compute_frame_diff(self._last_watched_png, png_bytes)
        if diff >= self.config.vision_change_threshold:
            self._last_watched_png = png_bytes
            self._run_advice(screenshot_png=png_bytes)

    def trigger_analysis(self) -> None:
        if self._advice_worker is not None and self._advice_worker.isRunning():
            return
        if self.config.capture_mode == "vision":
            self._last_snapshot = self.tracker.build_vision_snapshot()
            window_id = self.window_combo.currentData()
            if window_id is None:
                self.advice_browser.setHtml(
                    "<p style='color:#F3A683;'>No window selected. Open <b>iPhone Mirroring</b>, "
                    "grant Screen Recording permission to Terminal/Python, and click <b>Refresh</b>.</p>"
                )
                return
            self._run_advice(window_id=int(window_id))
        else:
            self._run_advice(window_id=None)

    def _run_advice(
        self, window_id: int | None = None, screenshot_png: bytes | None = None
    ) -> None:
        self.analyze_btn.setEnabled(False)
        self.analyze_btn.setText("Analyzing...")
        self._set_status("Analyzing")

        self._advice_worker = AdviceWorker(
            advisor=self.advisor,
            snapshot=self._last_snapshot,
            window_id=window_id,
            screenshot_png=screenshot_png,
            user_question=self.question_input.text(),
        )
        self._advice_worker.finished_advice.connect(self._on_advice_ready)
        self._advice_worker.failed.connect(self._on_advice_failed)
        self._advice_worker.start()

    def _on_advice_ready(self, advice: TacticalAdvice, png_bytes: object) -> None:
        self.analyze_btn.setEnabled(True)
        self.analyze_btn.setText("Analyze Now")
        self._set_status("Advised")
        if isinstance(png_bytes, bytes):
            self._last_watched_png = png_bytes
        self._render_advice(advice)

    def _on_advice_failed(self, error_msg: str) -> None:
        self.analyze_btn.setEnabled(True)
        self.analyze_btn.setText("Analyze Now")
        self._set_status("Error")
        safe_err = html.escape(error_msg)
        self.advice_browser.setHtml(
            f"<p style='color:#FF8B8B;'><b>Analysis Error</b></p><p>{safe_err}</p>"
        )

    # --- Deck Management ---

    def _on_load_deck_code(self) -> None:
        code = self.deck_code_input.text().strip()
        try:
            self.tracker.load_deck_code(code)
            self._last_snapshot = self.tracker.build_vision_snapshot()
            self._update_deck_view()
        except DeckCodeError as exc:
            self.deck_summary_label.setText(f"Invalid deck code: {exc}")

    def _on_reset_draws(self) -> None:
        self.tracker.reset_drawn()
        self._last_snapshot = self.tracker.build_vision_snapshot()
        self._update_deck_view()

    def _on_deck_item_clicked(self, item: QListWidgetItem) -> None:
        card_code = item.data(Qt.ItemDataRole.UserRole)
        if card_code:
            self.tracker.mark_card_drawn(str(card_code), delta=1)
            self._last_snapshot = self.tracker.build_vision_snapshot()
            self._update_deck_view()

    def _update_deck_view(self) -> None:
        entries, total_remaining = self.tracker.build_deck_entries()
        self.deck_list.clear()
        if not entries:
            self.deck_summary_label.setText("No deck loaded — paste a LoR deck code above")
            return
        total_cards = sum(e.total_count for e in entries)
        self.deck_summary_label.setText(f"{total_remaining} / {total_cards} cards remaining")
        for entry in entries:
            text = (
                f"[{entry.cost}] {entry.name:<22} "
                f"{entry.remaining_count}/{entry.total_count}  ({entry.draw_chance_pct:4.1f}%)"
            )
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, entry.card_code)
            if entry.remaining_count == 0:
                item.setForeground(Qt.GlobalColor.gray)
            self.deck_list.addItem(item)

    # --- Settings Actions ---

    def _apply_ai_settings(self) -> None:
        self.config.gemini_api_key = self.api_key_input.text().strip()
        self.config.gemini_model = self.model_combo.currentText().strip() or "gemini-2.5-flash"
        self.advisor.configure(self.config.gemini_api_key, self.config.gemini_model)
        self._set_status("AI Updated")

    def _start_ddragon_sync(self) -> None:
        if self._ddragon_worker is not None and self._ddragon_worker.isRunning():
            return
        self.sync_dd_btn.setEnabled(False)
        self.ddragon_label.setText("Syncing Data Dragon...")
        self._ddragon_worker = DDragonSyncWorker(self.catalog)
        self._ddragon_worker.progress.connect(self.ddragon_label.setText)
        self._ddragon_worker.completed.connect(self._on_ddragon_synced)
        self._ddragon_worker.failed.connect(self._on_ddragon_failed)
        self._ddragon_worker.start()

    def _on_ddragon_synced(self, loaded: int) -> None:
        self.sync_dd_btn.setEnabled(True)
        self.ddragon_label.setText(f"Indexed cards: {len(self.catalog)} (+{loaded} synced)")
        self._update_deck_view()

    def _on_ddragon_failed(self, err: str) -> None:
        self.sync_dd_btn.setEnabled(True)
        self.ddragon_label.setText(f"Sync failed: {err}")

    # --- Rendering Helpers ---

    def _set_status(self, text: str) -> None:
        self.status_pill.setText(text)

    def _update_state_strip_from_snapshot(self, snap: GameSnapshot) -> None:
        hand = ", ".join(c.name for c in snap.local_hand) or "—"
        ally = ", ".join(c.name for c in snap.local_board) or "—"
        opp = ", ".join(c.name for c in snap.opponent_board) or "—"
        self.state_strip.setText(
            f"State: {snap.game_state} | Deck: {snap.cards_remaining} left\n"
            f"Hand: {hand}\nBoard: {ally}  vs  {opp}"
        )

    def _render_advice(self, advice: TacticalAdvice) -> None:
        st = advice.detected_state
        meta_bits: list[str] = [f"Phase: {st.phase}"]
        if st.player_nexus_hp is not None or st.opponent_nexus_hp is not None:
            meta_bits.append(
                f"Nexus: {st.player_nexus_hp or '?'} vs {st.opponent_nexus_hp or '?'}"
            )
        if st.player_mana:
            meta_bits.append(f"Mana: {st.player_mana}")
        if st.has_attack_token is not None:
            meta_bits.append("Attack Token" if st.has_attack_token else "Defending")
        self.state_strip.setText("  •  ".join(meta_bits))

        steps_html = "".join(
            f"<li style='margin-bottom:4px;'>{html.escape(step)}</li>"
            for step in advice.play_steps
        )
        watch_html = "".join(
            f"<li style='color:#F6B98E;'>{html.escape(item)}</li>"
            for item in advice.watch_out_for
        )

        alt_block = ""
        if advice.alternative_line:
            alt_block = (
                "<p style='margin-top:8px;'><b style='color:#8ECAE6;'>Alternative:</b> "
                f"{html.escape(advice.alternative_line)}</p>"
            )

        body = f"""
        <div style='line-height:1.4;'>
          <div style='color:#F0E6D2; font-size:14px; font-weight:700; margin-bottom:6px;'>
            {html.escape(advice.headline)}
          </div>
          <div style='color:#7BF2E8; font-size:11px; margin-bottom:8px;'>
            Confidence: {html.escape(advice.confidence.upper())}
          </div>
          <ol style='margin:0 0 8px 18px; padding:0;'>{steps_html}</ol>
          <p style='color:#D2CEC2; margin:6px 0;'>{html.escape(advice.reasoning)}</p>
          {"<p style='margin:8px 0 3px 0; color:#F6B98E; font-weight:700;'>Watch Out For</p><ul style='margin:0 0 6px 18px; padding:0;'>" + watch_html + "</ul>" if watch_html else ""}
          {alt_block}
        </div>
        """
        self.advice_browser.setHtml(body)

    def _welcome_html(self) -> str:
        return """
        <div style='line-height:1.45; color:#D5D0C4;'>
          <p><b style='color:#C89B3C;'>Welcome to Runeterra Advisor</b></p>
          <p><b>macOS + iPhone Mirroring:</b></p>
          <ol style='margin:0 0 8px 18px; padding:0;'>
            <li>Open Legends of Runeterra in <b>iPhone Mirroring</b>.</li>
            <li>Paste your LoR Deck Code in the <b>Deck</b> tab (optional, boosts draw math).</li>
            <li>Add your <code>GEMINI_API_KEY</code> in <b>Settings</b> or <code>.env</code>.</li>
            <li>Click <b>Analyze Now</b> (or enable <b>Auto-analyze</b>).</li>
          </ol>
          <p><b>No game open yet?</b> Switch <b>Source</b> to <b>Mock Simulator (Demo)</b> above
          to step through a scripted match right now.</p>
        </div>
        """

    def closeEvent(self, event) -> None:  # noqa: N802
        self.api_timer.stop()
        self.vision_timer.stop()
        self._stop_mock_server()
        super().closeEvent(event)
