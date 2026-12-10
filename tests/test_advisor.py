"""Tests for GeminiAdvisor prompt formatting and offline fallback."""

from __future__ import annotations

from runeterra_advisor.advisor import (
    GeminiAdvisor,
    format_snapshot_context,
    offline_heuristic_advice,
)
from runeterra_advisor.models import DeckEntry, GameSnapshot, TrackedBoardCard


def _sample_snapshot() -> GameSnapshot:
    return GameSnapshot(
        source="mock",
        game_state="InProgress",
        player_name="Nate",
        opponent_name="ShadowBot",
        cards_remaining=36,
        local_hand=[
            TrackedBoardCard(
                card_id=1,
                card_code="01DE045",
                name="Cithria of Cloudfield",
                cost=1,
                local_player=True,
                zone="hand",
                summary="Cithria of Cloudfield (1 mana, 2/2)",
            ),
            TrackedBoardCard(
                card_id=2,
                card_code="01DE012",
                name="Garen",
                cost=5,
                local_player=True,
                zone="hand",
                summary="Garen (5 mana, 5/5, Regeneration)",
            ),
        ],
        opponent_board=[
            TrackedBoardCard(
                card_id=10,
                card_code="01SI053",
                name="Elise",
                cost=2,
                local_player=False,
                zone="board_backrow",
                summary="Elise (2 mana, 2/3, Fearsome)",
            )
        ],
        deck_entries=[
            DeckEntry(
                card_code="01DE022",
                name="Single Combat",
                cost=2,
                card_type="Spell",
                total_count=3,
                remaining_count=3,
                draw_chance_pct=8.3,
            )
        ],
    )


def test_format_snapshot_context_includes_key_sections() -> None:
    ctx = format_snapshot_context(_sample_snapshot())
    assert "Cithria of Cloudfield" in ctx
    assert "Elise" in ctx
    assert "Single Combat" in ctx
    assert "8.3% draw" in ctx


def test_offline_heuristic_when_no_api_key() -> None:
    advisor = GeminiAdvisor(api_key="")
    assert not advisor.is_configured
    advice = advisor.advise(_sample_snapshot())
    assert "Cithria of Cloudfield" in advice.headline
    assert advice.confidence == "low"
    assert len(advice.play_steps) >= 2


def test_offline_heuristic_in_menus() -> None:
    snap = GameSnapshot(source="local_api", game_state="Menus")
    advice = offline_heuristic_advice(snap)
    assert "Waiting" in advice.headline
