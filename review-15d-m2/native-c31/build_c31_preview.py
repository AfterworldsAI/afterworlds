"""CRD Issue 15d (#231 M2) -- native SIMULATED preview of raw candidate C31
(ending a turn in another creature's space, playing-the-game.md:1015).

REVIEW MATERIAL ONLY: not an Owner acceptance, recording, publication or
activation; never writes ``src/``. Run from the checkout root:

    venv/Scripts/python.exe -I review-15d-m2/native-c31/build_c31_preview.py SANDBOX
    venv/Scripts/python.exe -I review-15d-m2/native-c31/build_c31_preview.py SANDBOX \
        --inputs PRIVATE_DIR

``SANDBOX`` is first re-proved identical to a fresh ``export(REV) +
schema43.patch`` (``sandbox.py``). One accepted component changes, so one
batch moves: ``combat-damage-breaking``'s accepted proposal (the C28 render,
held to its digest and to C30's anchor) gains the component's applicability,
one fact qualifier and that qualifier's one contextual claim, is redeclared at
schema 43, and replaces its batch by the library's own excise ->
``accept_proposal`` chain with SIMULATED evidence (the C28/C29 method,
``review-15d-m2/native-c29/BUILD.md``). Nothing else is added.

Store-free (default): pins, sandbox, base, lift, render, the untouched
replay (must give back C30 lifted), the edit, the chain, round trip,
identities, component-level validation of the whole release, the malformed
and schema controls, and adapter selection on C30 and C31. Writes the
git-ignored ``preview/`` and ``reports/c31-preview.json`` (``--inputs`` also
adds ``native``). ``--inputs PRIVATE_DIR`` (a read-only copy holding
``rel/afterworlds.db`` and ``rel/leaves.json``) adds what needs the corpus:
the span text, native ``validate_candidate`` of the preview and of each
control, persistence and reconstruction, and the publication gate.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any
from uuid import UUID

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SCRIPTS = REPO / ".claude/review-notes/issue-15b-c9-native/scripts"
SCRIPT_PINS = {
    "common.py": "20761dc0f9e13007cbb7270dae6fad7ba6d122899aa2e30ea03e0153369d9b07",  # noqa: E501  # pragma: allowlist secret
    "excise.py": "80a177b3787ba563156bf7994759729c91af8fe699a429ce9ec2fbe29f0162a3",  # noqa: E501  # pragma: allowlist secret
}
CAND = HERE / "candidate/c31.json"
CANDIDATE_SHA256 = "f77d9e61279436fc7a6efe6fd8f2e3252705e79d7c868db49df36146cf726b88"  # noqa: E501  # pragma: allowlist secret
STORE_LEAVES_SHA256 = "700b502bfd8091350677eb2ff8fe9263839829dc73638e0180ec2207c0f542f7"  # pragma: allowlist secret  # noqa: E501
PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c31-PREVIEW.json"
PROPOSAL_OUT = HERE / "preview/combat-damage-breaking-C31-PROPOSAL.json"
REPORT = HERE / "reports/c31-preview.json"
SIMULATED_AT = "2026-12-31T00:00:00Z"
SIMULATED_RULE = (
    "SIMULATION ONLY - CRD Issue 15d C31 native preview; not an Owner "
    "acceptance or authorization"
)
ORIGIN = (
    "CRD Issue 15d C31 native preview (review only): the accepted {batch} "
    "proposal {identity} with the C31 trigger and size exception, at schema 43"
)
PRIOR_LIFT_ID = "5d-lift-schema-41-to-42"
COLLECTIONS = (
    "records",
    "components",
    "prose_bindings",
    "relationships",
    "references",
    "provenance",
)
sys.dont_write_bytecode = True

_spec = importlib.util.spec_from_file_location("c31_sandbox", HERE / "sandbox.py")
assert _spec and _spec.loader
sb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sb)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canon(x: Any) -> str:
    return json.dumps(x, sort_keys=True, separators=(",", ":"))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("sandbox", type=Path)
    ap.add_argument("--inputs", type=Path)
    args = ap.parse_args()
    sandbox = args.sandbox.resolve()
    assert "afterworlds" not in sys.modules
    proof = sb.check(sandbox)
    sys.path.insert(0, str(sandbox))
    import afterworlds

    assert Path(afterworlds.__file__).resolve().is_relative_to(sandbox)
    for name, digest in SCRIPT_PINS.items():
        assert sha((SCRIPTS / name).read_bytes()) == digest, name
    sys.path.insert(0, str(SCRIPTS))
    import common as c
    from excise import excise

    assert Path(afterworlds.__file__).resolve().is_relative_to(sandbox)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    E = Env(c, excise)
    report = E.run(proof, args.inputs)
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text(json.dumps(report, indent=1, sort_keys=True) + "\n", "utf-8")
    print(json.dumps(report["summary"], indent=1, sort_keys=True))


class Env:
    """The sandbox's library, imported once ``main`` has bound the package."""

    def __init__(self, c: Any, excise: Any) -> None:
        from afterworlds.ingestion.mechanical import representation as rep
        from afterworlds.ingestion.mechanical import schema_lift as sl
        from afterworlds.ingestion.mechanical.acceptance import accept_proposal
        from afterworlds.ingestion.mechanical.authoring import render
        from afterworlds.ingestion.mechanical.oracle import (
            COMMITTED_ORACLE_DIR,
            SUPERSEDED_ORACLE_SHA256,
            candidate_from_accepted_inputs,
            committed_inputs_for,
            load_accepted_inputs,
            oracle_identity,
            serialize_accepted_inputs,
        )
        from afterworlds.ingestion.mechanical.projection import (
            applicability_payload,
            identify_projection,
            validate_schema_binding,
        )
        from afterworlds.ingestion.mechanical.proposal import (
            load_proposal,
            proposal_identity,
        )
        from afterworlds.ingestion.mechanical.validation import (
            _validate_components,
            _validate_feature_effects,
        )

        self.c, self.excise, self.rep, self.sl = c, excise, rep, sl
        self.accept_proposal = accept_proposal
        self.ORACLES = COMMITTED_ORACLE_DIR
        self.SUPERSEDED = SUPERSEDED_ORACLE_SHA256
        self.candidate_from = candidate_from_accepted_inputs
        self.committed_inputs_for = committed_inputs_for
        self.load = load_accepted_inputs
        self.oracle_identity = oracle_identity
        self.serialize = serialize_accepted_inputs
        self.applicability_payload = applicability_payload
        self.identify = identify_projection
        self.validate_schema_binding = validate_schema_binding
        self.load_proposal = load_proposal
        self.proposal_identity = proposal_identity
        self.render = render
        self.offline_findings = lambda d: [
            *_validate_feature_effects(d),
            *_validate_components(d),
        ]
        raw = CAND.read_bytes()
        assert sha(raw) == CANDIDATE_SHA256, "candidate moved"
        self.cand = json.loads(raw)
        self.cand_sha = sha(raw)
        self.key = (
            self.cand["component"]["record_key"],
            self.cand["component"]["component_key"],
        )
        self.schema = tuple(self.cand["schema_delta"]["schema"])
        self.base_schema = tuple(self.cand["base"]["schema"])

    # -- the edit --------------------------------------------------------

    def trigger(self, **edit: Any) -> Any:
        r = self.rep
        return r.Applicability(
            kind=r.ApplicabilityKind.ENDS_TURN_IN_OCCUPIED_SPACE, **edit
        )

    def exception(self, **edit: Any) -> Any:
        r = self.rep
        tiny = r.SizeComparison(
            measured=r.ParticipantRole.SUBJECT, category=r.CreatureSize.TINY
        )
        larger = r.SizeComparison(
            measured=r.ParticipantRole.SUBJECT,
            relation=r.SizeRelation.LARGER,
            at_least=1,
            reference=r.ParticipantRole.COUNTERPART,
        )
        fields = {"any_of": (tiny, larger), "negated": True, **edit}
        return r.Applicability(kind=r.ApplicabilityKind.SIZE_COMPARISON, **fields)

    def edited(self, comp: Any, applies: Any, exception: Any) -> Any:
        (prone,) = comp.facts
        q = self.rep.FactQualifier(
            fact_key=self.rep.fact_key(prone), applies_when=exception
        )
        return dataclasses.replace(comp, applies_when=applies, fact_qualifiers=(q,))

    def claim(self, comp: Any) -> Any:
        r = self.rep
        (prone,) = comp.facts
        return r.ProvenanceClaim(
            r.ProvenanceTargetKind.FACT_QUALIFIER,
            r.fact_qualifier_target_key(*self.key, r.fact_key(prone), ""),
            self.cand["component"]["span_id"],
            r.ProvenanceRole.CONTEXTUAL,
        )

    def with_component(self, draft: Any, fn: Any) -> Any:
        comps = tuple(
            fn(x) if (x.record_key, x.semantic_key) == self.key else x
            for x in draft.components
        )
        return dataclasses.replace(draft, components=comps)

    def component(self, draft: Any) -> Any:
        (x,) = [
            x for x in draft.components if (x.record_key, x.semantic_key) == self.key
        ]
        return x

    # -- the chain -------------------------------------------------------

    def chain(self, base: Any, batch: str, old: Any, new: Any) -> Any:
        (recorded,) = [b for b in base.batches if b.batch_id == batch]
        excised, _ = self.excise(base, {batch: old.proposed_representation})
        return self.accept_proposal(
            new,
            batch_id=batch,
            resolved_scope=recorded.resolved_scope,
            resolved_review_units=tuple(u.unit_id for u in new.proposed_review_units),
            prior=excised,
            rule=SIMULATED_RULE,
            reviewer=self.c.SIMULATED_REVIEWER,
            accepted_at=SIMULATED_AT,
        )

    def run(self, proof: dict[str, Any], inputs: Path | None) -> dict[str, Any]:
        rep, sl, cand = self.rep, self.sl, self.cand
        live = (rep.REPRESENTATION_SCHEMA_VERSION, rep.representation_schema_hash())
        assert live == self.schema == (sl.SCHEMA_43_VERSION, sl.SCHEMA_43_HASH), live
        assert self.base_schema == (sl.SCHEMA_42_VERSION, sl.SCHEMA_42_HASH)

        # Base: recorded, selected C30 at REV.
        b = cand["base"]
        path = self.ORACLES / b["file"]
        raw30 = path.read_bytes()
        assert sha(raw30) == b["sha256"] and b["sha256"] not in self.SUPERSEDED
        assert b["rev"] == sb.REV
        base = self.load(path)
        assert self.serialize(base) == raw30, "C30 does not round-trip"
        binding = base.oracle.binding
        selected = self.committed_inputs_for(
            binding.package_uuid, binding.release_version
        )
        assert selected is not None and self.serialize(selected) == raw30
        assert self.oracle_identity(base.oracle) == b["oracle_identity"]
        assert (base.oracle.schema_version, base.oracle.schema_hash) == self.base_schema

        # The lift alone (C30 under schema 43), the control's target.
        lift = sl.lift_for(self.base_schema, self.schema)
        lift_proof = sl.verify_lift(lift, base.oracle.representation)
        lifted, records = sl.lift_accepted_inputs(base, self.schema)
        lifted = dataclasses.replace(lifted, lifts=tuple(lifted.lifts) + records)

        # The render of the one touched batch, held three ways.
        r = cand["render"]
        batch = r["batch"]
        rendered = (REPO / r["path"]).read_bytes()
        assert sha(rendered) == r["rendered_sha256"], "render moved"
        (anchor,) = [a for a in base.schema_anchors if a.batch_id == batch]
        assert anchor.proposal_identity == r["proposal_identity"]
        p = self.load_proposal(
            REPO / r["path"], expected_identity=anchor.proposal_identity
        )
        assert self.proposal_identity(p) == r["proposal_identity"]
        assert p.schema_version == r["declared_schema"] == anchor.schema_version
        comp = self.component(p.proposed_representation)
        assert comp == self.component(base.oracle.representation)
        accepted = cand["component"]["accepted_in_base"]
        assert comp.handling.value == accepted["handling"]
        assert comp.applies_when is None and not comp.fact_qualifiers
        assert (
            comp.prose_retention_reason_code == accepted["prose_retention_reason_code"]
        )
        assert [rep.fact_payload(f) for f in comp.facts] == accepted["facts"]
        spans = {
            x.span_id
            for x in p.proposed_representation.prose_bindings
            if (x.record_key, x.component_key) == self.key
        }
        assert spans == {cand["component"]["span_id"]}, spans

        # Untouched replay: the render, redeclared at 43, gives back C30 lifted.
        same = dataclasses.replace(
            p, schema_version=self.schema[0], schema_hash=self.schema[1]
        )
        replay = self.chain(base, batch, p, same)
        control = {
            "oracle_identity_equals_c30_lifted": self.oracle_identity(replay.oracle)
            == self.oracle_identity(lifted.oracle),
            "representation_equals_c30": all(
                set(getattr(replay.oracle.representation, f))
                == set(getattr(base.oracle.representation, f))
                for f in COLLECTIONS
            ),
            "lifts": [x.lift_id for x in replay.lifts][-2:],
        }
        assert control["oracle_identity_equals_c30_lifted"], control
        assert control["representation_equals_c30"], control
        assert control["lifts"] == [PRIOR_LIFT_ID, lift.lift_id], control

        # The edit: applicability, one qualifier, its one claim; nothing else.
        applies, exception = self.trigger(), self.exception()
        assert self.applicability_payload(applies) == cand["component"]["applies_when"]
        want_q = cand["component"]["fact_qualifier"]
        assert self.applicability_payload(exception) == want_q["applies_when"]
        assert [rep.fact_payload(f) for f in comp.facts] == [want_q["fact"]]
        new_comp = self.edited(comp, applies, exception)
        claim = self.claim(comp)
        prep = p.proposed_representation
        assert claim not in prep.provenance
        new_rep = dataclasses.replace(
            self.with_component(prep, lambda _: new_comp),
            provenance=(*prep.provenance, claim),
        )
        new = dataclasses.replace(
            p,
            proposed_representation=new_rep,
            proposal_origin=ORIGIN.format(
                batch=batch, identity=anchor.proposal_identity
            ),
            schema_version=self.schema[0],
            schema_hash=self.schema[1],
        )
        assert (
            dataclasses.replace(
                new,
                proposed_representation=prep,
                proposal_origin=p.proposal_origin,
                schema_version=p.schema_version,
                schema_hash=p.schema_hash,
            )
            == p
        )
        preview = self.chain(base, batch, p, new)
        raw31 = self.serialize(preview)
        PREVIEW.parent.mkdir(exist_ok=True)
        PREVIEW.write_bytes(raw31)
        proposal_bytes = self.render(new).encode("utf-8")
        PROPOSAL_OUT.write_bytes(proposal_bytes)
        reloaded = self.load(PREVIEW)
        assert self.serialize(reloaded) == raw31, "C31 does not round-trip"
        assert not PREVIEW.resolve().is_relative_to(self.ORACLES.resolve())

        delta = self.delta(base.oracle.representation, preview.oracle.representation)
        cand31 = self.candidate_from(reloaded)
        ident31 = self.identify(cand31)
        ident30 = self.identify(self.candidate_from(base))
        identities = {
            "c30": {
                "oracle_identity": self.oracle_identity(base.oracle),
                "projection": str(ident30.projection_uuid),
            },
            "c31": {
                "schema": list(self.schema),
                "oracle_identity": self.oracle_identity(reloaded.oracle),
                "projection": str(ident31.projection_uuid),
                "payload_hash": ident31.payload_hash,
                "validate_schema_binding": list(self.validate_schema_binding(cand31)),
            },
        }
        assert identities["c31"]["validate_schema_binding"] == []
        assert identities["c30"]["projection"] == b["projection"]

        findings = {
            "c30": self.offline_findings(base.oracle.representation),
            "c31": self.offline_findings(preview.oracle.representation),
        }
        assert findings == {"c30": [], "c31": []}, findings
        controls = self.controls(preview.oracle.representation)
        refused = {k: v for k, v in controls.items() if not v["as_expected"]}
        assert not refused, refused
        resolves = new_comp.qualifier_for(new_comp.facts[0]) == exception

        report: dict[str, Any] = {
            "review_only": "not an acceptance, recording, publication or activation",
            "candidate_sha256": self.cand_sha,
            "sandbox": proof,
            "schema": list(live),
            "base": {**b, "round_trips": True, "selected_at_rev": True},
            "lift": {
                "lift_id": lift.lift_id,
                "verified_collections": list(lift_proof.verified_collections),
            },
            "render": {**r, "component_as_in_c30": True},
            "control": control,
            "preview": {
                "file": PREVIEW.relative_to(REPO).as_posix(),
                "sha256": sha(raw31),
                "bytes": len(raw31),
                "round_trips": True,
                "proposal": PROPOSAL_OUT.relative_to(REPO).as_posix(),
                "proposal_sha256": sha(proposal_bytes),
                "proposal_identity": self.proposal_identity(new),
            },
            "delta": delta,
            "qualifier_resolves_through_qualifier_for": resolves,
            "identities": identities,
            "offline_findings": findings,
            "controls": controls,
            "selection": self.selection(self.candidate_from(base), cand31, binding),
        }
        if inputs is not None:
            report["native"] = self.native(reloaded, lifted, inputs)
        report["summary"] = {
            "preview_sha256": sha(raw31),
            "oracle_identity": identities["c31"]["oracle_identity"],
            "projection": identities["c31"]["projection"],
            "components_changed": delta["components_changed"],
            "provenance_added": len(delta["provenance_added"]),
            "controls_as_expected": len(controls),
            "selection": {
                k: v for k, v in report["selection"].items() if not isinstance(v, dict)
            },
            "native_run": inputs is not None,
        }
        assert resolves
        return report

    # -- checks ----------------------------------------------------------

    def delta(self, old: Any, new: Any) -> dict[str, Any]:
        """C31 against C30, over the representation: exactly one component and
        one claim differ."""
        out: dict[str, Any] = {}
        for f in COLLECTIONS:
            a, b = set(getattr(old, f)), set(getattr(new, f))
            out[f] = {"removed": len(a - b), "added": len(b - a)}
        changed = [
            (x.record_key, x.semantic_key)
            for x in set(new.components) - set(old.components)
        ]
        assert changed == [self.key], changed
        assert {k: v for k, v in out.items() if v != {"removed": 0, "added": 0}} == {
            "components": {"removed": 1, "added": 1},
            "provenance": {"removed": 0, "added": 1},
        }, out
        was, now = self.component(old), self.component(new)
        assert dataclasses.replace(now, applies_when=None, fact_qualifiers=()) == was
        added = sorted(set(new.provenance) - set(old.provenance), key=repr)
        return {
            "collections": out,
            "components_changed": ["/".join(k) for k in changed],
            "component_fields_changed": ["applies_when", "fact_qualifiers"],
            "provenance_added": [
                {
                    "kind": x.target_kind.value,
                    "target_key": list(x.target_key),
                    "span_id": x.span_id,
                    "role": x.role.value,
                }
                for x in added
            ],
        }

    def controls(self, draft: Any) -> dict[str, Any]:
        """Each variant refused for its own reason, offline; the preview itself
        admitted under 43 and refused under 42."""
        r, sl = self.rep, self.sl
        comp = self.component(draft)
        (q,) = comp.fact_qualifiers

        def variant(fn: Any) -> Any:
            return self.with_component(draft, fn)

        def q_with(aw: Any, fk: str | None = None) -> Any:
            return lambda x: dataclasses.replace(
                x,
                fact_qualifiers=(
                    dataclasses.replace(q, applies_when=aw, fact_key=fk or q.fact_key),
                ),
            )

        cases: dict[str, tuple[Any, str]] = {
            # Without the kind nothing establishes the counterpart.
            "trigger_dropped": (
                variant(lambda x: dataclasses.replace(x, applies_when=None)),
                "names the counterpart, but nothing",
            ),
            "trigger_negated": (
                variant(
                    lambda x: dataclasses.replace(
                        x, applies_when=self.trigger(negated=True)
                    )
                ),
                "names the counterpart, but nothing",
            ),
            "trigger_carries_a_field": (
                variant(
                    lambda x: dataclasses.replace(x, applies_when=self.trigger(value=1))
                ),
                "value",
            ),
            "trigger_replaced_by_a_recharge": (
                variant(
                    lambda x: dataclasses.replace(
                        x,
                        applies_when=r.Applicability(
                            kind=r.ApplicabilityKind.TRIGGER,
                            trigger=r.RecoveryTrigger.SHORT_REST,
                        ),
                    )
                ),
                "names the counterpart, but nothing",
            ),
            "qualifier_on_an_absent_fact": (
                variant(q_with(q.applies_when, "0000000000000000")),
                "0000000000000000",
            ),
            "larger_by_zero": (
                variant(
                    q_with(
                        self.exception(
                            any_of=(
                                q.applies_when.any_of[0],
                                dataclasses.replace(
                                    q.applies_when.any_of[1], at_least=0
                                ),
                            )
                        )
                    )
                ),
                "compares nothing",
            ),
            "larger_with_no_reference": (
                variant(
                    q_with(
                        self.exception(
                            any_of=(
                                q.applies_when.any_of[0],
                                dataclasses.replace(
                                    q.applies_when.any_of[1], reference=None
                                ),
                            )
                        )
                    )
                ),
                "names no reference participant",
            ),
        }
        out: dict[str, Any] = {}
        for name, (bad, needle) in cases.items():
            found = self.offline_findings(bad)
            held = [x for x in found if needle in x]
            out[name] = {
                "findings": found[:3],
                "as_expected": bool(found) and bool(held),
            }
        # Schema: the preview is admitted under 43, refused under 42 by the
        # member (and only by it); C30 itself is legal under both.
        under_42 = sl.schema_binding_violations(draft, self.base_schema)
        out["preview_refused_under_42"] = {
            "findings": under_42[:3],
            "as_expected": bool(under_42)
            and all("ends_turn_in_occupied_space" in x for x in under_42),
        }
        under_43 = sl.schema_binding_violations(draft, self.schema)
        out["preview_admitted_under_43"] = {
            "findings": under_43[:3],
            "as_expected": under_43 == [],
        }
        member = r.post_schema_3_violations(self.trigger(), self.base_schema[0])
        out["kind_refused_under_42"] = {
            "findings": member,
            "as_expected": bool(member)
            and not r.post_schema_3_violations(self.trigger(), self.schema[0]),
        }
        return out

    def selection(self, c30: Any, c31: Any, binding: Any) -> dict[str, Any]:
        """The REV adapter's index on C30 and on C31: what moved."""
        from afterworlds.models.rules_package import RulesPackageBinding
        from afterworlds.pipeline.rpg import capability as cap
        from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
        from afterworlds.services.dnd5e_state.authority import (
            AuthorityIndex,
            component_schema_id,
        )
        from afterworlds.services.rules_authority.application import (
            apply_override_set,
        )
        from afterworlds.services.rules_authority.override_set import (
            EMPTY_OVERRIDE_SET_UUID,
            EffectiveOverrideSet,
        )

        package, release = str(binding.package_uuid), binding.release_version

        def index_of(cand: Any) -> Any:
            projection = self.identify(cand).projection_uuid
            b = RulesPackageBinding(
                package_uuid=UUID(package),
                release_version=release,
                mechanical_projection_uuid=UUID(str(projection)),
                override_set_uuid=UUID(EMPTY_OVERRIDE_SET_UUID),
            )
            order = {s.leaf_id: i for i, s in enumerate(cand.classification.spans)}
            return AuthorityIndex.from_authority(
                apply_override_set(
                    cand,
                    EffectiveOverrideSet(package, release, ()),
                    b,
                    leaf_order=order,
                )
            )

        def attempt(fn: Any) -> str:
            try:
                out = fn()
            except AdjudicationRefusal as exc:
                return f"refused:{exc.kind.value}"
            return out if isinstance(out, str) else "certified"

        def view(index: Any) -> dict[str, Any]:
            ids = {
                f"{key}/{x.semantic_key}": component_schema_id(x)
                for key, rec in index.records.items()
                for x in rec.components
            }
            quals = {
                f"{key}/{x.semantic_key}": canon(
                    [
                        [
                            f.fact_key,
                            opt,
                            self.applicability_payload(f.qualifier.applies_when),
                        ]
                        for opt, f in [("", f) for f in x.facts]
                        + [(o.semantic_key, f) for o in x.options for f in o.facts]
                        if f.qualifier is not None
                    ]
                )
                for key, rec in index.records.items()
                for x in rec.components
            }
            applies = {
                f"{key}/{x.semantic_key}": canon(
                    [
                        self.applicability_payload(aw)
                        for aw in [x.applies_when, *(o.applies_when for o in x.options)]
                    ]
                )
                for key, rec in index.records.items()
                for x in rec.components
            }
            sets: dict[str, Any] = {
                f"operation:{op.value}": lambda op=op: cap.governing_fingerprint(
                    index, op
                )
                for op, spec in cap.MANIFEST.items()
                if spec.status is cap.CapabilityStatus.EXECUTABLE
            }
            sets.update(
                {
                    f"fall:{rules}": lambda rules=rules: cap._fingerprint(
                        index, cap.fall_governing(index, rules)
                    )
                    for rules in cap.FALL_FINGERPRINTS
                }
            )
            sets["award"] = lambda: cap._fingerprint(index, cap.AWARD_RULES)
            sets["grapple"] = lambda: cap._fingerprint(index, cap.GRAPPLE_RULES)
            sets["flight"] = lambda: cap._fingerprint(
                index, cap.flight_governing(index)
            )
            certs: dict[str, Any] = {
                f"operation:{op.value}": lambda op=op: cap.certify(op, index)
                for op, spec in cap.MANIFEST.items()
                if spec.status is cap.CapabilityStatus.EXECUTABLE
            }
            certs.update(
                {
                    f"fall:{rules}": lambda rules=rules: cap.certify_fall(index, rules)
                    for rules in cap.FALL_FINGERPRINTS
                }
            )
            certs["award"] = lambda: cap.certify_award(index)
            certs["grapple"] = lambda: cap.certify_grapple(index)
            certs["flight"] = lambda: cap.certify_flight(index)
            return {
                "projection": str(index.binding.mechanical_projection_uuid),
                "ids": ids,
                "quals": quals,
                "applies": applies,
                "fingerprints": {k: attempt(fn) for k, fn in sorted(sets.items())},
                "certify": {k: attempt(fn) for k, fn in sorted(certs.items())},
            }

        a, b = view(index_of(c30)), view(index_of(c31))

        def moved(field: str) -> list[str]:
            return sorted(
                k
                for k in a[field].keys() | b[field].keys()
                if a[field].get(k) != b[field].get(k)
            )

        target = "/".join(self.key)
        out = {
            "capability_py_sha256": sha(Path(cap.__file__).read_bytes()),
            "certified_release_projection": str(cap.CERTIFIED_RELEASE[2]),
            "c30_is_certified_release": a["projection"]
            == str(cap.CERTIFIED_RELEASE[2]),
            "component_schema_id_moved": moved("ids"),
            "fact_qualifiers_moved": moved("quals"),
            "applicability_moved": moved("applies"),
            "fingerprints_moved": sorted(
                k
                for k in a["fingerprints"]
                if a["fingerprints"][k] != b["fingerprints"][k]
            ),
            "c30_certify": sorted(set(a["certify"].values())),
            "c31_certify": sorted(set(b["certify"].values())),
            "c30": {"projection": a["projection"], "certify": a["certify"]},
            "c31": {"projection": b["projection"], "certify": b["certify"]},
        }
        assert out["c30_is_certified_release"], out["certified_release_projection"]
        assert out["fact_qualifiers_moved"] == [target], out["fact_qualifiers_moved"]
        assert out["applicability_moved"] == [target], out["applicability_moved"]
        assert set(out["component_schema_id_moved"]) <= {target}
        assert out["c30_certify"] == ["certified"] or all(
            v == "certified" or k == "operation:contest"
            for k, v in a["certify"].items()
        ), a["certify"]
        return out

    # -- native (private inputs only) ------------------------------------

    def native(self, preview: Any, lifted: Any, root: Path) -> dict[str, Any]:
        """Span text, native validation, persistence, reconstruction and the
        gate, in a private copy of the pinned store (C29's ``native``)."""
        from afterworlds.ingestion.mechanical.bound_corpus import load_bound_corpus
        from afterworlds.ingestion.mechanical.gate import run_publication_gate
        from afterworlds.ingestion.mechanical.persistence import (
            persist_draft,
            reconstruct_candidate,
            record_persisted_state_digest,
            verify_reconstruction,
        )
        from afterworlds.ingestion.mechanical.projection import (
            projection_payload,
            validate_candidate,
        )
        from afterworlds.persistence.database import (
            create_engine,
            create_session_factory,
        )
        from afterworlds.persistence.orm.base import Base

        c = self.c
        store, leaves = root / "rel/afterworlds.db", root / "rel/leaves.json"
        assert sha(store.read_bytes()) == c.STORE_SHA256, store
        assert sha(leaves.read_bytes()) == STORE_LEAVES_SHA256, leaves
        c.G1_WORK, c.STORE, c.LEAVES = store.parent, store, leaves
        out: dict[str, Any] = {}
        # The sentence is the span's text, once, with both clauses.
        texts = c.leaf_texts()
        (span,) = [
            s
            for s in preview.oracle.spans
            if s.span_id == self.cand["component"]["span_id"]
        ]
        text = " ".join(texts[span.leaf_id][span.char_start : span.char_end].split())
        src = self.cand["source"]
        out["span_text_is_the_sentence"] = text == " ".join(src["sentence"].split())
        out["span_text"] = text
        with c.private_store() as db:
            engine = create_engine(f"sqlite:///{db}")
            try:
                Base.metadata.create_all(engine)
                with create_session_factory(engine)() as s:
                    bnd = preview.oracle.binding
                    corpus = load_bound_corpus(s, bnd.package_uuid, bnd.release_version)
                    cand = self.candidate_from(preview)
                    out["validate_candidate_findings"] = list(
                        validate_candidate(cand, corpus)
                    )
                    out["controls"] = self.native_controls(s, corpus, preview)
                    ids = {}
                    for tag, x in (("preview", preview), ("c30_lifted", lifted)):
                        identified = self.identify(self.candidate_from(x))
                        persist_draft(s, identified, now=SIMULATED_AT)
                        s.commit()
                        rebuilt = reconstruct_candidate(s, identified.projection_uuid)
                        out[f"{tag}_reconstruction_clean"] = verify_reconstruction(
                            s, identified
                        ) == () and projection_payload(rebuilt) == projection_payload(
                            identified.candidate
                        )
                        record_persisted_state_digest(s, identified.projection_uuid)
                        s.commit()
                        ids[tag] = identified
                    own = run_publication_gate(
                        s, ids["preview"].projection_uuid, preview.oracle
                    )
                    cross = run_publication_gate(
                        s, ids["c30_lifted"].projection_uuid, preview.oracle
                    )
                    out["own_gate_passed"] = own.passed and not own.failures
                    out["own_gate_failures"] = [f.detail for f in own.failures][:5]
                    out["c30_lifted_refused_against_preview"] = not cross.passed
            finally:
                engine.dispose()
        assert out["span_text_is_the_sentence"], text
        assert out["validate_candidate_findings"] == [], out[
            "validate_candidate_findings"
        ][:5]
        assert (
            out["preview_reconstruction_clean"]
            and out["c30_lifted_reconstruction_clean"]
        )
        assert out["own_gate_passed"] and out["c30_lifted_refused_against_preview"]
        return out

    #: Another real span, for the claim moved off its sentence.
    OTHER_SPAN = "d13631bc-06f0-530c-a756-29103152bf96"

    def native_controls(self, s: Any, corpus: Any, preview: Any) -> dict[str, Any]:
        """The three native controls, each a single edit of the *effective*
        candidate representation (what ``validate_candidate`` and the gate read;
        the oracle's raw draft still has its references unresolved). Each must
        be refused for exactly its intended reason, reported in full."""
        from afterworlds.ingestion.mechanical.gate import run_publication_gate
        from afterworlds.ingestion.mechanical.persistence import (
            persist_draft,
            record_persisted_state_digest,
        )
        from afterworlds.ingestion.mechanical.projection import validate_candidate

        cand = self.candidate_from(preview)
        eff = cand.representation
        assert list(validate_candidate(cand, corpus)) == [], "unmodified not clean"
        comp = self.component(eff)
        claim = self.claim(comp)
        assert claim in eff.provenance and comp.applies_when == self.trigger()
        spans = {x.span_id: x for x in cand.classification.spans}
        other = spans[self.OTHER_SPAN]
        assert other.span_id != claim.span_id
        moved = dataclasses.replace(claim, span_id=other.span_id)
        rep_ = self.rep
        qtag = f"{rep_.ProvenanceTargetKind.FACT_QUALIFIER.value}"
        variants = {
            "qualifier_claim_dropped": (
                dataclasses.replace(
                    eff, provenance=tuple(x for x in eff.provenance if x != claim)
                ),
                [
                    f"{qtag} {list(claim.target_key)}: "
                    "no provenance to a 5c leaf subspan"
                ],
            ),
            "trigger_dropped": (
                self.with_component(
                    eff, lambda x: dataclasses.replace(x, applies_when=None)
                ),
                [
                    f"component {'/'.join(self.key)}: size comparison names the "
                    "counterpart, but nothing in the component establishes one"
                ],
            ),
            # Not this layer's refusal: the moved claim names a declared element
            # and a real span that admits the role, and a qualifier has no prose
            # binding to hold it to a chunk. The gate's element comparison is.
            "qualifier_claim_on_another_span": (
                dataclasses.replace(
                    eff,
                    provenance=tuple(
                        moved if x == claim else x for x in eff.provenance
                    ),
                ),
                [],
            ),
        }
        out: dict[str, Any] = {}
        for name, (bad, want) in variants.items():
            assert bad != eff, name
            found = list(
                validate_candidate(
                    dataclasses.replace(cand, representation=bad), corpus
                )
            )
            out[name] = {
                "validate_candidate_findings": found,
                "intended": want,
                "as_expected": found == want,
            }
        # The moved claim, judged where it is caught: persisted on the private
        # copy and gated against the preview's accepted authority.
        wrong = self.identify(
            dataclasses.replace(
                cand, representation=variants["qualifier_claim_on_another_span"][0]
            )
        )
        persist_draft(s, wrong, now=SIMULATED_AT)
        s.commit()
        record_persisted_state_digest(s, wrong.projection_uuid)
        s.commit()
        gate = run_publication_gate(s, wrong.projection_uuid, preview.oracle)
        failures = [(f.category.value, f.detail) for f in gate.failures]
        by_cat = sorted(c for c, _ in failures)
        detail = dict(failures)
        expected_uuid = str(gate.expected_projection_uuid)
        gate_ok = (
            not gate.passed
            and by_cat
            == ["identity_mismatch", "missing_authority", "unexpected_authority"]
            and detail["missing_authority"].startswith("provenance: ")
            and claim.span_id in detail["missing_authority"]
            and detail["unexpected_authority"].startswith("provenance: ")
            and other.span_id in detail["unexpected_authority"]
            and str(wrong.projection_uuid) in detail["identity_mismatch"]
        )
        out["qualifier_claim_on_another_span"].update(
            {
                "other_span": {
                    "span_id": other.span_id,
                    "leaf_id": other.leaf_id,
                    "chars": [other.char_start, other.char_end],
                    "disposition": other.disposition.value,
                },
                "gate_failures": [list(x) for x in failures],
                "gate_expected_projection": expected_uuid,
                "gate_refuses_for_the_moved_claim": gate_ok,
            }
        )
        out["qualifier_claim_on_another_span"]["as_expected"] &= gate_ok
        assert all(v["as_expected"] for v in out.values()), out
        return out


if __name__ == "__main__":
    main()
