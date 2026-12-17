"""Component-level recertification of the M1 protections on C24 (#231).

No release moves: the selected successor is still C24 (schema 36). The code
widened governing sets, so this compares, for every executable operation, the
sorted (record key, component key, component schema id) entries of this
head's ``capability._governing`` against those of the base commit's
``capability.py`` (``BASE``, read with ``git show``), both on the same
selected C24 index, and each recomputed fingerprint against this head's pin.

It writes ``governing-components.json`` first (so a failing run still shows
what to re-pin), then refuses unless:

* ``afterworlds`` is imported from this checkout's ``src``;
* ``CERTIFIED_RELEASE`` is unchanged from ``BASE`` (no new release);
* the only governing-set change is ``EXPECTED_DELTA``, on exactly those
  operations, and only their fingerprints moved;
* every manifest pin equals its recomputed fingerprint;
* both versions moved past ``BASE`` (its pins are on ``main``).

``../../recording-c24/recert/`` is the C24 recording's evidence and is not
touched. ``contest`` alone is read with the S1 supplement, in memory, as the
tests do. Run from the repository root:

    venv/Scripts/python.exe review-15d-m1/m1-protections/recert/governing_components.py
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import types
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
OUT = HERE / "governing-components.json"
BASE = "fdf3e992"
CAPABILITY = "src/afterworlds/pipeline/rpg/capability.py"
NO_STACKING = ["play.damage_and_healing", "no_stacking_temporary"]
#: The reviewed change: operation -> components added (none removed).
EXPECTED_DELTA = {
    "creature_attack": [NO_STACKING],
    "creature_save_effect": [NO_STACKING],
}


def fingerprint(rows: list[list[str]]) -> str:
    encoded = json.dumps(rows, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def base_capability() -> types.ModuleType:
    """``capability.py`` as it was at ``BASE``, as a separate module."""
    source = subprocess.run(
        ["git", "show", f"{BASE}:{CAPABILITY}"],
        cwd=REPO,
        capture_output=True,
        check=True,
        text=True,
        encoding="utf-8",
    ).stdout
    module = types.ModuleType("capability_at_base")
    module.__file__ = f"{BASE}:{CAPABILITY}"
    sys.modules[module.__name__] = module  # dataclasses resolve their module
    exec(compile(source, module.__file__, "exec"), module.__dict__)  # noqa: S102
    return module


def problems(evidence: dict[str, Any], head: Any, base: Any) -> list[str]:
    out = []
    if head.CERTIFIED_RELEASE != base.CERTIFIED_RELEASE:
        out.append("CERTIFIED_RELEASE moved: this change is not a release")
    delta = {
        op: v["added"]
        for op, v in evidence["operations"].items()
        if v["added"] or v["removed"]
    }
    if delta != EXPECTED_DELTA:
        out.append(f"governing sets moved {delta}, expected {EXPECTED_DELTA}")
    if evidence["fingerprints_moved_from_base"] != sorted(EXPECTED_DELTA):
        out.append(f"fingerprints moved: {evidence['fingerprints_moved_from_base']}")
    if evidence["pins_differing_from_evidence"]:
        out.append(f"re-pin {evidence['pins_differing_from_evidence']}")
    for name in ("MANIFEST_VERSION", "ADAPTER_VERSION"):
        if getattr(head, name) == getattr(base, name):
            out.append(f"{name} is still {getattr(base, name)} (published on main)")
    return out


def main() -> None:
    sys.path[:0] = [str(REPO / "src"), str(REPO)]
    import afterworlds

    if not Path(afterworlds.__file__).resolve().is_relative_to(REPO / "src"):
        raise SystemExit(f"afterworlds is imported from {afterworlds.__file__}")
    from afterworlds.pipeline.rpg import capability as head
    from afterworlds.services.dnd5e_state.authority import component_schema_id
    from tests.services.dnd5e_state.builders import real_index, s1_index

    base = base_capability()
    index, with_s1 = real_index(), s1_index()

    def entries(module: Any, operation: str) -> list[list[str]]:
        ix = with_s1 if operation == "contest" else index
        out = []
        for record, component in module._governing(ix, module.Operation(operation)):
            c = ix.component(record, component)
            assert c is not None, (record, component)  # noqa: S101
            out.append([record, component, component_schema_id(c)])
        return sorted(out)

    evidence: dict[str, Any] = {
        "base": BASE,
        "binding": {
            "package_uuid": str(index.binding.package_uuid),
            "release_version": index.binding.release_version,
            "projection_uuid": str(index.binding.mechanical_projection_uuid),
            "override_set_uuid": str(index.binding.override_set_uuid),
        },
        "versions": {
            "base": {
                "manifest": base.MANIFEST_VERSION,
                "adapter": base.ADAPTER_VERSION,
            },
            "head": {
                "manifest": head.MANIFEST_VERSION,
                "adapter": head.ADAPTER_VERSION,
            },
        },
        "operations": {},
    }
    moved, mismatched = [], []
    for operation, capability in head.MANIFEST.items():
        if capability.status is not head.CapabilityStatus.EXECUTABLE:
            continue
        op = operation.value
        now, before = entries(head, op), entries(base, op)
        keys_now = {tuple(r[:2]) for r in now}
        keys_before = {tuple(r[:2]) for r in before}
        evidence["operations"][op] = {
            "fingerprint": fingerprint(now),
            "manifest_fingerprint": capability.fingerprint,
            "base_fingerprint": fingerprint(before),
            "base_manifest_fingerprint": base.MANIFEST[base.Operation(op)].fingerprint,
            "with_s1_override_in_memory": op == "contest",
            "added": [list(k) for k in sorted(keys_now - keys_before)],
            "removed": [list(k) for k in sorted(keys_before - keys_now)],
        }
        if fingerprint(now) != fingerprint(before):
            moved.append(op)
        if fingerprint(now) != capability.fingerprint:
            mismatched.append(op)
    evidence["fingerprints_moved_from_base"] = sorted(moved)
    evidence["pins_differing_from_evidence"] = sorted(mismatched)
    OUT.write_text(
        json.dumps(evidence, indent=1, sort_keys=True) + "\n", "utf-8", newline="\n"
    )
    print(OUT.name, hashlib.sha256(OUT.read_bytes()).hexdigest())
    print("binding:", evidence["binding"])
    print("versions:", evidence["versions"])
    print("executable operations:", len(evidence["operations"]))
    for op in moved:
        v = evidence["operations"][op]
        print(f"moved {op}: +{v['added']} -{v['removed']}")
        print(f"  {v['base_fingerprint']} -> {v['fingerprint']}")
    print("pins differing from evidence:", mismatched or "none")
    found = problems(evidence, head, base)
    if found:
        raise SystemExit("RECERTIFICATION REFUSED: " + "; ".join(found))
    print("recertification passed")


if __name__ == "__main__":
    main()
