"""Read-only: the inventory header, and per argument either the rows whose
id contains it, or (``file:<path>``) the rows linking a test in that file,
or (``note:<text>``) the rows whose note contains the text."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
inv = json.loads(
    (REPO / "docs/architecture/issue-15d-srd-inventory/inventory.json").read_text(
        "utf-8"
    )
)
h = inv["header"]
print({k: h[k] for k in ("adapter_version", "manifest_version", "projection_uuid")})
print("rows with proof", sum(bool(r.get("proof")) for r in inv["rows"]))
for arg in sys.argv[1:]:
    kind, _, value = arg.partition(":") if ":" in arg else ("id", "", arg)
    for r in inv["rows"]:
        tests = (r.get("proof") or {}).get("tests") or []
        if kind == "file":
            hit = [t for t in tests if t.startswith(value + "::")]
            if hit:
                print(r["id"], r.get("disposition"), hit)
        elif kind == "note":
            if value in str(r.get("note")):
                print(r["id"], r.get("disposition"))
        elif value in r["id"]:
            print("=" * 20, r["id"], r.get("disposition"))
            print(" cert:", r.get("certificate_inputs"))
            print(" note:", r.get("note"))
            print(" tests:", tests)
