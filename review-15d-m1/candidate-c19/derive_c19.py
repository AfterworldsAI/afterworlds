"""CRD Issue 15d -- derive raw candidate C19 (the rest of Rage's benefits and
the rest rules that give its uses back).

REVIEW MATERIAL ONLY: accepts, records and changes nothing. Standard library
only, so it reads no project code. Run from the checkout's root:

    python review-15d-m1/candidate-c19/derive_c19.py

Reads the pinned classes.md, rules-glossary.md, character-origins.md and
playing-the-game.md, the C17 and C18 raw candidates and the **recorded** C18
successor, and writes ``c19.json``: seventeen facts on fourteen components of
three batches (``classes``, ``checks-actions-rests`` and
``character-origins-feats``), each parsed from its source line. Thirteen
components move prose_bound -> mixed; the already-mixed
``short_rest/short_rest`` gains one fact. Lines are found by section and
wording, never by number; the Rage Damage column is read by its header's index.

No fabricated base. The default base is the recorded ``oracles/...-c18.json``;
it must be at schema 30, hold every C17 and C18 fact, and hold none of C19's.
``--base`` may name another file only together with ``--out`` outside this
directory, so a dry run can never become ``c19.json``.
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
CLASSES, GLOSSARY, ORIGINS = "classes.md", "rules-glossary.md", "character-origins.md"
PLAYING = "playing-the-game.md"
ORACLE = (
    "src/afterworlds/ingestion/mechanical/oracles/"
    "srd-5-2-1-corpus-8781d4e0-a3b-c18.json"
)
C17_CANDIDATE = "review-15d-m1/candidate-c17/c17.json"
C18_CANDIDATE = "review-15d-m1/candidate-c18/c18.json"
CANDIDATE_PINS = {
    C17_CANDIDATE: "0802ad76d421356f1e988ce8cab67d1107c344d2c61f7db2ca18bbcd8f593bfd",  # noqa: E501  # pragma: allowlist secret
    C18_CANDIDATE: "0bf62b43f16eaf2dafc30c27c275bf02372ef067f7408e382e4fca32f3d1840e",  # noqa: E501  # pragma: allowlist secret
}
SCHEMA_30 = (
    "5d-representation-schema-30",
    "520db38e578c947e20810fd2cd1d7f0d35aa27d2dd9c7a77c549f6c6291d5f78",  # pragma: allowlist secret  # noqa: E501
)
SCHEMA_31 = "5d-representation-schema-31"
RAGE = "classes.barbarian.rage"
LONG, SHORT = "glossary.long_rest", "glossary.short_rest"
ELF = "character_origins.elf"
HUMAN, D20 = "character_origins.human", "play.d20_tests"
UNARMORED = "classes.barbarian.unarmored_defense"
#: The C18 left-prose lines C19 types.
SUPERSEDED_LINES = (242, 244, 248)
#: Already-mixed components C19 adds a fact to, with the facts they hold.
ALREADY_MIXED = (
    (
        SHORT,
        "short_rest",
        "checks-actions-rests",
        "contextual_applicability",
        [{"family": "rest_duration", "hours": 1, "rest": "short_rest"}],
    ),
)
#: The thirteen prose-bound components C19 types: (record, component, batch,
#: base handling, the irreducibility code it keeps).
TARGETS = (
    (RAGE, "damage_resistance", "classes", "prose_bound", None),
    (RAGE, "rage_damage", "classes", "prose_bound", None),
    (RAGE, "no_concentration_or_spells", "classes", "prose_bound", None),
    (
        LONG,
        "long_rest",
        "checks-actions-rests",
        "prose_bound",
        "contextual_applicability",
    ),
    (LONG, "starting", "checks-actions-rests", "prose_bound", None),
    (
        LONG,
        "interruptions",
        "checks-actions-rests",
        "prose_bound",
        "contextual_applicability",
    ),
    (LONG, "resuming", "checks-actions-rests", "prose_bound", None),
    (SHORT, "starting", "checks-actions-rests", "prose_bound", None),
    (
        SHORT,
        "interruptions",
        "checks-actions-rests",
        "prose_bound",
        "contextual_applicability",
    ),
    (ELF, "trance", "character-origins-feats", "prose_bound", None),
    (HUMAN, "resourceful", "character-origins-feats", "prose_bound", None),
    (D20, "only_one_heroic_inspiration", "checks-actions-rests", "prose_bound", None),
    (UNARMORED, "unarmored_defense", "classes", "prose_bound", None),
)
#: Printed number words C19 reads.
WORDS = {"one": 1}
#: The examples :1029 calls light activity; :1279 must name exactly these.
LIGHT_ACTIVITY = "reading, talking, eating, or standing watch"
EVENTS = {
    "Rolling Initiative": "rolling_initiative",
    "Casting a spell other than a cantrip": "casting_spell_other_than_cantrip",
    "Taking any damage": "taking_damage",
}
EXERTION = re.compile(r"^(\d+) hours? of walking or other physical exertion$")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def section(lines: list[str], heading: str) -> range:
    """0-based indices of a ``####`` section, heading to the next heading."""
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


def bullets(lines: list[str], after: int) -> list[int]:
    """1-based numbers of the ``- `` list that follows line *after*."""
    i = after  # 0-based index of the line after *after*
    while not lines[i].startswith("- "):
        assert not lines[i].strip(), lines[i]
        i += 1
    out = []
    while lines[i].startswith("- "):
        out.append(i + 1)
        i += 1
    return out


def stopped_by(lines: list[str], numbers: list[int]) -> list[dict[str, Any]]:
    out = []
    for n in numbers:
        item = lines[n - 1][2:].strip()
        if m := EXERTION.match(item):
            out.append({"event": "physical_exertion", "hours": int(m.group(1))})
        else:
            out.append({"event": EVENTS[item], "hours": None})
    return out


def rage_damage_column(lines: list[str]) -> list[dict[str, Any]]:
    """The Barbarian Features table's Rage Damage column, by header index."""
    start = lines.index("**Barbarian Features**")
    end = next(i for i in range(start, len(lines)) if lines[i].strip() == "</table>")
    cell = re.compile(r"^\s*<t([hd])>(.*)</t[hd]>$")
    rows: list[list[tuple[int, str]]] = []
    for i in range(start, end):
        if lines[i].strip() == "<tr>":
            rows.append([])
        elif m := cell.match(lines[i]):
            rows[-1].append((i + 1, m.group(2)))
    header, *body = rows
    names = [text for _, text in header]
    level_at, bonus_at = names.index("Level"), names.index("Rage Damage")
    assert names.count("Rage Damage") == 1
    out = []
    for row in body:
        (level_line, level), (bonus_line, bonus) = row[level_at], row[bonus_at]
        assert re.fullmatch(r"\+\d+", bonus), bonus
        out.append(
            {
                "level": int(level),
                "bonus": int(bonus[1:]),
                "level_line": level_line,
                "bonus_line": bonus_line,
                "cell": bonus,
            }
        )
    assert [r["level"] for r in out] == list(range(1, 21)), out
    return [{"header_line": header[bonus_at][0], "header": "Rage Damage"}, *out]


def check_base(
    oracle: dict[str, Any], c17: dict[str, Any], c18: dict[str, Any]
) -> None:
    """The base is recorded C18: schema 30, every C17 and C18 fact in place, and
    every C19 target prose-bound and fact-free, with the handling C19 expects."""
    schema = oracle["representation_schema"]
    assert (schema["version"], schema["hash"]) == SCHEMA_30, schema
    comps = {
        (c["record_key"], c["semantic_key"]): c
        for c in oracle["representation"]["components"]
    }
    for f in [*c17["facts"], *c18["facts"]]:
        held = comps[(f["record_key"], f["component_key"])]["facts"]
        assert f["fact"] in held, ("C17/C18 fact missing from the base", f["fact"])
    for record, component, _, handling, code in TARGETS:
        c = comps[(record, component)]
        assert (c["handling"], c["irreducibility_reason_code"], c["facts"]) == (
            handling,
            code,
            [],
        ), (record, component, c["handling"], c["facts"])
    for record, component, _, code, held in ALREADY_MIXED:
        c = comps[(record, component)]
        assert (c["handling"], c["irreducibility_reason_code"], c["facts"]) == (
            "mixed",
            code,
            held,
        ), (record, component, c["handling"], c["facts"])
    enemy = comps[("glossary.enemy", "enemy")]
    assert (enemy["handling"], enemy["irreducibility_reason_code"], enemy["facts"]) == (
        "prose_bound",
        "gamemaster_latitude",
        [],
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", type=Path, default=REPO / ORACLE)
    parser.add_argument("--out", type=Path, default=HERE / "c19.json")
    args = parser.parse_args()
    recorded = args.base.resolve() == (REPO / ORACLE).resolve()
    if not recorded and args.out.resolve().parent == HERE:
        raise SystemExit("a non-recorded base may only be written outside the packet")
    if not args.base.exists():
        raise SystemExit(f"base not found: {args.base}")
    for rel, digest in CANDIDATE_PINS.items():
        assert sha(REPO / rel) == digest, f"{rel} is not the approved one"
    c17, c18 = (
        json.loads((REPO / rel).read_text(encoding="utf-8")) for rel in CANDIDATE_PINS
    )
    oracle = json.loads(args.base.read_text(encoding="utf-8"))
    check_base(oracle, c17, c18)

    cl = (REPO / SOURCES / CLASSES).read_text(encoding="utf-8").splitlines()
    gl = (REPO / SOURCES / GLOSSARY).read_text(encoding="utf-8").splitlines()
    rage = section(cl, "#### Level 1: Rage")
    long_, short = section(gl, "#### Long Rest"), section(gl, "#### Short Rest")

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
    # Damage Resistance: one damage_response per type, in printed order.
    n = one(cl, rage, "_Damage Resistance._")
    m = re.search(r"Resistance to (\w+), (\w+), and (\w+) damage\.", cl[n - 1])
    assert m, cl[n - 1]
    for kind in m.groups():
        facts.append(
            fact(
                RAGE,
                "damage_resistance",
                {
                    "family": "damage_response",
                    "response": "resistance",
                    "scope": "specific",
                    "damage_type": kind.lower(),
                    "except_types": [],
                },
                src(CLASSES, cl, n, m.group(0)),
            )
        )
    # Rage Damage: the means and ability from :244, the amounts from the column.
    n = one(cl, rage, "_Rage Damage._")
    m = re.search(
        r"When you make an attack using (\w+)—with either a (weapon) or an "
        r"(Unarmed Strike)—and deal damage to the target",
        cl[n - 1],
    )
    assert m and "as shown in the Rage Damage column" in cl[n - 1], cl[n - 1]
    column = rage_damage_column(cl)
    damage = fact(
        RAGE,
        "rage_damage",
        {
            "family": "attack_damage_bonus",
            "ability": m.group(1).lower(),
            "made_with": ["weapon", "unarmed_strike"],
            "bonus_by_level": [
                {"level": r["level"], "bonus": r["bonus"]} for r in column[1:]
            ],
        },
        src(CLASSES, cl, n, cl[n - 1].split("_Rage Damage._ ", 1)[1]),
    )
    damage["column_source"] = {"file": CLASSES, **column[0], "rows": column[1:]}
    facts.append(damage)
    # No Concentration or Spells.
    n = one(cl, rage, "_No Concentration or Spells._")
    clause = "You can't maintain Concentration, and you can't cast spells."
    facts.append(
        fact(
            RAGE,
            "no_concentration_or_spells",
            {
                "family": "effect_prohibition",
                "cannot": ["maintain_concentration", "cast_spells"],
            },
            src(CLASSES, cl, n, clause),
        )
    )
    # Long Rest: its least length, its start, its interruptions, resuming.
    n = one(gl, long_, "A Long Rest is a period of extended downtime")
    hours = re.search(r"—at least (\d+) hours—", gl[n - 1])
    assert hours
    facts.append(
        fact(
            LONG,
            "long_rest",
            {
                "family": "rest_minimum_duration",
                "rest": "long_rest",
                "at_least_hours": int(hours.group(1)),
            },
            src(
                GLOSSARY,
                gl,
                n,
                "A Long Rest is a period of extended downtime—at least "
                f"{hours.group(1)} hours—available to any creature.",
            ),
        )
    )
    for record, where, rest, name in (
        (LONG, long_, "long_rest", "Long Rest"),
        (SHORT, short, "short_rest", "Short Rest"),
    ):
        clause = f"To start a {name}, you must have at least 1 Hit Point."
        facts.append(
            fact(
                record,
                "starting",
                {
                    "family": "rest_start_requirement",
                    "rest": rest,
                    "minimum_hit_points": 1,
                },
                src(GLOSSARY, gl, one(gl, where, clause), clause),
            )
        )
    for record, where, rest, name in (
        (LONG, long_, "long_rest", "Long Rest"),
        (SHORT, short, "short_rest", "Short Rest"),
    ):
        heading = one(gl, where, f"_Interrupting the Rest._ A {name} is stopped")
        items = bullets(gl, heading)
        after = items[-1] + 2
        assert not gl[items[-1]].strip()
        if rest == "long_rest":
            m = re.fullmatch(
                r"If you rested at least (\d+) hours? before the interruption, you "
                r"gain the benefits of a Short Rest\. _See also_ \"Short Rest\.\"",
                gl[after - 1],
            )
            assert m, gl[after - 1]
            benefits, at_least = "short_rest", int(m.group(1))
            clause = gl[after - 1].split(" _See also_")[0]
        else:
            assert gl[after - 1] == "An interrupted Short Rest confers no benefits."
            benefits, at_least, clause = None, None, gl[after - 1]
        payload = {
            "family": "rest_interruption",
            "rest": rest,
            "stopped_by": stopped_by(gl, items),
            "benefits_of": benefits,
            "if_rested_at_least_hours": at_least,
        }
        row = fact(
            record,
            "interruptions",
            payload,
            src(
                GLOSSARY,
                gl,
                heading,
                f"A {name} is stopped by the following interruptions:",
            ),
        )
        row["more_sources"] = [
            *(src(GLOSSARY, gl, i, gl[i - 1][2:]) for i in items),
            src(GLOSSARY, gl, after, clause),
        ]
        facts.append(row)
    n = one(gl, long_, "You can resume a Long Rest immediately")
    m = re.fullmatch(
        r"You can resume a Long Rest immediately after an interruption\. If you do "
        r"so, the rest requires (\d+) additional hours? per interruption to finish\.",
        gl[n - 1],
    )
    assert m, gl[n - 1]
    facts.append(
        fact(
            LONG,
            "resuming",
            {
                "family": "rest_resumption",
                "rest": "long_rest",
                "added_hours_per_interruption": int(m.group(1)),
            },
            src(GLOSSARY, gl, n, gl[n - 1]),
        )
    )
    # Rest activity: what a resting creature may do, apart from interruptions.
    n = one(gl, long_, "During a Long Rest, you sleep")
    m = re.search(
        r"During a Long Rest, you sleep for at least (\d+) hours and perform no "
        rf"more than (\d+) hours of light activity, such as {LIGHT_ACTIVITY}\.",
        gl[n - 1],
    )
    assert m, gl[n - 1]
    facts.append(
        fact(
            LONG,
            "long_rest",
            {
                "family": "rest_activity",
                "rest": "long_rest",
                "sleep_at_least_hours": int(m.group(1)),
                "light_activity_at_most_hours": int(m.group(2)),
                "nothing_more_strenuous_than": None,
            },
            src(GLOSSARY, gl, n, m.group(0)),
        )
    )
    n = one(gl, short, "nothing more strenuous than")
    clause = (
        f"during which a creature does nothing more strenuous than {LIGHT_ACTIVITY}."
    )
    facts.append(
        fact(
            SHORT,
            "short_rest",
            {
                "family": "rest_activity",
                "rest": "short_rest",
                "sleep_at_least_hours": None,
                "light_activity_at_most_hours": None,
                "nothing_more_strenuous_than": "light_activity",
            },
            src(GLOSSARY, gl, n, clause),
        )
    )
    # Elf Trance: a species's alternative way to finish a Long Rest.
    og = (REPO / SOURCES / ORIGINS).read_text(encoding="utf-8").splitlines()
    n = one(og, section(og, "#### Elf"), "_Trance._")
    m = re.search(
        r"You can finish a Long Rest in (\d+) hours if you spend those hours in a "
        r"trancelike meditation, during which you retain consciousness\.",
        og[n - 1],
    )
    assert m, og[n - 1]
    facts.append(
        fact(
            ELF,
            "trance",
            {
                "family": "rest_alternative",
                "rest": "long_rest",
                "finish_in_hours": int(m.group(1)),
                "spent_in": "trancelike_meditation",
                "retains_consciousness": True,
            },
            src(ORIGINS, og, n, m.group(0)),
        )
    )
    # Human Resourceful: Heroic Inspiration on finishing a rest.
    n = one(og, section(og, "#### Human"), "_Resourceful._")
    m = re.search(
        r"You gain Heroic Inspiration whenever you finish a (Long|Short) Rest\.",
        og[n - 1],
    )
    assert m, og[n - 1]
    facts.append(
        fact(
            HUMAN,
            "resourceful",
            {
                "family": "heroic_inspiration_gain",
                "on_finishing": f"{m.group(1).lower()}_rest",
            },
            src(ORIGINS, og, n, m.group(0)),
        )
    )
    # Only One at a Time: the d20 chapter's Heroic Inspiration sidebar.
    pg = (REPO / SOURCES / PLAYING).read_text(encoding="utf-8").splitlines()
    n = one(pg, section(pg, "#### Interactions with Rerolls"), "_Only One at a Time._")
    m = re.search(
        r"You can never have more than (\w+) instance of Heroic Inspiration\. If "
        r"something gives you Heroic Inspiration and you already have it, you can "
        r"give it to (a player character in your group who lacks it)\.",
        pg[n - 1],
    )
    assert m and pg[n - 1].startswith("> "), pg[n - 1]
    facts.append(
        fact(
            D20,
            "only_one_heroic_inspiration",
            {
                "family": "heroic_inspiration_limit",
                "at_most": WORDS[m.group(1)],
                "duplicate_may_go_to": "player_character_in_group_who_lacks_it",
            },
            src(PLAYING, pg, n, m.group(0)),
        )
    )
    # Barbarian Unarmored Defense: the first such heading, right after Rage.
    where = section(cl, "#### Level 1: Unarmored Defense")
    assert where.start == rage.stop, "not the Barbarian's Unarmored Defense"
    n = one(cl, where, "base Armor Class equals")
    m = re.fullmatch(
        r"While you aren't wearing any armor, your base Armor Class equals (\d+) "
        r"plus your (\w+) and (\w+) modifiers\. You can use a Shield and still gain "
        r"this benefit\.",
        cl[n - 1],
    )
    assert m, cl[n - 1]
    facts.append(
        fact(
            UNARMORED,
            "unarmored_defense",
            {
                "family": "unarmored_armor_class",
                "base": int(m.group(1)),
                "adds_modifiers": [m.group(2).lower(), m.group(3).lower()],
                "shield_allowed": True,
            },
            src(CLASSES, cl, n, m.group(0)),
        )
    )

    # C18's prose list, less exactly the three Rage benefits typed here.
    superseded = [
        g
        for g in c18["left_prose_bound"]
        if g["lines"] in ([x] for x in SUPERSEDED_LINES)
    ]
    assert [g["lines"] for g in superseded] == [[x] for x in SUPERSEDED_LINES]
    assert {f["source"]["line"] for f in facts if f["record_key"] == RAGE} == set(
        SUPERSEDED_LINES
    )
    reviewed = json.loads((HERE / "reviewed.json").read_text(encoding="utf-8"))
    base_rel = ORACLE if recorded else str(args.base)
    candidate = {
        "candidate_id": "15d-C19-rage-benefits-and-rests",
        "status": "RAW CANDIDATE: not accepted, recorded or published",
        "dry_run_base": not recorded,
        "anchored_successor_sha256": sha(args.base),
        "baseline": {
            "successor": "C18",
            "oracle": args.base.name,
            "release_version": oracle["release_binding"]["release_version"],
            "schema": oracle["representation_schema"]["version"],
        },
        "schema_delta": {
            "to": SCHEMA_31,
            "new_families": sorted(
                {
                    "attack_damage_bonus",
                    "effect_prohibition",
                    "rest_start_requirement",
                    "rest_minimum_duration",
                    "rest_interruption",
                    "rest_resumption",
                    "rest_activity",
                    "rest_alternative",
                    "heroic_inspiration_gain",
                    "heroic_inspiration_limit",
                    "unarmored_armor_class",
                }
            ),
            "new_vocabulary": {
                "AttackMadeWith": ["weapon", "unarmed_strike"],
                "EffectProhibition": ["maintain_concentration", "cast_spells"],
                "InspirationRecipient": ["player_character_in_group_who_lacks_it"],
                "RestActivityLevel": ["light_activity"],
                "RestAlternativeActivity": ["trancelike_meditation"],
                "RestInterruptionEvent": [
                    "rolling_initiative",
                    "casting_spell_other_than_cantrip",
                    "taking_damage",
                    "physical_exertion",
                ],
            },
            "new_value_objects": ["LevelBonus", "RestInterrupter"],
            "reused_families": ["damage_response"],
        },
        "pins": {
            base_rel: sha(args.base),
            f"{SOURCES}/{CLASSES}": sha(REPO / SOURCES / CLASSES),
            f"{SOURCES}/{GLOSSARY}": sha(REPO / SOURCES / GLOSSARY),
            f"{SOURCES}/{ORIGINS}": sha(REPO / SOURCES / ORIGINS),
            f"{SOURCES}/{PLAYING}": sha(REPO / SOURCES / PLAYING),
            **CANDIDATE_PINS,
        },
        "batches": {
            b: sorted(
                {f"{r}/{c}" for r, c, bb, *_ in (*TARGETS, *ALREADY_MIXED) if bb == b}
            )
            for b in ("character-origins-feats", "checks-actions-rests", "classes")
        },
        "facts_added_to_mixed": [
            {"record_key": r, "component_key": c, "held": held}
            for r, c, _, _, held in ALREADY_MIXED
        ],
        "facts": facts,
        "handling_moves": [
            {"record_key": r, "component_key": c, "from": h, "to": "mixed"}
            for r, c, _, h, _ in TARGETS
        ],
        "left_prose_bound": [
            *(g for g in c18["left_prose_bound"] if g not in superseded),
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
        len(candidate["handling_moves"]),
        "handling moves,",
        "DRY RUN base" if not recorded else "recorded base",
    )


if __name__ == "__main__":
    main()
