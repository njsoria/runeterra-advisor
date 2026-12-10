"""Tests for Data Dragon card catalog and local JSON caching."""

from __future__ import annotations

import json
from pathlib import Path

from runeterra_advisor.ddragon import CardCatalog


def test_builtin_starter_cards_loaded(tmp_path: Path) -> None:
    catalog = CardCatalog(cache_dir=tmp_path)
    garen = catalog.get("01DE012")
    assert garen.name == "Garen"
    assert garen.cost == 5
    assert garen.attack == 5
    assert garen.health == 5
    assert "Regeneration" in garen.keywords
    assert "Garen" in garen.short_summary()


def test_loads_cached_json_files(tmp_path: Path) -> None:
    cache_dir = tmp_path / "ddragon" / "en_us"
    cache_dir.mkdir(parents=True)
    custom_cards = [
        {
            "cardCode": "07BW099",
            "name": "Test Bilgewater Captain",
            "cost": 4,
            "attack": 4,
            "health": 4,
            "type": "Unit",
            "regions": ["Bilgewater"],
            "keywords": ["Plunder"],
            "descriptionRaw": "Plunder: Draw 1.",
        }
    ]
    (cache_dir / "set7-en_us.json").write_text(json.dumps(custom_cards), encoding="utf-8")

    catalog = CardCatalog(cache_dir=tmp_path, locale="en_us")
    card = catalog.get("07BW099")
    assert card.name == "Test Bilgewater Captain"
    assert card.cost == 4
    assert "Plunder" in card.keywords


def test_unknown_card_returns_safe_placeholder(tmp_path: Path) -> None:
    catalog = CardCatalog(cache_dir=tmp_path)
    unknown = catalog.get("99XX999")
    assert unknown.card_code == "99XX999"
    assert unknown.name == "99XX999"
