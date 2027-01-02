"""CRD Issue 15c — certification scope (AC2): an operation's pinned shared
procedure covers only what it reads, and each creature an operation reads is
certified per subject against its own binding's template."""

from __future__ import annotations

import dataclasses
import json
from functools import cache
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.ingestion.mechanical.oracle import (
    COMMITTED_ORACLE_DIR,
    load_accepted_inputs,
    oracle_identity,
)
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import (
    CERTIFIED_RELEASE,
    MANIFEST,
    AdjudicationRefusal,
    CapabilityStatus,
    Operation,
    RefusalKind,
    _governing,
    certify,
    certify_template,
    governing_fingerprint,
)
from afterworlds.services.dnd5e_state.authority import component_schema_id
from afterworlds.services.dnd5e_state.turn import TurnCreature
from tests.pipeline.rpg.c13_rules import c12_index, c12_inputs
from tests.pipeline.rpg.test_bounded_checks import _with_component
from tests.pipeline.rpg.test_creature_attacks import (
    _bite,
    _medium_wizard,
    _resolve,
    _subjects,
)
from tests.pipeline.rpg.test_weapon_attacks import (
    CLUB,
    _attacker,
    _creature,
    _dice,
    _proposal,
    _run,
)
from tests.services.dnd5e_state.builders import (
    CLASSES,
    committed_inputs_for,
    index_for,
    real_index,
    s1_entry,
    s1_index,
)

WOLF = "animals.wolf"
#: The approved CRD Issue 15d C31 successor's projection (schema 43, #231
#: M2 after #268: the turn-end shared-space clause), selected; C30
#: (schema 42, a schema-only correction of C29), C29 (schema 41), C28
#: (schema 40), C27 (schema 39) and the C26, C25, C24, C23, C22, C21, C20,
#: C19, C18, C17, C16, C15, C14, C13, C12, C11, C10, C9 and C8 successors
#: superseded by digest before it.
C31_PROJECTION = "89a0913e-2c1d-5c0c-a9ad-f3fdb9884120"
C31_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c31.json"
C30_PROJECTION = "47a65e5a-ddde-50d2-9429-46f00ee1d200"
C30_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c30.json"
C30_ORACLE_IDENTITY = "a4c018701674b18a748b12d7d93cc8fe9df72a0194b0428f13fbce3a775a01ba"  # noqa: E501  # pragma: allowlist secret
C29_PROJECTION = "a79a4d5d-4490-53f1-8bd1-ae890ea198fa"
C29_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c29.json"
C29_ORACLE_IDENTITY = "45dd60b7435451ac28a0b497bc5f7e581b6631937f55f1905aead1a454e82e3e"  # noqa: E501  # pragma: allowlist secret
C28_PROJECTION = "23788f18-67cd-53aa-97e4-139bf47a3a4d"
C28_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c28.json"
C28_ORACLE_IDENTITY = "2b0287d389f3ca24d15be53ac7437c41678ba94fcbd6bab3e173ae8f3a001688"  # noqa: E501  # pragma: allowlist secret
C27_PROJECTION = "25e1654b-2db5-5d8a-b340-f0a060407f29"
C27_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c27.json"
C27_ORACLE_IDENTITY = "aff0d9f988f4789263ffae7fa2c6e3f8360455087bc9f3ba30dc16dc500cab7f"  # noqa: E501  # pragma: allowlist secret
#: The eight creature templates whose components C27 typed Parry, Burst of
#: Ingenuity and Reactive on.
C27_RECORDS = (
    "monsters.bandits.bandit_captain",
    "monsters.erinyes.erinyes",
    "monsters.gladiator.gladiator",
    "monsters.knight.knight",
    "monsters.marilith.marilith",
    "monsters.noble.noble",
    "monsters.sphinxes.sphinx_of_wonder",
    "monsters.warriors.veteran_warrior",
)
C26_PROJECTION = "e2a302e9-ace9-542f-93cb-ba29ed6a16ca"
C26_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c26.json"
C26_ORACLE_IDENTITY = "b9d65f1020bf12e8e188989f7bd63e806463ec59dfde6246c533ee39069b3b70"  # noqa: E501  # pragma: allowlist secret
#: The nine records whose components C26 typed the Fighting Style feats and
#: choices and Loathsome Limbs on.
C26_RECORDS = (
    "classes.fighter.champion.additional_fighting_style",
    "classes.fighter.fighting_style",
    "classes.paladin.fighting_style",
    "classes.ranger.fighting_style",
    "feats.archery",
    "feats.defense",
    "feats.great_weapon_fighting",
    "feats.two_weapon_fighting",
    "monsters.troll.troll",
)
C25_PROJECTION = "bca371d8-c6cb-56de-a846-c5a08bf1e119"
C25_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c25.json"
C25_ORACLE_IDENTITY = "64c513fe2938d4d81082920d8be920fad0c11b181a6a8094b71780369b1c4482"  # noqa: E501  # pragma: allowlist secret
#: The six records whose components C25 typed the award and auras on.
C25_RECORDS = (
    "classes.barbarian.path_of_the_berserker.mindless_rage",
    "classes.paladin.aura_expansion",
    "classes.paladin.aura_of_courage",
    "classes.paladin.aura_of_protection",
    "classes.paladin.oath_of_devotion.aura_of_devotion",
    "play.d20_tests",
)
C24_PROJECTION = "6f4cce5b-dca9-5dca-bdc3-9dc9c64a0d57"
C24_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c24.json"
C24_ORACLE_IDENTITY = "2752ad8155c9e087826e71159c284065aa4a1e6da35220aacde08d7adc28f367"  # noqa: E501  # pragma: allowlist secret
#: The nine records whose components C24 typed its 12 facts on.
C24_RECORDS = (
    "character_origins.orc",
    "classes.cleric.divine_order",
    "classes.druid.primal_order",
    "classes.fighter.champion.heroic_warrior",
    "classes.fighter.champion.remarkable_athlete",
    "classes.fighter.champion.survivor",
    "classes.monk.slow_fall",
    "classes.warlock.fiend_patron.dark_ones_blessing",
    "magic_items.ring_of_feather_falling",
)
C23_PROJECTION = "4e35ede4-abc9-50bb-8e96-cb8a4942b8b1"
C23_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c23.json"
C23_ORACLE_IDENTITY = "a289372023ab9c6f2d0fd6d1e6b44dc98426cc62587c61e0693fe3f4453e20c7"  # noqa: E501  # pragma: allowlist secret
#: The five records whose components C23 typed its 11 facts on.
C23_RECORDS = (
    "character_origins.halfling",
    "classes.barbarian.path_of_the_berserker.retaliation",
    "classes.warlock.eldritch_invocation_options.gift_of_the_depths",
    "glossary.unarmed_strike",
    "play.d20_tests",
)
C22_PROJECTION = "b5bfe933-af4c-502d-aa38-b0f195b356df"
C22_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c22.json"
C22_ORACLE_IDENTITY = "1488245319fca0bf34ac5330798d2146e7251902f3315706bb8745ee066ab572"  # noqa: E501  # pragma: allowlist secret
#: The nineteen records whose components C22 typed its 55 sheet grants on.
C22_RECORDS = (
    "character_origins.dragonborn",
    "character_origins.dwarf",
    "character_origins.elf",
    "character_origins.gnome",
    "character_origins.goliath",
    "character_origins.halfling",
    "character_origins.human",
    "character_origins.orc",
    "character_origins.tiefling",
    "classes.barbarian.fast_movement",
    "classes.druid.circle_of_the_land.natures_ward",
    "classes.monk.unarmored_defense",
    "classes.monk.unarmored_movement",
    "classes.ranger.roving",
    "classes.rogue.thief.second_story_work",
    "classes.sorcerer.draconic_sorcery.draconic_resilience",
    "classes.sorcerer.draconic_sorcery.elemental_affinity",
    "classes.warlock.fiend_patron.fiendish_resilience",
    "feats.boon_of_the_night_spirit",
)
C21_PROJECTION = "cb7617d4-474c-57bb-8582-445d6d544202"
C21_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c21.json"
C21_ORACLE_IDENTITY = "4172936257551740de1b0956fd866e7b0c2ec70e9b307cd8a3a80c37a24ed479"  # noqa: E501  # pragma: allowlist secret
#: The records whose components C21 typed its five facts on.
C21_RECORDS = (
    "classes.barbarian.danger_sense",
    "monsters.oni.oni",
    "monsters.shield_guardian.shield_guardian",
    "monsters.troll.troll",
    "monsters.troll.troll_limb",
)
C20_PROJECTION = "70905440-dfe9-593e-a927-e3cef67b3df0"
C20_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c20.json"
C20_ORACLE_IDENTITY = "67a188267fa6f107ef6d6981760c63301c5b572a878124ba931b9fcca9ede860"  # noqa: E501  # pragma: allowlist secret
#: The records whose components C20 typed its six facts on.
C20_RECORDS = (
    "classes.barbarian.feral_instinct",
    "classes.barbarian.persistent_rage",
    "classes.barbarian.relentless_rage",
    "play.damage_and_healing",
)
C19_PROJECTION = "4b8a3123-4f46-55f8-9692-fa6e31a940ae"
C19_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c19.json"
C19_ORACLE_IDENTITY = "245a05a432918905a19c3e7a9a646c0591ba8679cefba83390d2f3e9425a0007"  # noqa: E501  # pragma: allowlist secret
#: The seven records whose components C19 typed its seventeen facts on.
C19_RECORDS = (
    "character_origins.elf",
    "character_origins.human",
    "classes.barbarian.rage",
    "classes.barbarian.unarmored_defense",
    "glossary.long_rest",
    "glossary.short_rest",
    "play.d20_tests",
)
C18_PROJECTION = "9fd11116-626e-53dc-bd57-3c55374e5cb1"
C18_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c18.json"
C18_ORACLE_IDENTITY = "f7dc123e8b817769aa0f28706464afdc4b58569cc3254eed2f4817e02d9d94c6"  # noqa: E501  # pragma: allowlist secret
#: The one Barbarian record C18 typed Rage's Heavy armor entry restriction on.
C18_RECORDS = ("classes.barbarian.rage",)
C17_PROJECTION = "e43087f2-c27a-5508-83e5-9b1fd6081252"
C17_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c17.json"
C17_ORACLE_IDENTITY = "b231e9d1962cdb82390cc3cdb454a7bf2918c0c8aef22f344efa7928dd5a8d1d"  # noqa: E501  # pragma: allowlist secret
#: The two Barbarian records C17 typed Rage and Primal Knowledge on.
C17_RECORDS = ("classes.barbarian.primal_knowledge", "classes.barbarian.rage")
C16_PROJECTION = "ef142713-f553-5673-8cc7-8317c0947081"
C16_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c16.json"
C16_ORACLE_IDENTITY = "7a305841a6e052c950cc08b629d6468ac0fd9838b31a8e872213fa607f31d37a"  # noqa: E501  # pragma: allowlist secret
C15_PROJECTION = "82d3eacc-a0b8-5110-98eb-d747789e942b"
C15_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c15.json"
C15_ORACLE_IDENTITY = "817e97bfdb3fef1b5f75e162f5a45bb4a015f6235d16583cc5d225c1e45804d6"  # noqa: E501  # pragma: allowlist secret
C14_PROJECTION = "0c04114b-1e10-5eca-807c-176a5e0c124a"
C14_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c14.json"
C14_ORACLE_IDENTITY = "a05cedfb07604c3c728503ffa3dab04a7f555c3f50720e2e92602608df9a3210"  # noqa: E501  # pragma: allowlist secret
#: The 13 records C15 typed on: each class's ``core_traits`` (its Primary
#: Ability) and Multiclassing's ``prerequisites``.
C15_RECORDS = (
    "character_creation.multiclassing",
    *(f"classes.{name}" for name in sorted(c[0].split(".")[1] for c in CLASSES)),
)
C13_PROJECTION = "9b87c94e-e818-5e4f-9e2a-04f0271c427f"
C13_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c13.json"
C13_ORACLE_IDENTITY = "f3bd8e5ac42bdc5682348cdbc92ac37ee2ffb9f824b674a349724c96e824776c"  # noqa: E501  # pragma: allowlist secret
#: The one record whose component C14 typed its Character Advancement rows on.
C14_RECORDS = ("character_creation.level_advancement",)
C12_PROJECTION = "1093cf94-6d8c-5cf5-8573-ef7025bd6fa6"
#: The 17 records whose components C13 typed Hit Point maximum facts on.
C13_RECORDS = (
    "character_creation.create_your_character",
    "character_creation.level_advancement",
    "character_creation.multiclassing",
    "character_origins.dwarf",
    "classes.sorcerer.draconic_sorcery.draconic_resilience",
    *(f"classes.{name}" for name in sorted(c[0].split(".")[1] for c in CLASSES)),
)
C11_PROJECTION = "b6f63629-5934-50cb-b5fd-169681743dba"
C11_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c11.json"
C11_ORACLE_IDENTITY = "9aac2675ce4adbd20a80fdf67aa1aa0c1347a76be5168544ab99f7464d666740"  # noqa: E501  # pragma: allowlist secret
#: The three stat blocks whose ``traits`` C12 typed.
C12_TEMPLATES = (
    "monsters.shadow.shadow",
    "monsters.vampires.vampire_spawn",
    "monsters.vampires.vampire",
)
C10_PROJECTION = "7670c4b3-6ec0-51a7-b4c4-481858459af5"
C10_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c10.json"
C10_ORACLE_IDENTITY = "ae38e83c8718ee88cd4c2644d1b00f7e9b723cfa84d8e32c04b35fac39b2c0f6"  # noqa: E501  # pragma: allowlist secret
C9_PROJECTION = "3703faf5-8b51-5c3f-b28c-b378b005f7bf"
C9_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-15b-c9.json"
C9_ORACLE_IDENTITY = "924321dff5ab1821de3a4cdf464e3db1aa28859238458ddd6a58663ddf15ab0c"  # noqa: E501  # pragma: allowlist secret
C8_PROJECTION = "e4f8f4fb-de6c-53c9-98f1-fa7a0159fe42"
C8_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-15c-c8.json"
C8_ORACLE_IDENTITY = "70646cd987dcf75adc7b57b6271e38c6ca8cc9b508584dac89c5acefafa3e8d9"  # noqa: E501  # pragma: allowlist secret


def _with_index(creature: TurnCreature, index: Any) -> TurnCreature:
    return dataclasses.replace(creature, index=index)


def test_an_unrelated_fixed_dc_override_leaves_other_operations_certified() -> None:
    climb = _with_component(
        real_index(),
        "glossary.climbing",
        "difficult_climb",
        supplied_by_override_id="house-rule",
    )
    base = real_index()
    assert governing_fingerprint(climb, Operation.FIXED_DC_CHECK) != (
        governing_fingerprint(base, Operation.FIXED_DC_CHECK)
    )
    for operation in (Operation.WEAPON_ATTACK, Operation.CREATURE_ATTACK):
        assert governing_fingerprint(climb, operation) == governing_fingerprint(
            base, operation
        )


@pytest.mark.parametrize("how", ["supplied", "suppressed"])
def test_an_overridden_creature_template_is_not_certified(how: str) -> None:
    index = real_index()
    if how == "supplied":
        changed = _with_component(
            index, WOLF, "wolf", supplied_by_override_id="house-rule"
        )
    else:  # a suppression leaves no supplied_by marker on what remains
        changed = dataclasses.replace(index, overridden=frozenset({WOLF}))
    wolf = _with_index(_creature(hp=40), changed)
    wizard = _medium_wizard()
    for proposal, actor in (
        (_bite(wolf, wizard), wizard),  # the template's own attack
        (_proposal(wolf), _attacker(CLUB)),  # its AC and defenses as a target
    ):
        with pytest.raises(AdjudicationRefusal) as caught:
            D20RulesSystemAdapter().require_supported(proposal, actor, _subjects(wolf))
        assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


@cache
def _superseded_c8_index() -> Any:
    """The superseded C8 successor, loaded from its committed file and bound
    under the projection it derives (not a hand-made identity)."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C8_FILE)
    assert oracle_identity(inputs.oracle) == C8_ORACLE_IDENTITY
    return index_for(inputs)


#: The 14 CRD Issue 15c operations, #211 M2's three encounter operations,
#: M2b's decline_reaction and creature_move, and M2c's ready and close_door,
#: certified on C12 itself. The CRD Issue 15b contest
#: is certified only with the S1 supplement (tested below).
EXECUTABLE = [
    op
    for op, cap in MANIFEST.items()
    if cap.status is CapabilityStatus.EXECUTABLE and op is not Operation.CONTEST
]


#: C11 typed Find Familiar's turn placement on ``spells.find_familiar/effect``,
#: which the creature attack reads for the familiar's creature type, and four
#: more spells' placements on their ``effect``, which starting and joining an
#: encounter read, Find Steed's also a steed's turn start (#231 M1); on every
#: earlier successor those four fingerprints differ from the pin (computed
#: per successor, not inferred). C12 typed no governing component at all.
MOVED_BY_C11 = frozenset(
    {
        Operation.CREATURE_ATTACK,
        Operation.START_ENCOUNTER,
        Operation.JOIN_ENCOUNTER,
        Operation.BEGIN_TURN,
    }
)
#: C19 typed the rest rules on ``glossary.long_rest``/``short_rest`` and
#: Trance, Resourceful and Only One at a Time, which the rest and both
#: recoveries read; on every earlier successor those three differ from the pin.
MOVED_BY_C19 = frozenset(
    {Operation.REST, Operation.KNOCKOUT_RECOVERY, Operation.STABLE_RECOVERY}
)
#: C20 typed facts only on per-subject Barbarian feature records and on
#: ``play.damage_and_healing/receiving_healing``, in no governing set: the
#: recertification (``review-15d-m1/recording-c20/recert/``) moved none.
MOVED_BY_C20: frozenset[Operation] = frozenset()
#: C21 typed Danger Sense and four creatures' Regeneration on per-subject
#: records, in no governing set: the recertification
#: (``review-15d-m1/recording-c21/recert/``) moved none. (The recovery sets
#: that gained ``glossary.unconscious/remains_prone`` moved with the code, on
#: every successor alike.)
MOVED_BY_C21: frozenset[Operation] = frozenset()
#: C22 typed sheet grants on per-subject species, feat and class feature
#: records, in no governing set: the recertification
#: (``review-15d-m1/recording-c22/recert/``) moved none.
MOVED_BY_C22: frozenset[Operation] = frozenset()
#: C23 typed Heroic Inspiration's reroll and the one-die limit, which every
#: operation governs (the reroll follows a holder's die in the shared dice
#: path), and the Unarmed Strike: every fingerprint moved, on every earlier
#: successor (``review-15d-m1/recording-c23/recert/``).
MOVED_BY_C23 = frozenset(op for op, cap in MANIFEST.items() if cap.fingerprint)
#: C24 typed facts only on nine per-subject records, in no governing set
#: (``test_no_operation_governs_a_component_c24_types``): none moved with the
#: data. ``begin_turn`` and ``weapon_attack`` moved with the code, on every
#: successor alike, so C23 keeps every fingerprint the manifest pins.
MOVED_BY_C24: frozenset[Operation] = frozenset()
#: C25 (award, auras) and C26 (Fighting Style, Loathsome Limbs) typed facts
#: only on per-subject records and the award's own pinned set: no operation
#: fingerprint moved with either's data (``review-15d-m1/m1-c25-cert/``,
#: ``review-15d-m1/m1-c26-cert/``), so neither needs a moved set here.
#: C28 (#231 M2) typed ``glossary.invisible/concealed`` and
#: ``glossary.prone/attacks_against_affected``, condition components every
#: operation governs: every fingerprint moved, on every earlier successor
#: (``.claude-pr/m2-scratch/cert28.md``, local and intermediate). C27 moved
#: none with its data.
MOVED_BY_C28 = frozenset(op for op, cap in MANIFEST.items() if cap.fingerprint)


def _refused_as_superseded(
    index: Any,
    operation: Operation,
    moved_since: frozenset[Operation] = MOVED_BY_C11,
    *,
    before_c19: bool = True,
    from_c23: bool = False,
) -> None:
    """Only the certified release (and C11's one moved fingerprint, on a
    successor before C11, C19's three, on any successor before C19, and
    C20's, C21's, C22's and C23's, on any successor before them) differs; the
    certificate is refused before any dice."""
    moved = governing_fingerprint(index, operation) != MANIFEST[operation].fingerprint
    before = MOVED_BY_C19 if before_c19 else frozenset()
    later = (
        MOVED_BY_C24
        | MOVED_BY_C28
        | (
            frozenset()
            if from_c23
            else MOVED_BY_C20 | MOVED_BY_C21 | MOVED_BY_C22 | MOVED_BY_C23
        )
    )
    expected = moved_since | later | before
    assert moved is (operation in expected)
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(operation, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


@cache
def _superseded_c11_inputs() -> Any:
    """The superseded C11 successor, loaded from its committed file."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C11_FILE)
    assert oracle_identity(inputs.oracle) == C11_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c11_index() -> Any:
    """C11 bound under the projection it derives (not a hand-made identity)."""
    return index_for(_superseded_c11_inputs())


@cache
def _superseded_c10_inputs() -> Any:
    """The superseded C10 successor, loaded from its committed file."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C10_FILE)
    assert oracle_identity(inputs.oracle) == C10_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c10_index() -> Any:
    """C10 bound under the projection it derives (not a hand-made identity)."""
    return index_for(_superseded_c10_inputs())


@cache
def _superseded_c9_inputs() -> Any:
    """The superseded C9 successor, loaded from its committed file."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C9_FILE)
    assert oracle_identity(inputs.oracle) == C9_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c9_index() -> Any:
    """C9 bound under the projection it derives (not a hand-made identity)."""
    return index_for(_superseded_c9_inputs())


@cache
def _superseded_c13_inputs() -> Any:
    """The superseded C13 successor, loaded from its committed file."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C13_FILE)
    assert oracle_identity(inputs.oracle) == C13_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c13_index() -> Any:
    """C13 bound under the projection it derives (not a hand-made identity)."""
    index = index_for(_superseded_c13_inputs())
    assert index.binding.mechanical_projection_uuid == UUID(C13_PROJECTION)
    return index


@cache
def _superseded_c14_inputs() -> Any:
    """The superseded C14 successor, loaded from its committed file."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C14_FILE)
    assert oracle_identity(inputs.oracle) == C14_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c14_index() -> Any:
    """C14 bound under the projection it derives (not a hand-made identity)."""
    index = index_for(_superseded_c14_inputs())
    assert index.binding.mechanical_projection_uuid == UUID(C14_PROJECTION)
    return index


@cache
def _superseded_c15_inputs() -> Any:
    """The superseded C15 successor, loaded from its committed file."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C15_FILE)
    assert oracle_identity(inputs.oracle) == C15_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c15_index() -> Any:
    """C15 bound under the projection it derives (not a hand-made identity)."""
    index = index_for(_superseded_c15_inputs())
    assert index.binding.mechanical_projection_uuid == UUID(C15_PROJECTION)
    return index


@cache
def _superseded_c16_inputs() -> Any:
    """The superseded C16 successor, loaded from its committed file."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C16_FILE)
    assert oracle_identity(inputs.oracle) == C16_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c16_index() -> Any:
    """C16 bound under the projection it derives (not a hand-made identity)."""
    index = index_for(_superseded_c16_inputs())
    assert index.binding.mechanical_projection_uuid == UUID(C16_PROJECTION)
    return index


@cache
def _superseded_c17_inputs() -> Any:
    """The superseded C17 successor, loaded from its committed file."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C17_FILE)
    assert oracle_identity(inputs.oracle) == C17_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c17_index() -> Any:
    """C17 bound under the projection it derives (not a hand-made identity)."""
    index = index_for(_superseded_c17_inputs())
    assert index.binding.mechanical_projection_uuid == UUID(C17_PROJECTION)
    return index


@cache
def _superseded_c22_inputs() -> Any:
    """The superseded C22 successor, loaded from its committed file."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C22_FILE)
    assert oracle_identity(inputs.oracle) == C22_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c22_index() -> Any:
    """C22 bound under the projection it derives (not a hand-made identity)."""
    index = index_for(_superseded_c22_inputs())
    assert index.binding.mechanical_projection_uuid == UUID(C22_PROJECTION)
    return index


@cache
def _superseded_c21_inputs() -> Any:
    """The superseded C21 successor, loaded from its committed file."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C21_FILE)
    assert oracle_identity(inputs.oracle) == C21_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c21_index() -> Any:
    """C21 bound under the projection it derives (not a hand-made identity)."""
    index = index_for(_superseded_c21_inputs())
    assert index.binding.mechanical_projection_uuid == UUID(C21_PROJECTION)
    return index


@cache
def _superseded_c20_inputs() -> Any:
    """The superseded C20 successor, loaded from its committed file."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C20_FILE)
    assert oracle_identity(inputs.oracle) == C20_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c20_index() -> Any:
    """C20 bound under the projection it derives (not a hand-made identity)."""
    index = index_for(_superseded_c20_inputs())
    assert index.binding.mechanical_projection_uuid == UUID(C20_PROJECTION)
    return index


@cache
def _superseded_c19_inputs() -> Any:
    """The superseded C19 successor, loaded from its committed file."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C19_FILE)
    assert oracle_identity(inputs.oracle) == C19_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c19_index() -> Any:
    """C19 bound under the projection it derives (not a hand-made identity)."""
    index = index_for(_superseded_c19_inputs())
    assert index.binding.mechanical_projection_uuid == UUID(C19_PROJECTION)
    return index


@cache
def _superseded_c18_inputs() -> Any:
    """The superseded C18 successor, loaded from its committed file."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C18_FILE)
    assert oracle_identity(inputs.oracle) == C18_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c18_index() -> Any:
    """C18 bound under the projection it derives (not a hand-made identity)."""
    index = index_for(_superseded_c18_inputs())
    assert index.binding.mechanical_projection_uuid == UUID(C18_PROJECTION)
    return index


@cache
def _superseded_c23_inputs() -> Any:
    """The superseded C23 successor, loaded from its committed file."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C23_FILE)
    assert oracle_identity(inputs.oracle) == C23_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c23_index() -> Any:
    """C23 bound under the projection it derives (not a hand-made identity)."""
    index = index_for(_superseded_c23_inputs())
    assert index.binding.mechanical_projection_uuid == UUID(C23_PROJECTION)
    return index


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c23_successor_is_refused(operation: Operation) -> None:
    """A story still bound to C23 is refused every operation before any die,
    on its projection alone: C24 moved no fingerprint with its data."""
    _refused_as_superseded(
        _superseded_c23_index(), operation, frozenset(), before_c19=False, from_c23=True
    )


def test_the_contest_is_refused_on_the_superseded_c23_successor_with_s1() -> None:
    index = index_for(_superseded_c23_inputs(), (s1_entry(),))
    # C24 to C27 moved no contest component; C28 moved them all (MOVED_BY_C28).
    assert governing_fingerprint(index, Operation.CONTEST) != (
        MANIFEST[Operation.CONTEST].fingerprint
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_only_the_nine_c24_records_are_stale_from_c23() -> None:
    """C24 typed 12 facts on 9 components of nine records: a subject
    certificate made on C23 for one of them is stale on C24, and every other
    record keeps its digest."""
    new, old = _superseded_c24_index(), _superseded_c23_index()
    assert new.records.keys() == old.records.keys()
    moved = [
        k for k in new.records if certify_template(old, k) != certify_template(new, k)
    ]
    assert sorted(moved) == list(C24_RECORDS)


@cache
def _superseded_c24_inputs() -> Any:
    """The superseded C24 successor, loaded from its committed file."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C24_FILE)
    assert oracle_identity(inputs.oracle) == C24_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c24_index() -> Any:
    """C24 bound under the projection it derives (not a hand-made identity)."""
    index = index_for(_superseded_c24_inputs())
    assert index.binding.mechanical_projection_uuid == UUID(C24_PROJECTION)
    return index


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c24_successor_is_refused(operation: Operation) -> None:
    """A story still bound to C24 is refused every operation before any die,
    on its projection alone: C25 moved no operation fingerprint
    (``review-15d-m1/m1-c25-cert/recert/``); nor did C24 from C23."""
    _refused_as_superseded(
        _superseded_c24_index(), operation, frozenset(), before_c19=False, from_c23=True
    )


def test_only_the_six_c25_records_are_stale_from_c24() -> None:
    """C25 typed the award and the auras on six records: a subject
    certificate made on C24 for one of them is stale on C25, and every other
    record keeps its digest."""
    new, old = _superseded_c25_index(), _superseded_c24_index()
    assert new.records.keys() == old.records.keys()
    moved = [
        k for k in new.records if certify_template(old, k) != certify_template(new, k)
    ]
    assert sorted(moved) == list(C25_RECORDS)


@cache
def _superseded_c25_inputs() -> Any:
    """The superseded C25 successor, loaded from its committed file."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C25_FILE)
    assert oracle_identity(inputs.oracle) == C25_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c25_index() -> Any:
    """C25 bound under the projection it derives (not a hand-made identity)."""
    index = index_for(_superseded_c25_inputs())
    assert index.binding.mechanical_projection_uuid == UUID(C25_PROJECTION)
    return index


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c25_successor_is_refused(operation: Operation) -> None:
    """A story still bound to C25 is refused every operation before any die,
    on its projection alone: C26 moved no operation fingerprint
    (``review-15d-m1/m1-c26-cert/recert/``); the four that moved in this
    batch moved with the code, on C25 alike."""
    _refused_as_superseded(
        _superseded_c25_index(), operation, frozenset(), before_c19=False, from_c23=True
    )


def test_only_the_nine_c26_records_are_stale_from_c25() -> None:
    """C26 typed 15 facts on nine records: a subject certificate made on C25
    for one of them is stale on C26, and every other record keeps its
    digest."""
    new, old = _superseded_c26_index(), _superseded_c25_index()
    assert new.records.keys() == old.records.keys()
    moved = [
        k for k in new.records if certify_template(old, k) != certify_template(new, k)
    ]
    assert sorted(moved) == list(C26_RECORDS)


@cache
def _superseded_c26_inputs() -> Any:
    """The superseded C26 successor, loaded from its committed file (schema
    38, lifted to 39 on load)."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C26_FILE)
    assert oracle_identity(inputs.oracle) == C26_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c26_index() -> Any:
    """C26 bound under the projection it derives: the lift keeps it."""
    index = index_for(_superseded_c26_inputs())
    assert index.binding.mechanical_projection_uuid == UUID(C26_PROJECTION)
    return index


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c26_successor_is_refused(operation: Operation) -> None:
    """A story still bound to C26 is refused every operation before any die,
    on its projection alone: C27 moved no operation fingerprint
    (``review-15d-m1/m1-c27-cert/recert/``); the six that moved in this batch
    moved with the code, on C26 alike."""
    _refused_as_superseded(
        _superseded_c26_index(), operation, frozenset(), before_c19=False, from_c23=True
    )


def test_only_the_eight_c27_records_are_stale_from_c26() -> None:
    """C27 typed 9 facts on eight creature templates: a subject certificate
    made on C26 for one of them is stale on C27, and every other record keeps
    its digest."""
    new, old = _superseded_c27_index(), _superseded_c26_index()
    assert new.records.keys() == old.records.keys()
    moved = [
        k for k in new.records if certify_template(old, k) != certify_template(new, k)
    ]
    assert sorted(moved) == list(C27_RECORDS)


@cache
def _superseded_c27_inputs() -> Any:
    """The superseded C27 successor, loaded from its committed file (schema
    39, lifted to 40 on load)."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C27_FILE)
    assert oracle_identity(inputs.oracle) == C27_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c27_index() -> Any:
    """C27 bound under the projection it derives: the 39 -> 40 lift keeps it."""
    index = index_for(_superseded_c27_inputs())
    assert index.binding.mechanical_projection_uuid == UUID(C27_PROJECTION)
    return index


@cache
def _superseded_c28_inputs() -> Any:
    """The superseded C28 successor, loaded from its committed file (schema
    40, lifted to 41 on load)."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C28_FILE)
    assert oracle_identity(inputs.oracle) == C28_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c28_index() -> Any:
    """C28 bound under the projection it derives: the 40 -> 41 lift keeps it."""
    index = index_for(_superseded_c28_inputs())
    assert index.binding.mechanical_projection_uuid == UUID(C28_PROJECTION)
    return index


@pytest.mark.parametrize(
    "operation",
    [
        Operation.INITIATIVE,
        Operation.START_ENCOUNTER,
        Operation.WEAPON_ATTACK,
        Operation.CREATURE_ATTACK,
        Operation.HIDE,
    ],
    ids=lambda op: op.value,
)
def test_the_superseded_c28_successor_is_refused_on_its_projection(
    operation: Operation,
) -> None:
    """C29 moved no governing set (``.claude-pr/m2-scratch/cert29.md``): a
    story still bound to C28 keeps every fingerprint and is refused on its
    projection alone, before any die. A sample; the full sweep waits until
    the adapter settles."""
    index = _superseded_c28_index()
    assert governing_fingerprint(index, operation) == MANIFEST[operation].fingerprint
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(operation, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


@cache
def _superseded_c29_inputs() -> Any:
    """The superseded C29 successor, loaded from its committed file (schema
    41, lifted to 42 on load)."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C29_FILE)
    assert oracle_identity(inputs.oracle) == C29_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c29_index() -> Any:
    """C29 bound under the projection it derives: the 41 -> 42 lift keeps it."""
    index = index_for(_superseded_c29_inputs())
    assert index.binding.mechanical_projection_uuid == UUID(C29_PROJECTION)
    return index


@pytest.mark.parametrize(
    "operation",
    [
        Operation.INITIATIVE,
        Operation.START_ENCOUNTER,
        Operation.WEAPON_ATTACK,
        Operation.CREATURE_ATTACK,
        Operation.HIDE,
    ],
    ids=lambda op: op.value,
)
def test_the_superseded_c29_successor_is_refused_on_its_projection(
    operation: Operation,
) -> None:
    """C30 is C29 under schema 42 and moved no governing set
    (``.claude-pr/m2-scratch/cert30.md``): a story still bound to C29 keeps
    every fingerprint and is refused on its projection alone, before any die."""
    index = _superseded_c29_index()
    assert governing_fingerprint(index, operation) == MANIFEST[operation].fingerprint
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(operation, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    assert C29_PROJECTION in caught.value.detail


def test_c30_moves_no_component_template_or_governing_set() -> None:
    """C30 admits nothing new (schema 42 renders 113 manifest rows' closure):
    every component keeps its schema id, every template its digest and every
    executable operation its governing fingerprint; only the projection moves."""
    new, old = _superseded_c30_index(), _superseded_c29_index()
    assert new.binding.mechanical_projection_uuid == UUID(C30_PROJECTION)
    assert new.records.keys() == old.records.keys()
    for key, record in new.records.items():
        assert certify_template(new, key) == certify_template(old, key), key
        for c in record.components:
            moved = old.component(key, c.semantic_key)
            assert moved is not None
            assert component_schema_id(moved) == component_schema_id(c), key
    for operation in EXECUTABLE:
        assert governing_fingerprint(new, operation) == governing_fingerprint(
            old, operation
        )


@cache
def _superseded_c30_inputs() -> Any:
    """The superseded C30 successor, loaded from its committed file (schema
    42, lifted to 43 on load)."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C30_FILE)
    assert oracle_identity(inputs.oracle) == C30_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c30_index() -> Any:
    """C30 bound under the projection it derives: the 42 -> 43 lift keeps it."""
    index = index_for(_superseded_c30_inputs())
    assert index.binding.mechanical_projection_uuid == UUID(C30_PROJECTION)
    return index


@pytest.mark.parametrize(
    "operation",
    [
        Operation.INITIATIVE,
        Operation.START_ENCOUNTER,
        Operation.WEAPON_ATTACK,
        Operation.CREATURE_ATTACK,
        Operation.HIDE,
        Operation.END_TURN,
    ],
    ids=lambda op: op.value,
)
def test_the_superseded_c30_successor_is_refused_on_its_projection(
    operation: Operation,
) -> None:
    """C31 moved no governing set (``.claude-pr/m2-next/cert31/``): a story
    still bound to C30 keeps every fingerprint, END_TURN's included, and is
    refused on its projection alone, before any die."""
    index = _superseded_c30_index()
    assert governing_fingerprint(index, operation) == MANIFEST[operation].fingerprint
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(operation, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    assert C30_PROJECTION in caught.value.detail


_SHARED_SPACE = ("play.combat", "ending_in_occupied_space")


def _clause(component: Any) -> Any:
    """What ``component_schema_id`` does not hash: the trigger, recurrence and
    each fact's qualifier (with the facts themselves, by payload)."""
    return (
        component.applies_when,
        component.recurs,
        tuple((f.fact_key, f.fact, f.qualifier) for f in component.facts),
    )


def test_c31_types_only_the_turn_end_shared_space_clause() -> None:
    """C31 adds ``applies_when`` and one fact qualifier on one component.
    ``component_schema_id`` hashes neither, so no component id, template
    digest or governing fingerprint moves; only that component's clause and
    the projection do."""
    new, old = real_index(), _superseded_c30_index()
    assert new.binding.mechanical_projection_uuid == UUID(C31_PROJECTION)
    assert new.records.keys() == old.records.keys()
    moved = []
    for key, record in new.records.items():
        assert certify_template(new, key) == certify_template(old, key), key
        for c in record.components:
            was = old.component(key, c.semantic_key)
            assert was is not None
            assert component_schema_id(was) == component_schema_id(c), key
            if _clause(was) != _clause(c):
                moved.append((key, c.semantic_key))
    assert moved == [_SHARED_SPACE]
    for operation in EXECUTABLE:
        assert governing_fingerprint(new, operation) == governing_fingerprint(
            old, operation
        )
    shared = new.component(*_SHARED_SPACE)
    assert shared is not None and shared.applies_when is not None
    assert shared.applies_when.kind.value == "ends_turn_in_occupied_space"
    assert [f.qualifier is not None for f in shared.facts] == [True]
    assert old.component(*_SHARED_SPACE).applies_when is None  # type: ignore[union-attr]


def test_the_projection_pins_the_clause_the_schema_id_cannot_see() -> None:
    """The release pin, not a fingerprint, is what tells C31's clause from a
    changed one: at the same schema, dropping the qualifier or one of its
    arms re-identifies the projection (``projection_payload`` hashes
    ``fact_qualifiers``), so ``CERTIFIED_RELEASE`` refuses it."""
    from afterworlds.ingestion.mechanical.oracle import candidate_from_accepted_inputs
    from afterworlds.ingestion.mechanical.projection import identify_projection

    candidate = candidate_from_accepted_inputs(
        load_accepted_inputs(COMMITTED_ORACLE_DIR / C31_FILE)
    )
    assert identify_projection(candidate).projection_uuid == C31_PROJECTION

    def changed(**edit: Any) -> str:
        rep = candidate.representation
        parts = tuple(
            (
                dataclasses.replace(c, **edit)
                if (c.record_key, c.semantic_key) == _SHARED_SPACE
                else c
            )
            for c in rep.components
        )
        changed_rep = dataclasses.replace(rep, components=parts)
        return identify_projection(
            dataclasses.replace(candidate, representation=changed_rep)
        ).projection_uuid

    [draft] = [
        c
        for c in candidate.representation.components
        if (c.record_key, c.semantic_key) == _SHARED_SPACE
    ]
    [qualifier] = draft.fact_qualifiers
    tiny_only = dataclasses.replace(
        qualifier,
        applies_when=dataclasses.replace(
            qualifier.applies_when, any_of=qualifier.applies_when.any_of[:1]
        ),
    )
    assert changed(fact_qualifiers=()) not in (C31_PROJECTION, C30_PROJECTION)
    assert changed(fact_qualifiers=(tiny_only,)) not in (C31_PROJECTION, C30_PROJECTION)


def test_c29_moves_only_the_257_creature_templates_and_types_their_senses() -> None:
    """C29 typed the 309 printed Senses grants on 257 stat blocks: a subject
    certificate made on C28 for one of them is stale on C29, every other
    record keeps its digest, and the release now types creature sight."""
    from afterworlds.pipeline.rpg import vision

    new, old = _superseded_c29_index(), _superseded_c28_index()
    assert new.records.keys() == old.records.keys()
    moved = [
        k for k in new.records if certify_template(old, k) != certify_template(new, k)
    ]
    assert len(moved) == 257
    families = {k.split(".")[0] for k in moved}
    assert families == {"animals", "monsters", "spells", "magic_items"}
    assert WOLF in moved
    assert (vision.senses_typed(old), vision.senses_typed(new)) == (False, True)


def test_every_executable_operation_certifies_on_the_selected_c31_successor() -> None:
    index = real_index()
    # CRD Issue 15d adds join_encounter, then rage, then rest; #231 M2 adds
    # second_wind, lay_on_hands, healing_item (recovery) and action_surge,
    # help (everyday), escape_grapple and release_grapple (P1-04), dodge,
    # hide, search, species_trait and breath_weapon, don_doff, item_grant,
    # purchase, light_source, thrown_item, burning, gear_use and hazard (gear),
    # channel_divinity (paladin)
    assert len(EXECUTABLE) == 45
    assert (
        index.binding.package_uuid,
        index.binding.release_version,
        index.binding.mechanical_projection_uuid,
    ) == CERTIFIED_RELEASE
    assert CERTIFIED_RELEASE[2] == UUID(C31_PROJECTION)
    for operation in EXECUTABLE:
        certificate = certify(operation, index)
        assert certificate.projection_uuid == UUID(C31_PROJECTION)
        assert certificate.fingerprint == MANIFEST[operation].fingerprint


def test_begin_turn_certifies_what_regaining_at_0_reads() -> None:
    """A typed Regeneration's regain at 0 (``damage.regenerate``) reads the
    death-save counters' reset, the falling Unconscious it ends and Prone
    after Unconscious; ``begin_turn`` governs all three (Prone as a condition
    record, like every operation), ``end_turn`` only the condition."""
    regain = {
        ("play.damage_and_healing", "death_saving_throws"),
        ("play.damage_and_healing", "falling_unconscious"),
    }
    prone = ("glossary.unconscious", "remains_prone")
    index = real_index()
    assert regain | {prone} <= set(_governing(index, Operation.BEGIN_TURN))
    assert not regain & set(_governing(index, Operation.END_TURN))
    for operation in (
        Operation.END_TURN,
        Operation.DEATH_SAVING_THROW,
        Operation.STABILIZE,
        Operation.STABLE_RECOVERY,
        Operation.KNOCKOUT_RECOVERY,
    ):
        assert prone in set(_governing(index, operation))


#: The creating components a spell-placed creature's turn is read from
#: (``created_turns.placement``, #231 M1 Initiative).
PLACEMENTS = (
    ("spells.animate_objects", "effect"),
    ("spells.find_steed", "effect"),
    ("spells.giant_insect", "effect"),
    ("spells.summon_dragon", "effect"),
)
_ENTRY = (Operation.START_ENCOUNTER, Operation.JOIN_ENCOUNTER)


def test_combat_entry_governs_the_four_spell_placements() -> None:
    """Start and join govern each placement they read; ending or leaving an
    encounter reads none."""
    index = real_index()
    for operation in _ENTRY:
        assert set(PLACEMENTS) <= set(_governing(index, operation))
    for operation in (Operation.END_ENCOUNTER, Operation.LEAVE_ENCOUNTER):
        assert not set(PLACEMENTS) & set(_governing(index, operation))


@pytest.mark.parametrize("placement", PLACEMENTS, ids=lambda p: p[0])
def test_an_override_of_a_spell_placement_refuses_combat_entry(
    placement: tuple[str, str],
) -> None:
    """A house rule on a placement's creating component refuses starting and
    joining an encounter as incompatible, and leaves ending one certified."""
    changed = _with_component(
        real_index(), *placement, supplied_by_override_id="house-rule"
    )
    for operation in _ENTRY:
        with pytest.raises(AdjudicationRefusal) as caught:
            certify(operation, changed)
        assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    assert certify(Operation.END_ENCOUNTER, changed).fingerprint == (
        MANIFEST[Operation.END_ENCOUNTER].fingerprint
    )


def test_the_grant_baseline_is_exactly_the_selected_releases() -> None:
    """``GRANT_BASELINE`` is what the certified release carries, component by
    component, for each family it holds (no drift either way), all on
    records C22 or C23 (Gift of the Depths' Swim Speed) typed."""
    from afterworlds.pipeline.rpg.capability import GRANT_BASELINE, grant_count

    index = real_index()
    for family, baseline in GRANT_BASELINE.items():
        carried = {
            (key, c.semantic_key): n
            for key, record in index.records.items()
            for c in record.components
            if (n := grant_count(index, key, c.semantic_key, family))
        }
        assert carried == baseline, family
        typed = {*C22_RECORDS, *C23_RECORDS}
        assert {record for record, _ in baseline} <= typed, family


FIND_STEED = ("spells.find_steed", "effect")


def test_a_steeds_turn_start_governs_find_steeds_placement_only() -> None:
    """``begin_turn`` reads Find Steed's placement for a steed's own turn
    (``created_turns.own_turn``, D2 a); ``end_turn`` and the death save do
    not, nor do the other spells' placements govern ``begin_turn``."""
    index = real_index()
    assert FIND_STEED in set(_governing(index, Operation.BEGIN_TURN))
    for operation in (Operation.END_TURN, Operation.DEATH_SAVING_THROW):
        assert FIND_STEED not in set(_governing(index, operation))
    others = set(PLACEMENTS) - {FIND_STEED}
    assert not others & set(_governing(index, Operation.BEGIN_TURN))


@pytest.mark.parametrize(
    "change",
    [{"supplied_by_override_id": "house-rule"}, {"facts": ()}],
    ids=["override", "placement-omitted"],
)
def test_a_changed_find_steed_placement_refuses_turn_start_only(
    change: dict[str, Any],
) -> None:
    """A house rule on Find Steed's effect, or one omitting its placement
    (the steed would otherwise begin an ordinary turn), refuses ``begin_turn``
    as incompatible before any die; ``end_turn`` stays certified."""
    changed = _with_component(real_index(), *FIND_STEED, **change)
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.BEGIN_TURN, changed)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    assert certify(Operation.END_TURN, changed).fingerprint == (
        MANIFEST[Operation.END_TURN].fingerprint
    )


def test_turn_start_without_find_steeds_effect_is_missing_authority() -> None:
    index = real_index()
    record = index.records[FIND_STEED[0]]
    gone = dataclasses.replace(
        record,
        components=tuple(
            c for c in record.components if c.semantic_key != FIND_STEED[1]
        ),
    )
    stripped = dataclasses.replace(
        index, records={**index.records, FIND_STEED[0]: gone}
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.BEGIN_TURN, stripped)
    assert caught.value.kind is RefusalKind.MISSING_AUTHORITY


def test_another_spells_placement_override_leaves_turn_start_certified() -> None:
    changed = _with_component(
        real_index(), "spells.summon_dragon", "effect", supplied_by_override_id="x"
    )
    assert certify(Operation.BEGIN_TURN, changed).fingerprint == (
        MANIFEST[Operation.BEGIN_TURN].fingerprint
    )


@pytest.mark.parametrize(
    "record",
    [
        "classes.monk.unarmored_defense",
        "classes.sorcerer.draconic_sorcery.draconic_resilience",
    ],
)
def test_an_override_of_a_c22_armor_class_base_refuses_the_target(record: str) -> None:
    """C22 types the Monk's and Draconic Resilience's own bases (sheet grants
    certified per subject, in no shared set). The Armor Class reader names
    the base's certified digest, and a house rule on it refuses the target's
    Armor Class as incompatible; the other base's override does not."""
    from afterworlds.models.dnd5e_state import BaseArmorClass, GrantSource
    from afterworlds.pipeline.rpg import defense
    from tests.rpg_characters import srd_character
    from tests.services.dnd5e_state.builders import legal_character

    monk = "classes.monk.unarmored_defense"
    index = real_index()
    state = legal_character(index, "classes.monk", 1).model_copy(
        update={
            "base_armor_class": BaseArmorClass(
                source=GrantSource(record_key=monk, component_key="unarmored_defense")
            )
        }
    )
    ac = defense.armor_class(srd_character(state, index=index))
    assert ac.source == monk
    assert ac.authorities[f"source:{monk}"] == certify_template(index, monk)
    ruled = dataclasses.replace(index, overridden=frozenset({record}))
    target = srd_character(state, index=ruled)
    if record != monk:  # the Monk holds no Draconic Resilience: never read
        assert defense.armor_class(target).source == monk
        return
    with pytest.raises(AdjudicationRefusal) as caught:
        defense.armor_class(target)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    assert f"an override changed {monk}" in caught.value.detail


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c22_successor_is_refused(operation: Operation) -> None:
    """A story still bound to C22 is refused every operation before any die."""
    index = _superseded_c22_index()
    # Every fingerprint moved with C23 (computed: MOVED_BY_C23).
    _refused_as_superseded(index, operation, frozenset(), before_c19=False)


def test_the_contest_is_refused_on_the_superseded_c22_successor_with_s1() -> None:
    index = index_for(_superseded_c22_inputs(), (s1_entry(),))
    assert governing_fingerprint(index, Operation.CONTEST) != (
        MANIFEST[Operation.CONTEST].fingerprint
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_only_the_five_c23_records_are_stale_from_c22() -> None:
    """C23 typed 11 facts on 8 components of five records: a subject
    certificate made on C22 for one of them is stale on C23, and every other
    record (the other species, Rage, every creature template) keeps its
    digest."""
    new, old = _superseded_c23_index(), _superseded_c22_index()
    assert new.records.keys() == old.records.keys()
    moved = [
        k for k in new.records if certify_template(old, k) != certify_template(new, k)
    ]
    assert sorted(moved) == list(C23_RECORDS)


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c21_successor_is_refused(operation: Operation) -> None:
    """A story still bound to C21 is refused every operation before any die."""
    index = _superseded_c21_index()
    # Only C22's and C23's moved fingerprints differ (C23's: all).
    _refused_as_superseded(index, operation, frozenset(), before_c19=False)


def test_the_contest_is_refused_on_the_superseded_c21_successor_with_s1() -> None:
    index = index_for(_superseded_c21_inputs(), (s1_entry(),))
    # C23 moved the contest's fingerprint too (its reroll rules).
    assert governing_fingerprint(index, Operation.CONTEST) != (
        MANIFEST[Operation.CONTEST].fingerprint
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_only_the_nineteen_c22_records_are_stale_from_c21() -> None:
    """C22 typed 55 facts on 23 components of nineteen records: a subject
    certificate made on C21 for one of them is stale on C22, and every other
    record, Rage, the Barbarian's Unarmored Defense and every creature
    template among them, keeps its digest."""
    new, old = _superseded_c22_index(), _superseded_c21_index()
    assert new.records.keys() == old.records.keys()
    moved = [
        k for k in new.records if certify_template(old, k) != certify_template(new, k)
    ]
    assert sorted(moved) == list(C22_RECORDS)


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c20_successor_is_refused(operation: Operation) -> None:
    """A story still bound to C20 is refused every operation before any die."""
    index = _superseded_c20_index()
    # Only C21's, C22's and C23's moved fingerprints differ (C23's: all).
    _refused_as_superseded(index, operation, frozenset(), before_c19=False)


def test_the_contest_is_refused_on_the_superseded_c20_successor_with_s1() -> None:
    index = index_for(_superseded_c20_inputs(), (s1_entry(),))
    # C23 moved the contest's fingerprint too (its reroll rules).
    assert governing_fingerprint(index, Operation.CONTEST) != (
        MANIFEST[Operation.CONTEST].fingerprint
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_only_the_five_c21_records_are_stale_from_c20() -> None:
    """C21 typed five facts on five components of five records: a subject
    certificate made on C20 for one of them is stale on C21, and every other
    record, the Barbarian, Dodge and every other creature template among
    them, keeps its digest (compared on the superseded C21; C22 is tested
    above)."""
    new, old = _superseded_c21_index(), _superseded_c20_index()
    assert new.records.keys() == old.records.keys()
    moved = [
        k for k in new.records if certify_template(old, k) != certify_template(new, k)
    ]
    assert sorted(moved) == list(C21_RECORDS)


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c19_successor_is_refused(operation: Operation) -> None:
    """A story still bound to C19 is refused every operation before any die."""
    index = _superseded_c19_index()
    # Every later successor's moved fingerprints differ (C23's: all).
    _refused_as_superseded(index, operation, frozenset(), before_c19=False)


def test_the_contest_is_refused_on_the_superseded_c19_successor_with_s1() -> None:
    index = index_for(_superseded_c19_inputs(), (s1_entry(),))
    # C23 moved the contest's fingerprint too (its reroll rules).
    assert governing_fingerprint(index, Operation.CONTEST) != (
        MANIFEST[Operation.CONTEST].fingerprint
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_only_the_four_c20_records_are_stale_from_c19() -> None:
    """C20 typed six facts on four components of four records: a subject
    certificate made on C19 for one of them is stale on C20, and every other
    record, each creature template and the Rage and Barbarian records among
    them, keeps its digest (compared on the superseded C20; C21 is tested
    above)."""
    new, old = _superseded_c20_index(), _superseded_c19_index()
    assert new.records.keys() == old.records.keys()
    moved = [
        k for k in new.records if certify_template(old, k) != certify_template(new, k)
    ]
    assert sorted(moved) == list(C20_RECORDS)


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c18_successor_is_refused(operation: Operation) -> None:
    """A story still bound to C18 is refused every operation before any die."""
    index = _superseded_c18_index()
    # C19's three moved fingerprints and every later one differ (C23's: all).
    _refused_as_superseded(index, operation, frozenset())


def test_the_contest_is_refused_on_the_superseded_c18_successor_with_s1() -> None:
    index = index_for(_superseded_c18_inputs(), (s1_entry(),))
    # C23 moved the contest's fingerprint too (its reroll rules).
    assert governing_fingerprint(index, Operation.CONTEST) != (
        MANIFEST[Operation.CONTEST].fingerprint
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_only_the_seven_c19_records_are_stale_from_c18() -> None:
    """C19 typed seventeen facts on fourteen components of seven records: a
    subject certificate made on C18 for one of them is stale on C19, and
    every other record, each creature template among them, keeps its digest
    (compared on the superseded C19; C20 is tested above)."""
    new, old = _superseded_c19_index(), _superseded_c18_index()
    assert new.records.keys() == old.records.keys()
    moved = [
        k for k in new.records if certify_template(old, k) != certify_template(new, k)
    ]
    assert sorted(moved) == list(C19_RECORDS)


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c17_successor_is_refused(operation: Operation) -> None:
    """A story still bound to C17 is refused every operation before any die."""
    index = _superseded_c17_index()
    # C18 typed no governing component; only C19's three differ.
    _refused_as_superseded(index, operation, frozenset())


def test_the_contest_is_refused_on_the_superseded_c17_successor_with_s1() -> None:
    index = index_for(_superseded_c17_inputs(), (s1_entry(),))
    # C23 moved the contest's fingerprint too (its reroll rules).
    assert governing_fingerprint(index, Operation.CONTEST) != (
        MANIFEST[Operation.CONTEST].fingerprint
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_only_the_rage_record_is_stale_from_c17() -> None:
    """C18 typed one fact, Rage's Heavy armor entry restriction, on one
    component of one Barbarian record: a subject certificate made on C17 for
    Rage is stale on C18, and every other record, Primal Knowledge and each
    creature template among them, keeps its digest (compared on the
    superseded C18; C19 moved Rage again, tested above)."""
    new, old = _superseded_c18_index(), _superseded_c17_index()
    assert new.records.keys() == old.records.keys()
    moved = [
        k for k in new.records if certify_template(old, k) != certify_template(new, k)
    ]
    assert sorted(moved) == list(C18_RECORDS)


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c16_successor_is_refused(operation: Operation) -> None:
    """A story still bound to C16 is refused every operation before any die."""
    index = _superseded_c16_index()
    # C17 and C18 typed no governing component; only C19's three differ.
    _refused_as_superseded(index, operation, frozenset())


def test_the_contest_is_refused_on_the_superseded_c16_successor_with_s1() -> None:
    index = index_for(_superseded_c16_inputs(), (s1_entry(),))
    # C23 moved the contest's fingerprint too (its reroll rules).
    assert governing_fingerprint(index, Operation.CONTEST) != (
        MANIFEST[Operation.CONTEST].fingerprint
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_only_the_two_barbarian_records_are_stale_from_c16() -> None:
    """C17 typed Rage and Primal Knowledge on four components of two
    Barbarian records: a subject certificate made on C16 for one of them is
    stale on C17, and every other record, each creature template among them,
    keeps its digest (compared on the superseded C17; C18 moved Rage again,
    tested above)."""
    new, old = _superseded_c17_index(), _superseded_c16_index()
    assert new.records.keys() == old.records.keys()
    moved = [
        k for k in new.records if certify_template(old, k) != certify_template(new, k)
    ]
    assert sorted(moved) == list(C17_RECORDS)


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c15_successor_is_refused(operation: Operation) -> None:
    """A story still bound to C15 is refused every operation before any die."""
    index = _superseded_c15_index()
    # C16 to C18 typed no governing component; only C19's three differ.
    _refused_as_superseded(index, operation, frozenset())


def test_the_contest_is_refused_on_the_superseded_c15_successor_with_s1() -> None:
    index = index_for(_superseded_c15_inputs(), (s1_entry(),))
    # C23 moved the contest's fingerprint too (its reroll rules).
    assert governing_fingerprint(index, Operation.CONTEST) != (
        MANIFEST[Operation.CONTEST].fingerprint
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_only_the_336_creature_templates_are_stale_from_c15() -> None:
    """C16 typed one printed-XP fact on one component of each creature
    profile: a template certificate made on C15 for any creature is stale on
    C16, and every other record keeps its digest (compared on the superseded
    C16; C17 moved two Barbarian records, tested above)."""
    new, old = _superseded_c16_index(), _superseded_c15_index()
    assert new.records.keys() == old.records.keys()
    creatures = sorted(k for k, r in new.records.items() if r.kind.value == "creature")
    moved = [
        k for k in new.records if certify_template(old, k) != certify_template(new, k)
    ]
    assert sorted(moved) == creatures and len(creatures) == 336


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c14_successor_is_refused(operation: Operation) -> None:
    """A story still bound to C14 is refused every operation before any die."""
    index = _superseded_c14_index()
    # C15 to C18 typed no governing component; only C19's three differ.
    _refused_as_superseded(index, operation, frozenset())


def test_the_contest_is_refused_on_the_superseded_c14_successor_with_s1() -> None:
    index = index_for(_superseded_c14_inputs(), (s1_entry(),))
    # C23 moved the contest's fingerprint too (its reroll rules).
    assert governing_fingerprint(index, Operation.CONTEST) != (
        MANIFEST[Operation.CONTEST].fingerprint
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_only_the_thirteen_c15_records_are_stale_from_c14() -> None:
    """C15 typed one fact on one component of each of 13 records: a subject
    certificate made on C14 for one of them is stale on C15, and every other
    record, each creature template among them, keeps its digest."""
    new, old = _superseded_c15_index(), _superseded_c14_index()
    assert new.records.keys() == old.records.keys()
    moved = [
        k for k in new.records if certify_template(old, k) != certify_template(new, k)
    ]
    assert sorted(moved) == sorted(C15_RECORDS) and len(moved) == 13


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c13_successor_is_refused(operation: Operation) -> None:
    """A story still bound to C13 is refused every operation before any die."""
    index = _superseded_c13_index()
    # C14 to C18 typed no governing component; only C19's three differ.
    _refused_as_superseded(index, operation, frozenset())


def test_the_contest_is_refused_on_the_superseded_c13_successor_with_s1() -> None:
    index = index_for(_superseded_c13_inputs(), (s1_entry(),))
    # C23 moved the contest's fingerprint too (its reroll rules).
    assert governing_fingerprint(index, Operation.CONTEST) != (
        MANIFEST[Operation.CONTEST].fingerprint
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_only_the_one_c14_record_is_stale_from_c13() -> None:
    """C14 typed the Character Advancement rows on one component of one
    record: a subject certificate made on C13 for it is stale on C14, and
    every other record, each creature template among them, keeps its digest."""
    new, old = _superseded_c14_index(), _superseded_c13_index()
    assert new.records.keys() == old.records.keys()
    moved = [
        k for k in new.records if certify_template(old, k) != certify_template(new, k)
    ]
    assert moved == list(C14_RECORDS)


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c12_successor_is_refused(operation: Operation) -> None:
    """A story still bound to C12 is refused every operation before any die."""
    index = c12_index()
    assert index.binding.mechanical_projection_uuid == UUID(C12_PROJECTION)
    # C13 to C18 typed no governing component; only C19's three differ.
    _refused_as_superseded(index, operation, frozenset())


def test_the_contest_is_refused_on_the_superseded_c12_successor_with_s1() -> None:
    index = index_for(c12_inputs(), (s1_entry(),))
    # C23 moved the contest's fingerprint too (its reroll rules).
    assert governing_fingerprint(index, Operation.CONTEST) != (
        MANIFEST[Operation.CONTEST].fingerprint
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_only_the_seventeen_c13_records_are_stale_from_c12() -> None:
    """C13 typed Hit Point maximum facts on 18 components of 17 records: a
    subject certificate made on C12 for one of them is stale on C13, and
    every other record, each creature template among them, keeps its digest."""
    new, old = _superseded_c13_index(), c12_index()
    assert new.records.keys() == old.records.keys()
    moved = [
        k for k in new.records if certify_template(old, k) != certify_template(new, k)
    ]
    assert sorted(moved) == sorted(C13_RECORDS)
    assert not [k for k in moved if new.records[k].kind.value == "creature"]


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c8_successor_is_refused(operation: Operation) -> None:
    index = _superseded_c8_index()
    assert index.binding.mechanical_projection_uuid == UUID(C8_PROJECTION)
    # C9 and C10 typed no governing component.
    _refused_as_superseded(index, operation)


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c9_successor_is_refused(operation: Operation) -> None:
    index = _superseded_c9_index()
    assert index.binding.mechanical_projection_uuid == UUID(C9_PROJECTION)
    # C10 typed no governing component.
    _refused_as_superseded(index, operation)


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c11_successor_is_refused(operation: Operation) -> None:
    """A story still bound to C11 is refused every operation before any die:
    it is never adjudicated under later facts, nor rolled without them."""
    index = _superseded_c11_index()
    assert index.binding.mechanical_projection_uuid == UUID(C11_PROJECTION)
    # C12 to C18 typed no governing component; only C19's three differ.
    _refused_as_superseded(index, operation, frozenset())


def test_the_contest_is_refused_on_the_superseded_c11_successor_with_s1() -> None:
    index = index_for(_superseded_c11_inputs(), (s1_entry(),))
    # C23 moved the contest's fingerprint too (its reroll rules).
    assert governing_fingerprint(index, Operation.CONTEST) != (
        MANIFEST[Operation.CONTEST].fingerprint
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_only_the_three_c12_templates_are_stale_from_c11() -> None:
    """C12 typed the sunlight Disadvantage on three stat blocks' ``traits``:
    a template certificate made on C11 for one of them is stale on C15, and
    every other creature template keeps its digest (C13 to C15 moved none;
    C16 moved every creature's, tested above)."""
    new, old = _superseded_c15_index(), _superseded_c11_index()
    creatures = sorted(k for k, r in new.records.items() if r.kind.value == "creature")
    assert len(creatures) == 336
    moved = [
        k for k in creatures if certify_template(old, k) != certify_template(new, k)
    ]
    assert moved == sorted(C12_TEMPLATES)


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c10_successor_is_refused(operation: Operation) -> None:
    index = _superseded_c10_index()
    assert index.binding.mechanical_projection_uuid == UUID(C10_PROJECTION)
    _refused_as_superseded(index, operation)


def test_the_contest_is_refused_on_the_superseded_c10_successor_with_s1() -> None:
    """With the accepted S1 supplement applied, C10 has the contest's governing
    component at the pinned fingerprint and is still not the certified release."""
    index = index_for(_superseded_c10_inputs(), (s1_entry(),))
    # C23 moved the contest's fingerprint too (its reroll rules).
    assert governing_fingerprint(index, Operation.CONTEST) != (
        MANIFEST[Operation.CONTEST].fingerprint
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_the_contest_is_refused_on_the_superseded_c9_successor_with_s1() -> None:
    """With the accepted S1 supplement applied, C9 has the contest's governing
    component and is still not the certified release."""
    index = index_for(_superseded_c9_inputs(), (s1_entry(),))
    # C23 moved the contest's fingerprint too (its reroll rules).
    assert governing_fingerprint(index, Operation.CONTEST) != (
        MANIFEST[Operation.CONTEST].fingerprint
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_a_superseded_template_certificate_is_stale_on_the_selected_release() -> None:
    """A creature profile gained its Skills entry in C9, its Speeds in C10 and
    its Initiative entry in C11 and its printed XP in C16, so the template
    digest a C8, C9 or C10 certificate recorded differs; a record none touched
    keeps its digest."""
    new = real_index()
    untouched = "monsters.parts_of_a_stat_block"
    for old in (
        _superseded_c10_index(),
        _superseded_c9_index(),
        _superseded_c8_index(),
    ):
        assert certify_template(old, WOLF) != certify_template(new, WOLF)
        assert certify_template(old, untouched) == certify_template(new, untouched)


def test_an_unchanged_template_is_certified_across_bindings() -> None:
    # Another override set that touches nothing the attack reads.
    other = real_index().binding.model_copy(update={"override_set_uuid": uuid4()})
    wolf = _with_index(
        _creature(hp=40), dataclasses.replace(real_index(), binding=other)
    )
    wizard = _medium_wizard()
    record = _resolve(_bite(wolf, wizard), wizard, _subjects(wolf), _dice((18,), (3,)))
    templates = json.loads(record.modifiers_json)["templates"]
    assert list(templates) == [f"creature:{wolf.subject_id}"]
    # A weapon attack against it records the target's template too.
    record = _run(_attacker(CLUB), wolf, _proposal(wolf), _dice((15,), (3,)))
    assert json.loads(record.modifiers_json)["templates"]


# ---------------------------------------------------------------------------
# CRD Issue 15b: the contest operation and the S1 supplement (Group 17)
# ---------------------------------------------------------------------------

#: S1's accepted identities (``s1-on-c9.json`` and the accepted S1 report).
S1_OVERRIDE_SET = "ffcb9a48-901a-5fe7-9e80-9054b05a9097"
CONTEST_SCHEMA_ID_PREFIX = "802ea038"


def test_the_contest_certifies_only_with_the_s1_supplement() -> None:
    index = s1_index()
    assert str(index.binding.override_set_uuid) == S1_OVERRIDE_SET
    component = index.component("play.d20_tests", "contest")
    assert component is not None
    assert component_schema_id(component).startswith(CONTEST_SCHEMA_ID_PREFIX)
    certificate = certify(Operation.CONTEST, index)
    assert certificate.fingerprint == MANIFEST[Operation.CONTEST].fingerprint
    assert certificate.override_set_uuid == index.binding.override_set_uuid
    assert certificate.projection_uuid == UUID(C31_PROJECTION)
    # S1 changes no other operation's governing set.
    for operation in EXECUTABLE:
        assert certify(operation, index).fingerprint == MANIFEST[operation].fingerprint


def test_a_contest_without_the_supplement_is_missing_authority() -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, real_index())
    assert caught.value.kind is RefusalKind.MISSING_AUTHORITY


def test_a_contest_under_a_changed_supplement_is_incompatible() -> None:
    inputs = committed_inputs_for(str(CERTIFIED_RELEASE[0]), CERTIFIED_RELEASE[1])
    assert inputs is not None
    changed = index_for(
        inputs, (s1_entry(authored_prose="A tie goes to the initiator."),)
    )
    assert changed.component("play.d20_tests", "contest") is not None
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, changed)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
