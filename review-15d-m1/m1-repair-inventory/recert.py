"""Recertification for #231 M1 contributor precision and choice repair, still
on the recorded C25: the integrated-play check (``../m1-integrated-inventory/
recert.py``, loaded by path, unchanged) against ``BASE`` = ``0eecdc10``
(#257). It passes only if no operation's governing set, fingerprint or fall
or award pin moved, every pin equals its recomputed fingerprint, the adapter
moved past ``BASE``'s ``-24`` (on ``main``) and the manifest did not. Writes
``governing-components.json`` here first.

    venv/Scripts/python.exe review-15d-m1/m1-repair-inventory/recert.py
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location(
    "integrated_recert", HERE.parents[0] / "m1-integrated-inventory" / "recert.py"
)
assert spec and spec.loader  # noqa: S101 - a fixed, committed path
integrated = importlib.util.module_from_spec(spec)
spec.loader.exec_module(integrated)
integrated.c25.BASE = "0eecdc10"
integrated.c25.OUT = HERE / "governing-components.json"

if __name__ == "__main__":
    integrated.c25.main()
