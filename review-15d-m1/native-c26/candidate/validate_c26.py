"""CRD Issue 15d -- independently validate raw candidate C26.

REVIEW MATERIAL ONLY. Standard library only; reads no project code and shares
no code with ``derive_c26.py``. Run from the checkout's root:

    python review-15d-m1/native-c26/candidate/validate_c26.py

It re-reads every typed value from the SRD by its own route (whole-file
searches for the printed sentences, each checked under its heading, not
section walks), takes each target's batch from the recorded oracle's own
acceptance records, checks the references against recorded C25 (the Light
rule's extra attack, the style features' progression levels, the class
records, the Troll Limb and the Troll's accepted 4/Day), and checks that
seeded mutations of ``c26.json`` are each refused by a named check. Writes
``validation.json``.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
ORACLE = REPO / (
    "src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c25.json"
)
C25 = REPO / "review-15d-m1/candidate-c25/c25.json"
#: Each batch's accepted render and the packet report naming its SHA.
PROPOSALS = {
    "monsters": (
        "review-15d-m1/native-c21/preview/monsters-C21-PROPOSAL.json",
        "review-15d-m1/native-c21/reports/c21-preview.json",
    ),
    "character-origins-feats": (
        "review-15d-m1/native-c24/preview/character-origins-feats-C24-PROPOSAL.json",
        "review-15d-m1/native-c24/reports/c24-preview.json",
    ),
    "classes": (
        "review-15d-m1/native-c25/preview/classes-C25-PROPOSAL.json",
        "review-15d-m1/native-c25/reports/c25-preview.json",
    ),
}
FEATS = ("archery", "defense", "great_weapon_fighting", "two_weapon_fighting")
HEADINGS = {
    "archery": "#### Archery",
    "defense": "#### Defense",
    "great_weapon_fighting": "#### Great Weapon Fighting",
    "two_weapon_fighting": "#### Two-Weapon Fighting",
}
FIGHTER = "classes.fighter.fighting_style/fighting_style"
PALADIN = "classes.paladin.fighting_style/fighting_style"
RANGER = "classes.ranger.fighting_style/fighting_style"
CHAMPION = (
    "classes.fighter.champion.additional_fighting_style/additional_fighting_style"
)
BLESSED = "classes.paladin.fighting_style/blessed_warrior"
DRUIDIC = "classes.ranger.fighting_style/druidic_warrior"
TROLL = "monsters.troll.troll/traits"
LIGHT = "equipment.weapons.light/light"
LIMB = "monsters.troll.troll_limb"
READINGS = {
    "style_feat_prerequisite_is_the_resolved_feature",
    "style_feat_prerequisite_holds_with_the_option",
    "archery_is_the_weapons_range_class",
    "defense_needs_worn_armor",
    "gwf_every_damage_die",
    "twf_names_the_light_extra_attack",
    "twf_through_nick",
    "fighter_replacement_scope",
    "option_instead_of_the_feat",
    "option_cantrips_and_replacement",
    "limbs_checked_at_every_turn_end",
    "limbs_bloodied_includes_zero",
    "limbs_damage_is_per_turn_total",
    "limbs_one_per_trigger_and_use",
    "limbs_exhaustion_per_missing_limb",
    "limbs_regrow_on_next_regain",
    "limb_severed_off_the_trolls_turn",
}
#: Lines C26 accounts for without typing, and words each holds.
NAMED = {
    ("feats.md", 17): "can be taken only once",
    ("monsters-A-Z.md", 17248): "**_Regeneration._**",
    ("monsters-A-Z.md", 17264): "### Troll Limb",
    ("monsters.md", 429): "Long Rest",
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def lines_of(name: str) -> list[str]:
    return (SRC / name).read_text(encoding="utf-8").splitlines()


def find_all(name: str, pattern: str) -> list[tuple[int, re.Match[str]]]:
    return [
        (n, m)
        for n, line in enumerate(lines_of(name), 1)
        if (m := re.search(pattern, line))
    ]


def find(name: str, pattern: str) -> tuple[int, re.Match[str]]:
    """The one line of *name* matching *pattern* (searched), 1-based."""
    hits = find_all(name, pattern)
    assert len(hits) == 1, (name, pattern, [n for n, _ in hits])
    return hits[0]


def under(name: str, n: int, heading: str, level: int = 4) -> bool:
    """Line *n* of *name* sits under *heading*, the nearest heading of at most
    *level* above it."""
    for line in reversed(lines_of(name)[: n - 1]):
        if line.startswith("#") and len(line) - len(line.lstrip("#")) <= level:
            return line == heading
    return False


def in_class(n: int, cls: str) -> bool:
    return under("classes.md", n, f"## {cls}", level=2)


def comp_ref(key: str) -> dict[str, str]:
    record, component = key.split("/")
    return {"record_key": record, "component_key": component}


def expected() -> tuple[dict[str, list[dict[str, Any]]], dict[str, list[int]]]:
    """Each typed fact, re-read from its printed sentence, and its lines."""
    want: dict[str, list[dict[str, Any]]] = {}
    line: dict[str, list[int]] = {}
    cats = find_all(
        "feats.md", r"^_Fighting Style Feat \(Prerequisite: Fighting Style Feature\)_$"
    )
    assert len(cats) == 4, cats
    for (n, _), feat in zip(cats, FEATS, strict=True):
        assert under("feats.md", n, HEADINGS[feat]), (n, feat)
        assert under("feats.md", n, "### Fighting Style Feats", level=3)
        want[f"feats.{feat}/category"] = [{"family": "fighting_style_feat"}]
        line[f"feats.{feat}/category"] = [n]
    n, m = find(
        "feats.md",
        r"^You gain a \+(\d) bonus to attack rolls you make with (\w+) weapons\.$",
    )
    assert under("feats.md", n, "#### Archery")
    want["feats.archery/archery"] = [
        {
            "family": "weapon_attack_roll_bonus",
            "bonus": int(m[1]),
            "range_class": m[2].lower(),
        }
    ]
    line["feats.archery/archery"] = [n]
    n, m = find(
        "feats.md",
        r"^While you're wearing (\w+), (\w+), or (\w+) armor, you gain a \+(\d) "
        r"bonus to Armor Class\.$",
    )
    assert under("feats.md", n, "#### Defense")
    want["feats.defense/defense"] = [
        {
            "family": "armored_armor_class_bonus",
            "bonus": int(m[4]),
            "while_wearing": [m[1].lower(), m[2].lower(), m[3].lower()],
        }
    ]
    line["feats.defense/defense"] = [n]
    n, m = find(
        "feats.md",
        r"^When you roll damage for an attack you make with a (\w+) weapon that you "
        r"are holding with two hands, you can treat any 1 or (\d) on a damage die as "
        r"a (\d)\. The weapon must have the (\S+) or (\w+) property",
    )
    assert under("feats.md", n, "#### Great Weapon Fighting")
    want["feats.great_weapon_fighting/great_weapon_fighting"] = [
        {
            "family": "damage_die_floor",
            "faces_at_most": int(m[2]),
            "treated_as": int(m[3]),
            "range_class": m[1].lower(),
            "held_with_two_hands": True,
            "weapon_properties_any_of": [m[4].lower().replace("-", "_"), m[5].lower()],
            "optional": True,
        }
    ]
    line["feats.great_weapon_fighting/great_weapon_fighting"] = [n, n]
    n, _ = find(
        "feats.md",
        r"^When you make an extra attack as a result of using a weapon that has the "
        r"Light property, you can add your ability modifier to the damage",
    )
    assert under("feats.md", n, "#### Two-Weapon Fighting")
    want["feats.two_weapon_fighting/two_weapon_fighting"] = [
        {"family": "extra_attack_ability_damage", "of": comp_ref(LIGHT)}
    ]
    line["feats.two_weapon_fighting/two_weapon_fighting"] = [n]

    def choice(key: str, replaceable: bool) -> dict[str, Any]:
        return {
            "family": "fighting_style_feat_choice",
            "count": 1,
            "gain_levels": {"entitlement_key": key.split("/")[0]},
            "replaceable_on_class_level_gain": replaceable,
        }

    n, _ = find(
        "classes.md",
        r"^You have honed your martial prowess and gain a Fighting Style feat",
    )
    n2, _ = find(
        "classes.md",
        r"^Whenever you gain a Fighter level, you can replace the feat you chose",
    )
    assert all(under("classes.md", k, "#### Level 1: Fighting Style") for k in (n, n2))
    assert in_class(n, "Fighter") and n2 == n + 2
    want[FIGHTER] = [choice(FIGHTER, True)]
    line[FIGHTER] = [n, n2]
    n, _ = find(
        "classes.md", r"^You gain another Fighting Style feat of your choice\.$"
    )
    assert under("classes.md", n, "#### Level 7: Additional Fighting Style")
    want[CHAMPION] = [choice(CHAMPION, False)]
    line[CHAMPION] = [n]
    hits = find_all(
        "classes.md",
        r"^You gain a Fighting Style feat of your choice \(see \"Feats\".*\)\. Instead "
        r"of choosing one of those feats, you can choose the option below\.$",
    )
    assert [
        in_class(n, c) for (n, _), c in zip(hits, ("Paladin", "Ranger"), strict=True)
    ] == [True, True]
    for (n, _), key in zip(hits, (PALADIN, RANGER), strict=True):
        assert under("classes.md", n, "#### Level 2: Fighting Style")
        want[key] = [choice(key, False)]
        line[key] = [n, n]
    for key, cls, listed, choose in (
        (BLESSED, "Paladin", "Cleric", PALADIN),
        (DRUIDIC, "Ranger", "Druid", RANGER),
    ):
        n, m = find(
            "classes.md",
            rf"You learn (\w+) {listed} cantrips of your choice .* count as {cls} "
            rf"spells for you, and (\w+) is your spellcasting ability for them\. "
            rf"Whenever you gain a {cls} level, you can replace one of these cantrips "
            rf"with another {listed} cantrip\.$",
        )
        assert in_class(n, cls) and n == line[choose][0] + 2
        want[key] = [
            {
                "family": "fighting_style_cantrip_option",
                "instead_of": comp_ref(choose),
                "cantrips": {"two": 2}[m[1]],
                "spell_list_of": f"classes.{listed.lower()}",
                "counts_as_spells_of": f"classes.{cls.lower()}",
                "spellcasting_ability": m[2].lower(),
                "replace_one_on_class_level_gain": True,
            }
        ]
        line[key] = [n, n, n]
    n, m = find(
        "monsters-A-Z.md",
        r"^\*\*_(Loathsome Limbs) \(4/Day\)\._\*\* If the troll ends (any) turn "
        r"Bloodied and took (\d+)\+ (\w+) damage during that turn, (one) of the "
        r"troll's limbs is severed, falls into the troll's space, and becomes a "
        r"\*\*Troll Limb\*\*\. .* The troll has (\d) Exhaustion level for each "
        r"missing limb, and it grows replacement limbs the next time it regains Hit "
        r"Points\.$",
    )
    assert under("monsters-A-Z.md", n, "#### Traits") and under(
        "monsters-A-Z.md", n, "### Troll", level=3
    )
    want[TROLL] = [
        {
            "family": "creature_limb_severance",
            "entry": m[1],
            "section": "trait",
            "at": "end_of_turn",
            "on_any_turn": m[2] == "any",
            "requires_bloodied": True,
            "damage_type": m[4].lower(),
            "minimum_damage_during_turn": int(m[3]),
            "limbs_per_trigger": {"one": 1}[m[5]],
            "becomes": LIMB,
            "placed_in_source_space": True,
            "exhaustion_levels_per_missing_limb": int(m[6]),
            "regrows_on_next_hit_point_regain": True,
        }
    ]
    line[TROLL] = [n, n]
    return want, line


def load() -> dict[str, Any]:
    return {
        "oracle": json.loads(ORACLE.read_text(encoding="utf-8")),
        "c25": json.loads(C25.read_text(encoding="utf-8")),
        "srd": {
            n: lines_of(n)
            for n in ("feats.md", "classes.md", "monsters-A-Z.md", "monsters.md")
        },
        "expected": expected(),
        "reports": {
            b: json.loads((REPO / r).read_text(encoding="utf-8"))["batches"][b]
            for b, (_, r) in PROPOSALS.items()
        },
        "rendered": {
            b: sha(REPO / p) if (REPO / p).exists() else None
            for b, (p, _) in PROPOSALS.items()
        },
    }


def key_of(f: dict[str, Any]) -> str:
    return f"{f['record_key']}/{f['component_key']}"


def checks(c: dict[str, Any], prior: dict[str, Any]) -> dict[str, bool]:
    out: dict[str, bool] = {}

    def ok(name: str, value: bool) -> None:
        out[f"V{len(out) + 1:02d} {name}"] = bool(value)

    oracle, c25, srd = prior["oracle"], prior["c25"], prior["srd"]
    rep = oracle["representation"]
    comps = {f"{x['record_key']}/{x['semantic_key']}": x for x in rep["components"]}
    kinds = {r["semantic_key"]: r["kind"] for r in rep["records"]}
    batch_of_span = {
        r["span_id"]: r["batch_id"] for r in oracle["acceptance"]["records"]
    }
    every = [
        f
        for x in comps.values()
        for f in (*x["facts"], *(g for o in x["options"] for g in o["facts"]))
    ]
    typed: dict[str, list[dict[str, Any]]] = {}
    for f in c["facts"]:
        typed.setdefault(key_of(f), []).append(f["fact"])
    want, line = prior["expected"]

    ok(
        "pins_match_the_files",
        c["pins"].get(ORACLE.relative_to(REPO).as_posix()) == sha(ORACLE)
        and all(sha(REPO / p) == d for p, d in c["pins"].items())
        and len(c["pins"]) == 5,
    )
    ok(
        "base_is_recorded_c25_at_schema_37",
        c["anchored_successor_sha256"] == sha(ORACLE)
        and not c["dry_run_base"]
        and c["baseline"]
        == {
            "successor": "C25",
            "oracle": ORACLE.name,
            "release_version": oracle["release_binding"]["release_version"],
            "schema": "5d-representation-schema-37",
        }
        and oracle["representation_schema"]["version"] == "5d-representation-schema-37",
    )
    ok(
        "every_c25_fact_is_in_the_base",
        all(f["fact"] in comps[key_of(f)]["facts"] for f in c25["facts"]),
    )
    ok("exactly_the_fifteen_components", set(typed) == set(want) and len(want) == 15)
    ok(
        "each_component_holds_exactly_its_reread_facts",
        all(typed.get(k) == v for k, v in want.items()),
    )
    sources = [
        (key_of(f), s)
        for f in c["facts"]
        for s in (f["source"], *f.get("more_sources", []))
    ]
    ok(
        "every_source_quote_is_its_line_and_holds_its_clause",
        all(
            s["file"] in srd
            and srd[s["file"]][s["line"] - 1] == s["quote"]
            and s["clause"] in s["quote"]
            and "*" not in s["clause"]
            and "_" not in s["clause"]
            for _, s in sources
        ),
    )
    ok(
        "sources_are_the_printed_lines",
        all(
            sorted(s["line"] for k2, s in sources if k2 == k) == sorted(line[k])
            for k in want
        ),
    )
    ok(
        "two_sentence_facts_cite_each_sentence_once",
        all(
            len({s["clause"] for k2, s in sources if k2 == k})
            == len([s for k2, s in sources if k2 == k])
            for k in want
        ),
    )
    bound: dict[str, set[str]] = {}
    for b in rep["prose_bindings"]:
        k = f"{b['record_key']}/{b['component_key']}"
        if k in want:
            bound.setdefault(k, set()).add(batch_of_span[b["span_id"]])
    ok(
        "batches_are_the_recorded_batches_of_the_bound_spans",
        all(len(bound.get(k, ())) == 1 for k in want)
        and c["batches"]
        == {
            b: sorted(k for k in want if bound[k] == {b})
            for b in sorted({next(iter(bound[k])) for k in want})
        }
        and set(c["batches"]) == {"character-origins-feats", "classes", "monsters"},
    )
    ok(
        "targets_are_unconditioned_reasonless_and_optionless_in_the_base",
        all(
            (
                comps[k]["options"],
                comps[k]["applies_when"],
                comps[k]["fact_qualifiers"],
                comps[k]["irreducibility_reason_code"],
            )
            == ([], None, [], None)
            for k in want
        )
        and c["reasons_kept"] == [],
    )
    ok(
        "handling_moves_are_the_thirteen_prose_bound_targets",
        sorted((key_of(h), h["from"], h["to"]) for h in c["handling_moves"])
        == sorted(
            (k, "prose_bound", "mixed")
            for k in want
            if comps[k]["handling"] == "prose_bound" and comps[k]["facts"] == []
        )
        and len(c["handling_moves"]) == 13,
    )
    mixed = sorted(k for k in want if comps[k]["handling"] == "mixed")
    ok(
        "mixed_targets_are_champion_and_troll",
        mixed == sorted([CHAMPION, TROLL])
        and sorted(key_of(e) for e in c["facts_added_to_mixed"]) == mixed,
    )
    ok(
        "record_kinds_for_placement",
        all(kinds[f"feats.{f}"] == "feat" for f in FEATS)
        and all(
            kinds[k.split("/")[0]] == "class_feature"
            for k in (FIGHTER, PALADIN, RANGER, CHAMPION)
        )
        and kinds["monsters.troll.troll"] == "creature"
        and kinds[LIMB] == "creature"
        and all(
            kinds[f"classes.{x}"] == "class"
            for x in ("cleric", "druid", "paladin", "ranger")
        ),
    )
    new = set(c["schema_delta"]["new_families"])
    ok("no_c26_family_in_the_base", not [f for f in every if f["family"] in new])
    ok(
        "twf_names_the_light_extra_attack",
        [f["family"] for f in comps[LIGHT]["facts"]] == ["light_extra_attack"]
        and [
            f.get("of")
            for f in typed.get("feats.two_weapon_fighting/two_weapon_fighting", [])
        ]
        == [comp_ref(LIGHT)],
    )

    def progression(cls: str) -> dict[str, int]:
        return {
            f["entitlement_key"]: f["level"]
            for f in comps[f"classes.{cls}/progression"]["facts"]
            if f["family"] == "progression_entry"
        }

    gains = {
        f["gain_levels"]["entitlement_key"]: key
        for key in (FIGHTER, PALADIN, RANGER, CHAMPION)
        for f in typed.get(key, [])
    }
    ok(
        "choices_gain_at_their_progression_levels",
        progression("fighter").get(FIGHTER.split("/")[0]) == 1
        and progression("paladin").get(PALADIN.split("/")[0]) == 2
        and progression("ranger").get(RANGER.split("/")[0]) == 2
        and [f["level"] for f in comps[CHAMPION]["facts"]] == [7]
        and set(gains)
        == {k.split("/")[0] for k in (FIGHTER, PALADIN, RANGER, CHAMPION)}
        and all(k.split("/")[0] == e for e, k in gains.items()),
    )
    ok(
        "only_the_fighters_level_1_feat_is_replaceable",
        {
            k: [f["replaceable_on_class_level_gain"] for f in typed.get(k, [])]
            for k in (FIGHTER, PALADIN, RANGER, CHAMPION)
        }
        == {FIGHTER: [True], PALADIN: [False], RANGER: [False], CHAMPION: [False]},
    )
    ok(
        "options_are_instead_of_their_own_records_choice",
        all(
            [f["instead_of"] for f in typed.get(k, [])] == [comp_ref(ch)]
            and k.split("/")[0] == ch.split("/")[0]
            for k, ch in ((BLESSED, PALADIN), (DRUIDIC, RANGER))
        ),
    )
    usage = [f for f in comps[TROLL]["facts"] if f["family"] == "creature_entry_usage"]
    ok(
        "troll_uses_and_limb_turn_stay_the_accepted_c20_facts",
        [(u["entry"], u["kind"], u["uses"]) for u in usage]
        == [("Loathsome Limbs", "per_day", 4)]
        and [f["family"] for f in comps[TROLL]["facts"]].count("created_creature_turn")
        == 1
        and not any(f["family"] == "creature_entry_usage" for f in typed.get(TROLL, []))
        and [f["entry"] for f in typed.get(TROLL, [])] == ["Loathsome Limbs"],
    )
    ok(
        "schema_delta_is_38_with_eight_families_and_no_vocabulary",
        c["schema_delta"]["to"] == "5d-representation-schema-38"
        and len(new) == 8
        and c["schema_delta"]["new_vocabulary_members"] == {}
        and c["schema_delta"]["new_vocabulary"] == {}
        and c["schema_delta"]["new_value_objects"] == []
        and c["schema_delta"]["reused_families"] == []
        and {f["fact"]["family"] for f in c["facts"]} == new,
    )
    added = c["left_prose_bound"][len(c25["left_prose_bound"]) :]
    ok(
        "left_prose_is_c25s_plus_exactly_four",
        c["left_prose_bound"][: len(c25["left_prose_bound"])] == c25["left_prose_bound"]
        and [(e["file"], e["lines"]) for e in added]
        == [
            ("classes.md", [4715]),
            ("classes.md", [5578, 6362]),
            ("classes.md", [5580, 6364]),
            ("monsters-A-Z.md", [17246]),
        ],
    )
    inherited = {
        (e["file"], n) for e in c25["left_prose_bound"] for n in e.get("lines", [])
    }
    typed_lines = {(s["file"], s["line"]) for _, s in sources}
    ok("no_inherited_left_prose_line_is_typed", not typed_lines & inherited)
    ok(
        "c25_loathsome_limbs_deferral_exists_and_is_superseded_by_name",
        any(
            e.get("file") == "monsters-A-Z.md" and e.get("lines") == [17246]
            for e in c25["not_in_this_candidate"]
        )
        and [(e.get("file"), e.get("lines")) for e in c.get("supersedes_deferrals", [])]
        == [("monsters-A-Z.md", [17246])]
        and "C25" in c["supersedes_deferrals"][0]["deferred_by"]
        and not any(
            e.get("file") == "monsters-A-Z.md" and e.get("lines") == [17246]
            for e in c["not_in_this_candidate"]
        ),
    )
    named = {
        (e["file"], n)
        for e in c["not_in_this_candidate"]
        if "file" in e
        for n in e["lines"]
    }
    ok(
        "untyped_neighbours_are_named_and_hold_what_they_are_named_for",
        set(NAMED) <= named
        and all(words in srd[f][n - 1] for (f, n), words in NAMED.items())
        and "Magic Resistance" in json.dumps(c["not_in_this_candidate"]),
    )
    ok("readings_name_every_open_question", set(c["readings_to_check"]) >= READINGS)
    ok(
        "no_owner_decision_claimed",
        set(c["rulings"]) == {"default_for_15d"}
        and c["determinations"] == {}
        and "Owner instruction" not in json.dumps(c)
        and "Owner decision:" not in json.dumps(c)
        and "missing_authority" not in c,
    )
    anchors = {a["batch_id"]: a for a in oracle["acceptance"]["schema_anchors"]}
    ok(
        "accepted_proposals_of_the_three_batches_are_on_disk_and_anchored",
        set(c["batches"]) == set(PROPOSALS)
        and [
            (a["batch"], a["path"], a["rendered_sha256"], a["identity"])
            for a in c["accepted_proposals"]
        ]
        == [
            (
                b,
                PROPOSALS[b][0],
                prior["reports"][b]["rendered_proposal_sha256"],
                prior["reports"][b]["proposal_identity"],
            )
            for b in ("monsters", "character-origins-feats", "classes")
        ]
        and all(
            prior["rendered"][b] == prior["reports"][b]["rendered_proposal_sha256"]
            and prior["reports"][b]["proposal_identity"]
            == anchors[b]["proposal_identity"]
            for b in PROPOSALS
        ),
    )
    return out


def mutations() -> dict[str, Callable[[dict[str, Any]], None]]:
    def fact(c: dict[str, Any], key: str, family: str) -> dict[str, Any]:
        (hit,) = [
            f for f in c["facts"] if key_of(f) == key and f["fact"]["family"] == family
        ]
        return hit

    def set_(key: str, family: str, field: str, value: Any) -> Callable[[Any], None]:
        def go(c: dict[str, Any]) -> None:
            fact(c, key, family)["fact"][field] = value

        return go

    def drop(key: str, family: str) -> Callable[[dict[str, Any]], None]:
        def go(c: dict[str, Any]) -> None:
            c["facts"] = [
                f
                for f in c["facts"]
                if not (key_of(f) == key and f["fact"]["family"] == family)
            ]

        return go

    def uncite(key: str, family: str) -> Callable[[dict[str, Any]], None]:
        def go(c: dict[str, Any]) -> None:
            del fact(c, key, family)["more_sources"]

        return go

    def drop_named(file: str, lines: list[int]) -> Callable[[dict[str, Any]], None]:
        def go(c: dict[str, Any]) -> None:
            c["not_in_this_candidate"] = [
                e
                for e in c["not_in_this_candidate"]
                if (e.get("file"), e.get("lines")) != (file, lines)
            ]

        return go

    def wrong_line(c: dict[str, Any]) -> None:
        fact(c, "feats.archery/archery", "weapon_attack_roll_bonus")["source"][
            "line"
        ] -= 2

    def edited_quote(c: dict[str, Any]) -> None:
        s = fact(c, TROLL, "creature_limb_severance")["source"]
        s["quote"] = s["quote"].replace("15+", "10+")

    def markup_in_clause(c: dict[str, Any]) -> None:
        s = fact(c, BLESSED, "fighting_style_cantrip_option")["source"]
        s["clause"] = s["quote"][: s["quote"].index(" You learn")]

    def gwf_on_archery(c: dict[str, Any]) -> None:
        f = fact(
            c, "feats.great_weapon_fighting/great_weapon_fighting", "damage_die_floor"
        )
        f.update(record_key="feats.archery", component_key="archery")

    def usage_retyped(c: dict[str, Any]) -> None:
        extra = copy.deepcopy(fact(c, TROLL, "creature_limb_severance"))
        extra["fact"] = {"family": "creature_entry_usage", "entry": "Loathsome Limbs"}
        c["facts"].append(extra)

    def swap_batch(c: dict[str, Any]) -> None:
        b = c["batches"]
        b["classes"], b["monsters"] = b["monsters"], b["classes"]

    def other_render(c: dict[str, Any]) -> None:
        c["accepted_proposals"][0]["rendered_sha256"] = "0" * 64

    return {
        "category_dropped": drop("feats.defense/category", "fighting_style_feat"),
        "category_with_a_field": set_(
            "feats.defense/category", "fighting_style_feat", "classes", ["fighter"]
        ),
        "archery_plus_1": set_(
            "feats.archery/archery", "weapon_attack_roll_bonus", "bonus", 1
        ),
        "archery_melee": set_(
            "feats.archery/archery", "weapon_attack_roll_bonus", "range_class", "melee"
        ),
        "defense_with_a_shield": set_(
            "feats.defense/defense",
            "armored_armor_class_bonus",
            "while_wearing",
            ["light", "medium", "heavy", "shield"],
        ),
        "gwf_reroll_2_to_4": set_(
            "feats.great_weapon_fighting/great_weapon_fighting",
            "damage_die_floor",
            "treated_as",
            4,
        ),
        "gwf_any_melee_weapon": set_(
            "feats.great_weapon_fighting/great_weapon_fighting",
            "damage_die_floor",
            "weapon_properties_any_of",
            ["two_handed"],
        ),
        "gwf_property_sentence_uncited": uncite(
            "feats.great_weapon_fighting/great_weapon_fighting", "damage_die_floor"
        ),
        "gwf_moved_to_archery": gwf_on_archery,
        "twf_of_nick": set_(
            "feats.two_weapon_fighting/two_weapon_fighting",
            "extra_attack_ability_damage",
            "of",
            {"record_key": "equipment.weapons.nick", "component_key": "nick"},
        ),
        "fighter_not_replaceable": set_(
            FIGHTER,
            "fighting_style_feat_choice",
            "replaceable_on_class_level_gain",
            False,
        ),
        "champion_replaceable": set_(
            CHAMPION,
            "fighting_style_feat_choice",
            "replaceable_on_class_level_gain",
            True,
        ),
        "fighter_replacement_uncited": uncite(FIGHTER, "fighting_style_feat_choice"),
        "paladin_gains_at_ranger": set_(
            PALADIN,
            "fighting_style_feat_choice",
            "gain_levels",
            {"entitlement_key": "classes.ranger.fighting_style"},
        ),
        "ranger_choice_dropped": drop(RANGER, "fighting_style_feat_choice"),
        "blessed_three_cantrips": set_(
            BLESSED, "fighting_style_cantrip_option", "cantrips", 3
        ),
        "blessed_wisdom": set_(
            BLESSED, "fighting_style_cantrip_option", "spellcasting_ability", "wisdom"
        ),
        "blessed_from_the_druid_list": set_(
            BLESSED, "fighting_style_cantrip_option", "spell_list_of", "classes.druid"
        ),
        "druidic_instead_of_paladin": set_(
            DRUIDIC, "fighting_style_cantrip_option", "instead_of", comp_ref(PALADIN)
        ),
        "blessed_replacement_uncited": uncite(BLESSED, "fighting_style_cantrip_option"),
        "blessed_markup_in_clause": markup_in_clause,
        "limbs_10_slashing": set_(
            TROLL, "creature_limb_severance", "minimum_damage_during_turn", 10
        ),
        "limbs_fire": set_(TROLL, "creature_limb_severance", "damage_type", "fire"),
        "limbs_only_its_own_turn": set_(
            TROLL, "creature_limb_severance", "on_any_turn", False
        ),
        "limbs_2_exhaustion": set_(
            TROLL, "creature_limb_severance", "exhaustion_levels_per_missing_limb", 2
        ),
        "limbs_become_trolls": set_(
            TROLL, "creature_limb_severance", "becomes", "monsters.troll.troll"
        ),
        "limbs_regrowth_uncited": uncite(TROLL, "creature_limb_severance"),
        "limbs_usage_retyped": usage_retyped,
        "wrong_source_line": wrong_line,
        "edited_quote": edited_quote,
        "handling_move_dropped": lambda c: c.update(
            handling_moves=c["handling_moves"][1:]
        ),
        "facts_added_to_mixed_dropped": lambda c: c.update(
            facts_added_to_mixed=c["facts_added_to_mixed"][1:]
        ),
        "reason_kept_claimed": lambda c: c.update(
            reasons_kept=[{**comp_ref(TROLL), "irreducibility_reason_code": "x"}]
        ),
        "left_prose_dropped": lambda c: c.update(
            left_prose_bound=c["left_prose_bound"][:-1]
        ),
        "loathsome_limbs_still_deferred": lambda c: c["not_in_this_candidate"].append(
            {"file": "monsters-A-Z.md", "lines": [17246], "what": "x", "why": "y"}
        ),
        "supersede_unnamed": lambda c: c.update(supersedes_deferrals=[]),
        "batches_swapped": swap_batch,
        "regeneration_unnamed": drop_named("monsters-A-Z.md", [17248]),
        "x_per_day_unnamed": drop_named("monsters.md", [429]),
        "open_reading_dropped": lambda c: c["readings_to_check"].pop(
            "twf_through_nick"
        ),
        "owner_ruling_claimed": lambda c: c["rulings"].update(
            styles="Owner decision: Champion may swap"
        ),
        "vocabulary_member_added": lambda c: c["schema_delta"].update(
            new_vocabulary_members={"FeatCategory": ["fighting_style"]}
        ),
        "dry_run_base": lambda c: c.update(dry_run_base=True),
        "render_not_the_accepted_one": other_render,
    }


def main() -> None:
    prior = load()
    c = json.loads((HERE / "c26.json").read_text(encoding="utf-8"))
    results = checks(c, prior)
    refused: dict[str, list[str]] = {}
    for name, edit in mutations().items():
        bad = copy.deepcopy(c)
        edit(bad)
        refused[name] = [k for k, v in checks(bad, prior).items() if not v]
    report = {
        "candidate_sha256": sha(HERE / "c26.json"),
        "derive_sha256": sha(HERE / "derive_c26.py"),
        "reviewed_sha256": sha(HERE / "reviewed.json"),
        "validate_sha256": sha(Path(__file__)),
        "checks": results,
        "all_checks_pass": all(results.values()),
        "mutations_refused": refused,
        "every_mutation_refused": all(refused.values()),
    }
    (HERE / "validation.json").write_text(
        json.dumps(report, indent=1, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    failed = [k for k, v in results.items() if not v]
    unrefused = [k for k, v in refused.items() if not v]
    print(len(results), "checks;", "failed:", failed or "none")
    print(len(refused), "mutations;", "unrefused:", unrefused or "none")
    if failed or unrefused:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
