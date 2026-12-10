"""Strictly read-only HTTP client for Riot's official LoR Local Game Client API (port 21337)."""

from __future__ import annotations

import httpx

from runeterra_advisor.models import GameResult, PositionalRectangles, StaticDecklist


class RiotApiUnavailableError(ConnectionError):
    """Raised when the LoR Local Game Client API is unreachable."""


class RiotLocalApiClient:
    """Read-only client for Riot's official Legends of Runeterra local endpoints."""

    def __init__(self, base_url: str = "http://127.0.0.1:21337", timeout: float = 1.5) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._client = httpx.Client(base_url=self.base_url, timeout=self.timeout)

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> RiotLocalApiClient:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def _get_json(self, path: str) -> dict[str, object]:
        try:
            response = self._client.get(path)
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict):
                raise RiotApiUnavailableError(f"Unexpected payload from {path}")
            return payload
        except httpx.HTTPError as exc:
            raise RiotApiUnavailableError(
                f"Unable to reach LoR Local API at {self.base_url}{path}: {exc}"
            ) from exc

    def get_static_decklist(self) -> StaticDecklist:
        """Fetch GET /static-decklist."""
        return StaticDecklist.model_validate(self._get_json("/static-decklist"))

    def get_positional_rectangles(self) -> PositionalRectangles:
        """Fetch GET /positional-rectangles."""
        return PositionalRectangles.model_validate(self._get_json("/positional-rectangles"))

    def get_game_result(self) -> GameResult:
        """Fetch GET /game-result."""
        return GameResult.model_validate(self._get_json("/game-result"))

    def poll_all(
        self,
    ) -> tuple[StaticDecklist, PositionalRectangles, GameResult | None]:
        """Poll decklist, positional rectangles, and latest game result in one cycle."""
        rects = self.get_positional_rectangles()
        decklist = self.get_static_decklist()
        try:
            result: GameResult | None = self.get_game_result()
        except RiotApiUnavailableError:
            result = None
        return decklist, rects, result
