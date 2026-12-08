"""Re-bind the inventory's linked proofs to the selected C15 release (#231).

Copied unchanged in logic from ``../../recording-c14/inventory/rebind.py``.
A proof names the binding it was run under. After ``scripts/srd_inventory.py
generate`` on the recorded C15 successor, every linked proof test is run again
on this head; when all pass and a proof's row digest is unchanged, the proof's
binding fields are set to the regenerated header's. A proof whose row digest
moved is left alone, for the check to refuse. Run from the repository root:

    python -c "import sys; sys.path[:0] = ['src', '.']; import runpy; \
runpy.run_path('review-15d-m1/recording-c15/inventory/rebind.py', \
run_name='__main__')"
"""

from __future__ import annotations

from afterworlds.pipeline.rpg import srd_inventory as inv

BINDING = ("projection_uuid", "adapter_version", "manifest_version")


def main() -> None:
    inventory = inv.load_inventory()
    tests = inv.proof_tests(inventory)
    evidence = inv.run_evidence(tests)
    failed = {t: o.value for t, o in evidence.items() if o is not inv.Evidence.PASSED}
    print("linked tests", len(tests), "not passed", failed)
    assert tests and not failed
    header = inventory["header"]
    membership = inv.generate_membership().rows
    for row in inventory["rows"]:
        proof = row.get("proof")
        if not proof or proof.get("digest") != membership[row["id"]]["digest"]:
            continue
        before = {k: proof[k] for k in BINDING}
        after = {k: header[k] for k in BINDING}
        if before != after:
            proof.update(after)
            print("rebound", row["id"], before, "->", after)
    inv.INVENTORY_PATH.write_text(
        inv.serialize_inventory(inventory), encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    main()
