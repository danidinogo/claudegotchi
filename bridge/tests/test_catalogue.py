"""The bridge and the firmware must agree on the pet list: the link sends indices."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PETS = json.loads((ROOT / "bridge" / "claudegotchi" / "pets.json").read_text(encoding="utf-8"))
HEADER = (ROOT / "firmware" / "src" / "pets_data.h").read_text(encoding="utf-8")
CODES = set(".bshacemowLRyrpvkgu")


def test_every_pet_is_a_16x16_grid_of_known_codes():
    for p in PETS["pets"]:
        assert len(p["grid"]) == 16, p["id"]
        for row in p["grid"]:
            assert len(row) == 16 and set(row) <= CODES, p["id"]


def test_header_matches_json_order():
    assert f"PET_COUNT = {len(PETS['pets'])};" in HEADER
    ids = re.findall(r"\},\s+// (\S+)", HEADER)
    assert ids == [p["id"] for p in PETS["pets"]]


def test_every_tier_has_pets_and_odds_sum_to_100():
    tiers = PETS["tiers"]
    assert sum(t[1] for t in tiers.values()) == 100
    for t in tiers:
        assert any(p["tier"] == t for p in PETS["pets"]), t


def test_ids_are_unique_and_clawd_is_first():
    ids = [p["id"] for p in PETS["pets"]]
    assert len(ids) == len(set(ids)) and ids[0] == "clawd"
