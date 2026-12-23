"""Self-test of the m1-evidence refresh's header pin and rebinding (synthetic;
no inventory read). venv/Scripts/python.exe -m pytest -q --no-cov <this>"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

_spec = importlib.util.spec_from_file_location(
    "m1_evidence_tool", Path(__file__).with_name("refresh.py")
)
assert _spec and _spec.loader
tool: Any = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)

BINDING = {k: "v" for k in tool.inv._PROOF_BINDING}
WAS, NOW = tool.d.HEADER_CHANGE["adapter_version"]


def _base() -> dict[str, Any]:
    header = {**BINDING, "adapter_version": WAS, "retired": []}
    row = {"id": "r", "digest": "x", "proof": {**header, "digest": "x", "tests": []}}
    row["proof"].pop("retired")
    return {"header": header, "rows": [row]}


def _membership(**header: str) -> Any:
    gen = {**BINDING, "adapter_version": NOW, **header}
    return SimpleNamespace(header=gen, rows={"r": {"digest": "x"}})


def test_the_pinned_move_rebinds_every_proof() -> None:
    result = tool.rebind(_base(), _membership())
    assert result["header"]["adapter_version"] == NOW
    assert result["rows"][0]["proof"]["adapter_version"] == NOW


def test_an_unpinned_header_move_refuses() -> None:
    with pytest.raises(SystemExit, match="header moved"):
        tool.rebind(_base(), _membership(manifest_version="other"))


def test_a_moved_generated_row_refuses() -> None:
    moved = _membership()
    moved.rows["r"]["digest"] = "y"
    with pytest.raises(SystemExit, match="generated fields"):
        tool.rebind(_base(), moved)
