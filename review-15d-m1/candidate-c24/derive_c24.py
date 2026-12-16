"""CRD Issue 15d -- derive raw candidate C24 (#231 M1: Champion turn paths,
the Divine and Primal Order check bonus, Slow Fall, Dark One's Blessing and
Orc Relentless Endurance) and the Ring of Feather Falling.

REVIEW MATERIAL ONLY: accepts, records and changes nothing. Standard library
only, so it reads no project code. Run from the checkout's root:

    python review-15d-m1/candidate-c24/derive_c24.py

Reads the pinned classes.md, character-origins.md and magic-items.md, the C23
raw candidate and the **recorded** C23 successor, and writes ``c24.json``:

* ``classes``:
  * Remarkable Athlete: two ``advantage`` facts (Initiative; Strength
    (Athletics) checks), Feral Instinct's accepted C20 shape;
  * Heroic Warrior: ``heroic_inspiration_turn_gain``;
  * Survivor's Heroic Rally: ``turn_start_hit_point_regain``;
  * Divine Order's Thaumaturge and Primal Order's Magician:
    ``ability_check_bonus``;
  * Slow Fall: ``action_economy`` reaction and ``fall_damage_reduction``;
  * Dark One's Blessing: ``kill_temporary_hit_points``;
* ``character-origins-feats``: Orc Relentless Endurance's
  ``zero_hit_point_alternative`` and ``uses_until_rest``;
* ``magic-items``: the Ring of Feather Falling's ``slowed_descent``.

Each value is parsed from its source line; lines are found by section and
wording, never by number. The default base is the recorded
``oracles/...-c23.json`` at schema 35. ``--base`` may name another file only
together with ``--out`` outside this directory.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SOURCES = "docs/sources/community/dnd-5e-srd-markdown"
ORIGINS, CLASSES, ITEMS = "character-origins.md", "classes.md", "magic-items.md"
ORACLE = (
    "src/afterworlds/ingestion/mechanical/oracles/"
    "srd-5-2-1-corpus-8781d4e0-a3b-c23.json"
)
ORACLE_SHA = "feef6b382e2ba7dfcc47a30b917347517a8907361ab9e7b11fff0ff22e81224c"  # noqa: E501  # pragma: allowlist secret
C23_CANDIDATE = "review-15d-m1/candidate-c23/c23.json"
CANDIDATE_PINS = {
    C23_CANDIDATE: "885336f1190d057c8ff5dc5a5b00ff3d3e3ea59f29481794e5570a9aa71e0fd3",  # noqa: E501  # pragma: allowlist secret
}
SOURCE_PINS = {
    ORIGINS: "76c92948e8e86011f3bab326d81faac5eaff9515016039cb33c3bf89e34163af",  # noqa: E501  # pragma: allowlist secret
    CLASSES: "2012dfa34600116f1e0d8383012e8cc597404bfad4d2e985145746bc4980e5bb",  # noqa: E501  # pragma: allowlist secret
    ITEMS: "3b5ca6f44a15f9cfda7be876c94de7c63cfcbe633c3680db8c076843d6c5283e",  # noqa: E501  # pragma: allowlist secret
}
SCHEMA_35 = (
    "5d-representation-schema-35",
    "be0a9e577e75b53d0c02d6d632650bac5826975c54aaf83e30b3703e678a5787",  # pragma: allowlist secret  # noqa: E501
)
SCHEMA_36 = "5d-representation-schema-36"
NEW_FAMILIES = (
    "ability_check_bonus",
    "fall_damage_reduction",
    "heroic_inspiration_turn_gain",
    "kill_temporary_hit_points",
    "slowed_descent",
    "turn_start_hit_point_regain",
    "uses_until_rest",
    "zero_hit_point_alternative",
)
OB, CL, MI = "character-origins-feats", "classes", "magic-items"
ATHLETE = ("classes.fighter.champion.remarkable_athlete", "remarkable_athlete")
WARRIOR = ("classes.fighter.champion.heroic_warrior", "heroic_warrior")
RALLY = ("classes.fighter.champion.survivor", "heroic_rally")
THAUMATURGE = ("classes.cleric.divine_order", "thaumaturge")
MAGICIAN = ("classes.druid.primal_order", "magician")
SLOW_FALL = ("classes.monk.slow_fall", "slow_fall")
BLESSING = ("classes.warlock.fiend_patron.dark_ones_blessing", "dark_ones_blessing")
ENDURANCE = ("character_origins.orc", "relentless_endurance")
RING = ("magic_items.ring_of_feather_falling", "ring_of_feather_falling")
#: The components C24 types: (record, component, batch, base handling).
TARGETS = (
    (*ATHLETE, CL, "mixed"),
    (*WARRIOR, CL, "mixed"),
    (*RALLY, CL, "prose_bound"),
    (*THAUMATURGE, CL, "prose_bound"),
    (*MAGICIAN, CL, "prose_bound"),
    (*SLOW_FALL, CL, "prose_bound"),
    (*BLESSING, CL, "mixed"),
    (*ENDURANCE, OB, "prose_bound"),
    (*RING, MI, "prose_bound"),
)
#: Record kinds the placement rules read, and the classes a level multiple names.
KINDS = {
    **{r: "class_feature" for r, _, b, _ in TARGETS if b == CL},
    ENDURANCE[0]: "species",
    RING[0]: "magic_item",
    "classes.monk": "class",
    "classes.warlock": "class",
}
#: Each mixed target's only fact in the base: its own gain level.
MIXED_BASE = {
    ATHLETE: 3,
    WARRIOR: 10,
    BLESSING: 3,
}
#: Feral Instinct's accepted C20 fact, the shape Remarkable Athlete's
#: Initiative clause reuses fact for fact.
FERAL = ("classes.barbarian.feral_instinct", "feral_instinct")
NUMBER = {"once": 1, "five": 5}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def section(lines: list[str], heading: str, start: int = 0) -> range:
    """0-based indices of a heading's section, heading to the next heading of
    the same or a higher level."""
    begin = lines.index(heading, start)
    level = len(heading) - len(heading.lstrip("#"))
    end = next(
        (
            i
            for i in range(begin + 1, len(lines))
            if lines[i].startswith("#")
            and len(lines[i]) - len(lines[i].lstrip("#")) <= level
        ),
        len(lines),
    )
    return range(begin, end)


def one(lines: list[str], where: range, needle: str) -> int:
    """The 1-based number of the one line in *where* holding *needle*."""
    (n,) = [i + 1 for i in where if needle in lines[i]]
    return n


def src(file: str, lines: list[str], n: int, clause: str) -> dict[str, Any]:
    assert clause in lines[n - 1], (file, n, clause)
    return {"file": file, "line": n, "quote": lines[n - 1], "clause": clause}


def row(
    key: tuple[str, str], fact: dict[str, Any], source: dict[str, Any]
) -> dict[str, Any]:
    return {
        "record_key": key[0],
        "component_key": key[1],
        "fact": fact,
        "source": source,
    }


def check_base(oracle: dict[str, Any], c23: dict[str, Any]) -> dict[str, Any]:
    """The base is recorded C23: schema 35, every C23 fact in place, each C24
    target in its expected handling with its expected facts, and no family
    C24 adds anywhere. Returns Feral Instinct's accepted Initiative fact."""
    schema = oracle["representation_schema"]
    assert (schema["version"], schema["hash"]) == SCHEMA_35, schema
    comps = {
        (c["record_key"], c["semantic_key"]): c
        for c in oracle["representation"]["components"]
    }
    kinds = {r["semantic_key"]: r["kind"] for r in oracle["representation"]["records"]}
    for f in c23["facts"]:
        held = comps[(f["record_key"], f["component_key"])]["facts"]
        assert f["fact"] in held, ("C23 fact missing from the base", f["fact"])
    for record, component, _, handling in TARGETS:
        c = comps[(record, component)]
        assert (
            c["handling"],
            c["irreducibility_reason_code"],
            c["options"],
            c["applies_when"],
            c["fact_qualifiers"],
        ) == (handling, None, [], None, []), (record, component, c)
        level = MIXED_BASE.get((record, component))
        expected = (
            []
            if level is None
            else [
                {
                    "entitlement_key": record,
                    "family": "progression_entry",
                    "level": level,
                    "quantity": None,
                }
            ]
        )
        assert c["facts"] == expected, (record, component, c["facts"])
    for record, kind in KINDS.items():
        assert kinds[record] == kind, (record, kinds[record])
    every = [
        f
        for c in comps.values()
        for f in (*c["facts"], *(g for o in c["options"] for g in o["facts"]))
    ]
    assert not {f["family"] for f in every} & set(NEW_FAMILIES)
    (feral,) = comps[FERAL]["facts"]
    assert feral["family"] == "advantage" and feral["roll"]["context"] == "initiative"
    return feral


def athlete(cl: list[str], feral: dict[str, Any]) -> list[dict[str, Any]]:
    champion = section(cl, "### Fighter Subclass: Champion")
    where = section(cl, "#### Level 3: Remarkable Athlete", champion.start)
    n = one(cl, where, "Advantage on Initiative")
    m = re.fullmatch(
        r"Thanks to your athleticism, (you have (Advantage) on (Initiative) rolls "
        r"and (Strength) \((Athletics)\) checks)\.",
        cl[n - 1],
    )
    assert m, cl[n - 1]
    source = src(CLASSES, cl, n, m.group(1))
    initiative = {
        "family": "advantage",
        "roll": {"ability": None, "actor": "subject", "context": "initiative"},
        "state": m.group(2).lower(),
    }
    assert initiative == feral, (initiative, feral)
    athletics = {
        "family": "advantage",
        "roll": {
            "ability": m.group(4).lower(),
            "actor": "subject",
            "context": "ability_check",
            "skill": m.group(5).lower(),
        },
        "state": m.group(2).lower(),
    }
    return [row(ATHLETE, initiative, source), row(ATHLETE, athletics, source)]


def warrior(cl: list[str]) -> list[dict[str, Any]]:
    champion = section(cl, "### Fighter Subclass: Champion")
    where = section(cl, "#### Level 10: Heroic Warrior", champion.start)
    n = one(cl, where, "Heroic Inspiration")
    m = re.fullmatch(
        r"The thrill of battle drives you toward victory\. ((During combat), you "
        r"can give yourself Heroic Inspiration whenever you start your turn "
        r"without it\.)",
        cl[n - 1],
    )
    assert m, cl[n - 1]
    return [
        row(
            WARRIOR,
            {"family": "heroic_inspiration_turn_gain", "during_combat": True},
            src(CLASSES, cl, n, m.group(1)),
        )
    ]


def rally(cl: list[str]) -> list[dict[str, Any]]:
    champion = section(cl, "### Fighter Subclass: Champion")
    where = section(cl, "#### Level 18: Survivor", champion.start)
    n = one(cl, where, "_Heroic Rally._")
    m = re.fullmatch(
        r"_Heroic Rally\._ (At the start of each of your turns, you regain Hit "
        r"Points equal to (\d+) plus your (Constitution) modifier if you are "
        r"(Bloodied) and have at least (\d+) Hit Point\.)",
        cl[n - 1],
    )
    assert m, cl[n - 1]
    return [
        row(
            RALLY,
            {
                "family": "turn_start_hit_point_regain",
                "base": int(m.group(2)),
                "adds_modifier": m.group(3).lower(),
                "while_bloodied": True,
                "minimum_hit_points": int(m.group(5)),
            },
            src(CLASSES, cl, n, m.group(1)),
        )
    ]


def order_bonus(
    cl: list[str], heading: str, option: str, key: tuple[str, str]
) -> list[dict[str, Any]]:
    """A Divine or Primal Order option's check bonus. Its two sentences are
    two sources; the extra cantrip sentence stays prose."""
    where = section(cl, heading)
    n = one(cl, where, f"_{option}._")
    m = re.fullmatch(
        rf"_{option}\._ You know one extra cantrip from the \w+ spell list\. "
        r"(In addition, your mystical connection to (?:the )?\w+ gives you a bonus "
        r"to your (Intelligence) \((\w+) or (\w+)\) checks\.) "
        r"(The bonus equals your (Wisdom) modifier "
        r"\(minimum (?:bonus )?of \+(\d+)\)\.)",
        cl[n - 1],
    )
    assert m, cl[n - 1]
    fact = row(
        key,
        {
            "family": "ability_check_bonus",
            "ability": m.group(2).lower(),
            "skills": [m.group(3).lower(), m.group(4).lower()],
            "modifier": m.group(6).lower(),
            "minimum": int(m.group(7)),
        },
        src(CLASSES, cl, n, m.group(1)),
    )
    fact["more_sources"] = [src(CLASSES, cl, n, m.group(5))]
    return [fact]


def slow_fall(cl: list[str]) -> list[dict[str, Any]]:
    where = section(cl, "#### Level 4: Slow Fall")
    n = one(cl, where, "Reaction")
    m = re.fullmatch(
        r"(You can take a (Reaction) when you fall) (to reduce any damage you take "
        r"from the fall by an amount equal to (five) times your (Monk) level)\.",
        cl[n - 1],
    )
    assert m, cl[n - 1]
    return [
        row(
            SLOW_FALL,
            {"family": "action_economy", "cost": m.group(2).lower()},
            src(CLASSES, cl, n, m.group(1)),
        ),
        row(
            SLOW_FALL,
            {
                "family": "fall_damage_reduction",
                "reduced_by": {
                    "class_record_key": f"classes.{m.group(5).lower()}",
                    "times": NUMBER[m.group(4)],
                },
            },
            src(CLASSES, cl, n, m.group(3)),
        ),
    ]


def blessing(cl: list[str]) -> list[dict[str, Any]]:
    where = section(cl, "#### Level 3: Dark One's Blessing")
    n = one(cl, where, "Temporary Hit Points")
    m = re.fullmatch(
        r"(When you reduce an enemy to 0 Hit Points, you gain Temporary Hit Points "
        r"equal to your (Charisma) modifier plus your (Warlock) level \(minimum of "
        r"(\d+) Temporary Hit Point\)\.) (You also gain this benefit if someone "
        r"else reduces an enemy within (\d+) feet of you to 0 Hit Points\.)",
        cl[n - 1],
    )
    assert m, cl[n - 1]
    fact = row(
        BLESSING,
        {
            "family": "kill_temporary_hit_points",
            "modifier": m.group(2).lower(),
            "plus_level": {
                "class_record_key": f"classes.{m.group(3).lower()}",
                "times": 1,
            },
            "minimum": int(m.group(4)),
            "also_others_within_ft": int(m.group(6)),
        },
        src(CLASSES, cl, n, m.group(1)),
    )
    fact["more_sources"] = [src(CLASSES, cl, n, m.group(5))]
    return [fact]


def endurance(ol: list[str]) -> list[dict[str, Any]]:
    n = one(ol, section(ol, "#### Orc"), "_Relentless Endurance._")
    m = re.fullmatch(
        r"_Relentless Endurance\._ (When you are reduced to 0 Hit Points but not "
        r"killed outright, you can drop to (\d+) Hit Point instead\.) ((Once) you "
        r"use this trait, you can't do so again until you finish a (Long Rest)\.)",
        ol[n - 1],
    )
    assert m, ol[n - 1]
    return [
        row(
            ENDURANCE,
            {"family": "zero_hit_point_alternative", "hit_points": int(m.group(2))},
            src(ORIGINS, ol, n, m.group(1)),
        ),
        row(
            ENDURANCE,
            {
                "family": "uses_until_rest",
                "uses": NUMBER[m.group(4).lower()],
                "regained_on_finishing": [m.group(5).lower().replace(" ", "_")],
            },
            src(ORIGINS, ol, n, m.group(3)),
        ),
    ]


def ring(il: list[str]) -> list[dict[str, Any]]:
    """Its descent rate and no fall damage are one family; wearing and
    attunement stay the runtime's (C16 reads attunement already)."""
    n = one(il, section(il, "#### Ring of Feather Falling"), "When you fall")
    m = re.fullmatch(
        r"When you fall while wearing this ring, (you descend (\d+) feet per "
        r"round and take no damage from falling)\.",
        il[n - 1],
    )
    assert m, il[n - 1]
    return [
        row(
            RING,
            {"family": "slowed_descent", "feet_per_round": int(m.group(2))},
            src(ITEMS, il, n, m.group(1)),
        )
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", type=Path, default=REPO / ORACLE)
    parser.add_argument("--out", type=Path, default=HERE / "c24.json")
    args = parser.parse_args()
    recorded = args.base.resolve() == (REPO / ORACLE).resolve()
    if not recorded and args.out.resolve().parent == HERE:
        raise SystemExit("a non-recorded base may only be written outside the packet")
    if not args.base.exists():
        raise SystemExit(f"base not found: {args.base}")
    if recorded:
        assert sha(args.base) == ORACLE_SHA, "the recorded C23 oracle has changed"
    for rel, digest in CANDIDATE_PINS.items():
        assert sha(REPO / rel) == digest, f"{rel} is not the approved one"
    for name, digest in SOURCE_PINS.items():
        assert sha(REPO / SOURCES / name) == digest, f"{name} is not the pinned one"
    c23 = json.loads((REPO / C23_CANDIDATE).read_text(encoding="utf-8"))
    oracle = json.loads(args.base.read_text(encoding="utf-8"))
    feral = check_base(oracle, c23)

    def read(name: str) -> list[str]:
        return (REPO / SOURCES / name).read_text(encoding="utf-8").splitlines()

    cl = read(CLASSES)
    facts = [
        *athlete(cl, feral),
        *warrior(cl),
        *rally(cl),
        *order_bonus(cl, "#### Level 1: Divine Order", "Thaumaturge", THAUMATURGE),
        *order_bonus(cl, "#### Level 1: Primal Order", "Magician", MAGICIAN),
        *slow_fall(cl),
        *blessing(cl),
        *endurance(read(ORIGINS)),
        *ring(read(ITEMS)),
    ]
    batch_of = {(r, c): b for r, c, b, _ in TARGETS}
    assert {(f["record_key"], f["component_key"]) for f in facts} == set(batch_of)
    reviewed = json.loads((HERE / "reviewed.json").read_text(encoding="utf-8"))
    base_rel = ORACLE if recorded else str(args.base)
    candidate: dict[str, Any] = {
        "candidate_id": "15d-C24-m1-champion-orders-falls-kills-endurance",
        "status": "RAW CANDIDATE: not accepted, recorded or published",
        "dry_run_base": not recorded,
        "anchored_successor_sha256": sha(args.base),
        "baseline": {
            "successor": "C23",
            "oracle": args.base.name,
            "release_version": oracle["release_binding"]["release_version"],
            "schema": oracle["representation_schema"]["version"],
        },
        "schema_delta": {
            "to": SCHEMA_36,
            "new_families": list(NEW_FAMILIES),
            "new_vocabulary": {},
            "new_vocabulary_members": {},
            "new_value_objects": [],
            "reused_families": ["action_economy", "advantage"],
            "reused_vocabulary": [
                "AbilityScore",
                "ActionCost",
                "AdvantageState",
                "RestKind",
                "RollActor",
                "RollContext",
                "Skill",
            ],
            "reused_value_objects": ["ClassLevelMultiple", "RollSpec"],
        },
        "pins": {
            base_rel: sha(args.base),
            **{f"{SOURCES}/{k}": v for k, v in SOURCE_PINS.items()},
            **CANDIDATE_PINS,
        },
        "batches": {
            b: sorted(f"{r}/{c}" for r, c, bb, _ in TARGETS if bb == b)
            for b in (OB, CL, MI)
        },
        "facts": facts,
        "component_applicability": [],
        "handling_moves": [
            {"record_key": r, "component_key": c, "from": "prose_bound", "to": "mixed"}
            for r, c, _, h in TARGETS
            if h == "prose_bound"
        ],
        "facts_added_to_mixed": [
            {"record_key": r, "component_key": c}
            for r, c, _, h in TARGETS
            if h == "mixed"
        ],
        "left_prose_bound": [
            *c23["left_prose_bound"],
            *reviewed.pop("left_prose_bound_added"),
        ],
    }
    candidate.update(reviewed)
    args.out.write_text(
        json.dumps(candidate, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    count: dict[str, int] = {}
    for f in facts:
        count[f["fact"]["family"]] = count.get(f["fact"]["family"], 0) + 1
    print(
        len(facts),
        "facts",
        dict(sorted(count.items())),
        len(candidate["handling_moves"]),
        "handling moves,",
        "DRY RUN base" if not recorded else "recorded base",
    )


if __name__ == "__main__":
    main()
