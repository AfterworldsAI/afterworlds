"""CRD Issue 15d -- derive raw candidate C20 (Barbarian 7 Feral Instinct,
Barbarian 11 Relentless Rage, Barbarian 15 Persistent Rage, and the Hit Point
ceiling a Relentless success is held under).

REVIEW MATERIAL ONLY: accepts, records and changes nothing. Standard library
only, so it reads no project code. Run from the checkout's root:

    python review-15d-m1/candidate-c20/derive_c20.py

Reads the pinned classes.md and playing-the-game.md, the C19 raw candidate and
the **recorded** C19 successor, and writes ``c20.json``: six facts on four
prose_bound components of two batches (``classes`` and
``combat-damage-breaking``), each parsed from its source line. All four move
prose_bound -> mixed. Lines are found by section and wording, never by number.

No fabricated base. The default base is the recorded ``oracles/...-c19.json``;
it must be at schema 31, hold every C19 fact and the Rage facts C20 refers
to, and hold none of C20's. ``--base`` may name another file only together
with ``--out`` outside this directory, so a dry run can never become
``c20.json``.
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
CLASSES, PLAYING = "classes.md", "playing-the-game.md"
ORACLE = (
    "src/afterworlds/ingestion/mechanical/oracles/"
    "srd-5-2-1-corpus-8781d4e0-a3b-c19.json"
)
ORACLE_SHA = "bac6df17d9b3e472431b6995ab11b455518f473151a2b70940f16b38b89010e7"  # noqa: E501  # pragma: allowlist secret
C19_CANDIDATE = "review-15d-m1/candidate-c19/c19.json"
CANDIDATE_PINS = {
    C19_CANDIDATE: "14e61d2e5217bc901dbcb812624e352f84dd6a35c2f50b510adf987c9170dc7d",  # noqa: E501  # pragma: allowlist secret
}
SOURCE_PINS = {
    CLASSES: "2012dfa34600116f1e0d8383012e8cc597404bfad4d2e985145746bc4980e5bb",  # noqa: E501  # pragma: allowlist secret
    PLAYING: "7110c6ed7dca81776a346cd03665011aabc7ff11db8d85d6c010e7b7d473de76",  # noqa: E501  # pragma: allowlist secret
}
SCHEMA_31 = (
    "5d-representation-schema-31",
    "a7a29f4e1f8e55453fd4cf2cc365adcfb5d027ffe39f6a392754f5443e33234c",  # pragma: allowlist secret  # noqa: E501
)
SCHEMA_32 = "5d-representation-schema-32"
BARBARIAN, RAGE = "classes.barbarian", "classes.barbarian.rage"
RELENTLESS = "classes.barbarian.relentless_rage"
PERSISTENT = "classes.barbarian.persistent_rage"
HEALING = "play.damage_and_healing"
FERAL = "classes.barbarian.feral_instinct"
#: The four prose-bound components C20 types: (record, component, batch).
TARGETS = (
    (RELENTLESS, "relentless_rage", "classes"),
    (PERSISTENT, "persistent_rage", "classes"),
    (HEALING, "receiving_healing", "combat-damage-breaking"),
    (FERAL, "feral_instinct", "classes"),
)
#: The Rage facts C20's references name: (component, family) the base must hold.
REFERRED = (("rage", "feature_uses"), ("duration", "effect_lasts"))
REFERRED_ENDS_EARLY = ("duration", "effect_ends_early")
#: C19's ``not_in_this_candidate`` rows C20 now types.
SUPERSEDED_NOT_IN = ([331],)
WORDS = {"twice": 2}
ABILITIES = {"Constitution": "constitution"}
UNITS = {"minutes": "minute"}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def section(lines: list[str], heading: str) -> range:
    """0-based indices of a heading's section, heading to the next heading."""
    start = lines.index(heading)
    end = next(i for i in range(start + 1, len(lines)) if lines[i].startswith("#"))
    return range(start, end)


def one(lines: list[str], where: range, needle: str) -> int:
    """The 1-based number of the one line in *where* holding *needle*."""
    (n,) = [i + 1 for i in where if needle in lines[i]]
    return n


def src(file: str, lines: list[str], n: int, clause: str) -> dict[str, Any]:
    assert clause in lines[n - 1], (file, n, clause)
    return {"file": file, "line": n, "quote": lines[n - 1], "clause": clause}


def check_base(oracle: dict[str, Any], c19: dict[str, Any]) -> None:
    """The base is recorded C19: schema 31, every C19 fact in place, the Rage
    facts C20 refers to present, and every C20 target prose-bound and
    fact-free."""
    schema = oracle["representation_schema"]
    assert (schema["version"], schema["hash"]) == SCHEMA_31, schema
    comps = {
        (c["record_key"], c["semantic_key"]): c
        for c in oracle["representation"]["components"]
    }
    kinds = {r["semantic_key"]: r["kind"] for r in oracle["representation"]["records"]}
    for f in c19["facts"]:
        held = comps[(f["record_key"], f["component_key"])]["facts"]
        assert f["fact"] in held, ("C19 fact missing from the base", f["fact"])
    for component, family in (*REFERRED, REFERRED_ENDS_EARLY):
        held = [f["family"] for f in comps[(RAGE, component)]["facts"]]
        assert held.count(family) == 1, (component, family, held)
    for record, component, _ in TARGETS:
        c = comps[(record, component)]
        assert (c["handling"], c["irreducibility_reason_code"], c["facts"]) == (
            "prose_bound",
            None,
            [],
        ), (record, component, c["handling"], c["facts"])
    assert kinds[RELENTLESS] == kinds[PERSISTENT] == kinds[RAGE] == "class_feature"
    assert kinds[FERAL] == "class_feature"
    assert kinds[HEALING] == "general_rule" and kinds[BARBARIAN] == "class"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", type=Path, default=REPO / ORACLE)
    parser.add_argument("--out", type=Path, default=HERE / "c20.json")
    args = parser.parse_args()
    recorded = args.base.resolve() == (REPO / ORACLE).resolve()
    if not recorded and args.out.resolve().parent == HERE:
        raise SystemExit("a non-recorded base may only be written outside the packet")
    if not args.base.exists():
        raise SystemExit(f"base not found: {args.base}")
    if recorded:
        assert sha(args.base) == ORACLE_SHA, "the recorded C19 oracle has changed"
    for rel, digest in CANDIDATE_PINS.items():
        assert sha(REPO / rel) == digest, f"{rel} is not the approved one"
    for name, digest in SOURCE_PINS.items():
        assert sha(REPO / SOURCES / name) == digest, f"{name} is not the pinned one"
    c19 = json.loads((REPO / C19_CANDIDATE).read_text(encoding="utf-8"))
    oracle = json.loads(args.base.read_text(encoding="utf-8"))
    check_base(oracle, c19)

    cl = (REPO / SOURCES / CLASSES).read_text(encoding="utf-8").splitlines()
    pg = (REPO / SOURCES / PLAYING).read_text(encoding="utf-8").splitlines()

    def fact(
        record: str, component: str, payload: dict[str, Any], source: dict[str, Any]
    ) -> dict[str, Any]:
        return {
            "record_key": record,
            "component_key": component,
            "fact": payload,
            "source": source,
        }

    facts = []
    # Relentless Rage: the save, its DC, its step and reset, the Hit Points.
    where = section(cl, "#### Level 11: Relentless Rage")
    n = one(cl, where, "If you drop to 0 Hit Points while your Rage is active")
    m = re.search(
        r"If you drop to 0 Hit Points while your Rage is active and don't die "
        r"outright, you can make a DC (\d+) (\w+) saving throw\. If you succeed, "
        r"your Hit Points instead change to a number equal to (\w+) your "
        r"(Barbarian) level\.",
        cl[n - 1],
    )
    assert m, cl[n - 1]
    dc = int(m.group(1))
    k = one(cl, where, "Each time you use this feature after the first")
    step = re.fullmatch(
        r"Each time you use this feature after the first, the DC increases by "
        r"(\d+)\. When you finish a (Short) or (Long) Rest, the DC resets to (\d+)\.",
        cl[k - 1],
    )
    assert step and int(step.group(4)) == dc, cl[k - 1]
    row = fact(
        RELENTLESS,
        "relentless_rage",
        {
            "family": "zero_hit_point_save_option",
            "while_active": {"record_key": RAGE, "component_key": "rage"},
            "save": ABILITIES[m.group(2)],
            "dc": dc,
            "dc_increase_per_later_use": int(step.group(1)),
            "dc_resets_on_finishing": [
                f"{step.group(2).lower()}_rest",
                f"{step.group(3).lower()}_rest",
            ],
            "hit_points_on_success": {
                "class_record_key": f"classes.{m.group(4).lower()}",
                "times": WORDS[m.group(3)],
            },
        },
        src(CLASSES, cl, n, m.group(0)),
    )
    row["more_sources"] = [src(CLASSES, cl, k, cl[k - 1])]
    facts.append(row)
    # Persistent Rage: the Initiative regain, then the duration and its end.
    where = section(cl, "#### Level 15: Persistent Rage")
    n = one(cl, where, "When you roll Initiative")
    m = re.fullmatch(
        r"When you roll Initiative, you can regain all expended uses of Rage\. After "
        r"you regain uses of Rage in this way, you can't do so again until you "
        r"finish a (Long) Rest\.",
        cl[n - 1],
    )
    assert m, cl[n - 1]
    facts.append(
        fact(
            PERSISTENT,
            "persistent_rage",
            {
                "family": "feature_use_restoration",
                "uses_of": {"record_key": RAGE, "component_key": "rage"},
                "on": "rolling_initiative",
                "not_again_until_finishing": f"{m.group(1).lower()}_rest",
            },
            src(CLASSES, cl, n, m.group(0)),
        )
    )
    n = one(cl, where, "In addition, your Rage is so fierce")
    m = re.search(
        r"it now lasts for (\d+) (minutes) without you needing to do anything to "
        r"extend it from round to round\.",
        cl[n - 1],
    )
    assert m, cl[n - 1]
    facts.append(
        fact(
            PERSISTENT,
            "persistent_rage",
            {
                "family": "effect_duration_replacement",
                "of": {"record_key": RAGE, "component_key": "duration"},
                "lasts": {
                    "amount": int(m.group(1)),
                    "unit": UNITS[m.group(2)],
                    "or_until": None,
                },
            },
            src(CLASSES, cl, n, m.group(0)),
        )
    )
    m = re.search(
        r"Your Rage ends early if you have the (Unconscious) condition \(not just "
        r"the Incapacitated condition\) or don (Heavy) armor\.",
        cl[n - 1],
    )
    assert m, cl[n - 1]
    facts.append(
        fact(
            PERSISTENT,
            "persistent_rage",
            {
                "family": "effect_ends_early_replacement",
                "of": {"record_key": RAGE, "component_key": "duration"},
                "when": [
                    {"dons_armor": None, "has_condition": m.group(1).lower()},
                    {"dons_armor": m.group(2).lower(), "has_condition": None},
                ],
            },
            src(CLASSES, cl, n, m.group(0)),
        )
    )
    # The Hit Point ceiling, from the Healing paragraph.
    n = one(pg, section(pg, "### Healing"), "When you receive healing")
    clause = "Your Hit Points can't exceed your Hit Point maximum"
    facts.append(
        fact(
            HEALING,
            "receiving_healing",
            {"family": "hit_point_ceiling", "at_most": "hit_point_maximum"},
            src(PLAYING, pg, n, clause),
        )
    )
    # Feral Instinct: the accepted advantage family, on the subject's Initiative.
    n = one(cl, section(cl, "#### Level 7: Feral Instinct"), "on Initiative rolls")
    m = re.fullmatch(
        r"Your instincts are so honed that you have (Advantage) on (Initiative) "
        r"rolls\.",
        cl[n - 1],
    )
    assert m, cl[n - 1]
    facts.append(
        fact(
            FERAL,
            "feral_instinct",
            {
                "family": "advantage",
                "roll": {
                    "ability": None,
                    "actor": "subject",
                    "context": m.group(2).lower(),
                },
                "state": m.group(1).lower(),
            },
            src(CLASSES, cl, n, m.group(0)),
        )
    )

    superseded = [
        g for g in c19["not_in_this_candidate"] if g.get("lines") in SUPERSEDED_NOT_IN
    ]
    assert len(superseded) == len(SUPERSEDED_NOT_IN), superseded
    reviewed = json.loads((HERE / "reviewed.json").read_text(encoding="utf-8"))
    base_rel = ORACLE if recorded else str(args.base)
    candidate = {
        "candidate_id": "15d-C20-relentless-and-persistent-rage",
        "status": "RAW CANDIDATE: not accepted, recorded or published",
        "dry_run_base": not recorded,
        "anchored_successor_sha256": sha(args.base),
        "baseline": {
            "successor": "C19",
            "oracle": args.base.name,
            "release_version": oracle["release_binding"]["release_version"],
            "schema": oracle["representation_schema"]["version"],
        },
        "schema_delta": {
            "to": SCHEMA_32,
            "new_families": sorted(
                {
                    "zero_hit_point_save_option",
                    "feature_use_restoration",
                    "effect_duration_replacement",
                    "effect_ends_early_replacement",
                    "hit_point_ceiling",
                }
            ),
            "new_vocabulary": {
                "HitPointCeiling": ["hit_point_maximum"],
                "UseRestorationEvent": ["rolling_initiative"],
            },
            "new_value_objects": ["ClassLevelMultiple"],
            "reused_families": ["advantage"],
            "reused_vocabulary": [
                "AbilityScore",
                "AdvantageState",
                "EarlyEnd",
                "ElapsedSpan",
                "RestKind",
                "RollActor",
                "RollContext",
            ],
        },
        "pins": {
            base_rel: sha(args.base),
            **{f"{SOURCES}/{k}": v for k, v in SOURCE_PINS.items()},
            **CANDIDATE_PINS,
        },
        "batches": {
            b: sorted({f"{r}/{c}" for r, c, bb in TARGETS if bb == b})
            for b in ("classes", "combat-damage-breaking")
        },
        "facts": facts,
        "handling_moves": [
            {"record_key": r, "component_key": c, "from": "prose_bound", "to": "mixed"}
            for r, c, _ in TARGETS
        ],
        "left_prose_bound": [
            *c19["left_prose_bound"],
            *reviewed.pop("left_prose_bound_added"),
        ],
        "supersedes_c19_not_in_this_candidate": superseded,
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
        len(candidate["handling_moves"]),
        "handling moves,",
        "DRY RUN base" if not recorded else "recorded base",
    )


if __name__ == "__main__":
    main()
