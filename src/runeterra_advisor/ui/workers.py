"""Background Qt worker threads so capture, API polling, and Gemini calls never block the UI."""

from __future__ import annotations

from PySide6.QtCore import QThread, Signal

from runeterra_advisor.advisor import GeminiAdvisor
from runeterra_advisor.capture import capture_window_png
from runeterra_advisor.ddragon import CardCatalog
from runeterra_advisor.models import GameSnapshot, TacticalAdvice
from runeterra_advisor.riot_api import RiotLocalApiClient


class AdviceWorker(QThread):
    """Captures an optional window frame and requests tactical advice from Gemini."""

    finished_advice = Signal(object, object)  # (TacticalAdvice, bytes | None)
    failed = Signal(str)

    def __init__(
        self,
        advisor: GeminiAdvisor,
        snapshot: GameSnapshot,
        window_id: int | None = None,
        screenshot_png: bytes | None = None,
        user_question: str = "",
    ) -> None:
        super().__init__()
        self._advisor = advisor
        self._snapshot = snapshot
        self._window_id = window_id
        self._screenshot_png = screenshot_png
        self._user_question = user_question

    def run(self) -> None:
        try:
            png_bytes = self._screenshot_png
            if png_bytes is None and self._window_id is not None:
                png_bytes = capture_window_png(self._window_id)
            advice = self._advisor.advise(
                snapshot=self._snapshot,
                screenshot_png=png_bytes,
                user_question=self._user_question,
            )
            self.finished_advice.emit(advice, png_bytes)
        except Exception as exc:
            self.failed.emit(str(exc))


class CaptureCheckWorker(QThread):
    """Captures one window screenshot off-thread for Auto-Watch change detection."""

    captured = Signal(bytes)
    failed = Signal(str)

    def __init__(self, window_id: int) -> None:
        super().__init__()
        self._window_id = window_id

    def run(self) -> None:
        try:
            png = capture_window_png(self._window_id)
            self.captured.emit(png)
        except Exception as exc:
            self.failed.emit(str(exc))


class LocalApiPollWorker(QThread):
    """Performs one non-blocking poll cycle against Riot's Local Game Client API."""

    polled = Signal(object, object, object)  # (StaticDecklist, PositionalRectangles, GameResult|None)
    failed = Signal(str)

    def __init__(self, base_url: str) -> None:
        super().__init__()
        self._base_url = base_url

    def run(self) -> None:
        try:
            with RiotLocalApiClient(base_url=self._base_url, timeout=1.5) as client:
                decklist, rects, result = client.poll_all()
            self.polled.emit(decklist, rects, result)
        except Exception as exc:
            self.failed.emit(str(exc))


class DDragonSyncWorker(QThread):
    """Downloads official Riot Data Dragon card JSON bundles in the background."""

    progress = Signal(str)
    completed = Signal(int)
    failed = Signal(str)

    def __init__(self, catalog: CardCatalog) -> None:
        super().__init__()
        self._catalog = catalog

    def run(self) -> None:
        try:
            count = self._catalog.sync_from_ddragon(
                progress_cb=lambda msg: self.progress.emit(msg)
            )
            self.completed.emit(count)
        except Exception as exc:
            self.failed.emit(str(exc))
