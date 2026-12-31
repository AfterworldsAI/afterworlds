"""CRD Issue 15d (#231 M2) -- independent delta check of the C29 preview:
recorded C28 plus exactly the printed creature senses.

REVIEW MATERIAL ONLY. Standard library only; it imports no project code and
reads neither the C29 builder nor its candidate. It reuses the proven C28
delta (``../native-c28/delta_check.py``, imported unchanged and pinned) for
the whole comparison (``check``): components, handling, provenance, review
units, obligations, acceptance rows and the lift. Only what C29 changes is
defined here:

* ``printed()``: every stat-block Senses line in animals.md,
  monsters-A-Z.md, spells.md and magic-items.md, re-parsed. Each named grant
  is one ``sensory_capability {sense, can_perceive: true, range_feet}`` fact on
  the stat block's header component (the C27 creature component carrying
  ``creature_skills``), found by the block's own heading. Passive Perception
  is not a fact: it is derived from creature_skills and Wisdom;
* no qualifiers;
* ``claims_on_own_spans``: each sense claim on a span its header alone binds
  (C28's rule admits the shared stat-block format spans);
* the base (recorded C28), the schemas and the lift.

FAIL-CLOSED PINS (set by hand when the inputs exist; see BUILD.md):
``BASE_SHA256`` (recorded C28), ``NEW`` (the C29 schema adding Blindsight
and Truesight), ``LIFT``, and ``UNIMPEDED`` (how the 7 Darkvision grants
"unimpeded by magical Darkness" are typed). Until each is set, ``check``
refuses to run.

    python -I review-15d-m2/native-c29/delta_check.py --preview PREVIEW
    python -I review-15d-m2/native-c29/delta_check.py --printed  # counts only
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
C28_DELTA = HERE.parent / "native-c28/delta_check.py"
#: The C28 delta, byte for byte, as committed in b9850449 (the one that passed
#: on the inc13 preview; the same text as ``f30a35f6…``, which had CRLF).
C28_DELTA_SHA256 = "255f71ab22f57b1f1ee820340e0f4cff0841f038deb07056cc08534e6cdba087"  # noqa: E501  # pragma: allowlist secret
assert hashlib.sha256(C28_DELTA.read_bytes()).hexdigest() == C28_DELTA_SHA256
_spec = importlib.util.spec_from_file_location("c28_delta", C28_DELTA)
assert _spec and _spec.loader
d: Any = importlib.util.module_from_spec(_spec)
sys.modules["c28_delta"] = d
_spec.loader.exec_module(d)

# ---------------------------------------------------------------------------
# PIN BLOCK (fail closed until set)
# ---------------------------------------------------------------------------
#: Recorded C28 (``recording-c28/recorded-followup.json``), committed and
#: selected in ec968d34.
ORACLES = REPO / "src/afterworlds/ingestion/mechanical/oracles"
BASE = ORACLES / "srd-5-2-1-corpus-8781d4e0-a3b-c28.json"
BASE_SHA256: str | None = (
    "344bb8a83546b4188e4e5997194f46b738f96b30251927c3125a8213ae15aca6"  # noqa: E501  # pragma: allowlist secret
)
#: C28's schema (frozen inc13), the base's.
OLD = {
    "version": "5d-representation-schema-40",
    "hash": "c983d73c93968b987cd21553eb4e258d147e1f56745619f23f9fee658667fdbd",  # pragma: allowlist secret  # noqa: E501
}
#: The C29 schema: Sense gains blindsight and truesight, and
#: SensoryCapabilityFact gains unimpeded_by_magical_darkness. From the senses
#: lane's ``schema41.patch`` (README, 30 Dec; ``SCHEMA_41_HASH``). Re-pin if
#: the patch changes before its freeze.
NEW: dict[str, str] | None = {
    "version": "5d-representation-schema-41",
    "hash": "6dd5c8e09ee746ad28869393c2671a42b2c93db4108d6c8a60d579a94448f7b7",  # pragma: allowlist secret  # noqa: E501
}
#: The C29 lift and C28's own (the base's last lift).
LIFT: str | None = "5d-lift-schema-40-to-41"
PRIOR_LIFT = "5d-lift-schema-39-to-40"
#: How a Darkvision grant "unimpeded by magical Darkness" is typed: the field
#: schema 41 adds, set only on those 7 grants. It is omitted when false (so
#: every other grant keeps C28's payload shape and fact key): no default field.
UNIMPEDED: dict[str, Any] | None = {"unimpeded_by_magical_darkness": True}
UNIMPEDED_DEFAULT: dict[str, Any] = {}
PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c29-PREVIEW.json"
REPORT = HERE / "reports/c29-delta.json"
# ---------------------------------------------------------------------------

FILES = ("animals.md", "monsters-A-Z.md", "spells.md", "magic-items.md")
LINE = re.compile(r"^\*\*Senses\*\* (.*?)(?:<br>)?\s*$")
GRANT = re.compile(
    r"^(Blindsight|Darkvision|Truesight|Tremorsense) (\d+) ft\."
    r"( \(unimpeded by magical Darkness\))?$"
)
PASSIVE = re.compile(r"^Passive Perception \d+$")
#: What the SRD prints, counted once by hand from senses-audit.md and held
#: here: lines, Passive-Perception-only lines, grants, stat blocks with a
#: grant, per sense, and the unimpeded lines.
PRINTED = {
    "lines": 336,
    "passive_only": 79,
    "grants": 309,
    "blocks": 257,
    "darkvision": 204,
    "blindsight": 82,
    "truesight": 17,
    "tremorsense": 6,
    "unimpeded": 7,
}


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower().replace("'", "")).strip("_")


def header_components(base: dict[str, Any]) -> dict[str, list[str]]:
    """Creature component key -> records: those carrying creature_skills."""
    rep = base["representation"]
    kind = {r["semantic_key"]: r["kind"] for r in rep["records"]}
    out: dict[str, list[str]] = {}
    for c in rep["components"]:
        if kind.get(c["record_key"]) == "creature" and any(
            f["family"] == "creature_skills" for f in c["facts"]
        ):
            out.setdefault(c["semantic_key"], []).append(c["record_key"])
    return out


def senses(
    base: dict[str, Any], *, typed: bool = True
) -> tuple[dict[tuple[str, str], list[Any]], Any]:
    """(record, component) -> its printed grants as facts; and the counts.
    ``typed=False`` (``--printed``) counts without the unimpeded typing."""
    heads = header_components(base)
    out: dict[tuple[str, str], list[dict[str, Any]]] = {}
    lines_seen, passive_only, unimpeded = 0, 0, 0
    per: dict[str, int] = {}
    for name in FILES:
        text = d.lines(name)  # recorded in the report's sources_sha256
        for i, line in enumerate(text):
            m = LINE.match(line)
            if not m:
                continue
            lines_seen += 1
            head = next(text[j] for j in range(i, -1, -1) if text[j].startswith("#"))
            comp = slug(head.lstrip("#").strip())
            (record,) = heads[comp]  # exactly one header component per block
            *grants, passive = [p.strip() for p in re.split(r"[;,] ", m.group(1))]
            assert PASSIVE.match(passive), (name, i + 1, passive)
            if not grants:
                passive_only += 1
                continue
            key = (record, comp)
            assert key not in out, (name, i + 1, key)
            facts = []
            for g in grants:
                gm = GRANT.match(g)
                assert gm, (name, i + 1, g)
                sense = gm.group(1).lower()
                per[sense] = per.get(sense, 0) + 1
                fact = {
                    "can_perceive": True,
                    "family": "sensory_capability",
                    "range_feet": int(gm.group(2)),
                    "sense": sense,
                }
                unimpeded += bool(gm.group(3))
                if typed and gm.group(3) and UNIMPEDED is None:
                    raise SystemExit(
                        f"{name}:{i + 1} prints 'unimpeded by magical Darkness'; "
                        "set UNIMPEDED to the C29 schema's typing first"
                    )
                if typed:
                    fact |= (UNIMPEDED or {}) if gm.group(3) else UNIMPEDED_DEFAULT
                facts.append(fact)
            out[key] = facts
    counts = {
        "lines": lines_seen,
        "passive_only": passive_only,
        "grants": sum(map(len, out.values())),
        "blocks": len(out),
        **{
            s: per.get(s, 0)
            for s in ("darkvision", "blindsight", "truesight", "tremorsense")
        },
        "unimpeded": unimpeded,
    }
    return out, counts


def claims_on_own_spans(base_path: Path, preview_path: Path) -> dict[str, Any]:
    """C29's one addition to the C28 comparison. A stat-block header also binds
    shared format spans (the 7 monsters-batch spans every animal header binds;
    five are bound to 331 headers), which C28's "a span bound to its own
    component" admits. Each added sense claim must instead sit on a span bound
    to its header alone: the block's own text, not the shared format prose."""
    G = json.loads(base_path.read_bytes())["representation"]
    P = json.loads(preview_path.read_bytes())["representation"]
    users: dict[str, set[tuple[str, str]]] = {}
    for b in G["prose_bindings"]:
        users.setdefault(b["span_id"], set()).add((b["record_key"], b["component_key"]))
    before = {d.canon(p) for p in G["provenance"]}
    sense_keys = {
        (x["record_key"], x["semantic_key"], d.fact_key(f))
        for x in P["components"]
        for f in d.every_fact(x)
        if f["family"] == "sensory_capability"
    }
    added = [
        p
        for p in P["provenance"]
        if d.canon(p) not in before and tuple(p["target_key"]) in sense_keys
    ]
    shared = [
        p for p in added if users.get(p["span_id"]) != {tuple(p["target_key"][:2])}
    ]
    assert added and not shared, shared[:3]
    return {"sense_claims": len(added), "each_on_a_span_its_header_alone_binds": True}


def configure(base_path: Path) -> dict[str, Any]:
    """Point the C28 delta at C29: its entries, base, schemas and lift."""
    missing = [
        n
        for n, v in (
            ("BASE_SHA256", BASE_SHA256),
            ("NEW", NEW),
            ("LIFT", LIFT),
        )
        if v is None
    ]
    if missing:
        raise SystemExit(f"C29 delta pins not set yet: {missing} (see BUILD.md)")
    data = base_path.read_bytes()
    assert hashlib.sha256(data).hexdigest() == BASE_SHA256, base_path.name
    base = json.loads(data)
    assert base["representation_schema"] == OLD
    assert base["acceptance"]["lifts"][-1]["lift_id"] == PRIOR_LIFT
    want, counts = senses(base)
    assert counts == PRINTED, (counts, PRINTED)
    d.ENTRIES.clear()
    d.QUALIFIERS.clear()
    d.printed = lambda: {k: list(v) for k, v in want.items()}
    d.printed_qualifiers = lambda: {}
    d.OLD, d.NEW, d.LIFT, d.PRIOR_LIFT = OLD, NEW, LIFT, PRIOR_LIFT
    out: dict[str, Any] = counts
    return out


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--base", type=Path, default=BASE)
    p.add_argument("--preview", type=Path, default=PREVIEW)
    p.add_argument("--report", type=Path, default=REPORT)
    p.add_argument("--printed", action="store_true", help="counts only")
    a = p.parse_args()
    if a.printed:  # store-free and base-free: what the SRD prints, mapped on C27
        _, counts = senses(json.loads(d.C27.read_bytes()), typed=False)
        print(json.dumps(counts, indent=1))
        assert counts == PRINTED, (counts, PRINTED)
        print("printed senses equal the pinned counts")
        return
    counts = configure(a.base)
    report = {
        **d.check(a.base, a.preview, a.report),
        "printed_senses": counts,
        "sense_claims": claims_on_own_spans(a.base, a.preview),
    }
    report["label"] = "independent C29 delta check (C28 delta reused); review material"
    text = (json.dumps(report, indent=1, sort_keys=True) + "\n").encode("utf-8")
    a.report.parent.mkdir(parents=True, exist_ok=True)
    if a.report.exists():
        assert a.report.read_bytes() == text, "delta report differs from this run"
        print("delta report identical to existing")
    else:
        a.report.write_bytes(text)
        print("delta report written")
    print(report["preview_sha256"], report["result"])


if __name__ == "__main__":
    main()
