"""CRD Issue 15d (#231) M1 AC2, PR #260 P2: one grant, however it is cited.

A legacy citation of a feature record alone (no component) reads as its
one component typing a feat grant or choice, so it and the explicit
``ability_score_improvement`` citation are the same grant. They were counted
and timed apart, so a Fighter 4 could take Archery and Defense through one
Ability Score Improvement, one per form. Now the count, and the judgment of
when each feat was taken, use the resolved grant
(:func:`.grants.feat_grant_identity`), in the sheet judge and in play's
count alike; each entry keeps its own citation, and so stays removable.
"""

from __future__ import annotations

import pytest

from afterworlds.models.dnd5e_state import Dnd5eCharacterState, GrantSource
from afterworlds.pipeline.rpg import fighting_style as fs
from afterworlds.pipeline.rpg import grants
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from afterworlds.services.dnd5e_state.errors import FailureCode
from tests.pipeline.rpg import test_m1_asi_fighting_style_play as play
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.test_fighting_style import (
    ARCHERY,
    DEFENSE,
    F_STYLE,
    _feat,
)
from tests.services.dnd5e_state.test_m1_sheet_legality_repairs import (
    FTR,
    WIZ,
    _asi,
    _four,
    _multi,
)

GWF = grants.GREAT_WEAPON_FIGHTING
ASI_FEAT = "feats.ability_score_improvement"


def _bare(cls: str) -> GrantSource:
    """The legacy citation of the class's Ability Score Improvement record."""
    return GrantSource(record_key=f"{cls}.ability_score_improvement")


def _faults(state: Dnd5eCharacterState) -> list[tuple[FailureCode, str]]:
    return [(f.code, f.path) for f in fs.failures(selected_index(), state)]


def test_the_bare_citation_is_the_explicit_grant() -> None:
    index = selected_index()
    assert grants.feat_grant_identity(index, _bare(FTR)) == (
        grants.feat_grant_identity(index, _asi(FTR))
    )
    # Distinct grants stay distinct; one that resolves to nothing keeps its
    # own citation.
    assert grants.feat_grant_identity(index, _asi(WIZ)) != (
        grants.feat_grant_identity(index, _asi(FTR))
    )
    absent = GrantSource(record_key="feats.no_such_source")
    assert grants.feat_grant_component(index, absent) is None
    assert grants.feat_grant_identity(index, absent) == ("feats.no_such_source", None)


@pytest.mark.parametrize("source", [_asi(FTR), _bare(FTR)], ids=["explicit", "bare"])
def test_either_legal_form_is_held_on_the_sheet_and_in_play(
    source: GrantSource,
) -> None:
    state = _four(FTR, _feat(GWF, F_STYLE), _feat(ARCHERY, source))
    assert _faults(state) == []
    assert fs.held_through_feat_choices(selected_index(), state) == {ARCHERY}
    character = play._character(
        play.F4,
        play.FIGHTER_4,
        play._pick(GWF, play.STYLE),
        play._pick(ARCHERY, source),
    )
    assert (play._style(character, ARCHERY) or (0, {}))[0] == 2


@pytest.mark.parametrize("bare_first", [False, True])
def test_two_style_feats_through_one_asi_in_two_forms_are_too_many(
    bare_first: bool,
) -> None:
    """Fighter 4, one Ability Score Improvement: Archery cited one way and
    Defense the other is two feats for one gain. Each is named over the
    bound under its own citation and removable; removing either leaves the
    other legal. Play holds neither."""
    index = selected_index()
    picks = [_feat(ARCHERY, _asi(FTR)), _feat(DEFENSE, _bare(FTR))]
    if bare_first:
        picks.reverse()
    state = _four(FTR, _feat(GWF, F_STYLE), *picks)
    assert sorted(_faults(state)) == sorted(
        [
            (
                FailureCode.BOUND_EXCEEDED,
                f"feats[{FTR}.ability_score_improvement/"
                f"ability_score_improvement].{ARCHERY}",
            ),
            (
                FailureCode.BOUND_EXCEEDED,
                f"feats[{FTR}.ability_score_improvement/" f"None].{DEFENSE}",
            ),
        ]
    )
    assert fs.held_through_feat_choices(index, state) == frozenset()
    keys = {
        f.key for f in fs.findings(index, state) if f.key.endswith((ARCHERY, DEFENSE))
    }
    assert keys == {
        f"fighting_style:{FTR}.ability_score_improvement:ability_score_improvement:"
        f"drop:{ARCHERY}",
        f"fighting_style:{FTR}.ability_score_improvement:-:drop:{DEFENSE}",
    }
    for key in keys:
        kept = DEFENSE if key.endswith(ARCHERY) else ARCHERY
        after, _ = fs.edited(index, state, (), (key,))
        assert _faults(after) == []
        assert fs.held_through_feat_choices(index, after) == {kept}

    character = play._character(
        play.F4,
        play.FIGHTER_4,
        play._pick(GWF, play.STYLE),
        *(play._pick(p.feat_record_key, p.source) for p in picks),
    )
    for feat in (ARCHERY, DEFENSE):
        play._refusal(character, feat)


def test_a_non_style_feat_and_a_bare_style_feat_share_one_gain() -> None:
    """The Ability Score Improvement feat cited explicitly and Archery cited
    bare: two feats for one gain. The sheet names Archery over the bound;
    play's generic count refuses the other feat too (it counted the explicit
    citation alone)."""
    state = _four(
        FTR, _feat(GWF, F_STYLE), _feat(ASI_FEAT, _asi(FTR)), _feat(ARCHERY, _bare(FTR))
    )
    assert (
        FailureCode.BOUND_EXCEEDED,
        f"feats[{FTR}.ability_score_improvement/None].{ARCHERY}",
    ) in _faults(state)
    with pytest.raises(AdjudicationRefusal) as caught:
        grants._feat_entitled(selected_index(), state, grants._classes(state), ASI_FEAT)
    assert "entitles 1 feat selection(s); the character records 2" in (
        caught.value.detail
    )
    alone = _four(FTR, _feat(GWF, F_STYLE), _feat(ASI_FEAT, _asi(FTR)))
    assert grants._feat_entitled(
        selected_index(), alone, grants._classes(alone), ASI_FEAT
    )


#: Wizard 4, Fighter 1, Wizard 5-8: two Wizard gains, one after the style.
LATE_ONE = (WIZ,) * 4 + (FTR,) + (WIZ,) * 4


@pytest.mark.parametrize(
    ("history", "held"),
    [
        (LATE_ONE, frozenset()),
        ((FTR,) + (WIZ,) * 8, frozenset({ARCHERY, DEFENSE})),
        ((WIZ,) * 8 + (FTR,), frozenset()),
    ],
    ids=["one-gain-after-the-style", "both-after", "none-after"],
)
def test_two_gains_are_timed_as_one_grant_across_forms(
    history: tuple[str, ...], held: frozenset[str]
) -> None:
    """Two style feats through the Wizard's Ability Score Improvement, one
    cited each way. Judged apart, each looked like one feat after the style
    feature; as one grant, both need a gain after it."""
    index = selected_index()
    style = _feat(GWF, F_STYLE)
    levels = {WIZ: 8, FTR: 1}
    state = _multi(
        history,
        style,
        _feat(ARCHERY, _asi(WIZ)),
        _feat(DEFENSE, _bare(WIZ)),
        levels=levels,
    )
    assert fs.held_through_feat_choices(index, state) == held
    faults = _faults(state)
    if held:
        assert faults == []
    else:
        for feat in (ARCHERY, DEFENSE):
            assert [c for c, p in faults if p.endswith(feat)] == [
                FailureCode.INCONSISTENT
            ]
    # One of them alone, either form, fits the one later gain.
    for source in (_asi(WIZ), _bare(WIZ)):
        one = _multi(LATE_ONE, style, _feat(ARCHERY, source), levels=levels)
        assert _faults(one) == []
        assert fs.held_through_feat_choices(index, one) == {ARCHERY}
