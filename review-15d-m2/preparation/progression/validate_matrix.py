"""Read-only, offline validator for matrix.json against this checkout.

Checks schema and status fields, SRD anchors and the six class tables, C27
entitlements and typed components at levels 1-5, today's advancement verdicts,
code-path anchors (by symbol membership, not line), cited test files, inventory
ids and coverage, the feat-order invariant and the level-4 feat offer. Exits 1
on any mismatch. Writes nothing.

Run from the repository root:
    python review-15d-m2/preparation/progression/validate_matrix.py
"""

from __future__ import annotations

import importlib
import inspect
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

import afterworlds  # noqa: E402

assert Path(afterworlds.__file__).resolve().is_relative_to(ROOT / "src"), (
    "afterworlds must import from this checkout's src/"
)

from afterworlds.ingestion.mechanical.representation import DieSize  # noqa: E402
from afterworlds.models.dnd5e_state import OriginSelection  # noqa: E402
from afterworlds.pipeline.rpg import advancement, feat_legality  # noqa: E402
from tests.services.dnd5e_state.builders import legal_character, real_index  # noqa: E402

SRD = ROOT / "docs/sources/community/dnd-5e-srd-markdown"
INVENTORY = ROOT / "docs/architecture/issue-15d-srd-inventory/inventory.json"
CLASSES = {
    "classes.barbarian": DieSize.D12,
    "classes.fighter": DieSize.D10,
    "classes.monk": DieSize.D8,
    "classes.paladin": DieSize.D10,
    "classes.ranger": DieSize.D10,
    "classes.rogue": DieSize.D8,
}
KINDS = {
    "core_trait", "feature", "caster_feature", "column", "subclass_choice",
    "subclass_feature", "feat_choice", "choice_option", "species_at_level",
    "multiclass_entry",
}
STATUS_FIELDS = {
    "evidence": "tests", "guard": "refusal", "gap": "missing",
    "unknown": "question", "n/a": "why",
}
ID = re.compile(r"^m2p\.(barbarian|fighter|monk|paladin|ranger|rogue|cross)\.(\d|[a-z_0-9]+)")

problems: list[str] = []


def bad(msg: str) -> None:
    problems.append(msg)


def srd_line(file: str, line: int) -> str:
    lines = (SRD / file).read_text(encoding="utf-8").splitlines()
    return lines[line - 1] if 0 < line <= len(lines) else ""


def check_anchor(where: str, anchor: list) -> None:
    file, line, text = anchor
    if text not in srd_line(file, line):
        bad(f"{where}: {file}:{line} does not contain {text!r} (has {srd_line(file, line)!r})")


def table_rows(anchor: list) -> list[list[str]]:
    lines = (SRD / anchor[0]).read_text(encoding="utf-8").splitlines()[anchor[1]:]
    body = "\n".join(lines)
    body = body[: body.index("</table>")]
    body = body[body.index("<tbody>"):]
    rows = re.findall(r"<tr>(.*?)</tr>", body, re.S)
    return [re.findall(r"<td[^>]*>(.*?)</td>", r, re.S) for r in rows[:5]]


def check_schema(m: dict) -> None:
    seen = set()
    for r in m["rows"]:
        rid = r.get("id", "?")
        if rid in seen:
            bad(f"{rid}: duplicate id")
        seen.add(rid)
        if not ID.match(rid):
            bad(f"{rid}: id pattern")
        if r.get("kind") not in KINDS:
            bad(f"{rid}: kind {r.get('kind')!r}")
        if r.get("milestone") not in {"M2", "M3", "M4"}:
            bad(f"{rid}: milestone")
        for surface in ("creation", "advance", "play"):
            cell = r.get(surface)
            if not isinstance(cell, dict) or cell.get("status") not in STATUS_FIELDS:
                bad(f"{rid}.{surface}: status")
                continue
            need = STATUS_FIELDS[cell["status"]]
            if not cell.get(need):
                bad(f"{rid}.{surface}: status {cell['status']} needs {need!r}")
            if cell["status"] == "guard" and not cell.get("by"):
                bad(f"{rid}.{surface}: guard needs 'by'")
        # blocks_martial: would leaving this row at its milestone block a martial
        # build once every M2 row is delivered? A deferral may never say yes.
        if r["milestone"] != "M2":
            if r.get("blocks_martial") is not False or not r.get("deferral"):
                bad(f"{rid}: a deferral needs blocks_martial false and a deferral note")
        c = r.get("controls", {})
        if r["milestone"] == "M2" and r["kind"] != "column" and not ({"positive", "refusal"} <= c.keys()):
            if not r["id"].startswith("m2p.cross."):
                bad(f"{rid}: M2 row needs positive and refusal controls")
        for name, ctl in c.items():
            if not {"given", "act", "expect"} <= ctl.keys():
                bad(f"{rid}.controls.{name}: given/act/expect")
    for cls in CLASSES:
        for lvl in range(1, 6):
            if not any(r["class"] == cls and r["level"] == lvl for r in m["rows"]):
                bad(f"{cls} level {lvl}: no row")


def check_sources(m: dict) -> None:
    for cls, t in m["tables"].items():
        check_anchor(f"tables.{cls}", t["anchor"])
        got = table_rows(t["anchor"])
        if got != t["rows"]:
            bad(f"tables.{cls}: transcription differs from classes.md\n  srd  {got}\n  json {t['rows']}")
    for r in m["rows"]:
        check_anchor(r["id"], r["srd"])
    fa = m["feat_alternatives"]
    check_anchor("feat_alternatives.rule", fa["rule"])
    check_anchor("feat_alternatives.category_rule", fa["category_rule"])


def stated(index, cls: str, level: int) -> set[tuple[str, object]]:
    return {(e.entitlement_key, e.quantity) for e in index.progression(cls) if e.level == level}


def typed_components(index, key: str) -> list[str]:
    rec = index.record(key)
    # ProgressionEntryFact only says the feature is gained; it types no rule.
    if rec is None:
        return ["<missing record>"]
    return sorted(
        c.semantic_key for c in rec.components
        if any(type(f.fact).__name__ != "ProgressionEntryFact" for f in c.facts)
    )


def check_c27(m: dict, index) -> None:
    b = m["binding"]
    if str(index.binding.mechanical_projection_uuid) != b["projection_uuid"]:
        bad(f"projection {index.binding.mechanical_projection_uuid} != {b['projection_uuid']}")
    for cls in CLASSES:
        for lvl in range(1, 6):
            truth = stated(index, cls, lvl)
            rows = [r for r in m["rows"] if r["class"] == cls and r["level"] == lvl]
            claimed = {(k, q) for r in rows for k, q in r["c27"]["entitlements"]}
            for e in sorted(truth - claimed, key=str):
                bad(f"{cls}@{lvl}: C27 entitlement {e} unmapped")
            for e in sorted(claimed - truth, key=str):
                bad(f"{cls}@{lvl}: matrix entitlement {e} not stated on C27")
    for r in m["rows"]:
        want = r["c27"]["typed"]
        if want is None or not r.get("record"):
            continue
        got = typed_components(index, r["record"])
        if got != sorted(want):
            bad(f"{r['id']}: typed components {got} != {sorted(want)}")


# Table column index -> C27 entitlement key stating the same number.
COLUMNS = {
    "classes.barbarian": {3: "rages", 5: "weapon_mastery"},
    "classes.fighter": {3: "second_wind", 4: "weapon_mastery"},
    "classes.monk": {4: "focus_points"},
    "classes.paladin": {3: "channel_divinity", 4: "prepared_spells"},
    "classes.ranger": {3: "favored_enemy", 4: "prepared_spells"},
    "classes.rogue": {},
}
SLOT_COLUMNS = {"classes.paladin": 5, "classes.ranger": 5}


def check_table_vs_c27(m: dict, index) -> None:
    for cls, cols in COLUMNS.items():
        rows = m["tables"][cls]["rows"]
        for lvl in range(1, 6):
            q = {k: v for k, v in stated(index, cls, lvl) if v is not None}
            for col, key in cols.items():
                cell = rows[lvl - 1][col]
                want = None if cell == "—" else int(cell)
                if q.get(key) != want:
                    bad(f"{cls}@{lvl}: table column {key}={cell} but C27 states {q.get(key)}")
            if cls in SLOT_COLUMNS:
                first = SLOT_COLUMNS[cls]
                table = {
                    s + 1: int(c) for s, c in enumerate(rows[lvl - 1][first:]) if c != "—"
                }
                c27 = {
                    r.slot_level: r.slots for r in index.slot_progression(cls)
                    if r.character_level == lvl
                }
                if table != c27:
                    bad(f"{cls}@{lvl}: table slots {table} but C27 slot_progression {c27}")


def check_chronology(m: dict, index) -> None:
    ch = m["chronology"]
    reach = {}
    elf = {}
    for cls, die in CLASSES.items():
        top = 1
        while top < 5 and m["levels"][cls][str(top + 1)] == "admitted":
            top += 1
        reach[cls] = top
        elf[cls] = {}
        for lvl in range(2, 6):
            state = legal_character(index, cls, lvl - 1, hit_die=die)
            elf[cls][str(lvl)] = "refused" if advancement.gain_refusal(index, state, cls) else "admitted"
    if ch["reachable_from_level_1"] != reach:
        bad(f"chronology.reachable_from_level_1 {ch['reachable_from_level_1']} != {reach}")
    if ch["as_built_elf"] != elf:
        bad(f"chronology.as_built_elf {ch['as_built_elf']} != {elf}")
    human = OriginSelection(record_key="character_origins.human")
    for cls in ("classes.fighter", "classes.rogue"):
        state = legal_character(index, cls, 4, hit_die=CLASSES[cls]).model_copy(update={"species": human})
        if state.classes[0].subclass_record_key is not None:
            bad(f"C2 probe: builder {cls}@4 already holds a subclass")
        if advancement.gain_refusal(index, state, cls) is not None:
            bad(f"C2: gain_refusal now refuses {cls} 4->5 with no subclass; update C2")
        if not advancement.eligibility_failures(index, state):
            bad(f"C2: setup no longer refuses {cls}@4 with no subclass")
        if not feat_legality.choices(index, state):
            bad(f"C1: {cls}@4 has no open feat choice; C1's premise changed")
    from afterworlds.services import rpg_sheet

    src = inspect.getsource(rpg_sheet._blocking)
    if "feat_legality.choices" not in src:
        bad("C1: rpg_sheet._blocking no longer refuses on open feat choices")
    if "subclass" in src:
        bad("C2: rpg_sheet._blocking now mentions subclass; recheck C2")
    if "not in before" not in inspect.getsource(advancement.eligibility_revision_failures):
        bad("C2: eligibility_revision_failures no longer excludes a stored sheet's own subclass fault")
    if "Level {level} in this class adds a choice of" not in inspect.getsource(advancement.gain_refusal):
        bad("C5: the known-count refusal text changed; the allowlist-text check may no longer discriminate")
    for cls, lvl in (("classes.barbarian", 4), ("classes.fighter", 4)):
        state = legal_character(index, cls, lvl - 1, hit_die=CLASSES[cls]).model_copy(update={"species": human})
        text = advancement.gain_refusal(index, state, cls) or ""
        if not text.startswith(f"Level {lvl} in this class brings"):
            bad(f"C5: {cls} {lvl} refusal is not the allowlist text: {text!r}")


def check_levels(m: dict, index) -> None:
    for cls, die in CLASSES.items():
        for lvl in range(2, 6):
            state = legal_character(index, cls, lvl - 1, hit_die=die)
            human = state.model_copy(update={"species": OriginSelection(record_key="character_origins.human")})
            verdict = "refused" if advancement.gain_refusal(index, human, cls) else "admitted"
            if m["levels"][cls][str(lvl)] != verdict:
                bad(f"levels.{cls}.{lvl}: {m['levels'][cls][str(lvl)]} but gain_refusal says {verdict}")
            if (verdict == "admitted") != ((cls, lvl) in advancement.REVIEWED_LEVELS):
                bad(f"levels.{cls}.{lvl}: verdict disagrees with REVIEWED_LEVELS")


def check_paths(m: dict) -> None:
    for r in m["rows"]:
        for p in r.get("paths", []):
            where = f"{r['id']}: {p['module']}.{p['symbol']}"
            try:
                obj = getattr(importlib.import_module(p["module"]), p["symbol"])
            except (ImportError, AttributeError) as exc:
                bad(f"{where}: {exc}")
                continue
            if "contains" not in p:
                continue
            want = p["contains"]
            want = tuple(want) if isinstance(want, list) else want
            if callable(obj):
                ok = isinstance(want, str) and want in inspect.getsource(obj)
            elif isinstance(obj, str):
                ok = want in obj
            else:  # a mapping/set, or a tuple of rows (REST_OPTIONS)
                ok = want in obj or any(isinstance(x, tuple) and want in x for x in obj)
            if not ok:
                bad(f"{where} does not contain {want!r}")
        for surface in ("creation", "advance", "play"):
            cell = r[surface]
            # A cited test must name what the row is about, not merely exist.
            # Default: the full record key or the class key; anything looser
            # must be stated as an explicit witness.
            tokens = cell.get("witness") or [
                t for t in (r.get("record"), r["class"]) if t and t != "*"
            ]
            for test in cell.get("tests", []):
                path = ROOT / test
                if not path.is_file():
                    bad(f"{r['id']}.{surface}: test file {test} missing")
                elif not any(t in path.read_text(encoding="utf-8") for t in tokens):
                    bad(f"{r['id']}.{surface}: {test} mentions none of {tokens}")


def check_inventory(m: dict) -> None:
    rows = json.loads(INVENTORY.read_text(encoding="utf-8"))["rows"]
    by_id = {x["id"]: x for x in rows}
    cited = {i for r in m["rows"] for i in r["inventory"]}
    for i in sorted(cited - by_id.keys()):
        bad(f"inventory id {i} not in inventory.json")
    covered_records = {by_id[i]["record"] for i in cited if i in by_id}
    level = re.compile(r"Level (\d+):")
    for x in rows:
        rec = x.get("record") or ""
        if not any(rec == c or rec.startswith(c + ".") for c in CLASSES):
            continue
        hit = level.search(x["anchor"]["heading"])
        if hit and int(hit.group(1)) <= 5 and x["id"] not in cited and rec not in covered_records:
            bad(f"inventory row {x['id']} ({x['anchor']['source']}) not covered")


def check_feats(m: dict, index) -> None:
    for cls in CLASSES:
        feat_levels = [
            e.level for e in index.progression(cls) if e.level <= 5
            for c in (index.record(e.entitlement_key).components if index.record(e.entitlement_key) else ())
            for f in c.facts if type(f.fact).__name__ == "FeatChoiceFact"
        ]
        if feat_levels != [4]:
            bad(f"{cls}: level-gained feat choices at <=5 are {feat_levels}, matrix F2 assumes [4]")
    for k in ("feats.archery", "feats.defense", "feats.great_weapon_fighting", "feats.two_weapon_fighting"):
        kinds = {type(f.fact).__name__ for c in index.record(k).components for f in c.facts}
        if "FightingStyleFeatFact" not in kinds or "AbilityIncreaseChoiceFact" in kinds:
            bad(f"{k}: F2 assumes a style feat with no ability increase ({sorted(kinds)})")
    want = m["feat_alternatives"]["offered_today_builder_sage"]
    for cls, die in CLASSES.items():
        state = legal_character(index, cls, 4, hit_die=die)
        asked = [c for c in feat_legality.choices(index, state) if "ability_score_improvement" in str(c.source)]
        got = sorted(o.key.rsplit(":", 1)[-1] for c in asked for o in c.options)
        if got != want:
            bad(f"offered_today {cls}@4: {got} != {want}")


def main() -> int:
    m = json.loads((HERE / "matrix.json").read_text(encoding="utf-8"))
    index = real_index()
    for step in (check_schema, check_sources, check_inventory, check_paths):
        step(m)
    for step in (check_c27, check_table_vs_c27, check_levels, check_chronology, check_feats):
        step(m, index)
    for p in problems:
        print("DRIFT", p)
    n = len(m["rows"])
    print(f"{'FAIL' if problems else 'OK'}: {n} rows, {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
