"""The C24 inventory migration's own rules, on synthetic inputs (#231 M1)."""

from __future__ import annotations

import copy
import importlib.util
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("c24_migrate", HERE / "migrate.py")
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


# -- AC1 ---------------------------------------------------------------------

_ROWS = {
    "carried": _row(_case("applicable", "executed"), _case("inapplicable", "silent")),
    "named": _row(
        _case("applicable", "refused_naming"), _case("inapplicable", "silent")
    ),
    "masked": _row(_case("applicable", "refused_other", "x")),
    "omitted": _row(_case("applicable", "silent")),
    "overhold": _row(_case("inapplicable", "refused_naming")),
    "nocase": {"source": "x.md:1", "cases": []},
}


def _groups(monkeypatch: pytest.MonkeyPatch, **groups: dict[str, str]) -> None:
    base: dict[str, dict[str, str]] = {
        "carried_keys": {"carried": "c/carried"},
        "AC1_CREDIT": {"named": "t/n"},
        "AC1_ADDED": {},
        "AC1_PARTIAL": {"masked": "t/m"},
        "AC1_OPEN": {
            "omitted": "an omission AC1 records",
            "overhold": "an over-hold only: no applicable case",
            "nocase": "AC1 reviews it with no case",
        },
    }
    merged = {**base, **groups}
    carried = merged.pop("carried_keys")
    monkeypatch.setattr(d, "carried_keys", lambda: carried)
    for name, value in merged.items():
        monkeypatch.setattr(d, name, value)


def test_a_partitioned_ac1_plan_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    _groups(monkeypatch)
    m.ac1_plan(_ROWS, {"c/carried"})
    # A masked key may ride a carried row only while that row is not guarded.
    _groups(
        monkeypatch, carried_keys={"carried": "c/c", "masked": "c/open"}, AC1_PARTIAL={}
    )
    m.ac1_plan(_ROWS, {"c/c"})
    with pytest.raises(SystemExit, match="masked is refused only through"):
        m.ac1_plan(_ROWS, {"c/c", "c/open"})


@pytest.mark.parametrize(
    ("groups", "reason"),
    [
        ({"AC1_ADDED": {"carried": "c/x"}}, "more than one group"),
        ({"AC1_CREDIT": {}}, "no disposition: \\['named'\\]"),
        ({"AC1_CREDIT": {"named": "t/n", "gone": "t/g"}}, "no longer exist"),
        (
            {
                "carried_keys": {"carried": "c/carried", "omitted": "c/o"},
                "AC1_OPEN": {"overhold": "an over-hold", "nocase": "AC1 reviews it"},
            },
            "omitted has an omission",
        ),
        (
            {"AC1_CREDIT": {"named": "t/n", "masked": "t/m"}, "AC1_PARTIAL": {}},
            "only through",
        ),
        (
            {
                "AC1_OPEN": {
                    "omitted": "an omission",
                    "overhold": "an omission",
                    "nocase": "x",
                }
            },
            "overhold is called an omission",
        ),
        (
            {
                "AC1_OPEN": {
                    "omitted": "AC1 reviews it with no case",
                    "overhold": "x",
                    "nocase": "x",
                }
            },
            "omitted has cases",
        ),
        (
            {
                "AC1_OPEN": {
                    "omitted": "an over-hold only",
                    "overhold": "x",
                    "nocase": "x",
                }
            },
            "omitted is called an over-hold",
        ),
        (
            {
                "AC1_OPEN": {
                    "omitted": "x",
                    "overhold": "x",
                    "nocase": "an over-hold only",
                }
            },
            "nocase is called an over-hold",
        ),
    ],
)
def test_the_ac1_plan_refuses(
    monkeypatch: pytest.MonkeyPatch, groups: dict[str, Any], reason: str
) -> None:
    _groups(monkeypatch, **groups)
    with pytest.raises(SystemExit, match=reason):
        m.ac1_plan(_ROWS, {"c/carried"})


def test_a_carried_key_on_a_guarded_row_must_stay_credit_shaped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """C23 credited the key; on C24 its applicable cases only refuse through
    another contributor, so the guarded row it proves would lose its witness."""
    _groups(monkeypatch)
    rows = {**_ROWS, "carried": _ROWS["masked"]}
    with pytest.raises(SystemExit, match="carried is refused only through"):
        m.ac1_plan(rows, {"c/carried"})
    m.ac1_plan(rows, set())  # an open carried row may be masked


def test_the_ac1_ids_include_a_grouped_members_check(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(d, "AC1_CONTROLS", {"test_ctl": ("g",)})
    monkeypatch.setattr(d.d23, "AC1_COMPLETE", ["a1::complete"])
    rows = {"g": {"typed_entries": ["x"]}, "k": {}}
    ids = d.ac1(rows, "g", "k")
    assert d.A1 + "test_a_grouped_row_has_every_member_typed[g]" in ids
    assert d.A1 + "test_a_grouped_row_has_every_member_typed[k]" not in ids
    assert d.A1 + "test_ctl" in ids and ids[-1] == "a1::complete"
    assert d.ac1(rows) == []


# -- the migration -----------------------------------------------------------

BINDING = {
    "package_uuid": "pkg",
    "release_version": "rel",
    "override_set_uuid": "base-set",
    "manifest_version": "15b-manifest-15",
}
HEADER = {**d.EXPECTED_HEADER, **BINDING}
OLD = m.release_label(d.BASELINE_HEADER)
NEW = m.release_label(HEADER)
OLD_AC1 = {
    "k": _row(_case("applicable", "refused_naming"), _case("inapplicable", "silent"))
}
NEW_AC1 = {
    "k": _row(_case("applicable", "executed"), _case("inapplicable", "silent")),
    "n": _row(_case("applicable", "executed")),
}


def _scenario(monkeypatch: pytest.MonkeyPatch) -> tuple[Any, Any]:
    """One carried row (guarded, holding AC1 k), one credited, one partial."""
    for name, value in {
        "BASELINE_GUARDED": 1,
        "BASELINE_PROVED": 1,
        "AC1_CREDIT": {"n": "n"},
        "AC1_ADDED": {},
        "AC1_PARTIAL": {},
        "AC1_OPEN": {},
        "ADDED": {"c": ("Also more.", ["t::more"])},
        "NOTE_EDITS": {
            "c": [
                ("stale clause, ", "", "why"),
                ("kept on {release}.", "kept since C24.", "why"),
            ]
        },
        "RENAMED": {"t::old": ("t::renamed", "why")},
        "DROPPED": {"t::gone": "why"},
        "NEW": {"n": ("On {release}.", ["t::n"])},
        "PARTIAL": {"p": ("Partial on {release}. Open: x.", ["t::p"])},
        "NEGATIVES": {},
        "MUTATION_CONTROLS": {},
        "DIGEST_REVIEWED": {},
    }.items():
        monkeypatch.setattr(d, name, value)
    monkeypatch.setattr(d, "carried_keys", lambda: {"k": "c"})
    monkeypatch.setattr(d, "ac1", lambda rows, *keys: [f"a1::{k}" for k in keys])
    monkeypatch.setattr(d, "declared_negatives", lambda: dict(d.NEGATIVES))
    monkeypatch.setattr(inv, "PRIORITY_FINDINGS", {"n": "a finding"})
    monkeypatch.setattr(m, "injected", lambda tests: set())
    carried = {
        "id": "c",
        "disposition": G,
        "digest": "dc",
        "note": (
            f"On {OLD}: a stale clause, kept on {OLD}. "
            + m.ac1_sentence("k", OLD_AC1["k"], OLD)
        ),
        "proof": {
            "override_set_uuid": "own",
            "digest": "dc",
            "tests": ["t::old", "t::gone", "t::a", "a1::k"],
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


def _migrate(inventory: Any, baseline: Any) -> dict[str, Any]:
    result = m.migrate(inventory, baseline, OLD_AC1, NEW_AC1)
    return {r["id"]: r for r in result["rows"]}


def test_the_migration_carries_credits_and_links(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inventory, baseline = _scenario(monkeypatch)
    rows = _migrate(inventory, baseline)
    carried, new, part = rows["c"], rows["n"], rows["p"]
    assert carried["note"] == (
        f"On {NEW}: a kept since C24. "
        + m.ac1_sentence("k", NEW_AC1["k"], NEW)
        + " Also more."
    )
    assert "applicable cases executed" in carried["note"]
    assert carried["proof"]["tests"] == ["a1::k", "t::a", "t::more", "t::renamed"]
    assert carried["proof"]["override_set_uuid"] == "own"
    assert carried["proof"]["manifest_version"] == "15b-manifest-15"
    assert new["disposition"] == G and new["transition"]["from"] == OPEN
    assert new["note"] == (
        f"priority finding: a finding. On {NEW}. "
        + m.ac1_sentence("n", NEW_AC1["n"], NEW)
    )
    assert new["proof"]["tests"] == ["a1::n", "t::n"]
    assert new["proof"]["override_set_uuid"] == "base-set"
    assert part["disposition"] == OPEN and part["proof"]["tests"] == ["t::p"]
    assert "schema 36; review-15d-m1/recording-c24/" in NEW
    assert "schema 35; review-15d-m1/recording-c23/" in OLD


def _note(edit: str) -> Any:
    def apply(i: dict[str, Any], b: dict[str, Any], mp: pytest.MonkeyPatch) -> None:
        for rows in (i["rows"], b["rows"]):
            rows[0]["note"] = edit.format(note=rows[0]["note"], old=OLD)

    return apply


def _moved(i: dict[str, Any], b: dict[str, Any], mp: pytest.MonkeyPatch) -> None:
    next(r for r in i["rows"] if r["id"] == "n")["digest"] = "dn2"


@pytest.mark.parametrize(
    ("edit", "reason"),
    [
        (
            lambda i, b, mp: i.update(header={**HEADER, "adapter_version": "x"}),
            "not the recorded C24",
        ),
        (
            lambda i, b, mp: b.update(
                header={**d.BASELINE_HEADER, "manifest_version": "x"}
            ),
            "not the accepted C23",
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
            lambda i, b, mp: mp.setattr(
                d, "PARTIAL", {"p": ("Partial, all done.", ["t::p"])}
            ),
            "names nothing open",
        ),
        (
            lambda i, b, mp: (
                mp.setattr(d, "NEW", {"c": ("x", ["t::x"])}),
                mp.setattr(d, "AC1_CREDIT", {}),
                mp.setattr(d, "AC1_OPEN", {"n": "AC1 reviews it with no case"}),
                mp.setitem(NEW_AC1, "n", {"source": "x.md:1", "cases": []}),
            ),
            "already proved",
        ),
        (
            lambda i, b, mp: mp.setattr(d, "NOTE_EDITS", {"n": [("a", "b", "w")]}),
            "edits to rows the baseline does not prove",
        ),
        (
            lambda i, b, mp: mp.setattr(inv, "PRIORITY_FINDINGS", {"z": "f"}),
            "priority findings with no",
        ),
        (
            lambda i, b, mp: mp.setattr(d, "DROPPED", {"t::nope": "w"}),
            "no carried row links",
        ),
        (_note("A rewritten note."), "AC1 k's C23 sentence once"),
        (_note("{note} {note}"), "AC1 k's C23 sentence once"),
        (
            lambda i, b, mp: mp.setattr(d, "NOTE_EDITS", {"c": [("absent", "", "w")]}),
            "'absent' exactly once",
        ),
        (_note("{note} As on the recorded C23."), "still names C23"),
        (
            lambda i, b, mp: mp.setattr(m, "injected", lambda t: {"t::n"}),
            "not declared a negative",
        ),
        (
            lambda i, b, mp: mp.setattr(d, "NEGATIVES", {"t::zz": "r"}),
            "not linked or not injected",
        ),
        (
            lambda i, b, mp: (
                mp.setattr(d, "NEGATIVES", {"t::p": "r"}),
                mp.setattr(m, "injected", lambda t: {"t::p"}),
            ),
            "p is proved by negative controls alone",
        ),
        (
            lambda i, b, mp: i["rows"][0].update(note="edited"),
            "differs from the baseline",
        ),
        (
            lambda i, b, mp: b["rows"][2].update(disposition="gm_judged"),
            "p is not open in the baseline",
        ),
        (
            lambda i, b, mp: i["rows"][1].update(disposition="gm_judged"),
            "n is not open in the working file",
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
        (
            lambda i, b, mp: i["rows"].append(
                {"id": "x", "disposition": G, "digest": "dx", "proof": {"tests": []}}
            ),
            "proofs outside",
        ),
    ],
)
def test_the_migration_refuses(
    monkeypatch: pytest.MonkeyPatch, edit: Any, reason: str
) -> None:
    inventory, baseline = _scenario(monkeypatch)
    edit(inventory, baseline, monkeypatch)
    with pytest.raises(SystemExit, match=reason):
        _migrate(inventory, baseline)


def test_a_dropped_negative_is_neither_linked_nor_required(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inventory, baseline = _scenario(monkeypatch)
    monkeypatch.setattr(d, "NEGATIVES", {"t::gone": "a control C24 retires"})
    rows = _migrate(inventory, baseline)
    assert "t::gone" not in rows["c"]["proof"]["tests"]


def test_a_linked_mutation_control_beside_positive_evidence_passes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inventory, baseline = _scenario(monkeypatch)
    monkeypatch.setattr(d, "MUTATION_CONTROLS", {"t::a": "minimum=99"})
    assert "t::a" in _migrate(inventory, baseline)["c"]["proof"]["tests"]


@pytest.mark.parametrize(
    ("controls", "traced", "reason"),
    [
        ({"t::zz": "w"}, set(), "mutation controls not linked"),
        ({"t::a": "w"}, {"t::a"}, "mutation controls not linked, or traced"),
        ({"t::p": "w"}, set(), "p is proved by negative controls alone"),
    ],
)
def test_a_mutation_control_is_refused(
    monkeypatch: pytest.MonkeyPatch, controls: Any, traced: Any, reason: str
) -> None:
    inventory, baseline = _scenario(monkeypatch)
    monkeypatch.setattr(d, "MUTATION_CONTROLS", controls)
    monkeypatch.setattr(m, "injected", lambda tests: traced)
    if traced:
        monkeypatch.setattr(d, "NEGATIVES", dict.fromkeys(traced, "r"))
    with pytest.raises(SystemExit, match=reason):
        _migrate(inventory, baseline)


def test_a_reviewed_digest_move_takes_the_new_digest(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inventory, baseline = _scenario(monkeypatch)
    _moved(inventory, baseline, monkeypatch)
    monkeypatch.setattr(d, "DIGEST_REVIEWED", {"n": ("dn", "dn2", "C24 adds a fact")})
    assert _migrate(inventory, baseline)["n"]["proof"]["digest"] == "dn2"


# -- the shipped data --------------------------------------------------------


def test_the_data_is_disjoint_and_every_partial_names_what_is_open() -> None:
    assert not d.NEW.keys() & d.PARTIAL.keys()
    assert not set(d.AC1_CREDIT.values()) & set(d.PARTIAL)
    for note, _ in d.PARTIAL.values():
        assert "Open:" in note
    for old, new, why in d.DIGEST_REVIEWED.values():
        assert old != new and old.startswith("sha256:") and new.startswith("sha256:")
        assert why
    assert not d.DROPPED.keys() & d.NEGATIVES.keys()


def test_no_linked_id_is_dropped_or_the_unlinked_governance_test() -> None:
    linked = {
        t
        for group in (d.ADDED, d.NEW, d.PARTIAL)
        for _, tests in group.values()
        for t in tests
    }
    assert not linked & d.DROPPED.keys()
    assert d._GOVERNS_UNLINKED not in linked
    assert all("::" in t and not t.endswith("::") for t in linked)


def test_every_note_edit_names_its_reason_and_the_c24_label_only() -> None:
    for edits in d.NOTE_EDITS.values():
        for was, now, why in edits:
            assert was and why and was != now
            assert "C23 (" not in now
