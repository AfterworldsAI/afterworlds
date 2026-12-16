"""CRD Issue 15d (#231) priority finding — Thaumaturge and Magician.

``classes.md`` Divine Order (Thaumaturge) and Primal Order (Magician) add the
Wisdom modifier (minimum +1) to Intelligence (Arcana or Religion / Nature)
checks. C10 keeps that bonus in prose, and the check path rolled those checks
without it. Until it is typed and executed, a check it can apply to is
refused before any die unless validated grants prove the alternative role
(Protector, Warden) under the order's accepted authority; every check it
cannot apply to rolls as before.

C24 types the bonus (executed: ``test_champion_c24``). The untyped refusals
here are the historical C23 behaviour, read with both bonus roles as
superseded C23 recorded them (``_c23``); the alternative-role cases hold on
either release.
"""

from __future__ import annotations

import json
from functools import cache

import pytest

from afterworlds.ingestion.mechanical.oracle import committed_inputs_for
from afterworlds.ingestion.mechanical.representation import WeaponCategory
from afterworlds.models.dnd5e_state import (
    ArmorTrainingGrant,
    Dnd5eCharacterState,
    GrantSource,
    WeaponProficiencyGrant,
)
from afterworlds.models.dnd5e_vocabulary import ArmorCategory
from afterworlds.models.enums import OverrideOperationEnum, OverrideOriginEnum
from afterworlds.pipeline.rpg import checks
from afterworlds.pipeline.rpg.capability import (
    MANIFEST,
    Operation,
    RefusalKind,
    certify,
    certify_template,
)
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter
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
from tests.pipeline.rpg.test_bounded_checks import (
    _op,
    _refused,
    _resolve,
    _with_component,
)
from tests.pipeline.rpg.test_falls_c24 import as_c23
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import (
    PACKAGE,
    RELEASE,
    complete_character,
    index_for,
    real_index,
)

CLERIC = ("classes.cleric", "classes.cleric.divine_order", "protector", "religion")
DRUID = ("classes.druid", "classes.druid.primal_order", "warden", "nature")
WHO = {"protector": CLERIC, "warden": DRUID}
#: The armor training each alternative role's typed grant gives (C10), and
#: one it does not.
TRAINING = {"protector": ArmorCategory.HEAVY, "warden": ArmorCategory.MEDIUM}
UNGRANTED = {"protector": ArmorCategory.MEDIUM, "warden": ArmorCategory.HEAVY}


@cache
def _c23() -> AuthorityIndex:
    """The selected release with Thaumaturge and Magician untyped, as
    superseded C23 recorded them."""
    return as_c23(
        ("classes.cleric.divine_order", "thaumaturge"),
        ("classes.druid.primal_order", "magician"),
    )


def _check(skill: str) -> object:
    return _op(
        "difficulty_check", ability="intelligence", skill=skill, difficulty="easy"
    )


def _armor(feature: str, role: str, category: ArmorCategory) -> ArmorTrainingGrant:
    source = GrantSource(record_key=feature, component_key=role)
    return ArmorTrainingGrant(category=category, source=source)


def _weapons(feature: str, role: str, **target: object) -> WeaponProficiencyGrant:
    source = GrantSource(record_key=feature, component_key=role)
    return WeaponProficiencyGrant(source=source, **target)  # type: ignore[arg-type]


def _state(cls: str, *added: object) -> Dnd5eCharacterState:
    """A level-1 *cls* with *added* weapon or armor grants, which ordinary
    validation and readiness accept (they judge shape, not legality)."""
    index = real_index()
    state: Dnd5eCharacterState = complete_character(index, cls, 1)
    armor = tuple(g for g in added if isinstance(g, ArmorTrainingGrant))
    weapons = tuple(g for g in added if isinstance(g, WeaponProficiencyGrant))
    state = state.model_copy(
        update={
            "armor_training": (*(state.armor_training or ()), *armor),
            "weapon_proficiencies": (*(state.weapon_proficiencies or ()), *weapons),
        }
    )
    assert validate_character(index, state) == ()
    assert character_readiness(index, state) == ()
    return state


def _legal(role: str) -> Dnd5eCharacterState:
    """The role exactly as its typed grant gives it: armor and martial weapons."""
    cls, feature, _, _ = WHO[role]
    return _state(
        cls,
        _armor(feature, role, TRAINING[role]),
        _weapons(feature, role, category=WeaponCategory.MARTIAL),
    )


def _prose_replaced(feature: str, component: str) -> AuthorityIndex:
    """The release under a real PROSE REPLACE override of *component*, applied
    through the production override path. No typed fact changes."""
    target = MechanicalTarget(
        kind=MechanicalTargetKind.PROSE, record_key=feature, component_key=component
    )
    operation = OverrideOperationEnum.REPLACE
    patch = patch_from_payload(
        {"patch": "replace_prose", "text": "House rule: the role works otherwise."},
        operation=operation,
        target=target,
    )
    entry = EffectiveOverrideEntry(
        override_id=f"house-{component}",
        origin=OverrideOriginEnum.HOUSE_RULE,
        target=target,
        operation=operation,
        precedence=0,
        apply_order=0,
        is_enabled=True,
        payload=patch_payload(patch),
    )
    inputs = committed_inputs_for(PACKAGE, RELEASE)
    assert inputs is not None
    return index_for(inputs, (entry,))


# ---------------------------------------------------------------------------
# No alternative role recorded: refused before any die
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("who", [CLERIC, DRUID], ids=["thaumaturge", "magician"])
@pytest.mark.parametrize("skill", ["arcana", "own"])
def test_a_check_the_bonus_can_change_is_refused_before_any_die(
    who: tuple[str, str, str, str], skill: str
) -> None:
    cls, feature, _alternative, own = who
    refusal = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        srd_character(_state(cls), index=_c23()),
        _check(own if skill == "own" else skill),  # type: ignore[arg-type]
    )
    assert feature in refusal.detail


@pytest.mark.parametrize("who", [CLERIC, DRUID], ids=["cleric", "druid"])
def test_an_unrelated_intelligence_skill_still_rolls(
    who: tuple[str, str, str, str],
) -> None:
    record, dice = _resolve(
        srd_character(_state(who[0])),
        10,
        proposal=_check("investigation"),  # type: ignore[arg-type]
    )
    dice.roll.assert_called_once_with("1d20")
    assert record.outcome in ("success", "failure")
    assert "authorities" not in json.loads(record.modifiers_json)


def test_a_character_without_the_feature_rolls_religion() -> None:
    """The level-3 Wizard holds neither order."""
    record, dice = _resolve(srd_character(), 10, proposal=_check("religion"))
    dice.roll.assert_called_once_with("1d20")


# ---------------------------------------------------------------------------
# A legal alternative role rolls, certified against the order's authority
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("role", ["protector", "warden"])
def test_a_legal_alternative_role_excludes_the_bonus(role: str) -> None:
    _, feature, _, own = WHO[role]
    record, dice = _resolve(
        srd_character(_legal(role)), 10, proposal=_check(own)  # type: ignore[arg-type]
    )
    dice.roll.assert_called_once_with("1d20")
    provenance = json.loads(record.modifiers_json)
    assert set(provenance["breakdown"]) <= {
        "intelligence_modifier",
        "proficiency_bonus",
    }
    # The roll rests on the order's accepted options: their digest is recorded.
    assert provenance["authorities"] == {
        f"feature:{feature}": certify_template(real_index(), feature)
    }


@pytest.mark.parametrize("role", ["protector", "warden"])
def test_one_legal_grant_alone_proves_the_role(role: str) -> None:
    cls, feature, _, own = WHO[role]
    for grant in (
        _armor(feature, role, TRAINING[role]),
        _weapons(feature, role, category=WeaponCategory.MARTIAL),
        _weapons(feature, role, weapon_record_key="equipment.weapons.longsword"),
    ):
        _, dice = _resolve(
            srd_character(_state(cls, grant)),
            10,
            proposal=_check(own),  # type: ignore[arg-type]
        )
        dice.roll.assert_called_once_with("1d20")


# ---------------------------------------------------------------------------
# Invalid or missing evidence: refused before any die
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("role", ["protector", "warden"])
@pytest.mark.parametrize("alongside_legal", [False, True], ids=["alone", "with-legal"])
def test_training_the_role_does_not_grant_is_refused(
    role: str, alongside_legal: bool
) -> None:
    """Codex reproduction: a Medium "Protector" grant passes validation and
    readiness, yet Protector grants Heavy training only. It proves nothing,
    and refuses even beside a legal grant: every citing grant is validated."""
    cls, feature, _, own = WHO[role]
    grants: list[object] = [_armor(feature, role, UNGRANTED[role])]
    if alongside_legal:
        grants.insert(0, _armor(feature, role, TRAINING[role]))
    refusal = _refused(
        RefusalKind.INVALID_SELECTION,
        srd_character(_state(cls, *grants)),
        _check(own),  # type: ignore[arg-type]
    )
    assert f"{feature}/{role}" in refusal.detail


@pytest.mark.parametrize("role", ["protector", "warden"])
@pytest.mark.parametrize(
    "target",
    [
        {"category": WeaponCategory.SIMPLE},
        {"weapon_record_key": "equipment.weapons.club"},
    ],
    ids=["simple-category", "simple-weapon"],
)
def test_a_weapon_the_role_does_not_grant_is_refused(
    role: str, target: dict[str, object]
) -> None:
    cls, feature, _, own = WHO[role]
    _refused(
        RefusalKind.INVALID_SELECTION,
        srd_character(_state(cls, _weapons(feature, role, **target))),
        _check(own),  # type: ignore[arg-type]
    )


def test_a_grant_citing_the_bonus_role_itself_proves_nothing() -> None:
    """Thaumaturge grants no training; a grant citing it cannot stand in for
    Protector, and its own source states no typed grant."""
    cls, feature, _, own = CLERIC
    grant = _armor(feature, "thaumaturge", ArmorCategory.HEAVY)
    _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        srd_character(_state(cls, grant), index=_c23()),
        _check(own),  # type: ignore[arg-type]
    )


def test_a_role_with_no_typed_grant_is_missing_authority() -> None:
    cls, feature, role, own = CLERIC
    index = _with_component(real_index(), feature, role, facts=())
    refusal = _refused(
        RefusalKind.MISSING_AUTHORITY,
        srd_character(_legal(role), index=index),
        _check(own),  # type: ignore[arg-type]
    )
    assert f"{feature}/{role}" in refusal.detail


# ---------------------------------------------------------------------------
# Changed authority: an override of the order refuses before any die
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("role", ["protector", "warden"])
@pytest.mark.parametrize("component", ["alternative", "bonus"])
def test_a_prose_replace_on_the_order_refuses_as_incompatible_certification(
    role: str, component: str
) -> None:
    """Codex reproduction: a real PROSE REPLACE keeps the legal grant's typed
    fact, so it still validates, and leaves the operation's fingerprint
    unchanged; but the role's behaviour is no longer the accepted one."""
    _, feature, _, own = WHO[role]
    bonus = {"protector": "thaumaturge", "warden": "magician"}[role]
    changed = _prose_replaced(feature, role if component == "alternative" else bonus)
    assert feature in changed.overridden
    operation = Operation.DIFFICULTY_CHECK
    assert certify(operation, changed).fingerprint == MANIFEST[operation].fingerprint
    refusal = _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION,
        srd_character(_legal(role), index=changed),
        _check(own),  # type: ignore[arg-type]
    )
    assert feature in refusal.detail


def test_an_override_of_the_order_leaves_unrelated_checks_rolling() -> None:
    cls, feature, role, _ = CLERIC
    changed = _prose_replaced(feature, role)
    character: TurnCharacter = srd_character(_legal(role), index=changed)
    _, dice = _resolve(character, 10, proposal=_check("investigation"))  # type: ignore[arg-type]
    dice.roll.assert_called_once_with("1d20")


# ---------------------------------------------------------------------------
# Negative control
# ---------------------------------------------------------------------------


def test_bypassing_the_guard_shows_the_omission_it_prevents(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With the contributor removed from the guard, a Thaumaturge's Religion
    check rolls and its total carries no Wisdom bonus, which is the silently
    wrong result this guard stops."""
    monkeypatch.setattr(checks, "ORDER_CHECK_BONUSES", ())
    record, _ = _resolve(
        srd_character(_state("classes.cleric")),
        10,
        proposal=_check("religion"),  # type: ignore[arg-type]
    )
    breakdown = json.loads(record.modifiers_json)["breakdown"]
    assert not any("wisdom" in k for k in breakdown)
