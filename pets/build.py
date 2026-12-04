"""Pet catalogue: bases + palettes + accessories -> pets.json (+ the rating gallery).

Every pet is a 16x16 pixel grid, bottom-aligned, with these cell codes:
  .  transparent          b s h a c  palette: body, shade, highlight, accent, accent 2
  e  eye (blinks)         m  mouth / dark detail     o  outline     w  white
  L R  legs, two groups that lift alternately when walking
  y r p v k g u  fixed accessory colours (gold, red, pink, violet, black, green, blue)

python pets/build.py   writes the three generated files (commit them):
  bridge/claudegotchi/pets.json   the catalogue the bridge rolls from
  firmware/src/pets_data.h        the same catalogue as a C table (same order: the link uses indices)
  docs/pets-gallery.html          a browsable gallery
"""
from __future__ import annotations

import json
from pathlib import Path

W = H = 16
HERE = Path(__file__).resolve().parent

BASES = {
    "clawd": [
        "..bbbbbbbbbbbb..", "..bbbbbbbbbbbb..", "..bbebbbbbbebb..", "bbbbebbbbbbebbbb",
        "bbbbbbbbbbbbbbbb", "..bbbbbbbbbbbb..", "..ssssssssssss..", "...L.R....L.R...", "...L.R....L.R...",
    ],
    "slime": [
        "....bbbbbbbb....", "..bbhhbbbbbbbb..", ".bbhbbbbbbbbbbb.", ".bbbebbbbbbebbb.",
        "bbbbebbbbbbebbbb", "bbbbbbbmmbbbbbbb", "bbbbbbbbbbbbbbbb", ".ssssssssssssss.",
    ],
    "ghost": [
        ".....bbbbbb.....", "...bbbbbbbbbb...", "..bbbbbbbbbbbb..", "..bbebbbbbbebb..",
        ".bbbebbbbbbebbb.", ".bbbbbbmmbbbbbb.", ".bbbbbbbbbbbbbb.", ".bbbbbbbbbbbbbb.",
        ".bbbbbbbbbbbbbb.", ".LL.RRR..LLL.RR.",
    ],
    "cat": [
        "..b..........b..", "..bb........bb..", "..bbbbbbbbbbbb..", "..bbebbbbbbebb..",
        "..bbebbbbbbebb..", "..bbbbbaabbbbb..", "..bbbbbbbbbbbb..", "...bbbbbbbbbb..b",
        "...bbbbbbbbbb.b.", "...bbbbbbbbbbb..", "...L.R....L.R...", "...L.R....L.R...",
    ],
    "bunny": [
        "....bb....bb....", "....ba....ab....", "....ba....ab....", "....bb....bb....",
        "...bbbbbbbbbb...", "..bbbbbbbbbbbb..", "..bbebbbbbbebb..", "..bbebbaabbebb..",
        "..bbbbbbbbbbbb..", "...bbbbbbbbbb...", "...hhhhhhhhhh...", "....L.R..L.R....",
    ],
    "robot": [
        ".......a........", ".......o........", "..oooooooooooo..", "..obbbbbbbbbbo..",
        "..obwwbbbbwwbo..", "..obewbbbbwebo..", "..obbbbbbbbbbo..", "..obbaaaaaabbo..",
        "..oooooooooooo..", "...osssssssso...", "...osssssssso...", "....L.R..L.R....",
    ],
    "bird": [
        ".....bbbbb......", "....bbbbbbb.....", "...bbebbbbbb....", ".aabbbbbbbbbb...",
        "...bbbbbbbbbbb..", "...bbhhhhbbbbbb.", "...bbhhhhbbbbbbb", "....bbbbbbbbbb..",
        ".....L....R.....", ".....L....R.....",
    ],
    "frog": [
        "..bbb......bbb..", ".bwewb....bwewb.", ".bbbbbbbbbbbbbb.", "bbbbbbbbbbbbbbbb",
        "bbbmmmmmmmmmmbbb", "bbbbbbbbbbbbbbbb", ".hhhhhhhhhhhhhh.", "LLL..........RRR",
    ],
    "octopus": [
        "....bbbbbbbb....", "...bbbbbbbbbb...", "..bbhhbbbbbbbb..", "..bbbbbbbbbbbb..",
        "..bbebbbbbbebb..", "..bbebbbbbbebb..", "..bbbbbmmbbbbb..", "..bbbbbbbbbbbb..",
        "..LbRbLbbRbLbR..", ".L.R.L....R.L.R.",
    ],
    "mushroom": [
        "....aaaaaaaa....", "..aawaaaaawaaa..", ".aaaaaawaaaaaaa.", "aaawaaaaaaaawaaa",
        "aaaaaaaaaaaaaaaa", "...bbbbbbbbbb...", "...bbebbbbebb...", "...bbebbbbebb...",
        "...bbbbmmbbbb...", "....bbbbbbbb....", "....L.R..L.R....",
    ],
    "bear": [
        "..bb........bb..", "..bab......bab..", "..bbbbbbbbbbbb..", "..bbebbbbbbebb..",
        "..bbbbbbbbbbbb..", "..bbbbhhhhbbbb..", "..bbbbhmmhbbbb..", "...bbbbbbbbbb...",
        "..bbbbbbbbbbbb..", "..bbbhhhhhhbbb..", "...bbbbbbbbbb...", "...L.R....L.R...",
    ],
    "cactus": [
        ".......bb.......", "..b....bb.......", "..b....bb....b..", "..bb..bbbb..bb..",
        "...bbbbbbbbbb...", "....bebbbbeb....", "....bebbbbeb....", "....bbbmmbbb....",
        "....bbbbbbbb....", "...aaaaaaaaaa...", "....aaaaaaaa....", "....aaaaaaaa....",
    ],
    "trex": [
        ".......bbbbbbb..", "......bbbbebbbbb", "......bbbbbbbbbb", "......bbbbbbmmmm",
        "......bbbbbbbb..", "b....bbbbbbb....", "bb..bbbbbbbbbb..", ".bbbbbhhhbbb.b..",
        "..bbbbhhhbbb....", "....bbbbbbbb....", ".....L....R.....", ".....LL...RR....",
    ],
    "penguin": [
        ".....bbbbbb.....", "....bbbbbbbb....", "...bbwwbbwwbb...", "...bbwebbewbb...",
        "...bbwwaawwbb...", "..bbwwwwwwwwbb..", ".bbbwwwwwwwwbbb.", "..bbwwwwwwwwbb..",
        "...bwwwwwwwwb...", "....LL....RR....",
    ],
}

# Accessories: (row offset from the base's top row, rows, drawn only behind the body?)
ACC = {
    "crown": (-3, [".....y.yy.y.....", ".....yyyyyy.....", ".....yryyry....."], False),
    "crown_s": (-2, ["......y..y......", "......yyyy......"], False),
    "halo": (-2, [".....yyyyyy....."], True),
    "tophat": (-4, ["......kkkk......", "......kkkk......", "......rrrr......", "....kkkkkkkk...."], False),
    "wizard": (-5, [".......vv.......", "......vvyv......", "......vvvv......", ".....vvvvvv.....",
                    "...vvvvvvvvvv..."], False),
    "horns": (-2, ["..ww........ww..", "...ww......ww..."], False),
    "sprout": (-3, ["........gg......", ".......gg.......", ".......g........"], False),
    "antenna": (-3, [".......r........", ".......o........", ".......o........"], False),
    "headphones": (-1, ["...oooooooooo...", "..o..........o..", ".rr..........rr.", ".rr..........rr."], False),
    "cap": (-2, [".....wwwwww.....", "....uuuuuuuu...."], False),
    "headband": (1, ["..rrrrrrrrrrrrr."], False),
    "flower": (-2, ["..........p.p...", "...........y....", "..........p.p..."], False),
    "bow": (-1, ["..........pp.pp.", "...........ppp.."], False),
    "propeller": (-3, ["....rrr..uuu....", ".......oo.......", ".......oo......."], False),
    "flame": (-3, [".......y........", "......yry.......", ".......r........"], False),
    "wings": (2, ["ww............ww", "www..........www", ".ww..........ww."], True),
    "devilwings": (2, ["kk............kk", "kkk..........kkk", ".kk..........kk."], True),
}

PALETTES = {
    "terracotta": ("D97757", "B35E42", "E8987D", "F2C14E", "6B8E5A"),
    "cream": ("F0EEE6", "CFCBBE", "FFFFFF", "D97757", "8A8780"),
    "slate": ("7C8595", "5E6675", "A3ABBA", "F2C14E", "D97757"),
    "mint": ("7FD1AE", "5BAE8C", "A8E6CC", "F28C8C", "3E8FA8"),
    "sky": ("6CA6E8", "4C84C6", "9CC4F2", "F2C14E", "F0EEE6"),
    "rose": ("F29BB2", "D27A93", "F8C3D1", "7C5CBF", "F0EEE6"),
    "lemon": ("F2D65C", "D1B33E", "F8E89A", "E86A4A", "7FA35A"),
    "grape": ("8E6BD1", "6F4FB0", "B39AE6", "F2C14E", "F29BB2"),
    "moss": ("7FA35A", "5F8340", "A6C784", "D97757", "F2C14E"),
    "coal": ("3A3A44", "26262E", "5A5A68", "E5534B", "F2C14E"),
    "snow": ("E8F0F7", "C4D0DC", "FFFFFF", "F29BB2", "6CA6E8"),
    "lava": ("E5534B", "B8382F", "F28A6B", "F2C14E", "2A2438"),
    "ocean": ("3E8FA8", "2C6E84", "6CB8CE", "F2D65C", "F0EEE6"),
    "peach": ("F5B38A", "D9926A", "FAD0B5", "E5534B", "7C5CBF"),
    "gold": ("E8B04A", "C08A2A", "F5D58A", "E5534B", "FFFFFF"),
    "shadow": ("2A2438", "1A1626", "4A4060", "B39AE6", "E5534B"),
    "ghostly": ("D8E4F0", "B0C0D4", "F5FAFF", "7C5CBF", "6CA6E8"),
    "cocoa": ("9B6B4A", "7A5236", "B88A68", "F2C14E", "F0EEE6"),
    "pumpkin": ("E8893A", "C06A22", "F2AE70", "4F8F3F", "2A2438"),
    "dino": ("6FBF5A", "4E9A3E", "B5E3A4", "F2C14E", "D97757"),
    "cosmic": ("5B4FD1", "3E33A8", "8C82F0", "F2C14E", "F29BB2"),
}
FIXED = {"o": "141413", "e": "141413", "m": "141413", "w": "FFFFFF", "y": "F2C14E", "r": "E5534B",
         "p": "F29BB2", "v": "8E6BD1", "k": "2A2438", "g": "7FA35A", "u": "6CA6E8"}

TIERS = {  # name, drop chance %
    "common": ("Common", 60), "rare": ("Rare", 25), "epic": ("Epic", 10),
    "legendary": ("Legendary", 4), "mythic": ("Mythic", 1),
}

# Spanish names (pets not listed keep their English name)
NAMES_ES = {
    'slate': 'Pizarra',
    'minty': 'Menta',
    'lemony': 'Limo',
    'droplet': 'Gotita',
    'kitty': 'Michi',
    'coal': 'Carbón',
    'toast': 'Tostada',
    'hopper': 'Saltarín',
    'fluff': 'Pelusa',
    'peep': 'Pío',
    'cuckoo': 'Cuco',
    'froggy': 'Ranita',
    'puddle': 'Charco',
    'shroomy': 'Setita',
    'sprout': 'Brotito',
    'teddy': 'Osito',
    'bolt': 'Tuerca',
    'sailor': 'Clawd Marinero',
    'boo': 'Fantasmín',
    'slime-apprentice': 'Slime Aprendiz',
    'ninja-cat': 'Gato Ninja',
    'snowflake': 'Copito',
    'dj-octo': 'Pulpo DJ',
    'moon-shroom': 'Seta Lunar',
    'propeller-chick': 'Pollito Hélice',
    'frog-prince': 'Rana Príncipe',
    'blooming-cactus': 'Cactus Florido',
    'polar-bear': 'Oso Polar',
    'pirate-penguin': 'Pingüino Pirata',
    'pumpkin': 'Calabacín',
    'wizard-clawd': 'Clawd Mago',
    'imp': 'Diablillo',
    'little-angel': 'Angelito',
    'dragonling': 'Dragoncito',
    'cosmic-cat': 'Gato Cósmico',
    'professor': 'Profesor Plumas',
    'mushroom-king': 'Hongo Rey',
    'golden-clawd': 'Clawd Dorado',
    'phoenix': 'Fénix',
    'slime-king': 'Rey Slime',
    'royal-specter': 'Espectro Real',
    'elder-dragon': 'Dragón Ancestral',
    'prism-clawd': 'Clawd Prisma',
}

# id, name, tier, base, palette, accessories, extra flags
PETS = [
    ("clawd", "Clawd", "common", "clawd", "terracotta", []),
    ("clawdette", "Clawdette", "common", "clawd", "rose", ["bow"]),
    ("slate", "Slate", "common", "clawd", "slate", []),
    ("minty", "Minty", "common", "slime", "mint", []),
    ("lemony", "Lemony", "common", "slime", "lemon", []),
    ("droplet", "Droplet", "common", "slime", "sky", []),
    ("kitty", "Kitty", "common", "cat", "cream", []),
    ("coal", "Coal", "common", "cat", "coal", []),
    ("toast", "Toast", "common", "cat", "peach", []),
    ("hopper", "Hopper", "common", "bunny", "snow", []),
    ("fluff", "Fluff", "common", "bunny", "peach", []),
    ("peep", "Peep", "common", "bird", "lemon", []),
    ("cuckoo", "Cuckoo", "common", "bird", "sky", []),
    ("froggy", "Froggy", "common", "frog", "moss", []),
    ("puddle", "Puddle", "common", "frog", "mint", []),
    ("shroomy", "Shroomy", "common", "mushroom", "cream", [], {"a": "E5534B"}),
    ("sprout", "Sprout", "common", "cactus", "moss", []),
    ("teddy", "Teddy", "common", "bear", "cocoa", []),
    ("bloop", "Bloop", "common", "octopus", "rose", []),
    ("bolt", "Bolt", "common", "robot", "slate", []),
    ("sailor", "Sailor Clawd", "rare", "clawd", "ocean", ["cap"]),
    ("boo", "Boo", "rare", "ghost", "ghostly", []),
    ("slime-apprentice", "Slime Apprentice", "rare", "slime", "grape", ["wizard"]),
    ("ninja-cat", "Ninja Cat", "rare", "cat", "shadow", ["headband"]),
    ("snowflake", "Snowflake", "rare", "bunny", "snow", ["flower"]),
    ("buzzbot", "Buzzbot", "rare", "robot", "lemon", ["wings"]),
    ("dj-octo", "DJ Octo", "rare", "octopus", "grape", ["headphones"]),
    ("moon-shroom", "Moon Shroom", "rare", "mushroom", "snow", [], {"a": "5B4FD1"}),
    ("propeller-chick", "Propeller Chick", "rare", "bird", "lemon", ["propeller"]),
    ("frog-prince", "Frog Prince", "rare", "frog", "moss", ["crown_s"]),
    ("blooming-cactus", "Blooming Cactus", "rare", "cactus", "moss", ["flower"]),
    ("polar-bear", "Polar Bear", "rare", "bear", "snow", []),
    ("pirate-penguin", "Pirate Penguin", "rare", "penguin", "coal", ["headband"]),
    ("dino", "Dino", "rare", "trex", "dino", []),
    ("pumpkin", "Pumpkin", "rare", "cat", "pumpkin", ["sprout"]),
    ("wizard-clawd", "Wizard Clawd", "epic", "clawd", "grape", ["wizard"]),
    ("imp", "Imp", "epic", "slime", "lava", ["horns", "devilwings"]),
    ("little-angel", "Little Angel", "epic", "ghost", "snow", ["halo", "wings"]),
    ("dragonling", "Dragonling", "epic", "clawd", "moss", ["horns", "wings"]),
    ("mecha", "Mecha Clawd", "epic", "robot", "terracotta", ["headphones"]),
    ("cosmic-cat", "Cosmic Cat", "epic", "cat", "cosmic", ["antenna"]),
    ("kraken", "Kraken", "epic", "octopus", "ocean", ["horns"]),
    ("professor", "Professor Feathers", "epic", "bird", "cocoa", ["tophat"]),
    ("mushroom-king", "Mushroom King", "epic", "mushroom", "cream", ["crown_s"], {"a": "E8B04A"}),
    ("golden-clawd", "Golden Clawd", "legendary", "clawd", "gold", ["crown"]),
    ("phoenix", "Phoenix", "legendary", "bird", "lava", ["flame", "wings"]),
    ("slime-king", "Slime King", "legendary", "slime", "gold", ["crown"]),
    ("royal-specter", "Royal Specter", "legendary", "ghost", "shadow", ["crown", "devilwings"]),
    ("elder-dragon", "Elder Dragon", "legendary", "clawd", "shadow", ["horns", "devilwings"]),
    ("prism-clawd", "Prism Clawd", "mythic", "clawd", "cosmic", ["halo", "wings"], {"shimmer": True}),
    ("mythos", "Mythos", "mythic", "slime", "cosmic", ["crown", "wings"], {"shimmer": True}),
]


def build_grid(base: str, accessories: list[str]) -> list[str]:
    rows = BASES[base]
    for r in rows:
        assert len(r) == W, f"{base}: row {r!r} has {len(r)} cells"
    grid = [["."] * W for _ in range(H)]
    top = H - len(rows)
    for i, r in enumerate(rows):
        grid[top + i] = list(r)
    for name in accessories:
        dy, arows, behind = ACC[name]
        for i, r in enumerate(arows):
            assert len(r) == W, f"accessory {name}: row {r!r} has {len(r)} cells"
            y = top + dy + i
            if not 0 <= y < H:
                raise ValueError(f"accessory {name} falls outside the grid on {base}")
            for x, ch in enumerate(r):
                if ch != "." and (not behind or grid[y][x] == "."):
                    grid[y][x] = ch
    return ["".join(r) for r in grid]


def build() -> list[dict]:
    out = []
    for entry in PETS:
        pid, name, tier, base, pal, acc = entry[:6]
        extra = entry[6] if len(entry) > 6 else {}
        b, s, h, a, c = PALETTES[pal]
        colors = {"b": b, "s": s, "h": h, "a": a, "c": c, "L": b, "R": b, **FIXED}
        colors.update({k: v for k, v in extra.items() if len(k) == 1})
        out.append({
            "id": pid, "name": name, "name_es": NAMES_ES.get(pid, name), "tier": tier, "base": base, "palette": pal,
            "accessories": acc, "shimmer": bool(extra.get("shimmer")),
            "grid": build_grid(base, acc), "colors": colors,
        })
    assert len({p["id"] for p in out}) == len(out), "duplicate ids"
    return out


def rgb565(h: str) -> int:
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


def ascii_name(s: str) -> str:
    import unicodedata
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def write_header(pets: list[dict]) -> Path:
    """C table for the firmware: same order as pets.json (the bridge sends indices)."""
    tiers = list(TIERS)
    lines = [
        "// Generated by pets/build.py from pets/pets.json. Do not edit.",
        "#pragma once", "#include <stdint.h>", "",
        f"constexpr int PET_COUNT = {len(pets)};",
        f"constexpr int TIER_COUNT = {len(tiers)};",
        "",
        "struct PetDef {",
        "  const char *name;",
        "  const char *nameEs;",
        "  uint8_t tier;          // 0 common .. 4 mythic (names in i18n.cpp)",
        "  uint8_t flags;         // PF_*",
        "  uint16_t pal[5];       // b s h a c (RGB565)",
        "  const char *grid;      // 16x16 cell codes, row by row",
        "};",
        "constexpr uint8_t PF_SHIMMER = 1, PF_ARMS = 2;",
        "",
        "const PetDef PETS[PET_COUNT] = {",
    ]
    for p in pets:
        c = p["colors"]
        pal = ", ".join(f"0x{rgb565(c[k]):04X}" for k in "bshac")
        flags = (1 if p["shimmer"] else 0) | (2 if p["base"] == "clawd" else 0)
        grid = "".join(p["grid"])
        names = f'"{ascii_name(p["name"])}", "{ascii_name(p["name_es"])}"'
        lines.append(f'  {{{names}, {tiers.index(p["tier"])}, {flags}, {{{pal}}},')
        for i in range(0, 256, 16):
            lines.append(f'   "{grid[i:i + 16]}"' + ("},  // " + p["id"] if i == 240 else ""))
    lines.append("};")
    fixed = ", ".join(f"{{'{k}', 0x{rgb565(v):04X}}}" for k, v in FIXED.items())
    lines += ["", "struct FixedColor { char code; uint16_t c; };",
              f"const FixedColor PET_FIXED[{len(FIXED)}] = {{{fixed}}};", ""]
    out = HERE.parent / "firmware" / "src" / "pets_data.h"
    out.write_text("\n".join(lines), encoding="utf-8")
    return out


if __name__ == "__main__":
    pets = build()
    catalogue = HERE.parent / "bridge" / "claudegotchi" / "pets.json"
    catalogue.write_text(json.dumps({"tiers": TIERS, "pets": pets}, ensure_ascii=False, indent=1),
                                    encoding="utf-8")
    tpl = (HERE / "gallery.template.html").read_text(encoding="utf-8")
    data = json.dumps({"tiers": TIERS, "pets": pets}, ensure_ascii=False).replace("<", "\\u003c")
    out = HERE.parent / "docs" / "pets-gallery.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(tpl.replace("/*PETS_JSON*/null", data), encoding="utf-8")
    write_header(pets)
    counts = {t: sum(p["tier"] == t for p in pets) for t in TIERS}
    print(f"{len(pets)} pets {counts} -> pets.json, pets_data.h, {out.name}")
