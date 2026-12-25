"""CRD Issue 15d -- derive raw candidate C27 (#231 M1: the seven pure Parry
Reactions, the Sphinx of Wonder's Burst of Ingenuity and the marilith's
Reactive).

REVIEW MATERIAL ONLY: accepts, records and changes nothing. Standard library
only, so it reads no project code. Run from the checkout's root:

    python review-15d-m1/native-c27/candidate/derive_c27.py

Reads the pinned monsters-A-Z.md, the C26 raw candidate and the **recorded**
C26 successor, and writes ``c27.json``, all in the ``monsters`` batch:

* ``creature_hit_armor_class_reaction`` on the Reactions of the Bandit
  Captain, Erinyes, Gladiator, Knight, Marilith, Noble and Veteran Warrior;
* ``creature_roll_bonus_reaction`` on the Sphinx of Wonder's Reactions;
* ``creature_reaction_allowance`` on the Marilith's Traits.

Each value is parsed from its source line; lines are found by stat block and
wording, never by number. The default base is the recorded
``oracles/...-c26.json`` at schema 38. ``--base`` may name another file only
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
REPO = HERE.parents[2]
SOURCES = "docs/sources/community/dnd-5e-srd-markdown"
MONSTERS = "monsters-A-Z.md"
ORACLE = (
    "src/afterworlds/ingestion/mechanical/oracles/"
    "srd-5-2-1-corpus-8781d4e0-a3b-c26.json"
)
ORACLE_SHA = "66910f563dbc423b900bdddcb0f24eb53d38daca5bb94d9b7f8d59ed61829440"  # noqa: E501  # pragma: allowlist secret
C26_CANDIDATE = "review-15d-m1/native-c26/candidate/c26.json"
CANDIDATE_PINS = {
    C26_CANDIDATE: "3480efd519e36e4dcf409250c292e361554ca80ac3c6782d6dc3347e55638181",  # noqa: E501  # pragma: allowlist secret
}
SOURCE_PINS = {
    MONSTERS: "e6581e2a330cd900dacbc321d9cb9533362f3b81e3f4adef342baf1b1a4864c2",  # noqa: E501  # pragma: allowlist secret
}
SCHEMA_38 = (
    "5d-representation-schema-38",
    "b919a86fb31928555013ec9f93d635041c6ed35b0e5984fedc35809b9f803f29",  # pragma: allowlist secret  # noqa: E501
)
SCHEMA_39 = "5d-representation-schema-39"
NEW_FAMILIES = (
    "creature_hit_armor_class_reaction",
    "creature_reaction_allowance",
    "creature_roll_bonus_reaction",
)
MON = "monsters"
#: Each Parry: (stat block heading, record, the name the line uses).
PARRY = (
    ("### Bandit Captain", "monsters.bandits.bandit_captain", "bandit"),
    ("### Erinyes", "monsters.erinyes.erinyes", "erinyes"),
    ("### Gladiator", "monsters.gladiator.gladiator", "gladiator"),
    ("### Knight", "monsters.knight.knight", "knight"),
    ("### Marilith", "monsters.marilith.marilith", "marilith"),
    ("### Noble", "monsters.noble.noble", "noble"),
    ("### Veteran Warrior", "monsters.warriors.veteran_warrior", "warrior"),
)
SPHINX = ("monsters.sphinxes.sphinx_of_wonder", "reactions")
MARILITH = ("monsters.marilith.marilith", "traits")
#: The components C27 types: (record, component, batch, base handling).
TARGETS = (
    *((record, "reactions", MON, "prose_bound") for _, record, _ in PARRY),
    (*SPHINX, MON, "mixed"),
    (*MARILITH, MON, "mixed"),
)
#: Each mixed target's facts in the base, by family.
MIXED_BASE = {
    SPHINX: ["creature_entry_usage"],
    MARILITH: ["creature_roll_modifier"],
}
#: The Sphinx's accepted 2/Day, which Burst's uses are.
BURST_USAGE = {
    "entry": "Burst of Ingenuity",
    "family": "creature_entry_usage",
    "forms": [],
    "in_lair": None,
    "kind": "per_day",
    "minimum_d6": None,
    "recharge_after_long_rest": None,
    "requires_entry": None,
    "section": "reaction",
    "uses": 2,
}
ROLLS = {"an ability check": "ability_check", "a saving throw": "saving_throw"}
WORDS = {"one": 1}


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


def under(lines: list[str], block: range, subsection: str, n: int) -> bool:
    """Whether line *n* sits under the block's ``#### <subsection>``."""
    heads = [i for i in block if lines[i].startswith("#### ") and i < n - 1]
    return bool(heads) and lines[heads[-1]] == f"#### {subsection}"


def src(file: str, lines: list[str], n: int, clause: str) -> dict[str, Any]:
    assert clause in lines[n - 1], (file, n, clause)
    return {"file": file, "line": n, "quote": lines[n - 1], "clause": clause}


def row(
    key: tuple[str, str],
    fact: dict[str, Any],
    source: dict[str, Any],
    more: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """One fact; each clause is plain text (no markdown), so it can be found in
    the component's bound span text."""
    out = {
        "record_key": key[0],
        "component_key": key[1],
        "fact": fact,
        "source": source,
    }
    if more:
        out["more_sources"] = more
    return out


def check_base(oracle: dict[str, Any], c26: dict[str, Any]) -> None:
    """The base is recorded C26: schema 38, every C26 fact in place, each C27
    target in its expected handling and facts, the Sphinx's 2/Day in place, the
    records creatures, and no family C27 adds anywhere."""
    schema = oracle["representation_schema"]
    assert (schema["version"], schema["hash"]) == SCHEMA_38, schema
    comps = {
        (c["record_key"], c["semantic_key"]): c
        for c in oracle["representation"]["components"]
    }
    kinds = {r["semantic_key"]: r["kind"] for r in oracle["representation"]["records"]}
    for f in c26["facts"]:
        held = comps[(f["record_key"], f["component_key"])]["facts"]
        assert f["fact"] in held, ("C26 fact missing from the base", f["fact"])
    for record, component, _, handling in TARGETS:
        c = comps[(record, component)]
        assert (
            c["handling"],
            c["irreducibility_reason_code"],
            c["options"],
            c["applies_when"],
            c["fact_qualifiers"],
        ) == (handling, None, [], None, []), (record, component, c)
        families = [f["family"] for f in c["facts"]]
        assert families == MIXED_BASE.get((record, component), []), (record, families)
        assert kinds[record] == "creature", (record, kinds.get(record))
    assert comps[SPHINX]["facts"] == [BURST_USAGE], comps[SPHINX]["facts"]
    every = [
        f
        for c in comps.values()
        for f in (*c["facts"], *(g for o in c["options"] for g in o["facts"]))
    ]
    assert not {f["family"] for f in every} & set(NEW_FAMILIES)


def parries(mo: list[str]) -> list[dict[str, Any]]:
    out = []
    for heading, record, name in PARRY:
        block = section(mo, heading)
        n = one(mo, block, "**_Parry._**")
        assert under(mo, block, "Reactions", n), (heading, n)
        m = re.fullmatch(
            rf"\*\*_(Parry)\._\*\* _Trigger:_ (The {name} is hit by a (melee) attack "
            rf"roll (while holding a weapon)\.) _Response:_ (The {name} adds (\d+) to "
            rf"its AC against that attack, possibly causing it to miss\.)",
            mo[n - 1],
        )
        assert m, mo[n - 1]
        out.append(
            row(
                (record, "reactions"),
                {
                    "family": "creature_hit_armor_class_reaction",
                    "entry": m.group(1),
                    "section": "reaction",
                    "range_class": m.group(3),
                    "requires_holding_weapon": bool(m.group(4)),
                    "armor_class_bonus": int(m.group(6)),
                },
                src(MONSTERS, mo, n, m.group(2)),
                [src(MONSTERS, mo, n, m.group(5))],
            )
        )
    return out


def burst(mo: list[str]) -> list[dict[str, Any]]:
    block = section(mo, "### Sphinx of Wonder")
    n = one(mo, block, "Burst of Ingenuity")
    assert under(mo, block, "Reactions", n), n
    m = re.fullmatch(
        r"\*\*_(Burst of Ingenuity) \(\d/Day\)\._\*\* _Trigger:_ (The sphinx or "
        r"another creature within (\d+) feet makes (an ability check) or "
        r"(a saving throw)\.) _Response:_ (The sphinx adds (\d+) to the roll\.)",
        mo[n - 1],
    )
    assert m, mo[n - 1]
    return [
        row(
            SPHINX,
            {
                "family": "creature_roll_bonus_reaction",
                "entry": m.group(1),
                "section": "reaction",
                "rolls": [ROLLS[m.group(4)], ROLLS[m.group(5)]],
                "also_others_within_ft": int(m.group(3)),
                "bonus": int(m.group(7)),
            },
            src(MONSTERS, mo, n, m.group(2)),
            [src(MONSTERS, mo, n, m.group(6))],
        )
    ]


def reactive(mo: list[str]) -> list[dict[str, Any]]:
    block = section(mo, "### Marilith")
    n = one(mo, block, "**_Reactive._**")
    assert under(mo, block, "Traits", n), n
    m = re.fullmatch(
        r"\*\*_(Reactive)\._\*\* (The marilith can take (one) Reaction on every turn "
        r"of combat\.)",
        mo[n - 1],
    )
    assert m, mo[n - 1]
    return [
        row(
            MARILITH,
            {
                "family": "creature_reaction_allowance",
                "entry": m.group(1),
                "section": "trait",
                "reactions_per_turn": WORDS[m.group(3)],
            },
            src(MONSTERS, mo, n, m.group(2)),
        )
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", type=Path, default=REPO / ORACLE)
    parser.add_argument("--out", type=Path, default=HERE / "c27.json")
    args = parser.parse_args()
    recorded = args.base.resolve() == (REPO / ORACLE).resolve()
    if not recorded and args.out.resolve().parent == HERE:
        raise SystemExit("a non-recorded base may only be written outside the packet")
    if not args.base.exists():
        raise SystemExit(f"base not found: {args.base}")
    if recorded:
        assert sha(args.base) == ORACLE_SHA, "the recorded C26 oracle has changed"
    for rel, digest in CANDIDATE_PINS.items():
        assert sha(REPO / rel) == digest, f"{rel} is not the approved one"
    for name, digest in SOURCE_PINS.items():
        assert sha(REPO / SOURCES / name) == digest, f"{name} is not the pinned one"
    c26 = json.loads((REPO / C26_CANDIDATE).read_text(encoding="utf-8"))
    oracle = json.loads(args.base.read_text(encoding="utf-8"))
    check_base(oracle, c26)
    mo = (REPO / SOURCES / MONSTERS).read_text(encoding="utf-8").splitlines()
    facts = [*parries(mo), *burst(mo), *reactive(mo)]
    batch_of = {(r, c): b for r, c, b, _ in TARGETS}
    assert len(facts) == len(batch_of)
    assert {(f["record_key"], f["component_key"]) for f in facts} == set(batch_of)
    reviewed = json.loads((HERE / "reviewed.json").read_text(encoding="utf-8"))
    base_rel = ORACLE if recorded else str(args.base)
    candidate: dict[str, Any] = {
        "candidate_id": "15d-C27-m1-parry-burst-reactive",
        "status": "RAW CANDIDATE: not accepted, recorded or published",
        "dry_run_base": not recorded,
        "anchored_successor_sha256": sha(args.base),
        "baseline": {
            "successor": "C26",
            "oracle": args.base.name,
            "release_version": oracle["release_binding"]["release_version"],
            "schema": oracle["representation_schema"]["version"],
        },
        "schema_delta": {
            "to": SCHEMA_39,
            "new_families": list(NEW_FAMILIES),
            "new_vocabulary": {},
            "new_vocabulary_members": {},
            "new_value_objects": [],
            "reused_families": [],
            "reused_vocabulary": ["EntrySection", "RangeClass", "RollContext"],
            "reused_value_objects": [],
        },
        "pins": {
            base_rel: sha(args.base),
            **{f"{SOURCES}/{k}": v for k, v in SOURCE_PINS.items()},
            **CANDIDATE_PINS,
        },
        "batches": {MON: sorted(f"{r}/{c}" for r, c, _, _ in TARGETS)},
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
        "reasons_kept": [],
        "left_prose_bound": [
            *c26["left_prose_bound"],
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
