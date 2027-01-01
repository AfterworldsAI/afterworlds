"""CRD Issue 15d C31 -- the independent delta (standard library only).

REVIEW MATERIAL ONLY. Imports no project code and reads neither the builder
nor the candidate. The expected change is parsed from the SRD sentence
itself (playing-the-game.md, *Moving around Other Creatures*), and the
preview is compared with recorded C30 as raw JSON:

    venv/Scripts/python.exe -I review-15d-m2/native-c31/delta_check.py SANDBOX

``SANDBOX`` is the schema-43 sandbox (``sandbox.py``); its
``representation.py`` is compared with ``REV``'s by ``ast``, enum by enum.
Writes ``reports/c31-delta.json``.
"""

from __future__ import annotations

import ast
import collections
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
REV = "5d59a8f57d1f8dd0a8a42444cea6bcfc8adb213c"
C30 = (
    REPO
    / "src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c30.json"  # noqa: E501
)
C30_SHA = "b3f831e140b9fbfb6324bf2d0507313490f7135f147e7a8b89bc12e07817a848"  # noqa: E501  # pragma: allowlist secret
PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c31-PREVIEW.json"
PREVIEW_SHA = "bc3edacda9c69a0332ccaec635304339fc2f05ea06c6ce621495e089523013e2"  # noqa: E501  # pragma: allowlist secret
SRD = REPO / "docs/sources/community/dnd-5e-srd-markdown/playing-the-game.md"
HEADING = "#### Moving around Other Creatures"
BATCH = "combat-damage-breaking"
LIFT = "5d-lift-schema-42-to-43"
SCHEMA_43 = "5d-representation-schema-43"
REP = "afterworlds/ingestion/mechanical/representation.py"
SENTENCE = re.compile(
    r"If you somehow end a turn in a space with another creature, you have the "
    r"(?P<condition>\w+) condition \(see \"Rules Glossary\"\) unless you are "
    r"(?P<small>\w+) or are of a (?P<relation>larger|smaller) size than the "
    r"other creature\."
)
#: The keys every applicability payload carries (schema 1-3, emitted always).
BASE_KEYS = ("any_of", "comparison", "kind", "negated", "phase", "quantity")
BASE_KEYS += ("trigger", "value")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canon(x: Any) -> str:
    return json.dumps(x, sort_keys=True, separators=(",", ":"))


def applicability(kind: str, **fields: Any) -> dict[str, Any]:
    out: dict[str, Any] = {k: None for k in BASE_KEYS}
    out.update({"any_of": [], "kind": kind, "negated": False, **fields})
    return out


def printed() -> dict[str, Any]:
    """The rule, from the SRD alone."""
    lines = SRD.read_text(encoding="utf-8").split("\n")
    start = lines.index(HEADING)
    end = next(i for i in range(start + 1, len(lines)) if lines[i].startswith("#"))
    hits = [
        (i + 1, m) for i in range(start, end) for m in [SENTENCE.search(lines[i])] if m
    ]
    assert len(hits) == 1, hits
    line, m = hits[0]
    assert m["relation"] == "larger"
    arm = {
        "at_least": None,
        "at_most": None,
        "category": None,
        "measured": "subject",
        "reference": None,
        "relation": None,
    }
    return {
        "line": line,
        "sentence": m.group(0),
        "fact": {
            "condition": m["condition"].lower(),
            "effect": "applies",
            "family": "condition_effect",
        },
        "trigger": applicability("ends_turn_in_occupied_space"),
        # "unless you are Tiny or are of a larger size than the other creature"
        "exception": applicability(
            "size_comparison",
            negated=True,
            any_of=[
                {**arm, "category": m["small"].lower()},
                {
                    **arm,
                    "at_least": 1,
                    "relation": "larger",
                    "reference": "counterpart",
                },
            ],
        ),
    }


def multiset(items: list[Any]) -> collections.Counter[str]:
    return collections.Counter(canon(x) for x in items)


def rev_blob(rel: str) -> bytes:
    return subprocess.run(
        ["git", "cat-file", "blob", f"{REV}:src/{rel}"],
        cwd=REPO,
        capture_output=True,
        check=True,
    ).stdout


def enums(source: bytes) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for node in ast.parse(source).body:
        if isinstance(node, ast.ClassDef) and any(
            getattr(b, "id", "") == "StrEnum" for b in node.bases
        ):
            out[node.name] = [
                s.value.value
                for s in node.body
                if isinstance(s, ast.Assign) and isinstance(s.value, ast.Constant)
            ]
    return out


def main(sandbox: Path) -> None:
    rule = printed()
    raw30, raw31 = C30.read_bytes(), PREVIEW.read_bytes()
    assert sha(raw30) == C30_SHA and raw30 == rev_blob(
        "afterworlds/ingestion/mechanical/oracles/" + C30.name
    )
    assert sha(raw31) == PREVIEW_SHA, sha(raw31)
    old, new = json.loads(raw30), json.loads(raw31)
    checks: dict[str, Any] = {}

    # Top level: only the representation, its schema and acceptance move.
    checks["top_level_moved"] = sorted(
        k for k in old.keys() | new.keys() if old.get(k) != new.get(k)
    )
    assert checks["top_level_moved"] == [
        "acceptance",
        "representation",
        "representation_schema",
    ], checks["top_level_moved"]

    # Representation: one component replaced, one claim added.
    ro, rn = old["representation"], new["representation"]
    moved = {}
    for f in sorted(ro.keys() | rn.keys()):
        a, b = multiset(ro.get(f, [])), multiset(rn.get(f, []))
        if a != b:
            moved[f] = {
                "removed": sum((a - b).values()),
                "added": sum((b - a).values()),
            }
    assert moved == {
        "components": {"removed": 1, "added": 1},
        "provenance": {"removed": 0, "added": 1},
    }, moved
    key = ("play.combat", "ending_in_occupied_space")

    def comp(rep: dict[str, Any]) -> dict[str, Any]:
        (x,) = [
            x for x in rep["components"] if (x["record_key"], x["semantic_key"]) == key
        ]
        return x

    was, now = comp(ro), comp(rn)
    assert was["facts"] == [rule["fact"]], was["facts"]
    assert was["applies_when"] is None and was["fact_qualifiers"] == []
    (fact_claim,) = [
        c
        for c in ro["provenance"]
        if c["target_kind"] == "fact" and tuple(c["target_key"][:2]) == key
    ]
    fact_key, span = fact_claim["target_key"][2], fact_claim["span_id"]
    expected = {
        **was,
        "applies_when": rule["trigger"],
        "fact_qualifiers": [
            {"applies_when": rule["exception"], "fact_key": fact_key, "option_key": ""}
        ],
    }
    assert now == expected, (now, expected)
    (added,) = list(
        (multiset(rn["provenance"]) - multiset(ro["provenance"])).elements()
    )
    assert json.loads(added) == {
        "role": "contextual",
        "span_id": span,
        "target_key": [*key, fact_key, ""],
        "target_kind": "fact_qualifier",
    }, added
    # The claim's span is the component's own bound span, holding the sentence.
    (binding,) = [
        b for b in ro["prose_bindings"] if (b["record_key"], b["component_key"]) == key
    ]
    assert binding["span_id"] == span
    checks["component"] = {
        "before": was,
        "after": now,
        "claim_added": json.loads(added),
    }

    # Acceptance: one batch re-accepted (SIMULATED), one lift appended.
    ao, an = old["acceptance"], new["acceptance"]
    assert an["lifts"][:-1] == ao["lifts"] and an["lifts"][-1]["lift_id"] == LIFT
    assert an["lifts"][-1]["to_version"] == SCHEMA_43

    def by(rows: list[dict[str, Any]], k: str) -> dict[str, list[str]]:
        out: dict[str, list[str]] = collections.defaultdict(list)
        for r in rows:
            out[r[k]].append(canon(r))
        return out

    acc: dict[str, Any] = {}
    for f, k in (
        ("batches", "batch_id"),
        ("records", "batch_id"),
        ("review_unit_records", "batch_id"),
        ("schema_anchors", "batch_id"),
    ):
        a, b = by(ao[f], k), by(an[f], k)
        acc[f] = sorted(x for x in a.keys() | b.keys() if sorted(a[x]) != sorted(b[x]))
        assert set(acc[f]) <= {BATCH}, (f, acc[f])
        assert len(ao[f]) == len(an[f]), f
    (ba,) = [x for x in ao["batches"] if x["batch_id"] == BATCH]
    (bb,) = [x for x in an["batches"] if x["batch_id"] == BATCH]
    assert ba["resolved_scope"] == bb["resolved_scope"]
    assert bb["rule"].startswith("SIMULATION ONLY"), bb["rule"]
    (anchor,) = [x for x in an["schema_anchors"] if x["batch_id"] == BATCH]
    assert anchor["schema_version"] == SCHEMA_43
    checks["acceptance_moved"] = acc
    checks["acceptance_batch"] = {"rule": bb["rule"], "anchor": anchor}

    # Schema: the oracle carries only the declared identity. It must be 43 at
    # the hash the sandbox's schema_lift registers (read as text, not
    # imported), and C30's must be REV's schema 42. The manifest closure is
    # the schema tests' (tests/test_schema43.py).
    so, sn = old["representation_schema"], new["representation_schema"]
    checks["schema_keys_moved"] = sorted(
        k for k in so.keys() | sn.keys() if so.get(k) != sn.get(k)
    )
    assert checks["schema_keys_moved"] == ["hash", "version"]
    assert sn["version"] == SCHEMA_43, sn
    lift_src = (sandbox / "afterworlds/ingestion/mechanical/schema_lift.py").read_text(
        encoding="utf-8"
    )
    assert f'SCHEMA_43_HASH = "{sn["hash"]}"' in lift_src, sn
    assert f'SCHEMA_42_HASH = "{so["hash"]}"' in rev_blob(
        "afterworlds/ingestion/mechanical/schema_lift.py"
    ).decode("utf-8"), so
    assert f'lift_id="{LIFT}"' in lift_src
    checks["schema"] = {"c30": so, "c31": sn}

    # Enums, by ast: only ApplicabilityKind gains the one member.
    eo = enums(rev_blob(REP))
    en = enums((sandbox / REP).read_bytes())
    diff = {
        k: sorted(set(en.get(k, [])) ^ set(eo.get(k, [])))
        for k in eo.keys() | en.keys()
        if eo.get(k) != en.get(k)
    }
    assert diff == {"ApplicabilityKind": ["ends_turn_in_occupied_space"]}, diff
    checks["enum_delta"] = diff
    checks["srd"] = {"line": rule["line"], "sentence": rule["sentence"]}

    report = {
        "review_only": "not an acceptance, recording, publication or activation",
        "c30_sha256": C30_SHA,
        "preview_sha256": PREVIEW_SHA,
        "checks": checks,
        "result": "all checks passed",
    }
    out = HERE / "reports/c31-delta.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, indent=1, sort_keys=True) + "\n", "utf-8")
    print(
        json.dumps(
            {
                k: checks[k]
                for k in (
                    "top_level_moved",
                    "schema_keys_moved",
                    "acceptance_moved",
                    "enum_delta",
                    "srd",
                )
            },
            indent=1,
        )
    )
    print("all checks passed")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]).resolve())
