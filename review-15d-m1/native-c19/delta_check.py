"""CRD Issue 15d -- independent delta check of the native C19 preview.

REVIEW MATERIAL ONLY. Standard library only: it imports no project code and
nothing from ``build_c19_preview.py`` or the candidates. It reads:

* the recorded C18 successor (committed);
* the preview oracle (git-ignored ``preview/``);
* classes.md, rules-glossary.md, character-origins.md and playing-the-game.md,
  whose Rage, Unarmored Defense, rest, Trance, Resourceful and Heroic
  Inspiration sentences it parses again for itself.

    python review-15d-m1/native-c19/delta_check.py

It asserts that the preview is recorded C18 plus exactly C19's seventeen
printed facts, and what necessarily moves with them, with every other fact
untouched. It writes ``reports/c19-delta.json`` (write-once: an existing
report must be reproduced byte for byte).
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
C18 = (
    REPO
    / "src/afterworlds/ingestion/mechanical/oracles"
    / "srd-5-2-1-corpus-8781d4e0-a3b-c18.json"
)
PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c19-PREVIEW.json"
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
REPORT = HERE / "reports/c19-delta.json"
BATCHES = {"checks-actions-rests", "character-origins-feats", "classes"}
RAGE, BARB = "classes.barbarian.rage", "classes.barbarian"
LONG, SHORT, ELF = "glossary.long_rest", "glossary.short_rest", "character_origins.elf"
HUMAN, D20 = "character_origins.human", "play.d20_tests"
UNARMORED = "classes.barbarian.unarmored_defense"
SOURCES = (
    "classes.md",
    "rules-glossary.md",
    "character-origins.md",
    "playing-the-game.md",
)
PROGRESSION = (BARB, "progression")
#: Already mixed in C18: the one component C19 adds to without a handling move.
ALREADY_MIXED = (SHORT, "short_rest")
OLD = {
    "version": "5d-representation-schema-30",
    "hash": "520db38e578c947e20810fd2cd1d7f0d35aa27d2dd9c7a77c549f6c6291d5f78",  # pragma: allowlist secret  # noqa: E501
}
NEW = {
    "version": "5d-representation-schema-31",
    "hash": "a7a29f4e1f8e55453fd4cf2cc365adcfb5d027ffe39f6a392754f5443e33234c",  # pragma: allowlist secret  # noqa: E501
}
NEW_FAMILIES = {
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
#: Printed number words (a hand copy).
WORDS = {"one": 1}
#: Interruption list items, to their members (a hand copy).
EVENTS = {
    "Rolling Initiative": ["rolling_initiative", None],
    "Casting a spell other than a cantrip": ["casting_spell_other_than_cantrip", None],
    "Taking any damage": ["taking_damage", None],
}
#: Fields a re-issued acceptance row of a touched batch may differ in.
EVIDENCE = {
    "batches": {"rule", "proposal_identity"},
    "records": {"reviewer", "accepted_at"},
    "review_unit_records": {"reviewer", "accepted_at"},
    "schema_anchors": {"proposal_identity", "schema_version", "schema_hash"},
}


def canon(x: Any) -> str:
    return json.dumps(x, sort_keys=True)


def one(pattern: str, text: str) -> tuple[str, ...]:
    (m,) = re.findall(pattern, text)
    return m if isinstance(m, tuple) else (m,)


def section(text: str, heading: str) -> str:
    start = text.index(heading + "\n")
    end = text.find("\n#", start + len(heading))
    return text[start : end if end > 0 else len(text)]


def interruptions(block: str) -> list[dict[str, Any]]:
    items = re.findall(r"^- (.+)$", block, flags=re.M)
    out = []
    for item in items:
        if m := re.fullmatch(
            r"(\d+) hours? of walking or other physical exertion", item
        ):
            out.append({"event": "physical_exertion", "hours": int(m.group(1))})
        else:
            event, hours = EVENTS[item]
            out.append({"event": event, "hours": hours})
    return out


def printed() -> dict[tuple[str, str], list[dict[str, Any]]]:
    """(record, component) -> the facts the SRD prints for C19."""
    cl = (SRC / "classes.md").read_text(encoding="utf-8")
    gl = (SRC / "rules-glossary.md").read_text(encoding="utf-8")
    og = (SRC / "character-origins.md").read_text(encoding="utf-8")
    rage = section(cl, "#### Level 1: Rage")
    kinds = one(r"Resistance to (\w+), (\w+), and (\w+) damage", rage)
    ability, means1, means2 = one(
        r"attack using (\w+)—with either a (\w+) or an (\w+ \w+)—and deal damage", rage
    )
    # The Rage Damage column: the header's index, then each row's cells.
    table = cl[cl.index("**Barbarian Features**") :]
    table = table[: table.index("</table>")]
    rows = [
        re.findall(r"<t[hd]>(.*?)</t[hd]>", r)
        for r in re.findall(r"<tr>(.*?)</tr>", table, flags=re.S)
    ]
    header, *body = rows
    at = header.index("Rage Damage")
    column = [{"level": int(r[0]), "bonus": int(r[at].lstrip("+"))} for r in body]
    cannot = one(
        r"You can't (maintain Concentration), and you can't (cast spells)", rage
    )
    long_, short = section(gl, "#### Long Rest"), section(gl, "#### Short Rest")
    (least,) = one(r"extended downtime—at least (\d+) hours—", long_)
    sleep, light = one(
        r"you sleep for at least (\d+) hours and perform no more than (\d+) hours of "
        r"light activity, such as reading, talking, eating, or standing watch\.",
        long_,
    )
    one(
        r"does nothing more strenuous than (reading, talking, eating, or standing "
        r"watch)\.",
        short,
    )
    (after,) = one(
        r"If you rested at least (\d+) hours? before the interruption, you gain the "
        r"benefits of a Short Rest\.",
        long_,
    )
    one(r"(An interrupted Short Rest confers no benefits\.)", short)
    (added,) = one(r"the rest requires (\d+) additional hours? per interruption", long_)
    elf = section(og, "#### Elf")
    (trance,) = one(
        r"You can finish a Long Rest in (\d+) hours if you spend those hours in a "
        r"trancelike meditation, during which you retain consciousness\.",
        elf,
    )
    (rest_kind,) = one(
        r"You gain Heroic Inspiration whenever you finish a (\w+) Rest\.",
        section(og, "#### Human"),
    )
    pg = (SRC / "playing-the-game.md").read_text(encoding="utf-8")
    sidebar = section(pg, "#### Interactions with Rerolls")
    (most,) = one(
        r"> _Only One at a Time\._ You can never have more than (\w+) instance of "
        r"Heroic Inspiration\. If something gives you Heroic Inspiration and you "
        r"already have it, you can give it to a player character in your group who "
        r"lacks it\.",
        sidebar,
    )
    # The first Unarmored Defense heading, inside the Barbarian chapter.
    barbarian = cl[: cl.index("\n## Bard\n")]
    base_ac, first, second = one(
        r"While you aren't wearing any armor, your base Armor Class equals (\d+) "
        r"plus your (\w+) and (\w+) modifiers\. You can use a Shield and still gain "
        r"this benefit\.",
        section(barbarian, "#### Level 1: Unarmored Defense"),
    )

    def snake(x: str) -> str:
        return "_".join(x.lower().split())

    def start(rest: str) -> dict[str, Any]:
        return {
            "family": "rest_start_requirement",
            "rest": rest,
            "minimum_hit_points": 1,
        }

    for name, block in (("Long", long_), ("Short", short)):
        one(rf"(To start a {name} Rest, you must have at least 1 Hit Point\.)", block)
    return {
        (RAGE, "damage_resistance"): [
            {
                "family": "damage_response",
                "response": "resistance",
                "scope": "specific",
                "damage_type": k.lower(),
                "except_types": [],
            }
            for k in kinds
        ],
        (RAGE, "rage_damage"): [
            {
                "family": "attack_damage_bonus",
                "ability": ability.lower(),
                "made_with": [snake(means1), snake(means2)],
                "bonus_by_level": column,
            }
        ],
        (RAGE, "no_concentration_or_spells"): [
            {"family": "effect_prohibition", "cannot": [snake(x) for x in cannot]}
        ],
        (LONG, "long_rest"): [
            {
                "family": "rest_minimum_duration",
                "rest": "long_rest",
                "at_least_hours": int(least),
            },
            {
                "family": "rest_activity",
                "rest": "long_rest",
                "sleep_at_least_hours": int(sleep),
                "light_activity_at_most_hours": int(light),
                "nothing_more_strenuous_than": None,
            },
        ],
        (LONG, "starting"): [start("long_rest")],
        (LONG, "interruptions"): [
            {
                "family": "rest_interruption",
                "rest": "long_rest",
                "stopped_by": interruptions(long_),
                "benefits_of": "short_rest",
                "if_rested_at_least_hours": int(after),
            }
        ],
        (LONG, "resuming"): [
            {
                "family": "rest_resumption",
                "rest": "long_rest",
                "added_hours_per_interruption": int(added),
            }
        ],
        (SHORT, "short_rest"): [
            {
                "family": "rest_activity",
                "rest": "short_rest",
                "sleep_at_least_hours": None,
                "light_activity_at_most_hours": None,
                "nothing_more_strenuous_than": "light_activity",
            }
        ],
        (SHORT, "starting"): [start("short_rest")],
        (SHORT, "interruptions"): [
            {
                "family": "rest_interruption",
                "rest": "short_rest",
                "stopped_by": interruptions(short),
                "benefits_of": None,
                "if_rested_at_least_hours": None,
            }
        ],
        (ELF, "trance"): [
            {
                "family": "rest_alternative",
                "rest": "long_rest",
                "finish_in_hours": int(trance),
                "spent_in": "trancelike_meditation",
                "retains_consciousness": True,
            }
        ],
        (HUMAN, "resourceful"): [
            {
                "family": "heroic_inspiration_gain",
                "on_finishing": f"{rest_kind.lower()}_rest",
            }
        ],
        (D20, "only_one_heroic_inspiration"): [
            {
                "family": "heroic_inspiration_limit",
                "at_most": WORDS[most],
                "duplicate_may_go_to": "player_character_in_group_who_lacks_it",
            }
        ],
        (UNARMORED, "unarmored_defense"): [
            {
                "family": "unarmored_armor_class",
                "base": int(base_ac),
                "adds_modifiers": [first.lower(), second.lower()],
                "shield_allowed": True,
            }
        ],
    }


def fact_key(payload: dict[str, Any]) -> str:
    text = json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    )
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def every_fact(comp: dict[str, Any]) -> list[dict[str, Any]]:
    return [*comp["facts"], *(f for o in comp["options"] for f in o["facts"])]


def main() -> None:
    for path in (C18, PREVIEW):
        if not path.exists():
            raise SystemExit(f"not found: {path.name} (preview built?)")
    old_bytes, new_bytes = C18.read_bytes(), PREVIEW.read_bytes()
    G, P = json.loads(old_bytes), json.loads(new_bytes)
    want = printed()
    assert sum(map(len, want.values())) == 17 and len(want) == 14
    assert want[(UNARMORED, "unarmored_defense")][0]["adds_modifiers"] == [
        "dexterity",
        "constitution",
    ]
    assert [r["bonus"] for r in want[(RAGE, "rage_damage")][0]["bonus_by_level"]] == (
        [2] * 8 + [3] * 7 + [4] * 5
    )
    assert len(want[(LONG, "interruptions")][0]["stopped_by"]) == 4
    assert len(want[(SHORT, "interruptions")][0]["stopped_by"]) == 3

    differing = sorted(k for k in G.keys() | P.keys() if G.get(k) != P.get(k))
    assert differing == [
        "acceptance",
        "obligations",
        "representation",
        "representation_schema",
        "review_units",
    ], differing
    assert (G["representation_schema"], P["representation_schema"]) == (OLD, NEW)

    gr, pr = G["representation"], P["representation"]
    for name in ("records", "prose_bindings", "relationships", "references"):
        assert gr[name] == pr[name], name
    gc = {(x["record_key"], x["semantic_key"]): x for x in gr["components"]}
    pc = {(x["record_key"], x["semantic_key"]): x for x in pr["components"]}
    assert len(gc) == len(gr["components"]) == len(pr["components"]) == len(pc)
    assert gc.keys() == pc.keys()
    changed = {k for k in gc if gc[k] != pc[k]}
    assert changed == set(want), sorted(changed)
    handling = {}
    for k in sorted(changed):
        before, after = gc[k], pc[k]
        assert sorted(map(canon, after["facts"])) == sorted(
            map(canon, [*before["facts"], *want[k]])
        ), k
        if k == ALREADY_MIXED:
            assert before["handling"] == after["handling"] == "mixed", k
            assert before["facts"] == [
                {"family": "rest_duration", "hours": 1, "rest": "short_rest"}
            ]
        else:
            assert (before["handling"], after["handling"]) == ("prose_bound", "mixed")
            assert not before["facts"] and not before["options"], k
            handling["/".join(k)] = ["prose_bound", "mixed"]
        assert {**before, "facts": 0, "handling": 0} == {
            **after,
            "facts": 0,
            "handling": 0,
        }, k
    assert len(handling) == 13
    # The enemy rule and the class table stay as recorded.
    assert pc[("glossary.enemy", "enemy")] == gc[("glossary.enemy", "enemy")]
    assert pc[PROGRESSION] == gc[PROGRESSION]

    def family_count(X: dict[tuple[str, str], Any]) -> Counter[str]:
        return Counter(f["family"] for comp in X.values() for f in every_fact(comp))

    gf, pf = family_count(gc), family_count(pc)
    assert all(gf[f] == 0 for f in NEW_FAMILIES), {f: gf[f] for f in NEW_FAMILIES}
    assert pf - gf == Counter(f["family"] for fs in want.values() for f in fs) and not (
        gf - pf
    )
    added_facts = Counter(canon([list(k), f]) for k, fs in want.items() for f in fs)
    facts = [
        Counter(canon([list(k), f]) for k, comp in X.items() for f in every_fact(comp))
        for X in (gc, pc)
    ]
    assert facts[1] - facts[0] == added_facts and not facts[0] - facts[1]

    # Provenance: nothing removed; each added claim is a contextual fact claim,
    # naming its fact by content (the first 16 hex digits of the SHA-256 of
    # the canonical payload), on a span bound to its own component, or, for
    # Rage Damage's column, to the class table.
    gp, pp = Counter(map(canon, gr["provenance"])), Counter(
        map(canon, pr["provenance"])
    )
    assert not gp - pp, "a recorded provenance claim was removed"
    added = [json.loads(x) for x in (pp - gp).elements()]
    bound: dict[tuple[str, str], set[str]] = {}
    for b in gr["prose_bindings"]:
        bound.setdefault((b["record_key"], b["component_key"]), set()).add(b["span_id"])
    targets = {(*k, fact_key(f)): (k, f) for k, fs in want.items() for f in fs}
    claimed: dict[tuple[str, ...], list[str]] = {t: [] for t in targets}
    for claim in added:
        assert (claim["target_kind"], claim["role"]) == ("fact", "contextual"), claim
        target = tuple(claim["target_key"])
        assert target in targets, claim
        key, fact = targets[target]
        allowed = bound[key] | (
            bound[PROGRESSION] if fact["family"] == "attack_damage_bonus" else set()
        )
        assert claim["span_id"] in allowed, claim
        claimed[target].append(claim["span_id"])
    assert all(claimed.values()), [t for t, s in claimed.items() if not s]
    (rage_damage,) = [t for t in targets if t[1] == "rage_damage"]
    assert len(claimed[rage_damage]) == 2
    assert len(set(claimed[rage_damage]) & bound[PROGRESSION]) == 1
    assert len(pr["provenance"]) == len(gr["provenance"]) + len(added)

    gu = {u["unit_id"]: u for u in G["review_units"]}
    pu = {u["unit_id"]: u for u in P["review_units"]}
    assert gu.keys() == pu.keys() and len(gu) == len(G["review_units"])
    units = sorted(u for u in gu if gu[u] != pu[u])
    rules = []
    for u in units:
        assert {**gu[u], "expected_rules": 0} == {**pu[u], "expected_rules": 0}
        assert [r for r in pu[u]["expected_rules"] if r in gu[u]["expected_rules"]] == (
            gu[u]["expected_rules"]
        )
        rules += [
            r for r in pu[u]["expected_rules"] if r not in gu[u]["expected_rules"]
        ]
    # One expected rule per component and family, on exactly its claims' spans.
    expect: dict[tuple[str, str, str], set[str]] = {}
    for target, spans in claimed.items():
        key, fact = targets[target]
        expect.setdefault((*key, fact["family"]), set()).update(spans)
    assert sorted(
        (r["record_key"], r["component_key"], r["fact_family"], *r["source_span_ids"])
        for r in rules
    ) == sorted((*k, *sorted(v)) for k, v in expect.items()), rules

    gob = {o["record_key"]: o for o in G["obligations"]}
    pob = {o["record_key"]: o for o in P["obligations"]}
    assert gob.keys() == pob.keys() and len(gob) == len(G["obligations"])
    moved = sorted(k for k in gob if gob[k] != pob[k])
    assert moved == sorted({k[0] for k in want}), moved
    for r in moved:
        assert {**pob[r], "structured_fact_families": 0} == {
            **gob[r],
            "structured_fact_families": 0,
        }
        assert sorted(pob[r]["structured_fact_families"]) == sorted(
            {
                *gob[r]["structured_fact_families"],
                *(f["family"] for k, fs in want.items() if k[0] == r for f in fs),
            }
        ), r

    ga, pa = G["acceptance"], P["acceptance"]
    assert ga.keys() == pa.keys()
    assert pa["lifts"][:-1] == ga["lifts"]
    lift = pa["lifts"][-1]
    assert (lift["from_version"], lift["from_hash"]) == (OLD["version"], OLD["hash"])
    assert (lift["to_version"], lift["to_hash"]) == (NEW["version"], NEW["hash"])
    assert lift["lift_id"] == "5d-lift-schema-30-to-31"
    assert ga["lifts"][-1]["lift_id"] == "5d-lift-schema-29-to-30", ga["lifts"][-1]
    assert ga["reference_resolution_records"] == pa["reference_resolution_records"]
    touched: dict[str, Any] = {}
    for coll, allowed_fields in EVIDENCE.items():
        g = [r for r in ga[coll] if r["batch_id"] not in BATCHES]
        p = [r for r in pa[coll] if r["batch_id"] not in BATCHES]
        assert g == p, coll
        for batch in sorted(BATCHES):
            a = [r for r in ga[coll] if r["batch_id"] == batch]
            b = [r for r in pa[coll] if r["batch_id"] == batch]
            assert len(a) == len(b) > 0, (coll, batch)
            fields = {
                k
                for x, y in zip(a, b, strict=True)
                for k in x.keys() | y.keys()
                if x.get(k) != y.get(k)
            }
            assert fields <= allowed_fields, (coll, batch, sorted(fields))
            touched[f"{coll}.{batch}"] = {
                "rows": len(b),
                "fields_differing": sorted(fields),
            }
    assert len({r["batch_id"] for r in ga["batches"]}) == 24
    for anchor in pa["schema_anchors"]:
        if anchor["batch_id"] in BATCHES:
            assert (anchor["schema_version"], anchor["schema_hash"]) == (
                NEW["version"],
                NEW["hash"],
            ), anchor
    simulated = {
        r["batch_id"]
        for coll in ("records", "review_unit_records")
        for r in pa[coll]
        if "SIMULATION" in r["reviewer"]
    }
    assert simulated == BATCHES, simulated
    assert b"SIMULATION" not in old_bytes
    for name in ("spans", "reference_resolutions", "release_binding"):
        assert G[name] == P[name], name

    report = {
        "label": "independent delta check; standard library only; review material",
        "recorded_c18_sha256": hashlib.sha256(old_bytes).hexdigest(),
        "preview_sha256": hashlib.sha256(new_bytes).hexdigest(),
        "sources_sha256": {
            n: hashlib.sha256((SRC / n).read_bytes()).hexdigest() for n in SOURCES
        },
        "top_level_keys_differing": differing,
        "schema": [OLD, NEW],
        "components_changed": sorted("/".join(k) for k in changed),
        "facts_added_equal_the_printed_clauses": {
            "/".join(k): want[k] for k in sorted(want)
        },
        "handling_changes": handling,
        "added_to_already_mixed": "/".join(ALREADY_MIXED),
        "every_other_fact_unchanged": True,
        "enemy_and_class_table_unchanged": True,
        "components_before_after": [len(gr["components"]), len(pr["components"])],
        "provenance_before_after": [len(gr["provenance"]), len(pr["provenance"])],
        "provenance_removed": 0,
        "claims_added": len(added),
        "claimed_spans": {
            "/".join(t[:2]) + ":" + targets[t][1]["family"]: sorted(s)
            for t, s in sorted(claimed.items())
        },
        "review_units_changed": units,
        "expected_rules_added": len(rules),
        "obligations_changed": moved,
        "collections_identical": [
            "records",
            "prose_bindings",
            "relationships",
            "references",
            "spans",
            "reference_resolutions",
            "release_binding",
            "acceptance.reference_resolution_records",
        ],
        "lift_added": lift["lift_id"],
        "other_batches_identical_in_order": 24 - len(BATCHES),
        "touched_batch_rows": touched,
        "simulated_evidence_only_on": sorted(simulated),
        "result": "all checks passed",
    }
    text = (json.dumps(report, indent=1, sort_keys=True) + "\n").encode("utf-8")
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    if REPORT.exists():
        assert REPORT.read_bytes() == text, "delta report differs from this run"
        print("delta report identical to existing")
    else:
        REPORT.write_bytes(text)
        print("delta report written")
    print(report["preview_sha256"], report["result"])


if __name__ == "__main__":
    main()
