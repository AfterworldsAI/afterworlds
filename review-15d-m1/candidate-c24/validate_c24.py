"""CRD Issue 15d -- independently validate raw candidate C24.

REVIEW MATERIAL ONLY. Standard library only; reads no project code and shares
no code with ``derive_c24.py``. Run from the checkout's root:

    python review-15d-m1/candidate-c24/validate_c24.py

It re-reads every typed value from the SRD by its own route (whole-file
searches for the printed sentences, not section walks), takes each target's
batch from the recorded oracle's own acceptance records, compares Remarkable
Athlete's Initiative fact with Feral Instinct's accepted one, checks each
level multiple names its own class, and checks that seeded mutations of
``c24.json`` are each refused by a named check. Writes ``validation.json``.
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
    "src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c23.json"
)
C23 = REPO / "review-15d-m1/candidate-c23/c23.json"
C20 = REPO / "review-15d-m1/candidate-c20/c20.json"
C19 = REPO / "review-15d-m1/candidate-c19/c19.json"
C23_REPORT = "review-15d-m1/native-c23/reports/c23-preview.json"
C16_REPORT = "review-15d-m1/native-c16/reports/c16-preview.json"
#: Each batch's accepted render and the packet report naming its SHA. The
#: magic-items render (C16, its last change) lives outside this tree.
PROPOSALS = {
    "classes": (
        "review-15d-m1/native-c23/preview/classes-C23-PROPOSAL.json",
        C23_REPORT,
    ),
    "character-origins-feats": (
        "review-15d-m1/native-c23/preview/character-origins-feats-C23-PROPOSAL.json",
        C23_REPORT,
    ),
    "magic-items": (
        "D:/AI/Claude/15d-creature-xp-preview/afterworlds/review-15d-m1/native-c16/"
        "preview/magic-items-C16-PROPOSAL.json",
        C16_REPORT,
    ),
}
ATH = "classes.fighter.champion.remarkable_athlete/remarkable_athlete"
HW = "classes.fighter.champion.heroic_warrior/heroic_warrior"
RALLY = "classes.fighter.champion.survivor/heroic_rally"
THAUM = "classes.cleric.divine_order/thaumaturge"
MAGI = "classes.druid.primal_order/magician"
FALL = "classes.monk.slow_fall/slow_fall"
DOB = "classes.warlock.fiend_patron.dark_ones_blessing/dark_ones_blessing"
ORC = "character_origins.orc/relentless_endurance"
RING = "magic_items.ring_of_feather_falling/ring_of_feather_falling"
FILE_OF = {ORC: "character-origins.md", RING: "magic-items.md"}
FERAL = "classes.barbarian.feral_instinct/feral_instinct"
READINGS = {
    "remarkable_athlete_reuses_feral_instinct",
    "heroic_warrior_when_lacking_is_the_family",
    "heroic_rally_one_hit_point",
    "order_bonus_minimum",
    "slow_fall_reduction_order",
    "dark_ones_blessing_enemy",
    "relentless_endurance_once",
    "slowed_descent_no_damage",
    "kill_temporary_hit_points_name",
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


def expected() -> tuple[dict[str, list[dict[str, Any]]], dict[str, int]]:
    """Each typed fact, re-read from its printed sentence, and its line."""
    want: dict[str, list[dict[str, Any]]] = {}
    line: dict[str, int] = {}
    n, m = find(
        "classes.md",
        r"you have Advantage on (Initiative) rolls and (Strength) \((Athletics)\) "
        r"checks\.$",
    )
    assert under("classes.md", n, "#### Level 3: Remarkable Athlete")
    want[ATH] = [
        {
            "family": "advantage",
            "roll": {"ability": None, "actor": "subject", "context": "initiative"},
            "state": "advantage",
        },
        {
            "family": "advantage",
            "roll": {
                "ability": m.group(2).lower(),
                "actor": "subject",
                "context": "ability_check",
                "skill": m.group(3).lower(),
            },
            "state": "advantage",
        },
    ]
    line[ATH] = n
    n, m = find(
        "classes.md",
        r"^The thrill of battle drives you toward victory\. (During combat), you can "
        r"give yourself Heroic Inspiration whenever you start your turn without it\.$",
    )
    assert under("classes.md", n, "#### Level 10: Heroic Warrior")
    want[HW] = [{"family": "heroic_inspiration_turn_gain", "during_combat": True}]
    line[HW] = n
    n, m = find(
        "classes.md",
        r"^_Heroic Rally\._ At the start of each of your turns, you regain Hit Points "
        r"equal to (\d+) plus your (\w+) modifier if you are (Bloodied) and have at "
        r"least (\d+) Hit Point\.$",
    )
    want[RALLY] = [
        {
            "family": "turn_start_hit_point_regain",
            "base": int(m.group(1)),
            "adds_modifier": m.group(2).lower(),
            "while_bloodied": True,
            "minimum_hit_points": int(m.group(4)),
        }
    ]
    line[RALLY] = n
    for key, option in ((THAUM, "Thaumaturge"), (MAGI, "Magician")):
        n, m = find(
            "classes.md",
            rf"^_{option}\._ .* bonus to your (\w+) \((\w+) or (\w+)\) checks\. The "
            r"bonus equals your (\w+) modifier \(minimum (?:bonus )?of \+(\d+)\)\.$",
        )
        want[key] = [
            {
                "family": "ability_check_bonus",
                "ability": m.group(1).lower(),
                "skills": [m.group(2).lower(), m.group(3).lower()],
                "modifier": m.group(4).lower(),
                "minimum": int(m.group(5)),
            }
        ]
        line[key] = n
    n, m = find(
        "classes.md",
        r"^You can take a (Reaction) when you fall to reduce any damage you take from "
        r"the fall by an amount equal to (five) times your (Monk) level\.$",
    )
    assert under("classes.md", n, "#### Level 4: Slow Fall")
    want[FALL] = [
        {"family": "action_economy", "cost": m.group(1).lower()},
        {
            "family": "fall_damage_reduction",
            "reduced_by": {"class_record_key": "classes.monk", "times": 5},
        },
    ]
    line[FALL] = n
    n, m = find(
        "classes.md",
        r"^When you reduce an enemy to 0 Hit Points, you gain Temporary Hit Points "
        r"equal to your (\w+) modifier plus your (Warlock) level \(minimum of (\d+) "
        r"Temporary Hit Point\)\. You also gain this benefit if someone else reduces "
        r"an enemy within (\d+) feet of you to 0 Hit Points\.$",
    )
    assert under("classes.md", n, "#### Level 3: Dark One's Blessing")
    want[DOB] = [
        {
            "family": "kill_temporary_hit_points",
            "modifier": m.group(1).lower(),
            "plus_level": {"class_record_key": "classes.warlock", "times": 1},
            "minimum": int(m.group(3)),
            "also_others_within_ft": int(m.group(4)),
        }
    ]
    line[DOB] = n
    n, m = find(
        "character-origins.md",
        r"^_Relentless Endurance\._ When you are reduced to 0 Hit Points but not "
        r"killed outright, you can drop to (\d+) Hit Point instead\. (Once) you use "
        r"this trait, you can't do so again until you finish a (Long Rest)\.$",
    )
    want[ORC] = [
        {"family": "zero_hit_point_alternative", "hit_points": int(m.group(1))},
        {
            "family": "uses_until_rest",
            "uses": 1,
            "regained_on_finishing": ["long_rest"],
        },
    ]
    line[ORC] = n
    n, m = find(
        "magic-items.md",
        r"^When you fall while wearing this ring, you descend (\d+) feet per round "
        r"and take no damage from falling\.$",
    )
    assert under("magic-items.md", n, "#### Ring of Feather Falling")
    want[RING] = [{"family": "slowed_descent", "feet_per_round": int(m.group(1))}]
    line[RING] = n
    return want, line


def load() -> dict[str, dict[str, Any]]:
    return {
        "oracle": json.loads(ORACLE.read_text(encoding="utf-8")),
        "c23": json.loads(C23.read_text(encoding="utf-8")),
        "c20": json.loads(C20.read_text(encoding="utf-8")),
        "c19": json.loads(C19.read_text(encoding="utf-8")),
    }


def key_of(f: dict[str, Any]) -> str:
    return f"{f['record_key']}/{f['component_key']}"


def checks(c: dict[str, Any], prior: dict[str, dict[str, Any]]) -> dict[str, bool]:
    out: dict[str, bool] = {}

    def ok(name: str, value: bool) -> None:
        out[f"V{len(out) + 1:02d} {name}"] = bool(value)

    oracle, c23 = prior["oracle"], prior["c23"]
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
    want, line = expected()

    ok(
        "pins_match_the_files",
        c["pins"].get(ORACLE.relative_to(REPO).as_posix()) == sha(ORACLE)
        and all(sha(REPO / p) == d for p, d in c["pins"].items())
        and len(c["pins"]) == 5,
    )
    ok(
        "base_is_recorded_c23_at_schema_35",
        c["anchored_successor_sha256"] == sha(ORACLE)
        and not c["dry_run_base"]
        and c["baseline"]
        == {
            "successor": "C23",
            "oracle": ORACLE.name,
            "release_version": oracle["release_binding"]["release_version"],
            "schema": "5d-representation-schema-35",
        }
        and oracle["representation_schema"]["version"] == "5d-representation-schema-35",
    )
    ok(
        "every_c23_fact_is_in_the_base",
        all(f["fact"] in comps[key_of(f)]["facts"] for f in c23["facts"]),
    )
    ok("exactly_the_nine_components", set(typed) == set(want))
    ok(
        "each_component_holds_exactly_its_reread_facts_in_order",
        all(typed.get(k) == v for k, v in want.items()),
    )
    srd = {
        n: lines_of(n) for n in ("classes.md", "character-origins.md", "magic-items.md")
    }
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
            for _, s in sources
        ),
    )
    ok(
        "sources_are_the_printed_lines",
        all(s["line"] == line.get(k) for k, s in sources)
        and {k: s["file"] for k, s in sources}
        == {k: FILE_OF.get(k, "classes.md") for k in want},
    )
    ok(
        "two_sentence_facts_cite_both_sentences",
        sorted(key_of(f) for f in c["facts"] if f.get("more_sources"))
        == sorted([THAUM, MAGI, DOB])
        and all(
            len(f["more_sources"]) == 1
            and f["source"]["clause"] != f["more_sources"][0]["clause"]
            for f in c["facts"]
            if f.get("more_sources")
        ),
    )
    # A target's batch is the recorded batch of its bound span as long as its
    # typed line. The Ring also binds equipment.md spans (its table rows).
    width = {s["span_id"]: s["char_end"] - s["char_start"] for s in oracle["spans"]}
    quote_len = {k: len(srd[FILE_OF.get(k, "classes.md")][line[k] - 1]) for k in want}
    bound: dict[str, set[str]] = {}
    home: dict[str, set[str]] = {}
    for b in rep["prose_bindings"]:
        k = f"{b['record_key']}/{b['component_key']}"
        if k in want:
            bound.setdefault(k, set()).add(batch_of_span[b["span_id"]])
            if width[b["span_id"]] == quote_len[k]:
                home.setdefault(k, set()).add(batch_of_span[b["span_id"]])
    ok(
        "batches_are_the_recorded_batches_of_the_bound_spans",
        all(len(home.get(k, ())) == 1 for k in want)
        and all(len(bound[k]) == 1 for k in want if k != RING)
        and bound.get(RING) == {"equipment", "magic-items"}
        and c["batches"]
        == {
            b: sorted(k for k in want if home[k] == {b})
            for b in sorted({next(iter(home[k])) for k in want})
        },
    )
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
        "handling_moves_are_the_six_prose_bound_targets",
        sorted((key_of(h), h["from"], h["to"]) for h in c["handling_moves"])
        == sorted(
            (k, "prose_bound", "mixed")
            for k in want
            if comps[k]["handling"] == "prose_bound" and comps[k]["facts"] == []
        )
        and len(c["handling_moves"]) == 6,
    )
    mixed = [k for k in want if comps[k]["handling"] == "mixed"]
    ok(
        "mixed_targets_keep_only_their_progression_entry",
        sorted(mixed) == sorted([ATH, HW, DOB])
        and all(
            [f["family"] for f in comps[k]["facts"]] == ["progression_entry"]
            for k in mixed
        )
        and [comps[k]["facts"][0]["level"] for k in (ATH, HW, DOB)] == [3, 10, 3]
        and sorted(key_of(e) for e in c["facts_added_to_mixed"]) == sorted(mixed),
    )
    ok(
        "record_kinds_for_placement",
        all(kinds[k.split("/")[0]] == "class_feature" for k in want if k not in FILE_OF)
        and kinds[ORC.split("/")[0]] == "species"
        and kinds[RING.split("/")[0]] == "magic_item",
    )
    new = set(c["schema_delta"]["new_families"])
    ok("no_c24_family_in_the_base", not [f for f in every if f["family"] in new])
    ok(
        "remarkable_athlete_initiative_is_feral_instincts_accepted_fact",
        [f for f in comps[FERAL]["facts"] if f["family"] == "advantage"]
        == [typed.get(ATH, [None])[0]],
    )
    multiples = [
        (k, v)
        for k in want
        for f in typed.get(k, [])
        for v in f.values()
        if isinstance(v, dict) and "class_record_key" in v
    ]
    ok(
        "each_level_multiple_names_its_own_class",
        len(multiples) == 2
        and all(k.startswith(v["class_record_key"] + ".") for k, v in multiples),
    )
    ok(
        "schema_delta_is_36_with_eight_families_and_no_vocabulary",
        c["schema_delta"]["to"] == "5d-representation-schema-36"
        and sorted(new)
        == [
            "ability_check_bonus",
            "fall_damage_reduction",
            "heroic_inspiration_turn_gain",
            "kill_temporary_hit_points",
            "slowed_descent",
            "turn_start_hit_point_regain",
            "uses_until_rest",
            "zero_hit_point_alternative",
        ]
        and c["schema_delta"]["new_vocabulary_members"] == {}
        and c["schema_delta"]["new_vocabulary"] == {}
        and c["schema_delta"]["new_value_objects"] == []
        and {f["fact"]["family"] for f in c["facts"]}
        == new | set(c["schema_delta"]["reused_families"]),
    )
    ok(
        "reused_families_are_accepted_in_the_base",
        set(c["schema_delta"]["reused_families"]) <= {f["family"] for f in every},
    )
    added = c["left_prose_bound"][len(c23["left_prose_bound"]) :]
    ok(
        "left_prose_is_c23s_plus_exactly_six",
        c["left_prose_bound"][: len(c23["left_prose_bound"])] == c23["left_prose_bound"]
        and [(e["file"], e["lines"]) for e in added]
        == [
            ("classes.md", [4797]),
            ("classes.md", [4799]),
            ("classes.md", [4807]),
            ("classes.md", [2176, 3450]),
            ("character-origins.md", [323]),
            ("magic-items.md", [3568]),
        ],
    )
    inherited = {
        (e["file"], n) for e in c23["left_prose_bound"] for n in e.get("lines", [])
    }
    typed_lines = {(s["file"], s["line"]) for _, s in sources}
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
        "c19_c23_and_c20_deferrals_exist_and_are_superseded_by_name",
        deferred(prior["c19"], "classes.md", 4807) == 1
        and deferred(c23, "classes.md", 4807) == 1
        and deferred(prior["c20"], "character-origins.md", 323) == 1
        and [(e.get("file"), e.get("lines")) for e in c.get("supersedes_deferrals", [])]
        == [("classes.md", [4807]), ("character-origins.md", [323])]
        and "C19 and C23" in c["supersedes_deferrals"][0]["deferred_by"]
        and "C20" in c["supersedes_deferrals"][1]["deferred_by"],
    )
    named = {
        (e["file"], n)
        for e in c["not_in_this_candidate"]
        if "file" in e
        for n in e["lines"]
    }
    ok(
        "untyped_m1_neighbours_are_named",
        {
            ("classes.md", 7050),
            ("classes.md", 7052),
            ("classes.md", 7094),
            ("character-origins.md", 261),
            ("character-origins.md", 271),
            ("character-origins.md", 273),
            ("classes.md", 6966),
            ("classes.md", 6968),
        }
        <= named
        and "Stroke of Luck" in lines_of("classes.md")[7047]
        and "two turns during the first round" in lines_of("classes.md")[7093]
        and "Sneak Attack" in lines_of("classes.md")[6963],
    )
    ok("readings_name_every_open_question", set(c["readings_to_check"]) >= READINGS)
    ok(
        "no_owner_decision_claimed",
        set(c["rulings"]) == {"default_for_15d"}
        and c["determinations"] == {}
        and "Owner instruction" not in json.dumps(c)
        and "missing_authority" not in c,
    )
    anchors = {a["batch_id"]: a for a in oracle["acceptance"]["schema_anchors"]}

    def accepted(b: str) -> dict[str, Any]:
        path, report = PROPOSALS[b]
        out: dict[str, Any] = json.loads((REPO / report).read_text(encoding="utf-8"))[
            "batches"
        ][b]
        return {
            "path": REPO / path,
            "sha": out["rendered_proposal_sha256"],
            "identity": out["proposal_identity"],
        }

    ok(
        "accepted_proposals_of_all_three_batches_are_on_disk_and_anchored",
        set(c["batches"]) == set(PROPOSALS)
        and all(
            (a := accepted(b))["path"].exists()
            and sha(a["path"]) == a["sha"]
            and a["identity"] == anchors[b]["proposal_identity"]
            for b in PROPOSALS
        ),
    )
    items = accepted("magic-items")
    ok(
        "recovered_authority_is_exactly_the_c16_magic_items_render",
        [
            (r["batch"], r["rendered_sha256"], r["identity"])
            for r in c["recovered_authority"]
        ]
        == [("magic-items", items["sha"], items["identity"])],
    )
    return out


def mutations() -> dict[str, Callable[[dict[str, Any]], None]]:
    def fact(c: dict[str, Any], key: str, family: str, nth: int = 0) -> dict[str, Any]:
        hits = [
            f["fact"]
            for f in c["facts"]
            if key_of(f) == key and f["fact"]["family"] == family
        ]
        out: dict[str, Any] = hits[nth]
        return out

    def set_(
        key: str, family: str, field: str, value: Any, nth: int = 0
    ) -> Callable[[dict[str, Any]], None]:
        def go(c: dict[str, Any]) -> None:
            fact(c, key, family, nth)[field] = value

        return go

    def drop(key: str, family: str) -> Callable[[dict[str, Any]], None]:
        def go(c: dict[str, Any]) -> None:
            c["facts"] = [
                f
                for f in c["facts"]
                if not (key_of(f) == key and f["fact"]["family"] == family)
            ]

        return go

    def athletics_on_dex(c: dict[str, Any]) -> None:
        fact(c, ATH, "advantage", 1)["roll"]["ability"] = "dexterity"

    def initiative_disadvantage(c: dict[str, Any]) -> None:
        fact(c, ATH, "advantage", 0)["state"] = "disadvantage"

    def monk_times_4(c: dict[str, Any]) -> None:
        fact(c, FALL, "fall_damage_reduction")["reduced_by"]["times"] = 4

    def slow_fall_on_the_fighter(c: dict[str, Any]) -> None:
        fact(c, FALL, "fall_damage_reduction")["reduced_by"][
            "class_record_key"
        ] = "classes.fighter"

    def blessing_on_the_monk(c: dict[str, Any]) -> None:
        fact(c, DOB, "kill_temporary_hit_points")["plus_level"][
            "class_record_key"
        ] = "classes.monk"

    def skills_reordered(c: dict[str, Any]) -> None:
        f = fact(c, THAUM, "ability_check_bonus")
        f["skills"] = list(reversed(f["skills"]))

    def wrong_line(c: dict[str, Any]) -> None:
        c["facts"][3]["source"]["line"] -= 1

    def edited_quote(c: dict[str, Any]) -> None:
        c["facts"][3]["source"]["quote"] = c["facts"][3]["source"]["quote"].replace(
            "5 plus", "10 plus"
        )

    def drop_more_source(c: dict[str, Any]) -> None:
        for f in c["facts"]:
            if key_of(f) == DOB:
                del f["more_sources"]

    def drop_move(c: dict[str, Any]) -> None:
        c["handling_moves"] = c["handling_moves"][1:]

    def drop_added_to_mixed(c: dict[str, Any]) -> None:
        c["facts_added_to_mixed"] = c["facts_added_to_mixed"][1:]

    def drop_left_prose(c: dict[str, Any]) -> None:
        c["left_prose_bound"] = c["left_prose_bound"][:-1]

    def drop_supersede(c: dict[str, Any]) -> None:
        c["supersedes_deferrals"] = c["supersedes_deferrals"][:1]

    def swap_batch(c: dict[str, Any]) -> None:
        c["batches"]["classes"], c["batches"]["character-origins-feats"] = (
            c["batches"]["character-origins-feats"],
            c["batches"]["classes"],
        )

    def drop_named(lines: list[int]) -> Callable[[dict[str, Any]], None]:
        def go(c: dict[str, Any]) -> None:
            c["not_in_this_candidate"] = [
                e for e in c["not_in_this_candidate"] if e.get("lines") != lines
            ]

        return go

    def owner_ruling(c: dict[str, Any]) -> None:
        c["rulings"]["thp_keep_larger"] = "Owner instruction: keep the larger"

    def drop_reading(c: dict[str, Any]) -> None:
        del c["readings_to_check"]["slow_fall_reduction_order"]

    def extra_component(c: dict[str, Any]) -> None:
        extra = copy.deepcopy(c["facts"][2])
        extra.update(
            record_key="classes.fighter.champion.improved_critical",
            component_key="improved_critical",
        )
        c["facts"].append(extra)

    def new_vocab(c: dict[str, Any]) -> None:
        c["schema_delta"]["new_vocabulary_members"] = {"RollContext": ["fall"]}

    def other_render(c: dict[str, Any]) -> None:
        c["recovered_authority"][0]["rendered_sha256"] = "0" * 64

    def ring_as_reduction(c: dict[str, Any]) -> None:
        fact(c, RING, "slowed_descent")["family"] = "fall_damage_reduction"

    def drop_kill_name_reading(c: dict[str, Any]) -> None:
        del c["readings_to_check"]["kill_temporary_hit_points_name"]

    def dry_base(c: dict[str, Any]) -> None:
        c["dry_run_base"] = True

    return {
        "athlete_initiative_dropped": lambda c: c.update(
            facts=[
                f
                for f in c["facts"]
                if f["fact"].get("roll", {}).get("context") != "initiative"
            ]
        ),
        "athlete_athletics_on_dexterity": athletics_on_dex,
        "athlete_initiative_disadvantage": initiative_disadvantage,
        "warrior_any_time": set_(
            HW, "heroic_inspiration_turn_gain", "during_combat", False
        ),
        "rally_base_10": set_(RALLY, "turn_start_hit_point_regain", "base", 10),
        "rally_any_hit_points": set_(
            RALLY, "turn_start_hit_point_regain", "while_bloodied", False
        ),
        "rally_from_0": set_(
            RALLY, "turn_start_hit_point_regain", "minimum_hit_points", 0
        ),
        "rally_strength": set_(
            RALLY, "turn_start_hit_point_regain", "adds_modifier", "strength"
        ),
        "thaumaturge_wisdom_checks": set_(
            THAUM, "ability_check_bonus", "ability", "wisdom"
        ),
        "thaumaturge_skills_reordered": skills_reordered,
        "magician_history": set_(
            MAGI, "ability_check_bonus", "skills", ["arcana", "history"]
        ),
        "magician_minimum_0": set_(MAGI, "ability_check_bonus", "minimum", 0),
        "slow_fall_free": drop(FALL, "action_economy"),
        "slow_fall_bonus_action": set_(FALL, "action_economy", "cost", "bonus_action"),
        "slow_fall_four_times": monk_times_4,
        "slow_fall_fighter_level": slow_fall_on_the_fighter,
        "blessing_monk_level": blessing_on_the_monk,
        "blessing_within_5": set_(
            DOB, "kill_temporary_hit_points", "also_others_within_ft", 5
        ),
        "blessing_own_kills_only": set_(
            DOB, "kill_temporary_hit_points", "also_others_within_ft", None
        ),
        "blessing_wisdom": set_(DOB, "kill_temporary_hit_points", "modifier", "wisdom"),
        "blessing_second_sentence_uncited": drop_more_source,
        "endurance_2_hit_points": set_(
            ORC, "zero_hit_point_alternative", "hit_points", 2
        ),
        "endurance_unlimited": drop(ORC, "uses_until_rest"),
        "endurance_short_rest": set_(
            ORC, "uses_until_rest", "regained_on_finishing", ["short_rest", "long_rest"]
        ),
        "endurance_twice": set_(ORC, "uses_until_rest", "uses", 2),
        "unasked_component_typed": extra_component,
        "wrong_source_line": wrong_line,
        "edited_quote": edited_quote,
        "handling_move_dropped": drop_move,
        "facts_added_to_mixed_dropped": drop_added_to_mixed,
        "left_prose_dropped": drop_left_prose,
        "superseded_deferral_unnamed": drop_supersede,
        "batches_swapped": swap_batch,
        "stroke_of_luck_unnamed": drop_named([7050, 7052]),
        "thiefs_reflexes_unnamed": drop_named([7094]),
        "ring_dropped": drop(RING, "slowed_descent"),
        "ring_30_feet": set_(RING, "slowed_descent", "feet_per_round", 30),
        "ring_as_fall_damage_reduction": ring_as_reduction,
        "ring_render_not_the_c16_one": other_render,
        "kill_name_reading_dropped": drop_kill_name_reading,
        "sneak_attack_unnamed": drop_named([6966, 6968]),
        "goliath_unnamed": drop_named([261, 271, 273]),
        "owner_ruling_claimed": owner_ruling,
        "open_reading_dropped": drop_reading,
        "vocabulary_member_added": new_vocab,
        "dry_run_base": dry_base,
    }


def main() -> None:
    prior = load()
    c = json.loads((HERE / "c24.json").read_text(encoding="utf-8"))
    results = checks(c, prior)
    refused: dict[str, list[str]] = {}
    for name, edit in mutations().items():
        bad = copy.deepcopy(c)
        edit(bad)
        refused[name] = [k for k, v in checks(bad, prior).items() if not v]
    report = {
        "candidate_sha256": sha(HERE / "c24.json"),
        "derive_sha256": sha(HERE / "derive_c24.py"),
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
