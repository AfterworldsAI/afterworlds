"""Run repository test nodes against a schema-42 sandbox, never ``src``.

    venv/Scripts/python.exe -I review-15d-m2/native-c30/run_on_sandbox.py \
        SANDBOX_DIR NODE [NODE ...]

The sandbox goes first on ``sys.path`` and ``afterworlds`` is imported from it
before pytest starts (asserted), so no node can reach the working tree's
``src``. Uses the packet's ``tests/pytest.ini`` (no coverage, no cache).
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sandbox = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(sandbox), str(REPO)]

import pytest  # noqa: E402

import afterworlds  # noqa: E402

assert (
    Path(afterworlds.__file__).resolve().is_relative_to(sandbox)
), afterworlds.__file__
print("afterworlds from", afterworlds.__file__)
raise SystemExit(
    pytest.main(
        ["-c", str(HERE / "tests/pytest.ini"), "--rootdir", str(REPO), *sys.argv[2:]]
    )
)
