"""The SRD 5.2.1 source-to-play inventory — CRD Issue 15d (#231).

One row per accepted 5d record and per accepted 5d component of the committed
effective successor, generated from that artifact outward, never from the
capability manifest inward: a rule with no operation yet still has a row.

A row has two halves. The *generated* half (identity, kind, parent, source
anchor, handling, judgment code, fact families, option keys, an evidence
digest, and the joins to the manifest's governing components, the creature
roster and the Initiative roster) is rebuilt from the accepted artifact and
the pinned source on every check and must equal the checked-in copy. The
*reviewed* half (disposition, owner, milestone, proof, note) is preserved
across regeneration by identity.

The check (:func:`check`) fails on a missing, duplicate or unexplained
identity, a stale generated field, a closed claim without proof applicable
to the current binding, a proof whose evidence digest no longer matches, and
an exception disposition the Owner has not approved for that exact digest.
Release mode additionally fails on any row that is not closed.

Nothing here decides a disposition. Every new row starts ``open`` with an
owner and a provisional milestone; closing a row needs linked proof, and
classifying one as non-mechanical or wholly GameMaster-judged needs an Owner
approval recorded in the approvals ledger.
"""

from __future__ import annotations

import ast
import hashlib
import json
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cache
from pathlib import Path
from typing import Any
from uuid import UUID

__all__ = [
    "APPROVALS_PATH",
    "CLOSED",
    "INVENTORY_PATH",
    "Disposition",
    "Membership",
    "Report",
    "check",
    "generate_membership",
    "load_approvals",
    "load_inventory",
    "merge",
    "serialize_inventory",
]

REPO_ROOT = Path(__file__).resolve().parents[4]
INVENTORY_DIR = REPO_ROOT / "docs/architecture/issue-15d-srd-inventory"
INVENTORY_PATH = INVENTORY_DIR / "inventory.json"
APPROVALS_PATH = INVENTORY_DIR / "approvals.json"
#: The accepted C5 creature capability the roster is generated from
#: (tests/pipeline/rpg/test_creature_roster.py pins it to roster.py).
CREATURE_CAPABILITY = (
    REPO_ROOT / ".claude/review-notes/issue-15c-implementation/candidate-c5/"
    "capability.json"
)
OWNER = "crd-15d"


class Disposition(StrEnum):
    OPEN = "open"
    #: A precise, tested refusal before any incorrect result or mutation. It
    #: protects play but is not playability: still open at release.
    GUARDED_REFUSAL = "guarded_refusal"
    PLAYABLE = "playable"
    #: Proposed for Owner approval; open until approved.
    PROPOSED_NONMECHANICAL = "proposed_nonmechanical"
    PROPOSED_GM_JUDGED = "proposed_gm_judged"
    #: Owner-approved exceptions, each pinned in the approvals ledger.
    NONMECHANICAL = "nonmechanical"
    GM_JUDGED = "gm_judged"


CLOSED = frozenset(
    {Disposition.PLAYABLE, Disposition.NONMECHANICAL, Disposition.GM_JUDGED}
)
_PROVEN = frozenset({Disposition.PLAYABLE, Disposition.GUARDED_REFUSAL})
_APPROVED = frozenset({Disposition.NONMECHANICAL, Disposition.GM_JUDGED})
REVIEWED_FIELDS = ("disposition", "owner", "milestone", "proof", "note")
MILESTONES = ("M1", "M2", "M3", "M4")

#: The starting priority findings of #231, each anchored to the component
#: whose rule the finding concerns. Milestone 1 must witness each one or
#: refuse it precisely before any incorrect result.
PRIORITY_FINDINGS: dict[str, str] = {
    "character_origins.dwarf/dwarven_resilience": (
        "character damage can apply full Poison damage when the recorded "
        "responses omit the species-granted resistance"
    ),
    "feats.boon_of_the_night_spirit/shadowy_form": (
        "conditional resistance in Dim Light or Darkness (not Psychic or "
        "Radiant) can be overlooked when absent from recorded responses"
    ),
    "classes.cleric.divine_order/thaumaturge": (
        "check path omits the Wisdom-modifier bonus on Intelligence (Arcana "
        "or Religion)"
    ),
    "classes.druid.primal_order/magician": (
        "check path omits the Wisdom-modifier bonus on Intelligence (Arcana "
        "or Nature)"
    ),
    "classes.paladin.oath_of_devotion.aura_of_devotion/aura_of_devotion": (
        "subclass ownership can trigger high-level guards early; prove a "
        "level-3 Devotion Paladin can save"
    ),
    "classes.paladin.aura_of_protection/aura_of_protection": (
        "external aura discovery omits the start-turn death save; an ally's "
        "aura in and out of range"
    ),
    "classes.barbarian.unarmored_defense/unarmored_defense": (
        "can block an armored target before the worn armor is evaluated"
    ),
    "classes.monk.unarmored_defense/unarmored_defense": (
        "can block an armored target before the worn armor is evaluated"
    ),
    "monsters.zombies.zombie/traits": (
        "generic monster death misses the typed Undead Fortitude"
    ),
    "monsters.troll.troll/traits": (
        "generic monster death misses source-defined regeneration and its "
        "suppression"
    ),
    "magic_items.ring_of_feather_falling/ring_of_feather_falling": (
        "fall path misses the protected fall"
    ),
    "classes.monk.slow_fall/slow_fall": (
        "fall path misses the optional Slow Fall reduction"
    ),
    "glossary.falling/fall_damage": "protected versus ordinary falls",
    "character_origins.halfling/luck": (
        "detected on checks and saves, missed on attacks"
    ),
    "classes.rogue.stroke_of_luck/stroke_of_luck": (
        "separate post-roll effect; the earlier Sneak Attack refusal can mask "
        "its omission"
    ),
    "classes.rogue.sneak_attack/sneak_attack": (
        "refused today; can mask Stroke of Luck and other omissions"
    ),
    "glossary.heroic_inspiration/heroic_inspiration": (
        "stored; a sourced reroll versus a result replacement"
    ),
    "character_origins.orc/relentless_endurance": (
        "zero-HP trigger: use versus decline"
    ),
    "character_origins.goliath/giant_ancestry": (
        "optional damage-reduction/benefit use versus decline"
    ),
    "classes.ranger.hunter.defensive_tactics/defensive_tactics": (
        "check the earlier Defensive Tactics refusal before claiming a Hunter "
        "attack silently passed"
    ),
    "classes.fighter.champion.survivor/heroic_rally": (
        "Champion start-turn benefit missing from the turn path"
    ),
    "classes.fighter.champion.remarkable_athlete/remarkable_athlete": (
        "Champion benefit missing from the Initiative path"
    ),
    "classes.rogue.thief.thiefs_reflexes/thiefs_reflexes": (
        "Thief benefit missing from the encounter-order path"
    ),
}

_MARTIAL = ("barbarian", "fighter", "monk", "rogue", "paladin", "ranger")


def provisional_milestone(row: Mapping[str, Any], spell_level: int | None) -> str:
    """A provisional milestone for a new open row, by family (#231 Delivery
    milestones). Reviewers move a row; regeneration keeps their choice."""
    ident, kind = str(row["id"]), str(row["kind"])
    if ident in PRIORITY_FINDINGS:
        return "M1"
    if kind == "creature":
        # Initiative authority for every profile is milestone 1; the rest of
        # a stat block's traits and entries close in milestone 4.
        return "M1" if row["component"] is None else "M4"
    if "multiclass" in ident:
        return "M4"  # multiclass progression closes in milestone 4
    if kind in ("character_creation", "character_advancement"):
        return "M1"  # sheet legality at creation and advancement (AC2)
    if kind in ("class", "class_feature"):
        cls = ident.split(".")[1].split("/")[0]
        return "M2" if cls in _MARTIAL else "M3"
    if kind == "spell":
        return "M3" if spell_level is not None and spell_level <= 3 else "M4"
    if kind == "feat":
        return "M4" if ident.startswith("feats.boon_of_") else "M2"
    if kind in ("magic_item", "gameplay_tool"):
        return "M4"
    if ident.startswith("spells."):
        return "M3"
    if ident.startswith(("gameplay_toolbox.", "magic_items.")):
        return "M4"
    return "M2"


# ---------------------------------------------------------------------------
# Generation
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Membership:
    header: dict[str, Any]
    rows: dict[str, dict[str, Any]]
    spell_levels: dict[str, int] = field(default_factory=dict)


def _digest(value: object) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"))
    # Prefixed: a bare hex string reads as a secret to detect-secrets.
    return "sha256:" + hashlib.sha256(encoded.encode("utf-8")).hexdigest()


@cache
def _source_units(source_dir: Path) -> dict[str, tuple[str, int, int, str]]:
    """``leaf_id -> (file, file_index, line, heading)`` over the release's
    source files (the thirteen content files and the controlled Legal
    Information addition), computed exactly as CRD Issue 5c mints leaf
    identities."""
    from afterworlds.ingestion.corpus.hashing import content_id
    from afterworlds.ingestion.corpus.source_units import build_structure
    from afterworlds.ingestion.source.community_compare import CONTENT_FILES

    files = sorted((*CONTENT_FILES, "legal-information.md"))
    structure = build_structure(
        {f: (source_dir / f).read_text(encoding="utf-8") for f in files}
    )
    return {
        content_id("source-leaf", u.file, u.compact_start, u.compact_end): (
            u.file,
            u.file_index,
            u.line,
            " > ".join(u.heading_path),
        )
        for u in structure.units
    }


def _committed_oracle_path(package_uuid: str, release_version: str) -> Path:
    """The one committed, non-superseded artifact for the release, by the
    same rule :func:`oracle.committed_inputs_for` resolves it."""
    from afterworlds.ingestion.mechanical.oracle import (
        COMMITTED_ORACLE_DIR,
        SUPERSEDED_ORACLE_SHA256,
    )

    found = []
    for path in sorted(COMMITTED_ORACLE_DIR.glob("*.json")):
        if hashlib.sha256(path.read_bytes()).hexdigest() in SUPERSEDED_ORACLE_SHA256:
            continue
        binding = json.loads(path.read_bytes())["release_binding"]
        if (binding["package_uuid"], binding["release_version"]) == (
            package_uuid,
            release_version,
        ):
            found.append(path)
    if len(found) != 1:
        raise ValueError(f"{len(found)} committed artifacts claim {release_version}")
    return found[0]


@cache
def _projection_and_index(package_uuid: str, release_version: str) -> tuple[str, Any]:
    """The committed successor's projection and its effective index under the
    empty override set (the base binding every certificate pins)."""
    from afterworlds.ingestion.mechanical.oracle import (
        candidate_from_accepted_inputs,
        committed_inputs_for,
    )
    from afterworlds.ingestion.mechanical.projection import identify_projection
    from afterworlds.models.rules_package import RulesPackageBinding
    from afterworlds.services.dnd5e_state.authority import AuthorityIndex
    from afterworlds.services.rules_authority.application import apply_override_set
    from afterworlds.services.rules_authority.override_set import (
        EMPTY_OVERRIDE_SET_UUID,
        EffectiveOverrideSet,
    )

    inputs = committed_inputs_for(package_uuid, release_version)
    if inputs is None:
        raise ValueError(f"no committed authority for {release_version}")
    candidate = candidate_from_accepted_inputs(inputs)
    projection = identify_projection(candidate).projection_uuid
    binding = RulesPackageBinding(
        package_uuid=UUID(package_uuid),
        release_version=release_version,
        mechanical_projection_uuid=UUID(projection),
        override_set_uuid=UUID(EMPTY_OVERRIDE_SET_UUID),
    )
    order = {s.leaf_id: i for i, s in enumerate(candidate.classification.spans)}
    authority = apply_override_set(
        candidate,
        EffectiveOverrideSet(package_uuid, release_version, ()),
        binding,
        leaf_order=order,
    )
    return str(projection), AuthorityIndex.from_authority(authority)


def _governed_by(index: Any) -> dict[tuple[str, str], list[str]]:
    from afterworlds.pipeline.rpg.capability import (
        MANIFEST,
        CapabilityStatus,
        _governing,
    )

    out: dict[tuple[str, str], set[str]] = defaultdict(set)
    for operation, capability in MANIFEST.items():
        label = operation.value
        if capability.status is CapabilityStatus.HELD:
            label += " (held)"
        for key in _governing(index, operation):
            out[key].add(label)
    return {k: sorted(v) for k, v in out.items()}


def _creature_entries() -> dict[str, list[str]]:
    """``template -> ["<entry name>", ...]`` for every printed attack and
    save-effect entry of the accepted C5 creature capability."""
    entries = json.loads(CREATURE_CAPABILITY.read_bytes())["entries"]
    out: dict[str, list[str]] = defaultdict(list)
    for key, entry in entries.items():
        if entry.get("entry_kind") in ("attack", "save_effect"):
            out[key.split("#")[0]].append(key.split(":", 1)[1])
    return {k: sorted(v) for k, v in out.items()}


def generate_membership(
    payload: Mapping[str, Any] | None = None,
    *,
    oracle_path: Path | None = None,
    source_dir: Path | None = None,
) -> Membership:
    """Generate every row's generated half from the committed effective
    successor of the certified release.

    *payload* replaces the artifact's JSON for negative controls; the header
    still records the committed file's digest, so a mutated payload is
    checked against what it changes, not against itself.
    """
    from afterworlds.ingestion.source import community_compare as cc
    from afterworlds.pipeline.rpg import initiative_roster, roster
    from afterworlds.pipeline.rpg.capability import (
        ADAPTER_VERSION,
        CERTIFIED_RELEASE,
        EXCLUSIONS,
        MANIFEST_VERSION,
    )

    package_uuid, release_version = str(CERTIFIED_RELEASE[0]), CERTIFIED_RELEASE[1]
    path = oracle_path or _committed_oracle_path(package_uuid, release_version)
    raw = path.read_bytes()
    data = payload if payload is not None else json.loads(raw)
    projection, index = _projection_and_index(package_uuid, release_version)
    units = _source_units(source_dir or REPO_ROOT / cc.PIN_DIR)
    governed = _governed_by(index)
    creature_entries = _creature_entries()

    rep = data["representation"]
    span_leaf = {s["span_id"]: s["leaf_id"] for s in data["spans"]}
    spans: dict[tuple[str, str], set[str]] = defaultdict(set)
    for p in rep["prose_bindings"]:
        spans[(p["record_key"], p["component_key"])].add(p["span_id"])
    for p in rep["provenance"]:
        if p["target_kind"] != "relationship":  # keyed (record, component, ...)
            spans[(p["target_key"][0], p["target_key"][1])].add(p["span_id"])

    def anchor(span_ids: Iterable[str]) -> dict[str, str]:
        located = sorted(units[span_leaf[s]] for s in span_ids)
        if not located:
            raise ValueError("no source span")
        file, _index, line, heading = located[0]
        return {"source": f"{file}:{line}", "heading": heading}

    rows: dict[str, dict[str, Any]] = {}
    spell_levels: dict[str, int] = {}
    children: dict[str, list[str]] = defaultdict(list)
    kinds = {r["semantic_key"]: r["kind"] for r in rep["records"]}
    for c in rep["components"]:
        record, comp = c["record_key"], c["semantic_key"]
        ident = f"{record}/{comp}"
        if ident in rows:
            raise ValueError(f"duplicate component identity {ident}")
        children[record].append(comp)
        facts = list(c["facts"]) + [f for o in c["options"] for f in o["facts"]]
        for f in facts:
            if f["family"] == "spell_descriptor":
                spell_levels[record] = int(f["level"])
        own = spans.get((record, comp), set())
        if not own:
            raise ValueError(f"{ident} has no source span")
        row: dict[str, Any] = {
            "id": ident,
            "record": record,
            "component": comp,
            "kind": kinds[record],
            "anchor": anchor(own),
            "handling": c["handling"],
            "judgment": c["irreducibility_reason_code"],
            "facts": sorted({f["family"] for f in facts}),
            "options": [o["semantic_key"] for o in c["options"]],
            "governed_by": governed.get((record, comp), []),
            "digest": _digest({"component": c, "spans": sorted(own)}),
        }
        rows[ident] = row
    for r in rep["records"]:
        key = r["semantic_key"]
        if key in rows:
            raise ValueError(f"duplicate record identity {key}")
        comps = sorted(children.get(key, ()))
        if not comps:
            raise ValueError(f"record {key} has no component")
        row = {
            "id": key,
            "record": key,
            "component": None,
            "kind": r["kind"],
            "parent": r["parent_key"],
            "anchor": min(
                (rows[f"{key}/{c}"]["anchor"] for c in comps),
                key=lambda a: (
                    a["source"].split(":")[0],
                    int(a["source"].split(":")[1]),
                ),
            ),
            "components": comps,
            "digest": _digest({"record": r, "components": comps}),
        }
        if r["kind"] == "creature":
            printed = creature_entries.get(key, [])
            row["roster_admitted"] = [
                e for e in printed if f"{key}:{e}" in roster.EXECUTABLE
            ]
            row["roster_off"] = [
                e for e in printed if f"{key}:{e}" not in roster.EXECUTABLE
            ]
            row["initiative"] = (
                "admitted" if key in initiative_roster.DEXTERITY_ONLY else "refused"
            )
        rows[key] = row
    for ident in PRIORITY_FINDINGS:
        if ident not in rows:
            raise ValueError(f"priority finding {ident} names no accepted component")

    header = {
        "issue": "CRD Issue 15d (#231)",
        "oracle_file": path.name,
        "oracle_sha256": "sha256:" + hashlib.sha256(raw).hexdigest(),
        "package_uuid": package_uuid,
        "release_version": release_version,
        "projection_uuid": projection,
        "representation_schema": data["representation_schema"]["version"],
        "adapter_version": ADAPTER_VERSION,
        "manifest_version": MANIFEST_VERSION,
        "exclusions": list(EXCLUSIONS),
        "records": len(rep["records"]),
        "components": len(rep["components"]),
        "source_units": _source_accounting(data, units),
    }
    return Membership(header, rows, spell_levels)


def _source_accounting(
    data: Mapping[str, Any], units: Mapping[str, tuple[str, int, int, str]]
) -> dict[str, Any]:
    """Every source unit of the release is spanned by an accepted component
    (so it reaches a row), or covered by an accepted 5d review unit as an
    excluded group (a heading, motto or legal text, with the accepted reason)
    or as supporting material. Anything else is a source clause with no
    disposition, and generation refuses."""
    spanned = {s["leaf_id"] for s in data["spans"]}
    excluded: dict[str, str] = {}
    supporting: set[str] = set()
    for unit in data["review_units"]:
        for group in unit["excluded_groups"]:
            excluded.update({leaf: group["reason"] for leaf in group["leaf_ids"]})
        for group in unit["supporting_groups"]:
            supporting.update(group["leaf_ids"])
    unaccounted = sorted(
        f"{units[leaf][0]}:{units[leaf][2]}"
        for leaf in units.keys() - spanned - excluded.keys() - supporting
    )
    if unaccounted:
        raise ValueError(f"source units with no disposition: {unaccounted[:10]}")
    rest = units.keys() - spanned
    reasons: dict[str, int] = defaultdict(int)
    for leaf in rest & excluded.keys():
        reasons[excluded[leaf]] += 1
    return {
        "total": len(units),
        "spanned": len(units.keys() & spanned),
        "excluded_by_accepted_review": dict(sorted(reasons.items())),
        "supporting_only": len((rest - excluded.keys()) & supporting),
    }


# ---------------------------------------------------------------------------
# Merge (regeneration preserving reviewed fields)
# ---------------------------------------------------------------------------


def _new_reviewed(row: Mapping[str, Any], spell_level: int | None) -> dict[str, Any]:
    reviewed: dict[str, Any] = {
        "disposition": Disposition.OPEN.value,
        "owner": OWNER,
        "milestone": provisional_milestone(row, spell_level),
    }
    if row["id"] in PRIORITY_FINDINGS:
        reviewed["note"] = "priority finding: " + PRIORITY_FINDINGS[row["id"]]
    return reviewed


def merge(membership: Membership, prior: Mapping[str, Any] | None) -> dict[str, Any]:
    """The regenerated inventory: generated fields from *membership*,
    reviewed fields carried by identity from *prior*. Identities *prior*
    holds that the membership lacks are kept under ``retired`` only if
    *prior* already retired them with a reason; :func:`check` reports any
    other removal."""
    old = {r["id"]: r for r in (prior or {}).get("rows", [])}
    rows = []
    for ident in sorted(membership.rows):
        gen = membership.rows[ident]
        if ident in old:
            reviewed = {k: old[ident][k] for k in REVIEWED_FIELDS if k in old[ident]}
        else:
            reviewed = _new_reviewed(gen, membership.spell_levels.get(gen["record"]))
        rows.append({**gen, **reviewed})
    header = {
        **membership.header,
        "retired": (prior or {}).get("header", {}).get("retired", []),
    }
    return {"header": header, "rows": rows}


def serialize_inventory(inventory: Mapping[str, Any]) -> str:
    """Deterministic form: the header, then one sorted row per line."""
    head = json.dumps(inventory["header"], sort_keys=True, ensure_ascii=False)
    lines = [
        json.dumps(r, sort_keys=True, ensure_ascii=False) for r in inventory["rows"]
    ]
    return '{"header": ' + head + ',\n"rows": [\n' + ",\n".join(lines) + "\n]}\n"


def load_inventory(path: Path = INVENTORY_PATH) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return loaded


def load_approvals(path: Path = APPROVALS_PATH) -> list[dict[str, Any]]:
    approvals: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))[
        "approvals"
    ]
    return approvals


# ---------------------------------------------------------------------------
# Check
# ---------------------------------------------------------------------------


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    #: Closed or proven claims whose evidence digest changed.
    invalidated: list[str] = field(default_factory=list)
    #: ``(id, disposition, owner, milestone)`` of every row not closed.
    open_rows: list[tuple[str, str, str, str]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors and not self.invalidated


def _test_exists(node_id: str, root: Path) -> bool:
    """``tests/x.py::name`` (optionally ``::Class::name`` or ``[param]``)
    names a test function defined in that file."""
    file, _, rest = node_id.partition("::")
    path = root / file
    if not rest or not path.is_file() or not file.startswith("tests/"):
        return False
    name = rest.split("::")[-1].split("[")[0]
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return any(
        isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) and n.name == name
        for n in ast.walk(tree)
    )


def check(
    inventory: Mapping[str, Any],
    membership: Membership,
    approvals: list[dict[str, Any]],
    *,
    release: bool = False,
    root: Path = REPO_ROOT,
) -> Report:
    report = Report()
    err = report.errors.append
    header = inventory.get("header", {})
    for key, value in membership.header.items():
        if header.get(key) != value:
            err(f"header {key}: checked in {header.get(key)!r}, generated {value!r}")

    seen: dict[str, Mapping[str, Any]] = {}
    for row in inventory.get("rows", []):
        ident = row.get("id")
        if ident in seen:
            err(f"duplicate identity {ident}")
        seen[str(ident)] = row
    retired = {r["id"]: r for r in header.get("retired", [])}
    for ident in sorted(membership.rows.keys() - seen.keys()):
        err(f"unmapped identity {ident}: generated but has no inventory row")
    for ident in sorted(seen.keys() - membership.rows.keys()):
        if not retired.get(ident, {}).get("reason"):
            err(f"unexplained removal of {ident}: not in the accepted successor")
    for ident in sorted(retired.keys() & membership.rows.keys()):
        err(f"{ident} is retired but still in the accepted successor")

    approved = {(a["id"], a["disposition"], a["digest"]): a for a in approvals}
    approved_ids = {a["id"]: a for a in approvals}
    current = (
        membership.header["projection_uuid"],
        membership.header["adapter_version"],
    )
    for ident in sorted(seen.keys() & membership.rows.keys()):
        row, gen = seen[ident], membership.rows[ident]
        for key, value in gen.items():
            if row.get(key) != value:
                err(f"{ident}: generated field {key} is stale; regenerate")
        try:
            disposition = Disposition(str(row.get("disposition")))
        except ValueError:
            err(f"{ident}: unknown disposition {row.get('disposition')!r}")
            continue
        if not row.get("owner") or row.get("milestone") not in MILESTONES:
            err(f"{ident}: needs an owner and a milestone")
        if disposition in _PROVEN:
            proof = row.get("proof") or {}
            tests = proof.get("tests") or []
            if not tests:
                err(f"{ident}: {disposition.value} without linked proof")
            for t in tests:
                if not _test_exists(t, root):
                    err(f"{ident}: proof {t} names no test")
            if (proof.get("projection_uuid"), proof.get("adapter_version")) != current:
                err(f"{ident}: proof is not bound to the current binding")
            # The proof was recorded against this evidence digest; a changed
            # component, option or source span invalidates the claim.
            if proof.get("digest") != gen["digest"]:
                report.invalidated.append(ident)
        if disposition in _APPROVED:
            if (ident, disposition.value, gen["digest"]) not in approved:
                err(
                    f"{ident}: {disposition.value} has no Owner approval for its digest"
                )
        elif ident in approved_ids:
            err(
                f"{ident}: approved as {approved_ids[ident]['disposition']} but "
                f"recorded {disposition.value}; retire the approval explicitly"
            )
        if disposition not in CLOSED:
            report.open_rows.append(
                (
                    ident,
                    disposition.value,
                    str(row.get("owner")),
                    str(row.get("milestone")),
                )
            )
    if release and report.open_rows:
        err(f"release check: {len(report.open_rows)} rows are not closed")
    return report
