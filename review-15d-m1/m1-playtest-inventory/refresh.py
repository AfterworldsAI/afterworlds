"""Refresh the C24 inventory for M1 playtest readiness (CRD Issue 15d, #231):
the adapter and manifest moved, one exclusion changed, three priority rows
are guarded, and the new witnesses are linked.

    venv/Scripts/python.exe review-15d-m1/m1-playtest-inventory/refresh.py \
        [--dry | --collect]

Input is always the inventory at ``BASE`` (``git show``), so a rerun after
peers change tests reproduces the same text. Rules:

1. ``BASE`` holds ``BASE_COUNTS``. The regenerated header differs from it in
   ``VERSION_CHANGE`` and the one ``EXCLUSION_CHANGE`` only; no generated row
   field moves. Every proof is rebound to the new versions (the other
   binding keys must already equal the header's).
2. Every AC1 catalogue key is linked or carries an unlinked reason; an
   "omission" reason needs a silent applicable case.
3. Each linked AC1 sentence at ``BASE`` occurs once in its row's note and is
   replaced by the working catalogue's; ``AC1_NEW`` sentences are appended.
4. Only reviewed changes otherwise: ``NOTE_EDITS`` (each found once),
   ``APPENDS``, ``ADDED``/``DROPPED`` IDs, ``TRANSITIONS`` (from ``open``,
   with a recorded reason; the row's AC1 keys must be credit-shaped). The
   changed dispositions equal ``TRANSITIONS`` exactly and the id set is kept.
5. Every row links its AC1 IDs (new controls included): a proved row whose
   linked key gains a control (``AC1_CONTROLS_NEW``) gets the derived ID and
   may change for it alone; a control of an unlinked key
   (``AC1_CONTROLS_UNLINKED``) must stay unlinked. The negatives policy of
   the earlier refreshes; nothing ``UNLINKED`` is linked.
6. Evidence (not ``--dry``): **every** linked ID runs once. Nothing is
   carried: the runtime of saves, defense, damage, bystanders, service and
   prose_holds changed since ``BASE`` (``../m1-playtest-combat/``).
7. ``inv.check`` against ``BASE``; the ``BASE`` inventory must fail against
   the new header (stale control); the write, only if the file did not
   change meanwhile.

``--dry`` runs steps 1-5 and 7 with every linked ID assumed passed and
writes nothing: structure only, never evidence. ``--collect`` reports linked
IDs that ``pytest --collect-only`` does not report, and writes nothing.
"""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
PROTECTIONS = HERE.parents[0] / "m1-protections" / "inventory"
C24 = HERE.parents[0] / "m1-combat-contributors" / "inventory"
sys.path[:0] = [str(HERE), str(PROTECTIONS), str(C24)]

import c24_refresh as r24  # noqa: E402
import migrate as m  # noqa: E402
import playtest_refresh as p  # noqa: E402
import protections_refresh as r25  # noqa: E402

d, inv = m.d, m.inv
refuse = m.refuse
REPO = HERE.parents[1]
GUARDED = "guarded_refusal"


def _git_show(path: str) -> str:
    return subprocess.run(
        ["git", "show", f"{p.BASE}:{path}"],
        cwd=REPO,
        capture_output=True,
        check=True,
        text=True,
        encoding="utf-8",
    ).stdout


def links() -> dict[str, str]:
    """Every linked AC1 key and its row."""
    return {
        **d.carried_keys(),
        **d.AC1_ADDED,
        **d.AC1_CREDIT,
        **d.AC1_PARTIAL,
        **p.AC1_NEW,
    }


def ac1_ids(catalogue: Mapping[str, Mapping[str, Any]], *keys: str) -> set[str]:
    ids = set(d.ac1(catalogue, *keys))
    return ids | {
        d.A1 + c for c, named in p.AC1_CONTROLS_NEW.items() if set(named) & set(keys)
    }


def _applicable(row: Mapping[str, Any]) -> set[str]:
    return {c["expect"] for c in row.get("cases", []) if c["role"] == "applicable"}


def _ac1_groups(catalogue: Mapping[str, Mapping[str, Any]]) -> None:
    linked = links()
    unlinked = {**d.AC1_OPEN, **p.AC1_OPEN_CHANGED}
    if both := sorted(linked.keys() & unlinked.keys()):
        refuse(f"AC1 keys both linked and unlinked: {both}")
    if missing := sorted(catalogue.keys() - linked.keys() - unlinked.keys()):
        refuse(f"AC1 keys with no disposition (link or state why not): {missing}")
    if stale := sorted((linked.keys() | unlinked.keys()) - catalogue.keys()):
        refuse(f"AC1 keys that no longer exist: {stale}")
    for key, target in linked.items():
        app = _applicable(catalogue[key])
        if not app or "silent" in app:
            refuse(f"AC1 {key} ({target}) has an omission or no applicable case")
    for key, why in unlinked.items():
        if why.startswith("an omission") and "silent" not in _applicable(
            catalogue[key]
        ):
            refuse(f"AC1 {key} is called an omission but no applicable case is silent")


def refresh(
    base: Mapping[str, Any],
    membership: Any,
    old_catalogue: Mapping[str, Mapping[str, Any]],
    catalogue: Mapping[str, Mapping[str, Any]],
) -> tuple[dict[str, Any], set[str]]:
    """Steps 1-5 on a copy of *base*; the result and the rows changed."""
    rows_in = base["rows"]
    counts = (
        len(rows_in),
        len(inv.proof_tests(base)),
        sum(r["disposition"] == GUARDED for r in rows_in),
    )
    if counts != p.BASE_COUNTS:
        refuse(f"{p.BASE} holds {counts}, expected {p.BASE_COUNTS}")
    gen_header = membership.header
    old_ex, new_ex = p.EXCLUSION_CHANGE
    want_ex = [new_ex if e == old_ex else e for e in base["header"]["exclusions"]]
    if (
        base["header"]["exclusions"].count(old_ex) != 1
        or gen_header["exclusions"] != want_ex
    ):
        refuse("the exclusions moved other than by EXCLUSION_CHANGE")
    moved = {
        k: (base["header"].get(k), v)
        for k, v in gen_header.items()
        if base["header"].get(k) != v and k != "exclusions"
    }
    if moved != p.VERSION_CHANGE:
        refuse(f"the header moved {moved}, expected {p.VERSION_CHANGE}")
    result = copy.deepcopy(dict(base))
    result["header"] = {**gen_header, "retired": base["header"]["retired"]}
    rows = {row["id"]: row for row in result["rows"]}
    if rows.keys() != membership.rows.keys():
        refuse("the generated identities differ from BASE's")
    for ident, gen in membership.rows.items():
        if stale := [k for k, v in gen.items() if rows[ident].get(k) != v]:
            refuse(f"{ident}: generated fields moved {stale}; review them first")

    for row in rows.values():
        if proof := row.get("proof"):
            for k in inv._PROOF_BINDING:
                if k in p.VERSION_CHANGE:
                    proof[k] = gen_header[k]
                elif proof.get(k) != gen_header[k]:
                    refuse(f"{row['id']}: proof {k} is not the header's")

    _ac1_groups(catalogue)
    release = m.release_label(result["header"])
    if release != m.release_label(base["header"]):
        refuse("the release label moved: this refresh is not a recording")
    changed_ac1: set[str] = set()
    for key, ident in links().items():
        if key in p.AC1_NEW:
            continue
        was = m.ac1_sentence(key, old_catalogue[key], release)
        now = m.ac1_sentence(key, catalogue[key], release)
        if rows[ident]["note"].count(was) != 1:
            refuse(f"{ident}'s note does not hold AC1 {key}'s {p.BASE} sentence")
        if was != now:
            rows[ident]["note"] = rows[ident]["note"].replace(was, now)
            changed_ac1.add(ident)
    if again := sorted(p.AC1_NEW.keys() & old_catalogue.keys()):
        refuse(f"AC1_NEW keys already in BASE's catalogue: {again}")

    proved = {i for i, row in rows.items() if row.get("proof")}
    targets = (
        p.NOTE_EDITS.keys()
        | p.APPENDS.keys()
        | p.ADDED.keys()
        | p.TRANSITIONS.keys()
        | set(p.AC1_NEW.values())
    )
    if stray := sorted(targets - proved):
        refuse(f"refresh of rows that carry no proof: {stray}")
    linked_before = {t for i in proved for t in rows[i]["proof"]["tests"]}
    if unknown := sorted(p.DROPPED.keys() - linked_before):
        refuse(f"dropped IDs no row links: {unknown}")
    for ident in sorted(targets):
        row = rows[ident]
        note = str(row["note"])
        for was, now, _ in p.NOTE_EDITS.get(ident, []):
            if note.count(was) != 1:
                refuse(f"{ident}'s note does not hold {was[:60]!r}... exactly once")
            note = note.replace(was, now)
        if ident in p.APPENDS:
            note = f"{note} {p.APPENDS[ident]}"
        for key, target in p.AC1_NEW.items():
            if target == ident:
                note = f"{note} {m.ac1_sentence(key, catalogue[key], release)}"
        row["note"] = note
        if again := sorted(set(p.ADDED.get(ident, [])) & set(row["proof"]["tests"])):
            refuse(f"{ident} already links {again}")
        tests = set(row["proof"]["tests"]) - p.DROPPED.keys()
        row["proof"]["tests"] = sorted(tests | set(p.ADDED.get(ident, [])))
    for ident in proved - targets:
        if dropped := set(rows[ident]["proof"]["tests"]) & p.DROPPED.keys():
            refuse(f"{ident} links dropped IDs it is not refreshed for: {dropped}")

    keys_of: dict[str, list[str]] = {}
    for key, ident in links().items():
        keys_of.setdefault(ident, []).append(key)
    # The AC1 IDs a new key or a new control adds are derived, not listed.
    fresh = p.AC1_NEW.keys() | {k for ks in p.AC1_CONTROLS_NEW.values() for k in ks}
    gained: set[str] = set()
    for ident, keys in keys_of.items():
        if set(keys) & fresh:
            if ident not in proved:
                refuse(f"{ident} gains AC1 IDs but carries no proof")
            gained.add(ident)
            tests = set(rows[ident]["proof"]["tests"]) | ac1_ids(catalogue, *keys)
            rows[ident]["proof"]["tests"] = sorted(tests)
    for ident, keys in keys_of.items():
        note, tests = rows[ident]["note"], set(rows[ident]["proof"]["tests"])
        for key in keys:
            if note.count(m.ac1_sentence(key, catalogue[key], release)) != 1:
                refuse(f"{ident}'s note does not hold AC1 {key}'s sentence once")
        if missing := sorted(ac1_ids(catalogue, *keys) - tests):
            refuse(f"{ident} does not link its AC1 IDs: {missing}")

    for ident, reason in p.TRANSITIONS.items():
        row = rows[ident]
        if row["disposition"] != "open":
            refuse(f"{ident} is not open at {p.BASE}")
        for key in keys_of.get(ident, []):
            if not _applicable(catalogue[key]) & {"executed", "refused_naming"}:
                refuse(f"{ident}: AC1 {key} is refused only through another")
        if "Open" not in row["note"] or "Guarded on" not in row["note"]:
            refuse(f"{ident}'s note must say it is guarded and name what is open")
        row["disposition"] = GUARDED
        row["transition"] = {"from": "open", "to": GUARDED, "reason": reason}
        row["proof"]["override_set_uuid"] = gen_header["override_set_uuid"]
        row["proof"]["digest"] = row["digest"]

    linked = {t for i in proved for t in rows[i]["proof"]["tests"]}
    declared = {
        **d.declared_negatives(),
        **r24.NEGATIVES,
        **r25.NEGATIVES,
        **p.NEGATIVES,
    }
    renamed = {d.RENAMED.get(t, (t, ""))[0] for t in declared}
    gone = d.DROPPED.keys() | r24.DROPPED.keys() | r25.DROPPED.keys() | p.DROPPED.keys()
    negatives = renamed - gone
    traced = m.injected(linked)
    if undeclared := sorted(traced - negatives):
        refuse(f"injected evidence not declared a negative control: {undeclared}")
    if stale := sorted(negatives - (traced & linked)):
        refuse(f"declared negatives not linked or not injected: {stale}")
    mutations = set(d.MUTATION_CONTROLS) - gone
    if bad := sorted(mutations - linked | mutations & (traced | negatives)):
        refuse(f"mutation controls not linked, or traced or declared injected: {bad}")
    negatives |= mutations
    for ident in proved:
        if not set(rows[ident]["proof"]["tests"]) - negatives:
            refuse(f"{ident} is proved by negative controls alone")
    unlinked = {**r24.UNLINKED, **r25.UNLINKED, **p.UNLINKED}
    if bad_links := sorted(
        t
        for t in linked
        for u in unlinked
        if (t == u if "[" in u else t.split("[")[0] == u)
    ):
        refuse(f"IDs reviewed as not linkable are linked: {bad_links}")
    for control, key in p.AC1_CONTROLS_UNLINKED.items():
        if key in links() or d.A1 + control in linked:
            refuse(f"AC1 control {control} of an unlinked key is linked")

    before = {row["id"]: row for row in base["rows"]}
    allowed = targets | changed_ac1 | gained
    changed_dispositions = set()
    for ident, row in rows.items():
        was = copy.deepcopy(before[ident])
        if was.get("proof"):
            for k in p.VERSION_CHANGE:
                was["proof"][k] = gen_header[k]
        if ident not in allowed and row != was:
            refuse(f"{ident} changed but is not a refresh target")
        if row["disposition"] != before[ident]["disposition"]:
            changed_dispositions.add(ident)
    if changed_dispositions != p.TRANSITIONS.keys():
        refuse(f"dispositions changed {sorted(changed_dispositions)}")
    return result, allowed


def main(mode: str | None) -> None:
    if not Path(m.afterworlds.__file__).resolve().is_relative_to(m.SRC):
        refuse(f"afterworlds is imported from {m.afterworlds.__file__}")
    path = inv.INVENTORY_PATH
    read = path.read_bytes()
    rel = path.relative_to(REPO).as_posix()
    base = json.loads(_git_show(rel))
    old_catalogue = json.loads(_git_show(m.AC1_JSON))["rows"]
    catalogue = json.loads((REPO / m.AC1_JSON).read_text("utf-8"))["rows"]
    membership = inv.generate_membership()
    result, touched = refresh(base, membership, old_catalogue, catalogue)
    text = inv.serialize_inventory(result)
    checked = json.loads(text)
    tests = inv.proof_tests(checked)
    print(
        "header",
        checked["header"]["adapter_version"],
        checked["header"]["manifest_version"],
    )
    print("rows touched", len(touched))
    for ident in sorted(touched):
        print("  ", ident)
    print("linked", len(tests), "| run", 0 if mode else len(tests), "| carried 0")
    if mode == "--collect":
        if missing := m.m23._c21_migrate().uncollected(tests):
            refuse(f"{len(missing)} linked IDs do not collect: {missing}")
        print("all", len(tests), "linked IDs collect; wrote nothing")
        return
    if mode == "--dry":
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
    counts = Counter(row["disposition"] for row in checked["rows"])
    print("dispositions", dict(sorted(counts.items())), "rows", len(checked["rows"]))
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
