"""Synthetic self-test of the version-move ``record`` and the drafts gate.

    venv/Scripts/python.exe -m pytest -q --no-cov -p no:cacheprovider \
        review-15d-m1/m1-reaction-resolution-inv/test_refresh.py
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("rr_refresh", HERE / "refresh.py")
assert _spec and _spec.loader
rr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rr)

WAS, NOW = rr.d.EXCLUSION_CHANGE
GAINED, LABELS = "row.gaining/inputs", ("contest", "start_encounter")


def _header(adapter: str, manifest: str, exclusion: str) -> dict[str, Any]:
    return {
        "adapter_version": adapter,
        "manifest_version": manifest,
        "exclusions": ["other", exclusion],
        "oracle_file": "srd-x-c27.json",
        "oracle_sha256": "sha256:" + "a" * 64,
        "projection_uuid": "p" * 36,
        "representation_schema": "5d-representation-schema-39",
        "package_uuid": "pkg",
        "release_version": "rel",
        "override_set_uuid": "ovr",
        "retired": [],
    }


@pytest.fixture
def case(monkeypatch: pytest.MonkeyPatch) -> tuple[dict[str, Any], Any]:
    monkeypatch.setattr(rr.d, "INPUTS_GAINED", {GAINED: LABELS})
    (a0, a1), (m0, m1) = (
        rr.d.HEADER_CHANGE["adapter_version"],
        rr.d.HEADER_CHANGE["manifest_version"],
    )
    bh = _header(a0, m0, WAS)
    proof = {k: bh[k] for k in rr.inv._PROOF_BINDING} | {"digest": "d1"}
    base = {
        "header": bh,
        "rows": [
            {"id": "proved", "digest": "d1", "proof": proof | {"tests": ["t"]}},
            {"id": GAINED, "digest": "d2", "certificate_inputs": ["x"]},
        ],
    }
    gen_header = {k: v for k, v in _header(a1, m1, NOW).items() if k != "retired"}
    membership = SimpleNamespace(
        header=gen_header,
        rows={
            "proved": {"digest": "d1"},
            GAINED: {"digest": "d2", "certificate_inputs": sorted({"x", *LABELS})},
        },
    )
    return base, membership


def test_a_version_move_rebinds_every_proof_and_gains_the_inputs(
    case: tuple[dict[str, Any], Any],
) -> None:
    base, membership = case
    result, moved = rr.record(base, membership)
    assert moved == set()
    proof = result["rows"][0]["proof"]
    assert proof["adapter_version"] == rr.d.HEADER_CHANGE["adapter_version"][1]
    assert proof["manifest_version"] == rr.d.HEADER_CHANGE["manifest_version"][1]
    assert result["rows"][1]["certificate_inputs"] == sorted({"x", *LABELS})
    assert result["header"]["exclusions"] == ["other", NOW]
    assert base["rows"][0]["proof"]["adapter_version"] != proof["adapter_version"]


@pytest.mark.parametrize(
    ("spoil", "why"),
    [
        ("digest", "moved unpinned"),
        ("exclusion", "the exclusions moved"),
        ("label", "the release label moved"),
        ("header", "the header moved"),
        ("unpinned_inputs", "moved unpinned"),
        ("unmoved_inputs", "inputs did not move"),
        ("proof_digest", "bound to another digest"),
    ],
)
def test_any_other_move_refuses(
    case: tuple[dict[str, Any], Any],
    monkeypatch: pytest.MonkeyPatch,
    spoil: str,
    why: str,
) -> None:
    base, membership = case
    if spoil == "digest":
        membership.rows["proved"]["digest"] = "d9"
    elif spoil == "exclusion":
        membership.header["exclusions"] = ["other", "something else"]
    elif spoil == "label":
        # A header move the label reads, with HEADER_CHANGE allowing it.
        membership.header["oracle_file"] = "srd-x-c28.json"
        monkeypatch.setattr(
            rr.d,
            "HEADER_CHANGE",
            {**rr.d.HEADER_CHANGE, "oracle_file": ("srd-x-c27.json", "srd-x-c28.json")},
        )
    elif spoil == "header":
        membership.header["package_uuid"] = "pkg2"
    elif spoil == "unpinned_inputs":
        membership.rows[GAINED]["certificate_inputs"] = ["x", "begin_turn"]
    elif spoil == "unmoved_inputs":
        membership.rows[GAINED]["certificate_inputs"] = ["x"]
    else:
        base["rows"][0]["proof"]["digest"] = "d0"
    with pytest.raises(SystemExit, match=why):
        rr.record(base, membership)


def test_every_draft_is_pending(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rr, "_detect", lambda linked, collected: [])
    monkeypatch.setattr(rr.d, "DRAFTS", ("a", "b"))
    assert rr.detect(set(), set()) == ["draft: a", "draft: b"]
    monkeypatch.setattr(rr.d, "DRAFTS", ())
    assert rr.detect(set(), set()) == []


def test_every_module_reads_this_batchs_data() -> None:
    assert rr.ci.d is rr.ri.d is rr.ev.d is rr.d
    assert rr.ci.record is rr.record and rr.ri.detect is rr.detect
    assert rr.d.BASE == "87864fde"
    imported = rr.d.rd.APPENDS["monsters.sphinxes.sphinx_of_wonder"]
    assert imported is rr.d._PROFILE_WAS
