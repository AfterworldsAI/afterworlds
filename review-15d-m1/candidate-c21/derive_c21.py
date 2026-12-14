"""CRD Issue 15d -- derive raw candidate C21 (Barbarian 2 Danger Sense and
monster Regeneration).

REVIEW MATERIAL ONLY: accepts, records and changes nothing. Standard library
only, so it reads no project code. Run from the checkout's root:

    python review-15d-m1/candidate-c21/derive_c21.py

Reads the pinned classes.md and monsters-A-Z.md, the C20 raw candidate and the
**recorded** C20 successor, and writes ``c21.json``:

* ``classes``: one fact and one component applicability on the prose_bound
  ``classes.barbarian.danger_sense/danger_sense``, which moves to mixed;
* ``monsters``: one ``creature_regeneration`` fact (schema 33) on each of the
  Troll, Troll Limb, Oni and Shield Guardian ``traits`` components. Three move
  prose_bound -> mixed; the Troll's is already mixed and keeps its facts.

Each is parsed from its source line. Lines are found by section and wording,
never by number.

No fabricated base. The default base is the recorded ``oracles/...-c20.json``;
it must be at schema 32, hold every C20 fact, and hold none of C21's.
``--base`` may name another file only together with ``--out`` outside this
directory, so a dry run can never become ``c21.json``.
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
CLASSES, MONSTERS = "classes.md", "monsters-A-Z.md"
ORACLE = (
    "src/afterworlds/ingestion/mechanical/oracles/"
    "srd-5-2-1-corpus-8781d4e0-a3b-c20.json"
)
ORACLE_SHA = "a2977e16fc83198e264e0535691c2956fce979052628d65a1b266ba1bb00b389"  # noqa: E501  # pragma: allowlist secret
C20_CANDIDATE = "review-15d-m1/candidate-c20/c20.json"
CANDIDATE_PINS = {
    C20_CANDIDATE: "4ecaca8de003fe5ddde457da590069c1149c3a6a90db22d594f63bbdef36bd3e",  # noqa: E501  # pragma: allowlist secret
}
SOURCE_PINS = {
    CLASSES: "2012dfa34600116f1e0d8383012e8cc597404bfad4d2e985145746bc4980e5bb",  # noqa: E501  # pragma: allowlist secret
    MONSTERS: "e6581e2a330cd900dacbc321d9cb9533362f3b81e3f4adef342baf1b1a4864c2",  # noqa: E501  # pragma: allowlist secret
}
SCHEMA_32 = (
    "5d-representation-schema-32",
    "0019fd65c81f33b98a9519113907d3b7cf6b5175b4d88e8750229101db40ec25",  # pragma: allowlist secret  # noqa: E501
)
SCHEMA_33 = "5d-representation-schema-33"
DANGER = ("classes.barbarian.danger_sense", "danger_sense")
#: (creature record, the ``### `` heading its stat block prints under).
REGENERATORS = (
    ("monsters.troll.troll", "### Troll"),
    ("monsters.troll.troll_limb", "### Troll Limb"),
    ("monsters.oni.oni", "### Oni"),
    ("monsters.shield_guardian.shield_guardian", "### Shield Guardian"),
)
#: The components C21 types: (record, component, batch, base handling).
TARGETS = (
    (*DANGER, "classes", "prose_bound"),
    ("monsters.troll.troll", "traits", "monsters", "mixed"),
    ("monsters.troll.troll_limb", "traits", "monsters", "prose_bound"),
    ("monsters.oni.oni", "traits", "monsters", "prose_bound"),
    ("monsters.shield_guardian.shield_guardian", "traits", "monsters", "prose_bound"),
)
ABILITIES = {"Dexterity": "dexterity"}
ROLLS = {"saving throws": "saving_throw"}
CONDITIONS = {"Incapacitated": "incapacitated"}
DAMAGE = {"Acid": "acid", "Fire": "fire"}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def section(lines: list[str], heading: str, start: int = 0) -> range:
    """0-based indices of a heading's section, heading to the next heading of
    the same or a higher level."""
    begin = lines.index(heading, start)
    level = len(heading) - len(heading.lstrip("#"))
    end = next(
        i
        for i in range(begin + 1, len(lines))
        if lines[i].startswith("#")
        and len(lines[i]) - len(lines[i].lstrip("#")) <= level
    )
    return range(begin, end)


def one(lines: list[str], where: range, needle: str) -> int:
    """The 1-based number of the one line in *where* holding *needle*."""
    (n,) = [i + 1 for i in where if needle in lines[i]]
    return n


def src(file: str, lines: list[str], n: int, clause: str) -> dict[str, Any]:
    assert clause in lines[n - 1], (file, n, clause)
    return {"file": file, "line": n, "quote": lines[n - 1], "clause": clause}


def check_base(oracle: dict[str, Any], c20: dict[str, Any]) -> None:
    """The base is recorded C20: schema 32, every C20 fact in place, and each
    C21 target in its expected handling, unconditioned and holding no family
    C21 adds."""
    schema = oracle["representation_schema"]
    assert (schema["version"], schema["hash"]) == SCHEMA_32, schema
    comps = {
        (c["record_key"], c["semantic_key"]): c
        for c in oracle["representation"]["components"]
    }
    kinds = {r["semantic_key"]: r["kind"] for r in oracle["representation"]["records"]}
    for f in c20["facts"]:
        held = comps[(f["record_key"], f["component_key"])]["facts"]
        assert f["fact"] in held, ("C20 fact missing from the base", f["fact"])
    for record, component, _, handling in TARGETS:
        c = comps[(record, component)]
        assert (
            c["handling"],
            c["irreducibility_reason_code"],
            c["options"],
            c["applies_when"],
            c["fact_qualifiers"],
        ) == (handling, None, [], None, []), (record, component, c)
        assert not [
            f
            for f in c["facts"]
            if f["family"] in ("creature_regeneration", "advantage")
        ], (record, component)
        if handling == "prose_bound":
            assert c["facts"] == [], (record, component)
    assert kinds[DANGER[0]] == "class_feature"
    assert all(kinds[r] == "creature" for r, _ in REGENERATORS)
    assert "creature_regeneration" not in {
        f["family"] for c in comps.values() for f in c["facts"]
    }


def regeneration(ml: list[str], record: str, heading: str) -> dict[str, Any]:
    """The one Regeneration trait of *record*'s stat block, parsed."""
    block = section(ml, heading)
    traits = section(ml, "#### Traits", block.start)
    assert traits.start in block, (record, "no Traits section in the block")
    n = one(ml, traits, "**_Regeneration._**")
    line = ml[n - 1]
    m = re.fullmatch(
        r"\*\*_Regeneration\._\*\* The (\w+) regains (\d+) Hit Points at the start "
        r"of each of its turns(?: if it has at least (\d+) Hit Points?)?\.(.*)",
        line,
    )
    assert m, line
    who, rest = m.group(1), m.group(4).strip()
    suppressed: list[str] = []
    suppressed_turn = None
    dies_only = False
    if rest:
        r = re.fullmatch(
            rf"If the {who} takes (Acid) or (Fire) damage, this trait doesn't "
            rf"function on the {who}'s (next) turn\. The {who} dies only if it "
            r"starts its turn with 0 Hit Points and doesn't regenerate\.",
            rest,
        )
        assert r, rest
        suppressed = [DAMAGE[r.group(1)], DAMAGE[r.group(2)]]
        suppressed_turn = r.group(3)
        dies_only = True
    return {
        "record_key": record,
        "component_key": "traits",
        "fact": {
            "family": "creature_regeneration",
            "entry": "Regeneration",
            "section": "trait",
            "subject": "self",
            "hit_points": int(m.group(2)),
            "at": "start_of_turn",
            "turn_of": "source",
            "minimum_hit_points": int(m.group(3)) if m.group(3) else None,
            "suppressed_by": suppressed,
            "suppressed_turn": suppressed_turn,
            "death_only_if_starts_turn_at_zero_without_regenerating": dies_only,
        },
        "source": src(MONSTERS, ml, n, line.split("._** ", 1)[1]),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", type=Path, default=REPO / ORACLE)
    parser.add_argument("--out", type=Path, default=HERE / "c21.json")
    args = parser.parse_args()
    recorded = args.base.resolve() == (REPO / ORACLE).resolve()
    if not recorded and args.out.resolve().parent == HERE:
        raise SystemExit("a non-recorded base may only be written outside the packet")
    if not args.base.exists():
        raise SystemExit(f"base not found: {args.base}")
    if recorded:
        assert sha(args.base) == ORACLE_SHA, "the recorded C20 oracle has changed"
    for rel, digest in CANDIDATE_PINS.items():
        assert sha(REPO / rel) == digest, f"{rel} is not the approved one"
    pins = SOURCE_PINS
    for name, digest in pins.items():
        assert sha(REPO / SOURCES / name) == digest, f"{name} is not the pinned one"
    c20 = json.loads((REPO / C20_CANDIDATE).read_text(encoding="utf-8"))
    oracle = json.loads(args.base.read_text(encoding="utf-8"))
    check_base(oracle, c20)

    cl = (REPO / SOURCES / CLASSES).read_text(encoding="utf-8").splitlines()
    ml = (REPO / SOURCES / MONSTERS).read_text(encoding="utf-8").splitlines()
    # Danger Sense: the accepted advantage family on the subject's Dexterity
    # saves, unless the subject has the Incapacitated condition.
    n = one(cl, section(cl, "#### Level 2: Danger Sense"), "unless you have the")
    m = re.search(
        r"You have (Advantage) on (Dexterity) (saving throws) unless you have the "
        r"(Incapacitated) condition\.",
        cl[n - 1],
    )
    assert m, cl[n - 1]
    facts = [
        {
            "record_key": DANGER[0],
            "component_key": DANGER[1],
            "fact": {
                "family": "advantage",
                "roll": {
                    "ability": ABILITIES[m.group(2)],
                    "actor": "subject",
                    "context": ROLLS[m.group(3)],
                },
                "state": m.group(1).lower(),
            },
            "source": src(CLASSES, cl, n, m.group(0)),
        }
    ]
    unless = re.search(r"unless you have the (\w+) condition", m.group(0))
    assert unless and unless.group(1) == m.group(4)
    applicability = [
        {
            "record_key": DANGER[0],
            "component_key": DANGER[1],
            "applies_when": {
                "kind": "condition_state",
                "condition": CONDITIONS[unless.group(1)],
                "negated": True,
            },
            "source": src(CLASSES, cl, n, unless.group(0)),
        }
    ]
    # Regeneration: one fact per stat block, in TARGETS order.
    facts.extend(regeneration(ml, record, heading) for record, heading in REGENERATORS)
    reviewed = json.loads((HERE / "reviewed.json").read_text(encoding="utf-8"))
    base_rel = ORACLE if recorded else str(args.base)
    candidate = {
        "candidate_id": "15d-C21-danger-sense-and-regeneration",
        "status": "RAW CANDIDATE: not accepted, recorded or published",
        "dry_run_base": not recorded,
        "anchored_successor_sha256": sha(args.base),
        "baseline": {
            "successor": "C20",
            "oracle": args.base.name,
            "release_version": oracle["release_binding"]["release_version"],
            "schema": oracle["representation_schema"]["version"],
        },
        "schema_delta": {
            "to": SCHEMA_33,
            "new_families": ["creature_regeneration"],
            "new_vocabulary": {},
            "new_value_objects": [],
            "reused_families": ["advantage"],
            "reused_vocabulary": [
                "AbilityScore",
                "AdvantageState",
                "ApplicabilityKind",
                "ConditionKind",
                "DamageType",
                "EntrySection",
                "EntrySubject",
                "RecurrenceBoundary",
                "RollActor",
                "RollContext",
                "TurnOwner",
                "TurnWhich",
            ],
        },
        "pins": {
            base_rel: sha(args.base),
            **{f"{SOURCES}/{k}": v for k, v in pins.items()},
            **CANDIDATE_PINS,
        },
        "batches": {
            b: sorted(f"{r}/{c}" for r, c, bb, _ in TARGETS if bb == b)
            for b in ("classes", "monsters")
        },
        "facts": facts,
        "component_applicability": applicability,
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
            *c20["left_prose_bound"],
            *reviewed.pop("left_prose_bound_added"),
        ],
    }
    candidate.update(reviewed)
    args.out.write_text(
        json.dumps(candidate, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(
        len(facts),
        "facts,",
        len(applicability),
        "applicability,",
        len(candidate["handling_moves"]),
        "handling moves,",
        "DRY RUN base" if not recorded else "recorded base",
    )


if __name__ == "__main__":
    main()
