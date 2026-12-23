"""Migrate the inventory to the recorded C26 for M1 combat styles (CRD Issue
15d, #231): a recording step, then the integrated-play refresh's rules
(``../m1-integrated-inventory/refresh.py``, loaded by path, unchanged) on this
batch's data (``styles_refresh.py``), carrying the repair refresh's chain.

    venv/Scripts/python.exe review-15d-m1/m1-styles-inventory/refresh.py \
        [--dry | --collect | --simulate [--collect]]

Input is always the inventory and AC1 catalogue at ``BASE`` (``git show``).
The recording step:

1. ``BASE`` holds ``BASE_COUNTS``. The regenerated header differs from it in
   ``HEADER_CHANGE`` exactly, and in the exclusions by ``EXCLUSION_CHANGE``
   exactly; the identities are BASE's. Generated fields move on
   ``GENERATED_MOVED`` rows only, each digest to its pin, and on the
   ``INPUTS_GAINED`` rows only by that one ``certificate_inputs`` label.
2. Every proof is rebound to the header; a moved proved row's proof is
   rebound to its new digest only with a reviewed restatement
   (``APPENDS``/``NOTE_EDITS``) and, outside ``--simulate``, a new witness
   in ``ADDED``.
3. The release label moves: each linked AC1 key's sentence at ``BASE`` is
   relabelled, then C25's label becomes C26's in every proved note.

Then the integrated refresh runs on the result unchanged (AC1 sentences to
the working catalogue, reviewed edits, mints, negatives, diagnostics,
unlinked IDs, nothing else changed, no disposition moved). Then each
``TRANSITIONS`` row, guarded at ``BASE``, reopens (``open``) with its reason,
new witnesses and an ``Open:`` residual; no other disposition may differ
from ``BASE``. Evidence (no flag): every linked ID runs once; ``inv.check``
against ``BASE``; ``BASE`` must fail against the new header; the write, only
if ``PENDING`` is empty and the file did not change meanwhile.

``--dry`` runs every step with every linked ID assumed passed and writes
nothing. ``--collect`` reports linked IDs that do not collect. ``--simulate``
does either on the C26 preview (``SIMULATION``): its rows on the committed
C25 projection, the recorded identity stood in by the preview's file and sha.
Neither writes, and neither is evidence.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent


def _load(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader  # noqa: S101 - a fixed, committed path
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# The repair refresh patches the chain's links and AC1 IDs on load; this
# batch's data then takes the integrated refresh's place.
rr = _load("repair_refresh_tool", HERE.parent / "m1-repair-inventory" / "refresh.py")
ip = rr.ip
m, inv = ip.m, ip.inv
refuse = m.refuse
sys.path.insert(0, str(HERE))
import styles_refresh as p  # noqa: E402

REPO = ip.REPO
GUARDED = "guarded_refusal"


def links() -> dict[str, str]:
    """Every linked AC1 key: the repair refresh's chain and this batch's."""
    return {**rr.links(), **p.AC1_NEW}


def ac1_ids(catalogue: Mapping[str, Mapping[str, Any]], *keys: str) -> set[str]:
    return rr.ac1_ids(catalogue, *keys) | {
        ip.d.A1 + t for t, named in p.AC1_CONTROLS_NEW.items() if set(named) & set(keys)
    }


ip.r.links = ip.links = links
ip.ac1_ids = ac1_ids
ip.p = p
ip.r.p.AC1_OPEN_CHANGED = {**ip.r.p.AC1_OPEN_CHANGED, **p.AC1_OPEN_CHANGED}


def _expected_header(simulate: bool) -> dict[str, tuple[str, str]]:
    want = dict(p.HEADER_CHANGE)
    if simulate:  # the preview keeps the committed projection
        del want["projection_uuid"]
        for k in ("oracle_file", "oracle_sha256"):
            want[k] = (want[k][0], p.SIMULATION[k])
    if unset := sorted(k for k, (_, v) in want.items() if v == p.UNSET):
        refuse(f"the recorded C26 identity is unset: {unset} (styles_refresh.RECORDED)")
    return want


def record(
    base: Mapping[str, Any],
    membership: Any,
    old_catalogue: Mapping[str, Any],
    *,
    simulate: bool = False,
) -> tuple[dict[str, Any], set[str]]:
    """Steps 1-3 on a copy of *base*: the recorded inventory and its rows
    changed beyond the rebinding and the label."""
    counts = (
        len(base["rows"]),
        len(inv.proof_tests(base)),
        sum(row["disposition"] == GUARDED for row in base["rows"]),
    )
    if counts != p.BASE_COUNTS:
        refuse(f"{p.BASE} holds {counts}, expected {p.BASE_COUNTS}")
    gen = membership.header
    was, now = p.EXCLUSION_CHANGE
    want = [now if x == was else x for x in base["header"]["exclusions"]]
    if base["header"]["exclusions"].count(was) != 1 or gen["exclusions"] != want:
        refuse("the exclusions moved other than EXCLUSION_CHANGE")
    moved_header = {
        k: (base["header"].get(k), v)
        for k, v in gen.items()
        if base["header"].get(k) != v and k != "exclusions"
    }
    if moved_header != _expected_header(simulate):
        refuse(
            f"the header moved {moved_header}, expected {_expected_header(simulate)}"
        )
    result = copy.deepcopy(dict(base))
    header = result["header"] = {**gen, "retired": base["header"]["retired"]}
    rows = {row["id"]: row for row in result["rows"]}
    if rows.keys() != membership.rows.keys():
        refuse("the generated identities differ from BASE's")

    gained = p.INPUTS_GAINED
    moved: set[str] = set()
    for ident, g in membership.rows.items():
        fields = sorted(k for k, v in g.items() if rows[ident].get(k) != v)
        if not fields:
            continue
        moved.add(ident)
        if ident in gained:
            old, labels = rows[ident]["certificate_inputs"], gained[ident]
            if fields != ["certificate_inputs"] or g[fields[0]] != sorted(
                [*old, *labels]
            ):
                refuse(f"{ident}: moved {fields}, expected only {labels} gained")
        elif (rows[ident]["digest"], g["digest"]) != p.GENERATED_MOVED.get(ident):
            refuse(f"{ident}: generated fields {fields} moved unpinned; review them")
        rows[ident].update(g)
    if stale := sorted((p.GENERATED_MOVED.keys() | gained) - moved):
        refuse(f"pinned rows whose generated fields did not move: {stale}")

    proved = {i for i, row in rows.items() if row.get("proof")}
    for ident in proved:
        proof = rows[ident]["proof"]
        for k in inv._PROOF_BINDING:
            if k in moved_header:
                proof[k] = header[k]
            elif proof.get(k) != header[k]:
                refuse(f"{ident}: proof {k} is not the header's")
        if proof.get("digest") != rows[ident]["digest"]:
            if ident not in p.APPENDS.keys() | p.NOTE_EDITS.keys():
                refuse(f"{ident}: its evidence moved; restate it before rebinding")
            # A note alone cannot carry a claim onto changed evidence.
            if not simulate and not p.ADDED.get(ident):
                refuse(f"{ident}: its evidence moved; ADDED names no new witness")
            proof["digest"] = rows[ident]["digest"]

    old_label, new_label = m.release_label(base["header"]), m.release_label(header)
    if old_label == new_label:
        refuse("the release label did not move: this is not a recording")
    for key, ident in rr.links().items():
        was_s = m.ac1_sentence(key, old_catalogue[key], old_label)
        if rows[ident]["note"].count(was_s) != 1:
            refuse(f"{ident}'s note does not hold AC1 {key}'s {p.BASE} sentence")
        rows[ident]["note"] = rows[ident]["note"].replace(
            was_s, m.ac1_sentence(key, old_catalogue[key], new_label)
        )
    for ident in proved:
        rows[ident]["note"] = rows[ident]["note"].replace(old_label, new_label)
        if old_label in rows[ident]["note"]:
            refuse(f"{ident}'s note still names {old_label}")
    return result, moved & proved


def transition(result: Mapping[str, Any], base: Mapping[str, Any]) -> None:
    """Step 5: each ``TRANSITIONS`` row, guarded at ``BASE``, reopens with a
    reason, the new witnesses and an ``Open:`` residual; nothing closes."""
    before = {row["id"]: row["disposition"] for row in base["rows"]}
    rows = {row["id"]: row for row in result["rows"]}
    for ident, reason in p.TRANSITIONS.items():
        row = rows[ident]
        if before.get(ident) != GUARDED or row["disposition"] != GUARDED:
            refuse(f"{ident} is not guarded at {p.BASE}: nothing to reopen")
        if not reason or not p.ADDED.get(ident):
            refuse(f"{ident}: a reopening needs a reason and a new witness")
        if "Open:" not in p.APPENDS.get(ident, ""):
            refuse(f"{ident}: a reopening must state what stays open")
        row["disposition"] = "open"
        row["transition"] = {"from": GUARDED, "reason": reason, "to": "open"}


def main(mode: str | None, simulate: bool) -> None:
    if not Path(m.afterworlds.__file__).resolve().is_relative_to(m.SRC):
        refuse(f"afterworlds is imported from {m.afterworlds.__file__}")
    path = inv.INVENTORY_PATH
    read = path.read_bytes()
    base = json.loads(ip._git_show(path.relative_to(REPO).as_posix()))
    old_catalogue = json.loads(ip._git_show(m.AC1_JSON))["rows"]
    catalogue = json.loads((REPO / m.AC1_JSON).read_text("utf-8"))["rows"]
    if simulate:
        preview = REPO / p.SIMULATION["path"]
        membership = inv.generate_membership(oracle_path=preview)
        for k in ("oracle_file", "oracle_sha256"):
            if membership.header[k] != p.SIMULATION[k]:
                refuse(f"the preview's {k} is {membership.header[k]}")
    else:
        membership = inv.generate_membership()
    recorded, rebound = record(base, membership, old_catalogue, simulate=simulate)
    result, touched = ip.refresh(recorded, membership, old_catalogue, catalogue)
    transition(result, base)
    text = inv.serialize_inventory(result)
    checked = json.loads(text)
    tests = inv.proof_tests(checked)
    print("simulated on the preview" if simulate else "recorded")
    print("label", m.release_label(checked["header"]))
    print(
        "header",
        checked["header"]["adapter_version"],
        checked["header"]["manifest_version"],
        checked["header"]["representation_schema"],
    )
    print("proved rows rebound to moved evidence", sorted(rebound))
    print("rows touched", len(touched | rebound))
    for ident in sorted(touched | rebound):
        print("  ", ident)
    print("linked", len(tests), "| run", 0 if mode or simulate else len(tests))
    if mode == "--collect":
        if missing := m.m23._c21_migrate().uncollected(tests):
            refuse(f"{len(missing)} linked IDs do not collect: {missing}")
        print("all", len(tests), "linked IDs collect; wrote nothing")
        return
    if mode == "--dry" or simulate:
        evidence = dict.fromkeys(tests, inv.Evidence.PASSED)
    else:
        if p.PENDING:
            refuse(f"{len(p.PENDING)} prerequisites pending: {p.PENDING}")
        evidence = inv.run_evidence(tests)
        failed = {
            t: o.value for t, o in evidence.items() if o is not inv.Evidence.PASSED
        }
        failed |= {t: "absent" for t in tests if t not in evidence}
        print("linked tests", len(tests), "not passed", len(failed))
        for t, o in sorted(failed.items()):
            print("  ", o, t)
        if failed:
            refuse("a linked test did not pass")
    approvals = inv.load_approvals()
    baseline = inv.load_baseline(p.BASE)
    report = inv.check(
        checked, membership, approvals, evidence=evidence, baseline=baseline
    )
    for line in report.errors:
        print("ERROR", line)
    if not report.ok or report.invalidated:
        refuse(f"inv.check is not ok (invalidated: {report.invalidated})")
    stale = inv.check(base, membership, approvals, evidence=evidence, baseline=baseline)
    print("stale control: BASE fails against the new header:", not stale.ok)
    if stale.ok:
        refuse(f"the {p.BASE} inventory passed against the new header")
    before = {row["id"]: row["disposition"] for row in base["rows"]}
    changed = sorted(
        r["id"] for r in checked["rows"] if before[r["id"]] != r["disposition"]
    )
    if changed != sorted(p.TRANSITIONS):
        refuse(f"dispositions changed {changed}, expected {sorted(p.TRANSITIONS)}")
    print("transitioned guarded_refusal -> open", changed)
    counts = Counter(row["disposition"] for row in checked["rows"])
    print("dispositions", dict(sorted(counts.items())), "rows", len(checked["rows"]))
    print("pending prerequisites", len(p.PENDING))
    for item in p.PENDING:
        print("  -", item)
    if mode == "--dry" or simulate:
        print("structure only (every linked ID assumed passed); wrote nothing")
        return
    if path.read_bytes() != read:
        refuse(f"{path} changed during the run")
    path.write_text(text, encoding="utf-8", newline="\n")
    print("wrote", path, len(checked["rows"]), "rows")


if __name__ == "__main__":
    args = sys.argv[1:]
    simulate = "--simulate" in args
    rest = [a for a in args if a != "--simulate"]
    if rest not in ([], ["--dry"], ["--collect"]) or (simulate and rest == ["--dry"]):
        raise SystemExit(
            "usage: refresh.py [--dry | --collect | --simulate [--collect]]"
        )
    main(rest[0] if rest else None, simulate)
