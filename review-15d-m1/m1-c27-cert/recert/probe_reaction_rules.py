"""List the shared components a C27 Reaction execution could rest on (#231 M1).

Read-only probe on the selected release (recorded C26 in shared ``src``): every
component whose record or key names a Reaction or Ready, and which executable
operations (and fall/award sets) govern each. Run from the repository root:

    venv/Scripts/python.exe -I review-15d-m1/m1-c27-cert/recert/probe_reaction_rules.py
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.dont_write_bytecode = True


def main() -> None:
    sys.path[:0] = [str(REPO / "src"), str(REPO)]
    from afterworlds.pipeline.rpg import capability as cap
    from tests.services.dnd5e_state.builders import real_index, s1_index

    index, with_s1 = real_index(), s1_index()
    governed: dict[tuple[str, str], list[str]] = {}
    for op, c in cap.MANIFEST.items():
        if c.status is not cap.CapabilityStatus.EXECUTABLE:
            continue
        ix = with_s1 if op is cap.Operation.CONTEST else index
        for key in set(cap._governing(ix, op)):
            governed.setdefault(key, []).append(op.value)
    print("executable:", sorted({o for ops in governed.values() for o in ops}))
    for rules in cap.FALL_RULES:
        for key in set(cap.fall_governing(index, rules)):
            governed.setdefault(key, []).append(f"fall:{rules}")
    lines: list[str] = []
    for record_key, record in sorted(index.records.items()):
        if not record_key.startswith(("play.", "glossary.", "monsters.parts_of")):
            continue
        for comp in record.components:
            k = comp.semantic_key
            words = (
                "reaction", "ready", "trigger", "armor_class", "critical", "uses",
                "natural", "_20", "hit", "attack_roll",
            )  # fmt: skip
            if any(w in f"{record_key}/{k}" for w in words):
                ops = sorted(governed.get((record_key, k), []))
                lines.append(f"{record_key}/{k}: {len(ops)} -> {ops}")
    out = Path(__file__).with_name("probe-reaction-rules.txt")
    out.write_text("\n".join(lines) + "\n", "utf-8", newline="\n")
    print(out.name, len(lines), "rows")


if __name__ == "__main__":
    main()
