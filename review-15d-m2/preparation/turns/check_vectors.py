"""Offline check of the M2 turn vectors against this checkout (read-only).

Run from the repository root:  python review-15d-m2/preparation/turns/check_vectors.py

Standard library only; imports nothing from ``afterworlds`` and writes nothing.
For every vector it checks: unique id; known status and causes; each SRD quote
inside its cited line range (whitespace-normalized); each C27 component and
inventory row id present; each runtime anchor's text present in its file; each
cited test function defined; each calculation recomputed from its inputs.

It then checks ``route.json`` (the Owner route's ledger) against the SRD, the
builds lane and the runtime tables: each creature's XP at its stat block and
its template in ``REVIEWED_TEMPLATES``; the Character Advancement totals; every
encounter's pool, equal share (rounded down once) and running totals; that each
level is gained only after its total is reached, one at a time, with the build's
Hit Point method and maximum; today's gate per level (``REVIEWED_LEVELS``) and
reachability; rest lengths and the 16-hour Long Rest spacing; and the E1 turn
budgets (one turn each, movement within Speed, one Reaction until the reactor's
next turn, and each move out of a reach answered). Under OD-M2-1 it also checks
one hero and GameMaster companions matching the party lane's cast, who gains
each level (player or GameMaster) and that a companion's Hit Point die is a
backend roll.

Exit status 1 on any failure. ``check_vectors.py -`` reads the vectors and
``check_vectors.py --route -`` the route from stdin; README.md gives the
controlled negatives that use them.
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ID = re.compile(r"^M2-[A-Z]{3}-\d{2}$")
_ALLOWED = (
    ast.Expression, ast.BinOp, ast.UnaryOp, ast.Compare, ast.Call, ast.Name,
    ast.Load, ast.Constant, ast.Add, ast.Sub, ast.Mult, ast.FloorDiv, ast.USub,
    ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Eq,
)  # fmt: skip
_FUNCS = {"max": max, "min": min, "mod": lambda score: (score - 10) // 2}


def norm(text: str) -> str:
    """Collapse whitespace and drop Markdown blockquote markers."""
    text = re.sub(r"(?m)^\s*>\s?", "", text)
    return " ".join(text.split())


def evaluate(expr: str, names: dict[str, object]) -> object:
    tree = ast.parse(expr, mode="eval")
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED):
            raise ValueError(f"disallowed syntax {type(node).__name__}")
        if isinstance(node, ast.Call) and not (
            isinstance(node.func, ast.Name) and node.func.id in _FUNCS
        ):
            raise ValueError("only max, min, mod may be called")
    return eval(  # noqa: S307 - AST-whitelisted arithmetic over our own data
        compile(tree, "<calc>", "eval"), {"__builtins__": {}}, {**_FUNCS, **names}
    )


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


_TD = re.compile(r"<td>([^<]*)</td>")
LONG_REST_GAP_MIN = 16 * 60


def minutes(at: str) -> int:
    """'D2 21:00' -> minutes since day 1, 00:00."""
    day, hm = at.split()
    h, m = hm.split(":")
    return (int(day[1:]) - 1) * 1440 + int(h) * 60 + int(m)


def check_route(
    route: dict, vector_ids: set[str], text_of, srd_dir: Path, errors: list[str]
) -> str:
    """Check the Owner route's data; return a one-line summary."""

    def err(msg: str) -> None:
        errors.append(f"route: {msg}")

    # Character Advancement: level -> total XP, read from the SRD table.
    t = route["thresholds"]
    lo, hi = t["lines"]
    cells = _TD.findall("\n".join(text_of(srd_dir / t["file"]).splitlines()[lo - 1 : hi]))
    table = {
        int(cells[i]): int(cells[i + 1].replace(",", ""))
        for i in range(0, len(cells) - 2, 3)
    }
    if sorted(table) != t["levels"]:
        err(f"advancement table rows {sorted(table)} != {t['levels']}")

    for a in route["accepted"] + route["today_blockers"]:
        p = ROOT / a["path"]
        if not p.is_file() or norm(a["contains"]) not in norm(text_of(p)):
            err(f"{a['id']}: {a['path']} lacks {a['contains']!r}")
    for w in route["witnesses"]:
        path, _, name = w.partition("::")
        p = ROOT / path
        if not p.is_file() or f"def {name}(" not in text_of(p):
            err(f"witness {w} not found")
    ax = route["authority_examples"]
    known = {e["id"] for e in json.loads(text_of(ROOT / ax["file"]))["examples"]}
    for i in ax["ids"]:
        if i not in known:
            err(f"authority example {i} not in {ax['file']}")

    # XP Budget per Character, High column: level -> budget (SRD toolbox).
    bt = route["budget"]
    lo, hi = bt["lines"]
    cells = _TD.findall("\n".join(text_of(srd_dir / bt["file"]).splitlines()[lo - 1 : hi]))
    high = {
        int(cells[i]): int(cells[i + 3].replace(",", ""))
        for i in range(0, len(cells) - 3, 4)
    }

    rewards = text_of(ROOT / route["rewards_file"])
    for key, c in route["creatures"].items():
        lines = text_of(srd_dir / c["file"]).splitlines()
        head, cr = c["header"], c["cr_line"]
        m = re.match(r"^(#+) (.+)$", lines[head - 1]) if head <= len(lines) else None
        if not m or m.group(2) != c["name"]:
            err(f"{key}: {c['file']}:{head} is not the '{c['name']}' heading")
            continue
        depth = len(m.group(1))
        if not 0 < cr - head < 100 or any(
            re.match(rf"^#{{1,{depth}}} ", ln) for ln in lines[head : cr - 1]
        ):
            err(f"{key}: CR line {cr} is outside the {c['name']} stat block")
        elif f"(XP {c['xp']:,}" not in lines[cr - 1]:
            err(f"{key}: {c['file']}:{cr} does not print XP {c['xp']:,}")
        if f'"{c["template"]}",' not in rewards:
            err(f"{key}: {c['template']} is not in REVIEWED_TEMPLATES")

    builds = {
        b["id"]: b
        for b in json.loads(text_of(ROOT / route["builds_file"]))["vectors"]
    }
    adv_text = text_of(ROOT / route["advancement_file"])
    # OD-M2-1: one hero the Sojourner directs; classed companions the GameMaster runs.
    # The route's cast names are the party lane's, so each must mean the same build.
    cast = json.loads(text_of(ROOT / route["party_file"]))["cast"]
    lane_role = {"hero": "hero", "companion": "classed_companion"}
    directed = {"hero": "sojourner", "companion": "gamemaster"}
    if [p["role"] for p in route["party"]].count("hero") != 1:
        err("the party needs exactly one hero")
    for p in route["party"]:
        c = cast.get(p["cast"], {})
        if c.get("build") != p["build"] or c.get("role") != lane_role.get(p["role"]):
            err(f"{p['id']}: party lane casts {p['cast']} as {c.get('role')} {c.get('build')}")
        if p["directed_by"] != directed.get(p["role"]):
            err(f"{p['id']}: a {p['role']} is not directed by {p['directed_by']}")
    pc = route["party_contract"]
    known_a = {a["id"]: a for a in json.loads(text_of(ROOT / pc["file"]))["assumptions"]}
    for i in pc["ids"]:
        a = known_a.get(i)
        if a is None:
            err(f"party contract {i} not in {pc['file']}")
        elif norm(a["contains"]) not in norm(text_of(ROOT / a["path"])):
            err(f"party contract {i}: {a['path']} lacks its anchor")
    role = {p["id"]: p["role"] for p in route["party"]}
    members: dict[str, dict] = {}
    for p in route["party"]:
        b = builds.get(p["build"])
        if b is None:
            err(f"unknown build {p['build']}")
            continue
        first = b["levels"][0]["expect"]
        members[p["id"]] = {
            "build": b,
            "fixed": p["hit_die_fixed"],
            "xp": 0,
            "level": 1,
            "hp": first["hp_max"],
            "con": first["scores"]["constitution"],
            "blocked": False,
        }

    def share_of(foes: dict[str, int], helpers: list[str]) -> tuple[int, int, int]:
        pool = sum(route["creatures"][k]["xp"] * n for k, n in foes.items())
        share = pool // len(helpers)
        return pool, share, pool - share * len(helpers)

    busy_until, last_long_end, encounters, levels_at = 0, None, 0, []
    long_ends: dict[str, int] = {}
    for ev in route["timeline"]:
        at = minutes(ev["at"])
        if at < busy_until:
            err(f"{ev['id']} at {ev['at']} overlaps the previous rest")
        busy_until = max(busy_until, at)
        kind = ev["kind"]
        if kind == "encounter":
            encounters += 1
            pool, share, rem = share_of(ev["foes"], ev["helpers"])
            party_level = min(m["level"] for m in members.values())
            cap = high[party_level] * len(members)
            if pool > cap:
                err(f"{ev['id']}: {pool} XP exceeds the High budget {cap} at level {party_level}")
            got = {"pool": pool, "share": share, "remainder": rem}
            for k, v in got.items():
                if ev["expect"][k] != v:
                    err(f"{ev['id']}: {k} {v}, not {ev['expect'][k]}")
            for h in ev["helpers"]:
                m = members[h]
                before = m["xp"]
                m["xp"] += share
                crossed = [
                    lv for lv, total in table.items() if before < total <= m["xp"]
                ]
                if len(crossed) > 1:
                    err(f"{ev['id']}: {h} crosses levels {crossed} in one award")
                if m["xp"] != ev["expect"]["total"]:
                    err(f"{ev['id']}: {h} total {m['xp']}, not {ev['expect']['total']}")
        elif kind == "advance_check":
            need = table[ev["level"]]
            if any(m["xp"] >= need for m in members.values()):
                err(f"{ev['id']}: someone already has {need} XP")
        elif kind == "advance":
            m = members[ev["who"]]
            lv = ev["level"]
            if lv != m["level"] + 1:
                err(f"{ev['id']}: level {lv} after level {m['level']}")
            if m["xp"] < table[lv]:
                err(f"{ev['id']}: {m['xp']} XP is below {table[lv]}")
            step = m["build"]["levels"][lv - 1]
            if step["xp"] != table[lv]:
                err(f"{ev['id']}: build lists {step['xp']} XP for level {lv}")
            if ev["method"] != step["hp"]["method"] or ev.get("face") != step["hp"].get(
                "roll"
            ):
                err(f"{ev['id']}: HP method differs from the build's")
            hero = role[ev["who"]] == "hero"
            if ev["by"] != ("player" if hero else "gamemaster"):
                err(f"{ev['id']}: a {role[ev['who']]}'s level is not gained by {ev['by']}")
            if ev["method"] == "rolled":
                if hero and route["dice_handling"] != "player_rolls":
                    err(f"{ev['id']}: the hero's face is assertable only under player_rolls")
                if not hero and ev.get("die") != "backend":
                    err(f"{ev['id']}: a companion's Hit Point die is a backend roll")
            con = step["expect"].get("scores", {}).get("constitution", m["con"])
            new_mod, old_mod = (con - 10) // 2, (m["con"] - 10) // 2
            die = m["fixed"] if ev["method"] == "fixed" else ev["face"]
            hp = m["hp"] + max(1, die + new_mod) + (lv - 1) * (new_mod - old_mod)
            if hp != step["expect"]["hp_max"]:
                err(f"{ev['id']}: HP max {hp}, build says {step['expect']['hp_max']}")
            key = m["build"]["class_key"]
            admits = f'("{key}", {lv}):' in adv_text
            gate = m["build"]["today"]["gate"].get(str(lv))
            if admits != (gate == "table_admits"):
                err(f"{ev['id']}: REVIEWED_LEVELS and the builds gate disagree")
            today = "unreachable" if m["blocked"] else "admitted" if admits else "refused"
            if today != ev["today"]:
                err(f"{ev['id']}: today is {today}, not {ev['today']}")
            m["blocked"] = m["blocked"] or today != "admitted"
            m.update(level=lv, hp=hp, con=con)
            levels_at.append(f"{ev['who']}{lv}")
        elif kind == "short_rest":
            if ev["minutes"] != 60:
                err(f"{ev['id']}: a Short Rest is 60 minutes here")
            busy_until = at + ev["minutes"]
        elif kind == "long_rest":
            if ev["minutes"] != 480:
                err(f"{ev['id']}: a Long Rest is 480 minutes here")
            if last_long_end is not None and at - last_long_end < LONG_REST_GAP_MIN:
                err(f"{ev['id']}: starts {at - last_long_end} min after the last ended")
            last_long_end = busy_until = at + ev["minutes"]
            long_ends[ev["id"]] = last_long_end
    for h, m in members.items():
        if m["level"] != 5:
            err(f"{h} ends at level {m['level']}, not 5")

    for alt in route["alternatives"]:
        if "helpers" in alt and "foes" in alt:
            pool, share, rem = share_of(alt["foes"], alt["helpers"])
            if (pool, share, rem) != tuple(alt["expect"][k] for k in ("pool", "share", "remainder")):
                err(f"{alt['id']}: ledger {(pool, share, rem)} != expect")
        elif alt.get("kind") == "long_rest_attempt":
            gap = minutes(alt["at"]) - long_ends[alt["after"]]
            if (gap < LONG_REST_GAP_MIN) != (alt["expect"] == "refused"):
                err(f"{alt['id']}: {gap} min after {alt['after']} is not {alt['expect']}")
        elif "pools" in alt:
            once = sum(p // alt["helpers"] for p in alt["pools"])
            summed = sum(alt["pools"]) // alt["helpers"]
            if (once, summed) != (
                alt["expect"]["floored_once_per_encounter"],
                alt["expect"]["floored_on_the_sum"],
            ):
                err(f"{alt['id']}: {once}/{summed} != expect")

    speeds = route["e1_rounds"]["speeds"]
    # A Reaction returns at the start of its owner's next turn: two Reactions
    # by one creature may not fall in the same span between its own turns.
    spans: set[tuple[str, int]] = set()
    for rnd in route["e1_rounds"]["rounds"]:
        order = [t["who"] for t in rnd["turns"]]
        for r in rnd["reactions"]:
            if r["who"] not in order or r["on_turn_of"] not in order:
                continue  # timing is reported below
            after_own = order.index(r["on_turn_of"]) > order.index(r["who"])
            span = (r["who"], rnd["round"] if after_own else rnd["round"] - 1)
            if span in spans:
                err(f"E1 round {rnd['round']}: {r['who']} reacts twice before its next turn")
            spans.add(span)
    for rnd in route["e1_rounds"]["rounds"]:
        seen_turn: set[str] = set()
        for turn in rnd["turns"]:
            who = turn["who"]
            if who in seen_turn:
                err(f"E1 round {rnd['round']}: {who} takes two turns")
            seen_turn.add(who)
            speed = speeds[who.split()[0]]
            budget = 0 if turn.get("speed_0") else speed * (2 if turn["dash"] else 1)
            if turn["dash"] != (turn["action"] == "Dash"):
                err(f"E1 round {rnd['round']}: {who} Dash without its action")
            if turn["move_ft"] > budget:
                err(f"E1 round {rnd['round']}: {who} moves {turn['move_ft']} > {budget}")
            if turn.get("stands_up") and turn["move_ft"] < speed // 2:
                err(f"E1 round {rnd['round']}: {who} stands for under half Speed")
            for v in turn["vectors"]:
                if v not in vector_ids:
                    err(f"E1: unknown vector {v}")
            # A move out of a reach is an Opportunity Attack chance: the hero's is
            # taken or declined; a companion's is the A-44 hold (M2-CMP-03).
            for x in turn.get("leaves_reach_of", []):
                if role.get(x) == "companion" and "M2-CMP-03" not in turn["vectors"]:
                    err(f"E1 round {rnd['round']}: {who} leaves companion {x}'s reach without M2-CMP-03")
                elif role.get(x) == "hero" and x not in turn.get("declined_by", []) and not any(
                    r["who"] == x and r["on_turn_of"] == who for r in rnd["reactions"]
                ):
                    err(f"E1 round {rnd['round']}: {x}'s Opportunity Attack on {who} is neither taken nor declined")
        for r in rnd["reactions"]:
            if r["on_turn_of"] == r["who"] or r["on_turn_of"] not in seen_turn:
                err(f"E1 round {rnd['round']}: bad reaction timing for {r['who']}")
            for v in r["vectors"]:
                if v not in vector_ids:
                    err(f"E1: unknown vector {v}")
    xp = {h: m["xp"] for h, m in members.items()}
    return (
        f"route     {encounters} encounters (High budget checked), XP {xp}, "
        f"levels {' '.join(levels_at)}, long rests {len(long_ends)}\n"
        f"builds    sha256 {sha256(ROOT / route['builds_file'])}"
    )


def main() -> int:
    # "-" reads the vectors, "--route -" the route, from stdin (controlled negatives).
    args = sys.argv[1:]
    raw = (
        sys.stdin.read()
        if args == ["-"]
        else (HERE / "vectors.json").read_text(encoding="utf-8")
    )
    route_raw = (
        sys.stdin.read()
        if args == ["--route", "-"]
        else (HERE / "route.json").read_text(encoding="utf-8")
    )
    data = json.loads(raw)
    base = data["baseline"]
    srd_dir = ROOT / base["srd_dir"]
    oracle_path = ROOT / base["oracle"]
    inventory_path = ROOT / base["inventory"]
    oracle = json.loads(oracle_path.read_text(encoding="utf-8"))
    components = {
        f"{c['record_key']}/{c['semantic_key']}"
        for c in oracle["representation"]["components"]
    }
    rows = {
        r["id"]
        for r in json.loads(inventory_path.read_text(encoding="utf-8"))["rows"]
    }
    files: dict[Path, str] = {}

    def text_of(path: Path) -> str:
        if path not in files:
            files[path] = path.read_text(encoding="utf-8")
        return files[path]

    errors: list[str] = []
    statuses = set(data["status_terms"])
    causes = {c["id"]: c for c in data["causes"]}
    used: set[str] = set()

    def anchors(owner: str, items: list[dict[str, str]]) -> None:
        for a in items:
            p = ROOT / a["path"]
            if not p.is_file():
                errors.append(f"{owner}: missing file {a['path']}")
            elif norm(a["contains"]) not in norm(text_of(p)):
                errors.append(f"{owner}: {a['path']} lacks {a['contains']!r}")

    for c in data["causes"]:
        anchors(c["id"], c["runtime"])

    seen: set[str] = set()
    for v in data["vectors"]:
        vid = v["id"]
        if not ID.match(vid) or vid in seen:
            errors.append(f"{vid}: bad or duplicate id")
        seen.add(vid)
        today = v["today"]
        if today["status"] not in statuses:
            errors.append(f"{vid}: unknown status {today['status']}")
        for c in v["causes"]:
            if c not in causes:
                errors.append(f"{vid}: unknown cause {c}")
            used.add(c)
        for s in v["srd"]:
            lo, hi = s["lines"]
            lines = text_of(srd_dir / s["file"]).splitlines()
            if not 1 <= lo <= hi <= len(lines):
                errors.append(f"{vid}: {s['file']}:{lo}-{hi} out of range")
                continue
            if norm(s["quote"]) not in norm("\n".join(lines[lo - 1 : hi])):
                errors.append(f"{vid}: quote not at {s['file']}:{lo}-{hi}")
        for k in v["c27"]:
            if k not in components:
                errors.append(f"{vid}: C27 lacks component {k}")
        for r in v["inventory"]:
            if r not in rows:
                errors.append(f"{vid}: inventory lacks row {r}")
        anchors(vid, today["runtime"])
        for t in today["tests"]:
            path, _, name = t.partition("::")
            p = ROOT / path
            if not p.is_file() or f"def {name}(" not in text_of(p):
                errors.append(f"{vid}: test {t} not found")
        for c in v["calc"]:
            try:
                got = evaluate(c["expr"], c["vars"])
            except Exception as exc:  # noqa: BLE001 - report every bad calc
                errors.append(f"{vid}: calc {c['name']} failed: {exc}")
                continue
            if got != c["expect"] or type(got) is not type(c["expect"]):
                errors.append(f"{vid}: calc {c['name']} = {got!r}, not {c['expect']!r}")
        if today["status"] == "exact" and not today["tests"]:
            errors.append(f"{vid}: 'exact' needs a cited test node")
        if today["status"] == "guard" and not (
            today["runtime"]
            or today["tests"]
            or any(causes.get(c, {}).get("runtime") for c in v["causes"])
        ):
            errors.append(f"{vid}: 'guard' needs a refusal site")
    for c in set(causes) - used:
        errors.append(f"cause {c} is referenced by no vector")
    try:
        route_line = check_route(
            json.loads(route_raw), seen, text_of, srd_dir, errors
        )
    except (KeyError, ValueError, IndexError, TypeError) as exc:
        route_line = "route     (not checked)"
        errors.append(f"route: malformed ({type(exc).__name__}: {exc})")

    def rev(ref: str) -> str:
        return subprocess.run(
            ["git", "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"],
            cwd=ROOT, capture_output=True, text=True,
        ).stdout.strip()

    head = rev("HEAD")
    # The baseline is a short reference; it must name exactly one commit.
    base_full = rev(base["commit"]) if head else ""
    if head and not base_full:
        errors.append(f"baseline commit {base['commit']} does not resolve to one commit")
    counts: dict[str, int] = {}
    for v in data["vectors"]:
        counts[v["today"]["status"]] = counts.get(v["today"]["status"], 0) + 1
    print(f"HEAD      {head or '(git unavailable)'}")
    if base_full and head != base_full:
        print(f"NOTE      baseline is {base_full}; anchors checked against HEAD")
    print(f"C27       sha256 {sha256(oracle_path)}")
    print(f"inventory sha256 {sha256(inventory_path)}")
    print(f"vectors   {len(data['vectors'])}  " + "  ".join(
        f"{k}={counts[k]}" for k in sorted(counts)
    ))
    per_cause: dict[str, int] = {}
    for v in data["vectors"]:
        for c in v["causes"]:
            per_cause[c] = per_cause.get(c, 0) + 1
    print("causes    " + "  ".join(
        f"{k}={n}" for k, n in sorted(per_cause.items(), key=lambda t: (-t[1], t[0]))
    ))
    print(route_line)
    for e in errors:
        print("FAIL", e)
    print("OK" if not errors else f"{len(errors)} failure(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
