"""Pure-Python decoder and encoder for official Riot Legends of Runeterra deck codes.

Implements Riot Games' LoRDeckCodes binary specification (Base32 + VarInt groups),
allowing players on macOS / iPhone Mirroring to paste a deck code directly into the
overlay without needing the Windows Local API.
"""

from __future__ import annotations

import base64
from collections import defaultdict

INT_TO_FACTION: dict[int, str] = {
    0: "DE",  # Demacia
    1: "FR",  # Freljord
    2: "IO",  # Ionia
    3: "NX",  # Noxus
    4: "PZ",  # Piltover & Zaun
    5: "SI",  # Shadow Isles
    6: "BW",  # Bilgewater
    7: "SH",  # Shurima
    9: "MT",  # Mount Targon
    10: "BC",  # Bandle City
    12: "RU",  # Runeterra
}

FACTION_TO_INT: dict[str, int] = {code: idx for idx, code in INT_TO_FACTION.items()}

FACTION_MIN_VERSION: dict[str, int] = {
    "DE": 1,
    "FR": 1,
    "IO": 1,
    "NX": 1,
    "PZ": 1,
    "SI": 1,
    "BW": 2,
    "MT": 2,
    "SH": 3,
    "BC": 4,
    "RU": 5,
}

MAX_KNOWN_VERSION = 5


class DeckCodeError(ValueError):
    """Raised when a Legends of Runeterra deck code is malformed or unsupported."""


def _pop_varint(data: bytearray) -> int:
    """Read an unsigned LEB128 varint from the front of `data`."""
    result = 0
    shift = 0
    while data:
        byte = data.pop(0)
        result |= (byte & 0x7F) << shift
        if (byte & 0x80) == 0:
            return result
        shift += 7
        if shift > 35:
            raise DeckCodeError("VarInt overflow while decoding deck code.")
    raise DeckCodeError("Unexpected end of stream while decoding VarInt.")


def _encode_varint(value: int) -> bytes:
    """Encode a non-negative integer as an unsigned LEB128 varint."""
    if value < 0:
        raise DeckCodeError(f"Cannot encode negative varint: {value}")
    if value == 0:
        return b"\x00"
    out = bytearray()
    while value > 0:
        byte = value & 0x7F
        value >>= 7
        if value > 0:
            byte |= 0x80
        out.append(byte)
    return bytes(out)


def decode_deck_code(deck_code: str) -> dict[str, int]:
    """Decode a Riot LoR deck code string into a `{card_code: count}` mapping."""
    cleaned = deck_code.strip().upper()
    if not cleaned:
        raise DeckCodeError("Deck code is empty.")

    padding = (-len(cleaned)) % 8
    try:
        raw = bytearray(base64.b32decode(cleaned + ("=" * padding), casefold=True))
    except Exception as exc:
        raise DeckCodeError(f"Invalid Base32 deck code: {exc}") from exc

    if not raw:
        raise DeckCodeError("Decoded deck code payload is empty.")

    format_version = raw.pop(0)
    fmt = format_version >> 4
    version = format_version & 0x0F
    if fmt != 1:
        raise DeckCodeError(f"Unsupported deck code format: {fmt}")
    if version > MAX_KNOWN_VERSION:
        raise DeckCodeError(f"Unsupported deck code version: {version}")

    cards: dict[str, int] = {}

    # Standard 3x, 2x, 1x count groups
    for copies in (3, 2, 1):
        num_groups = _pop_varint(raw)
        for _ in range(num_groups):
            num_cards = _pop_varint(raw)
            set_num = _pop_varint(raw)
            faction_id = _pop_varint(raw)
            faction = INT_TO_FACTION.get(faction_id)
            if faction is None:
                raise DeckCodeError(f"Unknown faction identifier: {faction_id}")
            for _ in range(num_cards):
                card_num = _pop_varint(raw)
                card_code = f"{set_num:02d}{faction}{card_num:03d}"
                cards[card_code] = cards.get(card_code, 0) + copies

    # Optional N>=4 card triples (used in Path of Champions / labs / custom modes)
    while raw:
        copies = _pop_varint(raw)
        set_num = _pop_varint(raw)
        faction_id = _pop_varint(raw)
        card_num = _pop_varint(raw)
        faction = INT_TO_FACTION.get(faction_id)
        if faction is None:
            raise DeckCodeError(f"Unknown faction identifier: {faction_id}")
        card_code = f"{set_num:02d}{faction}{card_num:03d}"
        cards[card_code] = cards.get(card_code, 0) + copies

    return cards


def _parse_card_code(card_code: str) -> tuple[int, int, int, str]:
    """Parse `01DE012` -> `(set_num, faction_id, card_num, faction_code)`."""
    if len(card_code) < 7:
        raise DeckCodeError(f"Invalid card code: {card_code}")
    try:
        set_num = int(card_code[:2])
        faction = card_code[2:4].upper()
        card_num = int(card_code[4:7])
    except ValueError as exc:
        raise DeckCodeError(f"Invalid card code: {card_code}") from exc

    faction_id = FACTION_TO_INT.get(faction)
    if faction_id is None:
        raise DeckCodeError(f"Unknown faction code '{faction}' in {card_code}")
    return set_num, faction_id, card_num, faction


def encode_deck_code(cards: dict[str, int]) -> str:
    """Encode a `{card_code: count}` mapping into a Riot LoR Base32 deck code."""
    if not cards:
        raise DeckCodeError("Cannot encode an empty deck.")

    version = 1
    by_count: dict[int, list[tuple[int, int, int]]] = {1: [], 2: [], 3: []}
    n_plus: list[tuple[int, int, int, int]] = []

    for card_code, count in cards.items():
        if count <= 0:
            continue
        set_num, faction_id, card_num, faction = _parse_card_code(card_code)
        version = max(version, FACTION_MIN_VERSION.get(faction, 1))
        if count in (1, 2, 3):
            by_count[count].append((set_num, faction_id, card_num))
        else:
            n_plus.append((count, set_num, faction_id, card_num))

    buf = bytearray()
    buf.append((1 << 4) | (version & 0x0F))

    for copies in (3, 2, 1):
        grouped: dict[tuple[int, int], list[int]] = defaultdict(list)
        for set_num, faction_id, card_num in by_count[copies]:
            grouped[(set_num, faction_id)].append(card_num)

        sorted_groups = sorted(
            grouped.items(), key=lambda item: (len(item[1]), item[0][0], item[0][1])
        )
        buf.extend(_encode_varint(len(sorted_groups)))
        for (set_num, faction_id), card_nums in sorted_groups:
            card_nums.sort()
            buf.extend(_encode_varint(len(card_nums)))
            buf.extend(_encode_varint(set_num))
            buf.extend(_encode_varint(faction_id))
            for card_num in card_nums:
                buf.extend(_encode_varint(card_num))

    for copies, set_num, faction_id, card_num in sorted(n_plus):
        buf.extend(_encode_varint(copies))
        buf.extend(_encode_varint(set_num))
        buf.extend(_encode_varint(faction_id))
        buf.extend(_encode_varint(card_num))

    return base64.b32encode(bytes(buf)).decode("ascii").rstrip("=")
