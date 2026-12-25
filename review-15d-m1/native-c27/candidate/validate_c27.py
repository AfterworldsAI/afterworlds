"""CRD Issue 15d -- independently validate raw candidate C27.

REVIEW MATERIAL ONLY. Standard library only; reads no project code and shares
no code with ``derive_c27.py``. Run from the checkout's root:

    python review-15d-m1/native-c27/candidate/validate_c27.py

It re-reads every typed value from the SRD by its own route (whole-file
searches for the printed entries, each checked under its stat block and
section heading), takes each target's batch from the recorded oracle's own
acceptance records, checks the references against recorded C26 (the Sphinx of
Wonder's accepted 2/Day, the targets' handling, the creature records) and
checks that seeded mutations of ``c27.json`` are each refused by a named
check. Writes ``validation.json``.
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
    "src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c26.json"
)
C26 = REPO / "review-15d-m1/native-c26/candidate/c26.json"
#: The monsters batch's accepted render and the packet report naming its SHA.
PROPOSAL = "review-15d-m1/native-c26/preview/monsters-C26-PROPOSAL.json"
REPORT = "review-15d-m1/native-c26/reports/c26-preview.json"
MONSTERS = "monsters-A-Z.md"
#: Stat block heading -> record key, for the seven pure Parry entries.
PARRY = {
    "### Bandit Captain": "monsters.bandits.bandit_captain",
    "### Erinyes": "monsters.erinyes.erinyes",
    "### Gladiator": "monsters.gladiator.gladiator",
    "### Knight": "monsters.knight.knight",
    "### Marilith": "monsters.marilith.marilith",
    "### Noble": "monsters.noble.noble",
    "### Veteran Warrior": "monsters.warriors.veteran_warrior",
}
SPHINX = "monsters.sphinxes.sphinx_of_wonder/reactions"
REACTIVE = "monsters.marilith.marilith/traits"
READINGS = {
    "burst_any_creature_no_sight",
    "burst_decided_with_the_d20_showing",
    "burst_initiative_and_contests",
    "burst_uses_are_the_accepted_2_per_day",
    "parry_any_melee_attack_roll",
    "parry_decided_after_hit_before_damage",
    "parry_holder_is_the_target",
    "parry_holding_a_weapon_attested",
    "parry_natural_20_still_hits",
    "reactive_replaces_one_per_round_in_combat",
}
#: Lines C27 accounts for without typing, and words each holds.
NAMED = {
    ("rules-glossary.md", 1197): "can't take another one until the start of your",
    ("playing-the-game.md", 697): "immediately after its trigger",
    (MONSTERS, 9765): "**_Reactive Heads._**",
}
WORDS = {"one": 1}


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


def heading_above(name: str, n: int, level: int) -> str:
    """The nearest heading of at most *level* above line *n* of *name*."""
    for line in reversed(lines_of(name)[: n - 1]):
        if line.startswith("#") and len(line) - len(line.lstrip("#")) <= level:
            return line
    return ""


def expected() -> tuple[dict[str, list[dict[str, Any]]], dict[str, list[int]]]:
    """Each typed fact, re-read from its printed entry, and its lines."""
    want: dict[str, list[dict[str, Any]]] = {}
    line: dict[str, list[int]] = {}
    hits = find_all(
        MONSTERS,
        r"^\*\*_(Parry)\._\*\* _Trigger:_ The (\w+) is hit by a (melee) attack roll "
        r"while (holding a weapon)\. _Response:_ The \2 adds (\d+) to its AC against "
        r"that attack, possibly causing it to miss\.$",
    )
    # Every Parry entry in the file is pure; no other Parry exists.
    assert len(hits) == len(find_all(MONSTERS, r"Parry")) == 7, hits
    for n, m in hits:
        assert heading_above(MONSTERS, n, 4) == "#### Reactions", n
        key = PARRY[heading_above(MONSTERS, n, 3)] + "/reactions"
        assert key not in want, key
        want[key] = [
            {
                "family": "creature_hit_armor_class_reaction",
                "entry": m[1],
                "section": "reaction",
                "range_class": m[3],
                "requires_holding_weapon": m[4] == "holding a weapon",
                "armor_class_bonus": int(m[5]),
            }
        ]
        line[key] = [n, n]
    n, m = find(
        MONSTERS,
        r"^\*\*_(Burst of Ingenuity) \((2)/Day\)\._\*\* _Trigger:_ The sphinx or "
        r"another creature within (\d+) feet makes an (ability check) or a "
        r"(saving throw)\. _Response:_ The sphinx adds (\d+) to the roll\.$",
    )
    assert heading_above(MONSTERS, n, 4) == "#### Reactions"
    assert heading_above(MONSTERS, n, 3) == "### Sphinx of Wonder"
    want[SPHINX] = [
        {
            "family": "creature_roll_bonus_reaction",
            "entry": m[1],
            "section": "reaction",
            "rolls": [m[4].replace(" ", "_"), m[5].replace(" ", "_")],
            "also_others_within_ft": int(m[3]),
            "bonus": int(m[6]),
        }
    ]
    line[SPHINX] = [n, n]
    n, m = find(
        MONSTERS,
        r"^\*\*_(Reactive)\._\*\* The marilith can take (one) Reaction on every turn "
        r"of combat\.$",
    )
    assert heading_above(MONSTERS, n, 4) == "#### Traits"
    assert heading_above(MONSTERS, n, 3) == "### Marilith"
    want[REACTIVE] = [
        {
            "family": "creature_reaction_allowance",
            "entry": m[1],
            "section": "trait",
            "reactions_per_turn": WORDS[m[2]],
        }
    ]
    line[REACTIVE] = [n]
    return want, line


def load() -> dict[str, Any]:
    return {
        "oracle": json.loads(ORACLE.read_text(encoding="utf-8")),
        "c26": json.loads(C26.read_text(encoding="utf-8")),
        "srd": {
            n: lines_of(n)
            for n in (
                MONSTERS,
                "monsters.md",
                "rules-glossary.md",
                "playing-the-game.md",
            )
        },
        "expected": expected(),
        "report": json.loads((REPO / REPORT).read_text(encoding="utf-8"))["batches"][
            "monsters"
        ],
        "rendered": sha(REPO / PROPOSAL) if (REPO / PROPOSAL).exists() else None,
    }


def key_of(f: dict[str, Any]) -> str:
    return f"{f['record_key']}/{f['component_key']}"


def checks(c: dict[str, Any], prior: dict[str, Any]) -> dict[str, bool]:
    out: dict[str, bool] = {}

    def ok(name: str, value: bool) -> None:
        out[f"V{len(out) + 1:02d} {name}"] = bool(value)

    oracle, c26, srd = prior["oracle"], prior["c26"], prior["srd"]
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
        and c["pins"].get(C26.relative_to(REPO).as_posix()) == sha(C26)
        and all(sha(REPO / p) == d for p, d in c["pins"].items())
        and len(c["pins"]) == 3,
    )
    ok(
        "base_is_recorded_c26_at_schema_38",
        c["anchored_successor_sha256"] == sha(ORACLE)
        and not c["dry_run_base"]
        and c["baseline"]
        == {
            "successor": "C26",
            "oracle": ORACLE.name,
            "release_version": oracle["release_binding"]["release_version"],
            "schema": "5d-representation-schema-38",
        }
        and oracle["representation_schema"]["version"] == "5d-representation-schema-38",
    )
    ok(
        "every_c26_fact_is_in_the_base",
        all(f["fact"] in comps[key_of(f)]["facts"] for f in c26["facts"]),
    )
    ok("exactly_the_nine_components", set(typed) == set(want) and len(want) == 9)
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
        "trigger_and_response_each_cited_once",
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
        all(bound.get(k) == {"monsters"} for k in want)
        and c["batches"] == {"monsters": sorted(want)},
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
        "handling_moves_are_the_seven_prose_bound_parry_targets",
        sorted((key_of(h), h["from"], h["to"]) for h in c["handling_moves"])
        == sorted(
            (k, "prose_bound", "mixed")
            for k in want
            if comps[k]["handling"] == "prose_bound" and comps[k]["facts"] == []
        )
        == sorted((p + "/reactions", "prose_bound", "mixed") for p in PARRY.values()),
    )
    mixed = sorted(k for k in want if comps[k]["handling"] == "mixed")
    ok(
        "mixed_targets_are_the_sphinx_reactions_and_marilith_traits",
        mixed == sorted([SPHINX, REACTIVE])
        and sorted(key_of(e) for e in c["facts_added_to_mixed"]) == mixed,
    )
    ok(
        "every_target_is_a_creature",
        all(kinds[k.split("/")[0]] == "creature" for k in want),
    )
    new = set(c["schema_delta"]["new_families"])
    ok("no_c27_family_in_the_base", not [f for f in every if f["family"] in new])
    usage = [f for f in comps[SPHINX]["facts"] if f["family"] == "creature_entry_usage"]
    ok(
        "burst_uses_stay_the_accepted_2_per_day_and_are_not_restated",
        [(u["entry"], u["section"], u["kind"], u["uses"]) for u in usage]
        == [("Burst of Ingenuity", "reaction", "per_day", 2)]
        and [f["entry"] for f in typed.get(SPHINX, [])] == ["Burst of Ingenuity"]
        and not any(
            "uses" in f or f["family"] == "creature_entry_usage"
            for fs in typed.values()
            for f in fs
        ),
    )
    ok(
        "reactive_sits_beside_the_marilith_traits_accepted_facts",
        [f["family"] for f in comps[REACTIVE]["facts"]] == ["creature_roll_modifier"]
        and not any(
            f["family"] == "creature_entry_usage" for f in typed.get(REACTIVE, [])
        ),
    )
    ok(
        "schema_delta_is_39_with_three_families_and_no_vocabulary",
        c["schema_delta"]["to"] == "5d-representation-schema-39"
        and new
        == {
            "creature_hit_armor_class_reaction",
            "creature_roll_bonus_reaction",
            "creature_reaction_allowance",
        }
        and c["schema_delta"]["new_vocabulary_members"] == {}
        and c["schema_delta"]["new_vocabulary"] == {}
        and c["schema_delta"]["new_value_objects"] == []
        and c["schema_delta"]["reused_families"] == []
        and c["schema_delta"]["reused_vocabulary"]
        == ["EntrySection", "RangeClass", "RollContext"]
        and {f["fact"]["family"] for f in c["facts"]} == new,
    )
    added = c["left_prose_bound"][len(c26["left_prose_bound"]) :]
    ok(
        "left_prose_is_c26s_plus_exactly_two",
        c["left_prose_bound"][: len(c26["left_prose_bound"])] == c26["left_prose_bound"]
        and [(e["file"], e["lines"]) for e in added]
        == [
            (MONSTERS, sorted(line[p + "/reactions"][0] for p in PARRY.values())),
            (MONSTERS, [line[SPHINX][0]]),
        ],
    )
    inherited = {
        (e["file"], n) for e in c26["left_prose_bound"] for n in e.get("lines", [])
    }
    typed_lines = {(s["file"], s["line"]) for _, s in sources}
    ok("no_inherited_left_prose_line_is_typed", not typed_lines & inherited)
    deferred = {
        (e.get("file"), n)
        for e in c26["not_in_this_candidate"]
        for n in e.get("lines", [])
    }
    ok(
        "no_c26_deferral_is_typed_or_superseded",
        not typed_lines & deferred and c.get("supersedes_deferrals") == [],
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
        and "every other printed creature reaction"
        in json.dumps(c["not_in_this_candidate"]).lower(),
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
        "accepted_proposal_of_monsters_is_on_disk_and_anchored",
        [
            (a["batch"], a["path"], a["rendered_sha256"], a["identity"])
            for a in c["accepted_proposals"]
        ]
        == [
            (
                "monsters",
                PROPOSAL,
                prior["report"]["rendered_proposal_sha256"],
                prior["report"]["proposal_identity"],
            )
        ]
        and prior["rendered"] == prior["report"]["rendered_proposal_sha256"]
        and prior["report"]["proposal_identity"]
        == anchors["monsters"]["proposal_identity"],
    )
    return out


def mutations() -> dict[str, Callable[[dict[str, Any]], None]]:
    BANDIT = "monsters.bandits.bandit_captain/reactions"
    MARILITH = "monsters.marilith.marilith/reactions"
    HAC = "creature_hit_armor_class_reaction"
    RBR = "creature_roll_bonus_reaction"
    RA = "creature_reaction_allowance"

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
        fact(c, BANDIT, HAC)["source"]["line"] -= 2

    def edited_quote(c: dict[str, Any]) -> None:
        s = fact(c, SPHINX, RBR)["source"]
        s["quote"] = s["quote"].replace("30 feet", "60 feet")

    def markup_in_clause(c: dict[str, Any]) -> None:
        s = fact(c, BANDIT, HAC)["source"]
        s["clause"] = s["quote"][: s["quote"].index(" _Response:_")]

    def parry_on_the_traits(c: dict[str, Any]) -> None:
        fact(c, MARILITH, HAC).update(component_key="traits")

    def usage_retyped(c: dict[str, Any]) -> None:
        extra = copy.deepcopy(fact(c, SPHINX, RBR))
        extra["fact"] = {
            "family": "creature_entry_usage",
            "entry": "Burst of Ingenuity",
        }
        c["facts"].append(extra)

    def parry_for_the_hydra(c: dict[str, Any]) -> None:
        extra = copy.deepcopy(fact(c, BANDIT, HAC))
        extra.update(record_key="monsters.hydra.hydra")
        c["facts"].append(extra)

    def other_render(c: dict[str, Any]) -> None:
        c["accepted_proposals"][0]["rendered_sha256"] = "0" * 64

    return {
        "bandit_parry_plus_3": set_(BANDIT, HAC, "armor_class_bonus", 3),
        "marilith_parry_plus_2": set_(MARILITH, HAC, "armor_class_bonus", 2),
        "parry_ranged": set_(BANDIT, HAC, "range_class", "ranged"),
        "parry_without_a_weapon": set_(BANDIT, HAC, "requires_holding_weapon", False),
        "parry_in_the_traits_section": set_(BANDIT, HAC, "section", "trait"),
        "parry_with_a_timing": set_(BANDIT, HAC, "timing", "after_hit"),
        "parry_renamed": set_(BANDIT, HAC, "entry", "Riposte"),
        "parry_dropped": drop("monsters.noble.noble/reactions", HAC),
        "parry_on_the_traits": parry_on_the_traits,
        "parry_response_uncited": uncite(BANDIT, HAC),
        "parry_for_the_hydra": parry_for_the_hydra,
        "burst_plus_3": set_(SPHINX, RBR, "bonus", 3),
        "burst_60_feet": set_(SPHINX, RBR, "also_others_within_ft", 60),
        "burst_self_only": set_(SPHINX, RBR, "also_others_within_ft", None),
        "burst_saves_only": set_(SPHINX, RBR, "rolls", ["saving_throw"]),
        "burst_attack_rolls_too": set_(
            SPHINX, RBR, "rolls", ["ability_check", "attack_roll", "saving_throw"]
        ),
        "burst_with_uses": set_(SPHINX, RBR, "uses", 2),
        "burst_with_sight": set_(SPHINX, RBR, "requires_sight", True),
        "burst_response_uncited": uncite(SPHINX, RBR),
        "burst_usage_retyped": usage_retyped,
        "reactive_two_per_turn": set_(REACTIVE, RA, "reactions_per_turn", 2),
        "reactive_in_reactions": set_(REACTIVE, RA, "section", "reaction"),
        "reactive_dropped": drop(REACTIVE, RA),
        "wrong_source_line": wrong_line,
        "edited_quote": edited_quote,
        "markup_in_clause": markup_in_clause,
        "handling_move_dropped": lambda c: c.update(
            handling_moves=c["handling_moves"][1:]
        ),
        "facts_added_to_mixed_dropped": lambda c: c.update(
            facts_added_to_mixed=c["facts_added_to_mixed"][1:]
        ),
        "reason_kept_claimed": lambda c: c.update(
            reasons_kept=[{"record_key": "x", "irreducibility_reason_code": "x"}]
        ),
        "left_prose_dropped": lambda c: c.update(
            left_prose_bound=c["left_prose_bound"][:-1]
        ),
        "deferral_superseded": lambda c: c.update(
            supersedes_deferrals=[{"file": MONSTERS, "lines": [17246]}]
        ),
        "batch_renamed": lambda c: c.update(
            batches={"classes": c["batches"]["monsters"]}
        ),
        "reaction_rule_unnamed": drop_named("rules-glossary.md", [1197]),
        "reaction_timing_unnamed": drop_named("playing-the-game.md", [697]),
        "hydra_unnamed": drop_named(MONSTERS, [9765]),
        "open_reading_dropped": lambda c: c["readings_to_check"].pop(
            "parry_natural_20_still_hits"
        ),
        "owner_ruling_claimed": lambda c: c["rulings"].update(
            parry="Owner decision: Parry applies to ranged attacks"
        ),
        "vocabulary_member_added": lambda c: c["schema_delta"].update(
            new_vocabulary_members={"EntrySection": ["reaction_trigger"]}
        ),
        "schema_38": lambda c: c["schema_delta"].update(
            to="5d-representation-schema-38"
        ),
        "dry_run_base": lambda c: c.update(dry_run_base=True),
        "render_not_the_accepted_one": other_render,
        "pin_dropped": lambda c: c["pins"].pop(C26.relative_to(REPO).as_posix()),
    }


def main() -> None:
    prior = load()
    c = json.loads((HERE / "c27.json").read_text(encoding="utf-8"))
    results = checks(c, prior)
    refused: dict[str, list[str]] = {}
    for name, edit in mutations().items():
        bad = copy.deepcopy(c)
        edit(bad)
        refused[name] = [k for k, v in checks(bad, prior).items() if not v]
    report = {
        "candidate_sha256": sha(HERE / "c27.json"),
        "derive_sha256": sha(HERE / "derive_c27.py"),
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
