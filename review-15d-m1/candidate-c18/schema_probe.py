"""Print which checkout is imported and the live schema contract.

Run from the checkout's root: ``python review-15d-m1/candidate-c18/schema_probe.py``.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import afterworlds  # noqa: E402
from afterworlds.ingestion.mechanical.representation import (  # noqa: E402
    REPRESENTATION_SCHEMA_VERSION,
    representation_schema_hash,
)

print(afterworlds.__file__)
print(REPRESENTATION_SCHEMA_VERSION, representation_schema_hash())
