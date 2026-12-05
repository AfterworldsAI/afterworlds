"""CRD Issue 15d (#231) — the SRD source-to-play inventory and its CI contract.

The first test *is* the development CI check: the checked-in inventory must
equal what the committed effective successor and the pinned source generate,
with every closed claim proven or approved. The rest are reconciliation
figures from the issue and one negative control per failure the check must
catch, each a mutation that must turn a passing inventory into a failing one.
"""

from __future__ import annotations

import copy
import json
from functools import cache
from typing import Any

import pytest

from afterworlds.pipeline.rpg import srd_inventory as inv
from afterworlds.pipeline.rpg.capability import (
    MANIFEST,
    CapabilityStatus,
    Operation,
)

THIS = "tests/pipeline/rpg/test_srd_inventory.py"
PROOF_TEST = f"{THIS}::test_the_checked_in_inventory_passes_the_development_check"


@cache
def _membership() -> inv.Membership:
    return inv.generate_membership()


@cache
def _checked_in() -> dict[str, Any]:
    return inv.load_inventory()


def _inventory() -> dict[str, Any]:
    return copy.deepcopy(_checked_in())


def _row(inventory: dict[str, Any], ident: str) -> dict[str, Any]:
    return next(r for r in inventory["rows"] if r["id"] == ident)


def _check(
    inventory: dict[str, Any],
    approvals: list[dict[str, Any]] | None = None,
    *,
    release: bool = False,
    membership: inv.Membership | None = None,
) -> inv.Report:
    return inv.check(
        inventory,
        membership or _membership(),
        approvals if approvals is not None else [],
        release=release,
    )


def _proof() -> dict[str, Any]:
    header = _membership().header
    return {
        "tests": [PROOF_TEST],
        "projection_uuid": header["projection_uuid"],
        "adapter_version": header["adapter_version"],
    }


CLIMB = "glossary.climbing/difficult_climb"


# ---------------------------------------------------------------------------
# The CI contract
# ---------------------------------------------------------------------------


def test_the_checked_in_inventory_passes_the_development_check() -> None:
    report = _check(_inventory(), inv.load_approvals())
    assert report.errors == []
    assert report.invalidated == []


def test_regeneration_reproduces_the_checked_in_bytes() -> None:
    """Generation is deterministic and keeps every reviewed field."""
    regenerated = inv.serialize_inventory(inv.merge(_membership(), _checked_in()))
    assert regenerated == inv.INVENTORY_PATH.read_text(encoding="utf-8")


def test_the_release_check_fails_while_any_row_is_open() -> None:
    report = _check(_inventory(), inv.load_approvals(), release=True)
    assert any(e.startswith("release check:") for e in report.errors)
    assert len(report.open_rows) == len(_membership().rows)


# ---------------------------------------------------------------------------
# Reconciliation to the issue's independently counted baseline
# ---------------------------------------------------------------------------


def test_the_inventory_covers_every_accepted_record_and_component() -> None:
    header, rows = _membership().header, _membership().rows
    assert header["oracle_sha256"] == (
        "sha256:ebaf532cfe28463779e31de13ebbdec27867ed13842ec0661d34510ed15259d3"
    )
    assert header["projection_uuid"] == "7670c4b3-6ec0-51a7-b4c4-481858459af5"
    assert header["representation_schema"] == "5d-representation-schema-23"
    assert (header["records"], header["components"]) == (1847, 3956)
    records = [r for r in rows.values() if r["component"] is None]
    assert (len(records), len(rows) - len(records)) == (1847, 3956)
    for row in rows.values():
        assert row["anchor"]["source"].split(":")[0].endswith(".md")


def test_every_release_source_unit_has_a_disposition() -> None:
    """Each unit of the release's source files reaches a row through an
    accepted span, or carries an accepted 5d review disposition."""
    source = _membership().header["source_units"]
    excluded = sum(source["excluded_by_accepted_review"].values())
    assert (source["spanned"], excluded, source["supporting_only"]) == (9961, 450, 53)
    assert source["total"] == 9961 + 450 + 53


def test_a_source_unit_without_a_disposition_refuses_generation() -> None:
    payload = json.loads(
        inv._committed_oracle_path(
            _membership().header["package_uuid"],
            _membership().header["release_version"],
        ).read_bytes()
    )
    for unit in payload["review_units"]:
        unit["excluded_groups"] = []
    with pytest.raises(ValueError, match="source units with no disposition"):
        inv.generate_membership(payload)


def test_the_judgment_count_matches_the_issue() -> None:
    judged = [r for r in _membership().rows.values() if r.get("judgment")]
    assert (len(judged), len({r["record"] for r in judged})) == (240, 134)


def test_the_creature_joins_match_the_issue() -> None:
    creatures = [
        r
        for r in _membership().rows.values()
        if r["kind"] == "creature" and r["component"] is None
    ]
    assert len(creatures) == 336
    admitted = sum(len(r["roster_admitted"]) for r in creatures)
    off = sum(len(r["roster_off"]) for r in creatures)
    assert (admitted, admitted + off) == (389, 616)
    assert sum(1 for r in creatures if r["roster_admitted"]) == 278
    assert sum(r["initiative"] == "admitted" for r in creatures) == 220


def test_the_manifest_join_matches_the_issue() -> None:
    statuses = [c.status for c in MANIFEST.values()]
    assert len(statuses) == 23
    assert statuses.count(CapabilityStatus.HELD) == 1
    assert MANIFEST[Operation.SAVING_THROW].status is CapabilityStatus.HELD
    rows = _membership().rows
    assert rows[CLIMB]["governed_by"] == ["fixed_dc_check"]
    # A rule with no operation still has its row.
    assert rows["spells.fireball/effect"]["governed_by"] == []
    assert rows["spells.fireball"]["anchor"]["source"] == "spells.md:2435"


def test_every_priority_finding_is_an_open_milestone_1_row() -> None:
    """Open or guarded: a refusal protects play but does not close a row."""
    inventory = _inventory()
    for ident, finding in inv.PRIORITY_FINDINGS.items():
        row = _row(inventory, ident)
        assert row["milestone"] == "M1"
        assert row["disposition"] in ("open", "guarded_refusal")
        assert row["note"].startswith("priority finding: " + finding)
    guarded = {
        r["id"] for r in inventory["rows"] if r["disposition"] == "guarded_refusal"
    }
    assert guarded == {
        "classes.cleric.divine_order/thaumaturge",
        "classes.druid.primal_order/magician",
    }


# ---------------------------------------------------------------------------
# Negative controls: each mutation must fail the check
# ---------------------------------------------------------------------------


def test_a_missing_row_is_unmapped() -> None:
    inventory = _inventory()
    inventory["rows"] = [r for r in inventory["rows"] if r["id"] != CLIMB]
    assert f"unmapped identity {CLIMB}: generated but has no inventory row" in (
        _check(inventory).errors
    )


def test_a_duplicate_row_fails() -> None:
    inventory = _inventory()
    inventory["rows"].append(copy.deepcopy(_row(inventory, CLIMB)))
    assert f"duplicate identity {CLIMB}" in _check(inventory).errors


def test_an_unexplained_removal_fails_and_a_retirement_explains_it() -> None:
    inventory = _inventory()
    gone = {**_row(inventory, CLIMB), "id": "glossary.retired/rule"}
    inventory["rows"].append(gone)
    assert any(
        "unexplained removal of glossary.retired/rule" in e
        for e in (_check(inventory).errors)
    )
    inventory["header"]["retired"] = [
        {"id": "glossary.retired/rule", "reason": "removed by successor C11"}
    ]
    assert not any("glossary.retired/rule" in e for e in _check(inventory).errors)


def test_retiring_a_live_identity_fails() -> None:
    inventory = _inventory()
    inventory["header"]["retired"] = [{"id": CLIMB, "reason": "wrong"}]
    assert f"{CLIMB} is retired but still in the accepted successor" in (
        _check(inventory).errors
    )


def test_a_stale_generated_field_fails() -> None:
    inventory = _inventory()
    _row(inventory, CLIMB)["anchor"] = {"source": "x.md:1", "heading": "x"}
    assert f"{CLIMB}: generated field anchor is stale; regenerate" in (
        _check(inventory).errors
    )


def test_a_stale_oracle_header_fails() -> None:
    inventory = _inventory()
    inventory["header"]["oracle_sha256"] = "0" * 64
    assert any(e.startswith("header oracle_sha256") for e in _check(inventory).errors)


def test_a_missing_owner_or_milestone_fails() -> None:
    inventory = _inventory()
    _row(inventory, CLIMB)["milestone"] = "M9"
    assert f"{CLIMB}: needs an owner and a milestone" in _check(inventory).errors


def test_a_playable_claim_without_proof_fails() -> None:
    inventory = _inventory()
    _row(inventory, CLIMB)["disposition"] = "playable"
    assert f"{CLIMB}: playable without linked proof" in _check(inventory).errors


def test_a_proof_naming_no_test_fails() -> None:
    inventory = _inventory()
    row = _row(inventory, CLIMB)
    row["disposition"] = "playable"
    row["proof"] = {**_proof(), "digest": row["digest"]}
    row["proof"]["tests"] = [f"{THIS}::test_that_does_not_exist"]
    assert f"{CLIMB}: proof {THIS}::test_that_does_not_exist names no test" in (
        _check(inventory).errors
    )


def test_a_proof_bound_to_another_binding_fails() -> None:
    inventory = _inventory()
    row = _row(inventory, CLIMB)
    row["disposition"] = "playable"
    row["proof"] = {**_proof(), "digest": row["digest"], "adapter_version": "15b-d20-7"}
    assert f"{CLIMB}: proof is not bound to the current binding" in (
        _check(inventory).errors
    )


def test_a_proven_claim_closes_its_row_until_its_evidence_changes() -> None:
    inventory = _inventory()
    row = _row(inventory, CLIMB)
    row["disposition"] = "playable"
    row["proof"] = {**_proof(), "digest": row["digest"]}
    report = _check(inventory)
    assert report.ok
    assert CLIMB not in {r[0] for r in report.open_rows}
    # The component's evidence changes under a successor: the claim is
    # listed as invalidated and the check fails until it is re-proven.
    membership = _membership()
    changed = copy.deepcopy(membership.rows)
    changed[CLIMB]["digest"] = "1" * 64
    row["digest"] = "1" * 64
    report = _check(inventory, membership=inv.Membership(membership.header, changed))
    assert report.invalidated == [CLIMB]
    assert not report.ok


def test_a_guarded_refusal_needs_proof_and_stays_open() -> None:
    inventory = _inventory()
    row = _row(inventory, CLIMB)
    row["disposition"] = "guarded_refusal"
    assert f"{CLIMB}: guarded_refusal without linked proof" in _check(inventory).errors
    row["proof"] = {**_proof(), "digest": row["digest"]}
    report = _check(inventory)
    assert report.ok
    assert (CLIMB, "guarded_refusal", "crd-15d", "M2") in report.open_rows


def test_an_exception_disposition_needs_owner_approval_for_its_digest() -> None:
    inventory = _inventory()
    row = _row(inventory, CLIMB)
    row["disposition"] = "gm_judged"
    message = f"{CLIMB}: gm_judged has no Owner approval for its digest"
    assert message in _check(inventory).errors
    stale = [{"id": CLIMB, "disposition": "gm_judged", "digest": "2" * 64}]
    assert message in _check(inventory, stale).errors
    approved = [{"id": CLIMB, "disposition": "gm_judged", "digest": row["digest"]}]
    assert _check(inventory, approved).ok
    # A disposition changed away from its approval is not silent.
    row["disposition"] = "open"
    assert any(
        "retire the approval explicitly" in e
        for e in (_check(inventory, approved).errors)
    )


def test_an_unknown_disposition_fails() -> None:
    inventory = _inventory()
    _row(inventory, CLIMB)["disposition"] = "done"
    assert f"{CLIMB}: unknown disposition 'done'" in _check(inventory).errors


def test_the_generator_reads_the_accepted_artifact_not_the_inventory() -> None:
    """Membership is regenerated from the artifact: a component removed from
    it is an unexplained removal and one added is unmapped, against the
    unchanged checked-in inventory."""
    payload = json.loads(
        inv._committed_oracle_path(
            _membership().header["package_uuid"],
            _membership().header["release_version"],
        ).read_bytes()
    )
    rep = payload["representation"]
    record, component = CLIMB.split("/")
    # An unanchored clause cannot enter the inventory at all.
    orphan = copy.deepcopy(
        next(c for c in rep["components"] if c["record_key"] == record)
    )
    orphan["semantic_key"] = "orphan"
    with pytest.raises(ValueError, match="orphan has no source span"):
        inv.generate_membership(
            {
                **payload,
                "representation": {**rep, "components": [*rep["components"], orphan]},
            }
        )
    # Rekey the clause with its spans: the old identity disappears, a new
    # one appears.
    for c in rep["components"]:
        if (c["record_key"], c["semantic_key"]) == (record, component):
            c["semantic_key"] = "renamed_clause"
    for p in rep["prose_bindings"]:
        if (p["record_key"], p["component_key"]) == (record, component):
            p["component_key"] = "renamed_clause"
    for p in rep["provenance"]:
        if p["target_kind"] != "relationship" and p["target_key"][:2] == [
            record,
            component,
        ]:
            p["target_key"][1] = "renamed_clause"
    errors = _check(_inventory(), membership=inv.generate_membership(payload)).errors
    assert any(f"unexplained removal of {CLIMB}" in e for e in errors)
    assert any(
        "unmapped identity glossary.climbing/renamed_clause" in e for e in errors
    )


def test_a_release_with_every_row_closed_passes() -> None:
    inventory = _inventory()
    approvals = []
    for row in inventory["rows"]:
        row["disposition"] = "gm_judged"
        approvals.append(
            {"id": row["id"], "disposition": "gm_judged", "digest": row["digest"]}
        )
    report = _check(inventory, approvals, release=True)
    assert report.errors == [] and report.open_rows == []


@pytest.mark.parametrize(
    ("node_id", "exists"),
    [
        (PROOF_TEST, True),
        (f"{THIS}::test_a_duplicate_row_fails[param]", True),
        (f"{THIS}::nope", False),
        ("src/afterworlds/pipeline/rpg/srd_inventory.py::check", False),
        ("tests/missing.py::test_x", False),
        (THIS, False),
    ],
)
def test_proof_links_resolve_to_defined_tests(node_id: str, exists: bool) -> None:
    assert inv._test_exists(node_id, inv.REPO_ROOT) is exists
