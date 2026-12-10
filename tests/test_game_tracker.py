"""Tests for GameTracker zone inference, seen-card tracking, and draw probabilities."""

from __future__ import annotations

from pathlib import Path

from runeterra_advisor.ddragon import CardCatalog
from runeterra_advisor.deck_code import encode_deck_code
from runeterra_advisor.game_tracker import GameTracker, infer_card_zone
from runeterra_advisor.models import CardRectangle, PositionalRectangles, ScreenDimensions, StaticDecklist


def test_infer_card_zone_bottom_left_origin() -> None:
    hand_card = CardRectangle(
        CardID=1, CardCode="01DE045", TopLeftX=500, TopLeftY=160, Width=150, Height=220, LocalPlayer=True
    )
    board_card = CardRectangle(
        CardID=2, CardCode="01DE012", TopLeftX=500, TopLeftY=400, Width=150, Height=220, LocalPlayer=True
    )
    opp_board = CardRectangle(
        CardID=3, CardCode="01SI053", TopLeftX=500, TopLeftY=800, Width=150, Height=220, LocalPlayer=False
    )
    assert infer_card_zone(hand_card, 1080) == "hand"
    assert infer_card_zone(board_card, 1080) == "board_backrow"
    assert infer_card_zone(opp_board, 1080) == "board_backrow"


def test_local_api_tracking_updates_remaining_and_draw_odds(tmp_path: Path) -> None:
    catalog = CardCatalog(cache_dir=tmp_path)
    tracker = GameTracker(catalog=catalog)

    deck_map = {"01DE045": 3, "01DE012": 2}
    deck = StaticDecklist(DeckCode=encode_deck_code(deck_map), CardsInDeck=deck_map)
    rects = PositionalRectangles(
        PlayerName="Nate",
        OpponentName="Rival",
        GameState="InProgress",
        Screen=ScreenDimensions(ScreenWidth=1920, ScreenHeight=1080),
        Rectangles=[
            CardRectangle(
                CardID=10, CardCode="01DE045", TopLeftX=600, TopLeftY=140, Width=160, Height=220, LocalPlayer=True
            ),
            CardRectangle(
                CardID=99, CardCode="face", TopLeftX=600, TopLeftY=1020, Width=160, Height=220, LocalPlayer=False
            ),
        ],
    )

    snap = tracker.update_from_local_api(deck, rects)
    assert snap.cards_remaining == 4
    assert len(snap.local_hand) == 1
    assert snap.local_hand[0].name == "Cithria of Cloudfield"

    by_code = {e.card_code: e for e in snap.deck_entries}
    assert by_code["01DE045"].remaining_count == 2
    assert by_code["01DE045"].draw_chance_pct == 50.0
    assert by_code["01DE012"].remaining_count == 2
    assert by_code["01DE012"].draw_chance_pct == 50.0


def test_manual_deck_code_and_draw_toggling(tmp_path: Path) -> None:
    catalog = CardCatalog(cache_dir=tmp_path)
    tracker = GameTracker(catalog=catalog)
    code = encode_deck_code({"01DE045": 2, "01NX020": 2})

    tracker.load_deck_code(code)
    tracker.mark_card_drawn("01DE045", delta=1)
    snap = tracker.build_vision_snapshot()
    assert snap.cards_remaining == 3

    tracker.reset_drawn()
    assert tracker.build_vision_snapshot().cards_remaining == 4
