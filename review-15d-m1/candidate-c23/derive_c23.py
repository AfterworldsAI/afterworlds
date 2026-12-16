"""CRD Issue 15d -- derive raw candidate C23 (Berserker Retaliation's trigger
and attack, Heroic Inspiration's reroll, Halfling Luck, and the one-die limit
on rerolls under Advantage or Disadvantage).

REVIEW MATERIAL ONLY: accepts, records and changes nothing. Standard library
only, so it reads no project code. Run from the checkout's root:

    python review-15d-m1/candidate-c23/derive_c23.py

Reads the pinned character-origins.md, classes.md, playing-the-game.md and
rules-glossary.md, the
C22 raw candidate and the **recorded** C22 successor, and writes ``c23.json``:

* ``classes``: on Retaliation, beside its accepted ``progression_entry``, the
  accepted Opportunity Attack shape (``action_economy`` reaction,
  ``action_allowance`` one attack roll) and ``damage_triggered_attack`` (damage
  from a creature within 5 feet; melee; weapon or Unarmed Strike);
* ``character-origins-feats``: ``die_reroll`` on Halfling Luck (the d20 of a
  D20 Test showing 1; must use the new roll);
* ``checks-actions-rests``: ``die_reroll`` (any die) and ``resource_expenditure``
  (Heroic Inspiration) on the sidebar's reroll sentence, and
  ``advantage_die_alteration_limit`` on Interactions with Rerolls;
* ``actions-pilot`` (recovered accepted proposal): the Unarmed Strike's
  ``attack_reach`` (definition), ``effect_option_choice`` (effect choice) and
  ``formula_attack`` (Damage option);
* ``class-option-catalogues`` (recovered accepted proposal): Gift of the
  Depths' ``speed_grant`` (a Swim Speed equal to Speed, as C22's Climber).

Each value is parsed from its source line; lines are found by section and
wording, never by number. The default base is the recorded
``oracles/...-c22.json`` at schema 34. ``--base`` may name another file only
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
ORIGINS, CLASSES, PLAY = "character-origins.md", "classes.md", "playing-the-game.md"
GLOSSARY = "rules-glossary.md"
ORACLE = (
    "src/afterworlds/ingestion/mechanical/oracles/"
    "srd-5-2-1-corpus-8781d4e0-a3b-c22.json"
)
ORACLE_SHA = "294a6e728631a32ef9ca57aceabde921120887604195b8c0e626b84ef6d89f26"  # noqa: E501  # pragma: allowlist secret
C22_CANDIDATE = "review-15d-m1/candidate-c22/c22.json"
CANDIDATE_PINS = {
    C22_CANDIDATE: "b88a11edab9bb76e6ce9bf90bd54e8c6da661c6b03eb8cf4e75e97ea1ad53c84",  # noqa: E501  # pragma: allowlist secret
}
SOURCE_PINS = {
    ORIGINS: "76c92948e8e86011f3bab326d81faac5eaff9515016039cb33c3bf89e34163af",  # noqa: E501  # pragma: allowlist secret
    CLASSES: "2012dfa34600116f1e0d8383012e8cc597404bfad4d2e985145746bc4980e5bb",  # noqa: E501  # pragma: allowlist secret
    PLAY: "7110c6ed7dca81776a346cd03665011aabc7ff11db8d85d6c010e7b7d473de76",  # noqa: E501  # pragma: allowlist secret
    GLOSSARY: "3fa8904be1e84bfafda24bf673c5e30ad899bd4135809a4c4dfd1d738f0d5ead",  # noqa: E501  # pragma: allowlist secret
}
SCHEMA_34 = (
    "5d-representation-schema-34",
    "296300d2ac47752448b9dbc38f0da10b26300a1c47f162faf208cae14857aa5d",  # pragma: allowlist secret  # noqa: E501
)
SCHEMA_35 = "5d-representation-schema-35"
NEW_FAMILIES = (
    "advantage_die_alteration_limit",
    "attack_reach",
    "damage_triggered_attack",
    "die_reroll",
    "effect_option_choice",
    "formula_attack",
)
OB, CL, CAR = "character-origins-feats", "classes", "checks-actions-rests"
AP, COC = "actions-pilot", "class-option-catalogues"
RETALIATION = ("classes.barbarian.path_of_the_berserker.retaliation", "retaliation")
LUCK = ("character_origins.halfling", "luck")
INSPIRATION = ("play.d20_tests", "heroic_inspiration")
REROLLS = ("play.d20_tests", "rerolls")
UNARMED = "glossary.unarmed_strike"
U_DEFINITION = (UNARMED, "definition")
U_CHOICE = (UNARMED, "effect_choice")
U_DAMAGE = (UNARMED, "damage_option")
GIFT = (
    "classes.warlock.eldritch_invocation_options.gift_of_the_depths",
    "gift_of_the_depths",
)
#: The components C23 types: (record, component, batch, base handling).
TARGETS = (
    (*RETALIATION, CL, "mixed"),
    (*LUCK, OB, "prose_bound"),
    (*INSPIRATION, CAR, "prose_bound"),
    (*REROLLS, CAR, "prose_bound"),
    (*U_DEFINITION, AP, "prose_bound"),
    (*U_CHOICE, AP, "prose_bound"),
    (*U_DAMAGE, AP, "prose_bound"),
    (*GIFT, COC, "prose_bound"),
)
#: Record kinds the placement rules read.
KINDS = {
    RETALIATION[0]: "class_feature",
    LUCK[0]: "species",
    INSPIRATION[0]: "general_rule",
    UNARMED: "glossary_rule",
    GIFT[0]: "class_feature",
}
#: Retaliation's only fact in the base.
RETALIATION_BASE = [
    {
        "entitlement_key": RETALIATION[0],
        "family": "progression_entry",
        "level": 10,
        "quantity": None,
    }
]
NUMBER = {"one": 1}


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


def check_base(oracle: dict[str, Any], c22: dict[str, Any]) -> None:
    """The base is recorded C22: schema 34, every C22 fact in place, each C23
    target in its expected handling with its expected facts, and no family or
    member C23 adds anywhere."""
    schema = oracle["representation_schema"]
    assert (schema["version"], schema["hash"]) == SCHEMA_34, schema
    comps = {
        (c["record_key"], c["semantic_key"]): c
        for c in oracle["representation"]["components"]
    }
    kinds = {r["semantic_key"]: r["kind"] for r in oracle["representation"]["records"]}
    for f in c22["facts"]:
        held = comps[(f["record_key"], f["component_key"])]["facts"]
        assert f["fact"] in held, ("C22 fact missing from the base", f["fact"])
    for record, component, _, handling in TARGETS:
        c = comps[(record, component)]
        assert (
            c["handling"],
            c["irreducibility_reason_code"],
            c["options"],
            c["applies_when"],
            c["fact_qualifiers"],
        ) == (handling, None, [], None, []), (record, component, c)
        expected = RETALIATION_BASE if (record, component) == RETALIATION else []
        assert c["facts"] == expected, (record, component, c["facts"])
    for record, kind in KINDS.items():
        assert kinds[record] == kind, (record, kinds[record])
    every = [
        f
        for c in comps.values()
        for f in (*c["facts"], *(g for o in c["options"] for g in o["facts"]))
    ]
    assert not {f["family"] for f in every} & set(NEW_FAMILIES)
    assert not [
        f
        for f in every
        if f["family"] == "resource_expenditure"
        and f["resource"] == "heroic_inspiration"
    ]


def retaliation(cl: list[str]) -> list[dict[str, Any]]:
    berserker = section(cl, "### Barbarian Subclass: Path of the Berserker")
    n = one(cl, section(cl, "#### Level 10: Retaliation", berserker.start), "Reaction")
    m = re.fullmatch(
        r"(When you take damage from a creature that is within (\d+) feet of you), "
        r"(you can take a (Reaction) to make (one) (melee) attack against that "
        r"creature), (using a (weapon) or an (Unarmed Strike))\.",
        cl[n - 1],
    )
    assert m, cl[n - 1]
    assert berserker.start < n - 1 < berserker.stop
    attack = src(CLASSES, cl, n, m.group(3))
    return [
        row(RETALIATION, {"family": "action_economy", "cost": "reaction"}, attack),
        row(
            RETALIATION,
            {
                "family": "action_allowance",
                "activity": "attack_roll",
                "cost": None,
                "count": NUMBER[m.group(5)],
                "per": "owning_effect",
            },
            attack,
        ),
        row(
            RETALIATION,
            {
                "family": "damage_triggered_attack",
                "from_creature_within_ft": int(m.group(2)),
                "range_class": m.group(6),
                "made_with": [m.group(8), m.group(9).lower().replace(" ", "_")],
            },
            src(CLASSES, cl, n, m.group(0)),
        ),
    ]


def luck(ol: list[str]) -> list[dict[str, Any]]:
    n = one(ol, section(ol, "#### Halfling"), "_Luck._")
    m = re.fullmatch(
        r"_Luck\._ (When you roll a (\d+) on the d20 of a (D20 Test), you can "
        r"reroll the die, and (you must use the new roll)\.)",
        ol[n - 1],
    )
    assert m, ol[n - 1]
    return [
        row(
            LUCK,
            {
                "family": "die_reroll",
                "context": m.group(3).lower().replace(" ", "_"),
                "on_face": int(m.group(2)),
                "must_use_new_roll": True,
            },
            src(ORIGINS, ol, n, m.group(1)),
        )
    ]


def play(pl: list[str]) -> list[dict[str, Any]]:
    where = section(pl, "#### Interactions with Rerolls")
    n = one(pl, where, "you can expend it to reroll")
    m = re.fullmatch(
        r"> Sometimes the GM or a rule gives you Heroic Inspiration\. "
        r"(If you have Heroic Inspiration, you can (expend) it to reroll (any die) "
        r"immediately after rolling it, and (you must use the new roll)\.)",
        pl[n - 1],
    )
    assert m, pl[n - 1]
    reroll = src(PLAY, pl, n, m.group(1))
    facts = [
        row(
            INSPIRATION,
            {
                "family": "die_reroll",
                "context": None,
                "on_face": None,
                "must_use_new_roll": True,
            },
            reroll,
        ),
        row(
            INSPIRATION,
            {
                "family": "resource_expenditure",
                "resource": "heroic_inspiration",
                "expended": True,
            },
            src(PLAY, pl, n, "you can expend it"),
        ),
    ]
    n = one(pl, where, "you can reroll or replace only one die")
    m = re.fullmatch(
        r"(When you have Advantage or Disadvantage and something in the game lets "
        r"you reroll or replace the d20, you can reroll or replace only (one) die, "
        r"not both\.) (You choose which one\.)",
        pl[n - 1],
    )
    assert m, pl[n - 1]
    facts.append(
        row(
            REROLLS,
            {
                "family": "advantage_die_alteration_limit",
                "at_most_dice": NUMBER[m.group(2)],
                "roller_chooses": True,
            },
            src(PLAY, pl, n, m.group(0)),
        )
    )
    return facts


def unarmed(gl: list[str], components: set[str]) -> list[dict[str, Any]]:
    """The Unarmed Strike's definition, effect choice and Damage option
    (rules-glossary.md, #### Unarmed Strike). The options are the section's
    italic option names, each the record's ``<name>_option`` component."""
    where = section(gl, "#### Unarmed Strike")
    n = one(gl, where, "In game terms, this is an Unarmed Strike")
    m = re.fullmatch(
        r"Instead of using a weapon to make a melee attack, you can use a punch, "
        r"kick, headbutt, or similar forceful blow\. In game terms, this is an "
        r"Unarmed Strike—(a (melee) attack that involves you using your body "
        r"to damage, grapple, or shove a target within (\d+) feet of you)\.",
        gl[n - 1],
    )
    assert m, gl[n - 1]
    facts = [
        row(
            U_DEFINITION,
            {
                "family": "attack_reach",
                "range_class": m.group(2),
                "reach_feet": int(m.group(3)),
            },
            src(GLOSSARY, gl, n, m.group(1)),
        )
    ]
    n = one(gl, where, "choose one of the following options")
    clause = (
        "Whenever you use your Unarmed Strike, choose one of the following "
        "options for its effect."
    )
    assert gl[n - 1] == clause, gl[n - 1]
    names = [
        mm.group(1).lower()
        for i in where
        if i > n - 1 and (mm := re.match(r"_([A-Z][a-z]+)\._ ", gl[i]))
    ]
    options = [f"{name}_option" for name in names]
    assert options == ["damage_option", "grapple_option", "shove_option"], options
    assert set(options) <= components, (options, components)
    facts.append(
        row(
            U_CHOICE,
            {"family": "effect_option_choice", "options": options},
            src(GLOSSARY, gl, n, clause),
        )
    )
    n = one(gl, where, "_Damage._")
    m = re.fullmatch(
        r"_Damage\._ (You make an attack roll against the target\. Your bonus to "
        r"the roll equals your (Strength) modifier plus (your Proficiency Bonus)\. "
        r"On a hit, the target takes (Bludgeoning) damage equal to (\d+) plus your "
        r"(Strength) modifier\.)",
        gl[n - 1],
    )
    assert m, gl[n - 1]
    # One source per sentence: each sentence is its own source span.
    first, *more = [s + "." for s in m.group(1).removesuffix(".").split(". ")]
    assert len(more) == 2, more
    damage = row(
        U_DAMAGE,
        {
            "family": "formula_attack",
            "attack_ability": m.group(2).lower(),
            "adds_proficiency_bonus": True,
            "damage_type": m.group(4).lower(),
            "damage_base": int(m.group(5)),
            "damage_ability": m.group(6).lower(),
        },
        src(GLOSSARY, gl, n, first),
    )
    damage["more_sources"] = [src(GLOSSARY, gl, n, s) for s in more]
    facts.append(damage)
    return facts


def gift(cl: list[str]) -> list[dict[str, Any]]:
    """Gift of the Depths' Swim Speed, the accepted C22 ``speed_grant`` shape
    Climber uses (classes.md, #### Gift of the Depths)."""
    where = section(cl, "#### Gift of the Depths")
    n = one(cl, where, "Swim Speed")
    m = re.fullmatch(
        r"You can breathe underwater, and (you gain a (Swim) Speed equal to your "
        r"Speed)\.",
        cl[n - 1],
    )
    assert m, cl[n - 1]
    return [
        row(
            GIFT,
            {
                "family": "speed_grant",
                "mode": m.group(2).lower(),
                "feet": None,
                "equal_to_speed": True,
                "chosen": None,
            },
            src(CLASSES, cl, n, m.group(1)),
        )
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", type=Path, default=REPO / ORACLE)
    parser.add_argument("--out", type=Path, default=HERE / "c23.json")
    args = parser.parse_args()
    recorded = args.base.resolve() == (REPO / ORACLE).resolve()
    if not recorded and args.out.resolve().parent == HERE:
        raise SystemExit("a non-recorded base may only be written outside the packet")
    if not args.base.exists():
        raise SystemExit(f"base not found: {args.base}")
    if recorded:
        assert sha(args.base) == ORACLE_SHA, "the recorded C22 oracle has changed"
    for rel, digest in CANDIDATE_PINS.items():
        assert sha(REPO / rel) == digest, f"{rel} is not the approved one"
    for name, digest in SOURCE_PINS.items():
        assert sha(REPO / SOURCES / name) == digest, f"{name} is not the pinned one"
    c22 = json.loads((REPO / C22_CANDIDATE).read_text(encoding="utf-8"))
    oracle = json.loads(args.base.read_text(encoding="utf-8"))
    check_base(oracle, c22)

    def read(name: str) -> list[str]:
        return (REPO / SOURCES / name).read_text(encoding="utf-8").splitlines()

    unarmed_components = {
        c["semantic_key"]
        for c in oracle["representation"]["components"]
        if c["record_key"] == UNARMED
    }
    facts = [
        *retaliation(read(CLASSES)),
        *luck(read(ORIGINS)),
        *play(read(PLAY)),
        *unarmed(read(GLOSSARY), unarmed_components),
        *gift(read(CLASSES)),
    ]
    batch_of = {(r, c): b for r, c, b, _ in TARGETS}
    assert {(f["record_key"], f["component_key"]) for f in facts} == set(batch_of)
    reviewed = json.loads((HERE / "reviewed.json").read_text(encoding="utf-8"))
    base_rel = ORACLE if recorded else str(args.base)
    candidate: dict[str, Any] = {
        "candidate_id": "15d-C23-retaliation-and-rerolls",
        "status": "RAW CANDIDATE: not accepted, recorded or published",
        "dry_run_base": not recorded,
        "anchored_successor_sha256": sha(args.base),
        "baseline": {
            "successor": "C22",
            "oracle": args.base.name,
            "release_version": oracle["release_binding"]["release_version"],
            "schema": oracle["representation_schema"]["version"],
        },
        "schema_delta": {
            "to": SCHEMA_35,
            "new_families": list(NEW_FAMILIES),
            "new_vocabulary": {},
            "new_vocabulary_members": {"ExpendableResource": ["heroic_inspiration"]},
            "new_value_objects": [],
            "reused_families": [
                "action_allowance",
                "action_economy",
                "resource_expenditure",
                "speed_grant",
            ],
            "reused_vocabulary": [
                "AbilityScore",
                "ActionCost",
                "AllowanceScope",
                "AttackMadeWith",
                "DamageType",
                "ExpendableResource",
                "GrantedActivity",
                "MovementMode",
                "RangeClass",
                "RollContext",
            ],
        },
        "pins": {
            base_rel: sha(args.base),
            **{f"{SOURCES}/{k}": v for k, v in SOURCE_PINS.items()},
            **CANDIDATE_PINS,
        },
        "batches": {
            b: sorted(f"{r}/{c}" for r, c, bb, _ in TARGETS if bb == b)
            for b in (AP, CAR, OB, COC, CL)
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
            *c22["left_prose_bound"],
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
