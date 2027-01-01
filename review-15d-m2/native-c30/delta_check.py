"""CRD Issue 15d C30 -- independent delta check of the identity-only successor.

REVIEW MATERIAL ONLY. Shares no code with ``build_c30_preview.py`` and imports
no ``afterworlds`` module itself:

    venv/Scripts/python.exe -I review-15d-m2/native-c30/delta_check.py SANDBOX_DIR

* **Artifacts, as raw JSON.** Recorded C29 is read from ``REV``'s git blob
  (and the working-tree file must equal it). The C30 preview must equal it
  everywhere except ``representation_schema`` and exactly one record appended
  to ``acceptance.lifts``: every fact, span, anchor, review and acceptance
  record byte-equal.
* **Closures, from source text.** Every enum's members are read with ``ast``
  from ``representation.py`` at ``REV`` and in the sandbox (and must agree).
  The rows to correct are REV's own null ``vocabulary_member`` rows (113:
  111 schema 40, 2 schema 41); each must name, in the sandbox, exactly its
  owner enum's members, sorted, and contain its own member.
* **Everything else unmoved.** Every other manifest row and the rest of the
  schema payload are identical; REV hashes to ``SCHEMA_41_HASH`` and the
  sandbox to ``SCHEMA_42_HASH`` (both read from source text); the patch
  removes no source line except the version assignment.
* **Historical evidence.** C28/C29 files, recordings and approvals equal REV.

The contract dumps (schema payload and manifest rows with their owners) come
from ``dump_contract.py`` run in a subprocess against each tree.
"""

from __future__ import annotations

import ast
import difflib
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
ORACLES = "src/afterworlds/ingestion/mechanical/oracles"
C28 = (
    "srd-5-2-1-corpus-8781d4e0-a3b-c28.json",
    "344bb8a83546b4188e4e5997194f46b738f96b30251927c3125a8213ae15aca6",  # noqa: E501  # pragma: allowlist secret
)
C29 = (
    "srd-5-2-1-corpus-8781d4e0-a3b-c29.json",
    "c9e8568306df99c6dc792ccdcaf6a16b99a5102a03bd1b172da01b8d345033f1",  # noqa: E501  # pragma: allowlist secret
)
PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c30-PREVIEW.json"
REPORT = HERE / "reports/c30-delta.json"
REP = "afterworlds/ingestion/mechanical/representation.py"
LIFT = "afterworlds/ingestion/mechanical/schema_lift.py"
#: The historical C28/C29 evidence: their committed oracle files (not the
#: directory, whose README and supersession set a recording legitimately
#: edits), recordings, approvals and native packets.
HISTORICAL = (
    f"{ORACLES}/{C28[0]}",
    f"{ORACLES}/{C29[0]}",
    "review-15d-m2/recording-c28",
    "review-15d-m2/recording-c29",
    "review-15d-m2/native-c28",
    "review-15d-m2/native-c29",
)

_spec = importlib.util.spec_from_file_location("c30_sandbox", HERE / "sandbox.py")
assert _spec and _spec.loader
sb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sb)


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def git(*args: str) -> bytes:
    return subprocess.run(
        ["git", *args], cwd=REPO, capture_output=True, check=True
    ).stdout


def enums(source: str) -> dict[str, list[str]]:
    """Every ``*Enum`` class's member values, from the source text alone."""
    out = {}
    for node in ast.parse(source).body:
        if not isinstance(node, ast.ClassDef):
            continue
        bases = [getattr(b, "id", getattr(b, "attr", "")) for b in node.bases]
        if not any(b.endswith("Enum") for b in bases):
            continue
        values = [
            s.value.value
            for s in node.body
            if isinstance(s, ast.Assign)
            and len(s.targets) == 1
            and isinstance(s.targets[0], ast.Name)
            and not s.targets[0].id.startswith("_")
            and isinstance(s.value, ast.Constant)
            and isinstance(s.value.value, str)
        ]
        out[node.name] = values
    return out


def pinned_hash(source: str, n: int) -> str:
    m = re.search(rf'^SCHEMA_{n}_HASH = "([0-9a-f]{{64}})"', source, re.M)
    assert m, n
    return m.group(1)


def dump(tree: Path, out: Path) -> dict[str, Any]:
    subprocess.run(
        [sys.executable, "-I", str(HERE / "dump_contract.py"), str(tree), str(out)],
        check=True,
    )
    return json.loads(out.read_text("utf-8"))


def artifacts() -> dict[str, Any]:
    raw29 = git("cat-file", "blob", f"{sb.REV}:{ORACLES}/{C29[0]}")
    assert sha(raw29) == C29[1]
    assert (REPO / ORACLES / C29[0]).read_bytes() == raw29, "working-tree C29 moved"
    raw30 = PREVIEW.read_bytes()
    a, b = json.loads(raw29), json.loads(raw30)
    assert sorted(a) == sorted(b), (sorted(a), sorted(b))
    differing = sorted(k for k in a if a[k] != b[k])
    assert differing == ["acceptance", "representation_schema"], differing
    acc_a, acc_b = a["acceptance"], b["acceptance"]
    assert sorted(acc_a) == sorted(acc_b) or sorted(acc_b) == sorted(
        [*acc_a, "lifts"]
    ), (sorted(acc_a), sorted(acc_b))
    acc_diff = sorted(k for k in acc_b if acc_a.get(k) != acc_b[k])
    assert acc_diff == ["lifts"], acc_diff
    before, after = acc_a.get("lifts", []), acc_b["lifts"]
    assert after[: len(before)] == before and len(after) == len(before) + 1
    # Facts, anchors and the rest: byte-equal in canonical form.
    canon = {k: sha(json.dumps(a[k], sort_keys=True).encode()) for k in a}
    facts = sum(len(c["facts"]) for c in a["representation"]["components"])
    assert facts > 0
    return {
        "c29": {"file": C29[0], "sha256": C29[1], "equals_rev_blob": True},
        "c30_preview_sha256": sha(raw30),
        "top_level_differing": differing,
        "acceptance_differing": acc_diff,
        "representation_schema": {
            "c29": a["representation_schema"],
            "c30": b["representation_schema"],
        },
        "lifts_before": [x["lift_id"] for x in before],
        "lift_appended": after[-1],
        "schema_anchors_equal": acc_a.get("schema_anchors")
        == acc_b.get("schema_anchors"),
        "schema_anchor_count": len(acc_a.get("schema_anchors", [])),
        "equal_sections_sha256": {
            k: v
            for k, v in canon.items()
            if k not in ("acceptance", "representation_schema")
        },
        "representation_records": len(a["representation"]["records"]),
        "representation_components": len(a["representation"]["components"]),
        "representation_facts": facts,
    }


def contract(sandbox: Path) -> dict[str, Any]:
    head = sb.committed()
    with tempfile.TemporaryDirectory() as tmp:
        rev_tree = Path(tmp) / "rev"
        for rel, data in head.items():
            p = rev_tree / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        old = dump(rev_tree, Path(tmp) / "rev.json")
        new = dump(sandbox, Path(tmp) / "new.json")
    src_old = head[REP].decode("utf-8")
    src_new = (sandbox / REP).read_text("utf-8")
    e_old, e_new = enums(src_old), enums(src_new)
    assert e_old == e_new, "an enum moved"
    lift_old, lift_new = head[LIFT].decode("utf-8"), (sandbox / LIFT).read_text("utf-8")
    assert old["hash"] == pinned_hash(lift_old, 41) == pinned_hash(lift_new, 41)
    assert new["hash"] == pinned_hash(lift_new, 42)
    assert (old["version"], new["version"]) == (
        "5d-representation-schema-41",
        "5d-representation-schema-42",
    )
    # Everything but the manifest and the version string is unchanged.
    po, pn = old["payload_without_introductions"], new["payload_without_introductions"]
    payload_diff = sorted(k for k in po.keys() | pn.keys() if po.get(k) != pn.get(k))
    assert all(
        po[k] == old["version"] and pn[k] == new["version"] for k in payload_diff
    )
    rows_old, rows_new = old["rows"], new["rows"]
    assert len(rows_old) == len(rows_new)
    nulls = [
        i
        for i, r in enumerate(rows_old)
        if r["kind"] == "vocabulary_member" and r["vocabulary"] is None
    ]
    by_schema: dict[str, int] = {}
    corrected = []
    for i, (o, n) in enumerate(zip(rows_old, rows_new, strict=True)):
        if i not in nulls:
            assert o == n, (o, n)
            continue
        assert {k: v for k, v in o.items() if k != "vocabulary"} == {
            k: v for k, v in n.items() if k != "vocabulary"
        }
        closure = sorted(e_new[n["owner"]])
        assert n["vocabulary"] == closure, (n, closure)
        assert n["name"] in closure
        by_schema[n["introduced_in"]] = by_schema.get(n["introduced_in"], 0) + 1
        corrected.append([n["owner"], n["name"], n["introduced_in"], len(closure)])
    assert len(nulls) == 113 and by_schema == {
        "5d-representation-schema-40": 111,
        "5d-representation-schema-41": 2,
    }, (len(nulls), by_schema)
    assert not [
        r for r in rows_new if r["kind"] == "vocabulary_member" and not r["vocabulary"]
    ]
    removed = {}
    for rel in sb.FILES:
        a = head[rel].decode("utf-8").split("\n")
        b = (sandbox / rel).read_text("utf-8").split("\n")
        removed[rel] = [
            line[1:]
            for line in difflib.unified_diff(a, b, n=0, lineterm="")
            if line.startswith("-") and not line.startswith("---")
        ]
    assert removed == {
        "afterworlds/ingestion/mechanical/projection.py": [],
        REP: ['REPRESENTATION_SCHEMA_VERSION = "5d-representation-schema-41"'],
        LIFT: [],
    }, removed
    vocabularies = sorted({c[0] for c in corrected})
    return {
        "rev_hash": old["hash"],
        "sandbox_hash": new["hash"],
        "payload_keys_differing": payload_diff,
        "manifest_rows": len(rows_new),
        "rows_unchanged": len(rows_new) - len(nulls),
        "rows_corrected": len(nulls),
        "rows_corrected_by_schema": by_schema,
        "vocabularies_corrected": {v: sorted(e_new[v]) for v in vocabularies},
        "corrected_rows": corrected,
        "enums_identical_rev_vs_sandbox": True,
        "lines_removed_by_patch": removed,
    }


def historical() -> dict[str, Any]:
    changed = git("diff", "--name-only", sb.REV, "--", *HISTORICAL).decode().split()
    untracked = (
        git("ls-files", "--others", "--exclude-standard", "--", *HISTORICAL)
        .decode()
        .split()
    )
    c28 = (REPO / ORACLES / C28[0]).read_bytes()
    assert sha(c28) == C28[1]
    assert not changed, changed
    return {
        "paths": list(HISTORICAL),
        "changed_vs_rev": changed,
        "untracked": untracked,
        "c28_sha256": C28[1],
    }


def main(sandbox: Path) -> None:
    proof = sb.check(sandbox)
    report = {
        "review_only": "not an acceptance, recording, publication or activation",
        "sandbox": {k: proof[k] for k in ("rev", "patch_sha256", "tree_sha256")},
        "artifacts": artifacts(),
        "contract": contract(sandbox),
        "historical": historical(),
    }
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text(json.dumps(report, indent=1, sort_keys=True) + "\n", "utf-8")
    c = report["contract"]
    print(
        json.dumps(
            {
                "rows_corrected_by_schema": c["rows_corrected_by_schema"],
                "vocabularies_corrected": len(c["vocabularies_corrected"]),
                "hashes": [c["rev_hash"], c["sandbox_hash"]],
                "artifact_differing": report["artifacts"]["top_level_differing"],
                "lift_appended": report["artifacts"]["lift_appended"],
                "historical_changed": report["historical"]["changed_vs_rev"],
            },
            indent=1,
        )
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]).resolve())
