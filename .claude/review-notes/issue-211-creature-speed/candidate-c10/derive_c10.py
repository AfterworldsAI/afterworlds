"""Derive raw candidate C10 (#211 M2b3c): every accepted creature profile's
printed Speed entry, and the speeds its Shape-Shift trait gives other forms,
as typed ``creature_speed`` facts. REVIEW MATERIAL ONLY: nothing is accepted,
minted, recorded or published. The accepted C9 successor, the C9 raw
correspondence and every pinned source are digest-checked and only read. Run
from the repository root of a checkout carrying schema 23 (the
``creature-speed-schema-23.patch`` beside this file applied):

    PYTHONIOENCODING=utf-8 python \
        .claude/review-notes/issue-211-creature-speed/candidate-c10/derive_c10.py

Writes ``c10.json`` (the candidate), ``correspondence.json`` (one row per
profile: its stat-block extent, the printed Speed line, the typed speeds and
how each qualified entry was read) and ``inventory.json``. Byte-identical
across runs.

``creature_speed`` is a schema-3 family (``CreatureSpeedFact``: mode, feet).
Schema 23 adds five omit-when-unset fields to it: ``hover``, and at most one of
``form``, ``variant``, ``minimum_spell_level`` and ``gamemaster_choice``. The
candidate adds facts of that family to the components that already carry
``creature_size``, and nothing else.
"""

from __future__ import annotations

import collections
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from afterworlds.ingestion.mechanical.representation import (
    REPRESENTATION_SCHEMA_VERSION,
    MovementMode,
    representation_schema_hash,
)

REPO = Path.cwd()
HERE = REPO / ".claude/review-notes/issue-211-creature-speed/candidate-c10"
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
ORACLE = (
    REPO
    / "src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-15b-c9.json"  # noqa: E501
)
C9_CORRESPONDENCE = (
    REPO
    / ".claude/review-notes/issue-15b-contest-authority/candidate-c9/correspondence.json"
)
PINS: dict[Path, str | None] = {
    ORACLE: "01729b532a0ff46047608d9e46d539851ba2c9a32aaa9e0468ae0babb902ec7b",  # noqa: E501  # pragma: allowlist secret
    C9_CORRESPONDENCE: "285ee055374edbcf75383b00e755aca2daa2d5f0363f57b6af368a27efeaf1e4",  # noqa: E501  # pragma: allowlist secret
    SRC / "monsters-A-Z.md": None,
    SRC / "animals.md": None,
    SRC / "spells.md": None,
    SRC / "magic-items.md": None,
    SRC / "monsters.md": None,
    SRC / "rules-glossary.md": None,
}
TEMPLATE_FILES = ("monsters-A-Z.md", "animals.md", "spells.md", "magic-items.md")
SCHEMA = {
    "version": "5d-representation-schema-23",
    "hash": "22c9ba0a9a01ecf8c329158eb1d0a1a31d83935e010a7fe1977e396fb5635461",  # noqa: E501  # pragma: allowlist secret
    "lift": "5d-lift-schema-22-to-23",
    "family": "creature_speed (CreatureSpeedFact: mode, feet, and the schema-23 "
    "fields hover, form, variant, minimum_spell_level, gamemaster_choice)",
}
SPEED_LINE = re.compile(r"^\*\*Speed\*\* (?P<list>.+?)(?: ?<br>)?$")
ENTRY = re.compile(
    r"^(?:(?P<mode>Burrow|Climb|Fly|Swim) )?(?P<feet>\d+) ft\."
    r"(?: \((?P<qualifier>[^)]+)\))?$"
)
CHOICE = re.compile(
    r"^(?P<a>[A-Z][a-z]+) or (?P<b>[A-Z][a-z]+) (?P<feet>\d+) ft\. \(GM's choice\)$"
)
SHAPE_SHIFT_SPEED = re.compile(r"^\*\*_Shape-Shift\._\*\*.*\bSpeed\b")
#: One form a Shape-Shift trait names with its speeds in parentheses.
SHAPE = re.compile(
    r"\ban? (?:(?:Tiny|Small|Medium|Large) )?(?P<name>[A-Za-z ]+?) \((?P<speeds>[^)]+)\)"
)
SHAPE_ENTRY = re.compile(
    r"^(?:Speed )?(?:(?P<mode>Burrow|Climb|Fly|Swim) (?:Speed )?)?(?P<feet>\d+) ft\."
    r"(?: \[(?P<hover>hover)\])?$"
)
#: The succubus's trait gives no figures: the true form's speeds without Fly.
SUCCUBUS_TRUE_FORM_ONLY = "its Fly Speed is available only in its true form"

INTERPRETATIONS = {
    "walking_speed_first": {
        "claim": "A stat block's Speed entry opens with the creature's Speed, "
        "unlabelled: the distance it covers when it moves on its turn without a "
        "special speed. It is typed as MovementMode.WALK. Each labelled entry "
        "(Burrow, Climb, Fly, Swim) is that special speed, typed under its own "
        "mode. The true form has exactly one walking Speed.",
        "evidence": [
            {
                "file": "monsters.md",
                "line": 141,
                "quote": "The Speed entry specifies a monster's Speed. Some "
                "monsters have one or more of the following speeds: Burrow, "
                "Climb, Fly, Swim.",
            },
            {
                "file": "rules-glossary.md",
                "line": 1309,
                "quote": "A creature has a Speed, which is the distance in feet "
                "the creature can cover when it moves on its turn.",
            },
        ],
    },
    "true_form_and_other_forms": {
        "claim": "A speed with no condition belongs to the creature's true "
        "form. A speed printed for another form, on the Speed line ('bear form "
        "only') or in a Shape-Shift trait, is typed with that form's name. A "
        "form that has speeds of its own uses exactly those in place of the "
        "true form's; a form with none keeps the true form's speeds (the "
        "werebear's hybrid form). The succubus's Humanoid form is typed with "
        "the true form's walking Speed and no Fly Speed, because its trait "
        "says the Fly Speed is available only in its true form.",
        "evidence": [
            {
                "file": "monsters-A-Z.md",
                "line": 9940,
                "quote": "Its game statistics are the same in each form, except "
                "for its Speed.",
            },
            {
                "file": "monsters-A-Z.md",
                "line": 16828,
                "quote": "its Fly Speed is available only in its true form",
            },
        ],
    },
    "as_printed": {
        "claim": "A Speed is recorded in feet as printed. Nothing is derived "
        "from size, Strength or a trait, and no special speed is inferred from "
        "the walking Speed (a creature with no printed Climb Speed has none).",
        "evidence": [
            {
                "file": "monsters.md",
                "line": 13,
                "quote": "If a monster lacks those details, entries for them "
                "don't appear.",
            }
        ],
    },
}

#: How each printed qualifier is typed. None is held back.
READINGS = {
    "hover": {
        "printed": "Fly N ft. (hover)",
        "typed": "a fly speed with hover true",
        "means": "The creature doesn't fall when it has the Prone condition or "
        "a Speed of 0. The mark records only what the stat block prints. "
        "Whether a hovering creature falls when Paralyzed, Unconscious or "
        "killed is the GameMaster's call (Owner Decision 2026-12-01: magic or "
        "effort keeps it aloft).",
        "evidence": [{"file": "rules-glossary.md", "line": 899}],
    },
    "form": {
        "printed": "N ft. (bear form only); a Shape-Shift trait's form speeds",
        "typed": "the speed with form set to the form's lowercase name",
        "means": "Applies only while the creature is in that form, in place of "
        "the true form's speeds (see true_form_and_other_forms).",
    },
    "minimum_spell_level": {
        "printed": "Fly 60 ft. (requires level 4+ spell)",
        "typed": "the speed with minimum_spell_level 4",
        "means": "Applies, in addition to the unconditioned speeds, only when "
        "the creature was summoned with a spell of that level or higher.",
    },
    "variant": {
        "printed": "Fly 40 ft. (Wasp only)",
        "typed": "the speed with variant 'wasp'",
        "means": "Applies, in addition to the unconditioned speeds, only to the "
        "variant chosen when the creature is summoned.",
    },
    "gamemaster_choice": {
        "printed": "Climb or Fly 20 ft. (GM's choice)",
        "typed": "two speeds, climb 20 and fly 20, each with gamemaster_choice "
        "true",
        "means": "One of them applies, in addition to the unconditioned speeds; "
        "the GameMaster chooses which.",
    },
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def lines(file: str) -> list[str]:
    return (SRC / file).read_text("utf-8").split("\n")


def _fact(mode: MovementMode, feet: int, **fields: Any) -> dict[str, Any]:
    assert feet > 0 and feet % 5 == 0, feet
    return {"family": "creature_speed", "mode": mode.value, "feet": feet, **fields}


def _order(fact: dict[str, Any]) -> tuple[Any, ...]:
    return (
        fact.get("form", ""),
        fact.get("variant", ""),
        fact.get("minimum_spell_level", 0),
        fact.get("gamemaster_choice", False),
        fact["mode"],
    )


def _scope(fact: dict[str, Any]) -> tuple[Any, ...]:
    return _order(fact)[:-1]


def _check_scopes(facts: list[dict[str, Any]], where: str) -> None:
    scopes: dict[tuple[Any, ...], list[str]] = collections.defaultdict(list)
    for f in facts:
        scopes[_scope(f)].append(f["mode"])
    for scope, modes in scopes.items():
        assert len(modes) == len(set(modes)), (where, scope)
        if scope[1:] == ("", 0, False):  # the true form or a named form
            assert modes.count(MovementMode.WALK.value) == 1, (where, scope)
    choices = [f for f in facts if f.get("gamemaster_choice")]
    assert len(choices) != 1, where


def parse_speed(text: str) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """The typed speeds of one printed Speed entry, and how each qualified
    entry was read."""
    typed: list[dict[str, Any]] = []
    readings: list[dict[str, str]] = []
    for index, raw in enumerate(text.split(", ")):
        choice = CHOICE.match(raw)
        if choice:
            for label in (choice.group("a"), choice.group("b")):
                typed.append(
                    _fact(
                        MovementMode(label.lower()),
                        int(choice.group("feet")),
                        gamemaster_choice=True,
                    )
                )
            readings.append({"entry": raw, "reading": "gamemaster_choice"})
            continue
        m = ENTRY.match(raw)
        assert m, raw
        label, qualifier = m.group("mode"), m.group("qualifier")
        if index == 0:
            assert label is None and qualifier is None, text
        mode = MovementMode(label.lower()) if label else MovementMode.WALK
        feet = int(m.group("feet"))
        fields: dict[str, Any] = {}
        if qualifier is None:
            assert label is not None or index == 0, text
        elif qualifier == "hover":
            assert mode is MovementMode.FLY, raw
            fields, reading = {"hover": True}, "hover"
        elif q := re.fullmatch(r"(?P<form>[a-z]+) form only", qualifier):
            fields, reading = {"form": q.group("form")}, "form"
        elif q := re.fullmatch(r"requires level (?P<n>[1-9])\+ spell", qualifier):
            fields, reading = {"minimum_spell_level": int(q.group("n"))}, (
                "minimum_spell_level"
            )
        elif q := re.fullmatch(r"(?P<v>[A-Z][a-z]+) only", qualifier):
            fields, reading = {"variant": q.group("v").lower()}, "variant"
        else:
            raise AssertionError(raw)
        if qualifier is not None:
            readings.append({"entry": raw, "reading": reading})
        typed.append(_fact(mode, feet, **fields))
    return sorted(typed, key=_order), readings


def parse_shape_shift(quote: str, true_form: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The speeds a Shape-Shift trait gives the creature's other forms."""
    if SUCCUBUS_TRUE_FORM_ONLY in quote:
        assert "shape-shifts into a Medium or Small Humanoid" in quote, quote
        walk = [f for f in true_form if f["mode"] == MovementMode.WALK.value]
        return [_fact(MovementMode.WALK, walk[0]["feet"], form="humanoid")]
    facts: list[dict[str, Any]] = []
    shapes = SHAPE.findall(quote)
    assert len(shapes) >= 2, quote
    for name, speeds in shapes:
        form = name.split(" ")[-1].lower()
        for index, raw in enumerate(speeds.split(", ")):
            m = SHAPE_ENTRY.match(raw)
            assert m, raw
            label = m.group("mode")
            assert (label is None) == (index == 0), raw
            mode = MovementMode(label.lower()) if label else MovementMode.WALK
            fields: dict[str, Any] = {"form": form}
            if m.group("hover"):
                assert mode is MovementMode.FLY, raw
                fields["hover"] = True
            facts.append(_fact(mode, int(m.group("feet")), **fields))
    return sorted(facts, key=_order)


def main() -> None:
    assert REPRESENTATION_SCHEMA_VERSION == SCHEMA["version"], (
        "run on a checkout carrying schema 23"
    )
    assert representation_schema_hash() == SCHEMA["hash"]
    for path, want in PINS.items():
        got = sha(path)
        if want is not None:
            assert got == want, path
        PINS[path] = got
    oracle = json.loads(ORACLE.read_bytes())
    rep = oracle["representation"]
    components = {(c["record_key"], c["semantic_key"]): c for c in rep["components"]}
    sized = sorted(
        key
        for key, c in components.items()
        if any(f["family"] == "creature_size" for f in c["facts"])
    )
    assert not any(
        f["family"] == "creature_speed"
        for c in components.values()
        for f in (*c["facts"], *(g for o in c.get("options", []) for g in o["facts"]))
    ), "the accepted package already types a creature Speed"
    c9 = {
        (r["record_key"], r["component_key"]): r
        for r in json.loads(C9_CORRESPONDENCE.read_bytes())
    }
    assert sorted(c9) == sized, sorted(set(c9) ^ set(sized))

    # Shape-Shift traits that give form speeds, by file and line.
    shape_shift = {
        (file, n + 1)
        for file in TEMPLATE_FILES
        for n, x in enumerate(lines(file))
        if SHAPE_SHIFT_SPEED.match(x)
    }

    claimed: dict[tuple[str, int], tuple[str, str]] = {}
    claimed_traits: dict[tuple[str, int], tuple[str, str]] = {}
    facts: list[dict[str, Any]] = []
    corr: list[dict[str, Any]] = []
    reading_count: collections.Counter[str] = collections.Counter()
    mode_count: collections.Counter[str] = collections.Counter()
    headers = sorted((r["file"], r["header_line"], key) for key, r in c9.items())
    for key in sized:
        row = c9[key]
        src = lines(row["file"])
        ac, last = row["stat_block_lines"]
        found = [
            (n + 1, src[n]) for n in range(ac - 1, last) if src[n].startswith("**Speed**")
        ]
        assert len(found) == 1, (key, found)
        line_no, quote = found[0]
        m = SPEED_LINE.match(quote)
        assert m, quote
        typed, readings = parse_speed(m.group("list"))
        claimed[(row["file"], line_no)] = key
        # A Shape-Shift trait with form speeds belongs to the nearest stat
        # block header above it in the same file.
        traits = sorted(
            n
            for f, n in shape_shift
            if f == row["file"]
            and max((h for f2, h, _ in headers if f2 == f and h < n), default=-1)
            == row["header_line"]
        )
        assert len(traits) <= 1, (key, traits)
        shape: dict[str, Any] | None = None
        if traits:
            (n,) = traits
            claimed_traits[(row["file"], n)] = key
            true_form = [f for f in typed if len(f) == 3]
            shape = {
                "source": {"file": row["file"], "line": n, "quote": src[n - 1]},
                "facts": parse_shape_shift(src[n - 1], true_form),
            }
            readings.append({"entry": f"{row['file']}:{n} Shape-Shift", "reading": "form"})
        _check_scopes([*typed, *(shape["facts"] if shape else [])], str(key))
        for t in (*typed, *(shape["facts"] if shape else [])):
            mode_count[t["mode"]] += 1
            for field in READINGS:
                if field in t:
                    reading_count[field] += 1
        facts.append(
            {
                "record_key": key[0],
                "component_key": key[1],
                "facts": typed,
                "readings": readings,
                "shape_shift": shape,
                "source": {"file": row["file"], "line": line_no, "quote": quote},
            }
        )
        corr.append(
            {
                "record_key": key[0],
                "component_key": key[1],
                "file": row["file"],
                "header_line": row["header_line"],
                "stat_block_lines": [ac, last],
                "speed_line": line_no,
                "quote": quote,
                "shape_shift_line": shape["source"]["line"] if shape else None,
                "typed": [_label(t) for t in (*typed, *(shape["facts"] if shape else []))],
                "readings": [r["reading"] for r in readings],
                "claim_spans": row["claim_spans"],
                "batch": row["batch"],
                "c9_form": row["form"],
            }
        )

    # Bijection: every printed Speed line in the template files belongs to
    # exactly one profile, and every Shape-Shift form-speed trait to one.
    every = {
        (file, n + 1)
        for file in TEMPLATE_FILES
        for n, x in enumerate(lines(file))
        if x.startswith("**Speed**")
    }
    assert set(claimed) == every, sorted(every ^ set(claimed))
    assert len(set(claimed.values())) == len(claimed)
    assert set(claimed_traits) == shape_shift, sorted(shape_shift ^ set(claimed_traits))

    by_batch: dict[str, collections.Counter[str]] = collections.defaultdict(
        collections.Counter
    )
    for row in corr:
        by_batch[row["batch"]]["components"] += 1
        by_batch[row["batch"]]["facts"] += len(row["typed"])
    inventory = {
        "candidate_id": "211-C10-creature-speed",
        "schema": SCHEMA["version"],
        "profiles": len(corr),
        "printed_speed_lines": len(every),
        "shape_shift_traits": len(shape_shift),
        "typed_facts": sum(len(r["typed"]) for r in corr),
        "typed_by_mode": dict(sorted(mode_count.items())),
        "typed_with_schema_23_field": dict(sorted(reading_count.items())),
        "profiles_with_qualified_speeds": sum(1 for r in corr if r["readings"]),
        "held": 0,
        "touched_batches": {
            b: dict(sorted(c.items())) for b, c in sorted(by_batch.items())
        },
        "why": "a GameMaster creature's move is priced from its own Speed; "
        "without a typed walking Speed every creature move is refused (#211 "
        "M2b3c1)",
    }
    candidate = {
        "candidate_id": "211-C10-creature-speed",
        "status": "RAW CANDIDATE: not accepted, minted, recorded or published",
        "anchored_successor_sha256": PINS[ORACLE],
        "schema": SCHEMA,
        "pins": {
            str(p.relative_to(REPO)).replace("\\", "/"): h for p, h in PINS.items()
        },
        "interpretations": INTERPRETATIONS,
        "readings": READINGS,
        "facts": facts,
    }
    for name, data in (
        ("c10.json", candidate),
        ("correspondence.json", corr),
        ("inventory.json", inventory),
    ):
        text = json.dumps(data, indent=1, ensure_ascii=False, sort_keys=True) + "\n"
        (HERE / name).write_bytes(text.encode("utf-8"))
        print(name, hashlib.sha256(text.encode("utf-8")).hexdigest())


def _label(fact: dict[str, Any]) -> str:
    extra = [
        f"{k}={fact[k]}" for k in READINGS if k in fact
    ]
    return " ".join([fact["mode"], str(fact["feet"]), *extra])


if __name__ == "__main__":
    main()
