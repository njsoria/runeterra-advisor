"""Tests for Riot LoR Base32 + VarInt deck code encoder/decoder."""

from __future__ import annotations

import pytest

from runeterra_advisor.deck_code import DeckCodeError, decode_deck_code, encode_deck_code


def test_round_trip_standard_deck() -> None:
    deck = {
        "01DE012": 3,  # Garen (Demacia)
        "01DE045": 3,  # Cithria of Cloudfield
        "01NX020": 2,  # Draven (Noxus)
        "01NX038": 1,  # Darius
        "02BW026": 3,  # Bilgewater (v2)
        "03MT009": 2,  # Mount Targon (v2)
        "04SH039": 1,  # Shurima (v3)
        "05BC058": 2,  # Bandle City (v4)
        "06RU002": 1,  # Runeterra (v5)
    }
    encoded = encode_deck_code(deck)
    assert isinstance(encoded, str)
    assert len(encoded) > 10
    decoded = decode_deck_code(encoded)
    assert decoded == deck


def test_round_trip_four_plus_copies() -> None:
    deck = {
        "01DE045": 5,
        "01SI053": 3,
    }
    encoded = encode_deck_code(deck)
    assert decode_deck_code(encoded) == deck


def test_decode_invalid_codes() -> None:
    with pytest.raises(DeckCodeError):
        decode_deck_code("")
    with pytest.raises(DeckCodeError):
        decode_deck_code("!!!NOT_BASE32!!!")
    with pytest.raises(DeckCodeError):
        encode_deck_code({})
