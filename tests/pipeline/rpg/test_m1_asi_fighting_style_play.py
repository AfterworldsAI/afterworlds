"""CRD Issue 15d (#231) M1 AC2: a Fighting Style feat taken through an
Ability Score Improvement, in play on the selected C26.

``classes.md``:288 ("or another feat of your choice for which you
qualify"); ``feats.md``:87 ("Prerequisite: Fighting Style Feature"), met
when the feat is taken. :func:`.fighting_style.held_through_feat_choices`
judges it (the sheet's judge); :func:`.grants.fighting_style` executes a
feat it holds, certifying the feat, the choice's source, the style feature
that met the prerequisite and the classes gaining them. Everything else
refuses by name in the reader (so before any die): a source granting no
feat, an order of levels that does not qualify, an order not recorded (or
stale) where it decides. A feat held twice applies once.
"""

from __future__ import annotations

from collections import Counter

import pytest
from pydantic import ValidationError

from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.models.dnd5e_state import (
    ClassLevel,
    Dnd5eCharacterState,
    FeatSelection,
    GrantSource,
)
from afterworlds.pipeline.rpg import defense, grants
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg import test_fighting_style_play as play
from tests.rpg_characters import srd_character

ARCHERY, DEFENSE = play.ARCHERY, play.DEFENSE
FTR, WIZ, EVOKER = "classes.fighter", "classes.wizard", "classes.wizard.evoker"
STYLE = play.STYLE
LONGBOW, ARROWS, CHAIN_MAIL = play.LONGBOW, play.ARROWS, play.CHAIN_MAIL


def _asi(cls: str) -> GrantSource:
    return GrantSource(
        record_key=f"{cls}.ability_score_improvement",
        component_key="ability_score_improvement",
    )


def _pick(feat: str, source: GrantSource) -> FeatSelection:
    return FeatSelection(feat_record_key=feat, source=source)


def _character(
    levels: dict[str, int],
    history: tuple[str, ...] | None,
    *feats: FeatSelection,
    items: tuple[object, ...] = (LONGBOW, ARROWS),
) -> TurnCharacter:
    """The play file's legal Fighter 1, raised to *levels* gained in the
    order *history* records (``None``: not recorded), holding *feats*. The
    copy skips the model's history check, so a stale history can be built."""
    base = play._fighter(items=items)  # type: ignore[arg-type]
    state = base.stored.state
    (fighter,) = [c for c in state.classes or () if c.class_record_key == FTR]
    classes = tuple(
        (
            fighter.model_copy(
                update={
                    "level": n,
                    "subclass_record_key": play.CHAMPION if n >= 3 else None,
                }
            )
            if k == FTR
            else ClassLevel(
                class_record_key=k,
                level=n,
                hit_die=DieSize.D6.value,
                subclass_record_key=EVOKER if n >= 3 else None,
            )
        )
        for k, n in levels.items()
    )
    state = state.model_copy(
        update={
            "classes": classes,
            "level_history": history,
            "hit_point_gains": None,
            "feats": feats,
        }
    )
    return srd_character(state, items=base.items, index=base.index)


def _style(character: TurnCharacter, feat: str) -> tuple[int, dict[str, str]] | None:
    return grants.fighting_style(play.c26_index(), character.stored.state, feat)


def _refusal(character: TurnCharacter, feat: str) -> AdjudicationRefusal:
    with pytest.raises(AdjudicationRefusal) as caught:
        _style(character, feat)
    assert feat in caught.value.detail
    return caught.value


F4 = {FTR: 4}
FIGHTER_4 = (FTR,) * 4
ASI_ROUTE = {
    f"source:{k}"
    for k in (ARCHERY, f"{FTR}.ability_score_improvement", STYLE.record_key, FTR)
}


def test_a_fighters_asi_archery_is_held_and_certifies_its_route() -> None:
    """Fighter 4, Defense from its Fighting Style, Archery through its level-4
    Ability Score Improvement: +2, resting on the feat, the choice's source,
    the style feature and the class. (A Fighter 3+ attack refuses on
    Champion's Improved Critical, not executable yet, so the whole attack is
    shown on the multiclass below.)"""
    archer = _character(F4, FIGHTER_4, _pick(DEFENSE, STYLE), _pick(ARCHERY, _asi(FTR)))
    value, authorities = _style(archer, ARCHERY) or (0, {})
    assert value == 2 and set(authorities) == ASI_ROUTE


W4F1 = {FTR: 1, WIZ: 4}
FIGHTER_FIRST = (FTR,) + (WIZ,) * 4
#: Archery through the Wizard's level-4 Ability Score Improvement.
WIZARD_ASI = (_pick(DEFENSE, STYLE), _pick(ARCHERY, _asi(WIZ)))
MULTICLASS_ROUTE = {
    f"source:{k}"
    for k in (ARCHERY, f"{WIZ}.ability_score_improvement", WIZ, STYLE.record_key, FTR)
}


def test_an_asi_archery_adds_to_the_attack_once_with_its_route() -> None:
    """Fighter 1 then Wizard 4: +2 on a bow shot, the hit it decides against
    the Wolf's AC, and every record the holding rests on in the attack's
    certified templates."""
    wolf = play._creature(hp=40)
    plain = _character(W4F1, FIGHTER_FIRST, WIZARD_ASI[0])
    archer = _character(W4F1, FIGHTER_FIRST, *WIZARD_ASI)
    base = play._run(plain, wolf, play._shot(plain, wolf), play._dice((9,), (4,)))
    shot = play._run(archer, wolf, play._shot(archer, wolf), play._dice((9,), (4,)))
    assert shot.total == base.total + 2
    provenance = play._provenance(shot)
    assert provenance["breakdown"]["archery"] == 2
    assert provenance["fighting_styles"] == [ARCHERY]
    assert set(provenance["templates"]) >= MULTICLASS_ROUTE
    # The +2 decides a hit against the Wolf's AC 12: plainly 11, styled 13.
    d20 = 11 - (base.total - 9)
    for who, outcome in ((plain, "failure"), (archer, "success")):
        record = play._run(who, wolf, play._shot(who, wolf), play._dice((d20,), (4,)))
        assert record.outcome == outcome


def test_a_fighters_asi_defense_raises_ac_once() -> None:
    plain = _character(F4, FIGHTER_4, _pick(ARCHERY, STYLE), items=(CHAIN_MAIL,))
    guarded = _character(
        F4,
        FIGHTER_4,
        _pick(ARCHERY, STYLE),
        _pick(DEFENSE, _asi(FTR)),
        items=(CHAIN_MAIL,),
    )
    before, after = defense.armor_class(plain), defense.armor_class(guarded)
    assert after.value == before.value + 1 and after.breakdown["defense"] == 1
    assert {
        f"source:{k}" for k in (f"{FTR}.ability_score_improvement", STYLE.record_key)
    } <= set(after.authorities)


@pytest.mark.parametrize("asi_first", [False, True])
def test_a_feat_held_twice_applies_once(asi_first: bool) -> None:
    """Archery from the Fighting Style and again through the Ability Score
    Improvement, in either order: one +2 (the sheet names the repeat)."""
    wolf = play._creature(hp=40)
    picks = [_pick(ARCHERY, STYLE), _pick(ARCHERY, _asi(WIZ))]
    if asi_first:
        picks.reverse()
    plain = _character(W4F1, FIGHTER_FIRST, _pick(DEFENSE, STYLE))
    twice = _character(W4F1, FIGHTER_FIRST, *picks)
    assert (_style(twice, ARCHERY) or (0, {}))[0] == 2
    base = play._run(plain, wolf, play._shot(plain, wolf), play._dice((9,), (4,)))
    shot = play._run(twice, wolf, play._shot(twice, wolf), play._dice((9,), (4,)))
    assert shot.total == base.total + 2
    assert play._provenance(shot)["breakdown"]["archery"] == 2


def test_the_order_of_levels_decides_a_multiclass_asi_style() -> None:
    """Held when Fighter 1 (its Fighting Style) came first, resting on that
    feature; refused by name when the Wizard levels came
    first."""
    value, authorities = _style(
        _character(W4F1, FIGHTER_FIRST, *WIZARD_ASI), ARCHERY
    ) or (
        0,
        {},
    )
    assert value == 2 and set(authorities) == MULTICLASS_ROUTE
    late = _character(W4F1, (WIZ,) * 4 + (FTR,), *WIZARD_ASI)
    # The reader refuses by name. (A whole attack by this build refuses
    # earlier: its proficiencies are the Fighter's level-1 grants, not the
    # multiclass ones, which this copy does not rebuild.)
    _refusal(late, ARCHERY)


def test_a_missing_or_stale_history_refuses_only_where_order_decides() -> None:
    """No order recorded, or one not matching the class levels (the model
    refuses it; a copy need not): the Wizard's ASI Archery refuses by name.
    The Fighter's own ASI, after its own Fighting Style in any order, plays."""
    wizard_asi = (_pick(DEFENSE, STYLE), _pick(ARCHERY, _asi(WIZ)))
    stale = (FTR,) + (WIZ,) * 3
    unheld = (FTR, "classes.paladin") + (WIZ,) * 3
    for history in (None, stale, unheld):
        character = _character(W4F1, history, *wizard_asi)
        _refusal(character, ARCHERY)
        if history is not None:
            assert Counter(history) != {FTR: 1, WIZ: 4}
            with pytest.raises(ValidationError):
                Dnd5eCharacterState.model_validate(character.stored.state.model_dump())
    own = _character(
        {FTR: 4, WIZ: 1}, None, _pick(DEFENSE, STYLE), _pick(ARCHERY, _asi(FTR))
    )
    assert (_style(own, ARCHERY) or (0, {}))[0] == 2


def test_no_style_feature_or_a_source_granting_no_feat_refuses() -> None:
    """A Wizard 4 with no Fighting Style feature; a Fighter citing Archery to
    its species trait or to a record that does not exist: refused by name,
    never +2."""
    _refusal(_character({WIZ: 4}, (WIZ,) * 4, _pick(ARCHERY, _asi(WIZ))), ARCHERY)
    base = _character(F4, FIGHTER_4, _pick(DEFENSE, STYLE))
    species = base.stored.state.species
    assert species is not None
    record = play.c26_index().record(species.record_key)
    assert record is not None
    for source in (
        GrantSource(
            record_key=species.record_key,
            component_key=record.components[0].semantic_key,
        ),
        GrantSource(record_key="feats.no_such_source", component_key="x"),
    ):
        other = _character(F4, FIGHTER_4, _pick(DEFENSE, STYLE), _pick(ARCHERY, source))
        refusal = _refusal(other, ARCHERY)
        assert refusal.kind in {
            RefusalKind.INVALID_SELECTION,
            RefusalKind.MISSING_AUTHORITY,
            RefusalKind.MISSING_STATE,
        }
