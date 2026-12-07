"""CRD Issue 15d -- derive raw candidate C13 (character Hit Points).

REVIEW MATERIAL ONLY: accepts, records and changes nothing. Standard library
only, so it reads no project code. Run from the checkout's root:

    python review-15d-m1/candidate-c13/derive_c13.py

Reads the pinned SRD source and the accepted C12 successor and writes
``c13.json``: every number in it is parsed from the source line it quotes,
never typed here. ``validate_c13.py`` checks the result independently.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SOURCES = "docs/sources/community/dnd-5e-srd-markdown"
ORACLE = (
    "src/afterworlds/ingestion/mechanical/oracles/"
    "srd-5-2-1-corpus-8781d4e0-a3b-c12.json"
)
CREATION = "character_creation.create_your_character"
ADVANCEMENT = "character_creation.level_advancement"
MULTICLASSING = "character_creation.multiclassing"
DWARF = "character_origins.dwarf"
DRACONIC = "classes.sorcerer.draconic_sorcery.draconic_resilience"

DIE = re.compile(r"^\s*<td>D(\d+) per (\w+) level</td>$")
AMOUNT = re.compile(r"^\s*<td>(\d+) \+ Con\. modifier</td>$")
NAMES = re.compile(r"^\s*<td>([A-Z][A-Za-z, ]+)</td>$")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def lines_of(name: str) -> list[str]:
    return (REPO / SOURCES / name).read_text(encoding="utf-8").splitlines()


def source(name: str, lines: list[str], number: int, clause: str) -> dict[str, object]:
    quote = lines[number - 1]
    assert clause in quote, (name, number, clause)
    return {"file": name, "line": number, "quote": quote, "clause": clause}


def fact(
    record: str, component: str, payload: dict[str, object], src: dict[str, object]
) -> dict[str, object]:
    return {
        "record_key": record,
        "component_key": component,
        "fact": payload,
        "source": src,
    }


def class_key(name: str) -> str:
    return f"classes.{name.lower()}"


def dice(classes: list[str]) -> list[dict[str, object]]:
    """Each class's printed Hit Point Die, from its Core Traits table."""
    out = []
    for number, line in enumerate(classes, start=1):
        if line.strip() != "<td>Hit Point Die</td>":
            continue
        match = DIE.match(classes[number])
        assert match, (number, classes[number])
        faces, name = match.groups()
        out.append(
            fact(
                class_key(name),
                "core_traits",
                {"family": "hit_point_die", "die": f"d{faces}"},
                source("classes.md", classes, number + 1, f"D{faces} per {name} level"),
            )
        )
    return out


def table(
    creation: list[str], title: str, record: str, component: str, when: str
) -> list[dict[str, object]]:
    """One ``class_hit_points`` fact per class named in a by-class table."""
    start = creation.index(f"**{title}**")
    end = creation.index("</table>", start)
    out = []
    for number in range(start + 1, end):
        amount = AMOUNT.match(creation[number])
        if not amount:
            continue
        names = NAMES.match(creation[number - 1])
        assert names, (number, creation[number - 1])
        for name in re.split(r", or |, | or ", names.group(1)):
            src = source(
                "character-creation.md",
                creation,
                number + 1,
                f"{amount.group(1)} + Con. modifier",
            )
            src["row"] = {"line": number, "quote": creation[number - 1]}
            out.append(
                fact(
                    record,
                    component,
                    {
                        "family": "class_hit_points",
                        "when": when,
                        "class_key": class_key(name),
                        "base": int(amount.group(1)),
                        "plus_modifier": "constitution",
                    },
                    src,
                )
            )
    return out


def find(lines: list[str], clause: str) -> int:
    (number,) = (n for n, line in enumerate(lines, start=1) if clause in line)
    return number


def increase(
    amount: int, per: str, *, of_class: str | None = None, modifier: str | None = None
) -> dict[str, object]:
    return {
        "family": "hit_point_maximum_increase",
        "amount": amount,
        "per": per,
        "class_key": of_class,
        "modifier": modifier,
    }


def main() -> None:
    creation = lines_of("character-creation.md")
    origins = lines_of("character-origins.md")
    classes = lines_of("classes.md")
    facts = dice(classes)
    facts += table(
        creation, "Level 1 Hit Points by Class", CREATION, "hit_points", "level_1"
    )
    gain = (
        "Roll that die, add your Constitution modifier to the roll, and add the "
        "total (minimum of 1) to your Hit Point maximum. Instead of rolling, you "
        "can use the fixed value shown in the Fixed Hit Points by Class table."
    )
    facts.append(
        fact(
            ADVANCEMENT,
            "hit_points_and_hit_point_dice",
            {
                "family": "level_hit_point_gain",
                "roll": "class_hit_point_die",
                "plus_modifier": "constitution",
                "minimum_total": int(re.search(r"minimum of (\d+)", gain).group(1)),
                "or_fixed_value": True,
            },
            source("character-creation.md", creation, find(creation, gain), gain),
        )
    )
    facts += table(
        creation,
        "Fixed Hit Points by Class",
        ADVANCEMENT,
        "hit_points_and_hit_point_dice",
        "level_gained_fixed",
    )
    modifier = (
        "When your Constitution modifier increases by 1, your Hit Point maximum "
        "increases by 1 for each level you have attained."
    )
    facts.append(
        fact(
            ADVANCEMENT,
            "ability_modifiers",
            increase(1, "level_attained_per_modifier_point", modifier="constitution"),
            source(
                "character-creation.md", creation, find(creation, modifier), modifier
            ),
        )
    )
    multiclass = (
        "You gain the level 1 Hit Points for a class only when your total "
        "character level is 1."
    )
    facts.append(
        fact(
            MULTICLASSING,
            "hit_points",
            {
                "family": "multiclass_hit_points",
                "level_1_hit_points_at_character_level": 1,
            },
            source(
                "character-creation.md",
                creation,
                find(creation, multiclass),
                multiclass,
            ),
        )
    )
    toughness = find(origins, "_Dwarven Toughness._")
    for amount, per, clause in (
        (1, "once", "Your Hit Point maximum increases by 1"),
        (1, "level_gained", "it increases by 1 again whenever you gain a level"),
    ):
        facts.append(
            fact(
                DWARF,
                "dwarven_toughness",
                increase(amount, per),
                source("character-origins.md", origins, toughness, clause),
            )
        )
    resilience = find(classes, "Your Hit Point maximum increases by 3")
    for amount, per, of_class, clause in (
        (3, "once", None, "Your Hit Point maximum increases by 3"),
        (
            1,
            "level_gained",
            "classes.sorcerer",
            "it increases by 1 whenever you gain another Sorcerer level",
        ),
    ):
        facts.append(
            fact(
                DRACONIC,
                "draconic_resilience",
                increase(amount, per, of_class=of_class),
                source("classes.md", classes, resilience, clause),
            )
        )

    oracle = json.loads((REPO / ORACLE).read_text(encoding="utf-8"))
    handling = {
        (c["record_key"], c["semantic_key"]): c["handling"]
        for c in oracle["representation"]["components"]
    }
    targets = sorted({(f["record_key"], f["component_key"]) for f in facts})
    candidate = {
        "candidate_id": "15d-C13-character-hit-points",
        "status": "RAW CANDIDATE: not accepted, minted, recorded or published",
        "anchored_successor_sha256": sha(REPO / ORACLE),
        "baseline": {
            "successor": "C12",
            "oracle": Path(ORACLE).name,
            "release_version": "5.2.1-corpus.8781d4e0-a3b",
            "projection": "1093cf94-6d8c-5cf5-8573-ef7025bd6fa6",
            "schema": oracle["representation_schema"]["version"],
            "adapter": "15b-d20-10",
            "manifest": "15b-manifest-10",
            "code_revision": "853e00ae5f067316ccfb886584ebaa1e74e679a8",
        },
        "schema_delta": {
            "to": "5d-representation-schema-25",
            "plan": "schema-25-delta.md",
            "new_families": sorted({str(f["fact"]["family"]) for f in facts}),
        },
        "pins": {
            ORACLE: sha(REPO / ORACLE),
            **{
                f"{SOURCES}/{name}": sha(REPO / SOURCES / name)
                for name in (
                    "character-creation.md",
                    "character-origins.md",
                    "classes.md",
                )
            },
        },
        "facts": facts,
        "handling_moves": [
            {
                "record_key": r,
                "component_key": c,
                "from": "prose_bound",
                "to": "mixed",
            }
            for r, c in targets
            if handling[(r, c)] == "prose_bound"
        ],
    }
    reviewed = json.loads((HERE / "reviewed.json").read_text(encoding="utf-8"))
    candidate.update(reviewed)
    (HERE / "c13.json").write_text(
        json.dumps(candidate, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(len(facts), "facts on", len(targets), "components")


if __name__ == "__main__":
    main()
