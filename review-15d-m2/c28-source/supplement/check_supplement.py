"""CRD Issue 15d (#231) M2 -- check the C28 source supplement.

REVIEW MATERIAL ONLY. Standard library and local ``git``; no network; writes
only ``check.json`` beside itself. From the checkout root:

    python -I review-15d-m2/c28-source/supplement/check_supplement.py

Exits 0 only when:

* the pins hold (C27 oracle, SRD files, triage/coverage/findings, and the
  original ``c28-source.json`` and ``dispositions.json``, which must be
  unchanged) and ``derive_supplement.py`` regenerates ``supplement.json``;
* each of the original 34 ``open_not_proposed`` components has exactly one
  row closing it; a row on a component the original already disposed names
  the disposition it supersedes; no row repeats an original extraction row;
* every quote is the source line, every clause is markup-free and in its
  quote, every parameter's evidence is quoted and fixes its value, and every
  exception's evidence is quoted;
* every row's disposition carries the proof its kind needs, and every proof
  executes: C27 facts and relationships match, prose-bound and admission
  claims hold, absent families are absent, runtime quotes are in the pinned
  commit, authority quotes and JSON paths are in the pinned files, the
  Draconic Ancestors table matches the typed resistances;
* every ``auto`` entry's mechanism holds, and every M2-triage component
  outside the original denominator is a row, an ``auto`` entry or listed as
  ``unreviewed``;
* each seeded mutation is refused by the check named for it.
"""

# ruff: noqa: E501 -- long lines are verbatim SRD text and pinned paths.
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PLAIN_BAD = re.compile(r"[*_\[\]�]")
NEEDS = {
    "new_fact": ("prose_bound", "admission"),
    "existing": ("facts", "relationships"),
    "runtime_only": ("runtime", "gamemaster"),
    "out": ("authority", "json", "no_mechanical_clause"),
}


def load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


DS = load("derive_supplement", HERE / "derive_supplement.py")
CHK = load("check_c28_source", HERE.parent / "check_c28_source.py")
CHK.WORDS.update({"three": 3, "fifty": 50})
CHK.NEGATION = (*CHK.NEGATION, "Don't")


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def key(r: dict[str, Any]) -> str:
    return f"{r['record_key']}/{r['component_key']}"


class Ctx:
    def __init__(self) -> None:
        self.oracle = json.loads((REPO / DS.D.ORACLE).read_text(encoding="utf-8"))
        rep = self.oracle["representation"]
        self.comps = {
            f"{c['record_key']}/{c['semantic_key']}": c for c in rep["components"]
        }
        self.span_len = {
            s["span_id"]: s["char_end"] - s["char_start"] for s in self.oracle["spans"]
        }
        self.bound: dict[str, list[str]] = {}
        for b in rep["prose_bindings"]:
            self.bound.setdefault(f"{b['record_key']}/{b['component_key']}", []).append(
                b["span_id"]
            )
        self.claimed = {
            p["span_id"] for p in rep["provenance"] if p["target_kind"] == "fact"
        }
        self.rels = rep["relationships"]
        self.families = {f["family"] for c in rep["components"] for f in all_facts(c)}
        self.text = {
            f: (REPO / DS.D.SOURCES / f).read_text(encoding="utf-8").splitlines()
            for f in DS.FILES
        }
        self.runtime: dict[str, str] = {}

    def at_commit(self, path: str) -> str:
        if path not in self.runtime:
            self.runtime[path] = DS.git_text(path)
        return self.runtime[path]

    def open_spans(self, k: str) -> list[str]:
        return [
            s
            for s in self.bound.get(k, [])
            if self.span_len[s] > DS.HEADING_MAX and s not in self.claimed
        ]


def all_facts(c: dict[str, Any]) -> list[dict[str, Any]]:
    return [*c["facts"], *(f for o in c["options"] for f in o["facts"])]


def match(exp: Any, act: Any) -> bool:
    if isinstance(exp, dict):
        return isinstance(act, dict) and all(
            match(v, act.get(k)) for k, v in exp.items()
        )
    if isinstance(exp, list) and exp and isinstance(exp[0], dict):
        return isinstance(act, list) and all(any(match(e, a) for a in act) for e in exp)
    return bool(exp == act)


def dig(x: Any, path: list[Any]) -> Any:
    for p in path:
        x = x[p] if isinstance(x, list) else x.get(p)
    return x


def check(
    data: dict[str, Any], ctx: Ctx, fresh: dict[str, Any] | None
) -> dict[str, list[str]]:
    failures: dict[str, list[str]] = {}

    def fail(name: str, what: str) -> None:
        failures.setdefault(name, []).append(what)

    for rel, digest in data["pins"].items():
        if sha(REPO / rel) != digest:
            fail("pins", rel)
    if fresh is not None and json.loads(json.dumps(fresh)) != json.loads(
        json.dumps({k: data[k] for k in fresh})
    ):
        fail("regenerates", "derive_supplement.py output differs from supplement.json")
    original = json.loads((REPO / DS.ORIGINAL[0]).read_text(encoding="utf-8"))
    disp = json.loads((REPO / DS.ORIGINAL[1]).read_text(encoding="utf-8"))["components"]
    orig_rows = {key(r) for r in original["rows"]}
    rows = data["rows"]
    keys = [key(r) for r in rows]
    for k in {k for k in keys if keys.count(k) > 1}:
        fail("unique_row", k)
    opens = {k for k, v in disp.items() if v["disposition"] == "open_not_proposed"}
    closing = [key(r) for r in rows if r["closes"] == DS.OPEN]
    if sorted(closing) != sorted(opens):
        fail(
            "opens_closed",
            f"missing {sorted(opens - set(closing))} extra {sorted(set(closing) - opens)}",
        )
    for r in rows:
        k = key(r)
        if k in orig_rows:
            fail("repeats_original_row", k)
        was = disp.get(k, {}).get("disposition")
        ok = (r["closes"] == DS.OPEN and was == "open_not_proposed") or r[
            "supersedes"
        ] == was
        if not ok:
            fail(
                "supersedes",
                f"{k}: original {was!r}, row supersedes {r['supersedes']!r}",
            )
        sources = [s for s in [r.get("source"), *r.get("more_sources", [])] if s]
        quotes = [s["quote"] for s in sources] + [
            c["cell"] for row in r.get("table_sources", []) for c in row
        ]
        if not sources:
            fail("has_sources", k)
        for s in sources:
            lines = ctx.text[s["file"]]
            if lines[s["line"] - 1] != s["quote"] or s["clause"] not in s["quote"]:
                fail("quote", f"{k}:{s['line']}")
            if PLAIN_BAD.search(s["clause"]):
                fail("clause_plain", f"{k}:{s['line']}")
        for row in r.get("table_sources", []):
            for c in row:
                if (
                    ctx.text[r["where"]["file"]][c["line"] - 1].strip()
                    != f"<td>{c['cell']}</td>"
                ):
                    fail("table_quote", f"{k}:{c['line']}")
        every = " ".join(quotes)
        for p in r["parameters"]:
            if p["evidence"] not in every or not CHK.value_fixed_by(p):
                fail("parameter", f"{k}:{p['name']}")
        for x in r["exceptions"]:
            if x["evidence"] not in every:
                fail("exception", k)
        proof = r["proof"]
        if not any(n in proof for n in NEEDS[r["disposition"]]):
            fail(
                "disposition_proof",
                f"{k}: {r['disposition']} needs one of {NEEDS[r['disposition']]}",
            )
        if (
            r["disposition"] == "new_fact"
            and "admission" in proof
            and not (r["exceptions"] or "no_family_like" in proof)
        ):
            fail(
                "disposition_proof",
                f"{k}: an admitted component's missing clause must be named",
            )
        prove(r, k, proof, ctx, fail)
    check_auto(data, ctx, set(keys), orig_rows | set(disp), fail)
    return failures


def prove(
    r: dict[str, Any],
    k: str,
    proof: dict[str, Any],
    ctx: Ctx,
    fail: Callable[[str, str], None],
) -> None:
    c = ctx.comps.get(k)
    if c is None:
        fail("component", k)
        return
    if proof.get("prose_bound") and (c["handling"] != "prose_bound" or all_facts(c)):
        fail("proof_prose_bound", k)
    if proof.get("admission") and (c["handling"] != "mixed" or ctx.open_spans(k)):
        fail("proof_admission", k)
    for f in proof.get("facts", []):
        comp = ctx.comps.get(f.get("component", k))
        if comp is None or not any(
            x["family"] == f["family"] and match(f["fields"], x)
            for x in all_facts(comp)
        ):
            fail("proof_facts", f"{k}: {f}")
    for rel in proof.get("relationships", []):
        have = {
            x["target_record_key"]
            for x in ctx.rels
            if x["kind"] == rel["kind"] and x["source_record_key"] == rel["source"]
        }
        if not have or not set(rel["includes"]) <= have:
            fail("proof_relationships", k)
    if "no_family_like" in proof and any(
        re.search(proof["no_family_like"], f) for f in ctx.families
    ):
        fail("proof_no_family", f"{k}: {proof['no_family_like']}")
    if "lead_family" in proof and proof["lead_family"] not in ctx.families:
        fail("proof_lead_family", k)
    for q in proof.get("runtime", []):
        try:
            if q["quote"] not in ctx.at_commit(q["file"]):
                fail("proof_runtime", f"{k}: {q['file']}")
        except subprocess.CalledProcessError:
            fail("proof_runtime", f"{k}: {q['file']} absent at commit")
    if "runtime_absent" in proof:
        ra = proof["runtime_absent"]
        hits = subprocess.run(
            ["git", "grep", "-l", ra["pattern"], DS.RUNTIME_COMMIT, "--", "src/*.py"],
            cwd=REPO,
            capture_output=True,
            text=True,
        ).stdout.split()
        found = {h.split(":", 1)[1] for h in hits}
        if not found or not found <= set(ra["only_in"]):
            fail("proof_runtime_absent", f"{k}: {sorted(found)}")
    if "gamemaster" in proof and not any(
        proof["gamemaster"] in s["clause"]
        for s in [r["source"], *r.get("more_sources", [])]
    ):
        fail("proof_gamemaster", k)
    for a in proof.get("authority", []):
        if a["quote"] not in (REPO / a["file"]).read_text(encoding="utf-8"):
            fail("proof_authority", f"{k}: {a['file']}")
    for j in proof.get("json", []):
        if (
            dig(json.loads((REPO / j["file"]).read_text(encoding="utf-8")), j["path"])
            != j["equals"]
        ):
            fail("proof_json", k)
    if "table_matches_facts" in proof:
        t = proof["table_matches_facts"]
        pairs = {}
        for row in r.get("table_sources", []):
            cells = [x["cell"] for x in row]
            for i in range(0, len(cells), 2):
                pairs[cells[i].lower()] = cells[i + 1].lower()
        typed = {
            dig(f, t["option_path"]): f[t["value_field"]]
            for f in all_facts(ctx.comps[t["component"]])
            if f["family"] == t["family"]
        }
        if not pairs or pairs != typed:
            fail("proof_table", f"{k}: {pairs} vs {typed}")
    if "referenced_by" in proof:
        ref = proof["referenced_by"]
        targets = {
            json.dumps(dig(f, ref["path"]), sort_keys=True)
            for f in all_facts(ctx.comps[ref["component"]])
        }
        want = json.dumps(
            {"component_key": r["component_key"], "record_key": r["record_key"]},
            sort_keys=True,
        )
        if targets != {want} or c["options"]:
            fail("proof_referenced_by", k)


def mechanism_holds(a: dict[str, Any], ctx: Ctx, hand: set[str]) -> bool:
    k, m = a["key"], a["mechanism"]
    c = ctx.comps[k]
    spans = ctx.open_spans(k)
    if m == "structured":
        return bool(c["handling"] == "structured")
    if m == "typed_mixed_admission":
        return c["handling"] == "mixed" and not spans
    if m == "shared_span_hand_row":
        covered = all(
            any(s in ctx.bound.get(h, []) for h in a["covered_by"]) for s in spans
        )
        return (
            c["handling"] == "mixed"
            and bool(spans)
            and covered
            and set(a["covered_by"]) <= hand
        )
    if m == "governing_tuple":
        return a["evidence"]["quote"] in ctx.at_commit(a["evidence"]["file"])
    return False


def check_auto(
    data: dict[str, Any],
    ctx: Ctx,
    hand: set[str],
    done: set[str],
    fail: Callable[[str, str], None],
) -> None:
    for a in data["auto"]:
        if not mechanism_holds(a, ctx, hand):
            fail("auto_mechanism", f"{a['key']}: {a['mechanism']}")
    tri = json.loads((REPO / DS.TRIAGE).read_text(encoding="utf-8"))
    kind = {
        r["semantic_key"]: r["kind"] for r in ctx.oracle["representation"]["records"]
    }
    listed = (
        hand | {a["key"] for a in data["auto"]} | {u["key"] for u in data["unreviewed"]}
    )
    for k, c in ctx.comps.items():
        if k in done or c["record_key"].startswith("classes."):
            continue
        rule = DS.first_rule(tri["rules"], kind, c["record_key"], c["semantic_key"])
        if rule and rule["scope"] in ("M2", "split") and k not in listed:
            fail("triage_complete", k)


Mutation = Callable[[dict[str, Any]], None]


def mutations() -> dict[str, tuple[str, Mutation]]:
    def row(d: dict[str, Any], k: str) -> dict[str, Any]:
        return next(r for r in d["rows"] if key(r) == k)

    bwm = "classes.barbarian.weapon_mastery/weapon_mastery"
    return {
        "open_row_dropped": (
            "opens_closed",
            lambda d: d["rows"].remove(row(d, "glossary.hide/discern_sight")),
        ),
        "swap_fact_misread": (
            "proof_facts",
            lambda d: row(d, bwm)["proof"]["facts"][0]["fields"]["rest_swap"].update(
                change="any"
            ),
        ),
        "swap_param_misread": (
            "parameter",
            lambda d: next(
                p for p in row(d, bwm)["parameters"] if p["name"] == "kinds_of_weapons"
            ).update(value=3),
        ),
        "runtime_quote_edited": (
            "proof_runtime",
            lambda d: row(d, "feats.skilled/repeatable")["proof"]["runtime"][0].update(
                quote="repeatable is True"
            ),
        ),
        "runtime_absent_widened": (
            "proof_runtime_absent",
            lambda d: row(d, bwm)["proof"]["runtime_absent"].update(
                pattern="weapon_mastery"
            ),
        ),
        "authority_quote_edited": (
            "proof_authority",
            lambda d: row(d, "equipment.tools/craft")["proof"]["authority"][0].update(
                quote="crafting is M2"
            ),
        ),
        "prose_bound_on_typed": (
            "proof_prose_bound",
            lambda d: row(d, "classes.fighter/core_traits")["proof"].update(
                prose_bound=True
            ),
        ),
        "family_said_absent": (
            "proof_no_family",
            lambda d: row(d, "glossary.bright_light/bright_light")["proof"].update(
                no_family_like="advantage"
            ),
        ),
        "table_pair_swapped": (
            "proof_table",
            lambda d: row(d, "character_origins.dragonborn/draconic_ancestry")[
                "table_sources"
            ][0][1].update(cell="Fire"),
        ),
        "existing_without_fact": (
            "disposition_proof",
            lambda d: row(d, "equipment.tools/variants")["proof"].pop("facts"),
        ),
        "supersedes_dropped": (
            "supersedes",
            lambda d: row(d, "glossary.grappled/attacks_affected").update(
                supersedes=None
            ),
        ),
        "clause_with_markup": (
            "clause_plain",
            lambda d: row(d, "equipment.adventuring_gear.bell/bell")["source"].update(
                clause="_Bell"
            ),
        ),
        "quote_edited": (
            "quote",
            lambda d: row(d, "equipment.adventuring_gear.rope/rope")["source"].update(
                quote="x"
            ),
        ),
        "auto_mechanism_lie": (
            "auto_mechanism",
            lambda d: next(
                a for a in d["auto"] if a["mechanism"] == "structured"
            ).update(key="glossary.search/search_skills"),
        ),
        "unreviewed_hidden": ("triage_complete", lambda d: d["unreviewed"].pop()),
        "json_path_wrong": (
            "proof_json",
            lambda d: row(
                d,
                "character_creation.starting_at_higher_levels/creating_your_character",
            )["proof"]["json"][0].update(equals=["open", "M2", 3, []]),
        ),
    }


def main() -> None:
    data = json.loads((HERE / "supplement.json").read_text(encoding="utf-8"))
    ctx = Ctx()
    result = check(data, ctx, DS.derive())
    refused: dict[str, bool] = {}
    for name, (expected, edit) in mutations().items() if not result else ():
        d = copy.deepcopy(data)
        edit(d)
        refused[name] = expected in check(d, ctx, None)
    ok = not result and bool(refused) and all(refused.values())
    c: dict[str, int] = {}
    for r in data["rows"]:
        c[f"{r['closes']}:{r['disposition']}"] = (
            c.get(f"{r['closes']}:{r['disposition']}", 0) + 1
        )
    out = {
        "status": "pass" if ok else "fail",
        "failures": result,
        "rows": len(data["rows"]),
        "by_closes_and_disposition": dict(sorted(c.items())),
        "auto": len(data["auto"]),
        "unreviewed": len(data["unreviewed"]),
        "mutations_refused": refused,
    }
    (HERE / "check.json").write_text(
        json.dumps(out, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    print(
        json.dumps({k: v for k, v in out.items() if k != "mutations_refused"}, indent=1)
    )
    print(
        sum(refused.values()),
        "of",
        len(refused),
        "mutations refused;",
        [n for n, v in refused.items() if not v] or "none unrefused",
    )
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
