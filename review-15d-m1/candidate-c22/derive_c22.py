"""CRD Issue 15d -- derive raw candidate C22 (sheet grants for AC2 and the AC1
Night Spirit and Dwarven Resilience contributors).

REVIEW MATERIAL ONLY: accepts, records and changes nothing. Standard library
only, so it reads no project code. Run from the checkout's root:

    python review-15d-m1/candidate-c22/derive_c22.py

Reads the pinned character-origins.md, classes.md and feats.md, the C21 raw
candidate and the **recorded** C21 successor, and writes ``c22.json``:

* ``character-origins-feats``: a standing ``speed_grant`` on each species'
  ``speed`` and on the Wood Elf lineage; ``damage_response_grant`` (standing,
  choice-keyed where the source keys it) on Dwarven Resilience, Dragonborn
  Damage Resistance and Fiendish Legacy, and (conditional, in Dim Light or
  Darkness) on Boon of the Night Spirit's Shadowy Form; and
  ``condition_save_advantage`` (Poisoned) on Dwarven Resilience;
* ``classes``: ``speed_increase`` on Fast Movement, Unarmored Movement and
  Roving; ``speed_grant`` (equal to Speed) on Roving and the Thief's Climber;
  ``unarmored_armor_class`` on Monk Unarmored Defense and Draconic Resilience;
  and ``damage_response_grant`` on Elemental Affinity (standing, chosen),
  Fiendish Resilience and Nature's Ward (rest-selected).

Each value is parsed from its source line; lines are found by section and
wording, never by number. No fabricated base: the default base is the recorded
``oracles/...-c21.json`` at schema 33, holding every C21 fact and none of C22's.
``--base`` may name another file only together with ``--out`` outside this
directory, so a dry run can never become ``c22.json``.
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
ORIGINS, CLASSES, FEATS = "character-origins.md", "classes.md", "feats.md"
ORACLE = (
    "src/afterworlds/ingestion/mechanical/oracles/"
    "srd-5-2-1-corpus-8781d4e0-a3b-c21.json"
)
ORACLE_SHA = "53e9da063932f0674273df3538e9b0cdb670a449675fbbd354b6a0f63e135832"  # noqa: E501  # pragma: allowlist secret
C21_CANDIDATE = "review-15d-m1/candidate-c21/c21.json"
CANDIDATE_PINS = {
    C21_CANDIDATE: "16c8add100c884e88fda0a8d2f31449fdacf7227c6f47b511704b4a7a9b689b8",  # noqa: E501  # pragma: allowlist secret
}
SOURCE_PINS = {
    ORIGINS: "76c92948e8e86011f3bab326d81faac5eaff9515016039cb33c3bf89e34163af",  # noqa: E501  # pragma: allowlist secret
    CLASSES: "2012dfa34600116f1e0d8383012e8cc597404bfad4d2e985145746bc4980e5bb",  # noqa: E501  # pragma: allowlist secret
    FEATS: "3894f4a147df40adb8b090825b4c2e3e5ee2c67851aca42305b11f2477bcfbf7",  # noqa: E501  # pragma: allowlist secret
}
SCHEMA_33 = (
    "5d-representation-schema-33",
    "e0e41bb70441bcadbe8b634918638bff563a1623809997cd1a81f734bf8a8024",  # pragma: allowlist secret  # noqa: E501
)
SCHEMA_34 = "5d-representation-schema-34"
NEW_FAMILIES = (
    "condition_save_advantage",
    "damage_response_grant",
    "speed_grant",
    "speed_increase",
)
OB, CL = "character-origins-feats", "classes"
SPECIES = (
    "dragonborn",
    "dwarf",
    "elf",
    "gnome",
    "goliath",
    "halfling",
    "human",
    "orc",
    "tiefling",
)
CO = "character_origins"
ELF_LINEAGE = (f"{CO}.elf", "elven_lineage")
DWARF = (f"{CO}.dwarf", "dwarven_resilience")
DRAGONBORN = (f"{CO}.dragonborn", "damage_resistance")
ANCESTRY = (f"{CO}.dragonborn", "draconic_ancestry")
TIEFLING = (f"{CO}.tiefling", "fiendish_legacy")
NIGHT = ("feats.boon_of_the_night_spirit", "shadowy_form")
FAST = ("classes.barbarian.fast_movement", "fast_movement")
MONK_MOVE = ("classes.monk.unarmored_movement", "unarmored_movement")
MONK_AC = ("classes.monk.unarmored_defense", "unarmored_defense")
ROVING = ("classes.ranger.roving", "roving")
CLIMBER = ("classes.rogue.thief.second_story_work", "climber")
DRACONIC_AC = (
    "classes.sorcerer.draconic_sorcery.draconic_resilience",
    "draconic_resilience",
)
AFFINITY = (
    "classes.sorcerer.draconic_sorcery.elemental_affinity",
    "elemental_affinity",
)
FIENDISH = (
    "classes.warlock.fiend_patron.fiendish_resilience",
    "fiendish_resilience",
)
WARD = ("classes.druid.circle_of_the_land.natures_ward", "natures_ward")
LAND = (
    "classes.druid.circle_of_the_land.circle_of_the_land_spells",
    "circle_of_the_land_spells",
)
#: The components C22 types: (record, component, batch, base handling).
TARGETS = (
    *(((f"{CO}.{s}", "speed", OB, "prose_bound")) for s in SPECIES),
    (*ELF_LINEAGE, OB, "prose_bound"),
    (*DWARF, OB, "prose_bound"),
    (*DRAGONBORN, OB, "prose_bound"),
    (*TIEFLING, OB, "prose_bound"),
    (*NIGHT, OB, "prose_bound"),
    (*FAST, CL, "prose_bound"),
    (*MONK_MOVE, CL, "prose_bound"),
    (*MONK_AC, CL, "prose_bound"),
    (*ROVING, CL, "prose_bound"),
    (*CLIMBER, CL, "prose_bound"),
    (*DRACONIC_AC, CL, "mixed"),
    (*AFFINITY, CL, "mixed"),
    (*FIENDISH, CL, "mixed"),
    (*WARD, CL, "mixed"),
)
#: The base must not already hold any of these families on a target.
GUARDED_FAMILIES = (*NEW_FAMILIES, "damage_response", "unarmored_armor_class")
DAMAGE = {
    t.capitalize(): t
    for t in (
        "acid",
        "bludgeoning",
        "cold",
        "fire",
        "force",
        "lightning",
        "necrotic",
        "piercing",
        "poison",
        "psychic",
        "radiant",
        "slashing",
        "thunder",
    )
}
ARMOR = ("light", "medium", "heavy")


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


def chosen(choice: tuple[str, str], option: str) -> dict[str, Any]:
    return {"choice": ref(choice), "option": option}


def grant(
    damage_type: str | None,
    *,
    authority: str = "standing",
    pick: dict[str, Any] | None = None,
    scope: str = "specific",
    except_types: tuple[str, ...] = (),
    while_in: tuple[str, ...] = (),
    selected_after: tuple[str, ...] = (),
) -> dict[str, Any]:
    return {
        "family": "damage_response_grant",
        "response": "resistance",
        "scope": scope,
        "damage_type": damage_type,
        "except_types": list(except_types),
        "authority": authority,
        "while_in": list(while_in),
        "chosen": pick,
        "selected_after": list(selected_after),
    }


def speed_grant(
    mode: str, feet: int | None, pick: dict[str, Any] | None = None
) -> dict[str, Any]:
    return {
        "family": "speed_grant",
        "mode": mode,
        "feet": feet,
        "equal_to_speed": feet is None,
        "chosen": pick,
    }


def row(
    key: tuple[str, str], fact: dict[str, Any], source: dict[str, Any], **more: Any
) -> dict[str, Any]:
    return {
        "record_key": key[0],
        "component_key": key[1],
        "fact": fact,
        "source": source,
        **more,
    }


def cells(lines: list[str], where: range) -> list[tuple[int, str]]:
    """(1-based line, text) of every ``<td>`` in *where*."""
    out = []
    for i in where:
        m = re.fullmatch(r"\s*<td>(.*)</td>", lines[i])
        if m:
            out.append((i + 1, m.group(1)))
    return out


def check_base(oracle: dict[str, Any], c21: dict[str, Any]) -> None:
    """The base is recorded C21: schema 33, every C21 fact in place, and each
    C22 target in its expected handling, unconditioned, optionless and holding
    no family C22 adds."""
    schema = oracle["representation_schema"]
    assert (schema["version"], schema["hash"]) == SCHEMA_33, schema
    comps = {
        (c["record_key"], c["semantic_key"]): c
        for c in oracle["representation"]["components"]
    }
    kinds = {r["semantic_key"]: r["kind"] for r in oracle["representation"]["records"]}
    for f in c21["facts"]:
        held = comps[(f["record_key"], f["component_key"])]["facts"]
        assert f["fact"] in held, ("C21 fact missing from the base", f["fact"])
    for record, component, _, handling in TARGETS:
        c = comps[(record, component)]
        assert (
            c["handling"],
            c["irreducibility_reason_code"],
            c["options"],
            c["applies_when"],
            c["fact_qualifiers"],
        ) == (handling, None, [], None, []), (record, component, c)
        assert not [f for f in c["facts"] if f["family"] in GUARDED_FAMILIES], (
            record,
            component,
        )
        if handling == "prose_bound":
            assert c["facts"] == [], (record, component)
    assert comps[LAND]["handling"] in ("mixed", "prose_bound")
    assert comps[ANCESTRY]["handling"] == "prose_bound"
    assert {kinds[f"{CO}.{s}"] for s in SPECIES} == {"species"}
    assert kinds[NIGHT[0]] == "feat"
    for key in (FAST, MONK_MOVE, MONK_AC, ROVING, CLIMBER, DRACONIC_AC, AFFINITY):
        assert kinds[key[0]] == "class_feature", key
    for key in (FIENDISH, WARD, LAND):
        assert kinds[key[0]] == "class_feature", key
    families = {f["family"] for c in comps.values() for f in c["facts"]}
    assert not families & set(NEW_FAMILIES), families & set(NEW_FAMILIES)


def origins(ol: list[str]) -> list[dict[str, Any]]:
    facts = []
    for s in SPECIES:
        block = section(ol, f"#### {s.capitalize()}")
        n = one(ol, block, "**Speed:**")
        m = re.fullmatch(r"\*\*Speed:\*\* (\d+) feet", ol[n - 1])
        assert m, ol[n - 1]
        facts.append(
            row(
                (f"{CO}.{s}", "speed"),
                speed_grant("walk", int(m.group(1))),
                src(ORIGINS, ol, n, f"{m.group(1)} feet"),
            )
        )
    # Wood Elf: the lineage row's Level 1 cell.
    elf = section(ol, "#### Elf")
    table = cells(ol, elf)
    (wood,) = [i for i, (_, t) in enumerate(table) if t == "Wood Elf"]
    n, text = table[wood + 1]
    m = re.match(r"Your Speed increases to (\d+) feet\.", text)
    assert m, text
    facts.append(
        row(
            ELF_LINEAGE,
            speed_grant("walk", int(m.group(1)), chosen(ELF_LINEAGE, "wood_elf")),
            src(ORIGINS, ol, n, m.group(0)),
        )
    )
    # Dwarven Resilience: both sentences.
    dwarf = section(ol, "#### Dwarf")
    n = one(ol, dwarf, "_Dwarven Resilience._")
    m = re.fullmatch(
        r"_Dwarven Resilience\._ (You have Resistance to (\w+) damage\.) "
        r"(You also have (Advantage) on saving throws you make to avoid or end the "
        r"(\w+) condition\.)",
        ol[n - 1],
    )
    assert m, ol[n - 1]
    facts.append(row(DWARF, grant(DAMAGE[m.group(2)]), src(ORIGINS, ol, n, m.group(1))))
    facts.append(
        row(
            DWARF,
            {
                "family": "condition_save_advantage",
                "state": m.group(4).lower(),
                "condition": m.group(5).lower(),
            },
            src(ORIGINS, ol, n, m.group(3)),
        )
    )
    # Dragonborn: one grant per Draconic Ancestors row, keyed by the ancestry.
    dragon = section(ol, "#### Dragonborn")
    n_res = one(ol, dragon, "_Damage Resistance._")
    clause = (
        "You have Resistance to the damage type determined by your Draconic "
        "Ancestry trait."
    )
    table = cells(ol, dragon)
    assert len(table) == 20, len(table)
    pairs = [(table[i], table[i + 1]) for i in range(0, 20, 2)]
    for (n_dragon, color), (n_type, dtype) in sorted(pairs, key=lambda p: p[0][1]):
        assert n_dragon + 1 == n_type, (n_dragon, n_type)
        facts.append(
            row(
                DRAGONBORN,
                grant(DAMAGE[dtype], pick=chosen(ANCESTRY, color.lower())),
                src(ORIGINS, ol, n_res, clause),
                table_sources=[
                    src(ORIGINS, ol, n_dragon, color),
                    src(ORIGINS, ol, n_type, dtype),
                ],
            )
        )
    # Fiendish Legacy: the Level 1 cell of each legacy row.
    tiefling = section(ol, "#### Tiefling")
    table = cells(ol, tiefling)
    for legacy in ("Abyssal", "Chthonic", "Infernal"):
        (i,) = [i for i, (_, t) in enumerate(table) if t == legacy]
        n, text = table[i + 1]
        m = re.match(r"You have Resistance to (\w+) damage\.", text)
        assert m, text
        facts.append(
            row(
                TIEFLING,
                grant(DAMAGE[m.group(1)], pick=chosen(TIEFLING, legacy.lower())),
                src(ORIGINS, ol, n, m.group(0)),
            )
        )
    return facts


def feats(fl: list[str]) -> list[dict[str, Any]]:
    boon = section(fl, "#### Boon of the Night Spirit")
    n = one(fl, boon, "_Shadowy Form._")
    m = re.fullmatch(
        r"_Shadowy Form\._ (While within (Dim Light) or (Darkness), you have "
        r"Resistance to all damage except (\w+) and (\w+)\.)",
        fl[n - 1],
    )
    assert m, fl[n - 1]
    return [
        row(
            NIGHT,
            grant(
                None,
                authority="conditional",
                scope="all",
                except_types=tuple(sorted((DAMAGE[m.group(4)], DAMAGE[m.group(5)]))),
                while_in=("dim_light", "darkness"),
            ),
            src(FEATS, fl, n, m.group(1)),
        )
    ]


def armor_condition(text: str) -> tuple[list[str], bool]:
    """'while you aren't wearing Heavy armor' / 'armor or wielding a Shield'."""
    m = re.search(
        r"while you aren't wearing (Heavy )?armor( or wielding a Shield)?", text
    )
    assert m, text
    wearing = ["heavy"] if m.group(1) else list(ARMOR)
    return wearing, bool(m.group(2))


def classes(cl: list[str]) -> list[dict[str, Any]]:
    facts = []
    # Fast Movement and Roving's first sentence: +10 unless Heavy armor.
    for key, heading in (
        (FAST, "#### Level 5: Fast Movement"),
        (ROVING, "#### Level 6: Roving"),
    ):
        n = one(cl, section(cl, heading), "increases by")
        m = re.match(
            r"Your [Ss]peed increases by (\d+) feet while you aren't wearing Heavy "
            r"armor\.",
            cl[n - 1],
        )
        assert m, cl[n - 1]
        wearing, shield = armor_condition(m.group(0))
        facts.append(
            row(
                key,
                {
                    "family": "speed_increase",
                    "feet": int(m.group(1)),
                    "feet_by_level": [],
                    "not_wearing": wearing,
                    "not_wielding_shield": shield,
                },
                src(CLASSES, cl, n, m.group(0)),
            )
        )
        if key == ROVING:
            m2 = re.search(
                r"You also have a (Climb) Speed and a (Swim) Speed equal to your "
                r"Speed\.",
                cl[n - 1],
            )
            assert m2, cl[n - 1]
            for mode in (m2.group(1), m2.group(2)):
                facts.append(
                    row(
                        key,
                        speed_grant(mode.lower(), None),
                        src(CLASSES, cl, n, m2.group(0)),
                    )
                )
    # Monk Unarmored Movement: the sentence and the Monk Features column.
    n = one(cl, section(cl, "#### Level 2: Unarmored Movement"), "increases by")
    m = re.match(
        r"Your speed increases by (\d+) feet while you aren't wearing armor or "
        r"wielding a Shield\. This bonus increases when you reach certain Monk "
        r"levels, as shown on the Monk Features table\.",
        cl[n - 1],
    )
    assert m, cl[n - 1]
    wearing, shield = armor_condition(m.group(0))
    table_heading = one(cl, range(len(cl)), "**Monk Features**") - 1
    table_end = cl.index("</table>", table_heading)
    tds = cells(cl, range(table_heading, table_end))
    # Six columns per row; the level is the first, the movement the sixth.
    column = []
    sources = []
    for i in range(0, len(tds), 6):
        (_, level), (n_feet, feet) = tds[i], tds[i + 5]
        if feet == "—":
            continue
        mm = re.fullmatch(r"\+(\d+) ft\.", feet)
        assert mm, feet
        column.append({"bonus": int(mm.group(1)), "level": int(level)})
        sources.append(src(CLASSES, cl, n_feet, feet))
    assert [r["level"] for r in column] == list(range(2, 21)), column
    assert column[0]["bonus"] == int(m.group(1)), (column[0], m.group(1))
    facts.append(
        row(
            MONK_MOVE,
            {
                "family": "speed_increase",
                "feet": None,
                "feet_by_level": column,
                "not_wearing": wearing,
                "not_wielding_shield": shield,
            },
            src(CLASSES, cl, n, m.group(0)),
            table_sources=sources,
        )
    )
    # Thief Climber.
    n = one(cl, range(len(cl)), "_Climber._")
    m = re.fullmatch(
        r"_Climber\._ (You gain a (Climb) Speed equal to your Speed\.)", cl[n - 1]
    )
    assert m, cl[n - 1]
    facts.append(
        row(CLIMBER, speed_grant("climb", None), src(CLASSES, cl, n, m.group(1)))
    )
    # Unarmored Defense (Monk) and Draconic Resilience.
    for key, where, needle in (
        (
            MONK_AC,
            section(
                cl, "#### Level 1: Unarmored Defense", section(cl, "## Monk").start
            ),
            "base Armor Class",
        ),
        (
            DRACONIC_AC,
            section(cl, "#### Level 3: Draconic Resilience"),
            "base Armor Class",
        ),
    ):
        n = one(cl, where, needle)
        m = re.search(
            r"[Ww]hile you aren't wearing (?:any )?armor( or wielding a Shield)?, your "
            r"base Armor Class equals (\d+) plus your (\w+) and (\w+) modifiers\.",
            cl[n - 1],
        )
        assert m, cl[n - 1]
        facts.append(
            row(
                key,
                {
                    "family": "unarmored_armor_class",
                    "base": int(m.group(2)),
                    "adds_modifiers": [m.group(3).lower(), m.group(4).lower()],
                    # A printed Shield exclusion; Draconic Resilience prints none.
                    "shield_allowed": not m.group(1),
                },
                src(CLASSES, cl, n, m.group(0)),
            )
        )
    # Elemental Affinity: one standing grant per printed type, keyed by it.
    aff = section(cl, "#### Level 6: Elemental Affinity")
    n_choose = one(cl, aff, "Choose one of those types")
    m = re.search(
        r"Choose one of those types: (\w+), (\w+), (\w+), (\w+), or (\w+)\.",
        cl[n_choose - 1],
    )
    assert m, cl[n_choose - 1]
    n_res = one(cl, aff, "You have Resistance to that damage type")
    res = "You have Resistance to that damage type"
    for t in m.groups():
        facts.append(
            row(
                AFFINITY,
                grant(DAMAGE[t], pick=chosen(AFFINITY, DAMAGE[t])),
                src(CLASSES, cl, n_choose, m.group(0)),
                more_sources=[src(CLASSES, cl, n_res, res)],
            )
        )
    # Fiendish Resilience: chosen at each rest from every type but Force.
    n = one(
        cl, section(cl, "#### Level 10: Fiendish Resilience"), "Choose one damage type"
    )
    m = re.fullmatch(
        r"(Choose one damage type, other than (\w+), whenever you finish a (Short) or "
        r"(Long) Rest\.) (You have Resistance to that damage type until you choose a "
        r"different one with this feature\.)",
        cl[n - 1],
    )
    assert m, cl[n - 1]
    after = [f"{m.group(3).lower()}_rest", f"{m.group(4).lower()}_rest"]
    for t in DAMAGE.values():
        if t == DAMAGE[m.group(2)]:
            continue
        facts.append(
            row(
                FIENDISH,
                grant(
                    t,
                    authority="rest_selected",
                    pick=chosen(FIENDISH, t),
                    selected_after=after,
                ),
                src(CLASSES, cl, n, m.group(1)),
                more_sources=[src(CLASSES, cl, n, m.group(5))],
            )
        )
    # Nature's Ward: the type follows the current land choice (Circle Spells).
    ward = section(cl, "#### Level 10: Nature's Ward")
    n = one(cl, ward, "You are immune to the Poisoned condition")
    clause = (
        "you have Resistance to a damage type associated with your current land "
        "choice in the Circle Spells feature"
    )
    assert clause in cl[n - 1]
    land_line = one(
        cl, range(len(cl)), "Whenever you finish a Long Rest, choose one type of land"
    )
    land_clause = "Whenever you finish a Long Rest, choose one type of land"
    table = cells(cl, ward)
    assert len(table) == 8, table
    for i in range(0, 8, 2):
        (n_land, land), (n_type, dtype) = table[i], table[i + 1]
        facts.append(
            row(
                WARD,
                grant(
                    DAMAGE[dtype],
                    authority="rest_selected",
                    pick=chosen(LAND, land.lower()),
                    selected_after=["long_rest"],
                ),
                src(CLASSES, cl, n, clause),
                table_sources=[
                    src(CLASSES, cl, n_land, land),
                    src(CLASSES, cl, n_type, dtype),
                    src(CLASSES, cl, land_line, land_clause),
                ],
            )
        )
    return facts


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", type=Path, default=REPO / ORACLE)
    parser.add_argument("--out", type=Path, default=HERE / "c22.json")
    args = parser.parse_args()
    recorded = args.base.resolve() == (REPO / ORACLE).resolve()
    if not recorded and args.out.resolve().parent == HERE:
        raise SystemExit("a non-recorded base may only be written outside the packet")
    if not args.base.exists():
        raise SystemExit(f"base not found: {args.base}")
    if recorded:
        assert sha(args.base) == ORACLE_SHA, "the recorded C21 oracle has changed"
    for rel, digest in CANDIDATE_PINS.items():
        assert sha(REPO / rel) == digest, f"{rel} is not the approved one"
    for name, digest in SOURCE_PINS.items():
        assert sha(REPO / SOURCES / name) == digest, f"{name} is not the pinned one"
    c21 = json.loads((REPO / C21_CANDIDATE).read_text(encoding="utf-8"))
    oracle = json.loads(args.base.read_text(encoding="utf-8"))
    check_base(oracle, c21)

    def read(name: str) -> list[str]:
        return (REPO / SOURCES / name).read_text(encoding="utf-8").splitlines()

    facts = [*origins(read(ORIGINS)), *feats(read(FEATS)), *classes(read(CLASSES))]
    batch_of = {(r, c): b for r, c, b, _ in TARGETS}
    assert {(f["record_key"], f["component_key"]) for f in facts} == set(batch_of)
    reviewed = json.loads((HERE / "reviewed.json").read_text(encoding="utf-8"))
    base_rel = ORACLE if recorded else str(args.base)
    candidate = {
        "candidate_id": "15d-C22-sheet-grants-speed-resistance-ac",
        "status": "RAW CANDIDATE: not accepted, recorded or published",
        "dry_run_base": not recorded,
        "anchored_successor_sha256": sha(args.base),
        "baseline": {
            "successor": "C21",
            "oracle": args.base.name,
            "release_version": oracle["release_binding"]["release_version"],
            "schema": oracle["representation_schema"]["version"],
        },
        "schema_delta": {
            "to": SCHEMA_34,
            "new_families": list(NEW_FAMILIES),
            "new_vocabulary": {
                "GrantAuthority": ["standing", "conditional", "rest_selected"],
                "Illumination": ["dim_light", "darkness"],
            },
            "new_value_objects": ["ChosenOption"],
            "reused_families": ["unarmored_armor_class"],
            "reused_vocabulary": [
                "AdvantageState",
                "ArmorCategory",
                "ComponentReference",
                "ConditionKind",
                "DamageResponseKind",
                "DamageScope",
                "DamageType",
                "LevelBonus",
                "MovementMode",
                "RestKind",
                "AbilityScore",
            ],
        },
        "pins": {
            base_rel: sha(args.base),
            **{f"{SOURCES}/{k}": v for k, v in SOURCE_PINS.items()},
            **CANDIDATE_PINS,
        },
        "batches": {
            b: sorted(f"{r}/{c}" for r, c, bb, _ in TARGETS if bb == b)
            for b in (OB, CL)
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
            *c21["left_prose_bound"],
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
