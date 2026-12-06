"""CRD Issue 15d M1 C11 -- independent verification of the 19 source-defined
created-creature turn placements in the native SIMULATED preview packet.

REVIEW MATERIAL ONLY: not an Owner acceptance, recording or activation. It
does not import or run ``build_c11_preview.py``; it reads only the packet that
builder writes. Expectations come from the source correspondence at
``f1fc72e`` (read with ``git show``), the SRD source lines it cites and the
Owner Decision of 5 December 2026:

* D1 A: each printed placement is a schema-24 ``created_creature_turn`` fact;
* D2 a: Find Steed shares the caster's count (a tie under the Ties rule), with
  its ridden and Incapacitated branches kept, Incapacitated governing;
* Splits: "Use the original creature's Initiative count for both Splits." --
  ``inherits_creator_count`` with no branches: the new creatures replace the
  original on its existing count; no new roll, and the original is not in a
  tie (it is gone). Distinct from Find Steed's ``shares_creator_count``, where
  the creator stays and the steed ties with it.

True Polymorph (Object into Creature only) is checked in two layers, kept
apart: the claimed provenance span (``--inputs``) must hold the object-creation
clause and none of the creature-transformation paragraphs; the typed component
carrying the fact is recorded as-is. If it has no selector (``applies_when``,
``options``, ``fact_qualifiers``), the exclusion of existing-creature
transformations is evidenced by the span and the fact contract only, and is
reported as a limitation, not as typed proof.

Run from the checkout root (``src`` is put first on ``sys.path``):

    PYTHONIOENCODING=utf-8 python \\
        review-15d-m1/native-c11/verify_placement_decisions.py [--inputs DIR]

``--inputs`` (the builder's private copy) also checks that each fact's
provenance span holds the printed clause. Exit 0: packet verified; 1: findings;
2: PREVIEW PENDING (only checker sensitivity ran -- not packet evidence).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(REPO / "src"))

PIN_COMMIT = "f1fc72e"
CORR_REL = "review-15d-m1/candidate-c11/correspondence.json"
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c11-PREVIEW.json"
EVIDENCE = HERE / "verify_placement_decisions.json"
SCRIPTS = REPO / ".claude/review-notes/issue-15b-c9-native/scripts"
LEAVES_SHA256 = "700b502bfd8091350677eb2ff8fe9263839829dc73638e0180ec2207c0f542f7"  # noqa: E501  # pragma: allowlist secret
OWNER_SPLIT = "Use the original creature's Initiative count for both Splits."
SPLITS = {"monsters.black_pudding.black_pudding", "monsters.ochre_jelly.ochre_jelly"}
STEED = "spells.find_steed"
#: True Polymorph: the claimed span must hold this and none of TP_EXCLUDED.
TP = "spells.true_polymorph"
TP_OBJECT = (
    "Object into Creature.",
    "You can turn an object into any kind of creature",
)
TP_EXCLUDED = (
    "Creature into Creature",
    "If you turn a creature into another kind of creature",
    "Creature into Object",
    "If you turn a creature into an object",
)
SPLIT_SPAN = ("splits into two new", "one size smaller than the original")
STEED_INCAP = (
    "If you have the Incapacitated condition, the steed takes its turn "
    "immediately after yours and acts independently"
)

#: Correspondence placement -> expected fact (turn, controlled_while_ridden,
#: independent_after_incapacitated_creator).
EXPECT: dict[str, tuple[str, bool, bool]] = {
    "after_creator": ("after_creator", False, False),
    "own_roll": ("own_roll", False, False),
    "on_creator_turn": ("on_creator_turn", False, False),
    "shares_creator_count_branched": ("shares_creator_count", True, True),
    # Owner Decision 2026-12-05 (OWNER_SPLIT): the original creature's count.
    "acts_on_its_initiative": ("inherits_creator_count", False, False),
}

Fact = dict[str, Any]  # record, component, turn, ridden, incap, co_families


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def norm(text: str) -> str:
    return " ".join(
        text.replace("&emsp;", " ").replace("*", "").replace("_", " ").split()
    ).casefold()


def git(*args: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(REPO), *args], check=True, capture_output=True
    ).stdout


def classify(quote: str) -> str:
    """This script's own reading of a printed clause, independent of the
    correspondence's label."""
    q = norm(quote)
    if "acts on its initiative" in q:
        return "acts_on_its_initiative"
    if "rolls its own initiative" in q:
        return "own_roll"
    if "on your turn in combat" in q:
        return "on_creator_turn"
    if "controlled mount" in q and "shares your initiative count" in q:
        return "shares_creator_count_branched"
    if "immediately after" in q:
        return "after_creator"
    return "unclassified"


def source_findings(routes: list[dict[str, Any]]) -> list[str]:
    """Every recorded route's quote is on its cited line and reads as labelled;
    there are exactly 19; every other route is silent or inherited."""
    out = []
    recorded = [r for r in routes if r["record_under_d1a"]]
    if len(recorded) != 19:
        out.append(f"source: {len(recorded)} recorded routes, expected 19")
    for r in recorded:
        s = r["source"]
        line = (SRC / s["file"]).read_text("utf-8").splitlines()[s["line"] - 1]
        if norm(s["quote"]) not in norm(line):
            out.append(f"source: {r['effect']} quote not on {s['file']}:{s['line']}")
        if classify(s["quote"]) != r["placement"]:
            out.append(
                f"source: {r['effect']} labelled {r['placement']}, "
                f"reads as {classify(s['quote'])}"
            )
        if r["placement"] not in EXPECT:
            out.append(f"source: {r['effect']} placement {r['placement']} unmapped")
        if r["effect"] == STEED and norm(STEED_INCAP) not in norm(line):
            out.append("source: Find Steed Incapacitated branch not on its line")
    for r in routes:
        if (
            not r["record_under_d1a"]
            and r["placement"] != "silent"
            and r["basis"] != "inherited"
        ):
            out.append(f"source: unrecorded non-silent route {r['effect']}")
    return out


def expected(routes: list[dict[str, Any]]) -> dict[str, tuple[str, bool, bool]]:
    return {
        r["effect"]: EXPECT.get(r["placement"], ("?", False, False))
        for r in routes
        if r["record_under_d1a"]
    }


def packet_findings(
    facts: list[Fact],
    want: dict[str, tuple[str, bool, bool]],
    unrecorded: set[str],
) -> list[str]:
    out = []
    by_record: dict[str, list[Fact]] = {}
    for f in facts:
        by_record.setdefault(f["record"], []).append(f)
    if len(facts) != len(want):
        out.append(
            f"packet: {len(facts)} created_creature_turn facts, want {len(want)}"
        )
    for effect, value in sorted(want.items()):
        got = by_record.get(effect, [])
        if len(got) != 1:
            out.append(f"packet: {effect} has {len(got)} turn facts, want 1")
            continue
        f = got[0]
        have = (f["turn"], f["ridden"], f["incap"])
        if have != value:
            out.append(f"packet: {effect} is {have}, want {value}")
        if "creature_initiative" in f["co_families"]:
            out.append(f"packet: {effect} turn fact on a creature profile component")
    for record in sorted(set(by_record) - set(want)):
        tag = "silent/inherited route" if record in unrecorded else "unexpected record"
        out.append(f"packet: turn fact on {tag} {record}")
    return out


def resolve(value: tuple[str, bool, bool], *, ridden: bool, incap: bool) -> str:
    """This script's own resolver: where the created creature acts."""
    turn, ridden_branch, incap_branch = value
    if incap_branch and incap:
        return "own turn immediately after creator, acting independently"
    if ridden_branch and ridden:
        return "controlled mount: moves on creator's turn as directed"
    return {
        "after_creator": "own turn immediately after creator, on creator's count",
        "on_creator_turn": "no turn of its own: acts on creator's turn",
        "own_roll": "own Initiative roll, own turn",
        "shares_creator_count": "creator's existing count (tie: Ties rule)",
        "inherits_creator_count": "replaces the original on its existing count; "
        "no new roll, original not in a tie",
    }[turn]


def order(value: tuple[str, bool, bool]) -> list[str]:
    """A concrete order: creator at 15, a Goblin at 12, an own roll of 9.
    For a Split the creator is the original, which the two new ones replace
    (only they tie with each other)."""
    turn = value[0]
    if turn == "inherits_creator_count":
        return ["new A @15", "new B @15 (tie between new: Ties rule)", "Goblin @12"]
    if turn == "shares_creator_count":
        return ["Creator @15", "new @15 (tie with Creator: Ties rule)", "Goblin @12"]
    if turn == "after_creator":
        return ["Creator @15", "new @15 (after Creator)", "Goblin @12"]
    if turn == "on_creator_turn":
        return ["Creator @15 (+ new within)", "Goblin @12"]
    return ["Creator @15", "Goblin @12", "new @9"]


def scenarios(
    want: dict[str, tuple[str, bool, bool]],
) -> tuple[dict[str, Any], list[str]]:
    cases = [(r, i) for r in (False, True) for i in (False, True)]
    table = {
        e: {f"ridden={r},incap={i}": resolve(v, ridden=r, incap=i) for r, i in cases}
        for e, v in sorted(want.items())
    }
    after = resolve(EXPECT["after_creator"], ridden=False, incap=False)
    out = []
    inherit = resolve(EXPECT["acts_on_its_initiative"], ridden=False, incap=False)
    others = {
        resolve((t, False, False), ridden=False, incap=False)
        for t in (
            "after_creator",
            "own_roll",
            "on_creator_turn",
            "shares_creator_count",
        )
    }
    for e in sorted(SPLITS):
        if set(table[e].values()) != {inherit}:
            out.append(f"scenario: {e} does not inherit the original's count")
        if set(table[e].values()) & others:
            out.append(f"scenario: {e} resolves to another placement")
        o = order(want[e])
        # Structure, not labels: original gone, no count but 15 and 12 added.
        if any(x.startswith("Creator") for x in o) or {
            x.split("@")[1][:2] for x in o
        } != {"15", "12"}:
            out.append(f"scenario: {e} order keeps the original or adds a count")
        if o in [order(EXPECT[k]) for k in EXPECT if EXPECT[k][0] != want[e][0]]:
            out.append(f"scenario: {e} order indistinct from another placement")
    if not order(EXPECT["shares_creator_count_branched"])[0].startswith("Creator"):
        out.append("scenario: Find Steed order drops the creator")
    if table["spells.simulacrum"]["ridden=False,incap=False"] == after:
        out.append("scenario: Simulacrum indistinct from after_creator")
    if table["spells.true_polymorph"]["ridden=False,incap=False"] != after:
        out.append("scenario: True Polymorph is not after_creator")
    steed = list(table[STEED].values())
    if not (
        steed[0].startswith("creator's existing count")
        and steed[1]
        == steed[3]
        == "own turn immediately after creator, acting independently"
        and steed[2].startswith("controlled mount")
    ):
        out.append(f"scenario: Find Steed branches wrong {steed}")
    orders = {k: order(v) for k, v in EXPECT.items()}
    return {"by_effect": table, "orders_by_placement": orders}, out


def _set(effect: str, **kv: Any) -> Callable[[list[Fact]], list[Fact]]:
    return lambda fs: [{**f, **kv} if f["record"] == effect else f for f in fs]


NEGATIVE_CONTROLS: dict[str, Callable[[list[Fact]], list[Fact]]] = {
    **{
        f"{e.split('.')[1]}_split_{name}": fn
        for e in sorted(SPLITS)
        for name, fn in (
            ("own_roll", _set(e, turn="own_roll")),
            ("after_creator", _set(e, turn="after_creator")),
            ("on_creator_turn", _set(e, turn="on_creator_turn")),
            ("ridden_branch_set", _set(e, ridden=True)),
            ("incap_branch_set", _set(e, incap=True)),
            # The superseded expectation: Find Steed's shared count / tie.
            ("shares_creator_count", _set(e, turn="shares_creator_count")),
            (
                "find_steed_shape",
                _set(e, turn="shares_creator_count", ridden=True, incap=True),
            ),
            ("duplicated", lambda fs, e=e: [*fs, *[f for f in fs if f["record"] == e]]),
            ("dropped", lambda fs, e=e: [f for f in fs if f["record"] != e]),
            ("on_profile_component", _set(e, co_families={"creature_initiative"})),
        )
    },
    "simulacrum_after_creator": _set("spells.simulacrum", turn="after_creator"),
    "true_polymorph_on_creator_turn": _set(
        "spells.true_polymorph", turn="on_creator_turn"
    ),
    "true_polymorph_own_roll": _set("spells.true_polymorph", turn="own_roll"),
    "find_steed_minus_incap_branch": _set(STEED, incap=False),
    "find_steed_minus_ridden_branch": _set(STEED, ridden=False),
    "find_steed_inherits": _set(
        STEED, turn="inherits_creator_count", ridden=False, incap=False
    ),
    "true_polymorph_inherits": _set(TP, turn="inherits_creator_count"),
    "find_steed_after_creator": _set(
        STEED, turn="after_creator", ridden=False, incap=False
    ),
    "find_familiar_after_creator": _set("spells.find_familiar", turn="after_creator"),
    "added_on_silent_animate_dead": lambda fs: [
        *fs,
        {**fs[0], "record": "spells.animate_dead"},
    ],
    "added_on_inherited_pact_of_the_chain": lambda fs: [
        *fs,
        {
            **fs[0],
            "record": "classes.warlock.eldritch_invocation_options.pact_of_the_chain",
            "turn": "own_roll",
        },
    ],
    "duplicate_simulacrum": lambda fs: [
        *fs,
        *[f for f in fs if f["record"] == "spells.simulacrum"],
    ],
}


def source_controls(routes: list[dict[str, Any]]) -> dict[str, bool]:
    def edit(effect: str, **kv: Any) -> list[dict[str, Any]]:
        return [
            {**r, **kv} if r["effect"] == effect and r["record_under_d1a"] else r
            for r in routes
        ]

    split = "monsters.black_pudding.black_pudding"
    bad_line = {**routes[0]["source"], "line": routes[0]["source"]["line"] + 1}
    cases = {
        "split_labelled_own_roll": edit(split, placement="own_roll"),
        "split_labelled_shared_branched": edit(
            split, placement="shares_creator_count_branched"
        ),
        "simulacrum_labelled_after_creator": edit(
            "spells.simulacrum", placement="after_creator"
        ),
        "quote_moved_off_line": [{**routes[0], "source": bad_line}, *routes[1:]],
        "recorded_route_dropped": edit("spells.true_polymorph", record_under_d1a=False),
    }
    return {k: bool(source_findings(v)) for k, v in cases.items()}


def load_packet(inputs: Path | None) -> tuple[list[Fact], dict[str, Any]]:
    from afterworlds.ingestion.mechanical.oracle import load_accepted_inputs
    from afterworlds.ingestion.mechanical.proposal import load_proposal
    from afterworlds.ingestion.mechanical.representation import (
        CreatedCreatureTurnFact,
        ProvenanceTargetKind,
        fact_target_key,
    )

    rep = load_accepted_inputs(PREVIEW).oracle.representation
    claims: dict[tuple[str, ...], list[str]] = {}
    roles: dict[tuple[str, ...], list[str]] = {}
    for p in rep.provenance:
        if p.target_kind is ProvenanceTargetKind.FACT:
            claims.setdefault(tuple(p.target_key), []).append(p.span_id)
            roles.setdefault(tuple(p.target_key), []).append(p.role.value)
    facts, spans_of = [], {}
    tp_typed: dict[str, Any] = {}
    for comp in rep.components:
        fams = {type(f).FAMILY.value for f in comp.facts}
        for f in comp.facts:
            if type(f) is CreatedCreatureTurnFact:
                facts.append(
                    {
                        "record": comp.record_key,
                        "component": comp.semantic_key,
                        "turn": f.turn.value,
                        "ridden": f.controlled_while_ridden,
                        "incap": f.independent_after_incapacitated_creator,
                        "co_families": fams - {"created_creature_turn"},
                    }
                )
                key = fact_target_key(comp.record_key, comp.semantic_key, f)
                spans_of[comp.record_key] = claims.get(tuple(key), [])
                if comp.record_key == TP:
                    tp_typed = {
                        "component": comp.semantic_key,
                        "handling": comp.handling.value,
                        "applies_when": repr(comp.applies_when),
                        "options": repr(comp.options),
                        "fact_qualifiers": repr(comp.fact_qualifiers),
                        "claim_roles": roles.get(tuple(key), []),
                        "selector": bool(
                            comp.applies_when or comp.options or comp.fact_qualifiers
                        ),
                    }
    meta: dict[str, Any] = {
        "claim_spans": spans_of,
        "span_text": None,
        "tp_typed": tp_typed,
    }
    if inputs is not None:
        sys.path.insert(0, str(SCRIPTS))
        import common as c  # type: ignore[import-not-found]

        store, leaves = inputs / "rel/afterworlds.db", inputs / "rel/leaves.json"
        assert sha(store.read_bytes()) == c.STORE_SHA256, store
        assert sha(leaves.read_bytes()) == LEAVES_SHA256, leaves
        c.G1_WORK, c.STORE, c.LEAVES = store.parent, store, leaves
        texts = c.leaf_texts()
        spans = {
            s.span.span_id: s.span
            for path in sorted(PREVIEW.parent.glob("*-C11-PROPOSAL.json"))
            for s in load_proposal(path).proposed_spans
        }
        meta["span_text"] = {
            rec: [
                texts[spans[s].leaf_id][spans[s].char_start : spans[s].char_end]
                for s in sids
                if s in spans
            ]
            for rec, sids in spans_of.items()
        }
    return facts, meta


def span_findings(meta: dict[str, Any], routes: list[dict[str, Any]]) -> list[str]:
    out = []
    for r in routes:
        if not r["record_under_d1a"]:
            continue
        e, quote = r["effect"], r["source"]["quote"]
        k = len(meta["claim_spans"].get(e, []))
        if k != 1:
            out.append(f"provenance: {e} has {k} claims, want 1")
        if meta["span_text"] is None:
            continue
        texts = [norm(t) for t in meta["span_text"].get(e, [])]
        needles = [quote] + ([STEED_INCAP] if e == STEED else [])
        needles += ["acts on its Initiative", *SPLIT_SPAN] if e in SPLITS else []
        needles += list(TP_OBJECT) if e == TP else []
        for n in needles:
            if not any(norm(n) in t for t in texts):
                out.append(f"provenance: {e} span lacks {n!r}")
        for n in TP_EXCLUDED if e == TP else ():
            if any(norm(n) in t for t in texts):
                out.append(f"provenance: {e} span holds excluded {n!r}")
    return out


def span_controls(routes: list[dict[str, Any]]) -> dict[str, bool]:
    """Pure-string sensitivity of ``span_findings``: the baseline span text of
    each recorded effect is its cited source line (clean); each mutation must
    add a finding. Runs without a packet."""

    def line(file: str, n: int) -> str:
        return (SRC / file).read_text("utf-8").splitlines()[n - 1]

    recorded = [r for r in routes if r["record_under_d1a"]]
    claims = {r["effect"]: ["s"] for r in recorded}
    base = {
        r["effect"]: [line(r["source"]["file"], r["source"]["line"])] for r in recorded
    }
    assert not span_findings({"claim_spans": claims, "span_text": base}, routes)
    tp_obj, tp_cc = line("spells.md", 5674), line("spells.md", 5666)
    tp_co = line("spells.md", 5678)
    pud = "monsters.black_pudding.black_pudding"
    cases = {
        "tp_span_creature_into_creature": {TP: [tp_cc]},
        "tp_span_creature_into_object": {TP: [tp_co]},
        "tp_span_object_plus_creature_paragraphs": {TP: [tp_obj + " " + tp_cc]},
        "tp_span_quote_without_object_heading": {
            TP: ["In combat, it takes its turns immediately after yours"]
        },
        "split_span_quote_only": {
            pud: ["Each new pudding is one size smaller and acts on its Initiative."]
        },
        "steed_span_without_incap_branch": {STEED: [base[STEED][0].split("If you")[0]]},
    }
    return {
        k: bool(
            span_findings({"claim_spans": claims, "span_text": {**base, **v}}, routes)
        )
        for k, v in cases.items()
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path)
    args = parser.parse_args()
    corr_bytes = git("show", f"{PIN_COMMIT}:{CORR_REL}")
    routes = json.loads(corr_bytes)["entry_routes"]
    want = expected(routes)
    unrecorded = {r["effect"] for r in routes if not r["record_under_d1a"]} - set(want)
    findings = source_findings(routes)
    table, scenario_findings = scenarios(want)
    findings += scenario_findings
    src_controls = source_controls(routes)
    findings += [
        f"control: source control {k} not caught"
        for k, v in src_controls.items()
        if not v
    ]
    sp_controls = span_controls(routes)
    findings += [
        f"control: span control {k} not caught" for k, v in sp_controls.items() if not v
    ]

    present = PREVIEW.exists()
    synthetic = [
        {
            "record": e,
            "component": "synthetic",
            "turn": v[0],
            "ridden": v[1],
            "incap": v[2],
            "co_families": set(),
        }
        for e, v in want.items()
    ]
    assert not packet_findings(synthetic, want, unrecorded)
    meta: dict[str, Any] = {}
    facts: list[Fact] = []
    packet_clean = False
    baseline = synthetic
    if present:
        facts, meta = load_packet(args.inputs)
        own = packet_findings(facts, want, unrecorded) + span_findings(meta, routes)
        findings += own
        packet_clean = not own
        baseline = facts if packet_clean else synthetic
    # A control is caught only by a finding the unmutated baseline lacks.
    controls = {
        k: packet_findings(fn(baseline), want, unrecorded)
        for k, fn in NEGATIVE_CONTROLS.items()
    }
    findings += [f"control: {k} not caught" for k, v in controls.items() if not v]
    limitations = []
    tp_typed = meta.get("tp_typed")
    if not present:
        limitations.append("packet not verified: preview absent (pending)")
    elif not tp_typed:
        findings.append("packet: True Polymorph typed component not found")
    elif not tp_typed["selector"]:
        limitations.append(
            "True Polymorph: the fact sits on component "
            f"{tp_typed['component']!r} with no typed selector (applies_when, "
            "options, fact_qualifiers all empty). Object-into-Creature-only scope, "
            "and exclusion of existing-creature transformations, rest on the "
            "claimed provenance span and the fact contract ('creatures this "
            "effect brings into play'), not on typed data."
        )
    if present and not meta.get("span_text"):
        limitations.append("span text not checked: run with --inputs")
    status = "FINDINGS" if findings else ("PASS" if present else "PREVIEW PENDING")
    if status == "PASS" and limitations:
        status = "PASS WITH LIMITATIONS (see limitations)"
    # The packet's own facts, resolved by this script's resolver.
    seen = {f["record"]: (f["turn"], f["ridden"], f["incap"]) for f in facts}
    packet_table = {
        e: (
            {
                f"ridden={r},incap={i}": resolve(seen[e], ridden=r, incap=i)
                for r in (False, True)
                for i in (False, True)
            }
            if e in seen
            else "absent"
        )
        for e in sorted(want)
    }

    evidence = {
        "label": "REVIEW ONLY - created-creature turn placement verification; "
        "not an Owner acceptance",
        "status": status,
        "verifier_sha256": sha(Path(__file__).read_bytes()),
        "head": git("rev-parse", "HEAD").decode().strip(),
        "correspondence": {
            "commit": PIN_COMMIT,
            "blob": git("rev-parse", f"{PIN_COMMIT}:{CORR_REL}").decode().strip(),
            "sha256": sha(corr_bytes),
            "working_tree_identical": (REPO / CORR_REL).read_bytes() == corr_bytes,
        },
        "owner_split_decision": OWNER_SPLIT,
        "true_polymorph_typed_component": tp_typed or "preview absent",
        "limitations": limitations,
        "preview": {
            "path": PREVIEW.relative_to(REPO).as_posix(),
            "sha256": sha(PREVIEW.read_bytes()) if present else "absent",
            "span_text_checked": bool(meta.get("span_text")),
        },
        "expected_19": {e: list(v) for e, v in sorted(want.items())},
        "observed_in_packet": sorted(
            [f["record"], f["component"], f["turn"], f["ridden"], f["incap"]]
            for f in facts
        ),
        "packet_scenarios": packet_table if present else "preview absent",
        "expected_scenarios (from expected table, not packet evidence)": table,
        "negative_controls": {
            "run_on": (
                "packet"
                if packet_clean
                else "synthetic expected set "
                "(checker sensitivity only, not packet evidence)"
            ),
            "packet": {k: v[:2] for k, v in controls.items()},
            "source": src_controls,
            "span_text (pure-string, runs without packet)": sp_controls,
        },
        "findings": findings,
    }
    EVIDENCE.write_text(
        json.dumps(evidence, indent=1, sort_keys=True, default=sorted) + "\n",
        "utf-8",
        newline="\n",
    )
    print(
        status,
        f"{len(findings)} findings,",
        len(controls) + len(src_controls) + len(sp_controls),
        "controls",
    )
    for f in findings:
        print(" -", f)
    for x in limitations:
        print(" limitation:", x)
    if not present:
        print("Packet not built:", PREVIEW.relative_to(REPO).as_posix())
    return 1 if findings else (0 if present else 2)


if __name__ == "__main__":
    sys.exit(main())
