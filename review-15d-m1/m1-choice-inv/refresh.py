"""C27 Reaction-choices refresh of the inventory (CRD Issue 15d, #231), in
memory, from ``BASE`` (``08ffd5e7``, the #261 merge, which holds the
m1-reactinv batch). Nothing closes and no disposition moves.

    venv/Scripts/python.exe review-15d-m1/m1-choice-inv/refresh.py \
        [--dry | --collect | --candidate]

Input is always the inventory and AC1 catalogue at ``BASE`` (``git show``);
the working inventory must equal it or this refresh's own output (a written
candidate). In order, on a copy:

1. Recording (``record``): the regenerated header differs from ``BASE``'s in
   ``HEADER_CHANGE`` exactly (C26 -> C27, adapter and manifest), the
   exclusions by ``EXCLUSION_CHANGE`` exactly; identities are ``BASE``'s;
   generated fields move on ``GENERATED_MOVED`` rows only (each digest to
   its pin) and on ``INPUTS_GAINED`` rows only by those certificate labels.
   Every proof is rebound to the header; a moved proved row's proof is
   rebound to its new digest only with a ``RESTATE``/``APPENDS`` entry and a
   new witness in ``ADDED``. C26's release label becomes C27's in every
   proved note.
2. AC1 (m1-reactinv's ``ac1``): every key linked at ``BASE`` (the styles
   chain, m1-evidence's and m1-reactinv's ``AC1_LINK``) whose catalogue row
   moved, or that ``AC1_CONTROLS`` names, has its sentence replaced exactly
   once and its IDs swapped (``BASE``'s controls out, ``AC1_CONTROLS`` in).
3. ``RETIRED`` IDs leave the rows that link them (each must be linked at
   ``BASE`` and no longer collect); then m1-reactinv's ``own`` (``RESTATE``,
   ``APPENDS``, ``ADDED``, ``LINK``) and ``link_ac1`` (``AC1_LINK``).

Every linked ID must collect. Detection (m1-evidence's, through
m1-reactinv's) blocks every write: a changed linked file whose hash is not
``REVIEWED``, an AC1 catalogue other than ``AC1_CATALOGUE_SHA``, an
unexplained collected node in a new or changed linked file.

No flag: refuses while anything is pending; every linked ID runs once and
any outcome but passed refuses; ``srd_inventory.check`` against ``BASE``;
``BASE`` must fail against the new header (stale control); the write, only
if the file did not change meanwhile. ``--dry``: the same with every linked
ID assumed passed, writing nothing (structure only). ``--collect`` stops
after collection and detection. Neither is evidence.

``--candidate``: refuses while anything is pending; supplies no evidence
(nothing run, nothing assumed passed), so ``srd_inventory.check`` reports
every linked proof of a claimed row absent and exactly those errors are set
aside; any other error, an invalidation, or a ``BASE`` that fails only for
absent evidence refuses. It writes the inventory and
``CANDIDATE-UNVERIFIED.txt`` beside this file: an UNVERIFIED candidate,
crediting no pass, until CI's full linked proof and accepted-base check pass
on the same head. A later no-flag run verifies it and removes the stamp.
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
from types import SimpleNamespace
from typing import Any

HERE = Path(__file__).resolve().parent


def _load(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader  # noqa: S101 - a fixed, committed path
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ri = _load("m1_reactinv_tool", HERE.parent / "m1-reactinv" / "refresh.py")
d = _load("m1_choice_inv_data", HERE / "choiceinv.py")
ev, sr, m, inv, refuse, REPO = ri.ev, ri.sr, ri.m, ri.inv, ri.refuse, ri.REPO
rd = d.rd  # m1-reactinv's data: what BASE already holds
GUARDED = "guarded_refusal"

# m1-reactinv's steps read this batch's data; the keys linked at BASE are
# m1-evidence's and m1-reactinv's, and BASE's controls are m1-reactinv's.
ri.d = ev.d = d
ri.prev = SimpleNamespace(AC1_LINK={**rd.prev.AC1_LINK, **rd.AC1_LINK})


def _ids(cat: Mapping[str, Any], key: str, *, new: bool) -> set[str]:
    ids = set(sr.ac1_ids(cat, key))
    if not cat[key].get("cases"):  # no probe, so no outcome node
        ids.discard(f"{ri.A1}test_the_code_matches_the_reviewed_outcome[{key}]")
    controls = d.AC1_CONTROLS if new else rd.AC1_CONTROLS
    return ids | {ri.A1 + t for t, keys in controls.items() if key in keys}


ri._ids = _ids  # noqa: SLF001

_untracked = ev._untracked_tests  # noqa: SLF001


def _new_tests() -> list[str]:
    """Untracked test files and those staged new against ``BASE`` (peers
    stage into the shared index, which ``ls-files --others`` misses)."""
    added = ev._git(
        "diff", "--name-only", "--diff-filter=A", d.BASE, "--", "tests"
    )  # noqa: SLF001
    staged = {
        f
        for f in added.split()
        if Path(f).name.startswith("test_") and f.endswith(".py")
    }
    return sorted(set(_untracked()) | staged)


ev._untracked_tests = _new_tests  # noqa: SLF001 - detect and _wanted_files read it


def unlinked_by_function(linked: set[str], collected: set[str]) -> dict[str, int]:
    """Diagnostic, not pending: collected nodes no row links in changed
    linked files, per function (detect audits new functions only, so a new
    parameter of an existing one shows here)."""
    changed = set(
        ev._git("diff", "--name-only", d.BASE, "--", "tests").split()
    )  # noqa: SLF001
    files = {t.partition("::")[0] for t in linked} & changed
    found = Counter(
        n.split("[")[0]
        for n in collected - linked - d.UNLINKED_NODES.keys()
        if n.partition("::")[0] in files
    )
    return dict(sorted(found.items()))


def record(base: Mapping[str, Any], membership: Any) -> tuple[dict[str, Any], set[str]]:
    """Step 1 on a copy of *base*; returns it and the proved rows moved."""
    gen = membership.header
    was, now = d.EXCLUSION_CHANGE
    want = [now if x == was else x for x in base["header"]["exclusions"]]
    if base["header"]["exclusions"].count(was) != 1 or gen["exclusions"] != want:
        refuse("the exclusions moved other than EXCLUSION_CHANGE")
    moved_header = {
        k: (base["header"].get(k), v)
        for k, v in gen.items()
        if base["header"].get(k) != v and k != "exclusions"
    }
    if moved_header != d.HEADER_CHANGE:
        refuse(f"the header moved {moved_header}, expected {d.HEADER_CHANGE}")
    result = copy.deepcopy(dict(base))
    header = result["header"] = {**gen, "retired": base["header"]["retired"]}
    rows = {row["id"]: row for row in result["rows"]}
    if rows.keys() != membership.rows.keys():
        refuse("the generated identities differ from BASE's")
    moved: set[str] = set()
    for ident, g in membership.rows.items():
        fields = sorted(k for k, v in g.items() if rows[ident].get(k) != v)
        if not fields:
            continue
        moved.add(ident)
        if ident in d.INPUTS_GAINED:
            old, labels = rows[ident]["certificate_inputs"], d.INPUTS_GAINED[ident]
            if fields != ["certificate_inputs"] or g[fields[0]] != sorted(
                {*old, *labels}
            ):
                refuse(f"{ident}: moved {fields}, expected only {labels} gained")
            if rows[ident].get("proof"):
                refuse(f"{ident}: INPUTS_GAINED names a proved row")
        elif (rows[ident]["digest"], g["digest"]) != d.GENERATED_MOVED.get(ident):
            refuse(f"{ident}: generated fields {fields} moved unpinned; review them")
        rows[ident].update(g)
    if stale := sorted((d.GENERATED_MOVED.keys() | d.INPUTS_GAINED.keys()) - moved):
        refuse(f"pinned rows whose generated fields did not move: {stale}")
    proved = {i for i, row in rows.items() if row.get("proof")}
    for ident in proved:
        proof = rows[ident]["proof"]
        for k in inv._PROOF_BINDING:  # noqa: SLF001
            if k in moved_header:
                proof[k] = header[k]
            elif proof.get(k) != header[k]:
                refuse(f"{ident}: proof {k} is not the header's")
        if proof.get("digest") != rows[ident]["digest"]:
            if ident not in d.RESTATE.keys() | d.APPENDS.keys():
                refuse(f"{ident}: its evidence moved; restate it before rebinding")
            if not d.ADDED.get(ident):  # a note alone cannot carry the claim
                refuse(f"{ident}: its evidence moved; ADDED names no new witness")
            proof["digest"] = rows[ident]["digest"]
    old_label, new_label = m.release_label(base["header"]), m.release_label(header)
    if old_label == new_label:
        refuse("the release label did not move: this is not a recording")
    for ident in proved:
        rows[ident]["note"] = rows[ident]["note"].replace(old_label, new_label)
    return result, moved & proved


def retire(result: Mapping[str, Any], base: Mapping[str, Any]) -> set[str]:
    """Step 3a: each ``RETIRED`` ID, linked at ``BASE``, leaves its rows."""
    linked = set(inv.proof_tests(base))
    if bad := sorted(set(d.RETIRED) - linked):
        refuse(f"RETIRED names IDs BASE does not link: {bad}")
    touched = set()
    for row in result["rows"]:
        proof = row.get("proof")
        if proof and (gone := set(proof["tests"]) & d.RETIRED.keys()):
            proof["tests"] = sorted(set(proof["tests"]) - gone)
            if not proof["tests"]:
                refuse(f"{row['id']}: retiring {sorted(gone)} leaves no witness")
            touched.add(row["id"])
    return touched


def build(
    base: Mapping[str, Any],
    membership: Any,
    old: Mapping[str, Any],
    cat: Mapping[str, Any],
) -> tuple[dict[str, Any], set[str], list[str]]:
    result, touched = record(base, membership)
    ac1_touched, pending = ri.ac1(result, old, cat)
    touched |= ac1_touched | retire(result, base)
    touched |= ri.own(result) | ri.link_ac1(result, cat)
    before = {r["id"]: r["disposition"] for r in base["rows"]}
    if moved := sorted(
        r["id"] for r in result["rows"] if before[r["id"]] != r["disposition"]
    ):
        refuse(f"dispositions moved: {moved}")
    return result, touched, pending


def moved_unrebound(base: dict[str, Any], result: dict[str, Any]) -> list[str]:
    """Moved rows whose BASE proof does not pin the old digest, or whose
    refreshed row and proof do not carry the new one."""
    before = {r["id"]: r for r in base["rows"]}
    after = {r["id"]: r for r in result["rows"]}
    bad = []
    for ident, (old, new) in d.GENERATED_MOVED.items():
        b, a = before[ident], after[ident]
        if (b["digest"], (b.get("proof") or {}).get("digest")) != (old, old):
            bad.append(f"{ident} at BASE")
        if (a["digest"], (a.get("proof") or {}).get("digest")) != (new, new):
            bad.append(f"{ident} refreshed")
    return bad


#: Written beside a ``--candidate`` inventory; removed once a no-flag run
#: verifies it. The inventory JSON itself is generated and cannot carry it.
CANDIDATE = HERE / "CANDIDATE-UNVERIFIED.txt"


def _stamp(text: str) -> str:
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return (
        "UNVERIFIED CANDIDATE - LOCAL, pending the full CI linked-proof and "
        "accepted-base check on the same head.\n"
        f"inventory sha256 {sha} (from {d.BASE}, review-15d-m1/m1-choice-inv)\n"
        "No linked test was run or assumed passed to make it; it carries no "
        "evidence, credits no test and is no gate. Delete it only after that "
        "CI run, or a no-flag refresh.py run, passes.\n"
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
        refuse(f"{path} is neither {d.BASE}'s nor this refresh's")
    if read.decode("utf-8") == text:
        print("the working inventory is this refresh's", end=" ")
        print("(UNVERIFIED candidate)" if CANDIDATE.exists() else "")
    checked = json.loads(text)
    tests = inv.proof_tests(checked)
    h = checked["header"]
    print("header", h["adapter_version"], h["manifest_version"], h["oracle_file"])
    print("rows touched", len(touched))
    collected = ev.collect(ev._wanted_files(base))  # noqa: SLF001
    print("linked", len(tests), "| collected", len(collected))
    if missing := sorted(set(tests) - collected):
        pending.append(f"{len(missing)} linked IDs do not collect")
        pending += [f"  not collected: {t}" for t in missing]
    if stale := sorted(t for t in d.RETIRED if t in collected):
        pending.append(f"RETIRED IDs still collect: {stale}")
    pending += ri.detect(set(tests), collected)
    print("pending", len(pending))
    for item in pending:
        print("  -", item)
    print("diagnostic: unlinked collected nodes in changed linked files")
    for func, count in unlinked_by_function(set(tests), collected).items():
        print(f"  {count:4} {func}")
    if mode == "--collect":
        print("collection and detection only; wrote nothing")
        return
    if pending and mode != "--dry":
        refuse(f"{len(pending)} items pending; nothing run or written")
    if mode == "--candidate":
        evidence: dict[str, Any] = {}  # none supplied, none simulated
    elif mode == "--dry":
        evidence = dict.fromkeys(tests, inv.Evidence.PASSED)
    else:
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
        errors = ri.beyond_absent(checked, errors)
        print("unevidenced: every linked proof absent, as given; not a pass")
    for line in errors:
        print("ERROR", line)
    if errors or report.invalidated:
        refuse(f"inv.check is not ok (invalidated: {report.invalidated})")
    # BASE's reviewed fields on C27's generated ones: only its stale proof
    # bindings (header and moved digests) can fail it.
    control = inv.merge(membership, base)
    stale_report = inv.check(
        control, membership, approvals, evidence=evidence, baseline=baseline
    )
    stale_errors = stale_report.errors
    if mode == "--candidate":  # it must fail for more than the evidence
        stale_errors = ri.beyond_absent(control, stale_errors)
    stale_ok = not stale_errors and not stale_report.invalidated
    print("stale control: BASE's proofs fail on C27's membership:", not stale_ok)
    print("  errors", len(stale_errors), "invalidated", len(stale_report.invalidated))
    for line in stale_errors[:5]:
        print("  e.g.", line)
    if stale_ok:
        refuse(f"the {d.BASE} inventory passed against the new header")
    # check() binds proofs of proven rows only; the moved rows stay open, so
    # their staleness is shown directly: BASE's proof pins the old digest.
    if bad := moved_unrebound(base, checked):
        refuse(f"moved rows not stale at BASE or not rebound: {bad}")
    print(
        "  moved rows: BASE pins the old digest, this the new:",
        len(d.GENERATED_MOVED),
    )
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
            "rows: LOCAL UNVERIFIED CANDIDATE, no linked test run; pending the "
            f"full CI linked proof and accepted-base check ({CANDIDATE.name})",
        )
        return
    CANDIDATE.unlink(missing_ok=True)  # verified here: no longer a candidate
    print("wrote", path, len(checked["rows"]), "rows (linked proofs passed)")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args not in ([], ["--dry"], ["--collect"], ["--candidate"]):
        raise SystemExit("usage: refresh.py [--dry | --collect | --candidate]")
    main(args[0] if args else None)
