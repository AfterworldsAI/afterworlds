"""Component-level recertification evidence on the C10 successor (#211).

For every executable operation, writes the exact sorted list of
(record key, component key, component schema id) its shared procedure is
governed by under the production-selected C10 successor and the fingerprint
those entries hash to, and diffs each against the superseded C9 successor
(loaded explicitly), component by component. Creature templates are certified
per subject (``certify_template``) and are in no shared fingerprint; their
digest changes are counted separately. The ``contest`` operation is governed
by the Owner-adopted S1 component, which is not in the corpus: for it alone
both indexes carry the accepted S1 override, applied in memory exactly as the
tests do (``tests/services/dnd5e_state/builders.py``). S1 is not recorded.
Adapted from
``issue-15b-c9-recording/recert/governing_components.py``; the C9 evidence
there is not touched. Run from the repository root with ``src`` first on ``PYTHONPATH``:

    PYTHONPATH=src venv/Scripts/python.exe \
        .claude/review-notes/issue-211-creature-speed/recording/recert/governing_components.py
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
from afterworlds.ingestion.mechanical.oracle import (  # noqa: E402
    COMMITTED_ORACLE_DIR,
    load_accepted_inputs,
)
from afterworlds.pipeline.rpg.capability import (  # noqa: E402
    MANIFEST,
    CapabilityStatus,
    Operation,
    _governing,
)
from afterworlds.services.dnd5e_state.authority import (  # noqa: E402
    AuthorityIndex,
    component_schema_id,
)
from tests.services.dnd5e_state.builders import (  # noqa: E402
    index_for,
    real_index,
    s1_entry,
    s1_index,
)

OUT = Path(__file__).with_name("governing-components.json")
C9 = COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-15b-c9.json"


def entries(index: AuthorityIndex, operation: object) -> list[list[str]]:
    out = []
    for record_key, component_key in _governing(index, operation):  # type: ignore[arg-type]
        component = index.component(record_key, component_key)
        assert component is not None, (record_key, component_key)
        out.append([record_key, component_key, component_schema_id(component)])
    return sorted(out)


def fingerprint(rows: list[list[str]]) -> str:
    encoded = json.dumps(rows, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def main() -> None:
    prior = load_accepted_inputs(C9)
    new, old = real_index(), index_for(prior)
    new_s1, old_s1 = s1_index(), index_for(prior, (s1_entry(),))
    evidence: dict[str, object] = {
        "binding": {
            "package_uuid": str(new.binding.package_uuid),
            "release_version": new.binding.release_version,
            "projection_uuid": str(new.binding.mechanical_projection_uuid),
            "override_set_uuid": str(new.binding.override_set_uuid),
        },
        "superseded_c9_projection": str(old.binding.mechanical_projection_uuid),
        "operations": {},
    }
    mismatched, moved = [], []
    for operation, capability in MANIFEST.items():
        if capability.status is not CapabilityStatus.EXECUTABLE:
            continue
        with_s1 = operation is Operation.CONTEST
        rows = entries(new_s1 if with_s1 else new, operation)
        before = entries(old_s1 if with_s1 else old, operation)
        changed = sorted(
            {tuple(r[:2]) for r in rows} ^ {tuple(r[:2]) for r in before}
            | {tuple(r[:2]) for r in rows if r not in before}
        )
        evidence["operations"][operation.value] = {  # type: ignore[index]
            "fingerprint": fingerprint(rows),
            "with_s1_override_in_memory": with_s1,
            "c9_fingerprint": fingerprint(before),
            "components_changed_from_c9": [list(k) for k in changed],
            "components": rows,
        }
        if changed:
            moved.append(operation.value)
        if fingerprint(rows) != capability.fingerprint:
            mismatched.append(operation.value)
    templates = sorted(
        k
        for k, r in new.records.items()
        if k.startswith(("monsters.", "animals."))
        and any(
            (b := old.component(k, c.semantic_key)) is None
            or component_schema_id(b) != component_schema_id(c)
            for c in r.components
        )
    )
    evidence["records_with_changed_components"] = {
        "count": len(templates),
        "outside_monsters_and_animals": sorted(
            k
            for k, r in new.records.items()
            if not k.startswith(("monsters.", "animals."))
            and any(
                (b := old.component(k, c.semantic_key)) is None
                or component_schema_id(b) != component_schema_id(c)
                for c in r.components
            )
        ),
    }
    evidence["operations_whose_governing_set_moved"] = moved
    OUT.write_text(
        json.dumps(evidence, indent=1, sort_keys=True) + "\n", "utf-8", newline="\n"
    )
    print(OUT.name, hashlib.sha256(OUT.read_bytes()).hexdigest())
    print("executable operations:", len(evidence["operations"]))  # type: ignore[arg-type]
    print("governing sets moved from C9:", moved or "none")
    print("records changed:", evidence["records_with_changed_components"])
    print("pins differing from evidence:", mismatched or "none")


if __name__ == "__main__":
    main()
