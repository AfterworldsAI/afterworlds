"""M2 inventory reconciliation for CRD Issue 15d (#231). Read-only and offline.

Reconciles the checked-in SRD inventory with the accepted oracle it names, then
triages every row for M2 planning with the ordered rules in ``triage.json``.
It reads files only; it never imports ``afterworlds``, runs tests, or writes
outside ``out/`` (the CSV) and ``expected.json`` (``pin``).

    python -B m2_inventory.py summary         # reconciliation + M2 partition
    python -B m2_inventory.py csv             # out/m2-planning.csv, one row per id
    python -B m2_inventory.py check           # errors and drift from expected.json -> exit 1
    python -B m2_inventory.py pin             # re-pin expected.json after review
    python -B m2_inventory.py diff --ref REF  # tag/disposition changes vs a git revision
    python -B m2_inventory.py selftest        # negative controls

Labels are planning aids. A proof column means "linked, binding and digest
match the inventory header, not run here"; nothing here credits a row.
"""

from __future__ import annotations

import argparse
import ast
import copy
import csv
import hashlib
import io
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
INVENTORY = "docs/architecture/issue-15d-srd-inventory/inventory.json"
ORACLES = "src/afterworlds/ingestion/mechanical/oracles"
SRD = "docs/sources/community/dnd-5e-srd-markdown"
ADVANCEMENT = "src/afterworlds/pipeline/rpg/advancement.py"
CODE_DIRS = ("src/afterworlds/pipeline", "src/afterworlds/services", "src/afterworlds/models")
PROOF_BINDING = ("package_uuid", "release_version", "projection_uuid", "adapter_version", "manifest_version")
SCOPES = ("M1", "M2", "M3", "M4", "split")
LEVEL_HEADING = re.compile(r"^#{2,6} Level (\d+):")
# Integers after "level"/"levels" in prose, skipping dice and parentheticals.
LEVEL_PHRASE = re.compile(r"\blevels?\s+(\d+(?:\s*\([^)]*\))?(?:\s*(?:,|and|or|,\s*and)\s*\d+(?:\s*\([^)]*\))?)*)", re.I)
# "as shown in the Sneak Attack column of the Rogue Features table": scales over levels 1-20.
TABLE_SCALED = re.compile(r"column of the [A-Z][A-Za-z]* Features table")
M2_DELTAS = {"in", "partial", "out:M3", "out:M4"}


# --------------------------------------------------------------------------- loading


def load(root: Path) -> dict:
    """Every input, read once. Kept separate from analysis so controls can mutate copies."""
    inv_raw = (root / INVENTORY).read_bytes()
    inv = json.loads(inv_raw)
    oracle_raw = (root / ORACLES / inv["header"]["oracle_file"]).read_bytes()
    oracle = json.loads(oracle_raw)["representation"]
    ids = {r["semantic_key"] for r in oracle["records"]}
    ids |= {f'{c["record_key"]}/{c["semantic_key"]}' for c in oracle["components"]}
    srd = {p.name: p.read_text(encoding="utf-8").splitlines() for p in (root / SRD).glob("*.md")}
    return {
        "inventory": inv,
        "inventory_sha256": "sha256:" + hashlib.sha256(inv_raw).hexdigest(),
        "oracle_sha256": "sha256:" + hashlib.sha256(oracle_raw).hexdigest(),
        "oracle_ids": ids,
        "oracle_counts": (len(oracle["records"]), len(oracle["components"])),
        "srd": srd,
        "triage": json.loads((HERE / "triage.json").read_text(encoding="utf-8")),
        "expected": json.loads((HERE / "expected.json").read_text(encoding="utf-8"))
        if (HERE / "expected.json").is_file() else None,
        "code": code_literals(root),
        "reviewed_levels": reviewed_levels(root),
    }


def code_literals(root: Path) -> dict[str, set[str]]:
    """String literal -> files, over production code. A mention is not execution;
    keys built by concatenation (``_M + "troll.troll"``) are missed."""
    out: dict[str, set[str]] = defaultdict(set)
    for d in CODE_DIRS:
        for p in sorted((root / d).rglob("*.py")):
            rel = p.relative_to(root).as_posix()
            if p.name == "srd_inventory.py":  # inventory tooling names ids; it is not a runtime path
                continue
            for lit in re.findall(r"""["']([a-z0-9_]+\.[a-z0-9_.]+(?:/[a-z0-9_]+)?)["']""", p.read_text(encoding="utf-8")):
                out[lit].add(rel)
    return out


def reviewed_levels(root: Path) -> dict[str, list[str]]:
    """Record id -> ["class level", ...] from advancement.REVIEWED_LEVELS, parsed statically."""
    tree = ast.parse((root / ADVANCEMENT).read_text(encoding="utf-8"))
    out: dict[str, list[str]] = defaultdict(list)
    for node in ast.walk(tree):
        if isinstance(node, ast.AnnAssign) and getattr(node.target, "id", "") == "REVIEWED_LEVELS":
            for key, value in zip(node.value.keys, node.value.values):
                cls, level = ast.literal_eval(key)
                for s in ast.literal_eval(value.args[0]):
                    if "." in s:
                        out[s].append(f"{cls.split('.')[-1]} {level}")
    if not out:
        raise ValueError("REVIEWED_LEVELS not found in " + ADVANCEMENT)
    return out


# --------------------------------------------------------------------------- analysis


def line_at(srd: dict, loc: str) -> str | None:
    name, _, n = loc.partition(":")
    lines = srd.get(name)
    return lines[int(n) - 1] if lines is not None and 0 < int(n) <= len(lines) else None


def higher_levels(text: str) -> list[int | str]:
    found = set()
    for m in LEVEL_PHRASE.finditer(text):
        found |= {int(n) for n in re.findall(r"(?<![\d(])(\d+)(?![\dd)])", re.sub(r"\([^)]*\)", "", m.group(1)))}
    out: list[int | str] = sorted(n for n in found if 5 < n <= 20)
    return out + (["table"] if TABLE_SCALED.search(text) else [])


def derive_levels(rows: list[dict], srd: dict) -> dict[str, tuple[int | None, str]]:
    """Class level per class/class_feature row from its own ``#### Level N:`` source line,
    else the lowest level among its record's components, else 3 for a subclass intro."""
    own: dict[str, int] = {}
    for r in rows:
        if r["kind"] in ("class", "class_feature") and r.get("component"):
            for loc in r.get("sources") or []:
                m = LEVEL_HEADING.match(line_at(srd, loc) or "")
                if m:
                    own[r["id"]] = min(own.get(r["id"], 99), int(m.group(1)))
    by_record: dict[str, int] = {}
    for ident, lv in own.items():
        rec = ident.split("/")[0]
        by_record[rec] = min(by_record.get(rec, 99), lv)
    out = {}
    for r in rows:
        if r["kind"] not in ("class", "class_feature"):
            continue
        if r["id"] in own:
            out[r["id"]] = (own[r["id"]], "own")
        elif r["record"] in by_record:
            out[r["id"]] = (by_record[r["record"]], "record")
        elif " Subclass: " in r["anchor"]["heading"].split(" > ")[-1]:
            out[r["id"]] = (3, "subclass-intro")
        else:
            out[r["id"]] = (None, "")
    return out


def match(rule: dict, r: dict, level: int | None) -> re.Match | bool | None:
    if "kind" in rule and r["kind"] not in rule["kind"]:
        return None
    if "tag" in rule and r["milestone"] not in rule["tag"]:
        return None
    if "level" in rule and (level is None or not rule["level"][0] <= level <= rule["level"][1]):
        return None
    m = re.fullmatch(rule["record"], r["record"]) if "record" in rule else True
    if not m:
        return None
    if "component" in rule and not (r.get("component") and re.fullmatch(rule["component"], r["component"])):
        return None
    return m


def analyse(data: dict) -> dict:
    inv, srd, triage = data["inventory"], data["srd"], data["triage"]
    header, rows = inv["header"], inv["rows"]
    errors: list[str] = []
    err = errors.append

    # Identity: every oracle id exactly once, nothing else; parents exist.
    counts = Counter(r["id"] for r in rows)
    for ident, n in sorted(counts.items()):
        if n > 1:
            err(f"duplicate identity {ident} ({n} rows)")
    have = set(counts)
    for ident in sorted(data["oracle_ids"] - have):
        err(f"missing identity {ident}: in the oracle, no inventory row")
    for ident in sorted(have - data["oracle_ids"]):
        err(f"unknown identity {ident}: inventory row not in the oracle")
    if header.get("oracle_sha256") != data["oracle_sha256"]:
        err("oracle file digest differs from inventory header oracle_sha256")
    if (header.get("records"), header.get("components")) != data["oracle_counts"]:
        err(f"header counts {header.get('records')}/{header.get('components')} != oracle {data['oracle_counts']}")
    for r in rows:
        if r.get("component") and r["record"] not in have:
            err(f"orphan component {r['id']}: record row {r['record']} missing")
        if r.get("component") and r["id"] != f"{r['record']}/{r['component']}":
            err(f"identity {r['id']} does not equal record/component")
        if line_at(srd, r["anchor"]["source"]) is None:
            err(f"{r['id']}: anchor {r['anchor']['source']} is not a line of the pinned SRD")

    levels = derive_levels(rows, srd)
    rules = triage["rules"]
    hits: Counter = Counter()
    out: dict[str, dict] = {}
    for r in rows:
        level, level_src = levels.get(r["id"], (None, ""))
        for rule in rules:
            m = match(rule, r, level)
            if m is not None:
                break
        else:
            err(f"{r['id']} (tag {r['milestone']}) matches no triage rule")
            continue
        hits[rule["id"]] += 1
        cls = m.groupdict().get("cls", "") if isinstance(m, re.Match) else ""
        scope = r["milestone"] if rule["scope"] == "tag" else rule["scope"]
        # Record rows own no spans; their text columns stay blank.
        texts = [line_at(srd, s) or "" for s in r.get("sources") or []]
        proof = r.get("proof") or {}
        if proof:
            bound = all(proof.get(k) == header.get(k) for k in PROOF_BINDING)
            fresh = proof.get("digest") == r.get("digest")
            if not (bound and fresh):
                err(f"{r['id']}: linked proof {'binding' if not bound else 'digest'} differs from the header/row")
            proof_label = f"{len(proof.get('tests') or [])} linked ({'binding+digest match' if bound and fresh else 'STALE'}; not run)"
        else:
            proof_label = ""
        out[r["id"]] = {
            "id": r["id"], "record": r["record"], "component": r.get("component") or "",
            "kind": r["kind"], "tag": r["milestone"], "disposition": r["disposition"],
            "scope": scope, "area": rule["area"].format(cls=cls), "rule": rule["id"],
            "review_flag": rule.get("flag", ""), "split": rule.get("split", ""),
            "level": "" if level is None else str(level), "level_src": level_src,
            "higher_levels": " ".join(str(n) for n in sorted({n for t in texts for n in higher_levels(t)}, key=lambda n: (isinstance(n, str), str(n).zfill(2)))),
            "heading_only": "yes" if texts and all(t.lstrip().startswith("#") for t in texts) else "",
            "proof": proof_label,
            "code_mentions": " ".join(sorted(data["code"].get(r["id"], set()) | data["code"].get(r["record"], set()) if r.get("component") is None else data["code"].get(r["id"], set()))),
            "reviewed_levels": " ".join(data["reviewed_levels"].get(r["record"], [])) if r.get("component") is None else "",
            "anchor": r["anchor"]["source"], "heading": r["anchor"]["heading"],
            "sources": " ".join(r.get("sources") or []),
            "handling": r.get("handling") or "", "judgment": r.get("judgment") or "",
            "certificate_inputs": " ".join(r.get("certificate_inputs") or []),
            "related": rule.get("related", ""),
        }
        row = out[r["id"]]
        # What exists today, strongest first. Only a guard is a tested claim, and it is not playability.
        row["evidence"] = (
            "guard" if r["disposition"] == "guarded_refusal"
            else "linked-open" if proof
            else "cert-input" if row["certificate_inputs"]
            else "code-mention" if row["code_mentions"]
            else "none"
        )

    # Records whose components disagree: a record cannot close over an open component.
    comps: dict[str, list[dict]] = defaultdict(list)
    for row in out.values():
        if row["component"]:
            comps[row["record"]].append(row)
    record_notes = []
    for rec, cs in comps.items():
        if rec not in out:
            continue
        scopes = sorted({c["scope"] for c in cs})
        tags = sorted({c["tag"] for c in cs} | {out[rec]["tag"]})
        disps = sorted({c["disposition"] for c in cs})
        # Only an M2 share makes a mixed record an M2 planning split.
        if len(scopes) > 1 and {"M2", "split"} & set(scopes):
            out[rec]["scope"] = "split"
        if len(scopes) > 1 or len(tags) > 1 or len(disps) > 1:
            record_notes.append((rec, "/".join(tags), "/".join(scopes), "/".join(disps)))

    for row in out.values():
        row["delta"] = delta(row)

    # Triage data must name real rows and real SRD lines; every rule must still match.
    for rule in rules:
        if not hits[rule["id"]]:
            err(f"triage rule {rule['id']} matches no row (stale rule)")
        if rule["scope"] not in SCOPES + ("tag",):
            err(f"triage rule {rule['id']}: scope {rule['scope']!r}")
    for item in triage["flags"] + triage["splits"]:
        for loc in item["anchors"]:
            if line_at(srd, loc) is None:
                err(f"{item['id']}: anchor {loc} is not a line of the pinned SRD")
    for s in triage["splits"]:
        if not (s.get("m2") and s.get("deferred")):
            err(f"{s['id']}: split must state its m2 share and its deferred share")
        for ident in s["rows"]:
            if ident not in out:
                err(f"{s['id']}: row {ident} not in the inventory")
            elif out[ident]["scope"] != "split":
                err(f"{s['id']}: row {ident} has scope {out[ident]['scope']}, not split")
    flag_ids = {f["id"] for f in triage["flags"]}
    used_f = {row["review_flag"] for row in out.values() if row["review_flag"]}
    for f in sorted(flag_ids - used_f):
        err(f"review flag {f} has no rows (stale)")
    for f in sorted(used_f - flag_ids):
        err(f"review flag {f} is not defined in flags")

    for row in out.values():
        if row["tag"] == "M2" and row["delta"] not in M2_DELTAS:
            err(f"{row['id']}: M2-tagged row has delta {row['delta']!r}, outside {sorted(M2_DELTAS)}")
    # Known answers: reviewed rows whose expected placement guards level derivation and rule order.
    for known in triage.get("known", []):
        row = out.get(known["id"])
        if row is None:
            err(f"known answer {known['id']}: no such row")
            continue
        for key, want in known.items():
            if key != "id" and row[key] != want:
                err(f"known answer {known['id']}: {key} is {row[key]!r}, expected {want!r}")
    return {"rows": out, "errors": errors, "hits": hits, "record_notes": sorted(record_notes), "levels": levels}


def delta(row: dict) -> str:
    tag, scope = row["tag"], row["scope"]
    if tag == "M2":
        return {"M2": "in", "split": "partial"}.get(scope, f"out:{scope}")
    if scope in ("M2", "split"):
        return f"into:{tag}"
    return "related" if row["related"] else ""


def stats(result: dict, data: dict) -> dict:
    rows = result["rows"].values()
    return {
        "inventory_sha256": data["inventory_sha256"],
        "oracle_sha256": data["oracle_sha256"],
        "rows": len(result["rows"]),
        "tag": dict(sorted(Counter(r["tag"] for r in rows).items())),
        "disposition": dict(sorted(Counter(r["disposition"] for r in rows).items())),
        "scope": dict(sorted(Counter(r["scope"] for r in rows).items())),
        "delta": dict(sorted(Counter(r["delta"] for r in rows if r["delta"]).items())),
        "rule_hits": dict(sorted(result["hits"].items())),
    }


def drift(result: dict, data: dict) -> list[str]:
    exp = data["expected"]
    if exp is None:
        return ["expected.json missing: run pin after review"]
    now = stats(result, data)
    return [f"drift {k}: pinned {exp.get(k)!r} now {v!r}" for k, v in now.items() if exp.get(k) != v]


# --------------------------------------------------------------------------- output


COLUMNS = ("id", "record", "component", "kind", "tag", "disposition", "scope", "delta", "area", "rule",
           "split", "review_flag", "level", "level_src", "higher_levels", "heading_only", "evidence", "proof",
           "certificate_inputs", "reviewed_levels", "code_mentions", "handling", "judgment",
           "anchor", "heading", "sources", "related")


def write_csv(result: dict, path: Path) -> None:
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=COLUMNS, lineterminator="\n")
    w.writeheader()
    for ident in sorted(result["rows"]):
        w.writerow({k: result["rows"][ident][k] for k in COLUMNS})
    path.parent.mkdir(exist_ok=True)
    path.write_text(buf.getvalue(), encoding="utf-8", newline="\n")


def summary(result: dict, data: dict) -> str:
    rows = list(result["rows"].values())
    s = stats(result, data)
    inv = data["inventory"]["header"]
    p = []
    add = p.append
    add(f"inventory {s['inventory_sha256'][:19]}  oracle {inv['oracle_file']} {s['oracle_sha256'][:19]}")
    add(f"binding adapter {inv['adapter_version']} manifest {inv['manifest_version']} projection {inv['projection_uuid']}")
    rec, comp = data["oracle_counts"]
    add(f"identities: oracle {rec}+{comp}={rec + comp}, inventory rows {s['rows']}, errors {len(result['errors'])}")
    add(f"tags {s['tag']}  dispositions {s['disposition']}")
    m2 = [r for r in rows if r["tag"] == "M2"]
    part = Counter(r["delta"] for r in m2)
    add(f"\nM2 tag ({len(m2)} rows) partition: " + ", ".join(f"{k} {v}" for k, v in sorted(part.items())))
    into = Counter(r["delta"] for r in rows if r["delta"].startswith("into:"))
    add("into M2 scope from other tags: " + (", ".join(f"{k} {v}" for k, v in sorted(into.items())) or "none"))
    add(f"related (other milestone, M2 depends): {sum(r['delta'] == 'related' for r in rows)}")
    kinds = ("guard", "linked-open", "cert-input", "code-mention", "none")
    add("\nM2 work areas (scope M2 or split): rows | evidence " + " / ".join(kinds) + " | higher-level clause | heading only")
    areas: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        if r["scope"] in ("M2", "split"):
            areas[r["area"]].append(r)
    for area, rs in sorted(areas.items()) + [("TOTAL", [r for rs in areas.values() for r in rs])]:
        ev = Counter(r["evidence"] for r in rs)
        add(f"  {area:22} {len(rs):4} | " + " / ".join(f"{ev[k]:3}" for k in kinds)
            + f" | {sum(bool(r['higher_levels']) for r in rs):3} | {sum(r['heading_only'] == 'yes' for r in rs):3}")
    add("\nM2-tagged rows out of M2 scope, by target and area:")
    for (d, area), n in sorted(Counter((r["delta"], r["area"]) for r in m2 if r["delta"].startswith("out:")).items()):
        add(f"  {d:8} {area:28} {n}")
    add("\nRows brought into M2 scope (tag other than M2):")
    for r in sorted((r for r in rows if r["delta"].startswith("into:")), key=lambda r: r["id"]):
        add(f"  {r['tag']} {r['disposition']:15} {r['id']}")
    add("\nGuarded M2-tagged rows now out of scope (their guards stay; delivery moves):")
    for r in sorted((r for r in m2 if r["disposition"] == "guarded_refusal" and r["delta"].startswith("out:")), key=lambda r: r["id"]):
        add(f"  {r['scope']} L{r['level'] or '?'} {r['id']}")
    add("\nSplits (rows in split scope by rule; listed rows):")
    for x in data["triage"]["splits"]:
        add(f"  {x['id']} ({sum(r['split'] == x['id'] for r in rows)} by rule; {len(x['rows'])} listed) M2: {x['m2']} | deferred: {x['deferred']}")
    add("\nImplementation review flags:")
    for f in data["triage"]["flags"]:
        add(f"  {f['id']} ({sum(r['review_flag'] == f['id'] for r in rows)} rows): {f['note']}")
    add(f"Records whose components differ in tag, scope or disposition: {len(result['record_notes'])} (CSV via csv; listed by `records`)")
    unresolved = [r["id"] for r in rows if r["kind"] == "class_feature" and r["scope"] in ("M2", "split") and not r["level"]]
    add(f"class rows in M2 scope with no derived level: {len(unresolved)}")
    return "\n".join(p)


# --------------------------------------------------------------------------- controls


def selftest(data: dict) -> int:
    """Each mutation of an in-memory copy must be detected. Returns failures."""
    base = analyse(data)
    assert not base["errors"], base["errors"][:5]
    m2_row = next(r for r in data["inventory"]["rows"] if r["milestone"] == "M2" and r.get("component"))
    guarded = next(r for r in data["inventory"]["rows"] if r["disposition"] == "guarded_refusal")
    record = next(r for r in data["inventory"]["rows"] if r.get("component") is None and r.get("components"))

    def rows_edit(fn):
        def apply(d):
            fn(d["inventory"]["rows"])
        return apply

    controls = {
        "drop a row": (rows_edit(lambda rs: rs.remove(next(r for r in rs if r["id"] == m2_row["id"]))), "missing identity"),
        "duplicate a row": (rows_edit(lambda rs: rs.append(copy.deepcopy(m2_row))), "duplicate identity"),
        "unknown id": (rows_edit(lambda rs: rs.append({**copy.deepcopy(m2_row), "id": m2_row["id"] + "_x", "component": m2_row["component"] + "_x"})), "unknown identity"),
        "orphan component": (rows_edit(lambda rs: rs.remove(next(r for r in rs if r["id"] == record["id"]))), "orphan component"),
        "stale proof digest": (rows_edit(lambda rs: next(r for r in rs if r["id"] == guarded["id"])["proof"].update(digest="sha256:0")), "linked proof digest"),
        "anchor off the source": (rows_edit(lambda rs: next(r for r in rs if r["id"] == m2_row["id"])["anchor"].update(source="classes.md:999999")), "not a line of the pinned SRD"),
        "retag M2 -> M3": (rows_edit(lambda rs: next(r for r in rs if r["id"] == m2_row["id"]).update(milestone="M3")), "drift"),
        "rule removed": (lambda d: d["triage"]["rules"].remove(next(x for x in d["triage"]["rules"] if x["id"] == "actions")), "matches no triage rule"),
        "stale rule": (lambda d: d["triage"]["rules"].insert(0, {"id": "ghost", "record": "nothing\\.here", "scope": "M2", "area": "x", "why": ""}), "stale rule"),
        "split names a missing row": (lambda d: d["triage"]["splits"][0]["rows"].append("classes.nobody/x"), "not in the inventory"),
        "rule narrowed (Smite falls to martial)": (lambda d: next(x for x in d["triage"]["rules"] if x["id"] == "pr-casting-feature").update(record=next(x for x in d["triage"]["rules"] if x["id"] == "pr-casting-feature")["record"].replace("paladins_smite|", "")), "known answer"),
        "level read from the wrong heading": (rows_edit(lambda rs: next(r for r in rs if r["id"] == "classes.rogue.evasion/evasion").update(sources=["classes.md:6964"])), "known answer"),
        "M2 row sent to M1": (lambda d: next(x for x in d["triage"]["rules"] if x["id"] == "definitions").update(scope="M1"), "outside"),
        "oracle digest": (lambda d: d.update(oracle_sha256="sha256:0"), "oracle file digest"),
        "rule sent back to a queue": (lambda d: next(x for x in d["triage"]["rules"] if x["id"] == "gear-goods").update(scope="queue"), "scope 'queue'"),
        "split without a deferred share": (lambda d: d["triage"]["splits"][0].pop("deferred"), "deferred share"),
        "unused review flag": (lambda d: d["triage"]["flags"].append({"id": "IR-ghost", "note": "", "anchors": []}), "has no rows"),
    }
    failures = 0
    for name, (mutate, expect) in controls.items():
        d = {**data, "inventory": copy.deepcopy(data["inventory"]), "triage": copy.deepcopy(data["triage"])}
        mutate(d)
        res = analyse(d)
        found = res["errors"] + (drift(res, d) if data["expected"] else [])
        ok = any(expect in e for e in found)
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name}: {next((e for e in found if expect in e), 'not detected')[:110]}")
    # Unit checks on the two text parsers.
    cases = [("This damage increases by 1d10 when you reach character levels 5 (2d10), 11 (3d10), and 17 (4d10).", [11, 17]),
             ("You gain this feature again at Paladin levels 8, 12, and 16.", [8, 12, 16]),
             ("For 10 minutes or until you reach level 3.", []),
             ("You gain an additional use when you reach Paladin level 11.", [11]),
             ("The extra damage increases as you gain Rogue levels, as shown in the Sneak Attack column of the Rogue Features table.", ["table"])]
    for text, want in cases:
        got = higher_levels(text)
        failures += got != want
        print(f"{'ok  ' if got == want else 'FAIL'} higher_levels {want}: {got}")
    print(f"{failures} control failure(s)")
    return failures


# --------------------------------------------------------------------------- cli


def git_inventory(root: Path, ref: str) -> dict:
    shown = subprocess.run(["git", "show", f"{ref}:{INVENTORY}"], cwd=root, capture_output=True, text=True, encoding="utf-8")
    if shown.returncode:
        raise SystemExit(f"cannot read {INVENTORY} at {ref}: {shown.stderr.strip()}")
    return json.loads(shown.stdout)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("command", choices=("summary", "csv", "check", "pin", "diff", "records", "selftest"))
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--out", type=Path, default=HERE / "out" / "m2-planning.csv")
    ap.add_argument("--ref", help="git revision for diff")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    data = load(a.root)
    if a.command == "selftest":
        return 1 if selftest(data) else 0
    if a.command == "diff":
        old = {r["id"]: r for r in git_inventory(a.root, a.ref)["rows"]}
        new = {r["id"]: r for r in data["inventory"]["rows"]}
        for ident in sorted(old.keys() | new.keys()):
            o, n = old.get(ident), new.get(ident)
            if o is None or n is None:
                print(f"{'added  ' if o is None else 'removed'} {ident}")
            elif (o["milestone"], o["disposition"]) != (n["milestone"], n["disposition"]):
                print(f"changed {ident}: {o['milestone']}/{o['disposition']} -> {n['milestone']}/{n['disposition']}")
        return 0
    result = analyse(data)
    if a.command == "pin":
        if result["errors"]:
            print("\n".join(result["errors"][:20]))
            return 1
        (HERE / "expected.json").write_text(json.dumps(stats(result, data), indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        print("pinned expected.json")
        return 0
    if a.command == "csv":
        write_csv(result, a.out)
        print(f"wrote {len(result['rows'])} rows to {a.out.name}")
    elif a.command == "records":
        for rec, tags, scopes, disps in result["record_notes"]:
            print(f"{rec}\ttags {tags}\tscopes {scopes}\tdispositions {disps}")
    else:
        print(summary(result, data))
    problems = result["errors"] + drift(result, data)
    if problems:
        print(f"\n{len(problems)} problem(s):", *problems[:40], sep="\n  ")
    return 1 if problems and a.command in ("check", "summary") else 0


if __name__ == "__main__":
    sys.exit(main())
