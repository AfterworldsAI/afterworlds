"""Post-merge foundation integration check of the exact C11 preview bytes
(CRD Issue 15d M1, after PR #232). Read-only: writes only
``reports/foundation-integration.json``. SIMULATION evidence; it records,
selects and accepts nothing and credits no playability.

    python review-15d-m1/native-c11/check_foundation_integration.py
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path[:0] = [str(REPO / "src"), str(REPO)]

import afterworlds  # noqa: E402
from afterworlds.ingestion.mechanical.oracle import (  # noqa: E402
    committed_inputs_for,
    load_accepted_inputs,
)
from afterworlds.ingestion.mechanical.representation import (  # noqa: E402
    WeaponAndArmorGrantFact,
)
from afterworlds.pipeline.rpg import srd_inventory as inv  # noqa: E402
from afterworlds.pipeline.rpg.capability import (  # noqa: E402
    ADAPTER_VERSION,
    CERTIFIED_RELEASE,
    EXCLUSIONS,
    MANIFEST,
    MANIFEST_VERSION,
    AdjudicationRefusal,
    CapabilityStatus,
    Operation,
    _governing,
    certify,
    certify_template,
)
from afterworlds.pipeline.rpg.checks import ORDER_CHECK_BONUSES  # noqa: E402
from afterworlds.services.dnd5e_state.authority import (  # noqa: E402
    component_schema_id,
)
from tests.services.dnd5e_state.builders import index_for, s1_entry  # noqa: E402

PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c11-PREVIEW.json"
PREVIEW_SHA = "78ff3c6ef9fae804d67d2cfe96e5dfd03e8d7d56654b18103ee865a83c894676"  # pragma: allowlist secret  # noqa: E501
MERGE = "0b3c5308e1aa5e689b00f4501b787e7ab91f96af"
OUT = HERE / "reports/foundation-integration.json"
PRE_MERGE_REPORT = HERE / "reports/c11-preview.json"
#: Uncommitted schema-24 patch this check runs on (owned by the primary CLI).
DIRTY = (
    "src/afterworlds/ingestion/mechanical/projection.py",
    "src/afterworlds/ingestion/mechanical/representation.py",
    "src/afterworlds/ingestion/mechanical/schema_lift.py",
    "src/afterworlds/ingestion/mechanical/validation.py",
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def list_sha(items: Any) -> str:
    return hashlib.sha256(json.dumps(sorted(items)).encode()).hexdigest()


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=REPO, capture_output=True, text=True, check=True
    ).stdout.strip()


def operations(old: Any, new: Any, old_s1: Any, new_s1: Any) -> dict[str, Any]:
    """Certify, governing set and manifest fingerprint per executable
    operation, C10 against the preview, recomputed under this adapter."""

    def entries(index: Any, op: Operation) -> list[list[str]]:
        return sorted(
            [rk, ck, component_schema_id(index.component(rk, ck))]
            for rk, ck in _governing(index, op)
        )

    def outcome(op: Operation, index: Any) -> str:
        try:
            certify(op, index)
            return "certified"
        except AdjudicationRefusal as exc:
            return exc.kind.value

    out: dict[str, Any] = {}
    for op, cap in MANIFEST.items():
        if cap.status is not CapabilityStatus.EXECUTABLE:
            continue
        s1 = op is Operation.CONTEST
        a, b = (old_s1, new_s1) if s1 else (old, new)
        ea, eb = entries(a, op), entries(b, op)
        fp = hashlib.sha256(json.dumps(eb, separators=(",", ":")).encode()).hexdigest()
        # Certify on the base binding, as the pre-merge report did; the
        # contest's S1-supplement outcome is recorded separately.
        out[op.value] = {
            "c10": outcome(op, old),
            "preview": outcome(op, new),
            **({"c10_s1": outcome(op, a), "preview_s1": outcome(op, b)} if s1 else {}),
            "governing_set_unchanged": ea == eb,
            "preview_fingerprint_equals_manifest": fp == cap.fingerprint,
            "changed": sorted(
                {tuple(r[:2]) for r in ea} ^ {tuple(r[:2]) for r in eb}
                | {tuple(r[:2]) for r in eb if r not in ea}
            ),
        }
    return out


def order_surface(old: Any, new: Any) -> dict[str, Any]:
    """PR #232's subject-specific authorities (Thaumaturge/Magician guard)."""
    out = {}
    for feature, role, alternative, _skills in ORDER_CHECK_BONUSES:

        def view(index: Any, feature: str = feature) -> dict[str, Any]:
            rec = index.record(feature)
            return {
                "certify_template": certify_template(index, feature),
                "schema_ids": sorted(component_schema_id(c) for c in rec.components),
                "chosen_option_grants": sorted(
                    repr(f.fact)
                    for c in rec.components
                    for f in c.facts
                    if isinstance(f.fact, WeaponAndArmorGrantFact)
                ),
            }

        a, b = view(old), view(new)
        out[f"{feature}/{role}"] = {
            "alternative": alternative,
            "certify_template_c10": a["certify_template"],
            "certify_template_unchanged": a["certify_template"]
            == b["certify_template"],
            "component_schema_ids_unchanged": a["schema_ids"] == b["schema_ids"],
            "chosen_option_grants_unchanged": a["chosen_option_grants"]
            == b["chosen_option_grants"],
            "chosen_option_grant_facts": len(a["chosen_option_grants"]),
        }
    return out


def inventory(new_index: Any) -> dict[str, Any]:
    committed = inv.load_inventory()
    rows = {r["id"]: r for r in committed["rows"]}
    base = inv.generate_membership()
    stale = sorted(
        i
        for i, g in base.rows.items()
        if any(rows[i].get(k) != v for k, v in g.items())
    )
    header_drift = sorted(
        k for k, v in base.header.items() if committed["header"].get(k) != v
    )
    # Rows, digests and source accounting from the preview's bytes; the
    # generator's projection and certificate inputs are C10's, so the
    # preview's certificate inputs are taken from its own index instead.
    pre = inv.generate_membership(oracle_path=PREVIEW)
    cert_new = inv._certificate_inputs(new_index)
    added = sorted(pre.rows.keys() - base.rows.keys())
    removed = sorted(base.rows.keys() - pre.rows.keys())
    common = sorted(pre.rows.keys() & base.rows.keys())

    def moved(field: str) -> list[str]:
        return [i for i in common if pre.rows[i].get(field) != base.rows[i].get(field)]

    digest = moved("digest")
    cert_moved = sorted(
        i
        for i in common
        if pre.rows[i]["component"] is not None
        and cert_new.get((pre.rows[i]["record"], pre.rows[i]["component"]), [])
        != base.rows[i].get("certificate_inputs", [])
    )
    handling = moved("handling")
    non_open = {
        i: r["disposition"] for i, r in rows.items() if r["disposition"] != "open"
    }
    proof_rows = {
        i: {
            "disposition": d,
            "digest_unchanged": i in base.rows and i not in digest,
            "certificate_inputs_unchanged": i not in cert_moved,
            "bound_projection": rows[i]["proof"]["projection_uuid"],
            "bound_adapter": rows[i]["proof"]["adapter_version"],
        }
        for i, d in non_open.items()
    }
    return {
        "inventory_sha256": sha(inv.INVENTORY_PATH),
        "baseline_reproduces_committed_inventory": not stale and not header_drift,
        "baseline_stale_rows": stale,
        "baseline_header_drift": header_drift,
        "dispositions": dict(Counter(r["disposition"] for r in rows.values())),
        "rows": {"c10": len(base.rows), "preview": len(pre.rows)},
        "records_components": {
            "c10": [base.header["records"], base.header["components"]],
            "preview": [pre.header["records"], pre.header["components"]],
        },
        "representation_schema": {
            "c10": base.header["representation_schema"],
            "preview": pre.header["representation_schema"],
        },
        "source_units": {
            "c10": base.header["source_units"]["total"],
            "preview_equals_c10": pre.header["source_units"]
            == base.header["source_units"],
            "spanned": pre.header["source_units"]["spanned"],
            "supporting_only": pre.header["source_units"]["supporting_only"],
            "excluded_by_accepted_review": sum(
                pre.header["source_units"]["excluded_by_accepted_review"].values()
            ),
        },
        "ids_added": added,
        "ids_removed": removed,
        "digest_changed": {
            "count": len(digest),
            "components": sum(1 for i in digest if base.rows[i]["component"]),
            "records": sum(1 for i in digest if not base.rows[i]["component"]),
            "ids_sha256": list_sha(digest),
        },
        "handling_changed": {"count": len(handling), "ids_sha256": list_sha(handling)},
        "certificate_inputs_changed": {
            i: {
                "c10": base.rows[i].get("certificate_inputs", []),
                "preview": cert_new.get(
                    (pre.rows[i]["record"], pre.rows[i]["component"]), []
                ),
            }
            for i in cert_moved
        },
        "fact_families_added": dict(
            Counter(
                fam
                for i in common
                for fam in set(pre.rows[i].get("facts") or [])
                - set(base.rows[i].get("facts") or [])
            )
        ),
        "non_open_rows": proof_rows,
    }


def decision_record(preview: Any) -> dict[str, Any]:
    """D1 A / D2 a and the Split ruling, read off the preview's own bytes."""
    rep = json.loads(PREVIEW.read_bytes())["representation"]
    turns = {}
    profile_overlap = []
    for c in rep["components"]:
        fams = {f["family"] for f in c["facts"]}
        for f in c["facts"]:
            if f["family"] == "created_creature_turn":
                turns[f"{c['record_key']}/{c['semantic_key']}"] = [
                    f["turn"],
                    f["controlled_while_ridden"],
                    f["independent_after_incapacitated_creator"],
                ]
        if {"created_creature_turn", "creature_initiative"} <= fams:
            profile_overlap.append(c["record_key"])
    branched = {k: v for k, v in turns.items() if v[1] or v[2]}
    splits = {
        k: v[0]
        for k, v in turns.items()
        if k.startswith(("monsters.black_pudding.", "monsters.ochre_jelly."))
    }
    return {
        "created_creature_turn": len(turns),
        "by_turn": dict(Counter(v[0] for v in turns.values())),
        "none_on_a_creature_profile": not profile_overlap,
        "branches_only_on_find_steed_shares_count": branched
        == {"spells.find_steed/effect": ["shares_creator_count", True, True]},
        "splits_inherit_original_count": splits
        == {
            "monsters.black_pudding.black_pudding/reactions": "inherits_creator_count",
            "monsters.ochre_jelly.ochre_jelly/reactions": "inherits_creator_count",
        },
        "simulacrum_on_creator_turn": turns.get("spells.simulacrum/effect", [None])[0]
        == "on_creator_turn",
        "true_polymorph_after_creator": turns.get(
            "spells.true_polymorph/effect", [None]
        )[0]
        == "after_creator",
        "turn_facts_sha256": list_sha(json.dumps([k, v]) for k, v in turns.items()),
        "runtime_consumers_of_created_creature_turn": sorted(
            str(p.relative_to(REPO))
            for p in (REPO / "src/afterworlds/pipeline").rglob("*.py")
            if "created_creature_turn" in p.read_text(encoding="utf-8")
        ),
    }


def main() -> None:
    assert sha(PREVIEW) == PREVIEW_SHA, "preview bytes moved"
    assert (
        Path(afterworlds.__file__).resolve().is_relative_to(REPO)
    ), afterworlds.__file__
    assert ADAPTER_VERSION == "15b-d20-9" and MANIFEST_VERSION == "15b-manifest-8"
    head = git("rev-parse", "HEAD")
    assert git("merge-base", "--is-ancestor", MERGE, head) == ""
    package, release = str(CERTIFIED_RELEASE[0]), CERTIFIED_RELEASE[1]
    c10 = committed_inputs_for(package, release)
    assert c10 is not None
    preview = load_accepted_inputs(PREVIEW)
    old, new = index_for(c10), index_for(preview)
    ops = operations(
        old, new, index_for(c10, (s1_entry(),)), index_for(preview, (s1_entry(),))
    )
    pre_merge = json.loads(PRE_MERGE_REPORT.read_bytes())["sequencing"]
    pre_gov = {
        k: {kk: v[kk] for kk in ("governing_set_unchanged", "changed")}
        | {
            "preview_fingerprint_equals_manifest": v[
                "preview_fingerprint_equals_manifest"
            ]
        }
        for k, v in pre_merge["governing_components"].items()
    }
    now_gov = {
        k: {
            "governing_set_unchanged": v["governing_set_unchanged"],
            "changed": [list(x) for x in v["changed"]],
            "preview_fingerprint_equals_manifest": v[
                "preview_fingerprint_equals_manifest"
            ],
        }
        for k, v in ops.items()
    }
    report = {
        "label": "SIMULATION - post-merge integration receipt; records, selects and "
        "accepts nothing; no playability credit",
        "issue": "CRD Issue 15d M1 (#231), after PR #232",
        "head": head,
        "merge_in_head": MERGE,
        "preview_sha256": PREVIEW_SHA,
        "adapter_version": ADAPTER_VERSION,
        "manifest_version": MANIFEST_VERSION,
        "checker_sha256": sha(Path(__file__)),
        "builder_sha256": sha(HERE / "build_c11_preview.py"),
        "pre_merge_report_sha256": sha(PRE_MERGE_REPORT),
        "uncommitted_schema_patch_sha256": {p: sha(REPO / p) for p in DIRTY},
        "source_pins_rehashed": {
            p: "missing" if not (REPO / p).is_file() else sha(REPO / p) == d
            for p, d in json.loads(PRE_MERGE_REPORT.read_bytes())["pins"].items()
        },
        "operations": ops,
        "governing_sets_moved": sorted(
            k for k, v in ops.items() if not v["governing_set_unchanged"]
        ),
        "sequencing_equals_pre_merge_report": now_gov == pre_gov
        and {k: v["c10"] for k, v in ops.items()}
        == pre_merge["c10_as_committed"]["certify"]
        and {k: v["preview"] for k, v in ops.items()}
        == pre_merge["preview"]["certify"],
        "order_check_bonus_surface": order_surface(old, new),
        "inventory": inventory(new),
        "decision_record": decision_record(preview),
        "adapter_exclusions": list(EXCLUSIONS),
    }
    assert sha(PREVIEW) == PREVIEW_SHA, "preview bytes moved during the check"
    OUT.write_text(
        json.dumps(report, indent=1, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(OUT)


if __name__ == "__main__":
    main()
