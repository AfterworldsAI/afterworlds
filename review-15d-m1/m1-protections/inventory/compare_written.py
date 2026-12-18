"""Read-only: does the checked-in inventory equal what ``refresh.py``
computes from ``BASE``? Prints the differing row ids, if any."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import refresh as t  # noqa: E402

base = json.loads(t._git_show(t.inv.INVENTORY_PATH.relative_to(t.REPO).as_posix()))
old = json.loads(t._git_show(t.m.AC1_JSON))["rows"]
cat = json.loads((t.REPO / t.m.AC1_JSON).read_text("utf-8"))["rows"]
result, _ = t.refresh(base, t.inv.generate_membership(), old, cat)
text = t.inv.serialize_inventory(result)
disk = t.inv.INVENTORY_PATH.read_text("utf-8")
print("identical" if text == disk else "DIFFERENT")
if text != disk:
    mine = {r["id"]: r for r in json.loads(text)["rows"]}
    theirs = json.loads(disk)
    if theirs["header"] != json.loads(text)["header"]:
        print("header differs")
    for r in theirs["rows"]:
        if mine.get(r["id"]) != r:
            print("row", r["id"])
