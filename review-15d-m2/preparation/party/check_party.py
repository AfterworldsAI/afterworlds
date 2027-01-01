"""Offline, read-only checker for the M2 classed-companion planning data.

Standard library only; never imports ``afterworlds``. It finds the repository
from its own path and checks, against this checkout:

* every ``path``/``contains`` anchor in ``assumptions.json`` (including its
  ``authority`` list) and ``fixtures.json`` (verbatim text present in that
  file); every contract amendment row (M-n) and U-1/U-3/U-4 has an authority
  anchor, and every authority id is defined in ``contract.md``;
* every SRD quote within its stated lines;
* status evidence: ``guard`` cites a ``src/`` anchor, ``exact`` a ``tests/``
  anchor (presence only; whether it is a refusal or a passing test is read,
  not checked);
* references between the files (assumption ids, build and turn vector ids, the
  cast);
* build-derived numbers (``build_checks``, Initiative totals including Alert)
  against ``../builds/vectors.json``;
* Experience Point pools from the C27 oracle's ``creature_experience_points``
  facts, membership of ``creature_rewards.REVIEWED_TEMPLATES`` and the
  divide-once share and remainder;
* ``levels`` claims against ``advancement.REVIEWED_LEVELS`` (parsed with ast);
* relative links and machine-specific paths in this folder's Markdown, and
  that every id the contract cites exists.

``python -I check_party.py -`` reads a JSON object from stdin whose
``assumptions``/``fixtures`` keys replace the files (controlled negatives).
Exit 0 and ``OK`` when everything holds; otherwise one ``FAIL`` line each.
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FAILS: list[str] = []


def fail(msg: str) -> None:
    FAILS.append(msg)


def text(rel: str) -> str | None:
    if re.match(r"^([A-Za-z]:|/|\\)", rel) or ".." in Path(rel).parts:
        fail(f"path is not repository-relative: {rel}")
        return None
    p = ROOT / rel
    if not p.is_file():
        fail(f"missing file: {rel}")
        return None
    return p.read_text(encoding="utf-8")


def anchor(where: str, a: dict) -> None:
    body = text(a["path"])
    if body is not None and a["contains"] not in body:
        fail(f"{where}: anchor text not in {a['path']}: {a['contains']!r}")


def srd(where: str, ref: dict, srd_dir: str) -> None:
    body = text(f"{srd_dir}/{ref['file']}")
    if body is None:
        return
    lines = body.splitlines()
    lo, hi = ref["lines"]
    span = " ".join(lines[lo - 1 : hi])
    if ref["quote"] not in span:
        fail(f"{where}: quote not at {ref['file']}:{lo}-{hi}: {ref['quote'][:50]!r}")


def module_constant(rel: str, name: str) -> ast.expr | None:
    body = text(rel)
    if body is None:
        return None
    for node in ast.parse(body).body:
        target = node.target if isinstance(node, ast.AnnAssign) else (
            node.targets[0] if isinstance(node, ast.Assign) else None
        )
        if isinstance(target, ast.Name) and target.id == name:
            return node.value
    fail(f"{name} not found in {rel}")
    return None


def reviewed_templates() -> set[str]:
    value = module_constant(
        "src/afterworlds/pipeline/rpg/creature_rewards.py", "REVIEWED_TEMPLATES"
    )
    return {
        n.value
        for n in ast.walk(value) if isinstance(n, ast.Constant) and isinstance(n.value, str)
    } if value is not None else set()


def reviewed_levels() -> set[tuple[str, int]]:
    value = module_constant("src/afterworlds/pipeline/rpg/advancement.py", "REVIEWED_LEVELS")
    if not isinstance(value, ast.Dict):
        fail("REVIEWED_LEVELS is not a dict literal")
        return set()
    return {ast.literal_eval(k) for k in value.keys if k is not None}


def oracle_xp(rel: str, prefix: str) -> dict[str, int]:
    raw = (ROOT / rel).read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    print(f"oracle sha256 {digest}")
    if not digest.startswith(prefix):
        fail(f"oracle hash {digest[:8]} is not the pinned {prefix}")
    xp: dict[str, int] = {}

    def walk(node: object) -> None:
        if isinstance(node, dict):
            key = node.get("record_key")
            for fact in node.get("facts") or ():
                if isinstance(fact, dict) and fact.get("family") == "creature_experience_points":
                    if key in xp and xp[key] != fact["experience_points"]:
                        fail(f"oracle: two XP values for {key}")
                    xp[key] = fact["experience_points"]
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(json.loads(raw))
    return xp


def level_expect(build: dict, level: int) -> dict:
    found = [lv for lv in build["levels"] if lv["level"] == level]
    if not found:
        fail(f"{build['id']}: no level {level}")
        return {}
    return found[0].get("expect", {})


def main() -> int:
    override = json.load(sys.stdin) if sys.argv[1:] == ["-"] else {}
    assumptions = override.get("assumptions") or json.loads(
        (HERE / "assumptions.json").read_text(encoding="utf-8")
    )
    fixtures = override.get("fixtures") or json.loads(
        (HERE / "fixtures.json").read_text(encoding="utf-8")
    )
    builds = {
        b["id"]: b
        for b in json.loads((HERE.parent / "builds" / "vectors.json").read_text("utf-8"))["vectors"]
    }
    turns = {
        v["id"]
        for v in json.loads((HERE.parent / "turns" / "vectors.json").read_text("utf-8"))["vectors"]
    }
    base = fixtures["baseline"]

    # Assumptions.
    a_ids: set[str] = set()
    for a in assumptions["assumptions"]:
        if not re.fullmatch(r"A-\d\d", a["id"]) or a["id"] in a_ids:
            fail(f"bad or duplicate assumption id {a['id']}")
        a_ids.add(a["id"])
        if a["disposition"] not in assumptions["dispositions"]:
            fail(f"{a['id']}: unknown disposition {a['disposition']}")
        anchor(a["id"], a)

    # Authority and evidence anchors for contract amendments (M-n) and unknowns (U-n).
    contract = (HERE / "contract.md").read_text(encoding="utf-8")
    anchored: set[str] = set()
    for a in assumptions.get("authority", ()):
        if not re.fullmatch(r"[MU]-\d", a["id"]):
            fail(f"bad authority id {a['id']}")
        anchored.add(a["id"])
        anchor(a["id"], a)
    defined = set(re.findall(r"^\| (M-\d) \|", contract, re.M)) | set(
        re.findall(r"^\* \*\*(U-\d)\.", contract, re.M)
    )
    for m in sorted(defined - anchored):
        if m.startswith("M-") or m in ("U-1", "U-3", "U-4"):
            fail(f"contract {m} has no authority or evidence anchor")
    for m in sorted(anchored - defined):
        fail(f"authority {m} is not defined in contract.md")

    # Cast.
    cast = fixtures["cast"]
    for name, who in cast.items():
        if "build" in who and who["build"] not in builds:
            fail(f"cast {name}: unknown build {who['build']}")

    # Fixtures.
    xp_of = oracle_xp(base["oracle"], base["oracle_sha256_prefix"])
    templates = reviewed_templates()
    levels = reviewed_levels()
    p_ids: set[str] = set()
    statuses: dict[str, int] = {}
    for f in fixtures["fixtures"]:
        fid = f["id"]
        if not re.fullmatch(r"P-[A-Z]+-\d\d", fid) or fid in p_ids:
            fail(f"bad or duplicate fixture id {fid}")
        p_ids.add(fid)
        status = f["today"]["status"]
        statuses[status] = statuses.get(status, 0) + 1
        if status not in fixtures["status_terms"]:
            fail(f"{fid}: unknown status {status}")
        roots = {a["path"].split("/")[0] for a in f["today"]["anchors"]}
        if status == "guard" and "src" not in roots:
            fail(f"{fid}: a guard needs its refusal site under src/")
        if status == "exact" and "tests" not in roots:
            fail(f"{fid}: exact needs its witnessing test under tests/")
        for ref in f["assumptions"]:
            if ref not in a_ids:
                fail(f"{fid}: unknown assumption {ref}")
        for b in f["related"]["builds"]:
            if b not in builds:
                fail(f"{fid}: unknown build {b}")
        for t in f["related"]["turns"]:
            if t not in turns:
                fail(f"{fid}: unknown turn vector {t}")
        for a in f["today"]["anchors"]:
            anchor(fid, a)
        for ref in f["srd"]:
            srd(fid, ref, base["srd_dir"])
        for c in f.get("build_checks", ()):
            got = level_expect(builds[c["build"]], c["level"]).get(c["field"])
            if got != c["value"]:
                fail(f"{fid}: {c['build']} L{c['level']} {c['field']} is {got}, not {c['value']}")
        for i in f.get("initiative", ()):
            b = builds[i["build"]]
            one = level_expect(b, 1)
            dex_mod = (one["scores"]["dexterity"] - 10) // 2
            listed = "feats.alert" in b["today"]["listed"]["initiative"]
            if listed != i["alert"]:
                fail(f"{fid}: {i['who']} alert={i['alert']} but the build lists it: {listed}")
            total = i["d20"] + dex_mod + (one["pb"] if i["alert"] else 0)
            if total != i["total"]:
                fail(f"{fid}: {i['who']} Initiative is {total}, not {i['total']}")
        if "xp" in f:
            x = f["xp"]
            for d in x["defeats"]:
                if d not in templates:
                    fail(f"{fid}: {d} is not in REVIEWED_TEMPLATES")
                if d not in xp_of:
                    fail(f"{fid}: no oracle XP for {d}")
            for h in x["helpers"]:
                if h not in cast or cast[h]["role"] not in (
                    "hero", "classed_companion", "stat_block_companion"
                ):
                    fail(f"{fid}: helper {h} is not a party member of the cast")
            pool = sum(xp_of.get(d, 0) for d in x["defeats"])
            share = pool // len(x["helpers"])
            for key, got in (("pool", pool), ("share", share),
                             ("remainder", pool - share * len(x["helpers"]))):
                if x[key] != got:
                    fail(f"{fid}: xp {key} is {got}, not {x[key]}")
        for lv in f.get("levels", ()):
            if ((lv["class"], lv["level"]) in levels) != lv["admitted"]:
                fail(f"{fid}: REVIEWED_LEVELS admits {lv['class']} {lv['level']}: "
                     f"{not lv['admitted']}")

    # Markdown in this folder: links, machine paths, cited ids.
    for md in sorted(HERE.glob("*.md")):
        body = md.read_text(encoding="utf-8")
        if re.search(r"(?<![A-Za-z])[A-Za-z]:[\\/]|/Users/|/home/", body):  # not https:/
            fail(f"{md.name}: machine-specific path")
        for link in re.findall(r"\]\(([^)#\s]+)", body):
            if not re.match(r"https?:", link) and not (md.parent / link).exists():
                fail(f"{md.name}: broken link {link}")
        for cited in set(re.findall(r"\b([AP]-(?:[A-Z]+-)?\d\d)\b", body)):
            if cited not in a_ids | p_ids:
                fail(f"{md.name}: cites unknown id {cited}")

    for line in FAILS:
        print(f"FAIL {line}")
    print(f"assumptions {len(a_ids)}; fixtures {len(p_ids)}; statuses "
          + ", ".join(f"{k} {v}" for k, v in sorted(statuses.items())))
    print("OK" if not FAILS else f"{len(FAILS)} failure(s)")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
