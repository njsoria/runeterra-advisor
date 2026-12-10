"""Game state tracker for both Riot Local API polling and manual/vision deck tracking."""

from __future__ import annotations

from typing import Literal

from runeterra_advisor.ddragon import CardCatalog
from runeterra_advisor.deck_code import decode_deck_code
from runeterra_advisor.models import (
    CardRectangle,
    CardZone,
    DeckEntry,
    GameResult,
    GameSnapshot,
    PositionalRectangles,
    StaticDecklist,
    TrackedBoardCard,
)

IGNORED_CARD_CODES = {"face"}


def infer_card_zone(rect: CardRectangle, screen_height: int) -> CardZone:
    """Infer a card's board zone from Riot's bottom-left-origin `TopLeftY` coordinate.

    In Legends of Runeterra's `/positional-rectangles` response, Y=0 is the bottom
    edge of the screen and Y=ScreenHeight is the top edge.
    """
    if screen_height <= 0:
        return "unknown"

    center_y_ratio = (rect.TopLeftY - (rect.Height / 2.0)) / float(screen_height)

    # Very wide/centered middle bands during mulligan or combat
    if rect.LocalPlayer:
        if center_y_ratio < 0.22:
            return "hand"
        if center_y_ratio < 0.42:
            return "board_backrow"
        if center_y_ratio < 0.62:
            return "board_combat"
        return "stack"

    # Opponent cards
    if center_y_ratio > 0.78:
        return "hand"
    if center_y_ratio > 0.58:
        return "board_backrow"
    if center_y_ratio > 0.38:
        return "board_combat"
    return "stack"


class GameTracker:
    """Tracks deck contents, seen card instances, remaining counts, and draw odds."""

    def __init__(self, catalog: CardCatalog) -> None:
        self.catalog = catalog
        self.deck_code: str | None = None
        self._initial_deck: dict[str, int] = {}
        self._seen_local_card_ids: dict[int, str] = {}
        self._manual_drawn: dict[str, int] = {}
        self._last_game_state: str = "Menus"

    def load_deck_code(self, deck_code: str) -> dict[str, int]:
        """Decode and set the active deck from a pasted Riot LoR deck code."""
        cards = decode_deck_code(deck_code)
        self.set_static_deck(deck_code.strip(), cards)
        return cards

    def set_static_deck(self, deck_code: str | None, cards_in_deck: dict[str, int] | None) -> None:
        """Reset deck state when a new match or deck code is loaded."""
        normalized = dict(cards_in_deck or {})
        if deck_code != self.deck_code or normalized != self._initial_deck:
            self.deck_code = deck_code
            self._initial_deck = normalized
            self._seen_local_card_ids.clear()
            self._manual_drawn.clear()

    def reset_drawn(self) -> None:
        """Reset all seen/drawn counters for a fresh match with the same deck."""
        self._seen_local_card_ids.clear()
        self._manual_drawn.clear()

    def mark_card_drawn(self, card_code: str, delta: int = 1) -> None:
        """Manually increment or decrement drawn copies of a card (for Vision mode)."""
        total = self._initial_deck.get(card_code, 0)
        if total <= 0:
            return
        current = self._manual_drawn.get(card_code, 0)
        self._manual_drawn[card_code] = max(0, min(total, current + delta))

    def _drawn_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for code in self._seen_local_card_ids.values():
            counts[code] = counts.get(code, 0) + 1
        for code, manual in self._manual_drawn.items():
            counts[code] = max(counts.get(code, 0), manual)
        return counts

    def build_deck_entries(self) -> tuple[list[DeckEntry], int]:
        """Return sorted `DeckEntry` rows with exact remaining counts and next-draw odds."""
        drawn = self._drawn_counts()
        remaining_map: dict[str, int] = {}
        total_remaining = 0

        for code, total in self._initial_deck.items():
            rem = max(0, total - drawn.get(code, 0))
            remaining_map[code] = rem
            total_remaining += rem

        entries: list[DeckEntry] = []
        for code, total in self._initial_deck.items():
            meta = self.catalog.get(code)
            rem = remaining_map[code]
            chance = (rem / total_remaining * 100.0) if total_remaining > 0 else 0.0
            entries.append(
                DeckEntry(
                    card_code=code,
                    name=meta.name,
                    cost=meta.cost,
                    card_type=meta.card_type,
                    total_count=total,
                    remaining_count=rem,
                    draw_chance_pct=round(chance, 1),
                )
            )

        entries.sort(key=lambda e: (e.cost, e.name))
        return entries, total_remaining

    def build_vision_snapshot(self) -> GameSnapshot:
        """Create a snapshot for Vision / iPhone Mirroring mode using the loaded deck."""
        entries, total_remaining = self.build_deck_entries()
        return GameSnapshot(
            source="vision",
            game_state="Watching (iPhone Mirroring)",
            deck_code=self.deck_code,
            deck_entries=entries,
            cards_remaining=total_remaining,
        )

    def update_from_local_api(
        self,
        decklist: StaticDecklist,
        rects: PositionalRectangles,
        result: GameResult | None = None,
        source: Literal["local_api", "mock"] = "local_api",
    ) -> GameSnapshot:
        """Update tracker state from Riot's official Local API responses."""
        game_state = rects.GameState or "Menus"

        # Reset match tracking when transitioning from Menus into a fresh InProgress game
        if game_state == "InProgress" and self._last_game_state != "InProgress":
            self._seen_local_card_ids.clear()
            self._manual_drawn.clear()
        self._last_game_state = game_state

        if decklist.CardsInDeck:
            self.set_static_deck(decklist.DeckCode, decklist.CardsInDeck)

        local_hand: list[TrackedBoardCard] = []
        local_board: list[TrackedBoardCard] = []
        opponent_board: list[TrackedBoardCard] = []
        spell_stack: list[TrackedBoardCard] = []

        if game_state == "InProgress":
            for rect in rects.Rectangles:
                if rect.CardCode.lower() in IGNORED_CARD_CODES:
                    continue

                meta = self.catalog.get(rect.CardCode)
                zone = infer_card_zone(rect, rects.Screen.ScreenHeight)
                tracked = TrackedBoardCard(
                    card_id=rect.CardID,
                    card_code=rect.CardCode,
                    name=meta.name,
                    cost=meta.cost,
                    local_player=rect.LocalPlayer,
                    zone=zone,
                    summary=meta.short_summary(),
                )

                if rect.LocalPlayer:
                    if rect.CardCode in self._initial_deck:
                        self._seen_local_card_ids[rect.CardID] = rect.CardCode
                    if zone == "hand":
                        local_hand.append(tracked)
                    elif zone == "stack":
                        spell_stack.append(tracked)
                    else:
                        local_board.append(tracked)
                else:
                    if zone == "stack":
                        spell_stack.append(tracked)
                    elif zone != "hand":
                        opponent_board.append(tracked)

        entries, total_remaining = self.build_deck_entries()
        return GameSnapshot(
            source=source,
            game_state=game_state,
            player_name=rects.PlayerName,
            opponent_name=rects.OpponentName,
            deck_code=self.deck_code,
            deck_entries=entries,
            cards_remaining=total_remaining,
            local_hand=local_hand,
            local_board=local_board,
            opponent_board=opponent_board,
            spell_stack=spell_stack,
            last_game_id=result.GameID if result else None,
            last_game_won=result.LocalPlayerWon if result else None,
        )
