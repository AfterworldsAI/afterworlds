"""CRD Issue 15d (#231 M2) -- companion verifier of a C28 native raw report.

REVIEW MATERIAL ONLY: not an Owner acceptance, recording, publication or
activation. It does NOT rerun the materialization; ``build_c28_preview.py``
(pinned, imported unchanged) and its raw report, preview and proposals are
only read.

Why it exists. The full inc13 run wrote ``preview/c28-preview.unasserted.json``
and then failed two of the builder's own assertions:

* ``assert_native``: six ``{family}_dropped`` variants had no finding holding
  the needle "requires fact family …, which the component does not carry". Each
  of those six components holds a second fact of that family, so dropping one
  fact leaves the family carried. Native validation did refuse each (1-2
  findings); the needle was wrong, not the validator.
* ``assert_selection``: 124 records changed ``component_schema_id``; the
  builder expected all 129 touched records. The other five
  (glossary.blinded, deafened, frightened, grappled, help) gain only fact
  qualifiers, which ``component_schema_id`` does not hash.

What it does (``--inputs``, private mode; the evidence mode):

1. Integrity. The raw report's SHA-256 is pinned (or given), and it must name
   this builder's SHA-256, the preview's bytes, the schema, every pin, the
   sandbox proof, the committed oracles and the selector files as they are now.
   The 12 source proposals and the 12 C28 proposals must match their digests
   and identities. The private store and leaves must match their pins.
2. Every original assertion, re-run on the raw report with the builder's own
   functions: ``assert_control``, ``assert_preserved``, ``assert_older``,
   ``assert_native``, ``assert_selection`` and the final top-level checks.
   The only substitutions are the two below. Each is proven here, never
   assumed:
   * the six failed variants are recomputed natively (validate_candidate on the
     pinned preview, against the bound corpus). The finding set must equal
     exactly: the dropped fact's own claim, ``provenance fact[record,
     component, fact_key]: claim for an undeclared element``, plus, where the
     dropped fact was the family's only reading of a span, the exact
     "requires fact family … read from [spans]" finding of each such
     expected rule. A true whole-family drop of each component is added too,
     which must hold the original needle and every dropped fact's own claim
     finding. The other 408 variants are taken from the raw report unchanged
     and must each still hold their needle;
   * the selection's changed-records list is checked as two exact sets over
     ALL effective records: component_schema_id changed on exactly the 124
     fact records, and the fact qualifiers (direct and option scope, with
     their applicability) are C27's 12 unchanged plus exactly the candidate's
     16 on its 14 entries, while every component and option applicability is
     unchanged. Their union must be exactly the 129 touched records.
3. Emits a distinct supplement: first unasserted
   (``preview/c28-supplement-<report12>.unasserted.json``), then, after every
   assertion, write-once ``reports/c28-supplement-<report12>.json``. Neither is
   the builder's asserted report, and neither claims to be.

Without ``--inputs`` it is a store-free DIAGNOSTIC: everything except the six
native recomputations. It writes nothing and exits 3 ("private mode
required").

    python -I review-15d-m2/native-c28/verify_c28_report.py \\
        --sandbox SANDBOX --candidate-dir CAND [--inputs PRIVATE_DIR] \\
        --proposal BATCH=PATH ... [--report RAW --report-sha256 HEX]
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import importlib.util
import json
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
BUILDER = HERE / "build_c28_preview.py"
sys.dont_write_bytecode = True

#: The builder that produced the raw report, byte for byte.
BUILDER_SHA256 = "1dfa893ecb8547c87ecdc10687de7cf69d64256d4419619c6a2aac8951767b0e"  # noqa: E501  # pragma: allowlist secret
#: The prior raw report (full frozen-inc13 run at f13b049b) and its preview.
PRIOR_REPORT = HERE / "preview/c28-preview.unasserted.json"
PRIOR_REPORT_SHA256 = "a7a86bb84366918b313b0aa57f272eff92d1be0c27bd56a2782d65375b7ac5c4"  # noqa: E501  # pragma: allowlist secret
PRIOR_PREVIEW_SHA256 = "e5bc63b33351ddecbce218e8370f0e270ea6cb8ea8cf8c03d1208d38293c0582"  # noqa: E501  # pragma: allowlist secret
#: The variants whose needle cannot hold: a second fact of the family stays.
SIX = (
    "ancestry_benefit_dropped",
    "flight_rule_dropped",
    "grapple_rule_dropped",
    "item_check_dropped",
    "perception_rule_dropped",
    "rest_benefit_dropped",
)
#: Records gaining only fact qualifiers: their component_schema_id is unchanged.
QUALIFIER_ONLY_RECORDS = (
    "glossary.blinded",
    "glossary.deafened",
    "glossary.frightened",
    "glossary.grappled",
    "glossary.help",
)
LABEL = (
    "SUPPLEMENT - companion verification of the C28 SIMULATION raw report; "
    "not the builder's asserted report, not an Owner acceptance"
)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--sandbox", type=Path, required=True)
    p.add_argument("--candidate-dir", type=Path, required=True)
    p.add_argument("--inputs", type=Path)
    p.add_argument("--proposal", action="append", default=[])
    p.add_argument("--report", type=Path, default=PRIOR_REPORT)
    p.add_argument("--report-sha256")
    a = p.parse_args()
    if a.report.resolve() != PRIOR_REPORT.resolve() and not a.report_sha256:
        raise SystemExit("a fresh --report needs its --report-sha256")
    return a


ARGS = args()
assert sha(BUILDER.read_bytes()) == BUILDER_SHA256, "builder bytes changed"
# The builder reads --sandbox and --candidate-dir from argv at import.
sys.argv = [
    str(BUILDER),
    "--sandbox",
    str(ARGS.sandbox),
    "--candidate-dir",
    str(ARGS.candidate_dir),
]
_spec = importlib.util.spec_from_file_location("build_c28_preview", BUILDER)
assert _spec and _spec.loader
b: Any = importlib.util.module_from_spec(_spec)
sys.modules["build_c28_preview"] = b
_spec.loader.exec_module(b)


# ---------------------------------------------------------------------------
# 1. Integrity
# ---------------------------------------------------------------------------


def integrity(report: dict[str, Any], raw: bytes, preview_sha: str) -> dict[str, Any]:
    paths = b.parse_proposals(ARGS.proposal)
    sandboxed = b.sandbox_proof()
    out = {
        "report_sha256": sha(raw),
        "label_is_the_builders": report["label"]
        == "SIMULATION - review-only native preview; not an Owner acceptance",
        "builder_sha256_is_this_builder": report["builder_sha256"] == BUILDER_SHA256,
        "candidate_id": report["candidate_id"] == b.CANDIDATE["candidate_id"],
        "preview_sha256": preview_sha,
        "preview_is_the_reports": report["preview_sha256"] == preview_sha
        and report["preview_bytes"] == b.PREVIEW.stat().st_size
        and report["preview_file"] == b.PREVIEW.name,
        "schema_is_40": report["schema"] == list(b.SCHEMA),
        "base_is_recorded_c27": report["base"]
        == {
            "file": b.SUCCESSOR.name,
            "sha256": b.BASE_SHA256,
            "oracle_identity": b.BASE_ORACLE_IDENTITY,
            "projection": b.BASE_PROJECTION,
            "schema": list(b.BASE_SCHEMA),
        },
        "pins_are_the_builders_and_hold_now": report["pins"]
        == {p.relative_to(b.REPO).as_posix(): d for p, d in sorted(b.PINS.items())}
        and all(sha(p.read_bytes()) == d for p, d in b.PINS.items()),
        "sandbox_equals_the_reports": sandboxed == report["sandbox"],
        "committed_oracles_equal_the_reports": b.oracle_files()
        == report["committed_oracle_files"],
        "selector_files_equal_the_reports": {
            f: b.sha((b.SANDBOX / f).read_bytes()) for f in b.SELECTOR_FILES
        }
        == report["selection"]["selector_files_sha256"],
        "store_pins_are_the_reports": report["private_inputs"]["store_sha256"]
        == b.c.STORE_SHA256
        and report["private_inputs"]["leaves_sha256"] == b.STORE_LEAVES_SHA256,
        "source_proposals_are_the_reports": report["private_inputs"][
            "accepted_proposals"
        ]
        == {
            batch: {
                "file": paths[batch].name,
                "rendered_sha256": v[0],
                "proposal_identity": v[1],
                "declared_schema": v[2],
            }
            for batch, v in b.ACCEPTED.items()
        },
        "touched_batches": report["touched_batches"] == list(b.ACCEPTED),
    }
    c28 = {}
    for batch, row in report["batches"].items():
        path = b.PREVIEW.parent / f"{batch}-C28-PROPOSAL.json"
        data = path.read_bytes()
        c28[batch] = (
            sha(data) == row["rendered_proposal_sha256"]
            and len(data) == row["rendered_proposal_bytes"]
            and b.proposal_identity(b.load_proposal(path)) == row["proposal_identity"]
        )
    out["c28_proposals_match"] = c28
    assert all(v is True for v in out.values() if isinstance(v, bool)), out
    assert set(c28) == set(b.ACCEPTED) and all(c28.values()), c28
    return out


# ---------------------------------------------------------------------------
# 2a. The six variants, recomputed natively with their exact expected findings
# ---------------------------------------------------------------------------


def family_of(fact: Any) -> str:
    family: str = b.fact_payload(fact)["family"]
    return family


def first_fact(family: str) -> tuple[tuple[str, str], Any]:
    """The fact ``malformed()`` drops: the candidate's first of the family."""
    row = next(f for f in b.CANDIDATE["facts"] if f["fact"]["family"] == family)
    return (row["record_key"], row["component_key"]), b.fact_from_payload(row["fact"])


def component_of(rep: Any, key: tuple[str, str]) -> Any:
    (x,) = [x for x in rep.components if (x.record_key, x.semantic_key) == key]
    return x


def family_targets(rep: Any, key: tuple[str, str], family: str) -> set[tuple[str, ...]]:
    x = component_of(rep, key)
    owned = [("", f) for f in x.facts] + [
        (o.semantic_key, f) for o in x.options for f in o.facts
    ]
    return {
        tuple(b.fact_target_key(*key, f, opt))
        for opt, f in owned
        if family_of(f) == family
    }


def expected_findings(
    candidate: Any, bad: Any, key: tuple[str, str], family: str, dropped: list[Any]
) -> tuple[set[str], set[str]]:
    """(dangling-claim findings, rule findings) native validation must state for
    *bad*: one claim per dropped fact, then each expected rule of the family on
    the component, by validation's own two wordings."""
    claims = {
        f"provenance {b.ProvenanceTargetKind.FACT.value}"
        f"{list(b.fact_target_key(*key, f))}: claim for an undeclared element"
        for f in dropped
    }
    keys = family_targets(bad, key, family)
    claimed = {
        x.span_id
        for x in bad.provenance
        if x.target_kind is b.ProvenanceTargetKind.FACT and tuple(x.target_key) in keys
    }
    rules = set()
    for unit in candidate.review_units:
        for rule in unit.expected_rules:
            if (rule.record_key, rule.component_key, rule.fact_family) != (
                *key,
                family,
            ):
                continue
            tag = f"review unit {unit.unit_id}: expected rule {key[0]}/{key[1]}"
            if not keys:
                rules.add(
                    f"{tag} requires fact family {family!r}, which the component "
                    "does not carry"
                )
            elif unread := sorted(set(rule.source_span_ids) - claimed):
                rules.add(
                    f"{tag} requires fact family {family!r} read from {unread}, and "
                    "the component carries no fact of that family read from there"
                )
    return claims, rules


def recompute_six(report: dict[str, Any]) -> dict[str, Any]:
    """Native validation of the six one-fact drops (the builder's own editors)
    and of a whole-family drop of each, on the pinned preview."""
    variants = b.malformed()
    out: dict[str, Any] = {}
    with b.c.private_store() as db:
        engine = b.create_engine(f"sqlite:///{db}")
        try:
            b.Base.metadata.create_all(engine)
            with b.create_session_factory(engine)() as s:
                back = b.load_accepted_inputs(b.PREVIEW)
                bind = back.oracle.binding
                corpus = b.load_bound_corpus(s, bind.package_uuid, bind.release_version)
                candidate = b.candidate_from_accepted_inputs(back)
                base_findings = list(b.validate_candidate(candidate, corpus))
                out["preview_findings"] = base_findings
                assert base_findings == [], base_findings[:5]
                rep = candidate.representation
                for name in SIX:
                    family = name.removesuffix("_dropped")
                    key, fact = first_fact(family)
                    editor, needle, _ = variants[name]
                    assert needle == b._drop_needle(family), name
                    row: dict[str, Any] = {"component": "/".join(key)}
                    for mode, edit, dropped in (
                        ("one_fact", editor, [fact]),
                        (
                            "whole_family",
                            b._drop(key, lambda f, fm=family: family_of(f) == fm),
                            [
                                f
                                for f in component_of(rep, key).all_facts()
                                if family_of(f) == family
                            ],
                        ),
                    ):
                        bad = dataclasses.replace(candidate, representation=edit(rep))
                        found = list(b.validate_candidate(bad, corpus))
                        claims, rules = expected_findings(
                            candidate, bad.representation, key, family, dropped
                        )
                        print("recomputed", name, mode, len(found), flush=True)
                        row[mode] = {
                            "facts_dropped": len(dropped),
                            "family_facts_left": len(
                                family_targets(bad.representation, key, family)
                            ),
                            "findings": found,
                            "expected_claim_findings": sorted(claims),
                            "expected_rule_findings": sorted(rules),
                            "original_needle_held": any(
                                b._holds(x, needle) for x in found
                            ),
                        }
                    out[name] = row
        finally:
            engine.dispose()
    return out


def assert_six(six: dict[str, Any]) -> None:
    for name in SIX:
        one, whole = six[name]["one_fact"], six[name]["whole_family"]
        # One fact: exactly its own claim plus each span it alone read; the
        # family is still carried, so the original needle cannot hold.
        assert one["facts_dropped"] == 1 and one["family_facts_left"] >= 1, name
        assert sorted(one["findings"]) == sorted(
            one["expected_claim_findings"] + one["expected_rule_findings"]
        ), (name, one)
        assert not one["original_needle_held"], name
        # Whole family: the original needle and every dropped fact's claim.
        assert whole["family_facts_left"] == 0 and whole["facts_dropped"] >= 2, name
        assert whole["original_needle_held"], (name, whole["findings"])
        assert set(whole["expected_claim_findings"]) <= set(whole["findings"]), name
        assert set(whole["expected_rule_findings"]) <= set(whole["findings"]), name


# ---------------------------------------------------------------------------
# 2b. Selection: changed components and qualifiers as exact sets
# ---------------------------------------------------------------------------


def selection_sets(report: dict[str, Any]) -> dict[str, Any]:
    """Over ALL effective records of recorded C27 and of the preview."""
    sys.path.insert(0, str(b.REPO))
    from afterworlds.pipeline.rpg.capability import CERTIFIED_RELEASE
    from afterworlds.services.dnd5e_state.authority import component_schema_id
    from tests.services.dnd5e_state.builders import index_for

    selected = b.committed_inputs_for(str(CERTIFIED_RELEASE[0]), CERTIFIED_RELEASE[1])
    back = b.load_accepted_inputs(b.PREVIEW)
    old, new = index_for(selected), index_for(back)

    def qualifiers(index: Any) -> set[tuple[str, ...]]:
        out: set[tuple[str, ...]] = set()
        for rk, r in index.records.items():
            for comp in r.components:
                scoped = [("", f) for f in comp.facts] + [
                    (o.semantic_key, f) for o in comp.options for f in o.facts
                ]
                for opt, f in scoped:
                    if f.qualifier is not None:
                        out.add(
                            (
                                rk,
                                comp.semantic_key,
                                f.fact_key,
                                opt,
                                b.canon(
                                    b.applicability_payload(f.qualifier.applies_when)
                                ),
                            )
                        )
        return out

    def applicability(index: Any) -> dict[str, str | None]:
        out: dict[str, str | None] = {}
        for rk, r in index.records.items():
            for comp in r.components:
                for opt, aw in [("", comp.applies_when)] + [
                    (o.semantic_key, o.applies_when) for o in comp.options
                ]:
                    out[f"{rk}/{comp.semantic_key}:{opt}"] = (
                        None if aw is None else b.canon(b.applicability_payload(aw))
                    )
        return out

    schema_changed = sorted(
        k
        for k, r in new.records.items()
        if any(
            (x := old.component(k, comp.semantic_key)) is None
            or component_schema_id(x) != component_schema_id(comp)
            for comp in r.components
        )
    )
    q_old, q_new = qualifiers(old), qualifiers(new)
    want = {
        (*t[:4], b.canon(q["applies_when"]))
        for q in b.CANDIDATE["fact_qualifiers"]
        for t in b.qualifier_targets(q)
    }
    fact_records = sorted({f["record_key"] for f in b.CANDIDATE["facts"]})
    q_records = sorted({t[0] for t in q_new - q_old})
    return {
        "schema_id_changed_records": schema_changed,
        "schema_id_changed_equals_the_reports": schema_changed
        == report["selection"]["records_with_changed_components"],
        "schema_id_changed_are_exactly_the_fact_records": schema_changed
        == fact_records,
        "qualifiers_before_after": [len(q_old), len(q_new)],
        "old_qualifiers_all_kept": q_old <= q_new,
        "added_qualifiers_are_exactly_the_candidates": q_new - q_old == want,
        "added_qualifier_facts_and_entries": [
            len(q_new - q_old),
            len(b.CANDIDATE["fact_qualifiers"]),
        ],
        "applicability_unchanged_on_every_component_and_option": applicability(old)
        == applicability(new),
        "qualifier_records": q_records,
        "qualifier_only_records": sorted(set(q_records) - set(fact_records)),
        "union": sorted(set(schema_changed) | set(q_records)),
    }


def assert_sets(s: dict[str, Any], report: dict[str, Any]) -> None:
    assert s["schema_id_changed_equals_the_reports"]
    assert s["schema_id_changed_are_exactly_the_fact_records"]
    assert len(s["schema_id_changed_records"]) == 124
    # Recorded C27's 12, unchanged, beside the candidate's 16 on 14 entries.
    pres = report["preservation"]["file.components.qualifiers_before_after"]
    assert s["qualifiers_before_after"] == pres == [12, 28], (s, pres)
    assert (
        s["old_qualifiers_all_kept"]
        and s["added_qualifiers_are_exactly_the_candidates"]
    )
    assert s["added_qualifier_facts_and_entries"] == [16, 14]
    assert s["applicability_unchanged_on_every_component_and_option"]
    assert s["qualifier_only_records"] == list(QUALIFIER_ONLY_RECORDS)
    assert s["union"] == b.TOUCHED_RECORDS and len(s["union"]) == 129


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------


def main() -> None:
    t0 = time.monotonic()
    assert ARGS.sandbox.resolve() == b.SANDBOX
    raw = ARGS.report.read_bytes()
    want_raw = ARGS.report_sha256 or PRIOR_REPORT_SHA256
    assert sha(raw) == want_raw, f"raw report is {sha(raw)}, not {want_raw}"
    report = json.loads(raw)
    preview_sha = sha(b.PREVIEW.read_bytes())
    if ARGS.report.resolve() == PRIOR_REPORT.resolve():
        assert preview_sha == PRIOR_PREVIEW_SHA256, preview_sha
    if ARGS.inputs is not None:
        b.private_store(ARGS.inputs)
    # The builder's own binding, in its own order.
    b.bind_candidate(b.C28)
    leads = b.bind_spans()
    assert all(v for v in leads.values() if isinstance(v, bool)), leads
    base = b.load_accepted_inputs(b.SUCCESSOR)
    assert b.oracle_identity(base.oracle) == b.BASE_ORACLE_IDENTITY
    b.anchored(base)
    paths = b.parse_proposals(ARGS.proposal)
    accepted, _ = b.proposals(paths, require_all=True)
    checks = integrity(report, raw, preview_sha)
    assert b.derived_batches() == report["batch_derivation"]
    assert b.sweep() == report["sweep"]
    print("integrity", round(time.monotonic() - t0), "s", flush=True)

    # The six first: ``selection``'s imports register ORM tables that
    # ``create_all`` refuses (as in the builder's own order).
    six = recompute_six(report) if ARGS.inputs is not None else None
    print("six", round(time.monotonic() - t0), "s", flush=True)
    sets = selection_sets(report)
    print("selection sets", round(time.monotonic() - t0), "s", flush=True)

    nat = report["native"]
    kept = {k: v for k, v in nat["malformed_variants"].items() if k not in SIX}
    out = {
        "label": LABEL,
        "verifier_sha256": sha(Path(__file__).read_bytes()),
        "builder_sha256": BUILDER_SHA256,
        "raw_report": {"file": ARGS.report.name, "sha256": sha(raw)},
        "preview": {"file": b.PREVIEW.name, "sha256": preview_sha},
        "checkout_of_the_raw_report": report["checkout"]["head"],
        "integrity": checks,
        "raw_failed_variants": sorted(
            k for k, v in nat["malformed_variants"].items() if not v["refused_for"]
        ),
        "variants_kept_from_the_raw_report": len(kept),
        "variants_kept_digest": sha(b.canon(kept).encode()),
        "six_recomputed": six,
        "selection_sets": sets,
        "private_inputs": (
            {
                "store_sha256": b.c.STORE_SHA256,
                "leaves_sha256": b.STORE_LEAVES_SHA256,
            }
            if ARGS.inputs is not None
            else None
        ),
    }
    text = json.dumps(out, indent=1, sort_keys=True, default=str) + "\n"
    for private in (ARGS.inputs, ARGS.sandbox, b.REPO, *paths.values()):
        if private is not None and (
            private.resolve().as_posix() in text or str(private.resolve()) in text
        ):
            raise AssertionError("a private or absolute path reached the supplement")
    tag = sha(raw)[:12]
    if ARGS.inputs is not None:
        unasserted = b.PREVIEW.parent / f"c28-supplement-{tag}.unasserted.json"
        unasserted.write_text(text, "utf-8", newline="\n")

    # Every original assertion, by the builder's own functions.
    assert out["raw_failed_variants"] == sorted(SIX) or (
        ARGS.report.resolve() != PRIOR_REPORT.resolve()
        and set(out["raw_failed_variants"]) <= set(SIX)
    ), out["raw_failed_variants"]
    assert len(kept) == len(b.malformed()) - len(SIX) == 408 and all(
        v["refused_for"] for v in kept.values()
    )
    b.assert_control(report["replay_control"])
    b.assert_preserved(report["preservation"])
    b.assert_older(report["older_schemas"], accepted)
    assert_sets(sets, report)
    # Original assert_selection, its last line read as the union proven above.
    b.assert_selection(
        {**report["selection"], "records_with_changed_components": sets["union"]}
    )
    assert report["sandbox_unchanged_by_run"]
    assert report["pins_after"] and report["committed_oracle_files_unchanged_by_run"]
    assert report["selector_files_unchanged_by_run"]
    assert report["lifts"] == [*(lf.lift_id for lf in base.lifts), b.LIFT_ID]
    if six is None:
        print(text[:4000])
        print(
            "STORE-FREE DIAGNOSTIC: every check passed except the six native "
            "recomputations, which need --inputs. Nothing written.",
            round(time.monotonic() - t0),
            "s",
        )
        sys.exit(3)
    assert_six(six)
    # Original assert_native, the six read from their native recomputation:
    # each one-fact drop refused for its exact expected findings.
    b.assert_native(
        {
            **nat,
            "malformed_variants": {
                **nat["malformed_variants"],
                **{
                    name: {
                        "findings": len(six[name]["one_fact"]["findings"]),
                        "refused_for": six[name]["one_fact"]["findings"][:3],
                    }
                    for name in SIX
                },
            },
        }
    )
    final = HERE / f"reports/c28-supplement-{tag}.json"
    print("supplement", b.emit(final, text.encode("utf-8")), sha(text.encode("utf-8")))
    print("ALL SUPPLEMENT PROOFS PASSED", round(time.monotonic() - t0), "s")


if __name__ == "__main__":
    main()
