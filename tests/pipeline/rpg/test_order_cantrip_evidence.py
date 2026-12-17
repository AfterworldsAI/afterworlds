"""CRD Issue 15d (#231) AC1 — what proves the Thaumaturge or Magician role.

``classes.md`` Divine Order / Primal Order: *"You know one extra cantrip from
the Cleric [Druid] spell list"*, plus the Wisdom bonus to Intelligence
(Arcana or Religion / Nature) checks. The check path takes the bonus when the
record proves the role by that extra cantrip (``checks._role_recorded``).

Setup validation proves only that a ``spell_access`` entry names a spell
record and an existing source component, so a sheet citing the role with a
levelled spell, or as a prepared spell, passed it and earned the bonus. Each
entry citing the role is now validated before any die: known as a cantrip,
a spell whose typed descriptor is level 0, on the class's spell list (the
bound ``SPELL_LIST_MEMBER`` edges, carried by ``AuthorityIndex.spell_lists``
apart from catalogue membership), and only one ("one extra cantrip").
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.oracle import committed_inputs_for
from afterworlds.ingestion.mechanical.representation import (
    DieSize,
    SpellDescriptorFact,
)
from afterworlds.models.dnd5e_state import (
    Dnd5eCharacterState,
    GrantSource,
    HitPointGain,
    HitPoints,
    SpellAccess,
)
from afterworlds.models.enums import OverrideOperationEnum, OverrideOriginEnum
from afterworlds.pipeline.rpg import (
    armor_class_legality,
    checks,
    proficiency_legality,
    sheet_legality,
    trait_legality,
)
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.advancement import eligibility_failures
from afterworlds.pipeline.rpg.capability import RefusalKind, certify_template
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.validation import (
    character_readiness,
    validate_character,
)
from afterworlds.services.rules_authority.override_set import EffectiveOverrideEntry
from afterworlds.services.rules_authority.patches import (
    patch_from_payload,
    patch_payload,
)
from afterworlds.services.rules_authority.targets import (
    MechanicalTarget,
    MechanicalTargetKind,
)
from tests.pipeline.rpg.test_bounded_checks import _op, _refused, _with_component
from tests.pipeline.rpg.test_champion_c24 import _Deciding, _legal, c24_index
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import (
    PACKAGE,
    RELEASE,
    index_for,
    legal_character,
)

#: role -> (class, feature, the role's own skill, a cantrip on the class's
#: list, a levelled spell on it).
ROLES = {
    "thaumaturge": (
        "classes.cleric",
        "classes.cleric.divine_order",
        "religion",
        "spells.guidance",
        "spells.bless",
    ),
    "magician": (
        "classes.druid",
        "classes.druid.primal_order",
        "nature",
        "spells.guidance",
        "spells.cure_wounds",
    ),
}
ALTERNATIVE = {"thaumaturge": "protector", "magician": "warden"}


def _level(index: AuthorityIndex, spell: str) -> int:
    record = index.record(spell)
    assert record is not None, spell
    [level] = {
        f.fact.level
        for c in record.components
        for f in c.facts
        if isinstance(f.fact, SpellDescriptorFact)
    }
    return level


def _access(role: str, spell: str, mode: str = "cantrip_known") -> SpellAccess:
    _, feature, _, _, _ = ROLES[role]
    return SpellAccess(
        pool_id=f"{role}-cantrip",
        spell_record_key=spell,
        mode=mode,  # type: ignore[arg-type]
        source=GrantSource(record_key=feature, component_key=role),
    )


def _sheet(role: str, *access: SpellAccess, base: Any = None) -> Dnd5eCharacterState:
    """An ordinary level-1 sheet (legal proficiency cohort) with *access*
    added. Setup's identity and readiness checks accept every one of these:
    they judge shape, not the role's cantrip."""
    index = c24_index()
    state: Dnd5eCharacterState = (
        base
        if base is not None
        else legal_character(index, ROLES[role][0], 1, hit_die=DieSize.D8)
    )
    state = state.model_copy(
        update={"spell_access": (*(state.spell_access or ()), *access)}
    )
    assert validate_character(index, state) == ()
    assert character_readiness(index, state) == ()
    return state


def _check(role: str) -> Any:
    return _op(
        "difficulty_check",
        ability="intelligence",
        skill=ROLES[role][2],
        difficulty="easy",
    )


def test_the_spells_used_here_are_what_the_source_prints() -> None:
    """``spells.md``: Guidance, Level 0 (Cleric, Druid); Bless, Level 1;
    Cure Wounds, Level 1; Fire Bolt, Level 0 (Sorcerer, Wizard)."""
    index = c24_index()
    assert _level(index, "spells.guidance") == 0
    assert _level(index, "spells.bless") == 1
    assert _level(index, "spells.cure_wounds") == 1
    assert _level(index, "spells.fire_bolt") == 0


# ---------------------------------------------------------------------------
# Ordinary setup: a valid record proves the role
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("role", ["thaumaturge", "magician"])
def test_an_ordinary_setup_sheet_with_the_extra_cantrip_takes_the_bonus(
    role: str,
) -> None:
    """The GM proposes the sheet schema, ``spell_access`` included; the same
    sheet passes the setup checks ``rpg_setup._judge`` composes and its
    delivered check carries the bonus, resting on the cited spell."""
    index = c24_index()
    _, feature, _, cantrip, _ = ROLES[role]
    state = _sheet(role, _access(role, cantrip))
    # d8 + Constitution 13 (+1) at level 1, the fixed first-level maximum.
    state = state.model_copy(
        update={
            "hit_points": HitPoints(current=9, maximum=9, temporary=0),
            "hit_point_gains": (HitPointGain(method="level_1"),),
        }
    )
    assert validate_character(index, state) == ()
    assert character_readiness(index, state) == ()
    assert sheet_legality.hit_point_rules(index) is not None
    assert sheet_legality.hit_point_failures(index, state) == ()
    assert proficiency_legality.grant_failures(index, state) == ()
    assert armor_class_legality.failures(index, state) == ()
    assert trait_legality.failures(index, state) == ()
    assert sheet_legality.derived_failures(index, state) == ()
    assert eligibility_failures(index, state) == ()
    record = D20RulesSystemAdapter().resolve_roll(
        _check(role),
        srd_character(state, index=index),
        None,
        _Deciding(None, 10),
        False,
    )
    provenance = json.loads(record.modifiers_json)
    assert provenance["breakdown"][role] >= 1
    cls = ROLES[role][0]
    assert provenance["authorities"] == {
        f"feature:{feature}": certify_template(index, feature),
        f"spell:{cantrip}": certify_template(index, cantrip),
        f"spell_list:{cls}": certify_template(index, cls),
    }


# ---------------------------------------------------------------------------
# Invalid evidence: refused before any die, never assumed
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("role", ["thaumaturge", "magician"])
def test_a_levelled_spell_on_the_class_list_does_not_prove_the_role(
    role: str,
) -> None:
    levelled = ROLES[role][4]
    refusal = _refused(
        RefusalKind.INVALID_SELECTION,
        srd_character(_sheet(role, _access(role, levelled)), index=c24_index()),
        _check(role),
    )
    assert levelled in refusal.detail and "not a cantrip" in refusal.detail


@pytest.mark.parametrize("role", ["thaumaturge", "magician"])
@pytest.mark.parametrize("mode", ["prepared", "known", "granted"])
def test_an_entry_citing_the_role_not_as_a_cantrip_known_refuses(
    role: str, mode: str
) -> None:
    refusal = _refused(
        RefusalKind.INVALID_SELECTION,
        srd_character(
            _sheet(role, _access(role, ROLES[role][3], mode)), index=c24_index()
        ),
        _check(role),
    )
    assert mode in refusal.detail


@pytest.mark.parametrize("role", ["thaumaturge", "magician"])
def test_an_invalid_entry_refuses_even_beside_a_valid_one(role: str) -> None:
    _, _, _, cantrip, levelled = ROLES[role]
    _refused(
        RefusalKind.INVALID_SELECTION,
        srd_character(
            _sheet(role, _access(role, cantrip), _access(role, levelled)),
            index=c24_index(),
        ),
        _check(role),
    )


@pytest.mark.parametrize("role", ["thaumaturge", "magician"])
def test_an_invalid_cantrip_beside_the_proven_alternative_refuses(role: str) -> None:
    """Protector/Warden proven by its grants, plus a levelled spell citing the
    bonus role: the invalid entry refuses rather than being ignored."""
    base = _legal(ALTERNATIVE[role])
    _refused(
        RefusalKind.INVALID_SELECTION,
        srd_character(
            _sheet(role, _access(role, ROLES[role][4]), base=base), index=c24_index()
        ),
        _check(role),
    )


@pytest.mark.parametrize("role", ["thaumaturge", "magician"])
def test_a_spell_without_a_typed_level_cannot_prove_the_role(role: str) -> None:
    cantrip = ROLES[role][3]
    index = c24_index()
    record = index.record(cantrip)
    assert record is not None
    for c in record.components:
        if any(isinstance(f.fact, SpellDescriptorFact) for f in c.facts):
            index = _with_component(
                index,
                cantrip,
                c.semantic_key,
                facts=tuple(
                    f for f in c.facts if not isinstance(f.fact, SpellDescriptorFact)
                ),
            )
    _refused(
        RefusalKind.MISSING_AUTHORITY,
        srd_character(_sheet(role, _access(role, cantrip)), index=index),
        _check(role),
    )


@pytest.mark.parametrize("role", ["thaumaturge", "magician"])
def test_a_class_cantrip_not_citing_the_role_proves_nothing(role: str) -> None:
    """The class's own cantrips (``legal_character`` records one under the
    class) are not the role's extra cantrip: no role is assumed."""
    state = _sheet(role)
    assert state.spell_access  # the class's own cantrip only
    refusal = _refused(
        RefusalKind.MISSING_STATE,
        srd_character(state, index=c24_index()),
        _check(role),
    )
    assert "records neither" in refusal.detail


@pytest.mark.parametrize("role", ["thaumaturge", "magician"])
def test_an_unrelated_skill_ignores_the_role_evidence(role: str) -> None:
    """Over-refusal control: an invalid citing entry does not touch a check
    the bonus cannot change."""
    state = _sheet(role, _access(role, ROLES[role][4]))
    prepared = checks.prepare(
        _op(
            "difficulty_check",
            ability="intelligence",
            skill="investigation",
            difficulty="easy",
        ),
        srd_character(state, index=c24_index()),
    )
    assert role not in prepared.breakdown


@pytest.mark.parametrize("role", ["thaumaturge", "magician"])
def test_an_override_of_the_cited_cantrip_refuses_as_incompatible(role: str) -> None:
    """The role rests on the cantrip's accepted descriptor; an override of
    that spell is not that authority. An unrelated skill still rolls."""
    cantrip = ROLES[role][3]
    index = c24_index()
    changed = dataclasses.replace(index, overridden=index.overridden | {cantrip})
    character = srd_character(_sheet(role, _access(role, cantrip)), index=changed)
    _refused(RefusalKind.INCOMPATIBLE_CERTIFICATION, character, _check(role))
    prepared = checks.prepare(
        _op(
            "difficulty_check",
            ability="intelligence",
            skill="investigation",
            difficulty="easy",
        ),
        character,
    )
    assert role not in prepared.breakdown


# ---------------------------------------------------------------------------
# Class spell-list membership and the "one extra cantrip" count
# ---------------------------------------------------------------------------


def _cantrips(index: AuthorityIndex, cls: str) -> list[str]:
    """The level-0 spells on *cls*'s bound list, read from the index."""
    return sorted(s for s in index.spell_lists[cls] if _level(index, s) == 0)


def _investigation_rolls(character: Any) -> None:
    prepared = checks.prepare(
        _op(
            "difficulty_check",
            ability="intelligence",
            skill="investigation",
            difficulty="easy",
        ),
        character,
    )
    assert "thaumaturge" not in prepared.breakdown


def test_spell_lists_are_the_bound_edges_not_catalogue_membership() -> None:
    """``spells.md``: Guidance is *(Cleric, Druid)*, Fire Bolt *(Sorcerer,
    Wizard)*. The lists are read from the projection's edges and kept apart
    from catalogue reach."""
    index = c24_index()
    # The feature's owning class is the one whose progression grants it.
    assert any(
        e.entitlement_key == "classes.cleric.divine_order"
        for e in index.progression("classes.cleric")
    )
    assert "spells.guidance" in index.spell_lists["classes.cleric"]
    assert "spells.guidance" in index.spell_lists["classes.druid"]
    assert "spells.fire_bolt" not in index.spell_lists["classes.cleric"]
    assert "spells.fire_bolt" not in index.spell_lists["classes.druid"]
    assert "spells.fire_bolt" in index.spell_lists["classes.wizard"]
    assert not index.is_member("classes.cleric", "spells.guidance")
    assert not any(
        index.is_member(cls, s)
        for cls, spells in index.spell_lists.items()
        for s in spells
    )


@pytest.mark.parametrize("role", ["thaumaturge", "magician"])
def test_an_off_list_cantrip_does_not_prove_the_role(role: str) -> None:
    """Fire Bolt for either role; for Magician also a cantrip the Cleric list
    has and the Druid list lacks (found from the index, not named)."""
    index = c24_index()
    off = ["spells.fire_bolt"]
    if role == "magician":
        off += [
            s
            for s in _cantrips(index, "classes.cleric")
            if s not in index.spell_lists["classes.druid"]
        ][:1]
        assert len(off) == 2
    for spell in off:
        refusal = _refused(
            RefusalKind.INVALID_SELECTION,
            srd_character(_sheet(role, _access(role, spell)), index=index),
            _check(role),
        )
        assert spell in refusal.detail and "spell list" in refusal.detail


@pytest.mark.parametrize("role", ["thaumaturge", "magician"])
def test_two_cantrips_citing_the_role_refuse(role: str) -> None:
    """*"one extra cantrip"*: two valid list cantrips, or the same one twice."""
    index = c24_index()
    first, second = _cantrips(index, ROLES[role][0])[:2]
    for pair in ((first, second), (first, first)):
        refusal = _refused(
            RefusalKind.INVALID_SELECTION,
            srd_character(_sheet(role, *(_access(role, s) for s in pair)), index=index),
            _check(role),
        )
        assert "one extra cantrip" in refusal.detail


@pytest.mark.parametrize("role", ["thaumaturge", "magician"])
def test_a_binding_without_the_class_list_refuses_as_missing_authority(
    role: str,
) -> None:
    """Absent authority is not an off-list cantrip: it fails visibly before
    any die. A check the bonus cannot change still rolls."""
    index = c24_index()
    cls = ROLES[role][0]
    bare = dataclasses.replace(
        index, spell_lists={k: v for k, v in index.spell_lists.items() if k != cls}
    )
    character = srd_character(_sheet(role, _access(role, ROLES[role][3])), index=bare)
    refusal = _refused(RefusalKind.MISSING_AUTHORITY, character, _check(role))
    assert "spell list" in refusal.detail
    _investigation_rolls(character)


def test_removing_the_cantrip_from_the_list_refuses() -> None:
    """Controlled negative: the same sheet, with Guidance's membership edge
    removed from the bound Cleric list only, no longer proves the role."""
    index = c24_index()
    lists = dict(index.spell_lists)
    lists["classes.cleric"] = lists["classes.cleric"] - {"spells.guidance"}
    removed = dataclasses.replace(index, spell_lists=lists)
    state = _sheet("thaumaturge", _access("thaumaturge", "spells.guidance"))
    _refused(
        RefusalKind.INVALID_SELECTION,
        srd_character(state, index=removed),
        _check("thaumaturge"),
    )
    assert (
        "thaumaturge"
        in checks.prepare(
            _check("thaumaturge"), srd_character(state, index=index)
        ).breakdown
    )


def test_a_disabled_spell_leaves_the_list_through_the_override_path() -> None:
    """A real DISABLE of the cited cantrip, applied by the production
    override path: the edge leaves the effective list and the role refuses
    before any die (the record is gone, so missing authority)."""
    target = MechanicalTarget(
        kind=MechanicalTargetKind.RECORD, record_key="spells.guidance"
    )
    entry = EffectiveOverrideEntry(
        override_id="house-no-guidance",
        origin=OverrideOriginEnum.HOUSE_RULE,
        target=target,
        operation=OverrideOperationEnum.DISABLE,
        precedence=0,
        apply_order=0,
        is_enabled=True,
        payload=patch_payload(
            patch_from_payload(
                {"patch": "disable"},
                operation=OverrideOperationEnum.DISABLE,
                target=target,
            )
        ),
    )
    inputs = committed_inputs_for(PACKAGE, RELEASE)
    assert inputs is not None
    disabled = index_for(inputs, (entry,))
    assert "spells.guidance" not in disabled.spell_lists["classes.cleric"]
    assert "spells.guidance" not in disabled.spell_lists["classes.druid"]
    state = _sheet("thaumaturge", _access("thaumaturge", "spells.guidance"))
    _refused(
        RefusalKind.MISSING_AUTHORITY,
        srd_character(state, index=disabled),
        _check("thaumaturge"),
    )


@pytest.mark.parametrize("role", ["thaumaturge", "magician"])
def test_an_override_of_the_class_refuses_as_incompatible(role: str) -> None:
    """The list is the class's table; an override touching that class is not
    the accepted authority. An unrelated skill still rolls."""
    index = c24_index()
    cls = ROLES[role][0]
    changed = dataclasses.replace(index, overridden=index.overridden | {cls})
    character = srd_character(
        _sheet(role, _access(role, ROLES[role][3])), index=changed
    )
    _refused(RefusalKind.INCOMPATIBLE_CERTIFICATION, character, _check(role))
    _investigation_rolls(character)


# ---------------------------------------------------------------------------
# Controlled negative
# ---------------------------------------------------------------------------


def test_bypassing_the_validation_shows_the_exploit_it_prevents(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With the old membership-only test restored, a levelled spell citing
    Thaumaturge earns the bonus: the silently wrong result guarded here."""

    def old(
        state: Dnd5eCharacterState,
        index: AuthorityIndex,
        feature: str,
        role: str,
        relied: dict[str, str],
    ) -> bool:
        return any(
            (a.source.record_key, a.source.component_key) == (feature, role)
            and a.mode == "cantrip_known"
            for a in state.spell_access or ()
        )

    monkeypatch.setattr(checks, "_role_recorded", old)
    state = _sheet("thaumaturge", _access("thaumaturge", "spells.bless"))
    prepared = checks.prepare(
        _check("thaumaturge"), srd_character(state, index=c24_index())
    )
    assert "thaumaturge" in prepared.breakdown
