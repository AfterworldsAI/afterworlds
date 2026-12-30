"""Reproduce C28's 15c-built accepted proposals from tracked inputs (#231 M2).

``equipment`` (C27 anchor schema 20) and ``core-play-completion`` (schema 19)
were not recorded by the release-order rebind; their accepted proposals are
native 15c products, absent from this checkout. Each is reproduced here by the
tracked 15c builders, with no pickle and no store:

* ``issue-15c-native/scripts/build_proposals.py`` (``build``), run unchanged
  at the schema-19 pair from ``schema_lift``, gives core-play-completion and
  the 15c equipment proposal. Every one of its eleven batches must equal the
  tracked ``reports/proposals.json`` identity and rendering;
* ``build_one`` of ``issue-15c-c7-native/build_c7_preview.py``, ported below
  (importing that module would locate a private store), adds the tracked raw
  C7 equipment facts at the schema-20 pair.

The builders' only store reads are replaced by ``native-map.json`` (pinned,
identifiers only): the chunk pairs ``common.rebind`` swaps, each
``claim_spans`` decision, and the C7 facts' chosen spans. A missing entry
refuses. Each result must equal C27's anchored identity and schema and the
pinned rendering digest, and reload with
``load_proposal(expected_identity=anchor)``. Output goes to the git-ignored
``out/`` and is write-once. Run from the repository root:

    python review-15d-m2/recovery-c28/regen_native.py
"""

from __future__ import annotations

import collections
import dataclasses
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
NOTES = REPO / ".claude/review-notes"
SCRIPTS = NOTES / "issue-15c-native/scripts"
sys.dont_write_bytecode = True
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(SCRIPTS))

import afterworlds  # noqa: E402
from afterworlds.ingestion.mechanical import schema_lift  # noqa: E402
from afterworlds.ingestion.mechanical.authoring import render  # noqa: E402
from afterworlds.ingestion.mechanical.models import (  # noqa: E402
    ComponentHandling,
    ExpectedRule,
)
from afterworlds.ingestion.mechanical.proposal import (  # noqa: E402
    MechanicalProposal,
    load_proposal,
    proposal_identity,
)
from afterworlds.ingestion.mechanical.representation import (  # noqa: E402
    ProvenanceClaim,
    ProvenanceRole,
    ProvenanceTargetKind,
    fact_from_payload,
    fact_payload,
    fact_target_key,
)

assert Path(afterworlds.__file__).resolve().is_relative_to(REPO / "src")

ORACLES = REPO / "src/afterworlds/ingestion/mechanical/oracles"
OUT = HERE / "out"
PINNED = {
    HERE
    / "native-map.json": "bcdbdcabfa5b7f60a6637257b048de8a8c901feeefd2e10178ff2a812f705142",  # noqa: E501  # pragma: allowlist secret
    ORACLES
    / "srd-5-2-1-corpus-8781d4e0-a3b-c27.json": "919da727a285b704fd216b4f9b7795d7364a26fb6f370e1c7ab3ca89628f392b",  # noqa: E501  # pragma: allowlist secret
    ORACLES
    / "srd-5-2-1-corpus-8781d4e0-a3b-15c.json": "23e5d8e0fac60e3f5417b3a41e40e6f475366dd385856f38c42104f4dd264f69",  # noqa: E501  # pragma: allowlist secret
    NOTES
    / "issue-15c-implementation/candidate-c7/c7.json": "bf2a269c6f5446a63d5ce2353c27d5dc75224935cd16960ce79da7e766aefa77",  # noqa: E501  # pragma: allowlist secret
    SCRIPTS
    / "common.py": "20761dc0f9e13007cbb7270dae6fad7ba6d122899aa2e30ea03e0153369d9b07",  # noqa: E501  # pragma: allowlist secret
    SCRIPTS
    / "build_proposals.py": "bf96554cd33bf131f75d9161e7681ee9b02ba8995dc2248771ab31aea56877ef",  # noqa: E501  # pragma: allowlist secret
    SCRIPTS
    / "native_map.py": "cb767a5b471c9495e362783f84ce679b840ae9abeb66b52f54e3b3561f758ebf",  # noqa: E501  # pragma: allowlist secret
    NOTES
    / "issue-15c-native/reports/proposals.json": "d5eda63ede4013a43caa30547eaada02f7cfa6e3c8e8bc9e05704dbbc0f53120",  # noqa: E501  # pragma: allowlist secret
}
REPORT_15C = NOTES / "issue-15c-native/reports/proposals.json"
#: The 15c equipment proposal C7 starts from: rendered digest, identity.
EQUIPMENT_15C = (
    "7f8dadcd28c072cc22965dc36e7e1d7debb99aec3139c9f8b72178be06aff4b6",  # noqa: E501  # pragma: allowlist secret
    "b01f54b917653f83b7dbeebd6ad54757bdf183f71235d76e9198815f21789c4b",  # noqa: E501  # pragma: allowlist secret
)
#: Per recovered batch: the recovered rendering's digest.
RENDERED = {
    "core-play-completion": "dc94ebd7f782a1a5532f2cc3868e1ea226467de186ea49f69714f6b7e453f6f8",  # noqa: E501  # pragma: allowlist secret
    "equipment": "5eb398b632b8dc226c22136df14e0b140408f27c5754ffbb115b7ccfba52c2ab",  # noqa: E501  # pragma: allowlist secret
}
C7_ORIGIN = (
    "CRD Issue 15c C7 native preview (review only): the accepted {batch} proposal "
    "{identity} with its raw C7 facts (C6-r2 Origin feat categories and schema-20 "
    "ammunition supplies) on their components, declared at schema 20"
)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def digest(x: Any) -> str:
    return sha(json.dumps(x, sort_keys=True, ensure_ascii=False).encode("utf-8"))


def need(ok: object, why: str) -> None:
    if not ok:
        raise SystemExit(f"RECOVERY REFUSED: {why}")


class _NoText(dict[str, str]):
    """Leaf text is never read: every span-text decision comes from the map."""

    def __missing__(self, key: str) -> str:
        return ""


def build_15c(m: dict[str, Any]) -> dict[str, MechanicalProposal]:
    """``build_proposals.build`` with the map in place of the store reads."""
    # The tracked 15c scripts are on sys.path at run time only.
    import build_proposals as bp  # type: ignore[import-not-found]
    import common as c  # type: ignore[import-not-found]

    pairs: dict[str, str] = m["chunk_ids"]
    need(not set(pairs) & set(pairs.values()), "chunk map is not a swap")
    c.G1_WORK = c.STORE = c.LEAVES = None  # any store use fails loudly
    c.chunk_map = lambda: dict(pairs)
    c.leaf_texts = _NoText
    decisions: dict[str, list[str]] = m["claim_spans"]

    def claim_spans(hint: dict[str, Any], candidates: dict[str, str]) -> list[str]:
        key = f"{digest(hint)}:{digest(sorted(candidates))}"
        need(key in decisions, f"claim_spans decision {key} not in the map")
        return list(decisions[key])

    bp.claim_spans = claim_spans
    bp.REPRESENTATION_SCHEMA_VERSION = schema_lift.SCHEMA_19_VERSION
    bp.representation_schema_hash = lambda: schema_lift.SCHEMA_19_HASH
    proposals: dict[str, MechanicalProposal] = bp.build()[0]
    want = json.loads(REPORT_15C.read_text("utf-8"))["batches"]
    need(sorted(proposals) == sorted(want), "15c batch set")
    for batch, p in proposals.items():
        need(proposal_identity(p) == want[batch]["proposal_identity"], f"15c {batch}")
        rendered = sha(render(p).encode("utf-8"))
        need(rendered == want[batch]["rendered_sha256"], f"15c {batch} rendering")
    return proposals


def build_c7_equipment(
    p: MechanicalProposal, facts: list[dict[str, Any]], chosen_spans: dict[str, Any]
) -> MechanicalProposal:
    """``build_c7_preview.build_one`` for equipment; ``chosen`` from the map."""
    import common as c

    need(proposal_identity(p) == EQUIPMENT_15C[1], "15c equipment identity")
    rep = p.proposed_representation
    spans = {x.span.span_id: x.span for x in p.proposed_spans}
    bound: dict[tuple[str, str], list[str]] = collections.defaultdict(list)
    for b in rep.prose_bindings:
        bound[(b.record_key, b.component_key)].append(b.span_id)
    unit_of_leaf = {
        leaf: u.unit_id for u in p.proposed_review_units for leaf in u.leaf_ids
    }
    added: dict[tuple[str, str], Any] = {}
    claims: list[ProvenanceClaim] = []
    rules: dict[str, list[ExpectedRule]] = collections.defaultdict(list)
    for f in facts:
        key = (f["record_key"], f["component_key"])
        fact = fact_from_payload(f["fact"])
        need(fact_payload(fact) == f["fact"], f"payload {key}")
        src = f["source"]
        need(src["quote"] in c.lines(src["file"])[src["line"] - 1], f"line {key}")
        chosen = sorted(chosen_spans[f"{key[0]}/{key[1]}"])
        need(chosen and set(chosen) <= set(bound[key]), f"chosen spans {key}")
        need(key not in added, f"twice {key}")
        added[key] = fact
        for sid in chosen:
            claims.append(
                ProvenanceClaim(
                    ProvenanceTargetKind.FACT,
                    fact_target_key(*key, fact, ""),
                    sid,
                    ProvenanceRole.CONTEXTUAL,
                )
            )
        per_unit: dict[str, list[str]] = collections.defaultdict(list)
        for sid in chosen:
            per_unit[unit_of_leaf[spans[sid].leaf_id]].append(sid)
        for unit, sids in per_unit.items():
            rules[unit].append(
                ExpectedRule(
                    record_key=key[0],
                    component_key=key[1],
                    fact_family=fact.FAMILY.value,
                    source_span_ids=tuple(sids),
                )
            )
    components = []
    for comp in rep.components:
        key = (comp.record_key, comp.semantic_key)
        if key in added:
            need(
                comp.handling is ComponentHandling.PROSE_BOUND and not comp.facts,
                f"handling {key}",
            )
            comp = dataclasses.replace(
                comp, handling=ComponentHandling.MIXED, facts=(added[key],)
            )
        components.append(comp)
    changed = sum(1 for a, b in zip(rep.components, components, strict=True) if a != b)
    need(changed == len(facts) == len(added), "changed components")
    units = tuple(
        dataclasses.replace(
            u, expected_rules=(*u.expected_rules, *rules.get(u.unit_id, ()))
        )
        for u in p.proposed_review_units
    )
    return dataclasses.replace(
        p,
        proposed_representation=dataclasses.replace(
            rep, components=tuple(components), provenance=(*rep.provenance, *claims)
        ),
        proposed_review_units=units,
        proposal_origin=C7_ORIGIN.format(batch="equipment", identity=EQUIPMENT_15C[1]),
        schema_version=schema_lift.SCHEMA_20_VERSION,
        schema_hash=schema_lift.SCHEMA_20_HASH,
    )


def main() -> dict[str, Any]:
    for path, pin in PINNED.items():
        need(sha(path.read_bytes()) == pin, f"{path.name} differs from its pin")
    m = json.loads((HERE / "native-map.json").read_text("utf-8"))
    built = build_15c(m)
    # The C7 facts' owning batch, natively from the 15c successor's acceptance.
    succ = json.loads(
        (ORACLES / "srd-5-2-1-corpus-8781d4e0-a3b-15c.json").read_text("utf-8")
    )
    span_batch = {r["span_id"]: r["batch_id"] for r in succ["acceptance"]["records"]}
    owner: dict[tuple[str, str], set[str]] = collections.defaultdict(set)
    for b in succ["representation"]["prose_bindings"]:
        owner[(b["record_key"], b["component_key"])].add(span_batch[b["span_id"]])
    c7 = json.loads(
        (NOTES / "issue-15c-implementation/candidate-c7/c7.json").read_text("utf-8")
    )
    eq = [
        f
        for f in c7["facts"]
        if owner[(f["record_key"], f["component_key"])] == {"equipment"}
    ]
    need(
        sorted(m["c7_equipment_chosen_spans"])
        == sorted(f"{f['record_key']}/{f['component_key']}" for f in eq),
        "C7 equipment facts != map",
    )
    recovered = {
        "core-play-completion": built["core-play-completion"],
        "equipment": build_c7_equipment(
            built["equipment"], eq, m["c7_equipment_chosen_spans"]
        ),
    }
    anchors = {
        a["batch_id"]: a
        for a in json.loads(
            (ORACLES / "srd-5-2-1-corpus-8781d4e0-a3b-c27.json").read_text("utf-8")
        )["acceptance"]["schema_anchors"]
    }
    report: dict[str, Any] = {"native_map_sha256": PINNED[HERE / "native-map.json"]}
    OUT.mkdir(exist_ok=True)
    for batch, proposal in recovered.items():
        anchor = anchors[batch]
        need(proposal_identity(proposal) == anchor["proposal_identity"], f"{batch} id")
        need(proposal.schema_version == anchor["schema_version"], f"{batch} schema")
        data = render(proposal).encode("utf-8")
        need(sha(data) == RENDERED[batch], f"{batch} rendering {sha(data)} != pin")
        path = OUT / f"{batch}-RECOVERED-8781d4e0-a3b-PROPOSAL.json"
        if path.exists():
            need(path.read_bytes() == data, f"{path.name} differs from this run")
        else:
            path.write_bytes(data)
        back = load_proposal(path, expected_identity=anchor["proposal_identity"])
        need(render(back).encode("utf-8") == data, f"{batch} re-render")
        report[batch] = {
            "identity": anchor["proposal_identity"],
            "schema": anchor["schema_version"],
            "rendered_sha256": RENDERED[batch],
        }
    return report


if __name__ == "__main__":
    print(json.dumps(main(), indent=1))
    print("RECOVERY REPRODUCED")
