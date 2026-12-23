"""Self-check of refresh.py's planning on a synthetic inventory (run by
path: ``pytest review-15d-m1/m1-proofs/test_refresh.py``). Not play evidence
and not linked by any row."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest

_spec = importlib.util.spec_from_file_location(
    "m1_proofs_refresh", Path(__file__).with_name("refresh.py")
)
assert _spec and _spec.loader
r = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(r)

HEADER = {
    "package_uuid": "p",
    "release_version": "v",
    "projection_uuid": "j",
    "adapter_version": "a",
    "manifest_version": "m",
    "override_set_uuid": "o",
}
HI = r.data.HEROIC_INSPIRATION


def _inventory() -> dict[str, Any]:
    rows = [
        {
            "id": ident,
            "kind": "character_creation",
            "milestone": "M1",
            "component": None,
            "digest": f"sha256:{ident}",
            "disposition": "open",
        }
        for ident in r.data.ROWS
    ]
    hi = {
        "id": HI["id"],
        "kind": "glossary_rule",
        "milestone": "M1",
        "disposition": "open",
        "digest": "sha256:hi",
        "note": "Kept. " + HI["replace"] + " Also kept.",
        "proof": {"digest": "sha256:hi", "tests": ["tests/x.py::kept"]},
    }
    other = {"id": "x/y", "kind": "spell", "milestone": "M1", "note": "kept"}
    return {"header": HEADER, "rows": [*rows, hi, other]}


def _collected() -> set[str]:
    return {t for e in r.data.ROWS.values() for t in e["tests"]} | set(HI["tests"])


def test_only_linking_rows_change_and_the_plan_is_idempotent() -> None:
    inventory = _inventory()
    planned = r.plan(inventory, _collected()) | r.plan_heroic_inspiration(
        inventory, _collected()
    )
    linking = {k for k, e in r.data.ROWS.items() if e["status"] in r.LINKING}
    assert set(planned) == linking | {HI["id"]}
    result = r.apply(inventory, planned)
    assert result["rows"][-1] == inventory["rows"][-1]
    assert all(row.get("disposition") == "open" for row in result["rows"][:-1])
    assert all("Open:" in p["note"] for p in planned.values())
    hi = planned[HI["id"]]
    assert hi["note"] == "Kept. " + HI["with"] + " Also kept."
    assert set(hi["proof"]["tests"]) == {"tests/x.py::kept", *HI["tests"]}
    again = r.plan(result, _collected()) | r.plan_heroic_inspiration(
        result, _collected()
    )
    assert again == planned


def test_it_refuses_drift_a_missing_node_or_a_foreign_note() -> None:
    inventory = _inventory()
    some = next(t for e in r.data.ROWS.values() for t in e["tests"])
    with pytest.raises(SystemExit, match="do not collect"):
        r.plan(inventory, _collected() - {some})
    inventory["rows"].append({**inventory["rows"][0], "id": "character_creation.x"})
    with pytest.raises(SystemExit, match="scope drift"):
        r.plan(inventory, _collected())
    inventory["rows"].pop()
    linked = next(k for k, e in r.data.ROWS.items() if e["status"] in r.LINKING)
    [row] = [x for x in inventory["rows"] if x["id"] == linked]
    row["note"] = "someone else's"
    with pytest.raises(SystemExit, match="another proof or note"):
        r.plan(inventory, _collected())
    hi = inventory["rows"][-2]
    hi["note"] = "the sentence moved"
    with pytest.raises(SystemExit, match="moved"):
        r.plan_heroic_inspiration(inventory, _collected())


def test_the_status_file_lists_every_row_once() -> None:
    text = r.status_markdown()
    assert all(text.count(f"| `{k}` |") == 1 for k in r.data.ROWS)
