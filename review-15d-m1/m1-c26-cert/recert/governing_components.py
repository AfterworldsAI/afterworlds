"""Component-level recertification for #231 M1 combat styles (Fighting Style,
Loathsome Limbs, Exhaustion, Magic Resistance), on recorded, selected C26.

For every executable operation, compares the sorted (record key, component
key, component schema id) entries of this head's ``capability._governing``
with ``BASE``'s ``capability.py`` (``git show``), both on the same selected
index (recorded C26); then each fall set and the award set with its
recomputed fingerprint and the head's pin.

It writes ``governing-components-c26.json`` first (so a failing run still
shows what to pin), then refuses unless:

* ``afterworlds`` is imported from this checkout's ``src``;
* ``CERTIFIED_RELEASE`` is the selected binding, recorded C26, and
  ``BASE``'s was C25 (``governing-components-c25.json`` is the same check
  run before the selection, on C25 with the release unmoved);
* the only governing changes are :data:`EXPECTED`: ``end_turn`` gaining
  :data:`END_TURN_ADDED` (Loathsome Limbs), and the three routes that settle
  Magic Resistance gaining the Magical Effect rule; nothing removed;
* every manifest, fall and award pin equals its recomputed fingerprint;
* both versions moved past ``BASE`` (its ``-18``/``-25`` are on ``main``).

``contest`` alone is read with the S1 supplement, in memory, as the tests do.
Run from the repository root:

    venv/Scripts/python.exe review-15d-m1/m1-c26-cert/recert/governing_components.py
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
OUT = HERE / "governing-components-c26.json"
BASE = "ee8e56a7"
CAPABILITY = "src/afterworlds/pipeline/rpg/capability.py"
C25_PROJECTION = "bca371d8-c6cb-56de-a846-c5a08bf1e119"
#: Recorded C26's projection (the preview derived the same identity).
C26_PROJECTION = "e2a302e9-ace9-542f-93cb-ba29ed6a16ca"
#: What ``end_turn`` reads for Loathsome Limbs (``troll_limbs.at_turn_end``,
#: ``_limb``, ``place``): the Bloodied predicate, printed Hit Points and the
#: Initiative order the limb joins. ``rounds_and_turns`` it governed already.
END_TURN_ADDED = sorted(
    [
        ["glossary.bloodied", "bloodied"],
        ["monsters.parts_of_a_stat_block", "hit_points"],
        ["play.combat", "initiative_order"],
        ["play.damage_and_healing", "bloodied"],
        ["play.damage_and_healing", "hit_points"],
        ["play.damage_and_healing", "temporary_hit_points"],
    ]
)
#: The prose rule Magic Resistance turns on (``rules-glossary.md``:1062),
#: settled by each route that classifies the forcing effect
#: (``saves._creature_trait``'s ``magical``).
MAGICAL = [["glossary.magical_effect", "magical_effect"]]
EXPECTED = {
    "end_turn": END_TURN_ADDED,
    "creature_attack": MAGICAL,
    "creature_save_effect": MAGICAL,
    "weapon_attack": MAGICAL,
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
    b = evidence["binding"]
    selected = (b["package_uuid"], b["release_version"], b["projection_uuid"])
    if tuple(map(str, head.CERTIFIED_RELEASE)) != selected:
        out.append(f"CERTIFIED_RELEASE is not the selected binding {selected}")
    if b["projection_uuid"] != C26_PROJECTION:
        out.append(f"the selected binding is not recorded C26: {selected}")
    if str(base.CERTIFIED_RELEASE[2]) != C25_PROJECTION:
        out.append("BASE did not certify C25: this is not a C25 -> C26 step")
    delta = {
        op: v for op, v in evidence["operations"].items() if v["added"] or v["removed"]
    }
    want = {op: {"added": rows, "removed": []} for op, rows in EXPECTED.items()}
    got = {
        op: {"added": v["added"], "removed": v["removed"]} for op, v in delta.items()
    }
    if got != want:
        out.append(f"governing sets moved other than expected: {got}")
    if evidence["fingerprints_moved_from_base"] != sorted(EXPECTED):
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

    def rows(ix: Any, governing: Any) -> list[list[str]]:
        out = []
        for record, component in governing:
            c = ix.component(record, component)
            assert c is not None, (record, component)  # noqa: S101
            out.append([record, component, component_schema_id(c)])
        return sorted(out)

    def entries(module: Any, operation: str) -> list[list[str]]:
        ix = with_s1 if operation == "contest" else index
        return rows(ix, module._governing(ix, module.Operation(operation)))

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
        "fall_rules": {},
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
            "with_s1_override_in_memory": op == "contest",
            "added": [list(k) for k in sorted(keys_now - keys_before)],
            "removed": [list(k) for k in sorted(keys_before - keys_now)],
        }
        if fingerprint(now) != fingerprint(before):
            moved.append(op)
        if fingerprint(now) != capability.fingerprint:
            mismatched.append(op)
    for rules in head.FALL_RULES:
        now = rows(index, head.fall_governing(index, rules))
        evidence["fall_rules"][rules] = {
            "fingerprint": fingerprint(now),
            "pin": head.FALL_FINGERPRINTS[rules],
            "base_pin": base.FALL_FINGERPRINTS[rules],
        }
        if fingerprint(now) != head.FALL_FINGERPRINTS[rules]:
            mismatched.append(f"fall:{rules}")
        if head.FALL_FINGERPRINTS[rules] != base.FALL_FINGERPRINTS[rules]:
            moved.append(f"fall:{rules}")
    now = rows(index, head.AWARD_RULES)
    evidence["award_rules"] = {
        "fingerprint": fingerprint(now),
        "pin": head.AWARD_FINGERPRINT,
        "base_pin": base.AWARD_FINGERPRINT,
    }
    if fingerprint(now) != head.AWARD_FINGERPRINT:
        mismatched.append("award")
    if head.AWARD_FINGERPRINT != base.AWARD_FINGERPRINT:
        moved.append("award")
    evidence["fingerprints_moved_from_base"] = sorted(moved)
    evidence["pins_differing_from_evidence"] = sorted(mismatched)
    OUT.write_text(
        json.dumps(evidence, indent=1, sort_keys=True) + "\n", "utf-8", newline="\n"
    )
    print(OUT.name, hashlib.sha256(OUT.read_bytes()).hexdigest())
    print("binding:", evidence["binding"])
    print("versions:", evidence["versions"])
    print("executable operations:", len(evidence["operations"]))
    print("fingerprints moved from base:", sorted(moved) or "none")
    end = evidence["operations"]["end_turn"]
    print("end_turn:", end["base_fingerprint"], "->", end["fingerprint"])
    print("end_turn added:", end["added"])
    print("pins differing from evidence:", sorted(mismatched) or "none")
    found = problems(evidence, head, base)
    if found:
        raise SystemExit("RECERTIFICATION REFUSED: " + "; ".join(found))
    print("recertification passed")


if __name__ == "__main__":
    main()
