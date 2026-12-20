"""Print the M1 rows of the checked-in inventory at the head: disposition,
linked-test count and binding. Read-only.

    venv/Scripts/python.exe review-15d-m1/m1-integrated-play/priority_rows.py
"""

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
path = ROOT / "docs/architecture/issue-15d-srd-inventory/inventory.json"
inventory = json.loads(path.read_text(encoding="utf-8"))
rows = inventory["rows"]
m1 = [r for r in rows if r.get("milestone") == "M1"]
print("header projection", inventory["header"]["projection_uuid"])
print("rows", len(rows), Counter(r["disposition"] for r in rows))
print("M1 rows", len(m1), Counter(r["disposition"] for r in m1))
print("M1 rows by kind", Counter(r["kind"] for r in m1))
print("M1 rows with a proof", sum(1 for r in m1 if r.get("proof")))
# The priority findings: M1 rows that are not creature Initiative profiles or
# creation/advancement headings, i.e. those carrying a proof or a guard.
for r in sorted(m1, key=lambda r: r["id"]):
    proof = r.get("proof")
    if not proof:
        continue
    tests = len(proof.get("tests", [])) if proof else 0
    bound = proof.get("projection_uuid", "")[:8] if proof else "-"
    print(f"| `{r['id']}` | {r['kind']} | {r['disposition']} | {tests} | {bound} |")
