"""Read-only, offline M2 preparation tool for CRD Issue 15d (#231).

    python review-15d-m2/preparation/verification/m2_prep.py check
    python review-15d-m2/preparation/verification/m2_prep.py gaps
    python review-15d-m2/preparation/verification/m2_prep.py select --area rogue [--area ...]
    python review-15d-m2/preparation/verification/m2_prep.py select --changed src/afterworlds/pipeline/rpg/rest.py
    python review-15d-m2/preparation/verification/m2_prep.py select --from-git --list
    python review-15d-m2/preparation/verification/m2_prep.py budget

Run from the repository root. Reads the working tree, the inventory,
m2_areas.json and the immutable CI outcome files it pins; read-only git
queries only; writes nothing, runs no test, needs no network. A selection is a
list of candidates to run, never a gate: CI on the final head is the gate.
Durations are CI-measured node seconds (setup + call + teardown) at the pinned
base; a test file edited since then keeps the base's seconds (marked), a new
one is unmeasured (counted, not guessed).
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from functools import cache
from pathlib import Path

ROOT = Path.cwd()
HERE = Path(__file__).resolve().parent
AREAS = json.loads((HERE / "m2_areas.json").read_text(encoding="utf-8"))
PINS = AREAS["pins"]
sys.dont_write_bytecode = True  # no __pycache__ in scripts/ or here
sys.path.insert(0, str(ROOT / "scripts"))
import ci_test_shards as shards_mod  # noqa: E402  (read-only reuse)

LEVEL = re.compile(r"Level (\d+):")
SPELL_ROW = re.compile(r"/(spell_list|cantrips|level_\d_spells)$")
STORE_MARK = shards_mod.STORE_MARK


# ---------------------------------------------------------------- inputs
def inventory() -> dict:
    return json.loads((ROOT / PINS["inventory"]).read_text(encoding="utf-8"))


@cache
def evidence(which: str = "primary") -> dict[str, dict]:
    """Shard index -> outcome file, refusing a mixed, partial or foreign set."""
    pin = PINS["evidence"][which]
    files = sorted((ROOT / pin["dir"]).glob("coverage-shard-*/outcomes-shard-*.json"))
    out = {}
    for f in files:
        d = json.loads(f.read_text(encoding="utf-8"))
        st = d["stamp"]
        if st["run_id"] != pin["run"] or not st["commit"].startswith(pin["stamp_commit"]):
            raise SystemExit(f"STALE/FOREIGN evidence {f}: {st}")
        if st["shard"] in out:
            raise SystemExit(f"duplicate shard {st['shard']} in {pin['dir']}")
        out[st["shard"]] = d
    if len(out) != PINS["shards"]:
        raise SystemExit(f"{pin['dir']}: {len(out)} shards, expected {PINS['shards']}")
    return out


def durations(which: str = "primary") -> dict[str, float]:
    return {n: s for d in evidence(which).values() for n, s in d["durations"].items()}


LOCAL_SCOPE = ("src", "tests", "scripts", "frontend", "docs", ".github")


def git(*args: str) -> str:
    """A read-only git query; empty on failure."""
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False)
    return r.stdout if r.returncode == 0 else ""


@cache
def changed_since_base() -> frozenset[str]:
    """Paths under LOCAL_SCOPE that differ from the pinned base: commits,
    staged and unstaged edits, deletions, and untracked new files."""
    diff = git("diff", "--name-only", PINS["base_commit"], "--", *LOCAL_SCOPE).split()
    new = git("ls-files", "--others", "--exclude-standard", "--", *LOCAL_SCOPE).split()
    return frozenset(diff) | frozenset(new)


@cache
def test_files() -> tuple[str, ...]:
    """CI's tracked test modules plus untracked ones named like tests, so a
    new local M2 test is selectable and shows as unmeasured, not missing."""
    tracked = shards_mod.collected_files(ROOT)
    extra = [p for p in changed_since_base() if p.startswith("tests/") and p.endswith(".py")
             and p.rsplit("/", 1)[-1].startswith("test_") and (ROOT / p).is_file()]
    return tuple(sorted(set(tracked) | set(extra)))


def node_file(node: str) -> str:
    return node.split("::", 1)[0]


def node_func(node: str) -> str:
    return node.split("::")[-1].split("[", 1)[0]


# ---------------------------------------------------------------- check
LINK = re.compile(r"\]\(([^)#\s]+)(?:#L(\d+))?\)")
ROW_ID = re.compile(r"`((?:classes|feats|glossary|play|equipment|character_origins)\.[a-z0-9_.]+(?:/[a-z0-9_]+)?)`")


def doc_problems(ids: set[str]) -> list[str]:
    """This folder's Markdown: relative links resolve, #L anchors are in
    range, backticked inventory ids exist."""
    out = []
    for md in sorted(HERE.glob("*.md")):
        text = md.read_text(encoding="utf-8")
        for target, line in LINK.findall(text):
            if "://" in target:
                out.append(f"{md.name}: external link {target}")
                continue
            path = (md.parent / target).resolve()
            if not path.exists():
                out.append(f"{md.name}: broken link {target}")
            elif line and int(line) > len(path.read_text(encoding="utf-8").splitlines()):
                out.append(f"{md.name}: {target}#L{line} past end of file")
        out += [f"{md.name}: unknown inventory id {i}" for i in ROW_ID.findall(text)
                if i not in ids and not i.endswith((".md", ".py"))]
        for name, line in PLAIN.findall(text):
            if "/" in name:
                cands = [ROOT / name]
            else:
                cands = [p for base in ("src", "docs", "scripts", "frontend/src", "frontend/e2e")
                         for p in (ROOT / base).rglob(name)]
            cands = [p for p in cands if p.is_file()]
            if not cands:
                out.append(f"{md.name}: anchor {name}:{line} names no file")
            elif all(int(line) > len(p.read_text(encoding="utf-8").splitlines()) for p in cands):
                out.append(f"{md.name}: anchor {name}:{line} past end of every {name}")
    return out


PLAIN = re.compile(r"`([\w./-]+\.(?:py|md|ts|yml)):(\d+)`")


def cmd_check(_: argparse.Namespace) -> int:
    """STALE (fails): the pins no longer describe their own inputs, or the
    evidence disagrees with the base where nothing local explains it.
    DRIFT (reported, never fails): local edits since the base; their tests
    are unmeasured or measured at the base, and the run cannot vouch for them."""
    stale: list[str] = []
    drift: list[str] = []
    base = PINS["base_commit"]
    if not git("rev-parse", f"{base}^{{tree}}").startswith(PINS["base_tree"]):
        stale.append(f"base {base} is missing or its tree is not {PINS['base_tree']}")
    head = git("rev-parse", "HEAD").strip()
    changed = changed_since_base()
    if not head.startswith(base):
        drift.append(f"HEAD {head[:8]} is not the base {base}")
    if changed:
        drift.append(f"{len(changed)} paths differ from the base under {'/'.join(LOCAL_SCOPE)}: "
                     + ", ".join(sorted(changed)[:8]) + (" …" if len(changed) > 8 else ""))
    inv_header = inventory()["header"]
    for k, v in PINS["inventory_header"].items():
        if not str(inv_header.get(k, "")).startswith(v):
            stale.append(f"inventory header {k}: pinned {v}, now {inv_header.get(k)} (re-pin)")
    paths = [p for a in AREAS["areas"] for p in a["src"] + a["tests"]]
    paths += AREAS["shared"]["src"]
    fe = AREAS["frontend"]
    paths += fe["vitest"] + fe["e2e_ci"] + fe["e2e_local"]
    for p in sorted(set(paths)):
        if not (ROOT / p).is_file():
            (drift if p in changed else stale).append(f"area path missing: {p}")
    rows = inventory()["rows"]
    for a in AREAS["areas"]:
        for pre in a["rows"]:
            if not any(r["id"].startswith(pre) and r["milestone"] == "M2" for r in rows):
                stale.append(f"area {a['id']}: prefix {pre} matches no M2 row")
    # Evidence against this checkout, node by node. A difference in a file
    # changed since the base is drift; anywhere else it means stale pins.
    current = set(test_files())
    texts: dict[str, str] = {}
    for which in ("primary", "prior"):
        dur = durations(which)
        gone = []
        for node in dur:
            f = node_file(node)
            if f not in current:
                gone.append(node)
                continue
            text = texts.setdefault(f, (ROOT / f).read_text(encoding="utf-8"))
            if f"def {node_func(node)}(" not in text:
                gone.append(node)
        new = sorted(current - {node_file(n) for n in dur})
        local = [n for n in gone if node_file(n) in changed] + [f for f in new if f in changed]
        other = [n for n in gone if node_file(n) not in changed] + [f for f in new if f not in changed]
        print(f"evidence {which} run {PINS['evidence'][which]['run']}: {len(dur)} nodes; "
              f"run nodes not in checkout {len(gone)}, unmeasured test files {len(new)} "
              f"({len(local)} explained by local edits)")
        if which == "primary":
            drift += [f"changed since base: {x}" for x in local[:10]]
            stale += [f"evidence differs from checkout without a local edit: {x}" for x in other[:10]]
        else:  # the prior run only backtests the forecast; never selects
            for x in other[:5]:
                print("    prior run differs:", x)
    linked = {t for r in rows for t in (r.get("proof") or {}).get("tests", [])}
    unrun = sorted(linked - set(durations()))
    print(f"linked proof nodes: {len(linked)}; absent from run "
          f"{PINS['evidence']['primary']['run']}: {len(unrun)}")
    for n in unrun[:20]:
        (drift if node_file(n) in changed or PINS["inventory"] in changed
         else stale).append(f"linked proof not in pinned run: {n}")
    stale += doc_problems({r["id"] for r in rows})
    for d in drift:
        print("DRIFT", d)
    for s in stale:
        print("STALE", s)
    print("check:", "FAILED (stale pins or evidence)" if stale else "ok",
          f"({len(stale)} stale, {len(drift)} local drift)")
    return 1 if stale else 0


# ---------------------------------------------------------------- gaps
CLOSED = {"playable", "nonmechanical", "gm_judged"}


def area_rows(area: dict, rows: list[dict]) -> list[dict]:
    """M2 rows of the area, plus its M1 rows still open: M1 only protects
    (a guarded refusal stays open), so their playability lands here."""
    return [r for r in rows
            if (r["milestone"] == "M2" or (r["milestone"] == "M1" and r["disposition"] not in CLOSED))
            and any(r["id"].startswith(p) for p in area["rows"])]


def level_of(r: dict) -> int | None:
    m = LEVEL.search(r["anchor"]["heading"])
    return int(m.group(1)) if m else None


def cmd_gaps(ns: argparse.Namespace) -> int:
    rows = inventory()["rows"]
    m2 = [r for r in rows if r["milestone"] == "M2"]
    cap = PINS["m2_max_level"]
    if ns.rows:
        area = {a["id"]: a for a in AREAS["areas"]}[ns.rows]
        print("| id | ms | level | disposition | handling | typed facts | judgment | source |")
        print("|---|---|---|---|---|---|---|---|")
        for r in area_rows(area, rows):
            lv = level_of(r)
            if r.get("component") is None or (lv is not None and lv > cap):
                continue  # parent rows and above-scope levels
            print(f"| `{r['id']}` | {r['milestone']} | {lv if lv is not None else '-'} | {r['disposition']} | "
                  f"{r.get('handling')} | {', '.join(r.get('facts') or []) or '-'} | "
                  f"{'yes' if r.get('judgment') else '-'} | {r['anchor']['source']} |")
        return 0
    hc = Counter()
    for a in AREAS["areas"]:
        for r in area_rows(a, rows):
            if r.get("component") is not None and (level_of(r) or 0) <= cap:
                hc[(a["id"], r.get("handling"))] += 1
    print("handling of in-scope component rows (area, handling): "
          + ", ".join(f"{k[0]}/{k[1]} {v}" for k, v in sorted(hc.items(), key=str)))
    claimed: set[str] = set()
    print(f"M2 rows: {len(m2)}  {dict(Counter(r['disposition'] for r in m2))}")
    print("| area | rows | of them M1-carried | open | guarded | playable | level<=5 | level>5 | spell-list rows | with linked proof |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for a in AREAS["areas"]:
        ar = area_rows(a, rows)
        claimed |= {r["id"] for r in ar}
        dc = Counter(r["disposition"] for r in ar)
        lv = [level_of(r) for r in ar]
        print(f"| {a['id']} | {len(ar)} | {sum(r['milestone'] == 'M1' for r in ar)} | "
              f"{dc['open']} | {dc['guarded_refusal']} | "
              f"{dc['playable']} | {sum(1 for x in lv if x is not None and x <= cap)} | "
              f"{sum(1 for x in lv if x is not None and x > cap)} | "
              f"{sum(1 for r in ar if SPELL_ROW.search(r['id']))} | "
              f"{sum(1 for r in ar if r.get('proof'))} |")
    rest = [r for r in m2 if r["id"] not in claimed]
    print(f"\nM2 rows in no area: {len(rest)}  by record family: "
          f"{dict(Counter(r['id'].split('.')[0] for r in rest))}")
    over = [r["id"] for r in m2 if (level_of(r) or 0) > cap]
    print(f"M2 rows anchored above level {cap}: {len(over)} (e.g. {over[:3]})")
    guarded = [r["id"] for r in m2 if r["disposition"] == "guarded_refusal"
               and r["id"].startswith("classes.") and (level_of(r) or 0) <= cap]
    print(f"M2 class rows level<={cap} already guarded (refusal, still open): {guarded}")
    return 0


# ---------------------------------------------------------------- select
def module_of(path: str) -> str:
    """Dotted module of a repository .py path (src/ is the package root)."""
    return path.removeprefix("src/").removesuffix(".py").removesuffix("/__init__").replace("/", ".")


@cache
def module_paths() -> dict[str, str]:
    """Dotted module -> path, for every .py under src/ and tests/."""
    out = {}
    for base in ("src", "tests"):
        for p in (ROOT / base).rglob("*.py"):
            rel = p.relative_to(ROOT).as_posix()
            out[module_of(rel)] = rel
    return out


@cache
def imports_of(path: str) -> frozenset[str]:
    """Repository modules *path* imports (ast; multi-line and relative
    imports included; ``from pkg import mod`` resolves to the module)."""
    mods = module_paths()
    me = module_of(path)
    pkg = me if path.endswith("__init__.py") else me.rpartition(".")[0]
    found: set[str] = set()
    tree = ast.parse((ROOT / path).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                parts = pkg.split(".")
                parts = parts[: len(parts) - node.level + 1]
                base = ".".join([*parts, base] if base else parts)
            names = [f"{base}.{a.name}" for a in node.names] + [base]
        else:
            continue
        for n in names:
            while n and n not in mods:  # a name imported from a module
                n = n.rpartition(".")[0]
            if n:
                found.add(n)
    return frozenset(found - {me})


@cache
def reverse_imports() -> dict[str, frozenset[str]]:
    rev: dict[str, set[str]] = defaultdict(set)
    for mod, path in module_paths().items():
        for dep in imports_of(path):
            rev[dep].add(mod)
    return {k: frozenset(v) for k, v in rev.items()}


def test_importers(mods: set[str]) -> set[str]:
    """Collected test files that import any of *mods* directly."""
    current = set(test_files())
    rev = reverse_imports()
    paths = module_paths()
    return {paths[m] for x in mods for m in rev.get(x, ()) if paths[m] in current}


def cmd_select(ns: argparse.Namespace) -> int:
    rows = inventory()["rows"]
    by_id = {a["id"]: a for a in AREAS["areas"]}
    src: set[str] = set()
    explicit: set[str] = set()
    nodes: set[str] = set()
    areas = set(ns.area or [])
    wide: list[str] = []
    helpers: set[str] = set()
    changed = list(ns.changed or [])
    if ns.from_git:
        changed += sorted(changed_since_base() - set(changed))
        print(f"from git: {len(changed_since_base())} paths changed since {PINS['base_commit']}")
    for p in changed:
        if not (ROOT / p).is_file():
            wide.append(f"{p}: not in the working tree (deleted or mistyped); its importers "
                        "fail at import, so let CI decide")
        elif p.startswith("tests/") and p.endswith("conftest.py"):
            d = p.rsplit("/", 1)[0] + "/"
            explicit |= {f for f in test_files() if f.startswith(d)}
            wide.append(f"{p}: every collected module under {d}")
        elif p.startswith("tests/") and p in set(test_files()):
            explicit.add(p)
        elif p.startswith("tests/") and p.endswith(".py"):
            helpers.add(module_of(p))
            wide.append(f"{p}: test helper; its importing test modules are selected")
        elif p.startswith("src/") and p.endswith(".py"):
            src.add(p)
            areas |= {a["id"] for a in AREAS["areas"] if p in a["src"]}
            if p in AREAS["shared"]["src"]:
                wide.append(f"{p}: shared caller")
        elif p.startswith("frontend/"):
            wide.append(f"{p}: frontend; run vitest (and the e2e project if routes change)")
        else:
            wide.append(f"{p}: not mapped; let CI decide")
    for aid in sorted(areas):
        a = by_id.get(aid)
        if a is None:
            raise SystemExit(f"unknown area {aid}; known: {sorted(by_id)}")
        if ns.area and aid in ns.area:
            src |= set(a["src"])
        explicit |= set(a["tests"])
        for r in area_rows(a, rows):
            if (level_of(r) or 0) <= PINS["m2_max_level"]:
                nodes |= set((r.get("proof") or {}).get("tests", []))
    if areas:
        print(f"areas: {sorted(areas)}")
    mods = {module_of(s) for s in src}
    imp = test_importers(mods | helpers)
    # One hop through production code: tests that reach a changed module only
    # through another src module (e.g. via service.py). Counted, listed on
    # --list, never merged into the tiers: it is usually most of the suite.
    via = {m for x in mods for m in reverse_imports().get(x, ())
           if module_paths()[m].startswith("src/")}
    hop = test_importers(via) - imp - explicit
    files = set(imp) | explicit | {node_file(n) for n in nodes}
    dur = durations()
    current = set(test_files())
    gone = sorted(f for f in files if f not in current)
    files -= set(gone)
    users = shards_mod.store_users(ROOT, sorted(files))
    per_file: dict[str, float] = defaultdict(float)
    measured: set[str] = set()
    for n, s in dur.items():
        if node_file(n) in files:
            per_file[node_file(n)] += s
            measured.add(node_file(n))
    light = sorted(f for f in files if f not in users)
    heavy = sorted(users)
    direct = (explicit | {node_file(n) for n in nodes}) & files
    node_s = sum(dur.get(n, 0.0) for n in nodes)
    print(f"selection (candidates, not a gate): {len(files)} files, "
          f"{len(nodes)} linked proof nodes ({node_s:.0f} s measured as nodes)")
    print(f"  tier 1 direct (area tests + files of linked proofs): {len(direct)} files, "
          f"{sum(per_file[f] for f in direct):.0f} s")
    print(f"  tier 2 callers (import an area module only): {len(files - direct)} files, "
          f"{sum(per_file[f] for f in files - direct):.0f} s")
    print(f"  light (no published-release store): {len(light)} files, "
          f"{sum(per_file[f] for f in light):.0f} s measured; over 60 s: "
          + ", ".join(f"{f.rsplit('/', 1)[-1]} {per_file[f]:.0f}"
                      for f in light if per_file[f] > 60))
    print(f"  store users: {len(heavy)} files, {sum(per_file[f] for f in heavy):.0f} s "
          f"measured after a shared build; a local session adds one build "
          f"(~{shards_mod.STORE_SECONDS:.0f} s) -> leave to CI unless the change is theirs")
    edited = files & changed_since_base()
    print(f"  unmeasured in run {PINS['evidence']['primary']['run']}: "
          f"{sorted(files - measured)}")
    print(f"  edited since {PINS['base_commit']} ({len(edited)}; seconds are the base's, "
          f"marked * on --list): {sorted(edited)}")
    for w in wide:
        print("  WIDE", w)
    for g in gone:
        print("  MISSING (listed or linked file not in the working tree)", g)
    hop_s = sum(s for n, s in dur.items() if node_file(n) in hop)
    print(f"  not selected, reached one hop through {len(via)} src importers: "
          f"{len(hop)} test files, {hop_s:.0f} s (CI covers them)")
    if ns.list:
        for tag, group in (("L", light), ("H", heavy)):
            for f in group:
                mark = "?" if f not in measured else "*" if f in edited else " "
                print(f"{tag}{mark}{per_file[f]:8.1f}  {f}")
        for f in sorted(hop):
            print(f"R {'':8}  {f}")
    if ns.nodes:
        for n in sorted(nodes):
            print("N", n)
    fe = AREAS["frontend"]
    print("  frontend (if UI/API shape changes): npm --prefix frontend run test -- "
          + " ".join(p.removeprefix("frontend/") for p in fe["vitest"]))
    return 0


# ---------------------------------------------------------------- budget
def loads(groups: list[list[str]], weights: dict[str, float], users: set[str]) -> list[float]:
    out = []
    for g in groups:
        built, load = False, 0.0
        for f in g:
            w = weights.get(f, 5.0)
            if f in users:
                load += max(w - shards_mod.STORE_SECONDS, 5.0) + (0 if built else shards_mod.STORE_SECONDS)
                built = True
            else:
                load += w
        out.append(load)
    return out


def summary(xs: list[float]) -> str:
    mean = sum(xs) / len(xs)
    return (f"min {min(xs):.0f}  max {max(xs):.0f}  mean {mean:.0f}  "
            f"max/mean {max(xs) / mean:.2f}  spread {max(xs) - min(xs):.0f} s")


def cmd_budget(_: argparse.Namespace) -> int:
    count = PINS["shards"]
    for which in ("primary", "prior"):
        ev = evidence(which)
        actual = [sum(ev[str(i)]["durations"].values()) for i in range(count)]
        print(f"ACTUAL run {PINS['evidence'][which]['run']} ({PINS['evidence'][which]['pr']}), "
              f"summed node seconds per shard (excludes install/collection): {summary(actual)}")
        print("   ", " ".join(f"{i}:{a:.0f}" for i, a in enumerate(actual)))
    ev = evidence()
    ran = {str(i): {node_file(n) for n in ev[str(i)]["collected"]} for i in range(count)}
    files = shards_mod.collected_files(ROOT)  # what CI would shard: tracked only
    users = shards_mod.store_users(ROOT, files)
    now = shards_mod.shards(files, count, users)
    same = all(set(now[i]) == ran[str(i)] for i in range(count))
    print(f"current ci_test_shards assignment equals run's shard membership: {same}")
    if not same:
        print("  forecast below is for the CURRENT tree; actuals were another assignment")
    est_old = loads(now, shards_mod.WEIGHTS, users)
    print(f"ESTIMATE, current WEIGHTS, current tree: {summary(est_old)}")
    actual = [sum(ev[str(i)]["durations"].values()) for i in range(count)]
    print("  error vs actual per shard (estimate - actual): "
          + " ".join(f"{e - a:+.0f}" for e, a in zip(est_old, actual)))

    def refreshed(which: str) -> dict[str, float]:
        ps = [str(p) for p in sorted((ROOT / PINS['evidence'][which]['dir']).glob(
            "coverage-shard-*/outcomes-shard-*.json"))]
        present = [f for f in shards_mod.weights(ps) if (ROOT / f).is_file()]
        return shards_mod.weights(ps, shards_mod.store_users(ROOT, present))

    # Out-of-sample backtest: the prior run's weights predicting this run's
    # actual assignment, so the refresh is not credited with in-sample fit.
    back = loads(now, {**shards_mod.WEIGHTS, **refreshed("prior")}, users)
    print(f"BACKTEST, weights from run {PINS['evidence']['prior']['run']} on run "
          f"{PINS['evidence']['primary']['run']}'s assignment: abs error per shard "
          + " ".join(f"{abs(b - a):.0f}" for b, a in zip(back, actual))
          + f"; current WEIGHTS abs error "
          + " ".join(f"{abs(e - a):.0f}" for e, a in zip(est_old, actual)))
    fresh = refreshed("primary")
    merged = {**shards_mod.WEIGHTS, **fresh}
    saved = shards_mod.WEIGHTS
    try:
        shards_mod.WEIGHTS = merged  # dry: module copy only, file untouched
        regroup = shards_mod.shards(files, count, users)
    finally:
        shards_mod.WEIGHTS = saved
    print(f"ESTIMATE, weights refreshed from run {PINS['evidence']['primary']['run']}, "
          f"rebalanced: {summary(loads(regroup, merged, users))}")
    # Same unit on both sides: a listed file is compared in WEIGHTS' unit
    # (store users credited one build); an unlisted one (counted 5 s, never
    # in that unit) by its raw measured seconds, so no build is invented.
    ps = [str(p) for p in sorted((ROOT / PINS['evidence']['primary']['dir']).glob(
        "coverage-shard-*/outcomes-shard-*.json"))]
    raw = shards_mod.weights(ps)
    drift = sorted(((f, saved.get(f, 5.0), s if f in saved else raw[f]) for f, s in fresh.items()
                    if abs((s if f in saved else raw[f]) - saved.get(f, 5.0))
                    > max(60, 0.3 * (s if f in saved else raw[f]))),
                   key=lambda x: -abs(x[2] - x[1]))
    print(f"files whose measured seconds differ from WEIGHTS by >30% and >60 s: {len(drift)}")
    for f, old, new in drift[:15]:
        print(f"   {old:7.0f} -> {new:7.0f}  {f}")
    total = sum(sum(d['durations'].values()) for d in ev.values())
    store = sum(s for n, s in durations().items() if node_file(n) in users)
    print(f"store-user share of all node seconds: {store:.0f}/{total:.0f} = {store / total:.0%}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    g = sub.add_parser("gaps")
    g.add_argument("--rows", help="list one area's in-scope component rows")
    s = sub.add_parser("select")
    s.add_argument("--area", action="append")
    s.add_argument("--changed", action="append")
    s.add_argument("--list", action="store_true", help="print each file with measured seconds")
    s.add_argument("--nodes", action="store_true", help="print linked proof node ids")
    s.add_argument("--from-git", action="store_true",
                   help="add every path changed since the pinned base (edits, commits, untracked)")
    sub.add_parser("budget")
    sub.add_parser("areas", help="select for each area in turn")
    ns = p.parse_args()
    if ns.cmd == "areas":
        for a in AREAS["areas"]:
            print(f"== {a['id']}")
            cmd_select(argparse.Namespace(area=[a["id"]], changed=None, list=False,
                                          nodes=False, from_git=False))
        return 0
    if not (ROOT / "scripts/ci_test_shards.py").is_file():
        raise SystemExit("run from the repository root")
    return {"check": cmd_check, "gaps": cmd_gaps, "select": cmd_select, "budget": cmd_budget}[ns.cmd](ns)


if __name__ == "__main__":
    raise SystemExit(main())
