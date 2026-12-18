"""Read-only: AC1 catalogue rows and probe cases by expectation."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
cat = json.loads((REPO / "tests/pipeline/rpg/ac1_contributors.json").read_text("utf-8"))
cases = [c for row in cat["rows"].values() for c in row.get("cases", ())]
print("rows", len(cat["rows"]), "cases", len(cases))
print(dict(sorted(Counter(c["expect"] for c in cases).items())))
