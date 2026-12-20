"""CRD Issue 15d -- independently validate raw candidate C25.

REVIEW MATERIAL ONLY. Standard library only; reads no project code and shares
no code with ``derive_c25.py``. Run from the checkout's root:

    python review-15d-m1/candidate-c25/validate_c25.py

It re-reads every typed value from the SRD by its own route (whole-file
searches for the printed sentences, each checked under its heading, not
section walks), takes each target's batch from the recorded oracle's own
acceptance records, checks the cross-feature references against recorded
C24 (the aura they name, Rage as Relentless Rage names it, the accepted Heroic
Inspiration limit left unchanged), and checks that seeded mutations of
``c25.json`` are each refused by a named check. Writes ``validation.json``.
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
REPO = HERE.parent.parent
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
ORACLE = REPO / (
    "src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c24.json"
)
C24 = REPO / "review-15d-m1/candidate-c24/c24.json"
C19 = REPO / "review-15d-m1/candidate-c19/c19.json"
C17 = REPO / "review-15d-m1/candidate-c17/c17.json"
#: Each batch's accepted render and the packet report naming its SHA.
PROPOSALS = {
    "classes": (
        "review-15d-m1/native-c24/preview/classes-C24-PROPOSAL.json",
        "review-15d-m1/native-c24/reports/c24-preview.json",
    ),
    "checks-actions-rests": (
        "review-15d-m1/native-c23/preview/checks-actions-rests-C23-PROPOSAL.json",
        "review-15d-m1/native-c23/reports/c23-preview.json",
    ),
}
AWARD = "play.d20_tests/gaining_heroic_inspiration"
LIMIT = "play.d20_tests/only_one_heroic_inspiration"
AOP = "classes.paladin.aura_of_protection/aura_of_protection"
EXP = "classes.paladin.aura_expansion/aura_expansion"
COURAGE = "classes.paladin.aura_of_courage/aura_of_courage"
DEVOTION = "classes.paladin.oath_of_devotion.aura_of_devotion/aura_of_devotion"
MINDLESS = "classes.barbarian.path_of_the_berserker.mindless_rage/mindless_rage"
RELENTLESS = "classes.barbarian.relentless_rage/relentless_rage"
FILE_OF = {AWARD: "playing-the-game.md"}
READINGS = {
    "award_types_only_the_permission",
    "award_recipient_is_a_player_character",
    "award_duplicate_is_the_accepted_limit",
    "aura_emanation_and_incapacitated",
    "aura_allies_are_the_scenes",
    "aura_bonus_minimum",
    "aura_one_at_a_time_is_the_beneficiarys_choice",
    "aura_expansion_replaces_only_the_size",
    "aura_immunity_follows_the_aura",
    "aura_entering_ally_is_suppressed_not_cured",
    "mindless_rage_ends_on_entry",
    "mindless_rage_names_rage_as_relentless_rage_does",
    "conditional_immunity_is_not_condition_effect",
}
#: Lines whose rules C25 accounts for without typing, and words each holds.
NAMED = {
    ("playing-the-game.md", 421): "_Only One at a Time._",
    ("rules-glossary.md", 865): "#### Heroic Inspiration",
    ("rules-glossary.md", 869): "it's lost unless",
    ("classes.md", 5173): "expend 3 Focus Points",
    ("classes.md", 5982): "Half Cover while in your Aura of Protection",
    ("classes.md", 5986): "imbue your Aura of Protection",
    ("classes.md", 876): "Reaction",
    ("feats.md", 139): "_Improve Fate._",
    ("monsters-A-Z.md", 15129): "**_Bound._**",
    ("monsters-A-Z.md", 12322): "**_Confer Fire Resistance._**",
    ("monsters-A-Z.md", 17246): "**_Loathsome Limbs (4/Day)._**",
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def lines_of(name: str) -> list[str]:
    return (SRC / name).read_text(encoding="utf-8").splitlines()


def find(name: str, pattern: str) -> tuple[int, re.Match[str]]:
    """The one line of *name* matching *pattern* (searched), 1-based."""
    hits = [
        (n, m)
        for n, line in enumerate(lines_of(name), 1)
        if (m := re.search(pattern, line))
    ]
    assert len(hits) == 1, (name, pattern, [n for n, _ in hits])
    return hits[0]


def under(name: str, n: int, heading: str) -> bool:
    """Line *n* of *name* sits in the section that *heading* opens."""
    for line in reversed(lines_of(name)[: n - 1]):
        if line.startswith("#"):
            return line == heading
    return False


def comp_ref(key: str) -> dict[str, str]:
    record, component = key.split("/")
    return {"record_key": record, "component_key": component}


def expected() -> tuple[dict[str, list[dict[str, Any]]], dict[str, int]]:
    """Each typed fact, re-read from its printed sentence, and its line."""
    want: dict[str, list[dict[str, Any]]] = {}
    line: dict[str, int] = {}
    n, _ = find(
        "playing-the-game.md",
        r"^> _Gaining Heroic Inspiration\._ Your GM can give you Heroic Inspiration "
        r"for a variety of reasons\.",
    )
    assert under("playing-the-game.md", n, "#### Interactions with Rerolls")
    want[AWARD] = [{"family": "heroic_inspiration_award"}]
    line[AWARD] = n
    n, m = find(
        "classes.md",
        r"^You radiate a protective, unseeable aura in a (\d+)-foot Emanation that "
        r"originates from you\. The aura is inactive while you have the (\w+) "
        r"condition\.$",
    )
    assert under("classes.md", n, "#### Level 6: Aura of Protection")
    aura = {
        "family": "feature_aura",
        "emanation_ft": int(m.group(1)),
        "inactive_while_holder_has": m.group(2).lower(),
    }
    n2, m2 = find(
        "classes.md",
        r"^You and your allies in the aura gain a bonus to saving throws equal to "
        r"your (\w+) modifier \(minimum bonus of \+(\d+)\)\.$",
    )
    n3, _ = find(
        "classes.md",
        r"^If another Paladin is present, a creature can benefit from only one Aura "
        r"of Protection at a time; the creature chooses which aura while in them\.$",
    )
    assert n < n2 < n3 and all(
        under("classes.md", k, "#### Level 6: Aura of Protection") for k in (n2, n3)
    )
    want[AOP] = [
        aura,
        {
            "family": "aura_save_bonus",
            "modifier": m2.group(1).lower(),
            "minimum": int(m2.group(2)),
        },
        {
            "family": "aura_benefit_exclusivity",
            "at_most": 1,
            "beneficiary_chooses": True,
        },
    ]
    line[AOP] = n  # the first; the other two are checked by quote below
    n, m = find(
        "classes.md", r"^Your Aura of Protection is now a (\d+)-foot Emanation\.$"
    )
    assert under("classes.md", n, "#### Level 18: Aura Expansion")
    want[EXP] = [
        {
            "family": "aura_size_replacement",
            "of": comp_ref(AOP),
            "emanation_ft": int(m.group(1)),
        }
    ]
    line[EXP] = n
    for key, heading, condition in (
        (COURAGE, "#### Level 10: Aura of Courage", "Frightened"),
        (DEVOTION, "#### Level 7: Aura of Devotion", "Charmed"),
    ):
        n, m = find(
            "classes.md",
            rf"^You and your allies have Immunity to the ({condition}) condition "
            rf"while in your Aura of Protection\. If a {condition} ally enters the "
            r"aura, that condition has no effect on that ally while there\.$",
        )
        assert under("classes.md", n, heading)
        want[key] = [
            {
                "family": "aura_condition_immunity",
                "condition": m.group(1).lower(),
                "aura": comp_ref(AOP),
            }
        ]
        line[key] = n
    n, m = find(
        "classes.md",
        r"^You have Immunity to the (\w+) and (\w+) conditions while your Rage is "
        r"active\. If you're \1 or \2 when you enter your Rage, the condition ends on "
        r"you\.$",
    )
    assert under("classes.md", n, "#### Level 6: Mindless Rage")
    want[MINDLESS] = [
        {
            "family": "condition_immunity_while_active",
            "conditions": sorted([m.group(1).lower(), m.group(2).lower()]),
            "while_active": {
                "record_key": "classes.barbarian.rage",
                "component_key": "rage",
            },
        }
    ]
    line[MINDLESS] = n
    return want, line


def load() -> dict[str, Any]:
    return {
        "oracle": json.loads(ORACLE.read_text(encoding="utf-8")),
        "c24": json.loads(C24.read_text(encoding="utf-8")),
        "c19": json.loads(C19.read_text(encoding="utf-8")),
        "c17": json.loads(C17.read_text(encoding="utf-8")),
        "srd": {
            n: lines_of(n)
            for n in (
                "playing-the-game.md",
                "classes.md",
                "rules-glossary.md",
                "feats.md",
                "monsters-A-Z.md",
            )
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

    oracle, c24, srd = prior["oracle"], prior["c24"], prior["srd"]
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
        and len(c["pins"]) == 4,
    )
    ok(
        "base_is_recorded_c24_at_schema_36",
        c["anchored_successor_sha256"] == sha(ORACLE)
        and not c["dry_run_base"]
        and c["baseline"]
        == {
            "successor": "C24",
            "oracle": ORACLE.name,
            "release_version": oracle["release_binding"]["release_version"],
            "schema": "5d-representation-schema-36",
        }
        and oracle["representation_schema"]["version"] == "5d-representation-schema-36",
    )
    ok(
        "every_c24_fact_is_in_the_base",
        all(f["fact"] in comps[key_of(f)]["facts"] for f in c24["facts"]),
    )
    ok("exactly_the_six_components", set(typed) == set(want))
    ok(
        "each_component_holds_exactly_its_reread_facts_in_order",
        all(typed.get(k) == v for k, v in want.items()),
    )
    sources = [
        (key_of(f), f["fact"]["family"], s)
        for f in c["facts"]
        for s in (f["source"], *f.get("more_sources", []))
    ]
    ok(
        "every_source_quote_is_its_line_and_holds_its_clause",
        all(
            s["file"] in srd
            and srd[s["file"]][s["line"] - 1] == s["quote"]
            and s["clause"] in s["quote"]
            for _, _, s in sources
        ),
    )
    aop_lines = {
        "feature_aura": line[AOP],
        "aura_save_bonus": line[AOP] + 2,
        "aura_benefit_exclusivity": line[AOP] + 4,
    }
    ok(
        "sources_are_the_printed_lines",
        all(
            s["line"] == (aop_lines[fam] if k == AOP else line.get(k))
            and s["file"] == FILE_OF.get(k, "classes.md")
            for k, fam, s in sources
        ),
    )
    two = {
        (key_of(f), f["fact"]["family"]) for f in c["facts"] if f.get("more_sources")
    }
    ok(
        "two_sentence_facts_cite_both_sentences",
        two
        == {
            (AOP, "feature_aura"),
            (COURAGE, "aura_condition_immunity"),
            (DEVOTION, "aura_condition_immunity"),
            (MINDLESS, "condition_immunity_while_active"),
        }
        and all(
            len(f["more_sources"]) == 1
            and f["source"]["clause"] != f["more_sources"][0]["clause"]
            and f["source"]["clause"] not in f["more_sources"][0]["clause"]
            and f["more_sources"][0]["clause"] not in f["source"]["clause"]
            and f["more_sources"][0]["quote"] == f["source"]["quote"]
            for f in c["facts"]
            if f.get("more_sources")
        ),
    )
    award = [f for f in c["facts"] if key_of(f) == AWARD]
    ok(
        "the_award_types_the_permission_not_the_reasons",
        len(award) == 1
        and award[0]["source"]["clause"] == "Your GM can give you Heroic Inspiration"
        and not award[0].get("more_sources")
        and ("playing-the-game.md", [423])
        in [(e["file"], e["lines"]) for e in c["left_prose_bound"]],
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
        and set(c["batches"]) == {"checks-actions-rests", "classes"},
    )
    ok(
        "targets_are_unconditioned_and_optionless_in_the_base",
        all(
            (comps[k]["options"], comps[k]["applies_when"], comps[k]["fact_qualifiers"])
            == ([], None, [])
            for k in want
        )
        and {k: comps[k]["irreducibility_reason_code"] for k in want}
        == {k: ("gamemaster_latitude" if k == AWARD else None) for k in want},
    )
    ok(
        "handling_moves_are_the_four_prose_bound_targets",
        sorted((key_of(h), h["from"], h["to"]) for h in c["handling_moves"])
        == sorted(
            (k, "prose_bound", "mixed")
            for k in want
            if comps[k]["handling"] == "prose_bound" and comps[k]["facts"] == []
        )
        and len(c["handling_moves"]) == 4,
    )
    mixed = [k for k in want if comps[k]["handling"] == "mixed"]
    ok(
        "mixed_targets_keep_only_their_progression_entry",
        sorted(mixed) == sorted([DEVOTION, MINDLESS])
        and all(
            [f["family"] for f in comps[k]["facts"]] == ["progression_entry"]
            for k in mixed
        )
        and [comps[k]["facts"][0]["level"] for k in (DEVOTION, MINDLESS)] == [7, 6]
        and sorted(key_of(e) for e in c["facts_added_to_mixed"]) == sorted(mixed),
    )
    ok(
        "the_award_keeps_its_gamemaster_latitude",
        c.get("reasons_kept")
        == [
            {
                **comp_ref(AWARD),
                "irreducibility_reason_code": "gamemaster_latitude",
            }
        ]
        and sum(
            1
            for x in comps.values()
            if x["handling"] == "mixed"
            and x["irreducibility_reason_code"] == "gamemaster_latitude"
        )
        > 0,
    )
    ok(
        "record_kinds_for_placement",
        kinds["play.d20_tests"] == "general_rule"
        and all(kinds[k.split("/")[0]] == "class_feature" for k in want if k != AWARD)
        and kinds["classes.barbarian.rage"] == "class_feature",
    )
    new = set(c["schema_delta"]["new_families"])
    ok("no_c25_family_in_the_base", not [f for f in every if f["family"] in new])
    refs = [
        v
        for k in (EXP, COURAGE, DEVOTION)
        for f in typed.get(k, [])
        for name, v in f.items()
        if name in ("of", "aura")
    ]
    ok(
        "aura_references_name_the_aura_of_protection_once_each",
        len(refs) == 3
        and all(v == comp_ref(AOP) for v in refs)
        and [f["family"] for f in typed.get(AOP, [])].count("feature_aura") == 1,
    )
    relentless = [
        f["while_active"]
        for f in comps[RELENTLESS]["facts"]
        if f["family"] == "zero_hit_point_save_option"
    ]
    ok(
        "mindless_rage_names_rage_as_relentless_rage_does",
        [f.get("while_active") for f in typed.get(MINDLESS, [])] == relentless
        and len(relentless) == 1
        and f"{relentless[0]['record_key']}/{relentless[0]['component_key']}" in comps,
    )
    progression = {
        f["entitlement_key"]: f["level"]
        for f in comps["classes.paladin/progression"]["facts"]
        if f["family"] == "progression_entry"
    }
    ok(
        "auras_named_are_gained_after_the_aura_of_protection",
        progression.get("classes.paladin.aura_of_protection") == 6
        and progression.get("classes.paladin.aura_of_courage") == 10
        and progression.get("classes.paladin.aura_expansion") == 18,
    )
    ok(
        "the_heroic_inspiration_limit_is_the_accepted_one_left_unchanged",
        comps[LIMIT]["facts"]
        == [
            {
                "at_most": 1,
                "duplicate_may_go_to": "player_character_in_group_who_lacks_it",
                "family": "heroic_inspiration_limit",
            }
        ]
        and LIMIT not in typed,
    )
    ok(
        "schema_delta_is_37_with_seven_families_and_no_vocabulary",
        c["schema_delta"]["to"] == "5d-representation-schema-37"
        and sorted(new)
        == [
            "aura_benefit_exclusivity",
            "aura_condition_immunity",
            "aura_save_bonus",
            "aura_size_replacement",
            "condition_immunity_while_active",
            "feature_aura",
            "heroic_inspiration_award",
        ]
        and c["schema_delta"]["new_vocabulary_members"] == {}
        and c["schema_delta"]["new_vocabulary"] == {}
        and c["schema_delta"]["new_value_objects"] == []
        and c["schema_delta"]["reused_families"] == []
        and {f["fact"]["family"] for f in c["facts"]} == new,
    )
    added = c["left_prose_bound"][len(c24["left_prose_bound"]) :]
    ok(
        "left_prose_is_c24s_plus_exactly_three",
        c["left_prose_bound"][: len(c24["left_prose_bound"])] == c24["left_prose_bound"]
        and [(e["file"], e["lines"]) for e in added]
        == [
            ("playing-the-game.md", [423]),
            ("playing-the-game.md", [425]),
            ("classes.md", [5623]),
        ],
    )
    inherited = {
        (e["file"], n) for e in c24["left_prose_bound"] for n in e.get("lines", [])
    }
    typed_lines = {(s["file"], s["line"]) for _, _, s in sources}
    ok("no_inherited_left_prose_line_is_typed", not typed_lines & inherited)

    def deferred(cand: dict[str, Any], file: str, n: int) -> int:
        return len(
            [
                e
                for e in cand["not_in_this_candidate"]
                if e.get("file") == file and n in e.get("lines", [])
            ]
        )

    ok(
        "c19_and_c17_deferrals_exist_and_are_superseded_by_name",
        deferred(prior["c19"], "playing-the-game.md", 423) == 1
        and deferred(prior["c19"], "playing-the-game.md", 425) == 1
        and deferred(prior["c17"], "classes.md", 361) == 1
        and [(e.get("file"), e.get("lines")) for e in c.get("supersedes_deferrals", [])]
        == [("playing-the-game.md", [423, 425]), ("classes.md", [361])]
        and "C19" in c["supersedes_deferrals"][0]["deferred_by"]
        and "C17" in c["supersedes_deferrals"][1]["deferred_by"],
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
        and ("rules-glossary.md", 867) in named
        and all(words in srd[f][n - 1] for (f, n), words in NAMED.items())
        and "Countercharm" in srd["classes.md"][873],
    )
    ok("readings_name_every_open_question", set(c["readings_to_check"]) >= READINGS)
    ok(
        "no_owner_decision_claimed",
        set(c["rulings"]) == {"default_for_15d"}
        and c["determinations"] == {}
        and "Owner instruction" not in json.dumps(c)
        and "Owner decision" not in json.dumps(c)
        and "missing_authority" not in c,
    )
    anchors = {a["batch_id"]: a for a in oracle["acceptance"]["schema_anchors"]}
    ok(
        "accepted_proposals_of_both_batches_are_on_disk_and_anchored",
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
            for b in ("classes", "checks-actions-rests")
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

    def award_with_reasons(c: dict[str, Any]) -> None:
        f = fact(c, AWARD, "heroic_inspiration_award")
        f["source"]["clause"] += " for a variety of reasons"

    def award_on_the_limit(c: dict[str, Any]) -> None:
        f = fact(c, AWARD, "heroic_inspiration_award")
        f["component_key"] = "only_one_heroic_inspiration"

    def expansion_of_courage(c: dict[str, Any]) -> None:
        fact(c, EXP, "aura_size_replacement")["fact"]["of"] = comp_ref(COURAGE)

    def devotion_names_expansion(c: dict[str, Any]) -> None:
        fact(c, DEVOTION, "aura_condition_immunity")["fact"]["aura"] = comp_ref(EXP)

    def mindless_on_rage_duration(c: dict[str, Any]) -> None:
        fact(c, MINDLESS, "condition_immunity_while_active")["fact"]["while_active"][
            "component_key"
        ] = "duration"

    def wrong_line(c: dict[str, Any]) -> None:
        fact(c, EXP, "aura_size_replacement")["source"]["line"] -= 2

    def edited_quote(c: dict[str, Any]) -> None:
        s = fact(c, AOP, "aura_save_bonus")["source"]
        s["quote"] = s["quote"].replace("+1", "+2")

    def swap_batch(c: dict[str, Any]) -> None:
        b = c["batches"]
        b["classes"], b["checks-actions-rests"] = (
            b["checks-actions-rests"],
            b["classes"],
        )

    def superior_defense_typed(c: dict[str, Any]) -> None:
        extra = copy.deepcopy(fact(c, AOP, "aura_save_bonus"))
        extra.update(
            record_key="classes.monk.superior_defense", component_key="superior_defense"
        )
        c["facts"].append(extra)

    def limit_retyped(c: dict[str, Any]) -> None:
        extra = copy.deepcopy(fact(c, AWARD, "heroic_inspiration_award"))
        extra.update(component_key="only_one_heroic_inspiration")
        extra["fact"] = {
            "family": "heroic_inspiration_limit",
            "at_most": 1,
            "duplicate_may_go_to": None,
        }
        c["facts"].append(extra)

    def owner_ruling(c: dict[str, Any]) -> None:
        c["rulings"]["award"] = "Owner decision: the GM awards freely"

    def other_render(c: dict[str, Any]) -> None:
        c["accepted_proposals"][0]["rendered_sha256"] = "0" * 64

    return {
        "award_dropped": drop(AWARD, "heroic_inspiration_award"),
        "award_with_a_field": set_(AWARD, "heroic_inspiration_award", "by", "player"),
        "award_clause_takes_the_reasons": award_with_reasons,
        "award_moved_to_the_limit": award_on_the_limit,
        "award_reason_not_kept": lambda c: c.update(reasons_kept=[]),
        "limit_retyped": limit_retyped,
        "aura_5_feet": set_(AOP, "feature_aura", "emanation_ft", 5),
        "aura_off_while_unconscious": set_(
            AOP, "feature_aura", "inactive_while_holder_has", "unconscious"
        ),
        "aura_inactivity_uncited": uncite(AOP, "feature_aura"),
        "aura_dropped": drop(AOP, "feature_aura"),
        "bonus_wisdom": set_(AOP, "aura_save_bonus", "modifier", "wisdom"),
        "bonus_minimum_0": set_(AOP, "aura_save_bonus", "minimum", 0),
        "two_auras_at_once": set_(AOP, "aura_benefit_exclusivity", "at_most", 2),
        "holder_chooses": set_(
            AOP, "aura_benefit_exclusivity", "beneficiary_chooses", False
        ),
        "exclusivity_dropped": drop(AOP, "aura_benefit_exclusivity"),
        "expansion_20_feet": set_(EXP, "aura_size_replacement", "emanation_ft", 20),
        "expansion_of_courage": expansion_of_courage,
        "courage_charmed": set_(
            COURAGE, "aura_condition_immunity", "condition", "charmed"
        ),
        "devotion_frightened": set_(
            DEVOTION, "aura_condition_immunity", "condition", "frightened"
        ),
        "devotion_names_expansion": devotion_names_expansion,
        "courage_entering_ally_uncited": uncite(COURAGE, "aura_condition_immunity"),
        "mindless_charmed_only": set_(
            MINDLESS, "condition_immunity_while_active", "conditions", ["charmed"]
        ),
        "mindless_on_rage_duration": mindless_on_rage_duration,
        "mindless_ending_uncited": uncite(MINDLESS, "condition_immunity_while_active"),
        "superior_defense_typed": superior_defense_typed,
        "wrong_source_line": wrong_line,
        "edited_quote": edited_quote,
        "handling_move_dropped": lambda c: c.update(
            handling_moves=c["handling_moves"][1:]
        ),
        "facts_added_to_mixed_dropped": lambda c: c.update(
            facts_added_to_mixed=c["facts_added_to_mixed"][1:]
        ),
        "left_prose_dropped": lambda c: c.update(
            left_prose_bound=c["left_prose_bound"][:-1]
        ),
        "c17_supersede_unnamed": lambda c: c.update(
            supersedes_deferrals=c["supersedes_deferrals"][:1]
        ),
        "batches_swapped": swap_batch,
        "limit_unnamed": drop_named("playing-the-game.md", [421]),
        "glossary_unnamed": drop_named("rules-glossary.md", [865, 867, 869]),
        "superior_defense_unnamed": drop_named("classes.md", [5173]),
        "bound_unnamed": drop_named("monsters-A-Z.md", [15129]),
        "confer_unnamed": drop_named("monsters-A-Z.md", [12322]),
        "loathsome_limbs_unnamed": drop_named("monsters-A-Z.md", [17246]),
        "devotion_siblings_unnamed": drop_named("classes.md", [5982, 5986]),
        "owner_ruling_claimed": owner_ruling,
        "open_reading_dropped": lambda c: c["readings_to_check"].pop(
            "aura_entering_ally_is_suppressed_not_cured"
        ),
        "vocabulary_member_added": lambda c: c["schema_delta"].update(
            new_vocabulary_members={"ConditionKind": ["raging"]}
        ),
        "dry_run_base": lambda c: c.update(dry_run_base=True),
        "render_not_the_accepted_one": other_render,
    }


def main() -> None:
    prior = load()
    c = json.loads((HERE / "c25.json").read_text(encoding="utf-8"))
    results = checks(c, prior)
    refused: dict[str, list[str]] = {}
    for name, edit in mutations().items():
        bad = copy.deepcopy(c)
        edit(bad)
        refused[name] = [k for k, v in checks(bad, prior).items() if not v]
    report = {
        "candidate_sha256": sha(HERE / "c25.json"),
        "derive_sha256": sha(HERE / "derive_c25.py"),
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
