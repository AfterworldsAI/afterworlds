"""The C24 refresh's own rules, on synthetic inputs (#231 M1)."""

from __future__ import annotations

import copy
import importlib.util
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("c24_refresh_tool", HERE / "refresh.py")
assert _spec and _spec.loader
t = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(t)
r, d, m = t.r, t.d, t.m

HEADER = {**d.EXPECTED_HEADER}


def _written() -> dict[str, Any]:
    return {
        "header": HEADER,
        "rows": [
            {
                "id": "a",
                "disposition": "guarded_refusal",
                "note": "Old claim. Kept.",
                "proof": {"tests": ["t::a", "t::gone"]},
            },
            {
                "id": "b",
                "disposition": "guarded_refusal",
                "note": "B.",
                "proof": {"tests": ["t::b"]},
            },
            {"id": "c", "disposition": "open", "note": ""},
        ],
    }


@pytest.fixture(autouse=True)
def _data(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in {
        "NOTE_EDITS": {"a": [("Old claim.", "New claim.", "why")]},
        "ADDED": {"a": ["t::new"]},
        "DROPPED": {"t::gone": "why"},
        "NEGATIVES": {},
        "UNLINKED": {"t::never": "why"},
    }.items():
        monkeypatch.setattr(r, name, value)
    monkeypatch.setattr(t, "_links", lambda: {})
    monkeypatch.setattr(d, "declared_negatives", lambda: {})
    monkeypatch.setattr(d, "MUTATION_CONTROLS", {})
    monkeypatch.setattr(m, "injected", lambda tests: set())


def test_the_refresh_edits_links_and_keeps_everything_else() -> None:
    written = _written()
    rows = {x["id"]: x for x in t.refresh(written, {})["rows"]}
    assert rows["a"]["note"] == "New claim. Kept."
    assert rows["a"]["proof"]["tests"] == ["t::a", "t::new"]
    assert rows["b"] == written["rows"][1] and rows["c"] == written["rows"][2]
    assert written["rows"][0]["note"] == "Old claim. Kept."  # input untouched


def _edit(**changes: Any) -> Any:
    def apply(w: dict[str, Any], mp: pytest.MonkeyPatch) -> None:
        for name, value in changes.items():
            mp.setattr(r, name, value)

    return apply


@pytest.mark.parametrize(
    ("edit", "reason"),
    [
        (
            lambda w, mp: w.update(header={**HEADER, "adapter_version": "x"}),
            "not the recorded C24",
        ),
        (_edit(ADDED={"c": ["t::x"]}), "carry no proof: \\['c'\\]"),
        (_edit(DROPPED={"t::nope": "w"}), "no row links"),
        (_edit(NOTE_EDITS={"a": [("absent", "", "w")]}), "exactly once"),
        (
            lambda w, mp: w["rows"][0].update(note="Old claim. Old claim."),
            "exactly once",
        ),
        (
            lambda w, mp: mp.setattr(m, "injected", lambda tests: {"t::new"}),
            "not declared a negative",
        ),
        (
            lambda w, mp: (
                mp.setattr(r, "NEGATIVES", {"t::b": "r"}),
                mp.setattr(m, "injected", lambda tests: {"t::b"}),
            ),
            "b is proved by negative controls alone",
        ),
        (_edit(ADDED={"a": ["t::never[x]"]}), "not linkable are linked"),
        (
            lambda w, mp: mp.setattr(t, "_links", lambda: {"b": ["k"]}),
            "AC1 k's sentence",
        ),
    ],
)
def test_the_refresh_refuses(
    monkeypatch: pytest.MonkeyPatch, edit: Any, reason: str
) -> None:
    written = copy.deepcopy(_written())
    edit(written, monkeypatch)
    catalogue = {"k": {"source": "x.md:1", "cases": []}}
    with pytest.raises(SystemExit, match=reason):
        t.refresh(written, catalogue)


def test_the_shipped_refresh_data_targets_four_rows_and_keeps_its_reasons() -> None:
    spec = importlib.util.spec_from_file_location("shipped", HERE / "c24_refresh.py")
    assert spec and spec.loader
    r = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(r)
    assert set(r.NOTE_EDITS) | set(r.ADDED) == {r.ORC, r.WARRIOR, r.THAUM, r.MAGIC}
    for edits in r.NOTE_EDITS.values():
        for was, now, why in edits:
            assert was and now and why and was != now
    assert not set(r.NEGATIVES) - {x for ids in r.ADDED.values() for x in ids}
