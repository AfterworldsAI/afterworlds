"""Copy this tree's ``src/afterworlds`` into SANDBOX_SRC and apply the C26
``schema38.patch`` there (``native-c26/apply_patch.py``), so the head's
``capability.py`` can read the schema-38 C26 preview. Shared ``src`` is never
patched. Refuses a non-empty target.

    venv/Scripts/python.exe review-15d-m1/m1-c26-cert/recert/make_head_sandbox.py \
        .claude-pr/m1-repair-scratch/c26-head-sandbox
"""

from __future__ import annotations

import importlib.util
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PATCHER = REPO / "review-15d-m1/native-c26/apply_patch.py"


def main() -> None:
    target = Path(sys.argv[1]).resolve()
    if target.exists() and any(target.iterdir()):
        raise SystemExit(f"{target} is not empty")
    shutil.copytree(
        REPO / "src/afterworlds",
        target / "afterworlds",
        ignore=shutil.ignore_patterns("__pycache__", "graphify-out"),
    )
    spec = importlib.util.spec_from_file_location("apply_patch", PATCHER)
    assert spec is not None and spec.loader is not None  # noqa: S101
    patcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(patcher)
    for name in patcher.apply(target):
        print("patched", name)


if __name__ == "__main__":
    main()
