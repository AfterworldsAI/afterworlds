"""Component-level recertification evidence on the C12 successor (#231).

For every executable operation, writes the exact sorted list of
(record key, component key, component schema id) its shared procedure is
governed by under the production-selected C12 successor and the fingerprint
those entries hash to, and diffs each against the superseded C11 successor
(loaded explicitly; both are schema 24), component by component. Creature
templates are certified per subject (``certify_template``) and are in no
shared fingerprint; their digest changes are counted
separately. ``contest`` is governed by the Owner-adopted S1 component, which
is not in the corpus: for it alone both indexes carry the accepted S1
override, applied in memory exactly as the tests do
(``tests/services/dnd5e_state/builders.py``). S1 is not recorded.
Adapted from ``review-15d-m1/recording-c11/recert/
governing_components.py``; that evidence is not touched. Run from the
repository root with ``src`` first on ``PYTHONPATH``:

    PYTHONPATH=src python review-15d-m1/recording-c12/recert/governing_components.py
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
    certify_template,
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
C11 = COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c11.json"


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


def changed_components(new: AuthorityIndex, old: AuthorityIndex) -> list[str]:
    return sorted(
        f"{k}/{c.semantic_key}"
        for k, r in new.records.items()
        for c in r.components
        if (b := old.component(k, c.semantic_key)) is None
        or component_schema_id(b) != component_schema_id(c)
    )


def main() -> None:
    prior = load_accepted_inputs(C11)
    new, old = real_index(), index_for(prior)
    new_s1, old_s1 = s1_index(), index_for(prior, (s1_entry(),))
    evidence: dict[str, object] = {
        "binding": {
            "package_uuid": str(new.binding.package_uuid),
            "release_version": new.binding.release_version,
            "projection_uuid": str(new.binding.mechanical_projection_uuid),
            "override_set_uuid": str(new.binding.override_set_uuid),
        },
        "superseded_c11_projection": str(old.binding.mechanical_projection_uuid),
        "s1_override_set_uuid": str(new_s1.binding.override_set_uuid),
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
            "c11_fingerprint": fingerprint(before),
            "components_changed_from_c11": [list(k) for k in changed],
            "components": rows,
        }
        if changed:
            moved.append(operation.value)
        if fingerprint(rows) != capability.fingerprint:
            mismatched.append(operation.value)
    changed = changed_components(new, old)
    creatures = sorted(k for k, r in new.records.items() if r.kind.value == "creature")
    moved_templates = sorted(
        k for k in creatures if certify_template(new, k) != certify_template(old, k)
    )
    evidence["components_changed_from_c11"] = {
        "count": len(changed),
        "components": changed,
    }
    evidence["creature_templates"] = {
        "count": len(creatures),
        "digest_moved": len(moved_templates),
        "digest_moved_templates": moved_templates,
    }
    evidence["operations_whose_governing_set_moved"] = moved
    evidence["pins_differing_from_evidence"] = mismatched
    OUT.write_text(
        json.dumps(evidence, indent=1, sort_keys=True) + "\n", "utf-8", newline="\n"
    )
    print(OUT.name, hashlib.sha256(OUT.read_bytes()).hexdigest())
    print("executable operations:", len(evidence["operations"]))  # type: ignore[arg-type]
    print("governing sets moved from C11:", moved or "none")
    for op in moved:
        print(" ", op, evidence["operations"][op]["components_changed_from_c11"])  # type: ignore[index]
    print("components changed from C11:", len(changed))
    print(
        "creature templates:",
        len(creatures),
        "digest moved:",
        len(moved_templates),
    )
    print("pins differing from evidence:", mismatched or "none")
    # The accepted packet's finding, recomputed on this head: no governing
    # set moves and no pin differs; exactly the three stat blocks' ``traits``
    # change, so exactly their three template digests move.
    assert moved == [] and mismatched == [], (moved, mismatched)
    assert changed == [
        "monsters.shadow.shadow/traits",
        "monsters.vampires.vampire/traits",
        "monsters.vampires.vampire_spawn/traits",
    ], changed
    assert moved_templates == [
        "monsters.shadow.shadow",
        "monsters.vampires.vampire",
        "monsters.vampires.vampire_spawn",
    ], moved_templates


if __name__ == "__main__":
    main()
