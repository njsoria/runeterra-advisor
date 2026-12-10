"""Riot Data Dragon card metadata catalog with local JSON caching and starter cards."""

from __future__ import annotations

import io
import json
import zipfile
from collections.abc import Callable
from pathlib import Path

import httpx

from runeterra_advisor.models import CardMetadata

DEFAULT_SET_CODES = [
    "set1",
    "set2",
    "set3",
    "set4",
    "set5",
    "set6",
    "set6cde",
    "set7",
    "set7b",
    "set8",
    "set9",
]

DDRAGON_LITE_URL = "https://dd.b.pvp.net/latest/{set_code}-lite-{locale}.zip"

# Built-in fallback catalog of iconic LoR cards so offline demos, tests,
# and the Mock Simulator work immediately before syncing full Data Dragon bundles.
BUILTIN_STARTER_CARDS: list[dict[str, object]] = [
    {
        "cardCode": "01DE012",
        "name": "Garen",
        "cost": 5,
        "attack": 5,
        "health": 5,
        "type": "Unit",
        "supertype": "Champion",
        "regions": ["Demacia"],
        "keywords": ["Regeneration"],
        "descriptionRaw": "Level Up: I've struck twice.",
        "levelupDescriptionRaw": "Round Start: Rally.",
        "rarity": "Champion",
    },
    {
        "cardCode": "01DE045",
        "name": "Cithria of Cloudfield",
        "cost": 1,
        "attack": 2,
        "health": 2,
        "type": "Unit",
        "regions": ["Demacia"],
        "keywords": [],
        "descriptionRaw": "",
        "rarity": "Common",
    },
    {
        "cardCode": "01DE031",
        "name": "Vanguard Defender",
        "cost": 2,
        "attack": 2,
        "health": 2,
        "type": "Unit",
        "regions": ["Demacia"],
        "keywords": ["Tough"],
        "descriptionRaw": "",
        "rarity": "Common",
    },
    {
        "cardCode": "01DE022",
        "name": "Single Combat",
        "cost": 2,
        "type": "Spell",
        "spellSpeed": "Fast",
        "regions": ["Demacia"],
        "keywords": ["Fast"],
        "descriptionRaw": "An ally and an enemy strike each other.",
        "rarity": "Common",
    },
    {
        "cardCode": "01DE039",
        "name": "Riposte",
        "cost": 4,
        "type": "Spell",
        "spellSpeed": "Burst",
        "regions": ["Demacia"],
        "keywords": ["Burst"],
        "descriptionRaw": "Give an ally +3|+0 and Barrier this round.",
        "rarity": "Rare",
    },
    {
        "cardCode": "01DE002",
        "name": "Vanguard Sergeant",
        "cost": 3,
        "attack": 3,
        "health": 3,
        "type": "Unit",
        "regions": ["Demacia"],
        "keywords": [],
        "descriptionRaw": "When I'm summoned, create a For Demacia! in hand.",
        "rarity": "Rare",
    },
    {
        "cardCode": "01DE044",
        "name": "Radiant Guardian",
        "cost": 5,
        "attack": 4,
        "health": 5,
        "type": "Unit",
        "regions": ["Demacia"],
        "keywords": [],
        "descriptionRaw": "When I'm summoned, grant me Lifesteal and Tough if an ally died this round.",
        "rarity": "Rare",
    },
    {
        "cardCode": "01DE001",
        "name": "Relentless Pursuit",
        "cost": 4,
        "type": "Spell",
        "spellSpeed": "Slow",
        "regions": ["Demacia"],
        "keywords": ["Slow"],
        "descriptionRaw": "Rally. If an ally died this round, grant an ally +1|+1.",
        "rarity": "Common",
    },
    {
        "cardCode": "01NX038",
        "name": "Darius",
        "cost": 6,
        "attack": 6,
        "health": 6,
        "type": "Unit",
        "supertype": "Champion",
        "regions": ["Noxus"],
        "keywords": ["Overwhelm"],
        "descriptionRaw": "Level Up: I see the enemy Nexus has 10 or less Health.",
        "rarity": "Champion",
    },
    {
        "cardCode": "01NX020",
        "name": "Draven",
        "cost": 3,
        "attack": 3,
        "health": 3,
        "type": "Unit",
        "supertype": "Champion",
        "regions": ["Noxus"],
        "keywords": ["Quick Attack"],
        "descriptionRaw": "Play or Strike: Create a Spinning Axe in hand.",
        "rarity": "Champion",
    },
    {
        "cardCode": "01NX012",
        "name": "Legion Rearguard",
        "cost": 1,
        "attack": 3,
        "health": 2,
        "type": "Unit",
        "regions": ["Noxus"],
        "keywords": ["Can't Block"],
        "descriptionRaw": "",
        "rarity": "Common",
    },
    {
        "cardCode": "01NX004",
        "name": "House Spider",
        "cost": 2,
        "attack": 2,
        "health": 2,
        "type": "Unit",
        "regions": ["Noxus"],
        "keywords": [],
        "descriptionRaw": "When I'm summoned, summon a Spiderling.",
        "rarity": "Common",
    },
    {
        "cardCode": "01NX051",
        "name": "Noxian Fervor",
        "cost": 3,
        "type": "Spell",
        "spellSpeed": "Fast",
        "regions": ["Noxus"],
        "keywords": ["Fast"],
        "descriptionRaw": "Deal 3 to an ally to deal 3 to anything.",
        "rarity": "Common",
    },
    {
        "cardCode": "01NX002",
        "name": "Decimate",
        "cost": 6,
        "type": "Spell",
        "spellSpeed": "Slow",
        "regions": ["Noxus"],
        "keywords": ["Slow"],
        "descriptionRaw": "Deal 4 to the enemy Nexus.",
        "rarity": "Rare",
    },
    {
        "cardCode": "01SI053",
        "name": "Elise",
        "cost": 2,
        "attack": 2,
        "health": 3,
        "type": "Unit",
        "supertype": "Champion",
        "regions": ["Shadow Isles"],
        "keywords": ["Fearsome"],
        "descriptionRaw": "Attack: Summon an attacking Spiderling.",
        "rarity": "Champion",
    },
    {
        "cardCode": "01SI001",
        "name": "Vile Feast",
        "cost": 2,
        "type": "Spell",
        "spellSpeed": "Fast",
        "regions": ["Shadow Isles"],
        "keywords": ["Fast"],
        "descriptionRaw": "Drain 1 from a unit and summon a Spiderling.",
        "rarity": "Common",
    },
    {
        "cardCode": "01SI040",
        "name": "Mystic Shot",
        "cost": 2,
        "type": "Spell",
        "spellSpeed": "Fast",
        "regions": ["Piltover & Zaun"],
        "keywords": ["Fast"],
        "descriptionRaw": "Deal 2 to anything.",
        "rarity": "Common",
    },
    {
        "cardCode": "01PZ052",
        "name": "Mystic Shot",
        "cost": 2,
        "type": "Spell",
        "spellSpeed": "Fast",
        "regions": ["Piltover & Zaun"],
        "keywords": ["Fast"],
        "descriptionRaw": "Deal 2 to anything.",
        "rarity": "Common",
    },
    {
        "cardCode": "01IO049",
        "name": "Deny",
        "cost": 4,
        "type": "Spell",
        "spellSpeed": "Fast",
        "regions": ["Ionia"],
        "keywords": ["Fast"],
        "descriptionRaw": "Stop a Fast spell, Slow spell, or Skill.",
        "rarity": "Rare",
    },
    {
        "cardCode": "01FR024",
        "name": "Braum",
        "cost": 4,
        "attack": 0,
        "health": 5,
        "type": "Unit",
        "supertype": "Champion",
        "regions": ["Freljord"],
        "keywords": ["Challenger", "Regeneration"],
        "descriptionRaw": "The first time I survive damage, summon a Mighty Poro.",
        "rarity": "Champion",
    },
]


def _parse_ddragon_entry(raw: dict[str, object]) -> CardMetadata | None:
    """Convert one raw Data Dragon JSON object into `CardMetadata`."""
    code = str(raw.get("cardCode") or "").strip()
    if not code:
        return None
    regions = raw.get("regions") or []
    if not regions and raw.get("region"):
        regions = [str(raw["region"])]
    keywords = raw.get("keywords") or []
    return CardMetadata(
        card_code=code,
        name=str(raw.get("name") or code),
        cost=int(raw.get("cost") or 0),
        attack=int(raw.get("attack") or 0),
        health=int(raw.get("health") or 0),
        card_type=str(raw.get("type") or "Unit"),
        supertype=str(raw.get("supertype") or ""),
        spell_speed=str(raw.get("spellSpeed") or ""),
        regions=[str(r) for r in regions],  # type: ignore[union-attr]
        keywords=[str(k) for k in keywords],  # type: ignore[union-attr]
        description=str(raw.get("descriptionRaw") or raw.get("description") or ""),
        levelup_description=str(
            raw.get("levelupDescriptionRaw") or raw.get("levelupDescription") or ""
        ),
        rarity=str(raw.get("rarity") or ""),
    )


class CardCatalog:
    """In-memory card metadata index backed by cached Data Dragon JSON files."""

    def __init__(self, cache_dir: Path, locale: str = "en_us") -> None:
        self.cache_dir = cache_dir / "ddragon" / locale
        self.locale = locale
        self._cards: dict[str, CardMetadata] = {}
        self._load_builtin_defaults()
        self.load_cached()

    def _load_builtin_defaults(self) -> None:
        for entry in BUILTIN_STARTER_CARDS:
            parsed = _parse_ddragon_entry(entry)
            if parsed is not None:
                self._cards[parsed.card_code] = parsed

    def load_cached(self) -> int:
        """Load any previously downloaded Data Dragon set JSON files from disk."""
        if not self.cache_dir.exists():
            return len(self._cards)
        for path in sorted(self.cache_dir.glob("*.json")):
            try:
                raw_list = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(raw_list, list):
                continue
            for item in raw_list:
                if isinstance(item, dict):
                    parsed = _parse_ddragon_entry(item)
                    if parsed is not None:
                        self._cards[parsed.card_code] = parsed
        return len(self._cards)

    def get(self, card_code: str) -> CardMetadata:
        """Return card metadata, or a safe placeholder if the code isn't cached yet."""
        if card_code in self._cards:
            return self._cards[card_code]
        return CardMetadata(card_code=card_code, name=card_code)

    def has_card(self, card_code: str) -> bool:
        return card_code in self._cards

    def __len__(self) -> int:
        return len(self._cards)

    def sync_from_ddragon(
        self,
        sets: list[str] | None = None,
        timeout: float = 30.0,
        progress_cb: Callable[[str], None] | None = None,
    ) -> int:
        """Download Riot Data Dragon lite ZIPs and extract only the lightweight card JSONs."""
        target_sets = sets or DEFAULT_SET_CODES
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        loaded_count = 0

        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            for set_code in target_sets:
                url = DDRAGON_LITE_URL.format(set_code=set_code, locale=self.locale)
                if progress_cb:
                    progress_cb(f"Downloading {set_code}...")
                try:
                    resp = client.get(url)
                    if resp.status_code != 200:
                        continue
                    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
                        json_members = [
                            name
                            for name in zf.namelist()
                            if name.endswith(".json") and "/data/" in name
                        ]
                        for member in json_members:
                            data_bytes = zf.read(member)
                            out_path = self.cache_dir / Path(member).name
                            out_path.write_bytes(data_bytes)
                            parsed_list = json.loads(data_bytes.decode("utf-8"))
                            if isinstance(parsed_list, list):
                                for item in parsed_list:
                                    if isinstance(item, dict):
                                        parsed = _parse_ddragon_entry(item)
                                        if parsed is not None:
                                            self._cards[parsed.card_code] = parsed
                                            loaded_count += 1
                except (httpx.HTTPError, zipfile.BadZipFile, json.JSONDecodeError):
                    continue

        return loaded_count
