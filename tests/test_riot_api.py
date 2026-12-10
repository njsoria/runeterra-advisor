"""Integration tests for RiotLocalApiClient against the embedded MockRiotServer."""

from __future__ import annotations

from runeterra_advisor.mock_server import MockRiotServer
from runeterra_advisor.riot_api import RiotLocalApiClient


def test_client_polls_mock_server_and_advances() -> None:
    server = MockRiotServer(host="127.0.0.1", port=0)
    server.start()
    try:
        with RiotLocalApiClient(base_url=server.base_url) as client:
            decklist, rects, result = client.poll_all()
            assert rects.GameState == "InProgress"
            assert rects.PlayerName == "Nate"
            assert decklist.DeckCode is not None
            assert decklist.CardsInDeck is not None
            assert sum(decklist.CardsInDeck.values()) == 40
            assert result is not None
            assert result.LocalPlayerWon is True

            # Advance through all frames until Menus
            for _ in range(3):
                server.advance_phase()
            decklist_end, rects_end, _ = client.poll_all()
            assert rects_end.GameState == "Menus"
            assert decklist_end.DeckCode is None
    finally:
        server.stop()
