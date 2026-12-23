"""What selecting C26 would move, predicted on the native C26 PREVIEW (#231 M1).

Review evidence for the recording peer, who records and selects C26 after
Codex approval; this records, accepts, selects and publishes nothing. Runs in
the head sandbox (this tree's ``src/afterworlds`` with ``schema38.patch``
applied, ``make_head_sandbox.py``), the only place schema 38 imports. Both
sides are read through this head's ``capability.py``:

* every executable operation's governing entries and fingerprint, on
  recorded C25 and on the preview (``contest`` with S1 in memory on both);
* each fall set and the award set (``AWARD_RULES``);
* the components whose schema id moved (must be C26's 15);
* the records whose :func:`certify_template` digest moved (must be C26's
  nine), and whether any of their C25 digests is stored under ``src/`` or
  ``tests/`` of the real tree (a stale pin the selection would break).

It writes ``c26-preview-delta.json`` first, then refuses unless no operation,
fall or award fingerprint moves (every pin holds: only ``CERTIFIED_RELEASE``
changes on selection), the changed components and records are exactly C26's
and no stale digest is stored. ``--oracle PATH`` reads the recorded C26 in
place of the preview and writes ``c26-recorded-delta.json``; it then requires
``CERTIFIED_RELEASE`` to be C26's (the preview run requires C25's). After
schema 38 lands, pass ``src`` as the head. Run from the repository root:

    venv/Scripts/python.exe -I review-15d-m1/m1-c26-cert/recert/c26_preview_delta.py \
        .claude-pr/m1-repair-scratch/c26-head-sandbox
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
_ORACLE = sys.argv[sys.argv.index("--oracle") + 1] if "--oracle" in sys.argv else None
OUT = HERE / ("c26-recorded-delta.json" if _ORACLE else "c26-preview-delta.json")
PREVIEW = (
    Path(_ORACLE).resolve()
    if _ORACLE
    else REPO
    / "review-15d-m1/native-c26/preview/srd-5-2-1-corpus-8781d4e0-a3b-c26-PREVIEW.json"
)
PREVIEW_SHA256 = "0256ded80d4f3b7c429f2d2b7057b136ead7000901d58133cbffa523a0f37815"  # noqa: E501  # pragma: allowlist secret
#: Recorded C25, read by path (the selected release on this head).
C25_ORACLE = (
    "afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c25.json"
)
C25_SHA256 = "f0bb90a4f05dd71eda554cbcb6174cc8aeced30c239becb13bb3c16a5839d54c"  # noqa: E501  # pragma: allowlist secret
C25_PROJECTION = "bca371d8-c6cb-56de-a846-c5a08bf1e119"
#: C26's 15 components and the nine records they are on
#: (``native-c26/reports/c26-delta.json``).
C26_COMPONENTS = sorted(
    [
        "classes.fighter.champion.additional_fighting_style/additional_fighting_style",
        "classes.fighter.fighting_style/fighting_style",
        "classes.paladin.fighting_style/blessed_warrior",
        "classes.paladin.fighting_style/fighting_style",
        "classes.ranger.fighting_style/druidic_warrior",
        "classes.ranger.fighting_style/fighting_style",
        "feats.archery/archery",
        "feats.archery/category",
        "feats.defense/category",
        "feats.defense/defense",
        "feats.great_weapon_fighting/category",
        "feats.great_weapon_fighting/great_weapon_fighting",
        "feats.two_weapon_fighting/category",
        "feats.two_weapon_fighting/two_weapon_fighting",
        "monsters.troll.troll/traits",
    ]
)
C26_RECORDS = sorted({c.split("/")[0] for c in C26_COMPONENTS})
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
    assert _ORACLE or oracle_sha == PREVIEW_SHA256, oracle_sha
    c25_path = HEAD / C25_ORACLE
    assert hashlib.sha256(c25_path.read_bytes()).hexdigest() == C25_SHA256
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
    prev, c25 = load_accepted_inputs(PREVIEW), load_accepted_inputs(c25_path)
    old, new = index_for(c25), index_for(prev)
    old_s1, new_s1 = index_for(c25, (s1_entry(),)), index_for(prev, (s1_entry(),))
    assert str(old.binding.mechanical_projection_uuid) == C25_PROJECTION
    # The preview predicts from C25 as certified; the recorded C26 run follows
    # the selection, so CERTIFIED_RELEASE must then be C26's own binding.
    certified = new if _ORACLE else old
    assert tuple(map(str, head.CERTIFIED_RELEASE)) == (
        str(certified.binding.package_uuid),
        certified.binding.release_version,
        str(certified.binding.mechanical_projection_uuid),
    ), "CERTIFIED_RELEASE is not the release this run certifies"

    def rows(ix: Any, governing: Any) -> list[list[str]]:
        out = []
        for record, component in governing:
            c = ix.component(record, component)
            assert c is not None, (record, component)
            out.append([record, component, component_schema_id(c)])
        return sorted(out)

    nb = new.binding
    evidence: dict[str, Any] = {
        "c26_oracle": PREVIEW.relative_to(REPO).as_posix(),
        "c26_oracle_sha256": oracle_sha,
        "c25_projection": str(old.binding.mechanical_projection_uuid),
        "c26_projection": str(nb.mechanical_projection_uuid),
        "certified_release_on_selection": [
            str(nb.package_uuid),
            nb.release_version,
            str(nb.mechanical_projection_uuid),
        ],
        "versions": {
            "manifest": head.MANIFEST_VERSION,
            "adapter": head.ADAPTER_VERSION,
        },
        "operations": {},
        "fall_rules": {},
    }
    moved: list[str] = []
    mismatched: list[str] = []
    for operation, capability in head.MANIFEST.items():
        if capability.status is not head.CapabilityStatus.EXECUTABLE:
            continue
        s1 = operation is head.Operation.CONTEST
        a_ix, b_ix = (old_s1, new_s1) if s1 else (old, new)
        a = rows(a_ix, head._governing(a_ix, operation))
        b = rows(b_ix, head._governing(b_ix, operation))
        evidence["operations"][operation.value] = {
            "c25": fingerprint(a),
            "c26": fingerprint(b),
            "pin": capability.fingerprint,
            "changed": sorted({tuple(r) for r in a} ^ {tuple(r) for r in b}),
        }
        if a != b:
            moved.append(operation.value)
        if fingerprint(b) != capability.fingerprint:
            mismatched.append(operation.value)
    for rules in head.FALL_RULES:
        a = rows(old, head.fall_governing(old, rules))
        b = rows(new, head.fall_governing(new, rules))
        evidence["fall_rules"][rules] = {
            "c25": fingerprint(a),
            "c26": fingerprint(b),
            "pin": head.FALL_FINGERPRINTS[rules],
        }
        if a != b:
            moved.append(f"fall:{rules}")
        if fingerprint(b) != head.FALL_FINGERPRINTS[rules]:
            mismatched.append(f"fall:{rules}")
    a, b = rows(old, head.AWARD_RULES), rows(new, head.AWARD_RULES)
    evidence["award_rules"] = {
        "c25": fingerprint(a),
        "c26": fingerprint(b),
        "pin": head.AWARD_FINGERPRINT,
    }
    if a != b:
        moved.append("award")
    if fingerprint(b) != head.AWARD_FINGERPRINT:
        mismatched.append("award")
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
            "c25": old_digests[k],
            "c26": head.certify_template(new, k),
            "c25_digest_stored_in": stored[old_digests[k]],
        }
        for k in templates
    }
    evidence["fingerprints_moved"] = sorted(moved)
    evidence["pins_differing_on_c26"] = sorted(mismatched)
    OUT.write_text(
        json.dumps(evidence, indent=1, sort_keys=True) + "\n", "utf-8", newline="\n"
    )
    print(OUT.name, hashlib.sha256(OUT.read_bytes()).hexdigest())
    print(
        "projections: C25",
        evidence["c25_projection"],
        "C26",
        evidence["c26_projection"],
    )
    print("operation/fall/award fingerprints moved C25 -> C26:", moved or "none")
    print("pins differing on C26:", mismatched or "none")
    print("components changed:", len(changed))
    print("templates whose digest moved:", templates)
    found = []
    if moved:
        found.append(f"fingerprints moved: {moved}")
    if mismatched:
        found.append(f"pins differ on C26: {mismatched}")
    if changed != C26_COMPONENTS:
        found.append(f"changed components are not C26's 15: {changed}")
    if templates != C26_RECORDS:
        found.append(f"moved template digests are not C26's nine: {templates}")
    stale = {
        k: v["c25_digest_stored_in"]
        for k, v in evidence["record_templates_digest_moved"].items()
        if v["c25_digest_stored_in"]
    }
    if stale:
        found.append(f"C25 template digests stored in {stale}")
    if found:
        raise SystemExit("C26 DELTA REFUSED: " + "; ".join(found))
    print("c26 delta passed")


if __name__ == "__main__":
    main()
