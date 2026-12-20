"""Refresh the C25 inventory for M1 damage reporting and award delivery (CRD
Issue 15d, #231): the integrated-play refresh
(``../m1-integrated-inventory/refresh.py``, loaded by path, unchanged) run on
this batch's data (``damage_refresh.py``) against ``BASE`` = ``5d2d3a96``.
Its rules hold unchanged; the previous refresh's AC1 keys and controls stay
linked and checked as carried keys.

    venv/Scripts/python.exe review-15d-m1/m1-damage-inventory/refresh.py \
        [--dry | --collect]

``--dry`` checks structure with every linked ID assumed passed and writes
nothing; ``--collect`` reports linked IDs that do not collect and writes
nothing; no flag runs every linked ID once and writes ``inventory.json``.
"""

from __future__ import annotations

import importlib.util
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent


def _load(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader  # noqa: S101 - a fixed, committed path
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ip = _load(
    "integrated_refresh_tool",
    HERE.parents[0] / "m1-integrated-inventory" / "refresh.py",
)
sys.path.insert(0, str(HERE))
import damage_refresh as p  # noqa: E402

prev = ip.p


def links() -> dict[str, str]:
    """Every linked AC1 key: the chain's, the previous refresh's (now carried
    in ``BASE``'s catalogue) and this batch's."""
    return {**ip._earlier_links(), **prev.AC1_NEW, **p.AC1_NEW}


def ac1_ids(catalogue: Mapping[str, Mapping[str, Any]], *keys: str) -> set[str]:
    controls = {**prev.AC1_CONTROLS_NEW, **p.AC1_CONTROLS_NEW}
    return ip.c25m.ac1_ids(catalogue, *keys) | {
        ip.d.A1 + t for t, named in controls.items() if set(named) & set(keys)
    }


ip.r.links = ip.links = links
ip.ac1_ids = ac1_ids
ip.p = p

if __name__ == "__main__":
    args = sys.argv[1:]
    if args not in ([], ["--dry"], ["--collect"]):
        raise SystemExit("usage: refresh.py [--dry | --collect]")
    ip.main(args[0] if args else None)
