"""CRD Issue 15d -- derive raw candidate C25 (#231 M1: the GameMaster's Heroic
Inspiration award, the Paladin's Aura of Protection with Aura Expansion,
Aura of Courage and Aura of Devotion, and the Berserker's Mindless Rage).

REVIEW MATERIAL ONLY: accepts, records and changes nothing. Standard library
only, so it reads no project code. Run from the checkout's root:

    python review-15d-m1/candidate-c25/derive_c25.py

Reads the pinned playing-the-game.md and classes.md, the C24 raw candidate and
the **recorded** C24 successor, and writes ``c25.json``:

* ``checks-actions-rests``: ``heroic_inspiration_award`` on
  play.d20_tests/gaining_heroic_inspiration (it keeps ``gamemaster_latitude``);
* ``classes``:
  * Aura of Protection: ``feature_aura``, ``aura_save_bonus``,
    ``aura_benefit_exclusivity``;
  * Aura Expansion: ``aura_size_replacement``;
  * Aura of Courage and Aura of Devotion: ``aura_condition_immunity``;
  * Mindless Rage: ``condition_immunity_while_active``.

Each value is parsed from its source line; lines are found by section and
wording, never by number. The default base is the recorded
``oracles/...-c24.json`` at schema 36. ``--base`` may name another file only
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
PLAY, CLASSES = "playing-the-game.md", "classes.md"
ORACLE = (
    "src/afterworlds/ingestion/mechanical/oracles/"
    "srd-5-2-1-corpus-8781d4e0-a3b-c24.json"
)
ORACLE_SHA = "b7216657b32f8363c74e52c9a2c9879c0ce6089f299295f923d8f18abb32acdb"  # noqa: E501  # pragma: allowlist secret
C24_CANDIDATE = "review-15d-m1/candidate-c24/c24.json"
CANDIDATE_PINS = {
    C24_CANDIDATE: "d9ae6ce36ae9487e82a94f1b0fc019f3b969af94a482afedbb1bf808e869310f",  # noqa: E501  # pragma: allowlist secret
}
SOURCE_PINS = {
    PLAY: "7110c6ed7dca81776a346cd03665011aabc7ff11db8d85d6c010e7b7d473de76",  # noqa: E501  # pragma: allowlist secret
    CLASSES: "2012dfa34600116f1e0d8383012e8cc597404bfad4d2e985145746bc4980e5bb",  # noqa: E501  # pragma: allowlist secret
}
SCHEMA_36 = (
    "5d-representation-schema-36",
    "4b00310536cf2a3d965e241577764e63f8b59e00457d4e2ba9375d49b4c57952",  # pragma: allowlist secret  # noqa: E501
)
SCHEMA_37 = "5d-representation-schema-37"
NEW_FAMILIES = (
    "aura_benefit_exclusivity",
    "aura_condition_immunity",
    "aura_save_bonus",
    "aura_size_replacement",
    "condition_immunity_while_active",
    "feature_aura",
    "heroic_inspiration_award",
)
CAR, CL = "checks-actions-rests", "classes"
AWARD = ("play.d20_tests", "gaining_heroic_inspiration")
AOP = ("classes.paladin.aura_of_protection", "aura_of_protection")
EXPANSION = ("classes.paladin.aura_expansion", "aura_expansion")
COURAGE = ("classes.paladin.aura_of_courage", "aura_of_courage")
DEVOTION = ("classes.paladin.oath_of_devotion.aura_of_devotion", "aura_of_devotion")
MINDLESS = ("classes.barbarian.path_of_the_berserker.mindless_rage", "mindless_rage")
RAGE = ("classes.barbarian.rage", "rage")
#: The components C25 types: (record, component, batch, base handling, base
#: irreducibility reason).
TARGETS = (
    (*AWARD, CAR, "prose_bound", "gamemaster_latitude"),
    (*AOP, CL, "prose_bound", None),
    (*EXPANSION, CL, "prose_bound", None),
    (*COURAGE, CL, "prose_bound", None),
    (*DEVOTION, CL, "mixed", None),
    (*MINDLESS, CL, "mixed", None),
)
#: Record kinds the placement rules read, and the references' records.
KINDS = {
    AWARD[0]: "general_rule",
    **{r: "class_feature" for r, _, b, _, _ in TARGETS if b == CL},
    RAGE[0]: "class_feature",
}
#: Each mixed target's only fact in the base: its own gain level.
MIXED_BASE = {DEVOTION: 7, MINDLESS: 6}
#: The accepted fact the award's duplicate is left to (C19), unchanged.
LIMIT = ("play.d20_tests", "only_one_heroic_inspiration")
LIMIT_FACT = {
    "at_most": 1,
    "duplicate_may_go_to": "player_character_in_group_who_lacks_it",
    "family": "heroic_inspiration_limit",
}
CONDITIONS = ("Charmed", "Frightened")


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


def ref(key: tuple[str, str]) -> dict[str, str]:
    return {"record_key": key[0], "component_key": key[1]}


def row(
    key: tuple[str, str],
    fact: dict[str, Any],
    source: dict[str, Any],
    more: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    out = {
        "record_key": key[0],
        "component_key": key[1],
        "fact": fact,
        "source": source,
    }
    if more:
        out["more_sources"] = more
    return out


def check_base(oracle: dict[str, Any], c24: dict[str, Any]) -> None:
    """The base is recorded C24: schema 36, every C24 fact in place, each C25
    target in its expected handling, reason and facts, the accepted limit and
    Rage's component in place, and no family C25 adds anywhere."""
    schema = oracle["representation_schema"]
    assert (schema["version"], schema["hash"]) == SCHEMA_36, schema
    comps = {
        (c["record_key"], c["semantic_key"]): c
        for c in oracle["representation"]["components"]
    }
    kinds = {r["semantic_key"]: r["kind"] for r in oracle["representation"]["records"]}
    for f in c24["facts"]:
        held = comps[(f["record_key"], f["component_key"])]["facts"]
        assert f["fact"] in held, ("C24 fact missing from the base", f["fact"])
    for record, component, _, handling, reason in TARGETS:
        c = comps[(record, component)]
        assert (
            c["handling"],
            c["irreducibility_reason_code"],
            c["options"],
            c["applies_when"],
            c["fact_qualifiers"],
        ) == (handling, reason, [], None, []), (record, component, c)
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
    assert comps[LIMIT]["facts"] == [LIMIT_FACT], comps[LIMIT]["facts"]
    assert RAGE in comps, RAGE
    every = [
        f
        for c in comps.values()
        for f in (*c["facts"], *(g for o in c["options"] for g in o["facts"]))
    ]
    assert not {f["family"] for f in every} & set(NEW_FAMILIES)


def award(pl: list[str]) -> list[dict[str, Any]]:
    """Only the permission; its reasons stay the GameMaster's latitude."""
    # The Heroic Inspiration sidebar closes the Interactions with Rerolls section.
    where = section(pl, "#### Interactions with Rerolls")
    one(pl, where, "> **Heroic Inspiration**")
    n = one(pl, where, "_Gaining Heroic Inspiration._")
    m = re.fullmatch(
        r"> _Gaining Heroic Inspiration\._ (Your (GM) can give you Heroic "
        r"Inspiration) for a variety of reasons\. Typically, GMs award it when .*",
        pl[n - 1],
    )
    assert m, pl[n - 1]
    return [
        row(
            AWARD,
            {"family": "heroic_inspiration_award"},
            src(PLAY, pl, n, m.group(1)),
        )
    ]


def protection(cl: list[str]) -> list[dict[str, Any]]:
    where = section(cl, "#### Level 6: Aura of Protection")
    n = one(cl, where, "Emanation")
    m = re.fullmatch(
        r"You radiate a protective, unseeable (aura in a (\d+)-foot Emanation that "
        r"originates from you)\. (The aura is inactive while you have the "
        r"(Incapacitated) condition\.)",
        cl[n - 1],
    )
    assert m, cl[n - 1]
    aura = row(
        AOP,
        {
            "family": "feature_aura",
            "emanation_ft": int(m.group(2)),
            "inactive_while_holder_has": m.group(4).lower(),
        },
        src(CLASSES, cl, n, m.group(1)),
        [src(CLASSES, cl, n, m.group(3))],
    )
    n = one(cl, where, "saving throws")
    m = re.fullmatch(
        r"(You and your allies in the aura gain a bonus to saving throws equal to "
        r"your (Charisma) modifier \(minimum bonus of \+(\d+)\)\.)",
        cl[n - 1],
    )
    assert m, cl[n - 1]
    bonus = row(
        AOP,
        {
            "family": "aura_save_bonus",
            "modifier": m.group(2).lower(),
            "minimum": int(m.group(3)),
        },
        src(CLASSES, cl, n, m.group(1)),
    )
    n = one(cl, where, "another Paladin")
    m = re.fullmatch(
        r"(If another Paladin is present, a creature can benefit from only (one) "
        r"Aura of Protection at a time; (the creature chooses) which aura while in "
        r"them\.)",
        cl[n - 1],
    )
    assert m, cl[n - 1]
    exclusive = row(
        AOP,
        {
            "family": "aura_benefit_exclusivity",
            "at_most": {"one": 1}[m.group(2)],
            "beneficiary_chooses": True,
        },
        src(CLASSES, cl, n, m.group(1)),
    )
    return [aura, bonus, exclusive]


def expansion(cl: list[str]) -> list[dict[str, Any]]:
    n = one(cl, section(cl, "#### Level 18: Aura Expansion"), "Emanation")
    m = re.fullmatch(
        r"(Your (Aura of Protection) is now a (\d+)-foot Emanation\.)", cl[n - 1]
    )
    assert m, cl[n - 1]
    return [
        row(
            EXPANSION,
            {
                "family": "aura_size_replacement",
                "of": ref(AOP),
                "emanation_ft": int(m.group(3)),
            },
            src(CLASSES, cl, n, m.group(1)),
        )
    ]


def immunity_aura(
    cl: list[str], heading: str, key: tuple[str, str], start: int = 0
) -> list[dict[str, Any]]:
    """Two sentences, two sources: Immunity while in the aura, and an entering
    ally's condition without effect while there."""
    n = one(cl, section(cl, heading, start), "Immunity")
    m = re.fullmatch(
        r"(You and your allies have Immunity to the (\w+) condition while in your "
        r"Aura of Protection\.) (If a (\w+) ally enters the aura, that condition has "
        r"no effect on that ally while there\.)",
        cl[n - 1],
    )
    assert m, cl[n - 1]
    assert m.group(2) == m.group(4) and m.group(2) in CONDITIONS, cl[n - 1]
    return [
        row(
            key,
            {
                "family": "aura_condition_immunity",
                "condition": m.group(2).lower(),
                "aura": ref(AOP),
            },
            src(CLASSES, cl, n, m.group(1)),
            [src(CLASSES, cl, n, m.group(3))],
        )
    ]


def mindless(cl: list[str]) -> list[dict[str, Any]]:
    n = one(cl, section(cl, "#### Level 6: Mindless Rage"), "Immunity")
    m = re.fullmatch(
        r"(You have Immunity to the (\w+) and (\w+) conditions while your Rage is "
        r"active\.) (If you're (\w+) or (\w+) when you enter your Rage, the "
        r"condition ends on you\.)",
        cl[n - 1],
    )
    assert m, cl[n - 1]
    named = (m.group(2), m.group(3))
    assert named == (m.group(5), m.group(6)) == CONDITIONS, cl[n - 1]
    return [
        row(
            MINDLESS,
            {
                "family": "condition_immunity_while_active",
                "conditions": [c.lower() for c in named],
                "while_active": ref(RAGE),
            },
            src(CLASSES, cl, n, m.group(1)),
            [src(CLASSES, cl, n, m.group(4))],
        )
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", type=Path, default=REPO / ORACLE)
    parser.add_argument("--out", type=Path, default=HERE / "c25.json")
    args = parser.parse_args()
    recorded = args.base.resolve() == (REPO / ORACLE).resolve()
    if not recorded and args.out.resolve().parent == HERE:
        raise SystemExit("a non-recorded base may only be written outside the packet")
    if not args.base.exists():
        raise SystemExit(f"base not found: {args.base}")
    if recorded:
        assert sha(args.base) == ORACLE_SHA, "the recorded C24 oracle has changed"
    for rel, digest in CANDIDATE_PINS.items():
        assert sha(REPO / rel) == digest, f"{rel} is not the approved one"
    for name, digest in SOURCE_PINS.items():
        assert sha(REPO / SOURCES / name) == digest, f"{name} is not the pinned one"
    c24 = json.loads((REPO / C24_CANDIDATE).read_text(encoding="utf-8"))
    oracle = json.loads(args.base.read_text(encoding="utf-8"))
    check_base(oracle, c24)

    def read(name: str) -> list[str]:
        return (REPO / SOURCES / name).read_text(encoding="utf-8").splitlines()

    cl = read(CLASSES)
    devotion = section(cl, "### Paladin Subclass: Oath of Devotion")
    facts = [
        *award(read(PLAY)),
        *protection(cl),
        *expansion(cl),
        *immunity_aura(cl, "#### Level 10: Aura of Courage", COURAGE),
        *immunity_aura(cl, "#### Level 7: Aura of Devotion", DEVOTION, devotion.start),
        *mindless(cl),
    ]
    batch_of = {(r, c): b for r, c, b, _, _ in TARGETS}
    assert {(f["record_key"], f["component_key"]) for f in facts} == set(batch_of)
    reviewed = json.loads((HERE / "reviewed.json").read_text(encoding="utf-8"))
    base_rel = ORACLE if recorded else str(args.base)
    candidate: dict[str, Any] = {
        "candidate_id": "15d-C25-m1-award-auras-mindless-rage",
        "status": "RAW CANDIDATE: not accepted, recorded or published",
        "dry_run_base": not recorded,
        "anchored_successor_sha256": sha(args.base),
        "baseline": {
            "successor": "C24",
            "oracle": args.base.name,
            "release_version": oracle["release_binding"]["release_version"],
            "schema": oracle["representation_schema"]["version"],
        },
        "schema_delta": {
            "to": SCHEMA_37,
            "new_families": list(NEW_FAMILIES),
            "new_vocabulary": {},
            "new_vocabulary_members": {},
            "new_value_objects": [],
            "reused_families": [],
            "reused_vocabulary": ["AbilityScore", "ConditionKind"],
            "reused_value_objects": ["ComponentReference"],
        },
        "pins": {
            base_rel: sha(args.base),
            **{f"{SOURCES}/{k}": v for k, v in SOURCE_PINS.items()},
            **CANDIDATE_PINS,
        },
        "batches": {
            b: sorted(f"{r}/{c}" for r, c, bb, _, _ in TARGETS if bb == b)
            for b in (CAR, CL)
        },
        "facts": facts,
        "component_applicability": [],
        "handling_moves": [
            {"record_key": r, "component_key": c, "from": "prose_bound", "to": "mixed"}
            for r, c, _, h, _ in TARGETS
            if h == "prose_bound"
        ],
        "facts_added_to_mixed": [
            {"record_key": r, "component_key": c}
            for r, c, _, h, _ in TARGETS
            if h == "mixed"
        ],
        "reasons_kept": [
            {"record_key": r, "component_key": c, "irreducibility_reason_code": why}
            for r, c, _, _, why in TARGETS
            if why
        ],
        "left_prose_bound": [
            *c24["left_prose_bound"],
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
