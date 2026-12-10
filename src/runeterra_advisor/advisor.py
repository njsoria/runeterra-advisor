"""Gemini API tactical coach (multimodal screenshot vision + structured LoR API state)."""

from __future__ import annotations

import json

from runeterra_advisor.models import DetectedVisionState, GameSnapshot, TacticalAdvice

SYSTEM_INSTRUCTION = """You are a Masters-tier Legends of Runeterra (LoR) tactical coach providing
strictly read-only, real-time advice to a human player who executes all moves manually.

Guidelines:
- Be concise, decisive, and immediately actionable (the player is on a turn timer).
- Check for exact lethal first (Overwhelm, Burn spells, Elusive, Rally, Quick Attack trades).
- Respect LoR mechanics accurately: unit mana vs. up to 3 spell mana, Burst/Focus/Fast/Slow
  spell speeds, attack token, priority pass/open-attack vs. develop decisions, and region-specific
  combat tricks (e.g. Deny in Ionia, Single Combat/Sharpsight in Demacia, Mystic Shot in P&Z,
  Vengeance/Vile Feast in Shadow Isles, Noxian Fervor in Noxus).
- When analyzing a screenshot (such as macOS iPhone Mirroring), carefully read Nexus HP, unit
  stats, mana gems + spell mana, the attack token sword/shield, and cards in hand/board.
- If a card is partially obscured or cropped, note the uncertainty and set confidence accordingly.
- Never instruct the player to use bots or automation; output clear manual steps only.
"""


def format_snapshot_context(snapshot: GameSnapshot) -> str:
    """Format a `GameSnapshot` into concise tactical context for Gemini."""
    lines: list[str] = [
        f"Source: {snapshot.source}",
        f"GameState: {snapshot.game_state}",
    ]
    if snapshot.player_name or snapshot.opponent_name:
        lines.append(
            f"Matchup: {snapshot.player_name or 'Player'} vs {snapshot.opponent_name or 'Opponent'}"
        )

    if snapshot.local_hand:
        lines.append("Local Hand:")
        for card in snapshot.local_hand:
            lines.append(f"  - {card.summary or card.name}")

    if snapshot.local_board:
        lines.append("Local Board:")
        for card in snapshot.local_board:
            lines.append(f"  - [{card.zone}] {card.summary or card.name}")

    if snapshot.opponent_board:
        lines.append("Opponent Board:")
        for card in snapshot.opponent_board:
            lines.append(f"  - [{card.zone}] {card.summary or card.name}")

    if snapshot.spell_stack:
        lines.append("Spell Stack:")
        for card in snapshot.spell_stack:
            owner = "Player" if card.local_player else "Opponent"
            lines.append(f"  - ({owner}) {card.summary or card.name}")

    if snapshot.deck_entries:
        lines.append(f"Player Deck ({snapshot.cards_remaining} cards remaining):")
        for entry in snapshot.deck_entries:
            lines.append(
                f"  - {entry.remaining_count}/{entry.total_count}x "
                f"{entry.name} ({entry.cost} mana, {entry.draw_chance_pct:.1f}% draw)"
            )

    return "\n".join(lines)


def offline_heuristic_advice(snapshot: GameSnapshot, reason: str = "") -> TacticalAdvice:
    """Deterministic fallback advice when GEMINI_API_KEY is not configured yet."""
    note = reason or "Set GEMINI_API_KEY in Settings or .env to enable live Gemini AI coaching."
    if snapshot.game_state == "Menus":
        return TacticalAdvice(
            headline="Waiting for an active match",
            play_steps=[
                "Start a Legends of Runeterra game (on iPhone Mirroring or Windows).",
                "Paste your LoR Deck Code in the Deck tab so draw odds stay live.",
                note,
            ],
            reasoning="No active board state detected yet.",
            watch_out_for=[],
            confidence="low",
            detected_state=DetectedVisionState(phase="Menus"),
        )

    hand_sorted = sorted(snapshot.local_hand, key=lambda c: c.cost)
    hand_names = [f"{c.name} ({c.cost})" for c in hand_sorted]
    steps: list[str] = []
    if hand_sorted:
        cheapest = hand_sorted[0]
        steps.append(f"Lowest-cost curve play in hand: {cheapest.name} ({cheapest.cost} mana).")
    if snapshot.opponent_board:
        opp_names = ", ".join(c.name for c in snapshot.opponent_board)
        steps.append(f"Evaluate trades against opponent board: {opp_names}.")
    steps.append(note)

    return TacticalAdvice(
        headline=(
            f"Offline preview: consider {hand_sorted[0].name}"
            if hand_sorted
            else "Offline preview mode (add GEMINI_API_KEY)"
        ),
        play_steps=steps,
        reasoning=(
            "Running local curve heuristic because no Gemini API key is configured. "
            f"Tracking {snapshot.cards_remaining} remaining cards in deck."
        ),
        watch_out_for=["Check opponent open mana for Fast/Burst combat tricks before committing."],
        alternative_line="Bank up to 3 spell mana if developing into removal is risky.",
        confidence="low",
        detected_state=DetectedVisionState(
            phase=snapshot.game_state,
            visible_hand=hand_names,
            player_board=[c.name for c in snapshot.local_board],
            opponent_board=[c.name for c in snapshot.opponent_board],
        ),
    )


class GeminiAdvisor:
    """Wrapper around Google's official `google-genai` SDK for LoR tactical advice."""

    def __init__(self, api_key: str = "", model: str = "gemini-2.5-flash") -> None:
        self.api_key = api_key.strip()
        self.model = model
        self._client = None

    def configure(self, api_key: str, model: str | None = None) -> None:
        cleaned = api_key.strip()
        if cleaned != self.api_key:
            self.api_key = cleaned
            self._client = None
        if model:
            self.model = model

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _get_client(self):
        if self._client is None:
            from google import genai

            self._client = genai.Client(api_key=self.api_key)
        return self._client

    def advise(
        self,
        snapshot: GameSnapshot,
        screenshot_png: bytes | None = None,
        user_question: str = "",
    ) -> TacticalAdvice:
        """Generate structured tactical advice from a screenshot and/or Riot API snapshot."""
        if not self.is_configured:
            return offline_heuristic_advice(snapshot)

        from google.genai import types

        context_text = format_snapshot_context(snapshot)
        prompt_parts: list[str] = [
            "Analyze this Legends of Runeterra state and recommend the highest-EV manual play."
        ]
        if screenshot_png is not None:
            prompt_parts.append(
                "A live screenshot of the game (e.g., from macOS iPhone Mirroring) is attached. "
                "Extract the exact visible board state, Nexus HP, mana, attack token, and hand."
            )
        prompt_parts.append("\n--- Structured Context ---\n" + context_text)
        if user_question.strip():
            prompt_parts.append(f"\nPlayer question: {user_question.strip()}")

        contents: list[object] = ["\n".join(prompt_parts)]
        if screenshot_png is not None:
            contents.append(
                types.Part.from_bytes(data=screenshot_png, mime_type="image/png")
            )

        client = self._get_client()
        response = client.models.generate_content(
            model=self.model,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                response_mime_type="application/json",
                response_schema=TacticalAdvice,
                temperature=0.2,
            ),
        )

        if getattr(response, "parsed", None) is not None:
            parsed = response.parsed
            if isinstance(parsed, TacticalAdvice):
                return parsed
            return TacticalAdvice.model_validate(parsed)

        raw_text = (response.text or "").strip()
        if not raw_text:
            raise RuntimeError("Gemini returned an empty response.")
        return TacticalAdvice.model_validate(json.loads(raw_text))
