"""Self-check of refresh.py's planning on a synthetic inventory (run by
path: ``pytest review-15d-m1/m1-profiles/test_refresh.py``). Not play
evidence and not linked by any row."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest

_spec = importlib.util.spec_from_file_location(
    "m1_profiles_refresh", Path(__file__).with_name("refresh.py")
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


def _row(key: str, initiative: str) -> dict[str, Any]:
    return {
        "id": key,
        "kind": "creature",
        "component": None,
        "initiative": initiative,
        "digest": f"sha256:{key}",
        "disposition": "open",
    }


def _inventory(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    monkeypatch.setattr(r, "PROFILES", 4)
    monkeypatch.setattr(r, "COUNTS", {"admitted": 2, "sunlight": 1, "unprinted": 1})
    other = {"id": "x/y", "kind": "spell", "component": "y", "note": "kept"}
    return {
        "header": HEADER,
        "rows": [
            _row("animals.wolf", "admitted"),
            _row(r.STALKER, "admitted"),
            _row(r.KOBOLD, "sunlight"),
            _row(r.GIANT_INSECT, "unprinted"),
            other,
        ],
    }


def _collected(inventory: dict[str, Any]) -> set[str]:
    """Every ID the plan wants, plus parametrized siblings to select from."""
    wanted = {t for row in inventory["rows"][:4] for t in r.links(row, set())}
    return wanted | {
        r.SUN + f"test_x[sunlight-start_encounter-{r.KOBOLD}]",
        r.SUN + "test_x[sunlight-start_encounter-monsters.wight.wight]",
        r.P + f"test_y[join_encounter-{r.GIANT_INSECT}]",
        r.CREATED + f"test_z[{r.GIANT_INSECT}-spells.giant_insect]",
        r.CREATED + "test_z[animals.wolf-spells.giant_insect-after_creator]",
        r.P + f"test_w[{r.STALKER}-7-22]",
    }


def test_each_class_links_its_own_nodes_and_nothing_else_moves(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inventory = _inventory(monkeypatch)
    planned = r.plan(inventory, _collected(inventory))
    assert set(planned) == {"animals.wolf", r.STALKER, r.KOBOLD, r.GIANT_INSECT}
    tests = {k: v["proof"]["tests"] for k, v in planned.items()}
    assert r.SUN + f"test_x[sunlight-start_encounter-{r.KOBOLD}]" in tests[r.KOBOLD]
    assert not any("wight" in t for t in tests[r.KOBOLD])
    insect = tests[r.GIANT_INSECT]
    assert r.CREATED + f"test_z[{r.GIANT_INSECT}-spells.giant_insect]" in insect
    assert not any("animals.wolf" in t for t in insect)
    assert set(r.DELIVERED[r.GIANT_INSECT]) <= set(insect)
    # The stalker links its runtime regressions and delivered Turn.
    stalker = tests[r.STALKER]
    assert set(r.DELIVERED[r.STALKER]) <= set(stalker)
    assert any(t.startswith(r.STAND) for t in stalker)
    assert r.P + f"test_w[{r.STALKER}-7-22]" in stalker
    assert "two d20s keeping the higher" in planned[r.STALKER]["note"]
    assert all("Open:" in v["note"] for v in planned.values())
    proof = planned["animals.wolf"]["proof"]
    assert proof["digest"] == "sha256:animals.wolf" and proof["projection_uuid"] == "j"
    result = r.apply(inventory, planned)
    assert result["rows"][4] == inventory["rows"][4]
    assert all(row["disposition"] == "open" for row in result["rows"][:4])
    # Idempotent: the written result plans to itself.
    assert r.plan(result, _collected(inventory)) == planned


def test_it_refuses_a_missing_node_a_claimed_row_or_a_foreign_proof(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inventory = _inventory(monkeypatch)
    collected = _collected(inventory)
    with pytest.raises(SystemExit, match="do not collect"):
        r.plan(inventory, collected - {r.SHARED[0]})
    inventory["rows"][0]["disposition"] = "guarded_refusal"
    with pytest.raises(SystemExit, match="not open"):
        r.plan(inventory, collected)
    inventory["rows"][0]["disposition"] = "open"
    inventory["rows"][0]["note"] = "someone else's"
    with pytest.raises(SystemExit, match="another proof or note"):
        r.plan(inventory, collected)
    inventory["rows"][0].pop("note")
    inventory["rows"].pop()
    inventory["rows"].pop()
    with pytest.raises(SystemExit, match="profile rows"):
        r.plan(inventory, collected)


def test_write_refuses_a_header_behind_the_code_adapter() -> None:
    with pytest.raises(SystemExit, match="regenerate the header"):
        r.require_bound({**HEADER, "adapter_version": "15b-d20-26"})
    r.require_bound({**HEADER, "adapter_version": r.ADAPTER_VERSION})


def test_extras_expand_to_every_collected_parametrization() -> None:
    steed = _row(r.STEED, "unprinted")
    name = r.EXTRAS[r.STEED][2]
    collected = {f"{name}[a]", f"{name}[b]", f"{name}_not_this[a]"}
    got = r.links(steed, collected)
    assert {f"{name}[a]", f"{name}[b]"} <= set(got)
    assert f"{name}_not_this[a]" not in got
    # An extra absent from the collection stays named, so plan() refuses it.
    assert r.EXTRAS[r.STEED][0] in got
    assert "ridden or unstated steed refuses" in r.note(steed)
    assert r.note(_row(r.GIANT_FLY, "admitted")) != r.NOTES["ordinary"]
