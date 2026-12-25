"""Print what the AC1 comparison observes for the C27 Reaction-choice rows.

Diagnostic only, not acceptance. Run from the repository root with the
project venv, after C27 is recorded and selected:

    venv/Scripts/python.exe -m review-15d-m1.m1-choice-ac1.observe_rows

or ``python review-15d-m1/m1-choice-ac1/observe_rows.py``. Each line: the
row and case, the reviewed expectation, what the code did, and the detail.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from tests.pipeline.rpg import test_ac1_contributor_comparison as ac1  # noqa: E402

ROWS = ("creature_attack_reaction", "reactive", "reactive_heads", "burst_of_ingenuity")


def main() -> int:
    bad = 0
    for row_id in sys.argv[1:] or ROWS:
        row = ac1._rows()[row_id]
        for i, case in enumerate(row["cases"]):
            got, detail = ac1.observe(row, case)
            mark = "ok " if got == case["expect"] else "BAD"
            bad += got != case["expect"]
            print(
                f"{mark} {row_id}[{i}] {case['role']}: want {case['expect']}, "
                f"got {got}: {detail[:300]}"
            )
        problems = ac1.compare(row_id)
        print(f"-- {row_id}: {len(problems)} problem(s)")
        for p in problems:
            print("   ", p[:400])
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
