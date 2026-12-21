"""Refresh the C25 inventory for M1 contributor precision and choice repair
(CRD Issue 15d, #231): the integrated-play refresh
(``../m1-integrated-inventory/refresh.py``, as the damage refresh loads it,
``../m1-damage-inventory/refresh.py``, both unchanged) run on this batch's
data (``repair_refresh.py``) against ``BASE`` = ``0eecdc10``. Its rules hold
unchanged; every earlier refresh's AC1 keys and controls stay linked and
checked as carried keys, and an AC1 key's unlinked reason the batch made
untrue is restated (``AC1_OPEN_CHANGED``).

    venv/Scripts/python.exe review-15d-m1/m1-repair-inventory/refresh.py \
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


dr = _load(
    "damage_refresh_tool", HERE.parents[0] / "m1-damage-inventory" / "refresh.py"
)
ip = dr.ip
sys.path.insert(0, str(HERE))
import repair_refresh as p  # noqa: E402

_damage_links = dr.links


def links() -> dict[str, str]:
    """Every linked AC1 key: the damage refresh's chain and this batch's."""
    return {**_damage_links(), **p.AC1_NEW}


def ac1_ids(catalogue: Mapping[str, Mapping[str, Any]], *keys: str) -> set[str]:
    return dr.ac1_ids(catalogue, *keys) | {
        ip.d.A1 + t for t, named in p.AC1_CONTROLS_NEW.items() if set(named) & set(keys)
    }


ip.r.links = ip.links = links
ip.ac1_ids = ac1_ids
ip.p = p
# The playtest refresh's group check reads its data module's unlinked reasons.
ip.r.p.AC1_OPEN_CHANGED = {**ip.r.p.AC1_OPEN_CHANGED, **p.AC1_OPEN_CHANGED}

if __name__ == "__main__":
    args = sys.argv[1:]
    if args not in ([], ["--dry"], ["--collect"]):
        raise SystemExit("usage: refresh.py [--dry | --collect]")
    ip.main(args[0] if args else None)
