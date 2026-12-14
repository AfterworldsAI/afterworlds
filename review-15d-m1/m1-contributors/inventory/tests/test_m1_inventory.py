"""The C23 inventory migration's own rules, on synthetic inputs (#231 M1)."""

from __future__ import annotations

import copy
import importlib.util
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("m1_migrate", HERE / "migrate.py")
assert _spec and _spec.loader
m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m)
d, c21, inv = m.d, m.c21, m.inv

G, OPEN = "guarded_refusal", "open"


def _case(role: str, expect: str, masked_by: str | None = None) -> dict[str, Any]:
    case = {"role": role, "expect": expect}
    return {**case, "masked_by": masked_by} if masked_by else case


def _row(*cases: dict[str, Any], finding: str = "") -> dict[str, Any]:
    return {"source": "x.md:1", "cases": list(cases), "finding": finding}


# -- the tracer ----------------------------------------------------------------


def test_the_trace_does_not_depend_on_which_file_of_a_cycle_comes_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``helpers`` injects and imports ``user``, which uses it: C21's single
    pass reads ``user`` as clean when ``helpers`` is entered first."""
    pkg = tmp_path / "t"
    pkg.mkdir()
    (pkg / "helpers.py").write_text(
        "from t.user import X\n\ndef stripped():\n    return EffectiveFact(X)\n"
    )
    (pkg / "user.py").write_text(
        "from t.helpers import stripped\n\nX = 1\n\n"
        "def test_uses():\n    stripped()\n"
    )
    monkeypatch.chdir(tmp_path)
    user = "t/user.py::test_uses"
    seen: dict[Path, Any] = {}
    c21._tainted(tmp_path / "t/helpers.py", tmp_path, seen)
    assert "stripped" not in c21._tainted(tmp_path / "t/user.py", tmp_path, seen)[0]
    assert m.injected({user, "t/helpers.py::test_none"}) == {user}


# -- AC1 ---------------------------------------------------------------------


def test_the_ac1_sentence_says_what_the_cases_say() -> None:
    row = _row(
        _case("applicable", "executed"),
        _case("applicable", "refused_naming"),
        _case("applicable", "refused_other", "other.rule"),
        _case("inapplicable", "silent"),
        _case("inapplicable", "refused_naming"),
        finding="over-refuses",
    )
    assert m.ac1_sentence("k", row, "R") == (
        "AC1 k (x.md:1) on R: applicable cases executed; refused before any die, "
        "naming it; refused before any die through other.rule; an inapplicable "
        "case plays; an inapplicable case also refuses (an accepted "
        "over-refusal). AC1 finding: over-refuses"
    )
    holder_wide = _row(_case("applicable", "refused_naming"))
    assert m.ac1_sentence("k", holder_wide, "R").endswith(
        "no inapplicable case pairs it (refused holder-wide)."
    )


_ROWS = {
    "named": _row(
        _case("applicable", "refused_naming"), _case("inapplicable", "silent")
    ),
    "masked": _row(_case("applicable", "refused_other", "x")),
    "omitted": _row(_case("applicable", "silent")),
    "nocase": {"source": "x.md:1", "cases": []},
}


def _groups(monkeypatch: pytest.MonkeyPatch, **groups: dict[str, str]) -> None:
    base = {
        "AC1_CREDIT": {"named": "t/n"},
        "AC1_ADDED": {},
        "AC1_PARTIAL": {"masked": "t/m"},
        "AC1_OPEN": {
            "omitted": "an omission AC1 records",
            "nocase": "AC1 reviews it with no case",
        },
    }
    for name, value in {**base, **groups}.items():
        monkeypatch.setattr(d, name, value)


def test_a_partitioned_ac1_plan_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    _groups(monkeypatch)
    m.ac1_plan(_ROWS, set())
    # A masked row may add to a carried row only while that row stays open.
    _groups(monkeypatch, AC1_PARTIAL={}, AC1_ADDED={"masked": "carried/open"})
    m.ac1_plan(_ROWS, {"carried/open"})
    with pytest.raises(SystemExit, match="only through another contributor"):
        m.ac1_plan(_ROWS, set())


@pytest.mark.parametrize(
    ("groups", "reason"),
    [
        ({"AC1_ADDED": {"named": "c/x"}}, "more than one group"),
        ({"AC1_CREDIT": {}}, "no disposition: \\['named'\\]"),
        ({"AC1_CREDIT": {"named": "t/n", "gone": "t/g"}}, "no longer exist"),
        (
            {
                "AC1_CREDIT": {"named": "t/n", "omitted": "t/o"},
                "AC1_OPEN": {"nocase": "AC1 reviews it with no case"},
            },
            "omission",
        ),
        (
            {"AC1_CREDIT": {"named": "t/n", "masked": "t/m"}, "AC1_PARTIAL": {}},
            "only through",
        ),
        (
            {"AC1_OPEN": {"omitted": "an omission", "nocase": "an omission"}},
            "no case is silent",
        ),
        (
            {"AC1_OPEN": {"omitted": "AC1 reviews it with no case", "nocase": "x"}},
            "has cases",
        ),
    ],
)
def test_the_ac1_plan_refuses(
    monkeypatch: pytest.MonkeyPatch, groups: dict[str, Any], reason: str
) -> None:
    _groups(monkeypatch, **groups)
    with pytest.raises(SystemExit, match=reason):
        m.ac1_plan(_ROWS, set())


# -- the migration -----------------------------------------------------------

BINDING = {
    "package_uuid": "pkg",
    "release_version": "rel",
    "override_set_uuid": "base-set",
    "manifest_version": "15b-manifest-14",
}
HEADER = {**d.EXPECTED_HEADER, **BINDING}
OLD_LABEL = c21.release_label(d.BASELINE_HEADER)


def _scenario(monkeypatch: pytest.MonkeyPatch) -> tuple[Any, Any]:
    """One carried row (guarded), one credited, one partial."""
    for name, value in {
        "BASELINE_GUARDED": 1,
        "BASELINE_PROVED": 1,
        "AC1_CREDIT": {},
        "AC1_ADDED": {},
        "AC1_PARTIAL": {},
        "AC1_OPEN": {},
        "ADDED": {"c": ("Also more.", ["t::more"])},
        "NOTE_EDITS": {"c": [("stale clause, ", "", "why")]},
        "RENAMED": {"t::old": ("t::renamed", "why")},
        "DROPPED": {"t::gone": "why"},
        "NEW": {"n": ("On {release}.", ["t::n"])},
        "PARTIAL": {"p": ("Partial on {release}. Open: x.", ["t::p"])},
        "NEGATIVES": {},
        "DIGEST_REVIEWED": {},
    }.items():
        monkeypatch.setattr(d, name, value)
    monkeypatch.setattr(inv, "PRIORITY_FINDINGS", {"n": "a finding"})
    monkeypatch.setattr(c21, "NEGATIVES", {})
    monkeypatch.setattr(c21, "unusable_evidence", lambda tests: [])
    carried = {
        "id": "c",
        "disposition": G,
        "digest": "dc",
        "note": f"On {OLD_LABEL}: a stale clause, kept.",
        "proof": {
            "override_set_uuid": "own",
            "digest": "dc",
            "tests": ["t::old", "t::gone", "t::a"],
        },
    }
    baseline = {
        "header": {**d.BASELINE_HEADER},
        "rows": [
            carried,
            {"id": "n", "disposition": OPEN, "digest": "dn"},
            {"id": "p", "disposition": OPEN, "digest": "dp"},
        ],
    }
    return {"header": HEADER, "rows": copy.deepcopy(baseline["rows"])}, baseline


def test_the_migration_carries_credits_and_links(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inventory, baseline = _scenario(monkeypatch)
    rows = {r["id"]: r for r in m.migrate(inventory, baseline, {})["rows"]}
    label = m.release_label(HEADER)
    carried, new, part = rows["c"], rows["n"], rows["p"]
    assert carried["note"] == f"On {label}: a kept. Also more."
    assert carried["proof"]["tests"] == ["t::a", "t::more", "t::renamed"]
    assert carried["proof"]["override_set_uuid"] == "own"
    assert carried["proof"]["manifest_version"] == "15b-manifest-14"
    assert new["disposition"] == G and new["transition"]["from"] == OPEN
    assert new["note"] == f"priority finding: a finding. On {label}."
    assert new["proof"]["override_set_uuid"] == "base-set"
    assert part["disposition"] == OPEN and part["proof"]["tests"] == ["t::p"]
    assert "schema 35; review-15d-m1/recording-c23/" in label


def _moved(i: dict[str, Any], b: dict[str, Any], mp: pytest.MonkeyPatch) -> None:
    next(r for r in i["rows"] if r["id"] == "n")["digest"] = "dn2"


@pytest.mark.parametrize(
    ("edit", "reason"),
    [
        (
            lambda i, b, mp: i.update(header={**HEADER, "adapter_version": "x"}),
            "not the recorded C23",
        ),
        (
            lambda i, b, mp: b.update(
                header={**d.BASELINE_HEADER, "manifest_version": "x"}
            ),
            "not the merged C21",
        ),
        (
            lambda i, b, mp: mp.setattr(d, "BASELINE_GUARDED", 2),
            "guards 1 and proves 1",
        ),
        (
            lambda i, b, mp: mp.setattr(d, "PARTIAL", {"n": ("Open: x", ["t::x"])}),
            "both credited and partial",
        ),
        (
            lambda i, b, mp: mp.setattr(d, "NEW", {"c": ("x", ["t::x"])}),
            "already proved",
        ),
        (lambda i, b, mp: mp.setattr(d, "ADDED", {"n": ("x", [])}), "added to rows"),
        (
            lambda i, b, mp: mp.setattr(inv, "PRIORITY_FINDINGS", {"z": "f"}),
            "priority findings with no",
        ),
        (
            lambda i, b, mp: mp.setattr(d, "RENAMED", {"t::nope": ("t::y", "w")}),
            "no carried row links",
        ),
        (
            lambda i, b, mp: mp.setattr(d, "NOTE_EDITS", {"c": [("absent", "", "w")]}),
            "exactly once",
        ),
        (
            lambda i, b, mp: mp.setattr(c21, "unusable_evidence", lambda t: ["t::n"]),
            "not declared a negative",
        ),
        (
            lambda i, b, mp: mp.setattr(d, "NEGATIVES", {"t::zz": "r"}),
            "not linked or not injected",
        ),
        (
            lambda i, b, mp: (
                mp.setattr(d, "NEGATIVES", {"t::p": "r"}),
                mp.setattr(c21, "unusable_evidence", lambda t: ["t::p"]),
            ),
            "p is proved by negative controls alone",
        ),
        (
            lambda i, b, mp: i["rows"][0].update(note="edited"),
            "differs from the baseline",
        ),
        (
            lambda i, b, mp: b["rows"][1].update(disposition="gm_judged"),
            "n is not open in the baseline",
        ),
        (
            lambda i, b, mp: i["rows"][2].update(disposition="gm_judged"),
            "p is not open in the working file",
        ),
        (_moved, "digest moved dn -> dn2: pin it"),
        (
            lambda i, b, mp: (
                _moved(i, b, mp),
                mp.setattr(d, "DIGEST_REVIEWED", {"n": ("dn", "other", "w")}),
            ),
            "pin it",
        ),
        (
            lambda i, b, mp: mp.setattr(d, "DIGEST_REVIEWED", {"p": ("dp", "dp", "w")}),
            "did not move",
        ),
    ],
)
def test_the_migration_refuses(
    monkeypatch: pytest.MonkeyPatch, edit: Any, reason: str
) -> None:
    inventory, baseline = _scenario(monkeypatch)
    edit(inventory, baseline, monkeypatch)
    with pytest.raises(SystemExit, match=reason):
        m.migrate(inventory, baseline, {})


def test_a_reviewed_digest_move_takes_the_new_digest(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inventory, baseline = _scenario(monkeypatch)
    _moved(inventory, baseline, monkeypatch)
    monkeypatch.setattr(d, "DIGEST_REVIEWED", {"n": ("dn", "dn2", "C23 adds a fact")})
    rows = {r["id"]: r for r in m.migrate(inventory, baseline, {})["rows"]}
    assert rows["n"]["proof"]["digest"] == "dn2"


# -- the shipped data --------------------------------------------------------


def test_the_data_is_disjoint_and_every_partial_names_what_is_open() -> None:
    assert not d.NEW.keys() & d.PARTIAL.keys()
    assert not set(d.AC1_CREDIT.values()) & set(d.PARTIAL)
    for note, _ in d.PARTIAL.values():
        assert "Open:" in note
    for old, new, why in d.DIGEST_REVIEWED.values():
        assert old != new and old.startswith("sha256:") and why
