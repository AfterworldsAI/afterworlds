"""Cross-lane agreement check for the M2 preparation lanes (CRD Issue 15d, #231).

Read-only and offline: standard library only, imports nothing from ``afterworlds``,
writes nothing. Run from anywhere with Python 3.12:

    python -I review-15d-m2/preparation/crosscheck.py             # report
    python -I review-15d-m2/preparation/crosscheck.py --controls  # negative controls

It compares what the lanes say about the same fact, against each other and
against the C27 oracle, the inventory and advancement.py (parsed, not run):
bindings, level gates, table values, keys and gain levels, deferrals, turn
fixtures, play status (every row of a split record), the party cast against
the builds, lane wording against the recorded rulings, and the paths and
commands the lane READMEs name.

MISMATCH = two sources disagree (exit 1). NOTE = a stated definitional
difference or a dependency; reported, never counted as agreement. Each lane's
own checker still owns its internal consistency; this file checks only joins.
"""

from __future__ import annotations

import ast
import copy
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ORACLE = ROOT / "src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c27.json"
INVENTORY = ROOT / "docs/architecture/issue-15d-srd-inventory/inventory.json"
ADVANCEMENT = ROOT / "src/afterworlds/pipeline/rpg/advancement.py"
CLASSES = ("barbarian", "fighter", "monk", "paladin", "ranger", "rogue")
# Features-table column index per counter (matrix.tables rows: level, PB, features, ...).
COLUMNS = {
    "barbarian": {"rages": 3, "weapon_mastery": 5},
    "fighter": {"second_wind": 3, "weapon_mastery": 4},
    "monk": {"focus_points": 4},
    "paladin": {"channel_divinity": 3, "prepared_spells": 4},
    "ranger": {"favored_enemy": 3, "prepared_spells": 4},
    "rogue": {},
}
SLOT_COLUMN = 5  # Paladin and Ranger: level 1-5 spell slots from this column on


def load(rel: str) -> dict:
    return json.loads((HERE / rel).read_text(encoding="utf-8"))


def num(cell: str) -> int | None:
    m = re.fullmatch(r"\+?(\d+)( ft\.)?", cell.strip())
    return int(m.group(1)) if m else None


def literal_keys(name: str) -> dict:
    """Top-level dict assignment in advancement.py -> {key: value-or-None} (static)."""
    for node in ast.parse(ADVANCEMENT.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.AnnAssign) and getattr(node.target, "id", "") == name:
            out = {}
            for k, v in zip(node.value.keys, node.value.values):
                try:
                    out[ast.literal_eval(k)] = ast.literal_eval(v)
                except ValueError:
                    out[ast.literal_eval(k)] = None
            return out
    raise SystemExit(f"STALE: {name} not found in {ADVANCEMENT.relative_to(ROOT)}")


def sources() -> dict:
    raw = ORACLE.read_bytes()
    rep = json.loads(raw)
    oracle_entries = [
        (c["record_key"], f["entitlement_key"], f["level"], f.get("quantity"))
        for c in rep["representation"]["components"]
        for f in c["facts"]
        if f.get("family") == "progression_entry"
    ]
    header = json.loads(INVENTORY.read_text(encoding="utf-8"))
    # The inventory lane's own triage, run in memory (its analyse() reads files only).
    spec = importlib.util.spec_from_file_location("m2_inventory", HERE / "inventory/m2_inventory.py")
    inventory_lane = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(inventory_lane)
    lane_data = inventory_lane.load(ROOT)
    runtime = {}
    for entry in load("authority/data/runtime-status.json")["entries"].values():
        site = entry["evidence"][0]["file"] if entry.get("evidence") else None
        for ident in entry["ids"]:
            runtime[ident.split("/")[0]] = (entry["status"], site)
    texts = {p.relative_to(HERE).as_posix(): p.read_text(encoding="utf-8")
             for p in sorted(HERE.rglob("*")) if p.suffix in (".md", ".json") and "out" not in p.parts}
    # The full base commit is written once, as the README permalink; data files carry a short pin.
    found = re.search(r"https://github\.com/AfterworldsAI/afterworlds/commit/([0-9a-f]{40})", texts.get("README.md", ""))
    short_pin = json.loads((HERE / "turns/vectors.json").read_text(encoding="utf-8"))["baseline"]["commit"]
    resolved = subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"{short_pin}^{{commit}}"],
                              cwd=ROOT, capture_output=True, text=True).stdout.strip()
    return {
        "oracle": {
            "sha256": hashlib.sha256(raw).hexdigest(),
            "schema": rep["representation_schema"]["version"],
            "records": {r["semantic_key"] for r in rep["representation"]["records"]},
            "entries": oracle_entries,
        },
        "inventory": {"header": header["header"], "milestone": {r["id"]: r["milestone"] for r in header["rows"]}},
        "reviewed_levels": literal_keys("REVIEWED_LEVELS"),
        "species_grants": literal_keys("SPECIES_LEVEL_GRANTS"),
        "matrix": load("progression/matrix.json"),
        "builds": load("builds/vectors.json"),
        "options": load("builds/options.json"),
        "builds_checker": (HERE / "builds/check_builds.py").read_text(encoding="utf-8"),
        "turns": load("turns/vectors.json"),
        "authority": load("authority/data/m2-coverage.json"),
        "areas": load("verification/m2_areas.json"),
        "inv_expected": load("inventory/expected.json"),
        "inv_sha256": lane_data["inventory_sha256"],
        "triage": {i: {"scope": row["scope"], "area": row["area"]}
                   for i, row in inventory_lane.analyse(lane_data)["rows"].items()},
        "runtime": runtime,
        "party": load("party/fixtures.json"),
        "route": load("turns/route.json"),
        "texts": texts,
        "base_permalink": found.group(1) if found else "<absent>",
        "base_resolved": resolved or f"<{short_pin} does not resolve to one commit>",
    }


class Report:
    def __init__(self) -> None:
        self.agree: dict[str, int] = {}
        self.mismatch: list[str] = []
        self.notes: list[str] = []

    def same(self, sec: str, what: str, a: object, b: object) -> None:
        if a == b:
            self.agree[sec] = self.agree.get(sec, 0) + 1
        else:
            self.mismatch.append(f"[{sec}] {what}: {a!r} != {b!r}")

    def bad(self, sec: str, msg: str) -> None:
        self.mismatch.append(f"[{sec}] {msg}")

    def note(self, sec: str, msg: str) -> None:
        self.notes.append(f"[{sec}] {msg}")


def short(v: str) -> str:
    return str(v).removeprefix("sha256:")


def check_bindings(s: dict, r: Report) -> None:
    hdr, m, a = s["inventory"]["header"], s["matrix"]["binding"], s["authority"]["binding"]
    t, pins = s["turns"]["baseline"], s["areas"]["pins"]
    claims = {  # field -> [(source, value)]; compared by prefix so short pins count
        "oracle_sha256": [("oracle file", s["oracle"]["sha256"]), ("inventory header", hdr["oracle_sha256"]),
                          ("authority", a["oracle_sha256"]), ("inventory/expected.json", s["inv_expected"]["oracle_sha256"]),
                          ("verification", pins["inventory_header"]["oracle_sha256"])],
        "schema": [("oracle file", s["oracle"]["schema"]), ("inventory header", hdr["representation_schema"]),
                   ("authority", a["representation_schema"])],
        "adapter": [("inventory header", hdr["adapter_version"]), ("matrix", m["adapter_version"]), ("authority", a["adapter_version"]),
                    ("turns", t["adapter"]), ("verification", pins["inventory_header"]["adapter_version"])],
        "manifest": [("inventory header", hdr["manifest_version"]), ("matrix", m["manifest_version"]), ("authority", a["manifest_version"]),
                     ("turns", t["manifest"]), ("verification", pins["inventory_header"]["manifest_version"])],
        "projection": [("inventory header", hdr["projection_uuid"]), ("matrix", m["projection_uuid"]), ("authority", a["projection_uuid"]),
                       ("verification", pins["inventory_header"]["projection_uuid"])],
        "package": [("inventory header", hdr["package_uuid"]), ("matrix", m["package_uuid"]), ("authority", a["package_uuid"])],
        "release": [("inventory header", hdr["release_version"]), ("matrix", m["release_version"]), ("authority", a["release_version"])],
        "base_commit": [("README permalink", s["base_permalink"]), ("git rev-parse of the short pin", s["base_resolved"]),
                        ("matrix", m["code_revision"]), ("turns", t["commit"]), ("party", s["party"]["baseline"]["commit"]),
                        ("verification", pins["base_commit"])],
        "oracle_file": [("inventory header", hdr["oracle_file"]), ("turns", Path(t["oracle"]).name),
                        ("party", Path(s["party"]["baseline"]["oracle"]).name), ("crosscheck", ORACLE.name)],
    }
    # The builds checker pins no digest of its own: it must read inventory/expected.json.
    r.same("bindings", "builds/check_builds.py takes ORACLE_SHA from inventory/expected.json oracle_sha256",
           bool(re.search(r'ORACLE_SHA = json\.loads\(\(HERE\.parent / "inventory/expected\.json"\)[^\n]*\n?[^\n]*"oracle_sha256"',
                          s["builds_checker"])), True)
    found = re.search(r'SCHEMA = "([^"]+)"', s["builds_checker"])
    claims["schema"].append(("builds/check_builds.py", found.group(1) if found else "<absent>"))
    claims["oracle_sha256"].append(("party", s["party"]["baseline"]["oracle_sha256_prefix"]))
    for field, vals in claims.items():
        ref_src, ref = max(vals, key=lambda sv: len(short(sv[1])))
        for src, v in vals:
            if short(ref).startswith(short(v)) and short(v):
                r.agree["bindings"] = r.agree.get("bindings", 0) + 1
            else:
                r.bad("bindings", f"{field}: {src} says {v!r}, {ref_src} says {ref!r}")


def table(s: dict, cls: str) -> dict[int, list[str]]:
    return {int(row[0]): row for row in s["matrix"]["tables"][f"classes.{cls}"]["rows"]}


def oracle_quantity(s: dict, cls: str, key: str, level: int) -> int | None:
    rows = sorted((lv, q) for rec, k, lv, q in s["oracle"]["entries"]
                  if rec == f"classes.{cls}" and k in (key, f"classes.{cls}.{key}") and lv <= level and q is not None)
    return rows[-1][1] if rows else None


def check_gates(s: dict, r: Report) -> None:
    word = {"admitted": "table_admits", "refused": "table_refuses"}
    reviewed = s["reviewed_levels"]
    vectors = {v["class_key"]: v for v in s["builds"]["vectors"]}
    for cls in CLASSES:
        key = f"classes.{cls}"
        matrix_levels = s["matrix"]["levels"][key]
        gate = vectors[key]["today"]["gate"]
        for lv in range(2, 6):
            r.same("gates", f"{key} {lv}: matrix.levels vs builds today.gate", word[matrix_levels[str(lv)]], gate[str(lv)])
            in_table = "admitted" if (key, lv) in reviewed else "refused"
            r.same("gates", f"{key} {lv}: matrix.levels vs advancement.REVIEWED_LEVELS", matrix_levels[str(lv)], in_table)
    for v in s["builds"]["vectors"]:
        grants = s["species_grants"].get(v["species"]["key"])
        if grants is None:
            r.bad("gates", f"{v['id']}: species {v['species']['key']} absent from SPECIES_LEVEL_GRANTS (refused at every level)")
        elif grants:
            r.note("gates", f"{v['id']}: today.gate is the class table only; SPECIES_LEVEL_GRANTS also refuses "
                            f"character level(s) {sorted(grants)} for {v['species']['key']} (builds README says so)")
    for cls, lv in sorted(k for k in reviewed if k[1] == 1):
        r.note("gates", f"REVIEWED_LEVELS admits ({cls}, 1): reachable only as a new class (multiclass, M4)")


def check_values(s: dict, r: Report) -> None:
    counters = s["authority"]["progression_counters"]
    for cls in CLASSES:
        rows = table(s, cls)
        for name, col in COLUMNS[cls].items():
            auth = dict(map(tuple, counters.get(cls, {}).get(name, [])))
            for lv, row in rows.items():
                want = num(row[col])
                r.same("values", f"{cls} {lv} {name}: matrix table vs authority progression_counters", want, auth.get(lv))
                r.same("values", f"{cls} {lv} {name}: matrix table vs C27 progression_entry", want,
                       oracle_quantity(s, cls, name, lv) if want is not None else None)
    for row in s["matrix"]["rows"]:
        cls = row["class"].removeprefix("classes.")
        for key, qty in row["c27"]["entitlements"]:
            if qty is not None and cls in CLASSES:
                r.same("values", f"{row['id']} entitlement {key}", qty, oracle_quantity(s, cls, key, row["level"]))
    for v in s["builds"]["vectors"]:
        cls = v["class_key"].removeprefix("classes.")
        rows = table(s, cls)
        speed1 = v["levels"][0]["expect"]["speed_walk"]
        for step in v["levels"]:
            lv, exp = step["level"], step["expect"]
            row = rows[lv]
            r.same("values", f"{v['id']} L{lv} pb vs matrix table", exp.get("pb"), num(row[1]))
            for name, col in COLUMNS[cls].items():
                field = "mastery_count" if name == "weapon_mastery" else f"res.{name}"
                if name == "prepared_spells":
                    continue  # builds records prepared spells as a spell dependency, not a value
                r.same("values", f"{v['id']} L{lv} {field} vs matrix table", exp.get(field), num(row[col]))
            if cls in ("paladin", "ranger"):
                slots = [num(c) for c in row[SLOT_COLUMN:] if num(c) is not None]
                r.same("values", f"{v['id']} L{lv} slots vs matrix table", exp.get("slots"), slots)
            bonus = (num(row[5]) or 0) if cls == "monk" else 0
            if cls == "barbarian" and any("Fast Movement" in rows[x][2] for x in rows if x <= lv):
                bonus = 10
            r.same("values", f"{v['id']} L{lv} speed gain vs matrix table", exp["speed_walk"] - speed1, bonus)


def check_keys(s: dict, r: Report) -> None:
    rec = s["oracle"]["records"]
    gain: dict[str, int] = {}
    for _, key, lv, _ in s["oracle"]["entries"]:
        gain[key] = min(lv, gain.get(key, lv))
    for row in s["matrix"]["rows"]:
        if row["record"] is None:
            continue
        if row["record"] not in rec:
            r.bad("keys", f"{row['id']}: record {row['record']} is not a C27 record")
        if row["kind"] in ("feature", "subclass_feature") and row["record"] in gain:
            r.same("keys", f"{row['id']} level vs C27 gain level of {row['record']}", row["level"], gain[row["record"]])
    # matrix class records vs the authority lane's class rows
    mat = {row["record"] for row in s["matrix"]["rows"] if row["record"] and row["kind"] != "multiclass_entry"}
    covered = {row["record"] for row in s["matrix"]["rows"]} | {i for row in s["matrix"]["rows"] for i in row["inventory"]}
    auth = {c["record"] for c in s["authority"]["classes"]}
    for extra in sorted(mat - auth):
        r.bad("keys", f"record in progression/matrix.json, absent from authority class rows: {extra}")
    for extra in sorted(auth - covered):
        r.bad("keys", f"record in authority class rows, neither a record nor an inventory id in progression/matrix.json: {extra}")
    r.agree["keys"] = r.agree.get("keys", 0) + len(mat & auth)
    # subclass and level-4 feat placement
    subs = s["options"]["subclasses_l3"]
    for cls in CLASSES:
        r.same("keys", f"classes.{cls} SRD subclass: builds options vs authority scope",
               subs[f"classes.{cls}"], f"classes.{cls}.{s['authority']['scope']['subclasses'][cls]}")
        if not any(row["record"] and row["record"].startswith(subs[f"classes.{cls}"]) for row in s["matrix"]["rows"]):
            r.bad("keys", f"no matrix row for subclass {subs[f'classes.{cls}']}")
    for v in s["builds"]["vectors"]:
        cls = v["class_key"].removeprefix("classes.")
        rows = table(s, cls)
        for step in v["levels"]:
            if "subclass" in step:
                r.same("keys", f"{v['id']} subclass vs options", step["subclass"], subs[v["class_key"]])
                r.same("keys", f"{v['id']} subclass level vs matrix table", "Subclass" in rows[step["level"]][2], True)
            if "feat" in step:
                r.same("keys", f"{v['id']} feat level vs matrix table", "Ability Score Improvement" in rows[step["level"]][2], True)
    legal = {k for k in s["matrix"]["feat_alternatives"]["srd_legal_at_class_level_4"] if k.startswith("feats.")}
    opts = {f["key"] for f in s["options"]["general_feats_l4"] + s["options"]["origin_feats"]}
    r.same("keys", "level-4 feat keys: matrix srd_legal_at_class_level_4 vs builds options (general + origin)", sorted(legal), sorted(opts))
    styles = {f[0] for f in s["options"]["fighting_styles"]["c27"] if f[0].startswith("feats.")}
    named = re.sub(r"[^a-z]", "", s["matrix"]["feat_alternatives"]["srd_legal_at_class_level_4"]["fighting_style_feats"].lower())
    for key in sorted(styles):
        r.same("keys", f"fighting style {key} (builds options) named by matrix fighting_style_feats",
               re.sub(r"[^a-z]", "", key.removeprefix("feats.")) in named, True)


def check_deferrals(s: dict, r: Report) -> None:
    for v in s["builds"]["vectors"]:
        for dep in v["spell_dependencies"]:
            src = dep["source"]
            if not src.startswith("classes."):
                continue
            milestones = sorted({row["milestone"] for row in s["matrix"]["rows"] if row["record"] == src})
            if not milestones:
                r.bad("deferrals", f"{v['id']} spell dependency {src}: no matrix row")
            else:
                r.same("deferrals", f"{v['id']} spell dependency {src}: some matrix row defers it to M3", "M3" in milestones, True)
    inv = s["inventory"]["milestone"]
    stated: dict[str, list[str]] = {}
    for row in s["matrix"]["rows"]:
        for rid in row["inventory"]:
            if rid not in inv:
                r.bad("deferrals", f"{row['id']}: inventory row {rid} absent")
            elif inv[rid] == row["milestone"]:
                r.agree["deferrals"] = r.agree.get("deferrals", 0) + 1
            elif row["milestone"] in ("M3", "M4") and row.get("deferral") is not None:
                stated.setdefault(f"matrix {row['milestone']} / inventory {inv[rid]}", []).append(rid)
            else:
                r.bad("deferrals", f"{row['id']}: matrix milestone {row['milestone']}, inventory row {rid} is {inv[rid]}")
    for pair, ids in sorted(stated.items()):
        r.note("deferrals", f"{pair} with a stated matrix deferral (no retag: the tag stays, the plan defines "
                            f"M2 scope): {', '.join(sorted(ids))}")
    # the inventory lane's triage scope for the same rows
    triage = s["triage"]
    for row in s["matrix"]["rows"]:
        for rid in row["inventory"]:
            scope = triage.get(rid, {}).get("scope")
            if scope == row["milestone"]:
                r.agree["deferrals"] = r.agree.get("deferrals", 0) + 1
            elif scope in ("split", "queue"):
                r.note("deferrals", f"{row['id']}: matrix {row['milestone']}, inventory triage {scope} for {rid}")
            else:
                r.bad("deferrals", f"{row['id']}: matrix milestone {row['milestone']}, inventory triage scope {scope} for {rid}")
    r.same("deferrals", "inventory file sha256 vs inventory/expected.json", s["inv_sha256"], s["inv_expected"]["inventory_sha256"])
    areas = {a["area"] for a in triage.values() if a.get("area")}
    for area in (a["id"] for a in s["areas"]["areas"]):
        if area in areas:
            r.agree["deferrals"] = r.agree.get("deferrals", 0) + 1
        else:
            r.note("deferrals", f"verification area {area!r} is not an inventory triage area (verification README: "
                                f"'origins', 'equipment', 'party' are composites)")


def check_fixtures(s: dict, r: Report) -> None:
    fixtures = s["turns"]["fixtures"]
    hit_die = {}
    for row in s["matrix"]["rows"]:
        m = re.search(r"Hit Point Die D(\d+)", row["title"])
        if m and row["kind"] == "core_trait":
            hit_die[row["class"].removeprefix("classes.")] = int(m.group(1))
    for name, fx in fixtures.items():
        base = fixtures.get(re.sub(r"\d+$", "", name), {})
        desc = fx.get("desc", "") + " " + base.get("desc", "")
        found = re.search(r"(Barbarian|Fighter|Monk|Paladin|Ranger|Rogue)", desc)
        if not found:
            continue
        cls, lv = found.group(1).lower(), fx["level"]
        r.same("fixtures", f"turns fixture {name} pb vs matrix table", fx.get("pb"), num(table(s, cls)[lv][1]))
        die = hit_die[cls]
        if fx.get("hit_die", base.get("hit_die")):
            r.same("fixtures", f"turns fixture {name} hit die vs matrix core traits", fx.get("hit_die", base.get("hit_die")), f"d{die}")
        con = {**base.get("scores", {}), **fx.get("scores", {})}.get("con")
        if "hp" in fx and con is not None:
            mod = (con - 10) // 2
            r.same("fixtures", f"turns fixture {name} fixed HP max", fx["hp"]["max"], die + mod + (lv - 1) * (die // 2 + 1 + mod))
        refused = [x for x in range(2, lv + 1) if s["matrix"]["levels"][f"classes.{cls}"][str(x)] == "refused"]
        if refused:
            users = [v for v in s["turns"]["vectors"] if re.search(rf"\b{name}\b", json.dumps(v.get("preconditions", {})))]
            r.note("fixtures", f"turns fixture {name} ({cls} {lv}) is not reachable by advancement today (refused at {refused}); "
                               f"used by {', '.join(v['id'] for v in users) or 'no vector'}")
            for v in users:
                if v["today"]["status"] == "exact":
                    r.bad("fixtures", f"{v['id']} claims exact today with unreachable fixture {name}")


def check_status(s: dict, r: Report) -> None:
    """Where lanes judge today's play status of the same record. Every matrix row of a
    split record is compared, never only one."""
    rows_of: dict[str, list[dict]] = {}
    for row in s["matrix"]["rows"]:
        if row["record"]:
            rows_of.setdefault(row["record"], []).append(row)
    for v in s["builds"]["vectors"]:
        executed = v["today"]["executed_despite_listing"]
        for table_name, listed in v["today"]["listed"].items():
            for key, lv in listed.items():
                rows = rows_of.get(key, [])
                if rows:
                    r.same("status", f"{v['id']} listed {key}: builds level vs earliest matrix row level",
                           lv, min(row["level"] for row in rows))
                evidence = [f"{row['id']} play tests {row['play'].get('tests', [])}" for row in rows
                            if row["play"]["status"] == "evidence"]
                status, site = s["runtime"].get(key, (None, None))
                if status == "executes":
                    evidence.append(f"authority runtime-status executes ({site})")
                # 'listed' is table membership, not a refusal; only an annotation records execution.
                if key in executed and not evidence and rows:
                    r.bad("status", f"{v['id']} {key}: builds marks it executed ({executed[key] if isinstance(executed[key], str) else executed[key]['anchor']}); "
                                    f"no matrix row has play evidence and authority does not say executes")
                elif key not in executed and evidence:
                    r.bad("status", f"{v['id']} {key} ({table_name} contributors): builds has no "
                                    f"executed_despite_listing anchor; missing evidence to cite: {'; '.join(evidence)}")
                else:
                    r.agree["status"] = r.agree.get("status", 0) + 1
    same_word = {"exact": "evidence", "guard": "guard", "gap": "gap", "unknown": "unknown"}
    for v in s["turns"]["vectors"]:
        for comp in v.get("c27", []):
            record, _, component = comp.partition("/")
            rows = rows_of.get(record, [])
            if not rows or not comp.startswith("classes."):
                continue
            covering = [row for row in rows if component in (row["c27"].get("typed") or [])] or rows
            got = same_word.get(v["today"]["status"], v["today"]["status"])
            for row in covering:
                r.same("status", f"{v['id']} ({comp}) turns today vs matrix {row['id']} play",
                       got, row["play"]["status"])


RULING = "One Sojourner directs one hero. The GM runs classed companions with their own persistent sheets, XP and advancement."
ABBREV = {"str": "strength", "dex": "dexterity", "con": "constitution", "int": "intelligence", "wis": "wisdom", "cha": "charisma"}


def check_party(s: dict, r: Report) -> None:
    """OD-M2-1 as ruled, and the turns fixtures against the builds the party lane casts them as."""
    r.same("party", "party/README.md quotes the OD-M2-1 ruling exactly", RULING in s["texts"]["party/README.md"], True)
    builds = {v["id"]: v for v in s["builds"]["vectors"]}
    # The route (turns/route.json) is the real playtest party; the party lane's cast must be the same people.
    die = {row["class"]: int(m.group(1)) for row in s["matrix"]["rows"] if row["kind"] == "core_trait"
           for m in [re.search(r"Hit Point Die D(\d+)", row["title"])] if m}
    role = {"hero": ("hero", "sojourner"), "classed_companion": ("companion", "gamemaster")}
    for member in s["route"]["party"]:
        cast = s["party"]["cast"].get(member["cast"], {})
        where = f"turns/route.json party {member['id']} ({member['cast']})"
        r.same("party", f"{where} build vs party cast", member["build"], cast.get("build"))
        r.same("party", f"{where} role and director vs party cast under OD-M2-1",
               (member["role"], member["directed_by"]), role.get(cast.get("role"), ("?", "?")))
        cls = builds[member["build"]]["class_key"] if member["build"] in builds else None
        r.same("party", f"{where} fixed HP per level vs hit die", member["hit_die_fixed"], die.get(cls, 0) // 2 + 1)
    r.same("party", "turns/route.json builds_file is the builds lane's vectors",
           s["route"]["builds_file"], "review-15d-m2/preparation/builds/vectors.json")
    for name, cast in s["party"]["cast"].items():
        if "build" not in cast:
            continue
        build = builds.get(cast["build"])
        if build is None:
            r.bad("party", f"party cast {name}: build {cast['build']} is not a builds vector")
            continue
        levels = {step["level"]: step["expect"] for step in build["levels"]}
        first = levels[1]
        for fname, fx in s["turns"]["fixtures"].items():
            if re.sub(r"\d+$", "", fname) != name:
                continue
            lv, where = fx["level"], f"stand-alone turns fixture {fname} reuses cast name, differs from {cast['build']}:"
            cls = re.search(r"(Barbarian|Fighter|Monk|Paladin|Ranger|Rogue)", fx.get("desc", "") +
                            s["turns"]["fixtures"].get(name, {}).get("desc", ""))
            r.same("party", f"{where} class", f"classes.{cls.group(1).lower()}" if cls else None, build["class_key"])
            if "hp" in fx and lv in levels:
                r.same("party", f"{where} HP max at level {lv}", fx["hp"]["max"], levels[lv]["hp_max"])
            if "speed" in fx:
                r.same("party", f"{where} Speed", fx["speed"], first["speed_walk"])
            for ab, score in fx.get("scores", {}).items():
                r.same("party", f"{where} {ab} modifier", (score - 10) // 2, (first["scores"][ABBREV[ab]] - 10) // 2)
            for skill in fx.get("skills", []):
                r.same("party", f"{where} skill {skill} held by the build", skill in first["skills"], True)


# Recorded rulings and the wording that contradicts them (lane owners update; reported, not edited).
STALE = (
    ("OD-M2-1 ruled 27 Dec: one hero, GM-run classed companions",
     r"Only after OD-M2-1|after OD-M2-1 only|must decide it|OD-M2-1 \(needed before|not decided here\): the\s+party"
     r"|several accounts share one story|(?<!no )(?<!never for a )second player character|two player characters|would be the players'",
     ("party/README.md",)),  # it quotes the stale turns wording to report it
    ("Hit Point Dice: one die at a time, a choice after each roll (no parameter)",
     r"same contract (decides|governs) how many Hit Point Dice|Hit Point Dice spending may avoid it", ()),
    ("Lay on Hands decided 27 Dec: existing choices, any legal amount, separate 5-point Poisoned cure",
     r"D-LOH-3|amount entry[^\n]{0,40}(pending|with the Owner|A or B)|Pending: Lay On Hands|OD-1 \(pending\)"
     r"|(waits|pending)[^\n]{0,40}amount[- ]entry|until the Owner rules|(alternatives|amount)[^\n]{0,80}pending the Owner", ()),
    ("No inventory retag", r"tags should move|Re-tagging is a reviewer act", ("authority/contract-notes.md",)),
    ("P3: spell uses M3; lawful martial levels and entitlements stay M2",
     r"Keep refusing Elf and Tiefling|OD-2: scope reading|so the Owner should confirm", ()),
    ("Grapple/Shove size follows the source", r"Known Unknown[^\n]{0,40}(size|Counterpart)|size limit\.\*\* This is the Known", ()),
    ("Gear and senses queue resolved", r"queue items are\s+open", ()),
)


LOH = "Use the existing choices in M2. Let the player select any legal amount, with a separate 5-point cost to cure Poisoned."


def check_rulings(s: dict, r: Report) -> None:
    r.same("rulings", "README.md quotes the Lay on Hands decision exactly", LOH in s["texts"]["README.md"], True)
    for ruling, pattern, exempt in STALE:
        for rel, text in s["texts"].items():
            if rel in exempt:
                continue
            for m in re.finditer(pattern, text, re.I):
                line = text.count("\n", 0, m.start()) + 1
                r.bad("rulings", f"{rel}:{line} contradicts '{ruling}': {m.group(0)!r}")
        r.agree["rulings"] = r.agree.get("rulings", 0) + 1


LINK = re.compile(r"\]\(([^)#\s]+)(?:#[^)]*)?\)")
COMMAND = re.compile(r"python[^\n`]*?\s((?:review-15d-m2|scripts|tests)/[\w./-]+\.py)")


def check_paths(s: dict, r: Report) -> None:
    docs = sorted(HERE.glob("*/*.md")) + [HERE / "README.md"]
    for doc in docs:
        if not doc.exists():
            continue
        text = doc.read_text(encoding="utf-8")
        for target in LINK.findall(text):
            if "://" in target:
                continue
            ok = (doc.parent / target).exists()
            r.same("paths", f"{doc.relative_to(ROOT).as_posix()} link {target} exists", ok, True)
        for script in COMMAND.findall(text):
            r.same("paths", f"{doc.relative_to(ROOT).as_posix()} command script {script} exists", (ROOT / script).exists(), True)
    for row in s["matrix"]["rows"]:
        for p in row["paths"]:
            mod = ROOT / "src" / (p["module"].replace(".", "/") + ".py")
            if not mod.exists():
                r.bad("paths", f"{row['id']}: module {p['module']} has no file")
                continue
            text = mod.read_text(encoding="utf-8")
            sym = p["symbol"]
            r.same("paths", f"{row['id']}: {p['module']}.{sym} defined", sym == "__doc__" or bool(
                re.search(rf"^(?:def |class )?{re.escape(sym)}\b", text, re.M) or re.search(rf"^\s*def {re.escape(sym)}\b", text, re.M)), True)
    for v in s["builds"]["vectors"]:
        for key, note in v["today"]["executed_despite_listing"].items():
            # An annotation is a bare anchor or {anchor, scope, evidence[]}; every anchor must hold.
            anchors = [note] if isinstance(note, str) else [note["anchor"], *note.get("evidence", [])]
            for anchor in anchors:
                path, rest = anchor.split(":", 1)
                line, _, quote = rest.partition("#")
                lines = (ROOT / path).read_text(encoding="utf-8").splitlines() if (ROOT / path).exists() else []
                got = lines[int(line) - 1] if len(lines) >= int(line) else ""
                r.same("paths", f"{v['id']} {key} anchor {anchor}", quote in got, True)


CHECKS = (check_bindings, check_gates, check_values, check_keys, check_deferrals, check_fixtures, check_status,
          check_party, check_rulings, check_paths)


def run(s: dict) -> Report:
    r = Report()
    for check in CHECKS:
        try:
            check(s, r)
        except (KeyError, IndexError, TypeError, ValueError, AttributeError, OSError) as exc:
            r.bad("stale", f"{check.__name__} could not read a lane file's shape: {type(exc).__name__} {exc}")
    return r


def controls(s: dict) -> int:
    """Each in-memory fault must add a MISMATCH that the clean data lacks."""
    clean = set(run(s).mismatch)

    def gate(d):
        d["matrix"]["levels"]["classes.fighter"]["3"] = "admitted"

    def binding(d):
        d["matrix"]["binding"]["projection_uuid"] = "00000000-" + d["matrix"]["binding"]["projection_uuid"][9:]

    def pb(d):
        d["builds"]["vectors"][0]["levels"][4]["expect"]["pb"] = 2

    def counter(d):
        d["authority"]["progression_counters"]["barbarian"]["rages"][2][1] = 4

    def slots(d):
        d["builds"]["vectors"][4]["levels"][4]["expect"]["slots"] = [4, 3]

    def subclass(d):
        d["options"]["subclasses_l3"]["classes.rogue"] = "classes.rogue.assassin"

    def deferral(d):
        for row in d["matrix"]["rows"]:
            if row["record"] == "classes.paladin.spellcasting":
                row["milestone"] = "M2"

    def fixture(d):
        d["turns"]["fixtures"]["fx_fighter3"]["hp"]["max"] = 29

    def level(d):
        next(row for row in d["matrix"]["rows"] if row["record"] == "classes.barbarian.danger_sense")["level"] = 3

    def reviewed(d):
        d["reviewed_levels"][("classes.rogue", 3)] = None

    def status(d):
        d["builds"]["vectors"][2]["today"]["executed_despite_listing"]["classes.rogue.uncanny_dodge"] = (
            "src/afterworlds/pipeline/rpg/defense.py:121#classes.rogue.uncanny_dodge")

    def triage(d):
        d["triage"]["classes.paladin.spellcasting"]["scope"] = "M2"

    def split_row(d):  # only the first row of a split record disagrees with turns
        rows = [row for row in d["matrix"]["rows"] if row["record"] == "classes.paladin.spellcasting"]
        rows[0]["c27"]["typed"] = ["spellcasting"]
        rows[0]["play"]["status"] = "evidence"
        d["turns"]["vectors"][0].setdefault("c27", []).append("classes.paladin.spellcasting/spellcasting")

    def companion(d):
        d["route"]["party"][1]["directed_by"] = "sojourner"

    def base(d):
        d["base_permalink"] = "98469acf" + d["base_permalink"][8:]

    def ruling(d):
        d["texts"]["turns/README.md"] += "\nParty work happens only after OD-M2-1.\n"

    def lay_on_hands(d):  # the approved decision reverted to the stale pending wording
        d["texts"]["README.md"] = d["texts"]["README.md"].replace(
            LOH, "The Lay on Hands amount entry is pending with the Owner.")

    faults = (gate, binding, pb, counter, slots, subclass, deferral, fixture, level, reviewed, status, triage,
              split_row, companion, base, ruling, lay_on_hands)
    failed = 0
    for fault in faults:
        d = copy.deepcopy(s)
        fault(d)
        new = set(run(d).mismatch) - clean
        print(f"{'ok  ' if new else 'MISS'} control {fault.__name__}: {len(new)} new mismatch(es)")
        failed += not new
    print("controls:", "all detected" if not failed else f"{failed} undetected")
    return 1 if failed else 0


def main() -> int:
    s = sources()
    if "--controls" in sys.argv:
        return controls(s)
    r = run(s)
    for line in r.mismatch:
        print("MISMATCH", line)
    for line in r.notes:
        print("NOTE    ", line)
    print("agree:", ", ".join(f"{k} {v}" for k, v in r.agree.items()))
    print(f"{len(r.mismatch)} mismatch(es), {len(r.notes)} note(s)")
    return 1 if r.mismatch else 0


if __name__ == "__main__":
    raise SystemExit(main())
