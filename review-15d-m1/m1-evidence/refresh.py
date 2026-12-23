"""Integrated M1 playability-evidence refresh of the inventory (CRD Issue 15d,
#231): the m1-profiles and m1-proofs plans and this batch's reviewed data
(``evidence.py``), in memory, from ``BASE``. Nothing closes and no
disposition moves.

    venv/Scripts/python.exe review-15d-m1/m1-evidence/refresh.py [--dry | --collect]

Input is always the inventory and AC1 catalogue at ``BASE`` (``git show``);
the working inventory must equal it. In order, on a copy:

1. Header: the generated header may differ from ``BASE``'s only by
   ``HEADER_CHANGE`` (the cert move) and no generated row field may move.
   Every proof is rebound to the header.
2. ``m1-profiles/refresh.py`` and ``m1-proofs/refresh.py`` plans, loaded by
   path and unchanged, each on the result so far (their own refusals hold).
3. AC1: each key the styles chain links (``m1-styles-inventory``) whose
   catalogue row moved has its sentence replaced (exactly once) and its IDs
   swapped; ``AC1_LINK`` keys join several rows; every new or moved unlinked
   key is linked or stated in ``AC1_UNLINKED``.
4. ``RESTATE`` (each old sentence exactly once), ``APPENDS``, ``ADDED`` on
   proved rows (none may lose a test); ``LINK`` on open rows holding no proof
   and no note.

Every linked ID must collect. Detection, reported by every mode and blocking
the write: a linked file modified against ``BASE`` or untracked whose content
hash is not reviewed (``REVIEWED``); a collected node in an untracked test
file, or of a test function new against ``BASE`` in a modified linked file
(new parametrizations of old functions show only as a hash change), that no
row links and ``UNLINKED_NODES`` does not explain; a peer TAG naming another
adapter than the header.

No flag: every linked ID runs once (``srd_inventory.run_evidence``) and any
outcome but passed refuses; then ``srd_inventory.check`` against ``BASE``;
``BASE`` must fail against the new header (stale control); the write, only if
nothing is pending and the file did not change meanwhile. ``--dry`` does all
of it with every linked ID assumed passed and writes nothing. ``--collect``
stops after collection. Neither is evidence.
"""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
M1 = HERE.parent


def _load(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader  # noqa: S101 - a fixed, committed path
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sr = _load("m1_styles_tool", M1 / "m1-styles-inventory" / "refresh.py")
pr = _load("m1_profiles_tool", M1 / "m1-profiles" / "refresh.py")
pf = _load("m1_proofs_tool", M1 / "m1-proofs" / "refresh.py")
d = _load("m1_evidence_data", HERE / "evidence.py")
m, inv = sr.m, sr.inv
REPO = sr.REPO
AC1_JSON = m.AC1_JSON
GUARDED = "guarded_refusal"


def refuse(why: str) -> None:
    raise SystemExit(f"refused: {why}")


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=REPO,
        capture_output=True,
        check=True,
        text=True,
        encoding="utf-8",
    ).stdout


def _show(path: str) -> str:
    return _git("show", f"{d.BASE}:{path}")


def rebind(base: Mapping[str, Any], membership: Any) -> dict[str, Any]:
    """Step 1: the generated header, pinned; every proof bound to it."""
    gen = membership.header
    moved = {
        k: (base["header"].get(k), v)
        for k, v in gen.items()
        if base["header"].get(k) != v
    }
    if moved != d.HEADER_CHANGE:
        refuse(f"the header moved {moved}, expected {d.HEADER_CHANGE}")
    result = copy.deepcopy(dict(base))
    header = result["header"] = {**gen, "retired": base["header"]["retired"]}
    rows = {row["id"]: row for row in result["rows"]}
    if rows.keys() != membership.rows.keys():
        refuse("the generated identities differ from BASE's")
    for ident, g in membership.rows.items():
        if fields := sorted(k for k, v in g.items() if rows[ident].get(k) != v):
            refuse(f"{ident}: generated fields {fields} moved; nothing is pinned")
    for ident, row in rows.items():
        if proof := row.get("proof"):
            if proof.get("digest") != row["digest"]:
                refuse(f"{ident}: its proof is bound to another digest")
            for k in inv._PROOF_BINDING:  # noqa: SLF001
                if k in d.HEADER_CHANGE:
                    proof[k] = header[k]
                elif proof.get(k) != header[k]:
                    refuse(f"{ident}: proof {k} is not the header's")
    return result


def _ac1(
    result: Mapping[str, Any],
    old: Mapping[str, Any],
    cat: Mapping[str, Any],
) -> set[str]:
    """Step 3; returns the rows touched."""
    rows = {row["id"]: row for row in result["rows"]}
    label = m.release_label(result["header"])
    links = sr.links()
    touched = set()
    if gone := sorted(set(links) - cat.keys()):
        refuse(f"linked AC1 keys gone from the catalogue: {gone}")
    for key, ident in links.items():
        if old.get(key) == cat[key]:
            continue
        row = rows[ident]
        was, now = m.ac1_sentence(key, old[key], label), m.ac1_sentence(
            key, cat[key], label
        )
        if row["note"].count(was) != 1:
            refuse(f"{ident}: AC1 {key}'s {d.BASE} sentence is not held once")
        row["note"] = row["note"].replace(was, now)
        before, after = sr.ac1_ids(old, key), sr.ac1_ids(cat, key)
        tests = set(row["proof"]["tests"])
        if not before <= tests:
            refuse(f"{ident}: does not hold AC1 {key}'s {d.BASE} IDs")
        row["proof"]["tests"] = sorted((tests - before) | after)
        touched.add(ident)
    moved = {k for k in cat.keys() & old.keys() if cat[k] != old[k]}
    loose = (cat.keys() - old.keys()) | moved
    loose -= set(links)
    if both := sorted(set(d.AC1_LINK) & set(d.AC1_UNLINKED)):
        refuse(f"AC1 keys both linked and unlinked: {both}")
    if bad := sorted(set(d.AC1_LINK) & set(links)):
        refuse(f"AC1 keys the chain already links: {bad}")
    if missing := sorted(loose - set(d.AC1_LINK) - set(d.AC1_UNLINKED)):
        refuse(f"new or moved AC1 keys with no disposition: {missing}")
    if stale := sorted((set(d.AC1_LINK) | set(d.AC1_UNLINKED)) - cat.keys()):
        refuse(f"AC1 keys that do not exist: {stale}")
    return touched


def _ac1_sentence(key: str, row: Mapping[str, Any], label: str) -> str:
    """The chain's sentence, or, where no applicable case executes or
    refuses (an omission), what the catalogue records of it."""
    applicable = {
        c["expect"] for c in row.get("cases", []) if c["role"] == "applicable"
    }
    if applicable & {"executed", "refused_naming", "refused_other"}:
        return str(m.ac1_sentence(key, row, label))
    probed = "its applicable case is silent" if applicable else "not probed"
    return (
        f"AC1 {key} ({row['source']}) on {label}: an open omission ({probed}). "
        f"AC1 finding: {str(row.get('finding') or '').strip()}"
    )


def _link_ac1(result: Mapping[str, Any], cat: Mapping[str, Any]) -> set[str]:
    rows = {row["id"]: row for row in result["rows"]}
    label = m.release_label(result["header"])
    for key, idents in d.AC1_LINK.items():
        ids = set(sr.ac1_ids(cat, key))
        if not cat[key].get("cases"):  # no probe, so no outcome node
            ids.discard(
                "tests/pipeline/rpg/test_ac1_contributor_comparison.py::"
                f"test_the_code_matches_the_reviewed_outcome[{key}]"
            )
        for ident in idents:
            row = rows[ident]
            sentence = _ac1_sentence(key, cat[key], label)
            if sentence in row["note"]:
                refuse(f"{ident} already holds AC1 {key}'s sentence")
            row["note"] = f"{row['note']} {sentence}"
            row["proof"]["tests"] = sorted({*row["proof"]["tests"], *ids})
    return {i for idents in d.AC1_LINK.values() for i in idents}


def _own(result: Mapping[str, Any]) -> set[str]:
    """Step 4; returns the rows touched."""
    header = result["header"]
    rows = {row["id"]: row for row in result["rows"]}
    want = d.HEADER_CHANGE["adapter_version"][1]
    if header["adapter_version"] != want:
        refuse(f"evidence.py's sentences name {want}")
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
    for ident in d.REACTION_AFFECTED:
        if not rows[ident].get("proof") or d.REACTION_OPEN in rows[ident]["note"]:
            refuse(f"{ident}: no claim to qualify, or qualified already")
        rows[ident]["note"] = f"{rows[ident]['note']} {d.REACTION_OPEN}"
    for ident, tests in d.ADDED.items():
        proof = rows[ident].get("proof")
        if not proof:
            refuse(f"{ident}: ADDED names a row holding no proof")
        if new := set(tests) - set(proof["tests"]):
            proof["tests"] = sorted({*proof["tests"], *new})
        else:
            refuse(f"{ident}: ADDED adds nothing")
    for ident, (text, tests) in d.LINK.items():
        row = rows[ident]
        if row["disposition"] != "open" or "proof" in row or "note" in row:
            refuse(f"{ident} is not an open row without proof and note")
        proof = {k: header[k] for k in inv._PROOF_BINDING}  # noqa: SLF001
        row["proof"] = proof | {
            "override_set_uuid": header["override_set_uuid"],
            "digest": row["digest"],
            "tests": sorted(set(tests)),
        }
        row["note"] = text
    return (
        set(d.RESTATE)
        | set(d.APPENDS)
        | set(d.ADDED)
        | set(d.LINK)
        | set(d.REACTION_AFFECTED)
    )


def _test_files(tests: Iterable[str]) -> set[str]:
    return {t.partition("::")[0] for t in tests}


def collect(files: Iterable[str]) -> set[str]:
    """pytest's own collection, in batches (the Windows command line)."""
    ordered, nodes = sorted(files), set()
    for i in range(0, len(ordered), 60):
        nodes |= pf.collect(ordered[i : i + 60])
    return nodes


def _untracked_tests() -> list[str]:
    out = _git("ls-files", "--others", "--exclude-standard", "--", "tests")
    return sorted(
        f for f in out.split() if Path(f).name.startswith("test_") and f.endswith(".py")
    )


def _new_functions(path: str) -> set[str]:
    pattern = re.compile(r"^\s*(?:async\s+)?def (test_\w+)", re.M)
    try:
        was = set(pattern.findall(_show(path)))
    except subprocess.CalledProcessError:
        was = set()
    return set(pattern.findall((REPO / path).read_text("utf-8"))) - was


def detect(linked: set[str], collected: set[str]) -> list[str]:
    """Pending items: unreviewed changed linked files and unexplained nodes.
    shortcut: only new test functions are audited in modified files; a new
    parametrization of an existing function shows only as a hash change."""
    pending = []
    modified = set(_git("diff", "--name-only", d.BASE).split())
    untracked = _untracked_tests()
    files = _test_files(linked)
    changed = files & (modified | set(untracked))
    for f in sorted(changed):
        review = d.REVIEWED.get(f)
        digest = hashlib.sha256((REPO / f).read_bytes()).hexdigest()
        if not review or review[0] != digest:
            pending.append(f"linked file changed, not reviewed at this content: {f}")
    catalogue = hashlib.sha256((REPO / AC1_JSON).read_bytes()).hexdigest()
    if catalogue != d.AC1_CATALOGUE_SHA:
        pending.append(f"the AC1 catalogue is not the reviewed one: {catalogue}")
    if stale := sorted(set(d.REVIEWED) - changed):
        pending.append(f"REVIEWED names files not changed and linked: {stale}")
    audited = {f: None for f in untracked if f not in d.UNLINKED_FILES}
    for f in sorted(files & modified):
        if f.endswith(".py"):
            audited[f] = _new_functions(f)
    if bad := sorted(set(d.UNLINKED_FILES) - set(untracked)):
        pending.append(f"UNLINKED_FILES names no untracked file: {bad}")
    if linked_unl := sorted(f for f in d.UNLINKED_FILES if f in files):
        pending.append(f"UNLINKED_FILES are linked: {linked_unl}")
    for node in sorted(collected):
        path, _, name = node.partition("::")
        if path not in audited or node in linked or node in d.UNLINKED_NODES:
            continue
        funcs = audited[path]
        if funcs is None or name.split("[")[0] in funcs:
            pending.append(f"collected, not linked or explained: {node}")
    for node in sorted(d.UNLINKED_NODES):
        if node not in collected or node in linked:
            pending.append(f"UNLINKED_NODES entry stale: {node}")
    return pending


def _peer_tags(header: Mapping[str, Any]) -> list[str]:
    want = f"adapter {header['adapter_version']}"
    return [
        f"{name}'s TAG names another adapter: {tag!r}"
        for name, tag in (("m1-profiles", pr.TAG), ("m1-proofs", pf.TAG))
        if "adapter " in tag and want not in tag
    ]


def build(
    base: Mapping[str, Any],
    membership: Any,
    old: Mapping[str, Any],
    cat: Mapping[str, Any],
    collected: set[str],
) -> tuple[dict[str, Any], dict[str, int]]:
    result = rebind(base, membership)
    profiles = pr.plan(result, collected)
    result = pr.apply(result, profiles)
    proofs = pf.plan(result, collected) | pf.plan_heroic_inspiration(result, collected)
    result = pf.apply(result, proofs)
    ac1 = _ac1(result, old, cat)
    own = _own(result)
    ac1 |= _link_ac1(result, cat)
    before = {r["id"]: r["disposition"] for r in base["rows"]}
    if moved := sorted(
        r["id"] for r in result["rows"] if before[r["id"]] != r["disposition"]
    ):
        refuse(f"dispositions moved: {moved}")
    return result, {
        "m1-profiles": len(profiles),
        "m1-proofs": len(proofs),
        "AC1": len(ac1),
        "m1-evidence": len(own),
    }


def _wanted_files(base: Mapping[str, Any]) -> set[str]:
    own = {t for ts in d.ADDED.values() for t in ts}
    own |= {t for _, ts in d.LINK.values() for t in ts}
    return (
        _test_files(inv.proof_tests(base))
        | set(pr.FILES)
        | set(pf.files())
        | _test_files(own)
        | {f for f in _untracked_tests() if f not in d.UNLINKED_FILES}
        | {"tests/pipeline/rpg/test_ac1_contributor_comparison.py"}
    )


def main(mode: str | None) -> None:
    if not Path(m.afterworlds.__file__).resolve().is_relative_to(m.SRC):
        refuse(f"afterworlds is imported from {m.afterworlds.__file__}")
    path = inv.INVENTORY_PATH
    read = path.read_bytes()
    text_base = _show(path.relative_to(REPO).as_posix())
    if read.decode("utf-8") != text_base:
        refuse(f"{path} differs from {d.BASE}; this refresh starts from {d.BASE}")
    base = json.loads(text_base)
    old = json.loads(_show(AC1_JSON))["rows"]
    cat = json.loads((REPO / AC1_JSON).read_text("utf-8"))["rows"]
    membership = inv.generate_membership()
    collected = collect(_wanted_files(base))
    result, counts = build(base, membership, old, cat, collected)
    text = inv.serialize_inventory(result)
    checked = json.loads(text)
    tests = inv.proof_tests(checked)
    print(
        "header",
        checked["header"]["adapter_version"],
        checked["header"]["manifest_version"],
    )
    print("rows planned", counts)
    print("linked", len(tests), "| collected", len(collected))
    if missing := sorted(set(tests) - collected):
        refuse(f"{len(missing)} linked IDs do not collect: {missing[:20]}")
    pending = _peer_tags(checked["header"]) + detect(set(tests), collected)
    print("pending", len(pending))
    for item in pending:
        print("  -", item)
    if mode == "--collect":
        print("all", len(tests), "linked IDs collect; wrote nothing")
        return
    if mode == "--dry":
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
    for line in report.errors:
        print("ERROR", line)
    if not report.ok or report.invalidated:
        refuse(f"inv.check is not ok (invalidated: {report.invalidated})")
    stale = inv.check(base, membership, approvals, evidence=evidence, baseline=baseline)
    print("stale control: BASE fails against the new header:", not stale.ok)
    if stale.ok:
        refuse(f"the {d.BASE} inventory passed against the new header")
    disp = Counter(row["disposition"] for row in checked["rows"])
    print("dispositions", dict(sorted(disp.items())), "rows", len(checked["rows"]))
    if mode == "--dry":
        print("structure only (every linked ID assumed passed); wrote nothing")
        return
    if path.read_bytes() != read:
        refuse(f"{path} changed during the run")
    path.write_text(text, encoding="utf-8", newline="\n")
    print("wrote", path, len(checked["rows"]), "rows")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args not in ([], ["--dry"], ["--collect"]):
        raise SystemExit("usage: refresh.py [--dry | --collect]")
    main(args[0] if args else None)
