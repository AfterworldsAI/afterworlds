"""What the C21 inventory migration carries, credits and holds (CRD Issue 15d,
#231): data and planning only, with no I/O beyond reading the C20 script and
the linked test files. ``migrate.py`` runs it.

- **Carried.** The 25 rows the accepted C20 baseline guards keep
  ``guarded_refusal`` and their evidence. Each note's C20 label becomes the
  C21 one, and each proof is rebound to the C21 header. A carried row whose
  digest C21 moves is refused until it is reviewed (``DIGEST_REVIEWED``).
- **Credited (``NEW``).** Rows C21 newly makes executable, moved from
  ``open`` with a recorded transition and only real release evidence.
- **Held (``HELD``).** Rows reviewed for C21 that stay ``open`` with no
  proof, each with the gap that keeps it open.

The C20 scripts (``../../recording-c20/inventory/``) are read, never changed.
"""

from __future__ import annotations

import importlib.util
from collections.abc import Iterable, Mapping
from pathlib import Path
from types import ModuleType
from typing import Any

GUARDED = "guarded_refusal"
BINDING = (
    "package_uuid",
    "release_version",
    "projection_uuid",
    "override_set_uuid",
    "adapter_version",
    "manifest_version",
)
#: The header C21 must regenerate. The rest of it (digest, projection) comes
#: from the generated header of the selected release, not from the candidate.
EXPECTED_HEADER = {
    "oracle_file": "srd-5-2-1-corpus-8781d4e0-a3b-c21.json",
    "representation_schema": "5d-representation-schema-33",
}
#: The accepted baseline: the recorded C20 inventory (``c4bd64e8``, merged by
#: #249 as ``6ed68bdf``) with its 25 guarded rows.
BASELINE_HEADER = {
    "oracle_file": "srd-5-2-1-corpus-8781d4e0-a3b-c20.json",
    "oracle_sha256": (
        "sha256:a2977e16fc83198e264e0535691c2956fce979052628d65a1b266ba1bb00b389"
    ),
    "projection_uuid": "70905440-dfe9-593e-a927-e3cef67b3df0",
    "representation_schema": "5d-representation-schema-32",
}
BASELINE_GUARDED = 25
C20_SCRIPT = (
    Path(__file__).resolve().parents[2] / "recording-c20/inventory/dispositions.py"
)

#: Notes that say what C20 added. They stay true on C21, said as history.
REWORDED = {"On C20 ": "Since C20 "}
#: Linked tests that prove a C20-only behaviour; none found on 13 December
#: 2026 (the 241 linked IDs scanned). Dropped from the carried proofs.
C20_ONLY: frozenset[str] = frozenset()
#: Linked tests renamed when the pins move to C21 (old ID -> new ID), e.g.
#: ``test_setup_records_a_real_barbarian_on_the_selected_c20[11]``. Fill
#: from ``pytest --collect-only`` on the selected C21.
RENAMED: dict[str, str] = {}
#: Carried rows whose digest C21 moves, after their claim is re-reviewed.
DIGEST_REVIEWED: frozenset[str] = frozenset()
#: Evidence C21 adds to a carried row: a note sentence and node IDs.
ADDED: dict[str, tuple[str, list[str]]] = {}

#: Simulation: in-memory C21 or patched facts, not release evidence. A file
#: holding a marker cannot be linked; neither can a listed node.
FIXTURE_MARKERS = (
    "c20_fixture",
    "simulated_feral_instinct",
    "c21_variant",  # test_danger_sense.py, until retired after recording
    "c21-variant",
    "agreed C21 fact",  # test_regeneration.py patches damage.facts_of
    '(damage, "facts_of"',  # the patch itself, whatever its docstring says
    # Importing either module brings its simulation along (the ``c21``
    # fixture in test_save_contributor_discovery.py, cb544e8e).
    "tests.pipeline.rpg.test_regeneration",
    "tests.pipeline.rpg.test_danger_sense",
)
SIMULATED_NODES = frozenset(
    {
        # Patches an untyped shape onto the index.
        "tests/pipeline/rpg/test_undead_fortitude.py::"
        "test_a_shape_not_executed_here_refuses",
    }
)

DANGER_SENSE = "classes.barbarian.danger_sense/danger_sense"
U = "tests/ingestion/mechanical/test_creature_uses_on_published_release.py::"
NEW: dict[str, tuple[str, list[str]]] = {
    DANGER_SENSE: (
        "Executed on {release} (Barbarian 2 and up): Advantage on the holder's "
        "Dexterity saving throws against a creature's save effect, unless the "
        "holder has the Incapacitated condition (Blinded keeps it). A "
        "Barbarian 1 has none, and a Strength save is untouched. Dexterity "
        "saves the runtime does not execute (spells, traps, hazards) have no "
        "route here.",
        [
            U + "test_danger_sense_on_a_monsters_dexterity_save[barbarian-2]",
            U + "test_danger_sense_on_a_monsters_dexterity_save[blinded-keeps-it]",
            U + "test_danger_sense_on_a_monsters_dexterity_save[incapacitated]",
            U + "test_danger_sense_on_a_monsters_dexterity_save[barbarian-1]",
            U + "test_danger_sense_leaves_a_strength_save_alone",
        ],
    ),
}
NEW_REASON = (
    "CRD Issue 15d (#231) C21: typed on the recorded, selected C21 and executed "
    "by the runtime where play reaches it (see note); linked proof runs on that "
    "release."
)

#: Reviewed for C21 and kept ``open``: the gap, then what would credit it.
HELD: dict[str, str] = {
    "monsters.zombies.zombie/traits": (
        "Whole-component candidate (Undead Fortitude only; runtime and tests "
        "in cb544e8e). The published route witnesses the save, both outcomes, "
        "the Critical Hit exclusion, hidden and player-rolled throws and a "
        "knockout. The Radiant exclusion and the aura refusal are witnessed "
        "only in test_undead_fortitude.py and test_save_contributor_discovery"
        ".py, which simulation blocks whole (a patched shape; the imported "
        "c21 fixture). Credit once those simulated tests live in their own "
        "files."
    ),
    "monsters.zombies.ogre_zombie/traits": "As the Zombie.",
    "monsters.troll.troll/traits": (
        "Regeneration has published witnesses that need C21 (test_a_troll_at_0_"
        "lies_unconscious…, test_a_troll_dropped_by_fire…). Loathsome Limbs "
        "(4/Day, severed limb, Exhaustion) has no execution and no witnessed "
        "refusal."
    ),
    "monsters.troll.troll_limb/traits": (
        "Regeneration has no real witness (test_regeneration.py patches its "
        "facts). Troll Spawn (24 hours, 1d12) has no witnessed refusal."
    ),
    "monsters.oni.oni/traits": (
        "Whole-component candidate (Regeneration only), but its only witness, "
        "test_regeneration.py, patches the facts: it needs a test on the "
        "selected C21."
    ),
    "monsters.shield_guardian.shield_guardian/traits": (
        "Regeneration has no real witness; Bound and Spell Storing have no "
        "witnessed refusal."
    ),
    "monsters.parts_of_a_stat_block/limited_usage": (
        "Recharge X-6 and X/Day have published witnesses on C20 "
        "(test_creature_uses_on_published_release.py). The rest recovery "
        "clause's creature-rest tests (cb544e8e) are not yet reviewed against "
        "it, and 'Recharge after a Short or Long Rest' needs its own witness "
        "or refusal."
    ),
    "classes.paladin.aura_of_protection/aura_of_protection": (
        "M1 save-contributor discovery (cb544e8e): its refusals are witnessed "
        "only in test_save_contributor_discovery.py, which imports the "
        "patching c21 fixture, so simulation blocks the file. The AC1 "
        "comparison is the peer's."
    ),
    "classes.paladin.oath_of_devotion.aura_of_devotion/aura_of_devotion": (
        "As Aura of Protection: the level-3 save and the hold from its gain "
        "level are in the blocked file."
    ),
    "classes.fighter.champion.survivor/heroic_rally": (
        "The discovery tests prove the Survivor death-save hold, not Heroic "
        "Rally's start-of-turn healing."
    ),
    "classes.fighter.champion.survivor/defy_death": (
        "The Survivor hold from Fighter 18 is witnessed only in the blocked "
        "discovery file."
    ),
    "classes.warlock.fiend_patron.dark_ones_own_luck/dark_ones_own_luck": (
        "The hold from Warlock 6 is witnessed only in the blocked discovery "
        "file (an M3 row)."
    ),
    "monsters.vampires.vampire/traits": (
        "One witnessed refusal (Misty Escape) does not guard the other traits."
    ),
}
#: Reviewer gaps inside a carried or credited row; the run refuses while any
#: entry remains.
PENDING: dict[str, list[str]] = {}


def load_c20() -> ModuleType:
    """The committed C20 dispositions module, read without changing it."""
    spec = importlib.util.spec_from_file_location("c20_dispositions", C20_SCRIPT)
    assert spec and spec.loader  # noqa: S101 — a fixed, committed path
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def c20_label() -> str:
    """The label C20's notes carry, as C20's own script builds it."""
    return str(load_c20().release_label(BASELINE_HEADER))


def release_label(header: Mapping[str, str]) -> str:
    """The recorded C21, in the form the C20 notes used."""
    sha = header["oracle_sha256"].removeprefix("sha256:")
    return (
        f"the recorded C21 (sha256 {sha[:8]}…, projection "
        f"{header['projection_uuid'][:8]}-…, schema 33; review-15d-m1/recording-c21/)"
    )


def header_problems(
    header: Mapping[str, object], expected: Mapping[str, object]
) -> list[str]:
    return [
        f"header {k} is {header.get(k)!r}, expected {v!r}"
        for k, v in expected.items()
        if header.get(k) != v
    ]


def unusable_evidence(tests: Iterable[str], root: Path = Path(".")) -> list[str]:
    """Linked tests that are simulation: a listed node, or any node of a file
    holding a fixture marker. A missing file is left for the evidence run to
    report as absent."""
    tests = set(tests)
    files = {t.partition("::")[0] for t in tests}
    marked = {
        f
        for f in files
        if (root / f).is_file()
        and any(m in (root / f).read_text(encoding="utf-8") for m in FIXTURE_MARKERS)
    }
    return sorted(marked | (tests & SIMULATED_NODES))


def plan(
    guarded: Mapping[str, Mapping[str, Any]], old: str, label: str
) -> dict[str, tuple[str, list[str]]]:
    """Each baseline-guarded row's C21 note and linked tests."""
    unknown = (ADDED.keys() | DIGEST_REVIEWED | PENDING.keys()) - guarded.keys()
    if unknown:
        raise SystemExit(f"refused: not a C20-guarded row: {sorted(unknown)}")
    out: dict[str, tuple[str, list[str]]] = {}
    for ident, row in guarded.items():
        note = str(row["note"])
        for before, after in REWORDED.items():
            note = note.replace(before, after)
        note = note.replace(old, label)
        sentence, added = ADDED.get(ident, ("", []))
        note = f"{note} {sentence}" if sentence else note
        if old in note or any(before in note for before in REWORDED):
            raise SystemExit(f"refused: {ident}'s note still names C20 as current")
        linked = {RENAMED.get(t, t) for t in row["proof"]["tests"]} - C20_ONLY
        out[ident] = (note, sorted(linked | set(added)))
    return out
