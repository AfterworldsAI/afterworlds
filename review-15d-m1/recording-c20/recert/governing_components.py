"""Component-level recertification evidence on the C20 successor (#231).

PREPARED BEFORE APPROVAL; it runs only after C20 is recorded and selected.
For every executable operation, writes the exact sorted list of
(record key, component key, component schema id) its shared procedure is
governed by under the production-selected C20 successor (schema 32) and the
fingerprint those entries hash to, and diffs each against recorded C19
(loaded explicitly by path; schema 31), component by component.

Which operations' governing sets move depends on the recording head's
``capability.py``, not on the data: the C20 packet computed none under its
own (``selection.governing_sets_moved == []``) and says a recording must
recompute this on its own head, since the runtime that reads Relentless and
Persistent Rage, Feral Instinct and the Hit Point ceiling was still being
written. So, unlike C19's, this does not require the moved operations to
equal the packet's; it records both and requires every moved operation's
changed components to be among the packet's changed components. The evidence
file is written first, then checked, so a failing run still shows the
fingerprints to re-pin:

* the recording's projection is the selected one (``CERTIFIED_RELEASE``) and
  the packet's;
* the changed components and the records whose template digest moved equal
  what the approved packet computed (``preservation.file.components.changed``,
  ``selection.records_with_changed_components``), and each moved governing
  set changed only among those components;
* every manifest fingerprint equals the recomputed one (the selection step
  re-pins those that moved; ``pins_differing_from_evidence`` lists them);
* no C19 digest of a moved template is stored in ``src/`` or ``tests/``.

``contest`` alone is governed by the Owner-adopted S1 component, applied in
memory as the tests do (``tests/services/dnd5e_state/builders.py``). Adapted
from ``../../recording-c19/recert/governing_components.py``; that evidence is
not touched. Run from the repository root:

    python -c "import sys; sys.path[:0] = ['src', '.']; import runpy; \
runpy.run_path('review-15d-m1/recording-c20/recert/governing_components.py', \
run_name='__main__')"
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
OUT = HERE / "governing-components.json"
PACKET = REPO / "review-15d-m1/native-c20/reports/c20-preview.json"
FOLLOWUP = HERE.parent / "recorded-followup.json"
C19_NAME = "srd-5-2-1-corpus-8781d4e0-a3b-c19.json"


def approved_packet(followup: dict[str, Any]) -> bytes:
    """The approved packet report from the approved commit, held to its
    approved digest: the working-tree copy is deleted by any packet rerun."""
    rel = PACKET.relative_to(REPO).as_posix()
    blob = subprocess.run(
        ["git", "show", f"{followup['approved_commit']}:{rel}"],
        cwd=REPO,
        capture_output=True,
        check=True,
    ).stdout
    if hashlib.sha256(blob).hexdigest() != followup["approved_packet_report_sha256"]:
        raise SystemExit(f"RECERTIFICATION REFUSED: {rel} differs from its approval")
    return blob


def fingerprint(rows: list[list[str]]) -> str:
    encoded = json.dumps(rows, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def problems(
    evidence: dict[str, Any],
    packet: dict[str, Any],
    followup: dict[str, Any],
    certified_projection: str,
) -> list[str]:
    """What stops recertification; empty when it passes."""
    sel, pres = packet["selection"], packet["preservation"]
    out = []
    projection = evidence["binding"]["projection_uuid"]
    if not projection == followup["projection"] == packet["native"]["projection"]:
        out.append(f"selected projection {projection} is not the recording's")
    if projection != certified_projection:
        out.append("CERTIFIED_RELEASE does not name the recording")
    if evidence["components_changed_from_c19"]["components"] != (
        pres["file.components.changed"]
    ):
        out.append("changed components differ from the approved packet's")
    outside = {
        op: foreign
        for op, v in evidence["operations"].items()
        if (
            foreign := [
                "/".join(k)
                for k in v["components_changed_from_c19"]
                if "/".join(k) not in pres["file.components.changed"]
            ]
        )
    }
    if outside:
        out.append(f"governing sets changed outside the packet's components {outside}")
    if sorted(evidence["record_templates"]["digest_moved_templates"]) != (
        sel["records_with_changed_components"]
    ):
        out.append("moved templates differ from the approved packet's")
    if evidence["pins_differing_from_evidence"]:
        out.append(f"re-pin {evidence['pins_differing_from_evidence']}")
    stored = {
        k: v["c19_digest_stored_in"]
        for k, v in evidence["record_templates"]["digest_moved_templates"].items()
        if v["c19_digest_stored_in"]
    }
    if stored:
        out.append(f"stale C19 template digests stored in {stored}")
    return out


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
    sys.path.insert(0, ".")
    import afterworlds
    from afterworlds.ingestion.mechanical.oracle import (
        COMMITTED_ORACLE_DIR,
        load_accepted_inputs,
    )
    from afterworlds.pipeline.rpg.capability import (
        ADAPTER_VERSION,
        CERTIFIED_RELEASE,
        MANIFEST,
        MANIFEST_VERSION,
        CapabilityStatus,
        Operation,
        _governing,
        certify_template,
    )
    from afterworlds.services.dnd5e_state.authority import component_schema_id
    from tests.services.dnd5e_state.builders import (
        index_for,
        real_index,
        s1_entry,
        s1_index,
    )

    assert Path(afterworlds.__file__).resolve().is_relative_to(REPO / "src")

    def entries(index: Any, operation: Any) -> list[list[str]]:
        out = []
        for record_key, component_key in _governing(index, operation):
            component = index.component(record_key, component_key)
            assert component is not None, (record_key, component_key)
            out.append([record_key, component_key, component_schema_id(component)])
        return sorted(out)

    prior = load_accepted_inputs(COMMITTED_ORACLE_DIR / C19_NAME)
    new, old = real_index(), index_for(prior)
    new_s1, old_s1 = s1_index(), index_for(prior, (s1_entry(),))
    followup = json.loads(FOLLOWUP.read_bytes())
    packet = json.loads(approved_packet(followup))
    evidence: dict[str, Any] = {
        "binding": {
            "package_uuid": str(new.binding.package_uuid),
            "release_version": new.binding.release_version,
            "projection_uuid": str(new.binding.mechanical_projection_uuid),
            "override_set_uuid": str(new.binding.override_set_uuid),
        },
        "c19_projection": str(old.binding.mechanical_projection_uuid),
        "s1_override_set_uuid": str(new_s1.binding.override_set_uuid),
        "versions": {"manifest": MANIFEST_VERSION, "adapter": ADAPTER_VERSION},
        "operations": {},
    }
    mismatched, moved, fp_moved = [], [], []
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
        evidence["operations"][operation.value] = {
            "fingerprint": fingerprint(rows),
            "manifest_fingerprint": capability.fingerprint,
            "with_s1_override_in_memory": with_s1,
            "c19_fingerprint": fingerprint(before),
            "components_changed_from_c19": [list(k) for k in changed],
            "components": rows,
        }
        if changed:
            moved.append(operation.value)
        if fingerprint(rows) != fingerprint(before):
            fp_moved.append(operation.value)
        if fingerprint(rows) != capability.fingerprint:
            mismatched.append(operation.value)
    changed_components = sorted(
        f"{k}/{c.semantic_key}"
        for k, r in new.records.items()
        for c in r.components
        if (x := old.component(k, c.semantic_key)) is None
        or component_schema_id(x) != component_schema_id(c)
    )
    assert new.records.keys() == old.records.keys()
    moved_templates = sorted(
        k for k in new.records if certify_template(new, k) != certify_template(old, k)
    )
    evidence["components_changed_from_c19"] = {
        "count": len(changed_components),
        "components": changed_components,
    }
    evidence["record_templates"] = {
        "count": len(new.records),
        "digest_moved": len(moved_templates),
        "digest_moved_templates": {
            k: {
                "c19": certify_template(old, k),
                "c20": certify_template(new, k),
                "c19_digest_stored_in": stored_anywhere(certify_template(old, k)),
            }
            for k in moved_templates
        },
    }
    # Sorted: the packet's lists are, and MANIFEST order is not alphabetical.
    evidence["operations_whose_governing_set_moved"] = moved = sorted(moved)
    evidence["fingerprints_moved_from_c19"] = fp_moved = sorted(fp_moved)
    evidence["pins_differing_from_evidence"] = mismatched = sorted(mismatched)
    OUT.write_text(
        json.dumps(evidence, indent=1, sort_keys=True) + "\n", "utf-8", newline="\n"
    )
    print(OUT.name, hashlib.sha256(OUT.read_bytes()).hexdigest())
    print("executable operations:", len(evidence["operations"]))
    print("governing sets moved from C19:", moved or "none")
    print("fingerprints moved from C19:", fp_moved or "none")
    print("components changed from C19:", changed_components)
    print("record templates digest moved:", moved_templates)
    print("pins differing from evidence:", mismatched or "none")
    print("packet's (its own head):", packet["selection"]["governing_sets_moved"])
    found = problems(evidence, packet, followup, str(CERTIFIED_RELEASE[2]))
    if found:
        raise SystemExit("RECERTIFICATION REFUSED: " + "; ".join(found))
    print("recertification passed")


if __name__ == "__main__":
    main()
