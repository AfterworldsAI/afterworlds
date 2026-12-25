"""Integrated M1 creature-Reactions refresh of the inventory (CRD Issue 15d,
#231), in memory, from ``BASE`` (which already holds the m1-evidence batch).
Nothing closes and no disposition moves.

    venv/Scripts/python.exe review-15d-m1/m1-reactinv/refresh.py \
        [--dry | --collect | --candidate]

Input is always the inventory and AC1 catalogue at ``BASE`` (``git show``);
the working inventory must equal it or this refresh's own output (a written
candidate). In order, on a copy:

1. Header: the generated header may differ from ``BASE``'s only by
   ``HEADER_CHANGE`` and no generated row field may move; every proof is
   rebound (m1-evidence's ``rebind``). A header that has not moved yet is
   reported pending and nothing is rebound.
2. AC1: every key already linked at ``BASE`` (the styles chain, one row
   each, and m1-evidence's ``AC1_LINK``, several rows each) whose catalogue
   row moved has its ``BASE`` sentence replaced exactly once on every row
   that carries it and its IDs swapped (``AC1_CONTROLS`` join their keys);
   a new or moved key in neither ``AC1_LINK`` nor ``AC1_UNLINKED``, and an
   ``AC1_EXPECT_MOVED`` key that has not moved, are pending.
3. ``RESTATE`` (each old sentence exactly once), ``APPENDS`` and ``ADDED`` on
   proved rows (none may lose a test); ``LINK`` on open rows holding no proof
   and no note.
4. ``AC1_LINK`` keys append their sentence and IDs to their rows.

Every linked ID must collect. Detection (m1-evidence's ``detect``, reported
by every mode and blocking the write): a linked file modified against
``BASE`` or untracked whose content hash is not ``REVIEWED``; an AC1
catalogue other than ``AC1_CATALOGUE_SHA``; a collected node in an untracked
test file, or of a test function new against ``BASE`` in a modified linked
file, that no row links and ``UNLINKED_NODES`` does not explain.

No flag: refuses while anything is pending; every linked ID runs once
(``srd_inventory.run_evidence``) and any outcome but passed refuses; then
``srd_inventory.check`` against ``BASE``; ``BASE`` must fail against the new
header (stale control); the write, only if the file did not change
meanwhile. ``--dry`` does all of it with every linked ID assumed passed and
writes nothing (a header still pending makes its stale control pending, not
a refusal). ``--collect`` stops after collection. Neither is evidence.

``--candidate`` (a CI optimization for this PR): after the same collection,
membership and detection, refuses while anything is pending; supplies no
evidence (nothing run, nothing assumed passed), so ``srd_inventory.check``
reports every linked proof of a claimed row absent, and those errors alone,
one per linked test, are set aside (``beyond_absent``); any other error, an
invalidated claim, or a ``BASE`` that fails the new header only for absent
evidence refuses. It then writes the inventory and ``CANDIDATE-UNVERIFIED.txt``
beside this file. The inventory stores no outcome, so it credits no pass:
it is an UNVERIFIED candidate until CI's full linked proof and accepted-base
check pass on the same head. A later no-flag run verifies it and removes
the stamp.
"""

from __future__ import annotations

import copy
import hashlib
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


ev = _load("m1_evidence_tool", HERE.parent / "m1-evidence" / "refresh.py")
d = _load("m1_reactinv_data", HERE / "reactinv.py")
prev = d.prev  # m1-evidence's data: what BASE already holds
ev.d = d  # its rebind, _wanted_files and detect read this batch's data
m, inv, sr, refuse = ev.m, ev.inv, ev.sr, ev.refuse
REPO = ev.REPO
A1 = prev.A1


def header_step(
    base: Mapping[str, Any], membership: Any
) -> tuple[dict[str, Any], list[str]]:
    """Step 1: rebound, or unchanged and pending while the header is unmoved."""
    moved = {
        k: (base["header"].get(k), v)
        for k, v in membership.header.items()
        if base["header"].get(k) != v
    }
    if not moved:
        return copy.deepcopy(dict(base)), [
            f"{UNMOVED} to {d.HEADER_CHANGE} "
            "(capability.ADAPTER_VERSION, m1-reactcert); nothing rebound"
        ]
    return ev.rebind(gain(base, membership), membership), []


UNMOVED = "the generated header has not moved"


def gain(base: Mapping[str, Any], membership: Any) -> dict[str, Any]:
    """A copy of *base* with ``INPUTS_GAINED`` applied: the stale control
    checks this, so only the header binding can make it fail."""
    gained = copy.deepcopy(dict(base))
    rows = {row["id"]: row for row in gained["rows"]}
    for ident, labels in d.INPUTS_GAINED.items():
        row, gen = rows[ident], membership.rows[ident]
        want = sorted({*row["certificate_inputs"], *labels})
        if "proof" in row or gen["certificate_inputs"] != want:
            refuse(f"{ident}: expected an unproved row gaining exactly {labels}")
        row["certificate_inputs"] = want
    return gained


def _carried() -> dict[str, tuple[str, ...]]:
    """Every AC1 key linked at BASE and the rows holding its sentence."""
    chain = {k: (i,) for k, i in sr.links().items()}
    if both := sorted(chain.keys() & prev.AC1_LINK.keys()):
        refuse(f"AC1 keys linked by both the chain and m1-evidence: {both}")
    return chain | dict(prev.AC1_LINK)


def _sentence(key: str, row: Mapping[str, Any], label: str) -> str:
    if key in prev.AC1_LINK or key in d.AC1_LINK:  # omissions said as such
        return str(ev._ac1_sentence(key, row, label))  # noqa: SLF001
    return str(m.ac1_sentence(key, row, label))


def _ids(cat: Mapping[str, Any], key: str, *, new: bool) -> set[str]:
    ids = set(sr.ac1_ids(cat, key))
    if not cat[key].get("cases"):  # no probe, so no outcome node
        ids.discard(f"{A1}test_the_code_matches_the_reviewed_outcome[{key}]")
    if new:
        ids |= {A1 + t for t, keys in d.AC1_CONTROLS.items() if key in keys}
    return ids


def ac1(
    result: Mapping[str, Any], old: Mapping[str, Any], cat: Mapping[str, Any]
) -> tuple[set[str], list[str]]:
    """Step 2; returns the rows touched and what is pending."""
    rows = {row["id"]: row for row in result["rows"]}
    label = m.release_label(result["header"])
    carried, touched = _carried(), set()
    if gone := sorted(carried.keys() - cat.keys()):
        refuse(f"linked AC1 keys gone from the catalogue: {gone}")
    controlled = {k for keys in d.AC1_CONTROLS.values() for k in keys}
    if unlinked := sorted(controlled - carried.keys() - d.AC1_LINK.keys()):
        refuse(f"AC1_CONTROLS guard keys no row links: {unlinked}")
    for key, idents in carried.items():
        if old[key] == cat[key] and key not in controlled:
            continue
        was, now = _sentence(key, old[key], label), _sentence(key, cat[key], label)
        before, after = _ids(old, key, new=False), _ids(cat, key, new=True)
        for ident in idents:
            row = rows[ident]
            if row["note"].count(was) != 1:
                refuse(f"{ident}: AC1 {key}'s {d.BASE} sentence is not held once")
            row["note"] = row["note"].replace(was, now)
            tests = set(row["proof"]["tests"])
            if not before <= tests:
                refuse(f"{ident}: does not hold AC1 {key}'s {d.BASE} IDs")
            row["proof"]["tests"] = sorted((tests - before) | after)
        touched |= set(idents)
    loose = {k for k in cat if old.get(k) != cat[k]} - carried.keys()
    if both := sorted(d.AC1_LINK.keys() & d.AC1_UNLINKED.keys()):
        refuse(f"AC1 keys both linked and unlinked: {both}")
    if bad := sorted(d.AC1_LINK.keys() & carried.keys()):
        refuse(f"AC1 keys already linked at {d.BASE}: {bad}")
    if ghost := sorted((d.AC1_LINK.keys() | d.AC1_UNLINKED.keys()) - cat.keys()):
        refuse(f"AC1 keys that do not exist: {ghost}")
    pending = [
        f"AC1 {k}: the catalogue row has not moved, but its code now refuses "
        "(m1-reactac)"
        for k in d.AC1_EXPECT_MOVED
        if old[k] == cat[k]
    ]
    if missing := sorted(loose - d.AC1_LINK.keys() - d.AC1_UNLINKED.keys()):
        pending.append(f"new or moved AC1 keys with no disposition: {missing}")
    return touched, pending


def link_ac1(result: Mapping[str, Any], cat: Mapping[str, Any]) -> set[str]:
    """Step 4, after ``LINK`` gave the rows their proof: new keys join."""
    rows = {row["id"]: row for row in result["rows"]}
    label = m.release_label(result["header"])
    for key, idents in d.AC1_LINK.items():
        sentence, ids = _sentence(key, cat[key], label), _ids(cat, key, new=True)
        for ident in idents:
            row = rows[ident]
            if not row.get("proof") or sentence in row["note"]:
                refuse(f"{ident}: holds no proof, or AC1 {key}'s sentence already")
            row["note"] = f"{row['note']} {sentence}"
            row["proof"]["tests"] = sorted({*row["proof"]["tests"], *ids})
    return {i for idents in d.AC1_LINK.values() for i in idents}


def own(result: Mapping[str, Any]) -> set[str]:
    """Step 3; returns the rows touched."""
    header = result["header"]
    rows = {row["id"]: row for row in result["rows"]}
    for ident, edits in d.RESTATE.items():
        row = rows[ident]
        if not row.get("proof"):
            refuse(f"{ident}: restated but holds no proof")
        for was, now in edits:
            if row["note"].count(was) != 1:
                refuse(f"{ident}: the sentence to restate is not held once: {was}")
            row["note"] = row["note"].replace(was, now)
    for ident, text in d.APPENDS.items():
        if not rows[ident].get("proof") or text in rows[ident]["note"]:
            refuse(f"{ident}: nothing to append to, or appended already")
        rows[ident]["note"] = f"{rows[ident]['note']} {text}"
    for ident, tests in d.ADDED.items():
        proof = rows[ident].get("proof")
        if not proof:
            refuse(f"{ident}: ADDED names a row holding no proof")
        if not set(tests) - set(proof["tests"]):
            refuse(f"{ident}: ADDED adds nothing")
        proof["tests"] = sorted({*proof["tests"], *tests})
    for ident, (text, tests) in d.LINK.items():
        row = rows[ident]
        if row["disposition"] != "open" or "proof" in row or "note" in row:
            refuse(f"{ident} is not an open row without proof and note")
        row["proof"] = {k: header[k] for k in inv._PROOF_BINDING} | {  # noqa: SLF001
            "override_set_uuid": header["override_set_uuid"],
            "digest": row["digest"],
            "tests": sorted(set(tests)),
        }
        row["note"] = text
    return set(d.RESTATE) | set(d.APPENDS) | set(d.ADDED) | set(d.LINK)


def build(
    base: Mapping[str, Any],
    membership: Any,
    old: Mapping[str, Any],
    cat: Mapping[str, Any],
) -> tuple[dict[str, Any], set[str], list[str]]:
    result, pending = header_step(base, membership)
    touched, ac1_pending = ac1(result, old, cat)
    touched |= own(result) | link_ac1(result, cat)
    before = {r["id"]: r["disposition"] for r in base["rows"]}
    if moved := sorted(
        r["id"] for r in result["rows"] if before[r["id"]] != r["disposition"]
    ):
        refuse(f"dispositions moved: {moved}")
    return result, touched, pending + ac1_pending


def detect(linked: set[str], collected: set[str]) -> list[str]:
    """m1-evidence's detection; an unsettled catalogue is said as such."""
    said = "linked file changed, not reviewed at this content: "

    def sha(path: str) -> str:
        return hashlib.sha256((REPO / path).read_bytes()).hexdigest()

    pending = [
        f"{p} (now {sha(p.removeprefix(said))})" if p.startswith(said) else p
        for p in ev.detect(linked, collected)
    ]
    if d.AC1_CATALOGUE_SHA is None:
        sha = hashlib.sha256((REPO / m.AC1_JSON).read_bytes()).hexdigest()
        pending = [p for p in pending if not p.startswith("the AC1 catalogue")]
        pending.append(f"the AC1 catalogue is unsettled (m1-reactac; now {sha})")
    return pending


#: Written beside a ``--candidate`` inventory; removed once a no-flag run
#: verifies it. The inventory JSON itself is generated and cannot carry it.
CANDIDATE = HERE / "CANDIDATE-UNVERIFIED.txt"


def beyond_absent(doc: Mapping[str, Any], errors: list[str]) -> list[str]:
    """*errors* of a check given no evidence, less exactly one "absent" per
    test a row links (what a real run or CI's shards would supply). Any
    other error, a passed one included, is kept."""
    absent = inv.Evidence.ABSENT.value
    expected = {
        f"{row.get('id')}: proof {t} is {absent}"
        for row in doc.get("rows", [])
        for t in (row.get("proof") or {}).get("tests") or []
    }
    return [e for e in errors if e not in expected]


def _stamp(text: str) -> str:
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return (
        "UNVERIFIED CANDIDATE - pending the full CI linked-proof and "
        "accepted-base check on the same head.\n"
        f"inventory sha256 {sha} (from {d.BASE}, review-15d-m1/m1-reactinv)\n"
        "No linked test was run or assumed passed to make it; it carries no "
        "evidence and is no gate. Delete it only after that CI run, or a "
        "no-flag refresh.py run, passes.\n"
    )


def main(mode: str | None) -> None:
    if not Path(m.afterworlds.__file__).resolve().is_relative_to(m.SRC):
        refuse(f"afterworlds is imported from {m.afterworlds.__file__}")
    path = inv.INVENTORY_PATH
    read = path.read_bytes()
    text_base = ev._show(path.relative_to(REPO).as_posix())  # noqa: SLF001
    base = json.loads(text_base)
    old = json.loads(ev._show(m.AC1_JSON))["rows"]  # noqa: SLF001
    cat = json.loads((REPO / m.AC1_JSON).read_text("utf-8"))["rows"]
    membership = inv.generate_membership()
    result, touched, pending = build(base, membership, old, cat)
    text = inv.serialize_inventory(result)
    if read.decode("utf-8") not in (text_base, text):
        refuse(
            f"{path} is neither {d.BASE}'s nor this refresh's; it starts from "
            f"{d.BASE}"
        )
    if read.decode("utf-8") == text:
        print("the working inventory is this refresh's", end=" ")
        print("(UNVERIFIED candidate)" if CANDIDATE.exists() else "")
    checked = json.loads(text)
    tests = inv.proof_tests(checked)
    print(
        "header",
        checked["header"]["adapter_version"],
        checked["header"]["manifest_version"],
    )
    print("rows touched", len(touched))
    collected = ev.collect(ev._wanted_files(base))  # noqa: SLF001
    print("linked", len(tests), "| collected", len(collected))
    if missing := sorted(set(tests) - collected):
        refuse(f"{len(missing)} linked IDs do not collect: {missing[:20]}")
    pending += detect(set(tests), collected)
    print("pending", len(pending))
    for item in pending:
        print("  -", item)
    if mode == "--collect":
        print("all", len(tests), "linked IDs collect; wrote nothing")
        return
    if mode == "--candidate":
        if pending:
            refuse(f"{len(pending)} items pending; no candidate written")
        evidence: dict[str, Any] = {}  # none supplied, none simulated
    elif mode == "--dry":
        evidence = dict.fromkeys(tests, inv.Evidence.PASSED)
    else:
        if pending:
            refuse(f"{len(pending)} items pending; nothing run or written")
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
    baseline = inv.load_baseline(d.BASE)
    report = inv.check(
        checked, membership, approvals, evidence=evidence, baseline=baseline
    )
    errors = report.errors
    if mode == "--candidate":
        errors = beyond_absent(checked, errors)
        print("unevidenced: every linked proof absent, as given; not a pass")
    for line in errors:
        print("ERROR", line)
    if errors or report.invalidated:
        refuse(f"inv.check is not ok (invalidated: {report.invalidated})")
    unmoved = any(p.startswith(UNMOVED) for p in pending)
    control = base if unmoved else gain(base, membership)
    stale = inv.check(
        control, membership, approvals, evidence=evidence, baseline=baseline
    )
    stale_errors = stale.errors
    if mode == "--candidate":  # it must fail for more than the evidence
        stale_errors = beyond_absent(control, stale_errors)
    stale_ok = not stale_errors and not stale.invalidated
    print("stale control: BASE fails against the new header:", not stale_ok)
    for line in stale_errors[:3]:
        print("  e.g.", line)
    if stale_ok:
        if mode == "--dry" and unmoved:
            print("  (pending: the header has not moved, so BASE still passes)")
        else:
            refuse(f"the {d.BASE} inventory passed against the new header")
    disp = Counter(row["disposition"] for row in checked["rows"])
    print("dispositions", dict(sorted(disp.items())), "rows", len(checked["rows"]))
    if mode == "--dry":
        print("structure only (every linked ID assumed passed); wrote nothing")
        return
    if path.read_bytes() != read:
        refuse(f"{path} changed during the run")
    path.write_text(text, encoding="utf-8", newline="\n")
    if mode == "--candidate":
        CANDIDATE.write_text(_stamp(text), encoding="utf-8", newline="\n")
        print(
            "wrote",
            path,
            len(checked["rows"]),
            "rows: UNVERIFIED CANDIDATE, "
            "no linked test run; pending the full CI linked proof and "
            f"accepted-base check on the same head ({CANDIDATE.name})",
        )
        return
    CANDIDATE.unlink(missing_ok=True)  # verified here: no longer a candidate
    print("wrote", path, len(checked["rows"]), "rows (linked proofs passed)")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args not in ([], ["--dry"], ["--collect"], ["--candidate"]):
        raise SystemExit("usage: refresh.py [--dry | --collect | --candidate]")
    main(args[0] if args else None)
