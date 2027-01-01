# ruff: noqa: E501  (source lines are asserted verbatim)
"""CRD Issue 15d -- derive raw candidate C29: printed creature senses (#231 M2).

REVIEW MATERIAL ONLY: accepts, records and changes nothing. Standard library
only, so it reads no project code. From the checkout root:

    python -I review-15d-m2/native-c29/candidate/derive_c29.py

A narrow successor to C28. Every stat block's **Senses** line (animals.md,
monsters-A-Z.md, spells.md, magic-items.md) gives one ``sensory_capability``
grant per printed sense, on that stat block's header component (the C27
component holding its ``creature_skills``). Passive Perception is **derived**,
never typed: 10 + the stat block's Perception bonus, else its Wisdom modifier,
proved equal to the printed number on every line (``passive_perception.json``).

Each fact's span is the Senses paragraph's accepted span: the one span C27's
review units name as the source of that component's ``creature_experience_points``
rule (C16 typed the XP from the CR line, which shares the paragraph). Its length
must equal the paragraph's text. Where the Senses line is its own paragraph
(Will-o'-Wisp, Winter Wolf, Worg, Wraith: the CR line is not in it), the lead
is the one span bound to this component alone with the paragraph's length: by
ownership and length, not by an accepted claim, so the builder's ``--dry``
search is what confirms those four. Every lead span is bound to its component
alone (asserted).

Base: the recorded C27 oracle is the authority for components, spans, bindings
and batches. The default base is **recorded C28** (``RECORDED_C28``, committed in
ec968d34), which must leave every header component exactly as C27 has it. The
simulated C28 preview (``--base PREVIEW --base-sha PREVIEW_SHA``) is retired.

Writes ``c29.json``, ``span_leads.json`` and ``passive_perception.json``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SOURCES = "docs/sources/community/dnd-5e-srd-markdown"
FILES = ("animals.md", "monsters-A-Z.md", "spells.md", "magic-items.md")
C27 = "src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c27.json"
C27_SHA = "919da727a285b704fd216b4f9b7795d7364a26fb6f370e1c7ab3ca89628f392b"  # pragma: allowlist secret
PREVIEW = (
    "review-15d-m2/native-c28/preview/srd-5-2-1-corpus-8781d4e0-a3b-c28-PREVIEW.json"
)
PREVIEW_SHA = "e5bc63b33351ddecbce218e8370f0e270ea6cb8ea8cf8c03d1208d38293c0582"  # pragma: allowlist secret
RECORDED_C28 = "src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c28.json"
RECORDED_C28_SHA = "344bb8a83546b4188e4e5997194f46b738f96b30251927c3125a8213ae15aca6"  # pragma: allowlist secret
C28 = ".claude-pr/m2-native/frozen-inc13/c28.json"
C28_SHA = "8f67d58055e9d4119354b9978670e032549647ca0159316f2eb0b1fff91872f7"  # pragma: allowlist secret
SCHEMA_40 = "5d-representation-schema-40"
SCHEMA_41 = "5d-representation-schema-41"
SENSES = ("Blindsight", "Darkvision", "Tremorsense", "Truesight")
UNIMPEDED = " (unimpeded by magical Darkness)"
GRANT = r"(Blindsight|Darkvision|Tremorsense|Truesight) (\d+) ft\.((?: \(unimpeded by magical Darkness\))?)"
LINE = re.compile(
    rf"\*\*Senses\*\* (?:(?P<grants>{GRANT}(?:, {GRANT})*)(?:; |, ))?"
    r"Passive Perception (?P<pp>\d+)(?: ?<br>)?[ ]*"
)
ANY_GRANT = re.compile(r"(Blindsight|Darkvision|Tremorsense|Truesight) \d+ ft\.")
#: The batches' accepted renders: each anchor's identity and schema are C27's.
#: animals and spell-descriptions: C16's renders recovered under
#: .claude-pr/m2-builder29/ (Codex-verified), sha-checked like the others.
RENDERS = {
    "monsters": (
        "review-15d-m1/native-c27/preview/monsters-C27-PROPOSAL.json",
        "d26257da94534fbe1a628dde78dcc8c115e2829d84b0b466819cf11568f5a0fb",
    ),
    "magic-items": (
        "review-15d-m1/native-c24/preview/magic-items-C24-PROPOSAL.json",
        "2fb0d9cc42b8f70ddcc97a64df83c991e05cf8ebf018c4079043419968832580",
    ),
    "animals": (
        ".claude-pr/m2-builder29/animals-C16-PROPOSAL.json",
        "c717d2ef6b1839a723330bc63aa639a53ed2ebac1a08a6bb2dcd7a83fb97dae6",
    ),
    "spell-descriptions": (
        ".claude-pr/m2-builder29/spell-descriptions-C16-PROPOSAL.json",
        "3f1876b71e57751e3584a2edcd4ccd92c18ab309635b532f4384f9b09bac1a0d",
    ),
}
RENDER_SOURCE = {
    "monsters": "review-15d-m1/native-c27/reports/c27-preview.json (rendered_proposal_sha256)",
    "magic-items": "review-15d-m1/native-c24/reports/c24-preview.json (rendered_proposal_sha256)",
    "animals": "review-15d-m1/native-c16/reports/c16-preview.json (rendered_proposal_sha256); recovered render on disk, Codex-verified",
    "spell-descriptions": "review-15d-m1/native-c16/reports/c16-preview.json (rendered_proposal_sha256); recovered render on disk, Codex-verified",
}
#: The general rules a creature grant relies on, typed by C28 (frozen inc13).
GLOSSARY_RULES = {
    "glossary.blindsight/blindsight": {
        "sees_in_range_unless_total_cover",
        "sees_invisible_in_range",
    },
    "glossary.darkvision/darkvision": {
        "sees_dim_light_as_bright_in_range",
        "sees_darkness_as_dim_in_range",
    },
    "glossary.tremorsense/tremorsense": {
        "pinpoints_on_shared_surface_in_range",
        "cant_detect_in_air",
        "not_a_form_of_sight",
    },
    "glossary.truesight/truesight": {
        "sees_in_normal_and_magical_darkness_in_range",
        "sees_invisible_in_range",
    },
}
READINGS = {
    "c27_reading_stat_block_senses_corrected": (
        "CORRECTS C28 reading stat_block_senses_format_only (frozen inc13 reviewed.json, "
        "'Each stat block's own senses and Passive Perception stay its C27 facts'). "
        "That holds for Passive Perception only. C27 types no creature sense at all "
        "(0 sensory_capability facts on 336 stat-block components); the named senses were "
        "bound prose. C29 types them here. The format rows glossary.stat_block/senses and "
        "monsters.parts_of_a_stat_block/senses stay out (format only), unchanged."
    ),
    "passive_perception_derived": (
        "Passive Perception is derived, never typed: 10 + the stat block's Perception "
        "bonus (creature_skills), else its Wisdom modifier (creature_ability_score). "
        "Equal to the printed number on all 336 Senses lines (passive_perception.json)."
    ),
    "printed_sense_is_the_stat_blocks": (
        "Each printed sense and range is the stat block's fact (effective SRD). Whether a "
        "target is within range, behind Total Cover, airborne, on the same surface, in "
        "which light, or Invisible is the scene's or the GameMaster's judgment; the "
        "glossary rules C28 typed state what each sense then perceives."
    ),
    "unimpeded_is_darkvision_only": (
        "'(unimpeded by magical Darkness)' is printed on seven Darkvision grants only "
        "(monsters-A-Z.md :1155, :1317, :2414, :3529, :9668, :9922, :10605); "
        "sensory_capability.unimpeded_by_magical_darkness is true on exactly those and "
        "refused on any other sense or a removal."
    ),
    "tremorsense_is_not_sight": (
        "A Tremorsense grant perceives through the ground only: glossary.tremorsense "
        "not_a_form_of_sight and cant_detect_in_air (rules-glossary.md:1475, typed in C28). "
        "It never makes its holder see, never pierces darkness, Invisibility or obscurement "
        "as sight, and never answers whether the creature can see a target."
    ),
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def unquote(line: str) -> str:
    return line[2:] if line.startswith("> ") else ("" if line == ">" else line)


def paragraph(lines: list[str], n: int) -> range:
    """0-based indices of the paragraph holding 0-based line *n*."""
    a = n
    while a > 0 and unquote(lines[a - 1]).strip() and not lines[a - 1].startswith("#"):
        a -= 1
    b = n
    while (
        b + 1 < len(lines)
        and unquote(lines[b + 1]).strip()
        and not lines[b + 1].startswith("#")
    ):
        b += 1
    return range(a, b + 1)


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def senses_lines() -> list[dict[str, Any]]:
    """Every Senses line, parsed by the closed grammar (a full match or stop)."""
    out = []
    for name in FILES:
        lines = (REPO / SOURCES / name).read_text(encoding="utf-8").splitlines()
        heading = None
        for i, line in enumerate(lines):
            if m := re.match(r"#{2,6}\s+(.*)", line):
                heading = m.group(1)
            if "**Senses**" not in line:
                continue
            m = LINE.fullmatch(line)
            assert m, (name, i + 1, line)
            grants = list(re.finditer(GRANT, m.group("grants") or ""))
            assert ", ".join(g.group(0) for g in grants) == (
                m.group("grants") or ""
            ), line
            assert heading is not None
            para = paragraph(lines, i)
            out.append(
                {
                    "file": name,
                    "line": i + 1,
                    "quote": line,
                    "heading": heading,
                    "passive_perception": int(m.group("pp")),
                    "grants": [
                        {
                            "clause": g.group(0),
                            "sense": g.group(1).lower(),
                            "range_feet": int(g.group(2)),
                            "unimpeded": bool(g.group(3)),
                        }
                        for g in grants
                    ],
                    # The leaf is the paragraph's lines joined by spaces; one
                    # source line keeps its trailing spaces (the silver dragons').
                    "texts": {
                        " ".join(unquote(lines[j]).strip() for j in para),
                        " ".join(
                            unquote(lines[j]).lstrip().rstrip("\n") for j in para
                        ).rstrip(),
                    },
                }
            )
    return out


def grant_phrases_only_on_senses_lines() -> int:
    """A grant phrase on any other SRD line would make a clause's span search
    ambiguous; there is none (asserted across every pinned file)."""
    seen = 0
    for path in sorted((REPO / SOURCES).glob("*.md")):
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if ANY_GRANT.search(line):
                assert "**Senses**" in line, (path.name, i, line)
                seen += 1
    return seen


def header_components(oracle: dict[str, Any]) -> dict[str, dict[str, Any]]:
    rep = oracle["representation"]
    kind = {r["semantic_key"]: r["kind"] for r in rep["records"]}
    out: dict[str, dict[str, Any]] = {}
    for c in rep["components"]:
        if kind.get(c["record_key"]) == "creature" and any(
            f["family"] == "creature_skills" for f in c["facts"]
        ):
            name = c["record_key"].split(".")[-1]
            assert name not in out, ("two header components", name)
            out[name] = c
    return out


def derived_passive(c: dict[str, Any]) -> tuple[int, str]:
    skills = {
        s["skill"]: s["bonus"]
        for f in c["facts"]
        if f["family"] == "creature_skills"
        for s in f["skills"]
    }
    if "perception" in skills:
        return 10 + skills["perception"], "creature_skills.perception"
    (wis,) = [
        f
        for f in c["facts"]
        if f["family"] == "creature_ability_score" and f["ability"] == "wisdom"
    ]
    mod = wis["modifier"] if wis["modifier"] is not None else (wis["score"] - 10) // 2
    return 10 + mod, "creature_ability_score.wisdom"


def xp_spans(oracle: dict[str, Any]) -> dict[tuple[str, str], set[str]]:
    """Each component's accepted source spans for its creature_experience_points rule."""
    out: dict[tuple[str, str], set[str]] = {}
    for unit in oracle["review_units"]:
        for r in unit["expected_rules"]:
            if r.get("fact_family") == "creature_experience_points":
                out.setdefault((r["record_key"], r["component_key"]), set()).update(
                    r["source_span_ids"]
                )
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", type=Path, default=REPO / RECORDED_C28)
    parser.add_argument("--base-sha", default=RECORDED_C28_SHA)
    parser.add_argument("--out", type=Path, default=HERE)
    args = parser.parse_args()
    assert sha(REPO / C27) == C27_SHA, "the recorded C27 oracle has changed"
    assert sha(args.base) == args.base_sha, "the base moved"
    assert sha(REPO / C28) == C28_SHA, "frozen inc13 moved"
    c27 = json.loads((REPO / C27).read_text(encoding="utf-8"))
    base = json.loads(args.base.read_text(encoding="utf-8"))
    simulated = args.base.resolve() == (REPO / PREVIEW).resolve()
    assert base["representation_schema"]["version"] == SCHEMA_40, base[
        "representation_schema"
    ]

    heads = header_components(c27)
    base_heads = header_components(base)
    assert len(heads) == len(base_heads) == 336
    for name, c in heads.items():
        # C28 leaves every stat block exactly as C27 accepted it.
        assert base_heads[name] == c, ("base moved a header component", name)
        assert (
            c["handling"] == "mixed" and c["irreducibility_reason_code"] is None
        ), name
        assert not any(f["family"] == "sensory_capability" for f in c["facts"]), name

    # The general rules each grant relies on are already typed (C28).
    c28 = json.loads((REPO / C28).read_text(encoding="utf-8"))
    for rule_key, rules in GLOSSARY_RULES.items():
        got = {
            f["fact"]["rule"]
            for f in c28["facts"]
            if f"{f['record_key']}/{f['component_key']}" == rule_key
            and f["fact"]["family"] == "perception_rule"
        }
        assert got == rules, (rule_key, got)

    rep = c27["representation"]
    span_len = {s["span_id"]: s["char_end"] - s["char_start"] for s in c27["spans"]}
    span_batch = {r["span_id"]: r["batch_id"] for r in c27["acceptance"]["records"]}
    bound: dict[tuple[str, str], set[str]] = {}
    for b in rep["prose_bindings"]:
        bound.setdefault((b["record_key"], b["component_key"]), set()).add(b["span_id"])
    users: dict[str, int] = {}
    for b in rep["prose_bindings"]:
        users[b["span_id"]] = users.get(b["span_id"], 0) + 1
    xp = xp_spans(c27)
    anchors = {a["batch_id"]: a for a in c27["acceptance"]["schema_anchors"]}
    files = {
        n: (REPO / SOURCES / n).read_text(encoding="utf-8").splitlines() for n in FILES
    }

    facts: list[dict[str, Any]] = []
    leads: list[dict[str, Any]] = []
    passive: list[dict[str, Any]] = []
    for row in senses_lines():
        c = heads[slug(row["heading"])]
        key = (c["record_key"], c["semantic_key"])
        derived, basis = derived_passive(c)
        assert derived == row["passive_perception"], (row["file"], row["line"], derived)
        (span,) = xp[key]
        assert span in bound[key], ("the XP span is not bound here", key)
        lengths = {len(t) for t in row["texts"]}
        how = "creature_experience_points source span (C16), length-equal to the Senses paragraph"
        if span_len[span] not in lengths:
            # The Senses line is its own paragraph (the CR line is not in it):
            # the one span bound to this component alone with its length.
            (span,) = [
                s for s in bound[key] if users[s] == 1 and span_len[s] in lengths
            ]
            how = "the one span bound to this component alone, length-equal to the Senses paragraph (the CR line is a separate paragraph)"
        assert users[span] == 1, ("a lead span is shared", key, span)
        # Every Senses line is led, a passive-only one too (it states no fact).
        passive.append(
            {
                "component": "/".join(key),
                "file": row["file"],
                "line": row["line"],
                "printed": row["passive_perception"],
                "derived": derived,
                "from": basis,
                "senses_span": span,
                "senses_span_how": how,
            }
        )
        for g in row["grants"]:
            assert files[row["file"]][row["line"] - 1].count(g["clause"]) == 1, g
            payload: dict[str, Any] = {
                "family": "sensory_capability",
                "sense": g["sense"],
                "can_perceive": True,
                "range_feet": g["range_feet"],
            }
            if g["unimpeded"]:
                assert g["sense"] == "darkvision", row
                payload["unimpeded_by_magical_darkness"] = True
            facts.append(
                {
                    "record_key": key[0],
                    "component_key": key[1],
                    "fact": payload,
                    "source": {
                        "file": row["file"],
                        "line": row["line"],
                        "quote": row["quote"],
                        "clause": g["clause"],
                    },
                }
            )
            leads.append(
                {
                    "component": "/".join(key),
                    "family": "sensory_capability",
                    "clauses": [
                        {"clause": g["clause"], "line": row["line"], "span_id": span}
                    ],
                    "spans": [span],
                    "how": how,
                    "batch": span_batch[span],
                }
            )

    phrases = grant_phrases_only_on_senses_lines()
    assert phrases == len(passive) - sum(
        1 for r in senses_lines() if not r["grants"]
    ), phrases
    batches: dict[str, list[str]] = {}
    for lead in leads:
        if lead["component"] not in batches.setdefault(lead["batch"], []):
            batches[lead["batch"]].append(lead["component"])
    accepted = []
    for b in sorted(batches):
        path, render = RENDERS[b]
        if path is not None:
            assert sha(REPO / path) == render, (b, "render moved")
        accepted.append(
            {
                "batch": b,
                "bound_by": "recorded C27's schema anchor for " + b,
                "identity": anchors[b]["proposal_identity"],
                "schema": anchors[b]["schema_version"],
                "path": path,
                "rendered_sha256": render,
                "render_pinned_in": RENDER_SOURCE[b],
            }
        )
    count = {
        s.lower(): sum(1 for f in facts if f["fact"]["sense"] == s.lower())
        for s in SENSES
    }
    unimpeded = [f for f in facts if f["fact"].get("unimpeded_by_magical_darkness")]
    components = sorted({f"{f['record_key']}/{f['component_key']}" for f in facts})
    assert (len(facts), len(components), len(unimpeded)) == (309, 257, 7), (
        len(facts),
        len(components),
        len(unimpeded),
    )
    assert count == {
        "blindsight": 82,
        "darkvision": 204,
        "tremorsense": 6,
        "truesight": 17,
    }, count

    pins = {
        C27: C27_SHA,
        (
            PREVIEW if simulated else args.base.resolve().relative_to(REPO).as_posix()
        ): sha(args.base),
        C28: C28_SHA,
        **{f"{SOURCES}/{n}": sha(REPO / SOURCES / n) for n in FILES},
    }
    candidate: dict[str, Any] = {
        "candidate_id": "15d-C29-m2-printed-creature-senses-increment-1",
        "status": "RAW CANDIDATE: not accepted, recorded or published",
        "dry_run_base": simulated,
        "base_note": (
            (
                "Tentative base: the simulated C28 preview (frozen inc13), for offline work "
                "only. Rebase to recorded C28 with --base/--base-sha; every check reruns."
            )
            if simulated
            else "Recorded C28 (--base/--base-sha); every check reran on it."
        ),
        "anchored_successor_sha256": sha(args.base),
        "baseline": {
            "successor": "C28",
            "oracle": args.base.name,
            "release_version": base["release_binding"]["release_version"],
            "schema": base["representation_schema"]["version"],
        },
        "schema_delta": {
            "to": SCHEMA_41,
            "new_families": [],
            "new_vocabulary": [],
            "new_vocabulary_members": {"Sense": ["blindsight", "truesight"]},
            "new_fields_on_accepted_families": {
                "sensory_capability": ["unimpeded_by_magical_darkness"]
            },
            "new_value_objects": [],
            "reused_families": ["sensory_capability"],
        },
        "pins": pins,
        "batches": {b: sorted(v) for b, v in sorted(batches.items())},
        "batch_anchors": {
            b: {k: anchors[b][k] for k in ("proposal_identity", "schema_version")}
            for b in sorted(batches)
        },
        "accepted_proposals": accepted,
        "facts": facts,
        "fact_qualifiers": [],
        "component_applicability": [],
        "handling_moves": [],
        "facts_added_to_mixed": [
            {"record_key": k.split("/")[0], "component_key": k.split("/")[1]}
            for k in components
        ],
        "reasons_kept": [],
        # C28's candidate shape, so its builder's reads hold unchanged.
        "facts_added_to_structured": [],
        "determinations": {},
        "rulings": {},
        "left_prose_bound_added": [],
        "supersedes_deferrals": [],
        "accepted_proposals_how": (
            "Each touched batch's accepted render at its recorded C27 anchor: "
            "monsters (C27), magic-items (C24), animals and spell-descriptions (C16, "
            "recovered) on disk, each sha-checked against its pinned render."
        ),
        "not_in_this_candidate": [
            {
                "what": "every C17 to C28 fact",
                "why": "carried from the base unchanged; C29 adds only the 309 grants",
            },
            {
                "what": "Passive Perception",
                "why": "derived (10 + Perception bonus, else Wisdom modifier), never typed; 336 = 336",
            },
            {
                "what": "Truesight against illusions, shape-shifters and the Ethereal Plane",
                "why": "M4 (S-creature-senses); the grant and C28's glossary rules are typed, the uses are not",
            },
            {
                "what": "range, Total Cover, light level, Invisible, airborne, shared surface",
                "why": "scene facts: the GameMaster's or #211's, never inferred",
            },
        ],
        "counts": {
            "senses_lines": len(passive),
            "passive_only_lines": sum(1 for r in senses_lines() if not r["grants"]),
            "grants": len(facts),
            "components": len(components),
            "by_sense": count,
            "unimpeded_by_magical_darkness": [
                f"{f['source']['file']}:{f['source']['line']}" for f in unimpeded
            ],
            "grant_phrases_in_srd": phrases,
        },
        "readings_to_check": READINGS,
    }
    out = args.out
    if simulated:
        assert out.resolve() == HERE, "the simulated base writes only here"
    text = json.dumps(candidate, indent=1, sort_keys=True, ensure_ascii=False) + "\n"
    (out / "c29.json").write_text(text, encoding="utf-8", newline="\n")
    cand_sha = sha(out / "c29.json")
    for name, body in (
        (
            # The builder reads these two back from reviewed.json, as for C28.
            "reviewed.json",
            {"accepted_proposals": accepted, "readings_to_check": READINGS},
        ),
        (
            "span_leads.json",
            {
                "candidate_sha256": cand_sha,
                "bindings_read": True,
                "leads": leads,
                "missing": [],
                "rule": "each lead is the component's creature_experience_points source span; its length equals the Senses paragraph's text",
                "srd_sha256": {n: sha(REPO / SOURCES / n) for n in FILES},
            },
        ),
        (
            "passive_perception.json",
            {
                "candidate_sha256": cand_sha,
                "rule": "10 + Perception bonus (creature_skills), else 10 + Wisdom modifier",
                "lines": passive,
                "mismatches": [p for p in passive if p["printed"] != p["derived"]],
            },
        ),
    ):
        (out / name).write_text(
            json.dumps(body, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    print(
        len(facts),
        "facts on",
        len(components),
        "components;",
        count,
        len(unimpeded),
        "unimpeded;",
        "batches",
        {b: len(v) for b, v in batches.items()},
        "; passive",
        len(passive),
        "derived, 0 mismatches;",
        "DRY RUN base" if simulated else "recorded base",
        cand_sha,
    )


if __name__ == "__main__":
    main()
