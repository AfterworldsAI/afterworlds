"""Read-only M2 coverage probe against the checked-out repository.

Joins, for the M2 scope (six classes at levels 1-5, their SRD subclass, and a
fixed list of shared rules), three things the checkout already holds:

* C27 authority: each component's handling, typed fact families and judgment
  code (``src/afterworlds/ingestion/mechanical/oracles/...-c27.json``);
* the committed inventory row (disposition, provisional milestone, linked
  test count) from ``docs/architecture/issue-15d-srd-inventory/inventory.json``;
* runtime naming: every UPPER_CASE module-level constant in ``pipeline/rpg``
  and ``services/dnd5e_state`` whose literal strings name the record
  (parsed with ``ast``; nothing is imported or executed), plus the files that
  mention the record key at all.

Naming is a *lead*, not execution evidence: a key in ``ATTACK_CONTRIBUTORS``
is a refusal, a key in ``REVIEWED_LEVELS`` is an admitted level gain. The
probe credits nothing and writes nothing unless ``--write`` is given.

Usage (any working directory; paths resolve from this file):
    python review-15d-m2/preparation/authority/tools/m2_probe.py          # summary
    python review-15d-m2/preparation/authority/tools/m2_probe.py --check  # vs fixture
    python review-15d-m2/preparation/authority/tools/m2_probe.py --write  # regenerate
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]  # tools/authority/preparation/review/root
ORACLE_DIR = ROOT / "src/afterworlds/ingestion/mechanical/oracles"
C27 = ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c27.json"
INVENTORY = ROOT / "docs/architecture/issue-15d-srd-inventory/inventory.json"
CAPABILITY = ROOT / "src/afterworlds/pipeline/rpg/capability.py"
RUNTIME_DIRS = (
    "src/afterworlds/pipeline",
    "src/afterworlds/services",
    "src/afterworlds/models",
    "src/afterworlds/api",
)
CONSTANT_DIRS = ("src/afterworlds/pipeline/rpg", "src/afterworlds/services/dnd5e_state")
FIXTURE = Path(__file__).resolve().parent.parent / "data" / "m2-coverage.json"
# The one canonical pin of the oracle digest for the preparation lanes;
# binding() compares it with the digest of the oracle file itself.
INVENTORY_EXPECTED = ROOT / "review-15d-m2/preparation/inventory/expected.json"

EXPECTED_BINDING = {
    "oracle_sha256": json.loads(INVENTORY_EXPECTED.read_text(encoding="utf-8"))[
        "oracle_sha256"
    ],
    "representation_schema": "5d-representation-schema-39",
    "package_uuid": "1299484e-c72d-509b-bd8d-d0169ee1f8d2",
    "release_version": "5.2.1-corpus.8781d4e0-a3b",
    "selected_oracles": ["srd-5-2-1-corpus-8781d4e0-a3b-c27.json"],
    "projection_uuid": "25e1654b-2db5-5d8a-b340-f0a060407f29",
    "override_set_uuid": "521a6242-e6bc-5e76-9564-323c4c0deacb",
    "manifest_version": "15b-manifest-24",
    "adapter_version": "15b-d20-33",
}

CLASSES = ("barbarian", "fighter", "monk", "rogue", "paladin", "ranger")
SUBCLASS = {
    "barbarian": "path_of_the_berserker",
    "fighter": "champion",
    "monk": "warrior_of_the_open_hand",
    "rogue": "thief",
    "paladin": "oath_of_devotion",
    "ranger": "hunter",
}
MAX_LEVEL = 5

#: Shared rules M2 names ("rests, healing, resources and everyday actions,
#: including Grapple, Shove, Hide and Help"), origins and the level-1-5 feat
#: surface. Records, not components: every component of each is probed.
SHARED = {
    "actions": [
        "play.actions",
        "glossary.attack",
        "glossary.dash",
        "glossary.disengage",
        "glossary.dodge",
        "glossary.help",
        "glossary.hide",
        "glossary.influence",
        "glossary.ready",
        "glossary.search",
        "glossary.study",
        "glossary.utilize",
        "glossary.unarmed_strike",
        "glossary.improvised_weapons",
        "glossary.bonus_action",
        "glossary.reaction",
        "glossary.opportunity_attacks",
    ],
    "conditions": [
        "glossary.grappling",
        "glossary.grappled",
        "glossary.prone",
        "glossary.invisible",
        "glossary.exhaustion",
    ],
    "rests_healing_resources": [
        "glossary.short_rest",
        "glossary.long_rest",
        "glossary.hit_point_dice",
        "glossary.healing",
        "glossary.temporary_hit_points",
        "glossary.heroic_inspiration",
        "play.damage_and_healing",
    ],
    "progression": [
        "character_creation.level_advancement",
        "character_creation.multiclassing",
        "character_creation.starting_at_higher_levels",
        "play.proficiency.proficiency_bonus",
    ],
}
#: Groups derived from C27 itself (see :func:`derived_groups`), so a record
#: cannot be left out by hand: every background, every species, every feat a
#: level 1-5 character can hold (no minimum level above 5, or a Fighting Style
#: feat), and every adventuring-gear record.
DERIVED = ("backgrounds", "species", "feats_levels_1_5", "adventuring_gear")


def sha256(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


ORACLE_PY = ROOT / "src/afterworlds/ingestion/mechanical/oracle.py"


def selected_oracles(package_uuid: str) -> list[str]:
    """Oracle files the loader would consider for this package: those not
    superseded by digest (oracle.py)."""
    tree = ast.parse(ORACLE_PY.read_text(encoding="utf-8"))
    superseded: set[str] = set()
    for stmt in tree.body:
        if (
            isinstance(stmt, ast.AnnAssign)
            and getattr(stmt.target, "id", "") == "SUPERSEDED_ORACLE_SHA256"
        ):
            superseded = _strings(stmt.value)
    out = []
    for p in sorted(C27.parent.glob("*.json")):
        if hashlib.sha256(p.read_bytes()).hexdigest() in superseded:
            continue
        try:
            pkg = json.loads(p.read_text(encoding="utf-8"))["release_binding"][
                "package_uuid"
            ]
        except (KeyError, TypeError):
            continue
        if pkg == package_uuid:
            out.append(p.name)
    return out


def binding(inv_header: dict, artifact: dict) -> dict:
    cap = CAPABILITY.read_text(encoding="utf-8")
    rb = artifact["release_binding"]
    found = {
        "oracle_sha256": sha256(C27),
        "representation_schema": artifact["representation_schema"]["version"],
        "package_uuid": rb["package_uuid"],
        "release_version": rb["release_version"],
        # Projection and override set are not recomputed (that needs the
        # projector); they come from the inventory header, which CI regenerates.
        "projection_uuid": inv_header["projection_uuid"],
        "override_set_uuid": inv_header["override_set_uuid"],
        "selected_oracles": selected_oracles(rb["package_uuid"]),
        "manifest_version": re.search(
            r'^MANIFEST_VERSION = "([^"]+)"', cap, re.M
        ).group(1),
        "adapter_version": re.search(r'^ADAPTER_VERSION = "([^"]+)"', cap, re.M).group(
            1
        ),
    }
    problems = [
        f"{k}: checkout {found[k]!r} != expected {v!r}"
        for k, v in EXPECTED_BINDING.items()
        if found[k] != v
    ]
    for k in (
        "oracle_sha256",
        "representation_schema",
        "manifest_version",
        "adapter_version",
        "package_uuid",
        "release_version",
    ):
        if inv_header[k] != found[k]:
            problems.append(
                f"{k}: inventory header {inv_header[k]!r} != checkout {found[k]!r}"
            )
    return {"values": found, "problems": problems}


def _strings(node: ast.AST) -> set[str]:
    return {
        n.value
        for n in ast.walk(node)
        if isinstance(n, ast.Constant) and isinstance(n.value, str)
    }


def runtime_constants() -> dict[str, list[str]]:
    """record-ish string -> ['module.CONSTANT', ...] for UPPER_CASE module constants."""
    named: dict[str, set[str]] = defaultdict(set)
    for d in CONSTANT_DIRS:
        for path in sorted((ROOT / d).glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for stmt in tree.body:
                targets = []
                if isinstance(stmt, ast.Assign):
                    targets, value = stmt.targets, stmt.value
                elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
                    targets, value = [stmt.target], stmt.value
                for t in targets:
                    if isinstance(t, ast.Name) and t.id.isupper() and len(t.id) > 1:
                        for s in _strings(value):
                            named[s].add(f"{path.stem}.{t.id}")
    return {k: sorted(v) for k, v in named.items()}


def runtime_files() -> dict[str, str]:
    out = {}
    for d in RUNTIME_DIRS:
        for path in sorted((ROOT / d).rglob("*.py")):
            out[path.relative_to(ROOT).as_posix()] = path.read_text(encoding="utf-8")
    return out


def mentions(key: str, files: dict[str, str]) -> list[str]:
    pat = re.compile(re.escape(key) + r"(?![a-z_])")
    return sorted(p for p, text in files.items() if pat.search(text))


def class_scope(rep: dict) -> list[dict]:
    comps_by_record: dict[str, list[dict]] = defaultdict(list)
    for c in rep["components"]:
        comps_by_record[c["record_key"]].append(c)
    levels: dict[str, set[int]] = defaultdict(set)
    for c in rep["components"]:
        for f in c["facts"]:
            if f.get("family") == "progression_entry" and f.get("entitlement_key"):
                levels[f["entitlement_key"]].add(f["level"])
    scope = []
    for r in rep["records"]:
        key = r["semantic_key"]
        parts = key.split(".")
        if r["kind"] == "class" and len(parts) == 2 and parts[1] in CLASSES:
            # the class record itself: core traits, level-1 grants, progression table
            scope.append(
                {
                    "record": key,
                    "class": parts[1],
                    "levels_typed": [1],
                    "level_unknown": False,
                }
            )
            continue
        if (
            r["kind"] != "class_feature"
            or parts[0] != "classes"
            or parts[1] not in CLASSES
        ):
            continue
        if len(parts) == 4 and parts[2] != SUBCLASS[parts[1]]:
            continue
        lv = sorted(levels.get(key, ()))
        if len(parts) == 4 and not lv:
            lv = sorted(
                levels.get(".".join(parts[:3]), ())
            )  # subclass record's own gain level
        if len(parts) == 3 and parts[2] == SUBCLASS[parts[1]] and not lv:
            lv = sorted(
                levels.get(f"classes.{parts[1]}.{parts[1]}_subclass", ())
            )  # subclass root: gained with the choice
        first = lv[0] if lv else None
        if first is not None and first > MAX_LEVEL:
            continue
        scope.append(
            {
                "record": key,
                "class": parts[1],
                "levels_typed": [x for x in lv if x <= MAX_LEVEL],
                "level_unknown": first is None,
            }
        )
    return scope


def progression_counters(rep: dict) -> dict:
    """Per class, levels 1-5: typed progression columns that are not feature
    gains (e.g. rages)."""
    out: dict[str, dict[str, list]] = {}
    for c in rep["components"]:
        cls = c["record_key"].split(".")
        if c["semantic_key"] != "progression" or len(cls) != 2 or cls[1] not in CLASSES:
            continue
        cols: dict[str, list] = defaultdict(list)
        for f in c["facts"]:
            if (
                f.get("family") == "progression_entry"
                and not f["entitlement_key"].startswith("classes.")
                and f["level"] <= MAX_LEVEL
            ):
                cols[f["entitlement_key"]].append([f["level"], f["quantity"]])
        out[cls[1]] = {k: sorted(v) for k, v in sorted(cols.items())}
    return out


def derived_groups(rep: dict) -> dict[str, list[str]]:
    feats = []
    for c in rep["components"]:
        if not c["record_key"].startswith("feats."):
            continue
        for f in c["facts"]:
            if f["family"] == "fighting_style_feat" or (
                f["family"] == "feat_prerequisite"
                and (f.get("minimum_character_level") or 0) <= MAX_LEVEL
            ):
                feats.append(c["record_key"])
    return {
        "backgrounds": sorted(
            r["semantic_key"] for r in rep["records"] if r["kind"] == "background"
        ),
        "species": sorted(
            r["semantic_key"] for r in rep["records"] if r["kind"] == "species"
        ),
        "feats_levels_1_5": sorted(set(feats)),
        "adventuring_gear": sorted(
            r["semantic_key"]
            for r in rep["records"]
            if r["semantic_key"].startswith("equipment.adventuring_gear.")
        ),
    }


#: Every non-structural column of the six class tables, mapped to where C27
#: types it: ("counter", key) = a progression column; ("fact", record,
#: family) = a feature fact carrying the per-level value; None = untyped (gap).
#: A column seen in source but missing here fails the probe.
COLUMN_AUTHORITY: dict[tuple[str, str], tuple[str, ...] | None] = {
    ("barbarian", "Rages"): ("counter", "rages"),
    ("barbarian", "Rage Damage"): (
        "fact",
        "classes.barbarian.rage",
        "attack_damage_bonus",
    ),
    ("barbarian", "Weapon Mastery"): ("counter", "weapon_mastery"),
    ("fighter", "Second Wind"): ("counter", "second_wind"),
    ("fighter", "Weapon Mastery"): ("counter", "weapon_mastery"),
    ("monk", "Martial Arts"): None,
    ("monk", "Focus Points"): ("counter", "focus_points"),
    ("monk", "Unarmored Movement"): (
        "fact",
        "classes.monk.unarmored_movement",
        "speed_increase",
    ),
    ("rogue", "Sneak Attack"): None,
    ("paladin", "Channel Divinity"): ("counter", "channel_divinity"),
    ("paladin", "Prepared Spells"): ("counter", "prepared_spells"),
    ("paladin", "spell slots 1-5"): ("m3",),
    ("ranger", "Favored Enemy"): ("counter", "favored_enemy"),
    ("ranger", "Prepared Spells"): ("counter", "prepared_spells"),
    ("ranger", "spell slots 1-5"): ("m3",),
}
_STRUCTURAL = {"Level", "Proficiency Bonus", "Class Features"}


def column_reconciliation(rep: dict, counters: dict) -> dict:
    text = CLASSES_MD.read_text(encoding="utf-8")
    heads = [m.start() for m in re.finditer(r"^## (\w+)$", text, re.M)]
    out, problems = {}, []
    for start in heads:
        cls = re.match(r"## (\w+)", text[start:]).group(1).lower()
        if cls not in CLASSES:
            continue
        thead = re.search(r"<thead>(.*?)</thead>", text[start:], re.S).group(1)
        cols = [c for c in re.findall(r"<th>(.*?)</th>", thead) if c not in _STRUCTURAL]
        if any(c.isdigit() for c in cols):
            cols = [c for c in cols if not c.isdigit()] + ["spell slots 1-5"]
        for col in cols:
            if (cls, col) not in COLUMN_AUTHORITY:
                problems.append(
                    f"{cls} column {col!r} has no reviewed authority mapping"
                )
                continue
            auth = COLUMN_AUTHORITY[(cls, col)]
            if auth and auth[0] == "counter" and auth[1] not in counters.get(cls, {}):
                problems.append(
                    f"{cls} column {col!r}: counter {auth[1]} absent from C27"
                )
            if auth and auth[0] == "fact":
                fams = {
                    f["family"]
                    for c in rep["components"]
                    if c["record_key"] == auth[1]
                    for f in c["facts"]
                }
                if auth[2] not in fams:
                    problems.append(
                        f"{cls} column {col!r}: {auth[1]} carries no {auth[2]}"
                    )
            out[f"{cls}:{col}"] = (
                "untyped"
                if auth is None
                else ("m3_out_of_scope" if auth[0] == "m3" else "typed")
            )
        features_table = text[start + text[start:].index("<thead>") :]
        problems += _column_values(rep, counters, cls, features_table, cols)
    return {"columns": out, "problems": problems}


def _cell_number(cell: str) -> int | None:
    m = re.search(r"\d+", cell)
    return None if cell.strip() in ("—", "-", "") or m is None else int(m.group())


def _column_values(
    rep: dict, counters: dict, cls: str, section: str, cols: list
) -> list:
    """Compare each typed column's level 1-5 cells with C27's value at that level."""
    tbody = re.search(r"<tbody>(.*?)</tbody>", section, re.S).group(1)
    problems = []
    for tr in re.findall(r"<tr>(.*?)</tr>", tbody, re.S):
        cells = re.findall(r"<td>(.*?)</td>", tr)
        level = int(cells[0])
        if level > MAX_LEVEL:
            break
        # Spell-slot cells (one column per slot level) trail the named
        # columns and collapse into "spell slots 1-5" (M3), so zip stops early.
        for col, cell in zip(cols, cells[3:], strict=False):
            auth = COLUMN_AUTHORITY.get((cls, col))
            if not auth or auth[0] == "m3":
                continue
            if auth[0] == "counter":
                got = dict(counters[cls].get(auth[1], [])).get(level)
            else:
                facts = [
                    f
                    for c in rep["components"]
                    if c["record_key"] == auth[1]
                    for f in c["facts"]
                    if f["family"] == auth[2]
                ]
                by_level = facts[0].get("bonus_by_level") or facts[0].get(
                    "feet_by_level"
                )
                got = {e["level"]: e["bonus"] for e in by_level}.get(level)
            if got != _cell_number(cell):
                problems.append(
                    f"{cls} level {level} {col!r}: source {cell!r} != C27 {got!r}"
                )
    return problems


OVERLAY = Path(__file__).resolve().parent.parent / "data"


def _quote_found(file: str, quote: str) -> bool:
    path = ROOT / file
    return path.exists() and quote in path.read_text(encoding="utf-8")


def _missing(q: dict) -> str:
    return f"quote not found in {q['file']}: {q['quote']!r}"


def _families(c: dict) -> set[str]:
    return {f["family"] for f in c["facts"]} | {
        f["family"] for o in c["options"] for f in o["facts"]
    }


def _verify_readiness(comps: dict) -> list[str]:
    """readiness.json: quotes present, C27 families as recorded, named test
    functions defined in their files."""
    problems = []
    items = json.loads((OVERLAY / "readiness.json").read_text(encoding="utf-8"))
    for it in items["items"]:
        for q in it["source_quotes"] + it["code_quotes"]:
            if not _quote_found(q["file"], q["quote"]):
                problems.append(f"readiness {it['id']}: {_missing(q)}")
        for comp, want in it["c27_now"].items():
            c = comps.get(comp)
            if c is None or _families(c) != set(want):
                got = None if c is None else sorted(_families(c))
                problems.append(f"readiness {it['id']}: {comp} families {got}")
        for node in it["flips"] + it["keeps"]:
            file, _, name = node.partition("::")
            if not _quote_found(file, f"def {name.split('[')[0]}("):
                problems.append(f"readiness {it['id']}: no test {node}")
    return problems


def verify_overlays(rep: dict, rows: dict) -> dict:
    """Check the hand-reviewed files against the checkout; compute the
    recertification scope."""
    comps = {f"{c['record_key']}/{c['semantic_key']}": c for c in rep["components"]}
    records = {r["semantic_key"] for r in rep["records"]}
    problems: list[str] = []

    def known(i: str) -> bool:
        return i in comps or i in records

    status = json.loads((OVERLAY / "runtime-status.json").read_text(encoding="utf-8"))
    for sid, s in status["entries"].items():
        for target in s["ids"]:
            if not known(target):
                problems.append(f"runtime-status {sid}: {target} not in C27")
        for ev in s["evidence"]:
            if not _quote_found(ev["file"], ev["quote"]):
                problems.append(f"runtime-status {sid}: {_missing(ev)}")
    examples = json.loads((OVERLAY / "examples.json").read_text(encoding="utf-8"))
    for ex in examples["examples"]:
        for q in ex["source_quotes"]:
            if not _quote_found(q["file"], q["quote"]):
                problems.append(f"example {ex['id']}: {_missing(q)}")
        c = comps.get(ex["component"])
        if c is None:
            problems.append(f"example {ex['id']}: {ex['component']} not in C27")
            continue
        fams = _families(c)
        if set(ex["c27_families"]) != fams:
            problems.append(
                f"example {ex['id']}: C27 families {sorted(fams)}"
                f" != recorded {ex['c27_families']}"
            )
        for key, want in ex.get("c27_values", {}).items():
            got = [f.get(key) for f in c["facts"] if key in f]
            if want not in got:
                problems.append(f"example {ex['id']}: {key}={want!r} not among {got!r}")
    problems += _verify_readiness(comps)
    proposals = json.loads(
        (OVERLAY / "proposed-facts.json").read_text(encoding="utf-8")
    )
    moved: dict[str, set[str]] = defaultdict(set)
    tests = {
        p.relative_to(ROOT).as_posix(): p.read_text(encoding="utf-8")
        for p in sorted((ROOT / "tests").rglob("*.py"))
    }
    test_leads: dict[str, list[str]] = {}
    consts = runtime_constants()
    grant_rows = _grant_baseline()
    other_pins: dict[str, set[str]] = defaultdict(set)
    for p in proposals["proposals"]:
        recs = {t.split("/")[0] for t in p["components"]}
        test_leads[p["id"]] = sorted({f for r in recs for f in mentions(r, tests)})
        for target in p["components"]:
            if not known(target):
                problems.append(f"proposal {p['id']}: {target} not in C27")
            if not p["changes_facts"]:
                continue  # runtime-only or decision-only: no fingerprint moves
            # a record-level target stands for every one of its components
            expanded = (
                [target]
                if target in comps
                else [k for k in comps if k.split("/")[0] == target]
            )
            for comp in expanded:
                for op in (rows.get(comp) or {}).get("certificate_inputs", []):
                    moved[op.split(" ")[0]].add(p["id"])
                if comp in grant_rows:
                    other_pins[f"GRANT_BASELINE:{comp}"].add(p["id"])
            record = target.split("/")[0]
            if record in consts:
                # runtime names the record: certify_template digests, similar pins
                other_pins[f"runtime-named:{record}"].add(p["id"])
        for dep in p.get("depends_on", []):
            if (
                dep not in {q["id"] for q in proposals["proposals"]}
                and dep not in status["entries"]
            ):
                problems.append(f"proposal {p['id']}: unknown dependency {dep}")
    return {
        "problems": problems,
        # Lower bound: operations whose fingerprint includes a target component.
        "recertification": {op: sorted(ids) for op, ids in sorted(moved.items())},
        # Further pins: GRANT_BASELINE counts; runtime-named records (digests).
        "other_pins": {k: sorted(v) for k, v in sorted(other_pins.items())},
        # Test files naming a proposal's records (leads, not evidence).
        "test_leads": test_leads,
    }


def _grant_baseline() -> set[str]:
    """record/component keys counted in capability.GRANT_BASELINE."""
    tree = ast.parse(CAPABILITY.read_text(encoding="utf-8"))
    out: set[str] = set()
    for stmt in tree.body:
        if (
            isinstance(stmt, ast.AnnAssign)
            and getattr(stmt.target, "id", "") == "GRANT_BASELINE"
        ):
            for node in ast.walk(stmt.value):
                if (
                    isinstance(node, ast.Tuple)
                    and len(node.elts) == 2
                    and all(
                        isinstance(e, ast.Constant) and isinstance(e.value, str)
                        for e in node.elts
                    )
                ):
                    out.add(f"{node.elts[0].value}/{node.elts[1].value}")
    return out


def outside_probe(rows: list[dict], probed: set[str]) -> dict[str, int]:
    """M2-tagged inventory rows whose record the probe does not cover, by
    record prefix and kind."""
    out: dict[str, int] = defaultdict(int)
    for r in rows:
        if r.get("milestone") == "M2" and r["record"] not in probed:
            parts = r["record"].split(".")
            prefix = (
                ".".join(parts[:2])
                if parts[0] in ("classes", "equipment")
                else parts[0]
            )
            out[f"{prefix} [{r['kind']}]"] += 1
    return dict(sorted(out.items()))


CLASSES_MD = ROOT / "docs/sources/community/dnd-5e-srd-markdown/classes.md"


def source_reconciliation(scope: list[dict]) -> dict:
    """Compare the C27-derived scope with every '#### Level N: Name' heading
    (N <= 5) in each class section."""
    lines = CLASSES_MD.read_text(encoding="utf-8").splitlines()
    section, found = None, defaultdict(set)
    for line in lines:
        m = re.match(r"^## (\w+)$", line)
        if m:
            section = m.group(1).lower()
            continue
        m = re.match(r"^#### Level (\d+): (.+)$", line)
        if m and section in CLASSES and int(m.group(1)) <= MAX_LEVEL:
            slug = re.sub(
                r"[^a-z0-9]+", "_", m.group(2).lower().replace("'", "")
            ).strip("_")
            found[section].add(slug)
    derived = defaultdict(set)
    for s in scope:
        parts = s["record"].split(".")
        if len(parts) == 2 or (len(parts) == 3 and parts[2] == SUBCLASS[parts[1]]):
            continue  # the subclass itself has no 'Level N:' heading
        derived[s["class"]].add(parts[-1])
    out = {}
    for cls in CLASSES:
        out[cls] = {
            "source_only": sorted(found[cls] - derived[cls]),
            "c27_only": sorted(derived[cls] - found[cls]),
            "matched": len(found[cls] & derived[cls]),
        }
    return out


def component_summary(c: dict) -> dict:
    fams = sorted(
        {f["family"] for f in c["facts"]}
        | {f["family"] for o in c["options"] for f in o["facts"]}
    )
    out = {
        "component": c["semantic_key"],
        "handling": c["handling"],
        "families": fams,
        "options": [o["semantic_key"] for o in c["options"]],
        "judgment": c.get("irreducibility_reason_code"),
        "applies_when": c["applies_when"]["kind"] if c.get("applies_when") else None,
    }
    # Empty fields are omitted: the full component is in C27, not repeated here.
    return {k: v for k, v in out.items() if v}


#: Families that locate a rule (when it is gained) without typing what it does.
LOCATING_ONLY = frozenset({"progression_entry"})


def fact_presence(comps: list[dict]) -> str:
    """Whether *some* mechanical fact sits on every / some / no component.

    Presence only: it does not say the component's clauses are covered. Two
    hand-verified counter-examples (examples.json): ``glossary.long_rest`` has
    facts on every component, yet four of its source benefits are untyped;
    ``glossary.unarmed_strike/grapple_option`` carries a fact, yet its DC,
    save choice and size limit are prose.
    """
    if not comps:
        return "no_components"
    bare = [c for c in comps if not set(c.get("families", ())) - LOCATING_ONLY]
    if not bare:
        return "every_component"
    return "no_component" if len(bare) == len(comps) else "some_components"


def build() -> dict:
    artifact = json.loads(C27.read_text(encoding="utf-8"))
    rep = artifact["representation"]
    inv = json.loads(INVENTORY.read_text(encoding="utf-8"))
    rows = {r["id"]: r for r in inv["rows"]}
    record_keys = {r["semantic_key"] for r in rep["records"]}
    comps_by_record: dict[str, list[dict]] = defaultdict(list)
    for c in rep["components"]:
        comps_by_record[c["record_key"]].append(c)
    consts = runtime_constants()
    files = runtime_files()

    def entry(key: str, extra: dict) -> dict:
        comps = [
            component_summary(c)
            for c in sorted(
                comps_by_record.get(key, []), key=lambda c: c["semantic_key"]
            )
        ]
        row_ids = [key] + [f"{key}/{c['component']}" for c in comps]
        # Per inventory row: disposition, milestone, linked proof count and the
        # certificates whose fingerprint includes it (they move if its facts do).
        inv_rows = {
            i: [
                rows[i]["disposition"],
                rows[i]["milestone"],
                len((rows[i].get("proof") or {}).get("tests", [])),
                rows[i].get("certificate_inputs") or [],
            ]
            for i in row_ids
            if i in rows
        }
        anchor = rows[key]["anchor"]["source"] if key in rows else None
        return {
            "record": key,
            **extra,
            "in_c27": key in record_keys,
            "anchor": anchor,
            "fact_presence": fact_presence(comps),
            "components": comps,
            "inventory": inv_rows,
            "runtime_constants": consts.get(key, []),
            "runtime_files": mentions(key, files),
        }

    pin = re.compile(re.escape(C27.name))
    release_pins = sorted(
        p.relative_to(ROOT).as_posix()
        for d in ("src/afterworlds", "tests", "scripts")
        for p in (ROOT / d).rglob("*.py")
        if pin.search(p.read_text(encoding="utf-8"))
    )
    scope = class_scope(rep)
    reconciliation = source_reconciliation(scope)
    classes = [
        entry(s["record"], {k: v for k, v in s.items() if k != "record"}) for s in scope
    ]
    groups = {**SHARED, **derived_groups(rep)}
    shared = {group: [entry(k, {}) for k in keys] for group, keys in groups.items()}
    counters = progression_counters(rep)
    columns = column_reconciliation(rep, counters)
    overlays = verify_overlays(rep, rows)
    probed = {e["record"] for e in classes} | {
        e["record"] for es in shared.values() for e in es
    }
    bind = binding(inv["header"], artifact)
    problems = list(bind["problems"]) + columns["problems"] + overlays["problems"]
    problems += [
        f"{e['record']} not in C27"
        for es in shared.values()
        for e in es
        if not e["in_c27"]
    ]
    problems += [
        f"source heading mismatch: {cls} {r}"
        for cls, r in reconciliation.items()
        if r["source_only"] or r["c27_only"]
    ]
    return {
        "probe": "m2_probe v2",
        "problems": problems,
        "binding": bind["values"],
        "scope": {
            "classes": list(CLASSES),
            "subclasses": SUBCLASS,
            "max_level": MAX_LEVEL,
            "shared_groups": {g: len(k) for g, k in groups.items()},
        },
        "classes": sorted(
            classes,
            key=lambda e: (e["class"], e["levels_typed"][:1] or [0], e["record"]),
        ),
        "progression_counters": counters,
        "source_reconciliation": reconciliation,
        "table_columns": columns["columns"],
        # Files naming the C27 oracle: the surface a C28 successor must move.
        "release_pins": release_pins,
        # Operation -> proposal ids whose targets feed its certificate fingerprint.
        "recertification": overlays["recertification"],
        "other_pins": overlays["other_pins"],
        "test_leads": overlays["test_leads"],
        "m2_rows_outside_probe": outside_probe(inv["rows"], probed),
        "shared": shared,
    }


def summary(data: dict, only: str) -> None:
    print("problems:", len(data["problems"]))
    for p in data["problems"]:
        print("  !", p)
    print("binding:", data["binding"])
    for e in data["classes"]:
        if only not in e["record"]:
            continue
        lv = ",".join(map(str, e["levels_typed"])) or "?"
        rc = ";".join(e["runtime_constants"])[:110]
        print(f"{e['class']:9} L{lv:7} {e['fact_presence']:15} {e['record']:58} {rc}")
    for cls, r in data["source_reconciliation"].items():
        flag = "OK" if not (r["source_only"] or r["c27_only"]) else "DIFF"
        print(
            f"source headings {cls}: {flag} matched={r['matched']}"
            f" source_only={r['source_only']} c27_only={r['c27_only']}"
        )
    if only in ("", "counters"):
        for cls, cols in data["progression_counters"].items():
            print(f"counters {cls}: {cols}")
        print("table columns:", data["table_columns"])
        print("recertification:", data["recertification"])
        print("other pins:", data["other_pins"])
        print("release pins:", len(data["release_pins"]))
        print("test leads:", {k: len(v) for k, v in data["test_leads"].items()})
        print("M2-tagged rows outside probe:", data["m2_rows_outside_probe"])
        print("groups:", data["scope"]["shared_groups"])
    for group, entries in data["shared"].items():
        for e in entries:
            if only not in e["record"] and only != group:
                continue
            if not e["in_c27"]:
                print(f"[{group}] {e['record']}: NOT IN C27")
                continue
            rc = ";".join(e["runtime_constants"])[:110]
            print(f"[{group}] {e['fact_presence']:15} {e['record']:44} {rc}")
            if "--components" in sys.argv:
                for c in e["components"]:
                    mech = ",".join(sorted(set(c.get("families", ())) - LOCATING_ONLY))
                    judgment = c.get("judgment", "-")
                    print(f"      {c['component']:34} {judgment:26} {mech or 'PROSE'}")


def main() -> int:
    data = build()
    text = json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n"
    if "--write" in sys.argv:
        FIXTURE.parent.mkdir(parents=True, exist_ok=True)
        FIXTURE.write_text(text, encoding="utf-8", newline="\n")
        print("wrote", FIXTURE.relative_to(ROOT).as_posix())
    elif "--check" in sys.argv:
        same = FIXTURE.exists() and FIXTURE.read_text(encoding="utf-8") == text
        print(
            "fixture matches checkout"
            if same
            else "fixture DIFFERS from checkout (regenerate and review)"
        )
        for p in data["problems"]:
            print("  !", p)
        return 0 if same and not data["problems"] else 1
    else:
        args = [a for a in sys.argv[1:] if not a.startswith("--")]
        summary(data, args[0] if args else "")
    return 1 if data["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
