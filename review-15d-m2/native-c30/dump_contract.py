"""Dump one tree's representation contract as JSON (helper for delta_check.py).

    python -I dump_contract.py TREE OUT.json

``TREE`` holds ``afterworlds/``; nothing else supplies it. Writes the schema
payload without its manifest, the hash, and every manifest row with the owner
the manifest deliberately does not emit (from the same ``_introductions()``
rows, in the same order).
"""

import json
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))

import afterworlds  # noqa: E402
from afterworlds.ingestion.mechanical import representation as rep  # noqa: E402

assert Path(afterworlds.__file__).resolve().is_relative_to(root)
payload = rep.representation_schema_payload()
manifest = payload.pop("introductions")
rows = rep._introductions()
assert len(rows) == len(manifest)
out = {
    "version": rep.REPRESENTATION_SCHEMA_VERSION,
    "hash": rep.representation_schema_hash(),
    "payload_without_introductions": payload,
    "rows": [
        {"owner": r.owner, **m}
        for r, m in zip(rows, manifest, strict=True)
        if (m["kind"], m["name"], m["introduced_in"])
        == (r.kind, r.name, r.introduced_in)
    ],
}
assert len(out["rows"]) == len(rows)
Path(sys.argv[2]).write_text(json.dumps(out, sort_keys=True), "utf-8")
