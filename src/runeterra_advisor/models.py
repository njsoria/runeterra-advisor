"""Typed Pydantic data models for Riot's LoR Local API, cards, board state, and AI advice."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


# --- Riot Official Local Game Client API (localhost:21337) ---


class StaticDecklist(BaseModel):
    """Response from GET /static-decklist."""

    DeckCode: str | None = None
    CardsInDeck: dict[str, int] | None = None


class ScreenDimensions(BaseModel):
    """Screen size reported by GET /positional-rectangles."""

    ScreenWidth: int = 1920
    ScreenHeight: int = 1080


class CardRectangle(BaseModel):
    """A single visible card rectangle from GET /positional-rectangles."""

    CardID: int
    CardCode: str
    TopLeftX: float
    TopLeftY: float
    Width: float
    Height: float
    LocalPlayer: bool


class PositionalRectangles(BaseModel):
    """Response from GET /positional-rectangles."""

    PlayerName: str | None = None
    OpponentName: str | None = None
    GameState: str | None = None
    Screen: ScreenDimensions = Field(default_factory=ScreenDimensions)
    Rectangles: list[CardRectangle] = Field(default_factory=list)


class GameResult(BaseModel):
    """Response from GET /game-result."""

    GameID: int = -1
    LocalPlayerWon: bool = False


# --- Data Dragon Card Metadata ---


class CardMetadata(BaseModel):
    """Normalized metadata for a Legends of Runeterra card."""

    card_code: str
    name: str
    cost: int = 0
    attack: int = 0
    health: int = 0
    card_type: str = "Unit"
    supertype: str = ""
    spell_speed: str = ""
    regions: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    description: str = ""
    levelup_description: str = ""
    rarity: str = ""

    def short_summary(self) -> str:
        """One-line prompt-friendly summary of the card."""
        parts = [f"{self.name} ({self.cost} mana"]
        if self.card_type.lower() == "unit":
            parts.append(f", {self.attack}/{self.health}")
        elif self.spell_speed:
            parts.append(f", {self.spell_speed} Spell")
        else:
            parts.append(f", {self.card_type}")
        if self.keywords:
            parts.append(f", {', '.join(self.keywords)}")
        parts.append(")")
        summary = "".join(parts)
        if self.description:
            clean_desc = " ".join(self.description.split())
            summary += f": {clean_desc}"
        return summary


# --- Normalized Game & Deck Tracking Models ---


CardZone = Literal["hand", "board_backrow", "board_combat", "stack", "mulligan", "unknown"]


class TrackedBoardCard(BaseModel):
    """A card currently visible on screen with inferred board zone."""

    card_id: int
    card_code: str
    name: str
    cost: int = 0
    local_player: bool = True
    zone: CardZone = "unknown"
    summary: str = ""


class DeckEntry(BaseModel):
    """Tracked card entry in the player's deck with remaining count and draw odds."""

    card_code: str
    name: str
    cost: int = 0
    card_type: str = "Unit"
    total_count: int
    remaining_count: int
    draw_chance_pct: float = 0.0


class GameSnapshot(BaseModel):
    """Unified game state snapshot passed to the UI and Gemini coach."""

    source: Literal["vision", "local_api", "mock"] = "vision"
    game_state: str = "Menus"
    player_name: str | None = None
    opponent_name: str | None = None
    deck_code: str | None = None
    deck_entries: list[DeckEntry] = Field(default_factory=list)
    cards_remaining: int = 0
    local_hand: list[TrackedBoardCard] = Field(default_factory=list)
    local_board: list[TrackedBoardCard] = Field(default_factory=list)
    opponent_board: list[TrackedBoardCard] = Field(default_factory=list)
    spell_stack: list[TrackedBoardCard] = Field(default_factory=list)
    last_game_id: int | None = None
    last_game_won: bool | None = None


# --- Gemini Structured Tactical Advice ---


class DetectedVisionState(BaseModel):
    """Game state parsed from a screenshot by Gemini Vision."""

    phase: str = Field(
        default="Unknown",
        description="Current game phase: Mulligan, Main Phase, Attack, Block, Spell Stack, or Menus",
    )
    player_nexus_hp: int | None = Field(default=None, description="Local player's Nexus HP if visible")
    opponent_nexus_hp: int | None = Field(default=None, description="Opponent's Nexus HP if visible")
    player_mana: str | None = Field(
        default=None, description="Local player's unit/spell mana (e.g. '4 + 2 spell')"
    )
    opponent_mana: str | None = Field(
        default=None, description="Opponent's unit/spell mana if visible"
    )
    has_attack_token: bool | None = Field(
        default=None, description="True if local player currently holds the attack token"
    )
    visible_hand: list[str] = Field(
        default_factory=list, description="Card names visible in the local player's hand"
    )
    player_board: list[str] = Field(
        default_factory=list, description="Units/landmarks on the local player's side of the board"
    )
    opponent_board: list[str] = Field(
        default_factory=list, description="Units/landmarks on the opponent's side of the board"
    )


class TacticalAdvice(BaseModel):
    """Structured tactical recommendation returned by Gemini."""

    headline: str = Field(
        description="Concise, actionable primary move recommendation (max 15 words)"
    )
    play_steps: list[str] = Field(
        default_factory=list,
        description="Ordered step-by-step tactical instructions to execute manually",
    )
    reasoning: str = Field(
        default="",
        description="Brief strategic rationale explaining mana efficiency, tempo, or lethal math",
    )
    watch_out_for: list[str] = Field(
        default_factory=list,
        description="Likely opponent combat tricks, removal spells, or punish lines to play around",
    )
    alternative_line: str = Field(
        default="",
        description="Safe or greedy alternative play if the player prefers a different risk profile",
    )
    confidence: Literal["high", "medium", "low"] = Field(
        default="medium",
        description="Confidence based on visual clarity or completeness of board information",
    )
    detected_state: DetectedVisionState = Field(
        default_factory=DetectedVisionState,
        description="Extracted board state observed from the screenshot or API snapshot",
    )
