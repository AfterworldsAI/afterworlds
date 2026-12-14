"""CRD Issue 15d -- independently validate raw candidate C23.

REVIEW MATERIAL ONLY. Standard library only; reads no project code and shares
no code with ``derive_c23.py``. Run from the checkout's root:

    python review-15d-m1/candidate-c23/validate_c23.py

It re-reads every typed value from the SRD by its own route (whole-file
searches for the printed sentences, not section walks), takes each target's
batch from the recorded oracle's own acceptance records, compares Retaliation's
reused facts with the accepted Opportunity Attack's, sweeps every SRD line that
rerolls or replaces a roll, and checks that seeded mutations of ``c23.json``
are each refused by a named check. Writes ``validation.json``.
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
    "src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c22.json"
)
C22 = REPO / "review-15d-m1/candidate-c22/c22.json"
C19 = REPO / "review-15d-m1/candidate-c19/c19.json"
PROPOSALS = {
    # batch: (rendered file, the native report that rendered it)
    "checks-actions-rests": (
        "review-15d-m1/native-c19/preview/checks-actions-rests-C19-PROPOSAL.json",
        "review-15d-m1/native-c19/reports/c19-preview.json",
    ),
    "character-origins-feats": (
        "review-15d-m1/native-c22/preview/character-origins-feats-C22-PROPOSAL.json",
        "review-15d-m1/native-c22/reports/c22-preview.json",
    ),
    "classes": (
        "review-15d-m1/native-c22/preview/classes-C22-PROPOSAL.json",
        "review-15d-m1/native-c22/reports/c22-preview.json",
    ),
}
RET = "classes.barbarian.path_of_the_berserker.retaliation/retaliation"
LUCK = "character_origins.halfling/luck"
HI = "play.d20_tests/heroic_inspiration"
RR = "play.d20_tests/rerolls"
GLOSSARY_HI = "glossary.heroic_inspiration/heroic_inspiration"
#: The Owner decision's terms (relayed; paraphrased, never quoted as the
#: Owner's words).
OWNER_TERMS = (
    "Owner decision",
    "paraphrased, not the Owner's own words",
    "offer Retaliation",
    "extraordinary continuing concealment",
    "ambush and plot secrets",
)
#: Codex SRD/engineering determinations: never attributed to the Owner.
DETERMINATIONS = {
    "retaliation_damage_source",
    "luck_on_either_die",
    "heroic_inspiration_cost",
}
UNARMED = "glossary.unarmed_strike"
U_DEF = f"{UNARMED}/definition"
U_CHOICE = f"{UNARMED}/effect_choice"
U_DAMAGE = f"{UNARMED}/damage_option"
GIFT = (
    "classes.warlock.eldritch_invocation_options.gift_of_the_depths/gift_of_the_depths"
)
#: Recovered accepted proposals: batch -> (rendered file, rendered SHA-256).
#: Their content identity against the recorded anchor needs project code; the
#: native builder proves it (``load_proposal(expected_identity=...)``).
RECOVERED = {
    "actions-pilot": (
        ".claude-pr/recover23-scratch/out/actions-pilot-RECOVERED-8781d4e0-a3b-"
        "PROPOSAL.json",
        "be243936b025d7dda8ef60c13e6e8c1f9940dda03963adb31f1ff15139291ff6",  # pragma: allowlist secret  # noqa: E501
    ),
    "class-option-catalogues": (
        ".claude-pr/recover23-scratch/out/class-option-catalogues-RECOVERED-"
        "8781d4e0-a3b-PROPOSAL.json",
        "b4f6f226b013c9271d59afa4247bc021ba5a591cce88353185a58c0ffcb6884d",  # pragma: allowlist secret  # noqa: E501
    ),
    "rules-glossary-completion": (
        ".claude-pr/recover23-scratch/out/rules-glossary-completion-RECOVERED-"
        "8781d4e0-a3b-PROPOSAL.json",
        "d184f15cfbe9e2d30fdc611f5030527d9e8c31261273842babd5f71a9ce9b2ec",  # pragma: allowlist secret  # noqa: E501
    ),
}
#: Lines that reroll or replace a roll, a die or a result. Headings are not
#: rules and are skipped (the sweep reads ``#`` lines out).
SWEEP = re.compile(
    r"\breroll|\bre-roll|new roll|roll again\b|turn the roll into|replace the d20"
    r"|roll the weapon's damage dice twice|treat a d20 roll|replace the number you roll"
    r"|in place of the (total|roll)",
    re.IGNORECASE,
)
READINGS = {
    "retaliation_reuses_the_opportunity_attack_shape",
    "retaliation_unarmed_strike_options_not_restated",
    "retaliation_prints_no_sight_requirement",
    "retaliation_timing_is_the_general_reaction_rule",
    "retaliation_damage_absorbed_by_temporary_hit_points",
    "retaliation_damage_from_a_creature_is_open",
    "die_reroll_context_selects_the_die",
    "luck_reaches_every_d20_test_including_initiative",
    "must_use_new_roll_is_final",
    "heroic_inspiration_cost_reuses_resource_expenditure",
    "heroic_inspiration_timing_is_the_family_meaning",
    "one_die_under_advantage_or_disadvantage",
    "unarmed_strike_needs_its_own_families",
    "unarmed_strike_definition_is_melee_within_5_feet",
    "unarmed_strike_effect_choice_names_its_option_components",
    "unarmed_strike_damage_needs_no_weapon_proficiency",
    "gift_of_the_depths_reuses_speed_grant",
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


def expected_facts() -> dict[str, list[dict[str, Any]]]:
    """Each typed fact, re-read from its printed sentence."""
    n, m = find(
        "classes.md",
        r"^When you take damage from a creature that is within (\d+) feet of you, "
        r"you can take a Reaction to make one (\w+) attack against that creature, "
        r"using a (weapon) or an (Unarmed Strike)\.$",
    )
    heading = lines_of("classes.md")[n - 3]
    assert heading == "#### Level 10: Retaliation", heading
    ret: list[dict[str, Any]] = [
        {"family": "action_economy", "cost": "reaction"},
        {
            "family": "action_allowance",
            "activity": "attack_roll",
            "cost": None,
            "count": 1,
            "per": "owning_effect",
        },
        {
            "family": "damage_triggered_attack",
            "from_creature_within_ft": int(m.group(1)),
            "range_class": m.group(2),
            "made_with": ["weapon", "unarmed_strike"],
        },
    ]
    _, m = find(
        "character-origins.md",
        r"^_Luck\._ When you roll a (\d+) on the d20 of a D20 Test, you can reroll "
        r"the die, and you must use the new roll\.$",
    )
    luck = [
        {
            "family": "die_reroll",
            "context": "d20_test",
            "on_face": int(m.group(1)),
            "must_use_new_roll": True,
        }
    ]
    find(
        "playing-the-game.md",
        r"If you have Heroic Inspiration, you can expend it to reroll any die "
        r"immediately after rolling it, and you must use the new roll\.$",
    )
    hi: list[dict[str, Any]] = [
        {
            "family": "die_reroll",
            "context": None,
            "on_face": None,
            "must_use_new_roll": True,
        },
        {
            "family": "resource_expenditure",
            "resource": "heroic_inspiration",
            "expended": True,
        },
    ]
    find(
        "playing-the-game.md",
        r"^When you have Advantage or Disadvantage and something in the game lets "
        r"you reroll or replace the d20, you can reroll or replace only one die, not "
        r"both\. You choose which one\.$",
    )
    rr = [
        {
            "family": "advantage_die_alteration_limit",
            "at_most_dice": 1,
            "roller_chooses": True,
        }
    ]
    _, m = find(
        "rules-glossary.md",
        r"this is an Unarmed Strike—a (\w+) attack that involves you using your "
        r"body to damage, grapple, or shove a target within (\d+) feet of you\.$",
    )
    u_def = [
        {
            "family": "attack_reach",
            "range_class": m.group(1),
            "reach_feet": int(m.group(2)),
        }
    ]
    n, _ = find(
        "rules-glossary.md",
        r"^Whenever you use your Unarmed Strike, choose one of the following "
        r"options for its effect\.$",
    )
    gl = lines_of("rules-glossary.md")
    # The option paragraphs follow the choice, up to the next heading.
    options = []
    for line in gl[n:]:
        if line.startswith("#"):
            break
        if hit := re.match(r"^_(\w+)\._ ", line):
            options.append(hit.group(1).lower() + "_option")
    u_choice = [{"family": "effect_option_choice", "options": options}]
    _, m = find(
        "rules-glossary.md",
        r"^_Damage\._ You make an attack roll against the target\. Your bonus to the "
        r"roll equals your (\w+) modifier plus your Proficiency Bonus\. On a hit, the "
        r"target takes (\w+) damage equal to (\d+) plus your (\w+) modifier\.$",
    )
    u_damage = [
        {
            "family": "formula_attack",
            "attack_ability": m.group(1).lower(),
            "adds_proficiency_bonus": True,
            "damage_type": m.group(2).lower(),
            "damage_base": int(m.group(3)),
            "damage_ability": m.group(4).lower(),
        }
    ]
    n, m = find(
        "classes.md",
        r"^You can breathe underwater, and you gain a (\w+) Speed equal to your "
        r"Speed\.$",
    )
    assert lines_of("classes.md")[n - 5] == "#### Gift of the Depths"
    gift = [
        {
            "family": "speed_grant",
            "mode": m.group(1).lower(),
            "feet": None,
            "equal_to_speed": True,
            "chosen": None,
        }
    ]
    return {
        RET: ret,
        LUCK: luck,
        HI: hi,
        RR: rr,
        U_DEF: u_def,
        U_CHOICE: u_choice,
        U_DAMAGE: u_damage,
        GIFT: gift,
    }


def load() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    oracle = json.loads(ORACLE.read_text(encoding="utf-8"))
    return (
        oracle,
        json.loads(C22.read_text(encoding="utf-8")),
        json.loads(C19.read_text(encoding="utf-8")),
        json.loads((HERE / "c23.json").read_text(encoding="utf-8")),
    )


def checks(
    c: dict[str, Any], oracle: dict[str, Any], c22: dict[str, Any], c19: dict[str, Any]
) -> dict[str, bool]:
    out: dict[str, bool] = {}

    def ok(name: str, value: bool) -> None:
        out[f"V{len(out) + 1:02d} {name}"] = bool(value)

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
        typed.setdefault(f"{f['record_key']}/{f['component_key']}", []).append(
            f["fact"]
        )
    want = expected_facts()

    # Pins and base.
    ok(
        "pins_match_the_files",
        c["pins"].get(str(ORACLE.relative_to(REPO).as_posix())) == sha(ORACLE)
        and all(sha(REPO / p) == d for p, d in c["pins"].items() if (REPO / p).exists())
        and len(c["pins"]) == 6,
    )
    ok(
        "base_is_recorded_c22_at_schema_34",
        c["anchored_successor_sha256"] == sha(ORACLE)
        and not c["dry_run_base"]
        and c["baseline"]
        == {
            "successor": "C22",
            "oracle": ORACLE.name,
            "release_version": oracle["release_binding"]["release_version"],
            "schema": "5d-representation-schema-34",
        }
        and oracle["representation_schema"]["version"] == "5d-representation-schema-34",
    )
    ok(
        "every_c22_fact_is_in_the_base",
        all(
            f["fact"] in comps[f"{f['record_key']}/{f['component_key']}"]["facts"]
            for f in c22["facts"]
        ),
    )
    # The typed facts.
    ok("exactly_the_eight_components", set(typed) == set(want))
    ok(
        "each_component_holds_exactly_its_reread_facts",
        all(
            sorted(json.dumps(v, sort_keys=True) for v in typed.get(k, []))
            == sorted(json.dumps(v, sort_keys=True) for v in want[k])
            for k in want
        ),
    )
    srd = {
        name: lines_of(name)
        for name in (
            "classes.md",
            "character-origins.md",
            "playing-the-game.md",
            "rules-glossary.md",
        )
    }
    ok(
        "every_source_quote_is_its_line_and_holds_its_clause",
        all(
            f["source"]["file"] in srd
            and srd[f["source"]["file"]][f["source"]["line"] - 1]
            == f["source"]["quote"]
            and f["source"]["clause"] in f["source"]["quote"]
            for f in c["facts"]
        ),
    )
    ok(
        "sources_are_the_printed_lines",
        {
            (
                f["record_key"] + "/" + f["component_key"],
                f["source"]["file"],
                f["source"]["line"],
            )
            for f in c["facts"]
        }
        == {
            (RET, "classes.md", 365),
            (LUCK, "character-origins.md", 291),
            (HI, "playing-the-game.md", 419),
            (RR, "playing-the-game.md", 413),
            (U_DEF, "rules-glossary.md", 1493),
            (U_CHOICE, "rules-glossary.md", 1495),
            (U_DAMAGE, "rules-glossary.md", 1497),
            (GIFT, "classes.md", 9040),
        },
    )
    # Batches, from the recorded acceptance records of each target's bound spans.
    bound: dict[str, set[str]] = {}
    for b in rep["prose_bindings"]:
        k = f"{b['record_key']}/{b['component_key']}"
        if k in want or k in (GLOSSARY_HI, GIFT):
            bound.setdefault(k, set()).add(batch_of_span[b["span_id"]])
    ok(
        "batches_are_the_recorded_batches_of_the_bound_spans",
        all(len(bound[k]) == 1 for k in want)
        and c["batches"]
        == {
            b: sorted(k for k in want if bound[k] == {b})
            for b in sorted({next(iter(bound[k])) for k in want})
        },
    )
    # Base state of the targets.
    ok(
        "targets_are_unconditioned_and_optionless_in_the_base",
        all(
            (
                comps[k]["options"],
                comps[k]["applies_when"],
                comps[k]["fact_qualifiers"],
                comps[k]["irreducibility_reason_code"],
            )
            == ([], None, [], None)
            for k in want
        ),
    )
    ok(
        "handling_moves_are_the_seven_prose_bound_targets",
        sorted(
            (h["record_key"] + "/" + h["component_key"], h["from"], h["to"])
            for h in c["handling_moves"]
        )
        == sorted(
            (k, "prose_bound", "mixed")
            for k in want
            if comps[k]["handling"] == "prose_bound" and comps[k]["facts"] == []
        )
        and len(c["handling_moves"]) == 7,
    )
    ok(
        "retaliation_keeps_its_progression_entry_and_stays_mixed",
        comps[RET]["handling"] == "mixed"
        and [f["family"] for f in comps[RET]["facts"]] == ["progression_entry"]
        and comps[RET]["facts"][0]["level"] == 10
        and c["facts_added_to_mixed"]
        == [{"record_key": RET.split("/")[0], "component_key": "retaliation"}],
    )
    ok(
        "record_kinds_for_placement",
        kinds["classes.barbarian.path_of_the_berserker.retaliation"] == "class_feature"
        and kinds["character_origins.halfling"] == "species"
        and kinds["play.d20_tests"] == "general_rule"
        and kinds[UNARMED] == "glossary_rule"
        and kinds[GIFT.split("/")[0]] == "class_feature",
    )
    ok(
        "no_c23_family_or_member_in_the_base",
        not [
            f
            for f in every
            if f["family"] in set(c["schema_delta"]["new_families"])
            or (
                f["family"] == "resource_expenditure"
                and f["resource"] == "heroic_inspiration"
            )
        ],
    )
    # Reuse is the accepted shape.
    oa = comps["glossary.opportunity_attacks/opportunity_attack"]["facts"]
    ok(
        "retaliation_reuses_the_opportunity_attack_facts_exactly",
        [
            f
            for f in typed.get(RET, [])
            if f["family"] in ("action_economy", "action_allowance")
        ]
        == sorted(
            [f for f in oa if f["family"] in ("action_economy", "action_allowance")],
            key=lambda f: f["family"] != "action_economy",
        ),
    )
    rage_with = [f["made_with"] for f in every if f["family"] == "attack_damage_bonus"]
    ret_attack = [
        f for f in typed.get(RET, []) if f["family"] == "damage_triggered_attack"
    ]
    ok(
        "made_with_and_range_class_are_accepted_vocabulary",
        rage_with == [["weapon", "unarmed_strike"]]
        and len(ret_attack) == 1
        and ret_attack[0]["made_with"] == rage_with[0]
        and ret_attack[0]["range_class"]
        in {f["range_class"] for f in every if f["family"] == "attack_roll_ability"},
    )
    ok(
        "d20_test_is_an_accepted_roll_context",
        any(json.dumps(f).find('"context": "d20_test"') >= 0 for f in every),
    )
    # Schema delta.
    ok(
        "schema_delta_is_35_with_six_families_and_one_member",
        c["schema_delta"]["to"] == "5d-representation-schema-35"
        and sorted(c["schema_delta"]["new_families"])
        == [
            "advantage_die_alteration_limit",
            "attack_reach",
            "damage_triggered_attack",
            "die_reroll",
            "effect_option_choice",
            "formula_attack",
        ]
        and c["schema_delta"]["new_vocabulary_members"]
        == {"ExpendableResource": ["heroic_inspiration"]}
        and c["schema_delta"]["new_vocabulary"] == {}
        and c["schema_delta"]["new_value_objects"] == []
        and {f["fact"]["family"] for f in c["facts"]}
        == set(c["schema_delta"]["new_families"])
        | set(c["schema_delta"]["reused_families"]),
    )
    # Cross references the readings rest on, re-read.
    pg = lines_of("playing-the-game.md")
    gl = lines_of("rules-glossary.md")
    ok(
        "cross_references_are_printed",
        "a Reaction takes place immediately after its trigger unless the Reaction's "
        "description says otherwise" in pg[696]
        and "If you have Temporary Hit Points and take damage, those points are lost "
        "first" in pg[1252]
        and "they make a Dexterity check" in pg[890]
        and "D20 Tests encompass the three main d20 rolls" in gl[572]
        and "a creature that you can see leaves your reach" in gl[1120]
        and "Whenever you use your Unarmed Strike, choose one of the following options"
        in gl[1494],
    )
    ok(
        "retaliation_prints_no_sight_requirement",
        "see" not in lines_of("classes.md")[364]
        and not [
            k
            for f in c["facts"]
            for k in f["fact"]
            if re.search(r"see|sight|hidden|conceal|aware", k)
        ],
    )
    # Glossary twin: untyped (not needed), its batch recovered but not excised.
    ok(
        "glossary_twin_untyped_in_rules_glossary_completion",
        comps[GLOSSARY_HI]["handling"] == "prose_bound"
        and comps[GLOSSARY_HI]["facts"] == []
        and bound[GLOSSARY_HI] == {"rules-glossary-completion"}
        and "rules-glossary-completion" not in c["batches"]
        and any(
            e.get("file") == "rules-glossary.md"
            and e.get("lines") == [867]
            and "now recovered" in e["why"]
            and "not needed" in e["why"]
            for e in c["not_in_this_candidate"]
        )
        and "If you (a player character) have Heroic Inspiration, you can expend it to "
        "reroll any die immediately after rolling it" in gl[866],
    )
    # Prose kept and superseded deferrals.
    added = c["left_prose_bound"][len(c22["left_prose_bound"]) :]
    ok(
        "left_prose_is_c22s_plus_exactly_four",
        c["left_prose_bound"][: len(c22["left_prose_bound"])] == c22["left_prose_bound"]
        and [(e["file"], e["lines"]) for e in added]
        == [
            ("playing-the-game.md", [419]),
            ("playing-the-game.md", [415]),
            ("rules-glossary.md", [1493]),
            ("classes.md", [9038, 9040, 9042]),
        ],
    )
    typed_lines = {(f["source"]["file"], f["source"]["line"]) for f in c["facts"]}
    inherited = {
        (e["file"], n) for e in c22["left_prose_bound"] for n in e.get("lines", [])
    }
    ok("no_inherited_left_prose_line_is_typed", not typed_lines & inherited)
    c19_deferral = [
        e
        for e in c19["not_in_this_candidate"]
        if e.get("file") == "playing-the-game.md"
        and {413, 419} <= set(e.get("lines", []))
    ]
    c22_gift = [
        e
        for e in c22["not_in_this_candidate"]
        if "Gift of the Depths" in e.get("what", "") and e.get("lines") == [9040]
    ]
    ok(
        "c19_and_c22_deferrals_are_superseded_by_name",
        len(c19_deferral) == 1
        and len(c22_gift) == 1
        and [(e.get("file"), e.get("lines")) for e in c.get("supersedes_deferrals", [])]
        == [("playing-the-game.md", [413, 419]), ("classes.md", [9040])],
    )
    # Sweep: every reroll or replacement line is typed or named.
    named = {
        (e["file"], n)
        for key in ("not_in_this_candidate", "left_prose_bound")
        for e in c[key]
        if "file" in e
        for n in e.get("lines", [])
    }
    swept = {
        (p.name, n)
        for p in sorted(SRC.glob("*.md"))
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
        if SWEEP.search(line) and not line.startswith("#")
    }
    ok(
        "every_reroll_or_replacement_line_is_typed_or_named",
        swept <= typed_lines | named,
    )
    # Readings and rulings.
    ok("readings_name_every_open_question", set(c["readings_to_check"]) >= READINGS)
    ok(
        "owner_decision_is_relayed_unquoted_and_in_no_fact",
        all(t in c["rulings"].get("retaliation_when_hidden", "") for t in OWNER_TERMS)
        and "Owner A Dec 14" not in json.dumps(c)
        and "default_for_15d" in c["rulings"]
        and not [f for f in c["facts"] if "hidden" in json.dumps(f["fact"])],
    )
    ok(
        "codex_determinations_are_never_attributed_to_the_owner",
        set(c.get("determinations", {})) == DETERMINATIONS | {"who"}
        and "NOT Owner decisions" in c["determinations"]["who"]
        and not set(c["rulings"]) & DETERMINATIONS
        and "Owner instruction" not in json.dumps(c["rulings"])
        and "Owner instruction" not in json.dumps(c["readings_to_check"])
        and "Owner"
        not in json.dumps({k: v for k, v in c["determinations"].items() if k != "who"}),
    )
    # The Unarmed Strike: every span in actions-pilot, now recovered; the three
    # asked-for components typed, Grapple as accepted, Shove prose.
    us_spans = {
        b["span_id"] for b in rep["prose_bindings"] if b["record_key"] == UNARMED
    }
    us_batches = {batch_of_span[s] for s in us_spans}
    anchors = {a["batch_id"]: a for a in oracle["acceptance"]["schema_anchors"]}
    us_typed = {f["component_key"] for f in c["facts"] if f["record_key"] == UNARMED}
    ok(
        "unarmed_strike_is_typed_from_its_recovered_batch",
        us_batches == {"actions-pilot"}
        and us_typed == {"definition", "effect_choice", "damage_option"}
        and comps[f"{UNARMED}/grapple_option"]["facts"]
        == [
            {"condition": "grappled", "effect": "applies", "family": "condition_effect"}
        ]
        and comps[f"{UNARMED}/shove_option"]["handling"] == "prose_bound"
        and set(want[U_CHOICE][0]["options"])
        <= {k.split("/")[1] for k in comps if k.startswith(UNARMED + "/")}
        and "missing_authority" not in c,
    )
    climber = [
        f
        for f in comps["classes.rogue.thief.second_story_work/climber"]["facts"]
        if f["family"] == "speed_grant"
    ]
    ok(
        "gift_of_the_depths_is_climbers_accepted_shape",
        len(climber) == 1
        and {**climber[0], "mode": "swim"} == want[GIFT][0]
        and bound[GIFT] == {"class-option-catalogues"},
    )
    # Every accepted proposal a native preview excises against is on disk: the
    # three native renders, and the two recovered batches C23 types.
    recovered = {e["batch"]: e for e in c.get("recovered_authority", [])}
    present = True
    for batch, (rendered, report) in PROPOSALS.items():
        r = json.loads((REPO / report).read_text(encoding="utf-8"))["batches"][batch]
        present &= (
            (REPO / rendered).exists()
            and sha(REPO / rendered) == r["rendered_proposal_sha256"]
            and r["proposal_identity"] == anchors[batch]["proposal_identity"]
        )
    for batch, (rendered, digest) in RECOVERED.items():
        e = recovered.get(batch, {})
        present &= (
            (REPO / rendered).exists()
            and sha(REPO / rendered) == digest == e.get("rendered_sha256")
            and e.get("rendered_file") == rendered
            and e.get("anchored_proposal_identity")
            == anchors[batch]["proposal_identity"]
            and e.get("schema") == anchors[batch]["schema_version"]
            and e.get("typed_here") == (batch in c["batches"])
        )
    ok(
        "accepted_proposals_of_the_five_batches_are_on_disk_and_anchored",
        present
        and set(recovered) == set(RECOVERED)
        and set(c["batches"])
        == set(PROPOSALS) | {"actions-pilot", "class-option-catalogues"},
    )
    return out


def mutations() -> dict[str, Callable[[dict[str, Any]], None]]:
    def fact(c: dict[str, Any], key: str, family: str) -> dict[str, Any]:
        (f,) = [
            f["fact"]
            for f in c["facts"]
            if f"{f['record_key']}/{f['component_key']}" == key
            and f["fact"]["family"] == family
        ]
        out: dict[str, Any] = f
        return out

    def drop(key: str, family: str) -> Callable[[dict[str, Any]], None]:
        def go(c: dict[str, Any]) -> None:
            c["facts"] = [
                f
                for f in c["facts"]
                if not (
                    f"{f['record_key']}/{f['component_key']}" == key
                    and f["fact"]["family"] == family
                )
            ]

        return go

    def set_(
        key: str, family: str, field: str, value: Any
    ) -> Callable[[dict[str, Any]], None]:
        def go(c: dict[str, Any]) -> None:
            fact(c, key, family)[field] = value

        return go

    def move_rerolls(c: dict[str, Any]) -> None:
        for f in c["facts"]:
            if f["component_key"] == "rerolls":
                f["record_key"], f["component_key"] = "glossary.advantage", "advantage"

    def wrong_line(c: dict[str, Any]) -> None:
        c["facts"][3]["source"]["line"] = 290

    def edited_quote(c: dict[str, Any]) -> None:
        c["facts"][0]["source"]["quote"] = c["facts"][0]["source"]["quote"].replace(
            "5", "10"
        )

    def owner_edited(c: dict[str, Any]) -> None:
        c["rulings"]["retaliation_when_hidden"] = c["rulings"][
            "retaliation_when_hidden"
        ].replace("extraordinary continuing concealment", "any concealment")

    def owner_quoted(c: dict[str, Any]) -> None:
        c["rulings"][
            "retaliation_when_hidden"
        ] += " 'Owner A Dec 14: offer Retaliation even when hidden.'"

    def sight_field(c: dict[str, Any]) -> None:
        fact(c, RET, "damage_triggered_attack")["source_must_be_seen"] = True

    def drop_move(c: dict[str, Any]) -> None:
        c["handling_moves"] = c["handling_moves"][1:]

    def type_example(c: dict[str, Any]) -> None:
        c["left_prose_bound"] = c["left_prose_bound"][:-1]

    def drop_supersede(c: dict[str, Any]) -> None:
        c["supersedes_deferrals"] = []

    def swap_batch(c: dict[str, Any]) -> None:
        c["batches"]["classes"], c["batches"]["character-origins-feats"] = (
            c["batches"]["character-origins-feats"],
            c["batches"]["classes"],
        )

    def drop_deferral(c: dict[str, Any]) -> None:
        c["not_in_this_candidate"] = [
            e for e in c["not_in_this_candidate"] if e.get("lines") != [7050]
        ]

    def drop_replacement_deferral(c: dict[str, Any]) -> None:
        c["not_in_this_candidate"] = [
            e for e in c["not_in_this_candidate"] if e.get("lines") != [7020]
        ]

    def determination_as_owner(c: dict[str, Any]) -> None:
        c["rulings"]["luck_on_either_die"] = "Owner instruction, 14 Dec 2026: " + c[
            "determinations"
        ].pop("luck_on_either_die")

    def determination_label_dropped(c: dict[str, Any]) -> None:
        c["determinations"]["who"] = "Owner decisions, relayed 14 Dec 2026"

    def shove_typed(c: dict[str, Any]) -> None:
        extra = copy.deepcopy(c["facts"][0])
        extra.update(record_key=UNARMED, component_key="shove_option")
        c["facts"].append(extra)

    def options_reordered(c: dict[str, Any]) -> None:
        f = fact(c, U_CHOICE, "effect_option_choice")
        f["options"] = list(reversed(f["options"]))

    def recovered_anchor_edited(c: dict[str, Any]) -> None:
        c["recovered_authority"][0]["anchored_proposal_identity"] = "0" * 64

    def glossary_twin_batch(c: dict[str, Any]) -> None:
        c["batches"]["rules-glossary-completion"] = [GLOSSARY_HI]

    def drop_reading(c: dict[str, Any]) -> None:
        del c["readings_to_check"]["retaliation_damage_from_a_creature_is_open"]

    def oa_cost_bonus(c: dict[str, Any]) -> None:
        fact(c, RET, "action_economy")["cost"] = "bonus_action"

    return {
        "retaliation_within_10_feet": set_(
            RET, "damage_triggered_attack", "from_creature_within_ft", 10
        ),
        "retaliation_ranged": set_(
            RET, "damage_triggered_attack", "range_class", "ranged"
        ),
        "retaliation_weapon_only": set_(
            RET, "damage_triggered_attack", "made_with", ["weapon"]
        ),
        "retaliation_costs_a_bonus_action": oa_cost_bonus,
        "retaliation_two_attacks": set_(RET, "action_allowance", "count", 2),
        "retaliation_allowance_dropped": drop(RET, "action_allowance"),
        "retaliation_sight_field": sight_field,
        "luck_on_20": set_(LUCK, "die_reroll", "on_face", 20),
        "luck_new_roll_optional": set_(LUCK, "die_reroll", "must_use_new_roll", False),
        "luck_attacks_only": set_(LUCK, "die_reroll", "context", "attack_roll"),
        "inspiration_d20_only": set_(HI, "die_reroll", "context", "d20_test"),
        "inspiration_free": drop(HI, "resource_expenditure"),
        "inspiration_not_expended": set_(HI, "resource_expenditure", "expended", False),
        "limit_two_dice": set_(RR, "advantage_die_alteration_limit", "at_most_dice", 2),
        "limit_gm_chooses": set_(
            RR, "advantage_die_alteration_limit", "roller_chooses", False
        ),
        "limit_on_the_glossary": move_rerolls,
        "wrong_source_line": wrong_line,
        "edited_quote": edited_quote,
        "owner_ruling_edited": owner_edited,
        "handling_move_dropped": drop_move,
        "example_left_prose_dropped": type_example,
        "superseded_deferral_unnamed": drop_supersede,
        "batches_swapped": swap_batch,
        "stroke_of_luck_unnamed": drop_deferral,
        "reliable_talent_replacement_unnamed": drop_replacement_deferral,
        "owner_decision_quoted_as_the_owner_s_words": owner_quoted,
        "codex_determination_attributed_to_the_owner": determination_as_owner,
        "determinations_relabelled_as_owner_decisions": determination_label_dropped,
        "unarmed_shove_typed_unasked": shove_typed,
        "unarmed_reach_10": set_(U_DEF, "attack_reach", "reach_feet", 10),
        "unarmed_options_reordered": options_reordered,
        "unarmed_shove_option_dropped": set_(
            U_CHOICE,
            "effect_option_choice",
            "options",
            ["damage_option", "grapple_option"],
        ),
        "unarmed_no_proficiency": set_(
            U_DAMAGE, "formula_attack", "adds_proficiency_bonus", False
        ),
        "unarmed_damage_base_0": set_(U_DAMAGE, "formula_attack", "damage_base", 0),
        "unarmed_dexterity": set_(
            U_DAMAGE, "formula_attack", "attack_ability", "dexterity"
        ),
        "unarmed_piercing": set_(U_DAMAGE, "formula_attack", "damage_type", "piercing"),
        "gift_climb": set_(GIFT, "speed_grant", "mode", "climb"),
        "gift_fixed_30": set_(GIFT, "speed_grant", "feet", 30),
        "recovered_anchor_edited": recovered_anchor_edited,
        "glossary_twin_batch_added": glossary_twin_batch,
        "open_reading_dropped": drop_reading,
    }


def main() -> None:
    oracle, c22, c19, c = load()
    results = checks(c, oracle, c22, c19)
    refused: dict[str, list[str]] = {}
    for name, edit in mutations().items():
        bad = copy.deepcopy(c)
        edit(bad)
        refused[name] = [k for k, v in checks(bad, oracle, c22, c19).items() if not v]
    report = {
        "candidate_sha256": sha(HERE / "c23.json"),
        "derive_sha256": sha(HERE / "derive_c23.py"),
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
