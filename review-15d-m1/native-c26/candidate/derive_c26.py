"""CRD Issue 15d -- derive raw candidate C26 (#231 M1: the Fighting Style feats,
the four features that grant one with the Paladin's and Ranger's cantrip
options, and the Troll's Loathsome Limbs).

REVIEW MATERIAL ONLY: accepts, records and changes nothing. Standard library
only, so it reads no project code. Run from the checkout's root:

    python review-15d-m1/native-c26/candidate/derive_c26.py

Reads the pinned feats.md, classes.md and monsters-A-Z.md, the C25 raw
candidate and the **recorded** C25 successor, and writes ``c26.json``:

* ``character-origins-feats``: ``fighting_style_feat`` on each style feat's
  category; Archery ``weapon_attack_roll_bonus``, Defense
  ``armored_armor_class_bonus``, Great Weapon Fighting ``damage_die_floor``,
  Two-Weapon Fighting ``extra_attack_ability_damage``;
* ``classes``: ``fighting_style_feat_choice`` on Fighter, Paladin and Ranger
  Fighting Style and Champion Additional Fighting Style;
  ``fighting_style_cantrip_option`` on Blessed Warrior and Druidic Warrior;
* ``monsters``: ``creature_limb_severance`` on the Troll's traits.

Each value is parsed from its source line; lines are found by section and
wording, never by number. The default base is the recorded
``oracles/...-c25.json`` at schema 37. ``--base`` may name another file only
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
FEATS, CLASSES, MONSTERS = "feats.md", "classes.md", "monsters-A-Z.md"
ORACLE = (
    "src/afterworlds/ingestion/mechanical/oracles/"
    "srd-5-2-1-corpus-8781d4e0-a3b-c25.json"
)
ORACLE_SHA = "f0bb90a4f05dd71eda554cbcb6174cc8aeced30c239becb13bb3c16a5839d54c"  # noqa: E501  # pragma: allowlist secret
C25_CANDIDATE = "review-15d-m1/candidate-c25/c25.json"
CANDIDATE_PINS = {
    C25_CANDIDATE: "3435a95732131d86d15a0b089c6818bc208d7f7dec780b9391d8bee17fca1974",  # noqa: E501  # pragma: allowlist secret
}
SOURCE_PINS = {
    FEATS: "3894f4a147df40adb8b090825b4c2e3e5ee2c67851aca42305b11f2477bcfbf7",  # noqa: E501  # pragma: allowlist secret
    CLASSES: "2012dfa34600116f1e0d8383012e8cc597404bfad4d2e985145746bc4980e5bb",  # noqa: E501  # pragma: allowlist secret
    MONSTERS: "e6581e2a330cd900dacbc321d9cb9533362f3b81e3f4adef342baf1b1a4864c2",  # noqa: E501  # pragma: allowlist secret
}
SCHEMA_37 = (
    "5d-representation-schema-37",
    "10d8d40c70a181687ec4c9b00d59e9b75819c6f3234f5fe3b702489810a793ac",  # pragma: allowlist secret  # noqa: E501
)
SCHEMA_38 = "5d-representation-schema-38"
NEW_FAMILIES = (
    "armored_armor_class_bonus",
    "creature_limb_severance",
    "damage_die_floor",
    "extra_attack_ability_damage",
    "fighting_style_cantrip_option",
    "fighting_style_feat",
    "fighting_style_feat_choice",
    "weapon_attack_roll_bonus",
)
COF, CL, MON = "character-origins-feats", "classes", "monsters"
STYLE_FEATS = ("archery", "defense", "great_weapon_fighting", "two_weapon_fighting")
FIGHTER = ("classes.fighter.fighting_style", "fighting_style")
PALADIN = ("classes.paladin.fighting_style", "fighting_style")
RANGER = ("classes.ranger.fighting_style", "fighting_style")
CHAMPION = (
    "classes.fighter.champion.additional_fighting_style",
    "additional_fighting_style",
)
BLESSED = ("classes.paladin.fighting_style", "blessed_warrior")
DRUIDIC = ("classes.ranger.fighting_style", "druidic_warrior")
TROLL = ("monsters.troll.troll", "traits")
LIMB = "monsters.troll.troll_limb"
#: Two-Weapon Fighting's extra attack: the accepted Light property rule.
LIGHT = ("equipment.weapons.light", "light")
#: The components C26 types: (record, component, batch, base handling).
TARGETS = (
    *((f"feats.{f}", "category", COF, "prose_bound") for f in STYLE_FEATS),
    *((f"feats.{f}", f, COF, "prose_bound") for f in STYLE_FEATS),
    (*FIGHTER, CL, "prose_bound"),
    (*PALADIN, CL, "prose_bound"),
    (*RANGER, CL, "prose_bound"),
    (*CHAMPION, CL, "mixed"),
    (*BLESSED, CL, "prose_bound"),
    (*DRUIDIC, CL, "prose_bound"),
    (*TROLL, MON, "mixed"),
)
#: Each mixed target's facts in the base, by family.
MIXED_BASE = {
    CHAMPION: ["progression_entry"],
    TROLL: ["creature_regeneration", "created_creature_turn", "creature_entry_usage"],
}
#: Record kinds the placement rules read, and the references' records.
KINDS = {
    **{f"feats.{f}": "feat" for f in STYLE_FEATS},
    **{r: "class_feature" for r in (FIGHTER[0], PALADIN[0], RANGER[0], CHAMPION[0])},
    TROLL[0]: "creature",
    LIMB: "creature",
    LIGHT[0]: "general_rule",
    **{f"classes.{c}": "class" for c in ("cleric", "druid", "paladin", "ranger")},
}
#: The gain level of each feature, read from the classes' accepted progression.
GAIN = {FIGHTER: 1, PALADIN: 2, RANGER: 2, CHAMPION: 7}
WORDS = {"one": 1, "two": 2}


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


def check_base(oracle: dict[str, Any], c25: dict[str, Any]) -> None:
    """The base is recorded C25: schema 37, every C25 fact in place, each C26
    target in its expected handling and facts, the references' records of
    their kinds, the Troll's 4/Day and the Light rule's extra attack in place,
    and no family C26 adds anywhere."""
    schema = oracle["representation_schema"]
    assert (schema["version"], schema["hash"]) == SCHEMA_37, schema
    comps = {
        (c["record_key"], c["semantic_key"]): c
        for c in oracle["representation"]["components"]
    }
    kinds = {r["semantic_key"]: r["kind"] for r in oracle["representation"]["records"]}
    for f in c25["facts"]:
        held = comps[(f["record_key"], f["component_key"])]["facts"]
        assert f["fact"] in held, ("C25 fact missing from the base", f["fact"])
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
    for record, kind in KINDS.items():
        assert kinds[record] == kind, (record, kinds.get(record))
    (champion,) = comps[CHAMPION]["facts"]
    assert champion["level"] == GAIN[CHAMPION], champion
    usage = [f for f in comps[TROLL]["facts"] if f["family"] == "creature_entry_usage"]
    assert usage == [
        {
            "entry": "Loathsome Limbs",
            "family": "creature_entry_usage",
            "forms": [],
            "in_lair": None,
            "kind": "per_day",
            "minimum_d6": None,
            "recharge_after_long_rest": None,
            "requires_entry": None,
            "section": "trait",
            "uses": 4,
        }
    ], usage
    assert [f["family"] for f in comps[LIGHT]["facts"]] == ["light_extra_attack"]
    for key in (FIGHTER, PALADIN, RANGER):
        progression = {
            f["entitlement_key"]: f["level"]
            for f in comps[(key[0].rsplit(".", 1)[0], "progression")]["facts"]
            if f["family"] == "progression_entry"
        }
        assert progression[key[0]] == GAIN[key], (key, progression.get(key[0]))
    every = [
        f
        for c in comps.values()
        for f in (*c["facts"], *(g for o in c["options"] for g in o["facts"]))
    ]
    assert not {f["family"] for f in every} & set(NEW_FAMILIES)


def feats(ft: list[str]) -> list[dict[str, Any]]:
    out = []
    styles = section(ft, "### Fighting Style Feats")
    for name in STYLE_FEATS:
        heading = "#### " + name.replace("_", " ").title().replace(
            "Two Weapon", "Two-Weapon"
        )
        where = section(ft, heading, styles.start)
        assert where.start in styles, heading
        n = one(ft, where, "(Prerequisite:")
        m = re.fullmatch(
            r"_(Fighting Style Feat \(Prerequisite: Fighting Style Feature\))_",
            ft[n - 1],
        )
        assert m, ft[n - 1]
        out.append(
            row(
                (f"feats.{name}", "category"),
                {"family": "fighting_style_feat"},
                src(FEATS, ft, n, m.group(1)),
            )
        )
        key = (f"feats.{name}", name)
        (n,) = [i + 1 for i in where if i + 1 > n and ft[i]]
        line = ft[n - 1]
        if name == "archery":
            m = re.fullmatch(
                r"(You gain a \+(\d+) bonus to attack rolls you make with (Ranged) "
                r"weapons\.)",
                line,
            )
            assert m, line
            out.append(
                row(
                    key,
                    {
                        "family": "weapon_attack_roll_bonus",
                        "bonus": int(m.group(2)),
                        "range_class": m.group(3).lower(),
                    },
                    src(FEATS, ft, n, m.group(1)),
                )
            )
        elif name == "defense":
            m = re.fullmatch(
                r"(While you're wearing (Light), (Medium), or (Heavy) armor, you gain "
                r"a \+(\d+) bonus to Armor Class\.)",
                line,
            )
            assert m, line
            out.append(
                row(
                    key,
                    {
                        "family": "armored_armor_class_bonus",
                        "bonus": int(m.group(5)),
                        "while_wearing": [m.group(i).lower() for i in (2, 3, 4)],
                    },
                    src(FEATS, ft, n, m.group(1)),
                )
            )
        elif name == "great_weapon_fighting":
            m = re.fullmatch(
                r"(When you roll damage for an attack you make with a (Melee) weapon "
                r"that you are holding with two hands, you (can) treat any 1 or (\d) "
                r"on a damage die as a (\d)\.) (The weapon must have the (Two-Handed) "
                r"or (Versatile) property to gain this benefit\.)",
                line,
            )
            assert m, line
            out.append(
                row(
                    key,
                    {
                        "family": "damage_die_floor",
                        "faces_at_most": int(m.group(4)),
                        "treated_as": int(m.group(5)),
                        "range_class": m.group(2).lower(),
                        "held_with_two_hands": True,
                        "weapon_properties_any_of": [
                            m.group(7).lower().replace("-", "_"),
                            m.group(8).lower(),
                        ],
                        "optional": m.group(3) == "can",
                    },
                    src(FEATS, ft, n, m.group(1)),
                    [src(FEATS, ft, n, m.group(6))],
                )
            )
        else:
            m = re.fullmatch(
                r"(When you make an extra attack as a result of using a weapon that "
                r"has the Light property, you can add your ability modifier to the "
                r"damage of that attack if you aren't already adding it to the "
                r"damage\.)",
                line,
            )
            assert m, line
            out.append(
                row(
                    key,
                    {
                        "family": "extra_attack_ability_damage",
                        "of": ref(LIGHT),
                    },
                    src(FEATS, ft, n, m.group(1)),
                )
            )
    return out


def choice(key: tuple[str, str], count: int, replaceable: bool) -> dict[str, Any]:
    return {
        "family": "fighting_style_feat_choice",
        "count": count,
        "gain_levels": {"entitlement_key": key[0]},
        "replaceable_on_class_level_gain": replaceable,
    }


def features(cl: list[str]) -> list[dict[str, Any]]:
    out = []
    fighter = section(cl, "#### Level 1: Fighting Style")
    n = one(cl, fighter, "gain a Fighting Style feat")
    m = re.fullmatch(
        r"(You have honed your martial prowess and gain (a) Fighting Style feat of "
        r"your choice) \(see \"Feats\"\)\. Defense is recommended\.",
        cl[n - 1],
    )
    assert m, cl[n - 1]
    n2 = one(cl, fighter, "replace the feat")
    m2 = re.fullmatch(
        r"(Whenever you gain a Fighter level, you can replace the feat you chose "
        r"with a different Fighting Style feat\.)",
        cl[n2 - 1],
    )
    assert m2, cl[n2 - 1]
    out.append(
        row(
            FIGHTER,
            choice(FIGHTER, 1, True),
            src(CLASSES, cl, n, m.group(1)),
            [src(CLASSES, cl, n2, m2.group(1))],
        )
    )
    champion = section(cl, "#### Level 7: Additional Fighting Style")
    n = one(cl, champion, "Fighting Style feat")
    m = re.fullmatch(
        r"(You gain (another) Fighting Style feat of your choice\.)", cl[n - 1]
    )
    assert m, cl[n - 1]
    out.append(
        row(CHAMPION, choice(CHAMPION, 1, False), src(CLASSES, cl, n, m.group(1)))
    )
    heads = [i for i, x in enumerate(cl) if x == "#### Level 2: Fighting Style"]
    for key, option, cls, listed, ability in (
        (PALADIN, BLESSED, "Paladin", "Cleric", "Charisma"),
        (RANGER, DRUIDIC, "Ranger", "Druid", "Wisdom"),
    ):
        (begin,) = [i for i in heads if _class_of(cl, i) == cls]
        where = section(cl, "#### Level 2: Fighting Style", begin)
        n = one(cl, where, "Instead of choosing")
        m = re.fullmatch(
            r"(You gain (a) Fighting Style feat of your choice) \(see \"Feats\"( for "
            r"feats)?\)\. (Instead of choosing one of those feats, you can choose the "
            r"option below\.)",
            cl[n - 1],
        )
        assert m, cl[n - 1]
        out.append(
            row(
                key,
                choice(key, 1, False),
                src(CLASSES, cl, n, m.group(1)),
                [src(CLASSES, cl, n, m.group(4))],
            )
        )
        n = one(cl, where, "cantrips of your choice")
        m = re.fullmatch(
            rf"(?:\*\*|_){option[1].replace('_', ' ').title()}\.(?:\*\*|_) "
            rf"(You learn (two) ({listed}) cantrips of your choice) \(see the "
            rf"{listed} class's section for a list of {listed} spells\)\. "
            rf"_\w+_ and _[\w ]+_ are recommended\. "
            rf"(The chosen cantrips count as ({cls}) spells for you, and ({ability}) "
            rf"is your spellcasting ability for them\.) "
            rf"(Whenever you gain a {cls} level, you can replace one of these "
            rf"cantrips with another {listed} cantrip\.)",
            cl[n - 1],
        )
        assert m, cl[n - 1]
        out.append(
            row(
                option,
                {
                    "family": "fighting_style_cantrip_option",
                    "instead_of": ref(key),
                    "cantrips": WORDS[m.group(2)],
                    "spell_list_of": f"classes.{m.group(3).lower()}",
                    "counts_as_spells_of": f"classes.{m.group(5).lower()}",
                    "spellcasting_ability": m.group(6).lower(),
                    "replace_one_on_class_level_gain": True,
                },
                src(CLASSES, cl, n, m.group(1)),
                [src(CLASSES, cl, n, m.group(4)), src(CLASSES, cl, n, m.group(7))],
            )
        )
    return out


def _class_of(cl: list[str], i: int) -> str:
    """The class whose ``## <Class>`` section holds line index *i*."""
    for line in reversed(cl[:i]):
        if line.startswith("## "):
            return line[3:].strip()
    raise AssertionError(i)


def troll(mo: list[str]) -> list[dict[str, Any]]:
    block = section(mo, "### Troll")
    n = one(mo, block, "Loathsome Limbs")
    m = re.fullmatch(
        r"\*\*_(Loathsome Limbs) \(\d/Day\)\._\*\* "
        r"(If the troll ends (any) turn (Bloodied) and took (\d+)\+ (Slashing) damage "
        r"during that turn, (one) of the troll's limbs is severed, falls into the "
        r"troll's space, and becomes a) \*\*Troll Limb\*\*\. "
        r"The limb acts immediately after the troll's turn\. "
        r"(The troll has (1) Exhaustion level for each missing limb, and it grows "
        r"replacement limbs the next time it regains Hit Points\.)",
        mo[n - 1],
    )
    assert m, mo[n - 1]
    return [
        row(
            TROLL,
            {
                "family": "creature_limb_severance",
                "entry": m.group(1),
                "section": "trait",
                "at": "end_of_turn",
                "on_any_turn": m.group(3) == "any",
                "requires_bloodied": m.group(4) == "Bloodied",
                "damage_type": m.group(6).lower(),
                "minimum_damage_during_turn": int(m.group(5)),
                "limbs_per_trigger": WORDS[m.group(7)],
                "becomes": LIMB,
                "placed_in_source_space": True,
                "exhaustion_levels_per_missing_limb": int(m.group(9)),
                "regrows_on_next_hit_point_regain": True,
            },
            src(MONSTERS, mo, n, m.group(2)),
            [src(MONSTERS, mo, n, m.group(8))],
        )
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", type=Path, default=REPO / ORACLE)
    parser.add_argument("--out", type=Path, default=HERE / "c26.json")
    args = parser.parse_args()
    recorded = args.base.resolve() == (REPO / ORACLE).resolve()
    if not recorded and args.out.resolve().parent == HERE:
        raise SystemExit("a non-recorded base may only be written outside the packet")
    if not args.base.exists():
        raise SystemExit(f"base not found: {args.base}")
    if recorded:
        assert sha(args.base) == ORACLE_SHA, "the recorded C25 oracle has changed"
    for rel, digest in CANDIDATE_PINS.items():
        assert sha(REPO / rel) == digest, f"{rel} is not the approved one"
    for name, digest in SOURCE_PINS.items():
        assert sha(REPO / SOURCES / name) == digest, f"{name} is not the pinned one"
    c25 = json.loads((REPO / C25_CANDIDATE).read_text(encoding="utf-8"))
    oracle = json.loads(args.base.read_text(encoding="utf-8"))
    check_base(oracle, c25)

    def read(name: str) -> list[str]:
        return (REPO / SOURCES / name).read_text(encoding="utf-8").splitlines()

    facts = [*feats(read(FEATS)), *features(read(CLASSES)), *troll(read(MONSTERS))]
    batch_of = {(r, c): b for r, c, b, _ in TARGETS}
    assert len(facts) == len(batch_of)
    assert {(f["record_key"], f["component_key"]) for f in facts} == set(batch_of)
    reviewed = json.loads((HERE / "reviewed.json").read_text(encoding="utf-8"))
    base_rel = ORACLE if recorded else str(args.base)
    candidate: dict[str, Any] = {
        "candidate_id": "15d-C26-m1-fighting-style-loathsome-limbs",
        "status": "RAW CANDIDATE: not accepted, recorded or published",
        "dry_run_base": not recorded,
        "anchored_successor_sha256": sha(args.base),
        "baseline": {
            "successor": "C25",
            "oracle": args.base.name,
            "release_version": oracle["release_binding"]["release_version"],
            "schema": oracle["representation_schema"]["version"],
        },
        "schema_delta": {
            "to": SCHEMA_38,
            "new_families": list(NEW_FAMILIES),
            "new_vocabulary": {},
            "new_vocabulary_members": {},
            "new_value_objects": [],
            "reused_families": [],
            "reused_vocabulary": [
                "AbilityScore",
                "ArmorCategory",
                "DamageType",
                "EntrySection",
                "RangeClass",
                "RecurrenceBoundary",
                "WeaponProperty",
            ],
            "reused_value_objects": ["ComponentReference", "ProgressionReference"],
        },
        "pins": {
            base_rel: sha(args.base),
            **{f"{SOURCES}/{k}": v for k, v in SOURCE_PINS.items()},
            **CANDIDATE_PINS,
        },
        "batches": {
            b: sorted(f"{r}/{c}" for r, c, bb, _ in TARGETS if bb == b)
            for b in (COF, CL, MON)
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
        "reasons_kept": [],
        "left_prose_bound": [
            *c25["left_prose_bound"],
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
