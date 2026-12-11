"""Component-level recertification evidence on the C17 successor (#231).

For every executable operation, writes the exact sorted list of
(record key, component key, component schema id) its shared procedure is
governed by under the production-selected C17 successor (schema 29) and the
fingerprint those entries hash to, and diffs each against the superseded C16
successor (loaded explicitly; schema 28), component by component.
Subject-specific records are certified per subject (``certify_template``)
and are in no shared fingerprint; their digest changes are listed
separately, over every record, with the C16 and C17 digests of each moved
template and whether any tracked ``src/`` or ``tests/`` file stores the C16
one. ``contest`` is governed by the Owner-adopted S1 component, which is not
in the corpus: for it alone both indexes carry the accepted S1 override,
applied in memory exactly as the tests do
(``tests/services/dnd5e_state/builders.py``). S1 is not recorded.
Adapted from ``review-15d-m1/recording-c16/recert/governing_components.py``;
that evidence is not touched. Run from the repository root:

    python -c "import sys; sys.path[:0] = ['src', '.']; import runpy; \
runpy.run_path('review-15d-m1/recording-c17/recert/governing_components.py', \
run_name='__main__')"
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
import afterworlds  # noqa: E402
from afterworlds.ingestion.mechanical.oracle import (  # noqa: E402
    COMMITTED_ORACLE_DIR,
    load_accepted_inputs,
)
from afterworlds.pipeline.rpg.capability import (  # noqa: E402
    ADAPTER_VERSION,
    CERTIFIED_RELEASE,
    MANIFEST,
    MANIFEST_VERSION,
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

assert Path(afterworlds.__file__).resolve().is_relative_to(Path("src").resolve())
OUT = Path(__file__).with_name("governing-components.json")
PACKET = Path(__file__).parents[2] / "native-c17/reports/c17-preview.json"
FOLLOWUP = Path(__file__).parents[1] / "recorded-followup.json"
C16 = COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c16.json"
REPO = Path(__file__).resolve().parents[3]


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


def stored_anywhere(digest: str) -> list[str]:
    """Tracked text under ``src/`` and ``tests/`` holding *digest*."""
    hits = []
    for top in ("src", "tests"):
        for p in (REPO / top).rglob("*"):
            if (
                p.suffix in (".py", ".json", ".md", ".ts")
                and p.is_file()
                and digest in p.read_text("utf-8", errors="replace")
            ):
                hits.append(p.relative_to(REPO).as_posix())
    return sorted(hits)


def main() -> None:
    prior = load_accepted_inputs(C16)
    new, old = real_index(), index_for(prior)
    new_s1, old_s1 = s1_index(), index_for(prior, (s1_entry(),))
    packet = json.loads(PACKET.read_bytes())
    followup = json.loads(FOLLOWUP.read_bytes())
    assert str(new.binding.mechanical_projection_uuid) == followup["projection"]
    assert str(new.binding.mechanical_projection_uuid) == packet["native"]["projection"]
    assert new.binding.mechanical_projection_uuid == CERTIFIED_RELEASE[2]
    evidence: dict[str, object] = {
        "binding": {
            "package_uuid": str(new.binding.package_uuid),
            "release_version": new.binding.release_version,
            "projection_uuid": str(new.binding.mechanical_projection_uuid),
            "override_set_uuid": str(new.binding.override_set_uuid),
        },
        "superseded_c16_projection": str(old.binding.mechanical_projection_uuid),
        "s1_override_set_uuid": str(new_s1.binding.override_set_uuid),
        "versions": {"manifest": MANIFEST_VERSION, "adapter": ADAPTER_VERSION},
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
            "c16_fingerprint": fingerprint(before),
            "components_changed_from_c16": [list(k) for k in changed],
            "components": rows,
        }
        if changed:
            moved.append(operation.value)
        if fingerprint(rows) != capability.fingerprint:
            mismatched.append(operation.value)
    changed = changed_components(new, old)
    assert new.records.keys() == old.records.keys()
    moved_templates = sorted(
        k for k in new.records if certify_template(new, k) != certify_template(old, k)
    )
    digests = {
        k: {
            "c16": certify_template(old, k),
            "c17": certify_template(new, k),
            "c16_digest_stored_in": stored_anywhere(certify_template(old, k)),
        }
        for k in moved_templates
    }
    evidence["components_changed_from_c16"] = {
        "count": len(changed),
        "components": changed,
    }
    evidence["record_templates"] = {
        "count": len(new.records),
        "digest_moved": len(moved_templates),
        "digest_moved_templates": digests,
    }
    evidence["operations_whose_governing_set_moved"] = moved
    evidence["pins_differing_from_evidence"] = mismatched
    OUT.write_text(
        json.dumps(evidence, indent=1, sort_keys=True) + "\n", "utf-8", newline="\n"
    )
    print(OUT.name, hashlib.sha256(OUT.read_bytes()).hexdigest())
    print("executable operations:", len(evidence["operations"]))  # type: ignore[arg-type]
    print("governing sets moved from C16:", moved or "none")
    print("components changed from C16:", changed)
    print("record templates:", len(new.records), "digest moved:", moved_templates)
    print("pins differing from evidence:", mismatched or "none")
    # The approved packet's finding, recomputed on this head: no governing set
    # moves and no pin differs; exactly the four candidate components change,
    # on the two Barbarian records, so exactly their two template digests
    # move, and no C16 digest of them is stored in src/ or tests/.
    selection = packet["selection"]
    assert moved == [] and mismatched == [], (moved, mismatched)
    assert selection["governing_sets_moved"] == selection["fingerprints_moved"] == []
    assert changed == packet["preservation"]["file.components.changed"], changed
    assert len(changed) == 4
    assert moved_templates == selection["records_with_changed_components"]
    assert moved_templates == [
        "classes.barbarian.primal_knowledge",
        "classes.barbarian.rage",
    ]
    assert not any(d["c16_digest_stored_in"] for d in digests.values()), digests


if __name__ == "__main__":
    main()
