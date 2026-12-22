"""The SRD 5.2.1 source-to-play inventory — CRD Issue 15d (#231).

One row per accepted 5d record and per accepted 5d component of the committed
effective successor, generated from that artifact outward, never from the
capability manifest inward: a rule with no operation yet still has a row.

A row has two halves. The *generated* half (identity, kind, parent, every
source location of its spans, handling, judgment code, fact families, option
keys, an evidence digest, and the joins to the manifest's certificate inputs,
the creature roster and each profile's Initiative reading) is rebuilt from the accepted
artifact and the pinned source on every check and must equal the checked-in
copy. The *reviewed* half (disposition, owner, milestone, proof, transition,
note) is preserved across regeneration by identity.

The check (:func:`check`) is pure: it is given the exact outcome of every
linked proof test (:func:`run_evidence`) and the prior accepted inventory
(:func:`load_baseline`). It fails on a missing, duplicate or unexplained
identity, a stale generated field, a claim whose linked evidence is absent,
skipped or failed or is bound to another release, override set, adapter or
manifest, a proof whose evidence digest no longer matches, an exception
disposition the Owner has not approved for that exact digest, a closed
record whose components are not closed, and a removal or disposition change
relative to the baseline without a recorded reason. Release mode
additionally fails on any row that is not closed.

Nothing here decides a disposition or judges whether evidence is
semantically sufficient: a passing check is necessary, never sufficient.
Sufficiency of ordinary proof is judged in Codex review under #231 (a PR or
family proof may be shared across rows); Owner acceptance stays explicit for
classified exceptions, milestones, semantic candidates and final closure.
Every new row starts ``open`` with an owner and a provisional milestone; a
closed claim needs passing linked proof, and classifying one as
non-mechanical or wholly GameMaster-judged needs an Owner approval recorded
in the approvals ledger (a wholly GM-judged row also needs proof that the
decision is reachable in play).
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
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
    "Evidence",
    "Membership",
    "Report",
    "check",
    "generate_membership",
    "load_approvals",
    "load_baseline",
    "load_inventory",
    "merge",
    "proof_tests",
    "proof_evidence",
    "run_evidence",
    "serialize_inventory",
    "shard_evidence",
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
#: This module's own tests: they check the inventory, they never prove play.
INVENTORY_TESTS = "tests/pipeline/rpg/test_srd_inventory.py"
#: The development check. CI runs it once in the gate job, over the shards'
#: recorded outcomes, instead of inside a shard (ci.yml deselects it there).
DEVELOPMENT_CHECK = (
    f"{INVENTORY_TESTS}::test_the_checked_in_inventory_passes_the_development_check"
)
#: The one evidence classifier, shared by the local run and the CI shards.
EVIDENCE_PLUGIN_PATH = REPO_ROOT / "scripts/srd_evidence_plugin.py"
#: Operations certified only through an accepted supplement's override set,
#: never on the base binding: the generic contest needs the Owner-adopted S1
#: (ADR-015b Group 17; the identity ``override_set_identity`` derives from the
#: accepted ``s1.json``, pinned by the inventory and certification tests).
SUPPLEMENTS: dict[str, str] = {"contest": "ffcb9a48-901a-5fe7-9e80-9054b05a9097"}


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
#: Claims that need passing linked evidence. A wholly GM-judged clause still
#: needs a reachable decision in play (#231), so approval alone is not enough.
_PROVEN = frozenset(
    {Disposition.PLAYABLE, Disposition.GUARDED_REFUSAL, Disposition.GM_JUDGED}
)
_APPROVED = frozenset({Disposition.NONMECHANICAL, Disposition.GM_JUDGED})
REVIEWED_FIELDS = ("disposition", "owner", "milestone", "proof", "transition", "note")
#: The binding a proof must name, each equal to the generated header's.
_PROOF_BINDING = (
    "package_uuid",
    "release_version",
    "projection_uuid",
    "adapter_version",
    "manifest_version",
)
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


def _certificate_inputs(index: Any) -> dict[tuple[str, str], list[str]]:
    """``(record, component) -> [operation label]``: the manifest operations
    whose certificate fingerprint includes the component.

    This is a fingerprint dependency (a changed component moves the
    certificate), never execution evidence: conditions, for instance, are
    inputs of every operation. Labels mark a held operation and one that
    certifies only through a supplement's override set."""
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
        if operation.value in SUPPLEMENTS:
            label += f" (requires supplement {SUPPLEMENTS[operation.value]})"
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


_ENTRY_FAMILIES = ("creature_attack", "creature_save_effect")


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
    from afterworlds.pipeline.rpg import checks, roster
    from afterworlds.pipeline.rpg.capability import (
        ADAPTER_VERSION,
        CERTIFIED_RELEASE,
        EXCLUSIONS,
        MANIFEST_VERSION,
    )
    from afterworlds.services.rules_authority.override_set import (
        EMPTY_OVERRIDE_SET_UUID,
    )

    package_uuid, release_version = str(CERTIFIED_RELEASE[0]), CERTIFIED_RELEASE[1]
    path = oracle_path or _committed_oracle_path(package_uuid, release_version)
    raw = path.read_bytes()
    data = payload if payload is not None else json.loads(raw)
    projection, index = _projection_and_index(package_uuid, release_version)
    units = _source_units(source_dir or REPO_ROOT / cc.PIN_DIR)
    certificate_inputs = _certificate_inputs(index)
    creature_entries = _creature_entries()

    rep = data["representation"]
    span_leaf = {s["span_id"]: s["leaf_id"] for s in data["spans"]}
    spans: dict[tuple[str, str], set[str]] = defaultdict(set)
    for p in rep["prose_bindings"]:
        spans[(p["record_key"], p["component_key"])].add(p["span_id"])
    for p in rep["provenance"]:
        if p["target_kind"] != "relationship":  # keyed (record, component, ...)
            spans[(p["target_key"][0], p["target_key"][1])].add(p["span_id"])
    unattributed = span_leaf.keys() - {s for own in spans.values() for s in own}
    if unattributed:
        raise ValueError(f"{len(unattributed)} accepted spans belong to no row")

    def located(span_ids: Iterable[str]) -> list[tuple[str, int, int, str]]:
        found = sorted({units[span_leaf[s]] for s in span_ids})
        if not found:
            raise ValueError("no source span")
        return found

    def sources(found: list[tuple[str, int, int, str]]) -> list[str]:
        """Every source location of a multi-span row, in source order."""
        return list(dict.fromkeys(f"{file}:{line}" for file, _i, line, _h in found))

    def anchor(found: list[tuple[str, int, int, str]]) -> dict[str, str]:
        file, _index, line, heading = found[0]
        return {"source": f"{file}:{line}", "heading": heading}

    # Each printed creature entry belongs to the one component whose typed
    # attack or save-effect fact names it.
    entry_owner: dict[tuple[str, str], set[str]] = defaultdict(set)
    for c in rep["components"]:
        for f in list(c["facts"]) + [f for o in c["options"] for f in o["facts"]]:
            if f["family"] in _ENTRY_FAMILIES and f.get("entry"):
                entry_owner[(c["record_key"], f["entry"])].add(c["semantic_key"])
    entries_by_component: dict[str, dict[str, list[str]]] = defaultdict(
        lambda: {"roster_admitted": [], "roster_off": []}
    )
    for template, printed in creature_entries.items():
        for entry in printed:
            owners = entry_owner.get((template, entry), set())
            if len(owners) != 1:
                raise ValueError(
                    f"creature entry {template}:{entry} has {len(owners)} owning "
                    "components"
                )
            admitted = f"{template}:{entry}" in roster.EXECUTABLE
            entries_by_component[f"{template}/{owners.pop()}"][
                "roster_admitted" if admitted else "roster_off"
            ].append(entry)

    rows: dict[str, dict[str, Any]] = {}
    spell_levels: dict[str, int] = {}
    # A profile's Initiative as combat entry reads it: the printed modifier
    # rolls (``admitted``); a typed Disadvantage "while in sunlight" applies
    # from the GameMaster's determination (``sunlight``); any
    # other trait on the profile's own checks is a guarded refusal; a stat
    # block that prints no entry is placed by its creating effect.
    contexts = {c.value for c in checks.initiative_contexts()}
    entries: dict[str, int | None] = {}
    guarded: set[str] = set()
    sunlit: set[str] = set()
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
            if f["family"] == "creature_initiative":
                entries[record] = f["modifier"]
            if f["family"] == "creature_roll_modifier" and any(
                e["roll"]["actor"] == "subject" and e["roll"]["context"] in contexts
                for e in f["effects"]
            ):
                when = f["applies_when"] or {}
                (
                    sunlit if when.get("stated") == "subject_in_sunlight" else guarded
                ).add(record)
        own = spans.get((record, comp), set())
        if not own:
            raise ValueError(f"{ident} has no source span")
        found = located(own)
        row: dict[str, Any] = {
            "id": ident,
            "record": record,
            "component": comp,
            "kind": kinds[record],
            "anchor": anchor(found),
            "sources": sources(found),
            "handling": c["handling"],
            "judgment": c["irreducibility_reason_code"],
            "facts": sorted({f["family"] for f in facts}),
            "options": [o["semantic_key"] for o in c["options"]],
            "certificate_inputs": certificate_inputs.get((record, comp), []),
            "digest": _digest({"component": c, "spans": sorted(own)}),
        }
        if ident in entries_by_component:
            row.update(entries_by_component.pop(ident))
        rows[ident] = row
    if entries_by_component:
        raise ValueError(
            f"creature entries without a row: {sorted(entries_by_component)}"
        )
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
            row["initiative"] = (
                "unprinted"
                if entries[key] is None
                else (
                    "guarded"
                    if key in guarded
                    else ("sunlight" if key in sunlit else "admitted")
                )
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
        "override_set_uuid": EMPTY_OVERRIDE_SET_UUID,
        "supplements": dict(SUPPLEMENTS),
        # Certificate inputs the base binding lacks (S1's authored contest
        # component): visible here, since no row can carry them.
        "certificate_inputs_outside_binding": {
            f"{rec}/{comp}": labels
            for (rec, comp), labels in sorted(certificate_inputs.items())
            if f"{rec}/{comp}" not in rows
        },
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
    reviewed fields carried by identity from *prior*. A *prior* identity the
    membership lacks is dropped only if *prior* retired it with a reason;
    otherwise its row is kept unchanged, so :func:`check` reports the
    unexplained removal instead of regeneration erasing it."""
    old = {r["id"]: r for r in (prior or {}).get("rows", [])}
    retired = (prior or {}).get("header", {}).get("retired", [])
    reasoned = {r["id"] for r in retired if r.get("reason")}
    rows = []
    for ident in sorted(membership.rows.keys() | (old.keys() - reasoned)):
        if ident not in membership.rows:
            rows.append(old[ident])
            continue
        gen = membership.rows[ident]
        if ident in old:
            reviewed = {k: old[ident][k] for k in REVIEWED_FIELDS if k in old[ident]}
        else:
            reviewed = _new_reviewed(gen, membership.spell_levels.get(gen["record"]))
        rows.append({**gen, **reviewed})
    return {"header": {**membership.header, "retired": retired}, "rows": rows}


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


#: The baseline when the accepted revision has no inventory yet: every
#: identity is new, so every row is compared against ``open``.
EMPTY_BASELINE: dict[str, Any] = {"header": {"retired": []}, "rows": []}


def load_baseline(ref: str, root: Path = REPO_ROOT) -> dict[str, Any]:
    """The inventory as accepted at git revision *ref* (CI passes the pull
    request's base). A revision without the file is the empty baseline; an
    unavailable revision fails rather than passing unchecked."""
    rel = INVENTORY_PATH.relative_to(REPO_ROOT).as_posix()
    commit = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"],
        cwd=root,
        capture_output=True,
        text=True,
    )
    if commit.returncode != 0:
        raise ValueError(f"baseline revision {ref!r} is not available")
    shown = subprocess.run(
        ["git", "show", f"{commit.stdout.strip()}:{rel}"],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if shown.returncode != 0:
        return copy.deepcopy(EMPTY_BASELINE)
    baseline: dict[str, Any] = json.loads(shown.stdout)
    return baseline


# ---------------------------------------------------------------------------
# Evidence: the exact outcome of every linked proof test
# ---------------------------------------------------------------------------


class Evidence(StrEnum):
    PASSED = "passed"
    #: Skipped, xfailed or xpassed: ran no assertion that can be credited.
    SKIPPED = "skipped"
    #: Failed or errored in any phase, or its file failed to collect.
    FAILED = "failed"
    #: No such collected test: a mistyped name, class, parameter or file.
    ABSENT = "absent"


def proof_tests(inventory: Mapping[str, Any]) -> list[str]:
    """Every node ID any row links as proof, claimed or pending."""
    return sorted(
        {
            t
            for r in inventory.get("rows", [])
            for t in (r.get("proof") or {}).get("tests") or []
        }
    )


def _runnable(tests: Iterable[str], root: Path) -> list[str]:
    """The linked IDs that can be test nodes under *root*; the rest are
    absent. The inventory's own tests are never play evidence."""
    return [
        t
        for t in tests
        if t.startswith("tests/")
        and t.partition("::")[0].endswith(".py")
        and t.partition("::")[2]
        and t.partition("::")[0] != INVENTORY_TESTS
        and (root / t.partition("::")[0]).is_file()
    ]


def _classify(
    tests: Iterable[str],
    runnable: Iterable[str],
    outcomes: Mapping[str, str],
    broken: set[str],
    collected: set[str],
) -> dict[str, Evidence]:
    """Each linked ID's :class:`Evidence` from a run's recorded state: its
    outcome, else failed if its file broke or it collected without one."""
    result = {t: Evidence.ABSENT for t in tests}
    for t in runnable:
        if t in outcomes:
            result[t] = Evidence(outcomes[t])
        elif t.partition("::")[0] in broken or t in collected:
            result[t] = Evidence.FAILED
    return result


def proof_evidence(tests: Iterable[str], root: Path = REPO_ROOT) -> dict[str, Evidence]:
    """The evidence for *tests*: in the CI gate (``SRD_EVIDENCE_FROM`` set),
    the same run's shard outcomes via :func:`shard_evidence`, which refuses
    rather than falls back; anywhere else, a real :func:`run_evidence`."""
    directory = os.environ.get("SRD_EVIDENCE_FROM")
    if not directory:
        return run_evidence(tests, root)
    return shard_evidence(
        tests,
        Path(directory),
        shards=int(os.environ.get("SRD_EVIDENCE_SHARDS") or 0),
        run_id=os.environ.get("GITHUB_RUN_ID") or "",
        root=root,
    )


def _head(root: Path) -> str:
    done = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True
    )
    if done.returncode != 0:
        raise ValueError(f"no git HEAD at {root}")
    return done.stdout.strip()


def shard_evidence(
    tests: Iterable[str],
    directory: Path,
    *,
    shards: int,
    run_id: str,
    root: Path = REPO_ROOT,
) -> dict[str, Evidence]:
    """The evidence for *tests* from the ``outcomes-shard-*.json`` files the CI
    shards of this run recorded (``scripts/srd_evidence_plugin.py``), checked
    against ``nodes-all.txt``, the gate's own collection of the same commit.

    Raises :class:`ValueError` unless there are exactly *shards* files, one per
    shard index, each stamped with run *run_id* and *root*'s HEAD; every node of
    the gate's collection but :data:`DEVELOPMENT_CHECK` was collected by exactly
    one shard; and every recorded outcome is for a node its shard collected.
    Classification is then that of :func:`run_evidence`, so nothing short of a
    recorded pass is ever credited."""
    tests = sorted(set(tests))
    if shards < 1 or not run_id:
        raise ValueError("shard evidence needs the shard count and the run id")
    head = _head(root)
    paths = sorted(directory.glob("outcomes-shard-*.json"))
    if len(paths) != shards:
        raise ValueError(f"expected {shards} shard outcome files, found {len(paths)}")
    outcomes: dict[str, str] = {}
    broken: set[str] = set()
    collected: set[str] = set()
    seen_shards: set[str] = set()
    for path in paths:
        state = json.loads(path.read_text(encoding="utf-8"))
        stamp = state.get("stamp") or {}
        if stamp.get("commit") != head:
            raise ValueError(f"{path.name}: commit {stamp.get('commit')}, not {head}")
        if stamp.get("run_id") != run_id:
            raise ValueError(f"{path.name}: run {stamp.get('run_id')}, not {run_id}")
        seen_shards.add(str(stamp.get("shard")))
        mine = list(state["collected"])
        if len(set(mine)) != len(mine) or collected & set(mine):
            raise ValueError(f"{path.name}: a node is collected twice")
        stray = state["outcomes"].keys() - set(mine)
        if stray:
            raise ValueError(f"{path.name}: outcome for uncollected {sorted(stray)[0]}")
        collected.update(mine)
        outcomes.update(state["outcomes"])
        broken.update(b.partition("::")[0] for b in state["broken"])
    if seen_shards != {str(i) for i in range(shards)}:
        raise ValueError(f"shard indices {sorted(seen_shards)}, not 0..{shards - 1}")
    # One node per line; a parameter ID may contain spaces.
    listed = (directory / "nodes-all.txt").read_text(encoding="utf-8").splitlines()
    gate = {line.strip() for line in listed if line.strip()}
    if collected != gate - {DEVELOPMENT_CHECK}:
        raise ValueError(
            "the shards' collection differs from the gate's: "
            f"{len(collected - gate)} extra, "
            f"{len(gate - {DEVELOPMENT_CHECK} - collected)} missing"
        )
    return _classify(tests, _runnable(tests, root), outcomes, broken, collected)


def run_evidence(tests: Iterable[str], root: Path = REPO_ROOT) -> dict[str, Evidence]:
    """Run exactly the linked node IDs under *root*'s own sources and report
    each one's :class:`Evidence`. The inventory's own tests are not run (they
    are not play evidence, and running them here would recurse)."""
    return dict(_run_evidence(tuple(sorted(set(tests))), str(root)))


@cache
def _run_evidence(
    tests: tuple[str, ...], root_name: str
) -> tuple[tuple[str, Evidence], ...]:
    root = Path(root_name)
    runnable = _runnable(tests, root)
    if not runnable:
        return tuple(_classify(tests, [], {}, set(), set()).items())
    outcomes: dict[str, str] = {}
    broken: set[str] = set()
    collected: set[str] = set()
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "srd_inventory_evidence.py").write_text(
            EVIDENCE_PLUGIN_PATH.read_text(encoding="utf-8"), encoding="utf-8"
        )
        # The node IDs travel in a file, not the environment or command line,
        # whose Windows limit (32,767 characters) v1-scale proof would exceed.
        want = Path(tmp) / "want.json"
        want.write_text(json.dumps(runnable), encoding="utf-8")
        env = {
            **os.environ,
            "SRD_EVIDENCE_WANT": str(want),
            # The evidence is for the code at *root*, not an installed copy.
            "PYTHONPATH": os.pathsep.join(
                [tmp, str(root / "src"), str(root), os.environ.get("PYTHONPATH", "")]
            ),
        }
        for n, files in enumerate(
            _batches(sorted({t.partition("::")[0] for t in runnable}))
        ):
            out = Path(tmp) / f"evidence-{n}.json"
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "-p",
                    "srd_inventory_evidence",
                    "-p",
                    "no:cacheprovider",
                    "--no-cov",
                    "-q",
                    "--continue-on-collection-errors",
                    "--rootdir",
                    str(root),
                    *files,
                ],
                cwd=root,
                env={**env, "SRD_EVIDENCE_OUT": str(out)},
                capture_output=True,
                text=True,
            )
            if not out.is_file():
                raise RuntimeError("the proof-evidence run recorded nothing")
            state = json.loads(out.read_text(encoding="utf-8"))
            outcomes.update(state["outcomes"])
            broken.update(b.partition("::")[0] for b in state["broken"])
            collected.update(state["collected"])
    return tuple(_classify(tests, runnable, outcomes, broken, collected).items())


#: Characters of test-file arguments per evidence run, well under Windows'
#: 32,767-character command line.
_ARGUMENT_BUDGET = 8000


def _batches(files: list[str]) -> list[list[str]]:
    budget = _ARGUMENT_BUDGET
    batches: list[list[str]] = [[]]
    size = 0
    for f in files:
        if batches[-1] and size + len(f) + 1 > budget:
            batches.append([])
            size = 0
        batches[-1].append(f)
        size += len(f) + 1
    return batches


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
    #: Claims kept on rows not (yet) claiming them: ``id -> {test: outcome}``
    #: for a linked proof, or ``{"approval": disposition}`` for an approved
    #: exception awaiting its route proof. Never credited; never an error.
    pending: dict[str, dict[str, str]] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.errors and not self.invalidated


def _applicable_override_sets(
    gen: Mapping[str, Any], header: Mapping[str, Any]
) -> set[str]:
    """The override sets a proof of *gen* may run under: the base set, unless
    every operation it is an input of certifies only through a supplement;
    and each such supplement's set."""
    ops = {label.split(" ")[0] for label in gen.get("certificate_inputs") or []}
    supplements: Mapping[str, str] = header["supplements"]
    sets = {supplements[op] for op in ops & supplements.keys()}
    if not ops or ops - supplements.keys():
        sets.add(header["override_set_uuid"])
    return sets


def check(
    inventory: Mapping[str, Any],
    membership: Membership,
    approvals: list[dict[str, Any]],
    *,
    evidence: Mapping[str, Evidence],
    baseline: Mapping[str, Any],
    release: bool = False,
) -> Report:
    """*evidence* is :func:`run_evidence` over :func:`proof_tests`; a linked
    test it does not report counts as absent. *baseline* is the prior
    accepted inventory (:func:`load_baseline`, or :data:`EMPTY_BASELINE`)."""
    report = Report()
    err = report.errors.append
    header = inventory.get("header", {})
    gen_header = membership.header
    for key, value in gen_header.items():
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

    # Transitions against the prior accepted inventory: regeneration cannot
    # erase an identity, a retirement or a disposition without a reason.
    base_rows = {r["id"]: r for r in baseline.get("rows", [])}
    for old in baseline.get("header", {}).get("retired", []):
        if retired.get(old["id"]) != old:
            err(
                f"{old['id']}: the accepted baseline's retirement was removed or "
                "changed"
            )
    for ident in sorted(base_rows.keys() - seen.keys()):
        if not retired.get(ident, {}).get("reason"):
            err(f"{ident}: removed relative to the accepted baseline without a reason")

    approved = {(a["id"], a["disposition"], a["digest"]): a for a in approvals}
    approved_ids = {a["id"]: a for a in approvals}
    dispositions: dict[str, Disposition] = {}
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
        dispositions[ident] = disposition
        if not row.get("owner") or row.get("milestone") not in MILESTONES:
            err(f"{ident}: needs an owner and a milestone")
        before = base_rows.get(ident, {}).get("disposition", Disposition.OPEN.value)
        if before != disposition.value:
            t = row.get("transition") or {}
            if (t.get("from"), t.get("to")) != (before, disposition.value) or not t.get(
                "reason"
            ):
                err(
                    f"{ident}: {before} -> {disposition.value} relative to the "
                    "accepted baseline needs a recorded transition reason"
                )
        proof = row.get("proof") or {}
        tests = proof.get("tests") or []
        outcomes = {t: evidence.get(t, Evidence.ABSENT) for t in tests}
        if disposition in _PROVEN:
            if not tests:
                err(f"{ident}: {disposition.value} without linked proof")
            for t, outcome in outcomes.items():
                if t.partition("::")[0] == INVENTORY_TESTS:
                    err(f"{ident}: proof {t} is an inventory test, not play evidence")
                elif outcome is not Evidence.PASSED:
                    err(f"{ident}: proof {t} is {outcome.value}")
            for key in _PROOF_BINDING:
                if proof.get(key) != gen_header[key]:
                    err(f"{ident}: proof is not bound to the current {key}")
            applicable = _applicable_override_sets(gen, gen_header)
            if proof.get("override_set_uuid") not in applicable:
                err(
                    f"{ident}: proof override set {proof.get('override_set_uuid')} "
                    f"does not apply; expected one of {sorted(applicable)}"
                )
            missing = sorted(
                set(gen.get("options") or []) - set(proof.get("options") or [])
            )
            if disposition is Disposition.PLAYABLE and missing:
                err(f"{ident}: playable proof does not cover options {missing}")
            # The proof was recorded against this evidence digest; a changed
            # component, option or source span invalidates the claim.
            if proof.get("digest") != gen["digest"]:
                report.invalidated.append(ident)
        elif tests:
            report.pending[ident] = {t: o.value for t, o in outcomes.items()}
        if disposition in _APPROVED:
            if (ident, disposition.value, gen["digest"]) not in approved:
                err(
                    f"{ident}: {disposition.value} has no Owner approval for its digest"
                )
        elif ident in approved_ids:
            kept = approved_ids[ident]["disposition"]
            if disposition.value == f"proposed_{kept}":
                # Approved, awaiting the evidence that would close it: kept.
                report.pending.setdefault(ident, {})["approval"] = kept
            else:
                err(
                    f"{ident}: approved as {kept} but recorded {disposition.value}; "
                    "retire the approval explicitly"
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
    # A record's claim covers its clauses: it cannot close over an open one.
    for ident, disposition in dispositions.items():
        components = membership.rows[ident].get("components")
        if disposition in CLOSED and components:
            unclosed = [
                c for c in components if dispositions.get(f"{ident}/{c}") not in CLOSED
            ]
            if unclosed:
                err(
                    f"{ident}: {disposition.value} while components are not "
                    f"closed: {unclosed}"
                )
    if release and report.open_rows:
        err(f"release check: {len(report.open_rows)} rows are not closed")
    return report
