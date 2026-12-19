"""What selecting C25 would move, predicted on the native C25 PREVIEW (#231 M1).

Review evidence for the recording worker, who selects C25 and re-pins; it
records, accepts, selects and publishes nothing. Runs in the head sandbox
(this tree's ``src/afterworlds`` with the four schema-37 files swapped in,
``.claude-pr/m1-award-scratch/make_head_sandbox.py``), the only place schema
37 imports. Both sides are read through this head's ``capability.py``:

* every executable operation's governing entries and fingerprint, on
  recorded C24 and on the preview (``contest`` with S1 in memory on both);
* each fall set and the award set (``AWARD_RULES``);
* the components whose schema id moved (must be C25's six);
* the records whose :func:`certify_template` digest moved, and whether any
  of their C24 digests is stored under ``src/`` or ``tests/`` of the real
  tree (a stale pin the selection would break).

It writes ``c25-preview-delta.json`` first, then refuses unless no operation
or fall fingerprint moves, the changed components are exactly C25's six and
no stale digest is stored. The award fingerprint is expected to move: its
preview value is the re-pin. The preview's acceptance is SIMULATED; the
recording worker re-runs this check on the recorded successor. Run from the
repository root:

    venv/Scripts/python.exe -I review-15d-m1/m1-c25-cert/recert/c25_preview_delta.py \
        .claude-pr/m1-award-scratch/src-head
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
HEAD = Path(sys.argv[1]).resolve()
#: ``--oracle PATH``: read that C25 (the recorded successor, once the recording
#: worker writes it) in place of the preview, to check the prediction.
_ORACLE = sys.argv[sys.argv.index("--oracle") + 1] if "--oracle" in sys.argv else None
OUT = HERE / ("c25-recorded-delta.json" if _ORACLE else "c25-preview-delta.json")
PREVIEW = (
    Path(_ORACLE).resolve()
    if _ORACLE
    else REPO
    / "review-15d-m1/native-c25/preview/srd-5-2-1-corpus-8781d4e0-a3b-c25-PREVIEW.json"
)
PREVIEW_SHA256 = "97e3e38220680c1194017dc91cb729ec98c74eb845eef6dc853168d146bdbf86"  # noqa: E501  # pragma: allowlist secret
#: Recorded C24, read by path: once C25 is committed beside it, the release
#: resolves to neither until the selector names one.
C24_ORACLE = (
    "afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c24.json"
)
C24_SHA256 = "b7216657b32f8363c74e52c9a2c9879c0ce6089f299295f923d8f18abb32acdb"  # noqa: E501  # pragma: allowlist secret
#: The preview's predicted award re-pin, checked against a recorded C25.
PREDICTED_AWARD = "e57636d00c0d1d2203f3fa048bfd3a996356a9a6aaf05a60a2ac8116850b52da"  # noqa: E501  # pragma: allowlist secret
#: C25's six components (``candidate-c25/README.md``).
C25_COMPONENTS = sorted(
    [
        "play.d20_tests/gaining_heroic_inspiration",
        "classes.paladin.aura_of_protection/aura_of_protection",
        "classes.paladin.aura_expansion/aura_expansion",
        "classes.paladin.aura_of_courage/aura_of_courage",
        "classes.paladin.oath_of_devotion.aura_of_devotion/aura_of_devotion",
        "classes.barbarian.path_of_the_berserker.mindless_rage/mindless_rage",
    ]
)
sys.dont_write_bytecode = True


def fingerprint(rows: list[list[str]]) -> str:
    encoded = json.dumps(rows, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def stored_anywhere(digests: list[str]) -> dict[str, list[str]]:
    hits: dict[str, list[str]] = {d: [] for d in digests}
    for top in ("src", "tests"):
        for p in sorted((REPO / top).rglob("*")):
            if p.suffix in (".py", ".json", ".md", ".ts") and p.is_file():
                text = p.read_text("utf-8", errors="replace")
                for d in digests:
                    if d in text:
                        hits[d].append(p.relative_to(REPO).as_posix())
    return hits


def main() -> None:
    sys.path[:0] = [str(HEAD), str(REPO)]
    import afterworlds

    assert Path(afterworlds.__file__).resolve().is_relative_to(HEAD)
    oracle_sha = hashlib.sha256(PREVIEW.read_bytes()).hexdigest()
    assert _ORACLE or oracle_sha == PREVIEW_SHA256
    c24_path = HEAD / C24_ORACLE
    assert hashlib.sha256(c24_path.read_bytes()).hexdigest() == C24_SHA256
    from afterworlds.ingestion.mechanical.oracle import load_accepted_inputs
    from afterworlds.pipeline.rpg import capability as head
    from afterworlds.services.dnd5e_state.authority import component_schema_id
    from tests.services.dnd5e_state.builders import index_for, s1_entry

    shared = (REPO / "src/afterworlds/pipeline/rpg/capability.py").read_bytes()
    assert (
        HEAD / "afterworlds/pipeline/rpg/capability.py"
    ).read_bytes() == shared, (
        "rebuild the head sandbox: capability.py differs from this tree's"
    )
    prev, c24 = load_accepted_inputs(PREVIEW), load_accepted_inputs(c24_path)
    old, new = index_for(c24), index_for(prev)
    old_s1, new_s1 = index_for(c24, (s1_entry(),)), index_for(prev, (s1_entry(),))

    def rows(ix: Any, governing: Any) -> list[list[str]]:
        out = []
        for record, component in governing:
            c = ix.component(record, component)
            assert c is not None, (record, component)
            out.append([record, component, component_schema_id(c)])
        return sorted(out)

    evidence: dict[str, Any] = {
        "c25_oracle": PREVIEW.relative_to(REPO).as_posix(),
        "c25_oracle_sha256": oracle_sha,
        "c24_projection": str(old.binding.mechanical_projection_uuid),
        "c25_preview_projection": str(new.binding.mechanical_projection_uuid),
        "versions": {
            "manifest": head.MANIFEST_VERSION,
            "adapter": head.ADAPTER_VERSION,
        },
        "operations": {},
        "fall_rules": {},
    }
    moved: list[str] = []
    for operation, capability in head.MANIFEST.items():
        if capability.status is not head.CapabilityStatus.EXECUTABLE:
            continue
        s1 = operation is head.Operation.CONTEST
        a = rows(
            old_s1 if s1 else old, head._governing(old_s1 if s1 else old, operation)
        )
        b = rows(
            new_s1 if s1 else new, head._governing(new_s1 if s1 else new, operation)
        )
        evidence["operations"][operation.value] = {
            "c24": fingerprint(a),
            "c25_preview": fingerprint(b),
            "pin": capability.fingerprint,
            "changed": sorted({tuple(r) for r in a} ^ {tuple(r) for r in b}),
        }
        if a != b:
            moved.append(operation.value)
    for rules in head.FALL_RULES:
        a = rows(old, head.fall_governing(old, rules))
        b = rows(new, head.fall_governing(new, rules))
        evidence["fall_rules"][rules] = {
            "c24": fingerprint(a),
            "c25_preview": fingerprint(b),
            "pin": head.FALL_FINGERPRINTS[rules],
        }
        if a != b:
            moved.append(f"fall:{rules}")
    a, b = rows(old, head.AWARD_RULES), rows(new, head.AWARD_RULES)
    evidence["award_rules"] = {
        "c24": fingerprint(a),
        "c25_preview": fingerprint(b),
        "pin": head.AWARD_FINGERPRINT,
        "changed": [r for r in b if r not in a],
        "re_pin_on_selection": fingerprint(b),
    }
    changed = sorted(
        f"{k}/{c.semantic_key}"
        for k, r in new.records.items()
        for c in r.components
        if (x := old.component(k, c.semantic_key)) is None
        or component_schema_id(x) != component_schema_id(c)
    )
    assert new.records.keys() == old.records.keys()
    templates = sorted(
        k
        for k in new.records
        if head.certify_template(new, k) != head.certify_template(old, k)
    )
    old_digests = {k: head.certify_template(old, k) for k in templates}
    stored = stored_anywhere(sorted(set(old_digests.values())))
    evidence["components_changed"] = changed
    evidence["record_templates_digest_moved"] = {
        k: {
            "c24": old_digests[k],
            "c25_preview": head.certify_template(new, k),
            "c24_digest_stored_in": stored[old_digests[k]],
        }
        for k in templates
    }
    evidence["fingerprints_moved"] = sorted(moved)
    OUT.write_text(
        json.dumps(evidence, indent=1, sort_keys=True) + "\n", "utf-8", newline="\n"
    )
    print(OUT.name, hashlib.sha256(OUT.read_bytes()).hexdigest())
    print(
        "projections: C24",
        evidence["c24_projection"],
        "C25 preview",
        evidence["c25_preview_projection"],
    )
    print("operation/fall fingerprints moved C24 -> C25 preview:", moved or "none")
    print("award: C24", a and fingerprint(a), "-> C25 preview", fingerprint(b))
    print("components changed:", changed)
    print("templates whose digest moved:", templates)
    found = []
    if moved:
        found.append(f"fingerprints moved: {moved}")
    if changed != C25_COMPONENTS:
        found.append("changed components are not C25's six")
    if fingerprint(a) == fingerprint(b):
        found.append("the award set did not move: the preview types no award")
    if _ORACLE and fingerprint(b) != PREDICTED_AWARD:
        found.append(f"the award re-pin differs from the preview's {PREDICTED_AWARD}")
    stale = {
        k: v["c24_digest_stored_in"]
        for k, v in evidence["record_templates_digest_moved"].items()
        if v["c24_digest_stored_in"]
    }
    if stale:
        found.append(f"C24 template digests stored in {stale}")
    if found:
        raise SystemExit("C25 PREVIEW DELTA REFUSED: " + "; ".join(found))
    print("c25 preview delta passed")


if __name__ == "__main__":
    main()
