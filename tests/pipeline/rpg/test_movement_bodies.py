"""Moving through bodies and creatures that are down (issue #211, Owner report).

SRD 5.2.1, play.combat › moving_around: a mover may pass through the space of
"a creature that has the Incapacitated condition", which is Difficult Terrain
unless it is an ally, and "can't willingly end a move in a space occupied by
another creature". A dead creature's body is no creature: the Owner's call is
that it never blocks or holds a space, and at worst makes Difficult Terrain.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.mapper import views
from afterworlds.mapper.models import MoveToken, Snapshot, Token
from afterworlds.mapper.updates import UpdateRefused, apply_all
from afterworlds.models.dnd5e_state import (
    ConditionInstance,
    CreatureState,
    DeathState,
    HitPoints,
    ZeroHitPointTreatment,
)
from afterworlds.models.enums import ConditionVisibility
from afterworlds.pipeline.rpg import movement
from afterworlds.pipeline.rpg.movement import MoveIntent, preview
from afterworlds.pipeline.rpg.spatial_turn import (
    Mover,
    SpatialTurnService,
    body_state,
)
from afterworlds.services.dnd5e_state.errors import SubjectNotFoundError
from afterworlds.services.dnd5e_state.store import StoredCreature
from afterworlds.services.dnd5e_state.turn import TurnCreature
from tests.pipeline.rpg.movement_support import rules
from tests.pipeline.rpg.test_movement import (
    HERO,
    _placed,
    _resolve,
    _staged,
    _truth,
)
from tests.services.dnd5e_state.builders import s1_index

#: B5 to E5 along row 5, through C5 and D5.
ALONG: tuple[tuple[int, int], ...] = ((1, 4), (2, 4), (3, 4), (4, 4))


def _foe(token_id: str, square: tuple[int, int], *, side: str = "hostile") -> Token:
    return Token(
        token_id=token_id,
        glyph=token_id[0].upper(),
        ref=f"c:{token_id}",
        side=side,  # type: ignore[arg-type]
        square=square,
    )


def _down(*ids: str) -> movement.MoverProfile:
    return replace(HERO, incapacitated=frozenset(ids))


def _dead(*ids: str) -> movement.MoverProfile:
    return replace(HERO, dead=frozenset(ids))


def _cost(truth: Snapshot, profile: movement.MoverProfile, route: Any) -> Any:
    return preview(views.player_snapshot(truth), profile, rules(), MoveIntent(route))


# -- an unconscious foe ------------------------------------------------------


def test_an_unconscious_foe_is_passed_as_difficult_terrain() -> None:
    truth = _placed(_truth(with_hidden=False), _foe("orc", (2, 4)))
    # Awake, the Medium orc blocks a Medium hero (no size gap of two).
    assert _cost(truth, HERO, ALONG).refused == movement.THROUGH_CREATURE
    p = _cost(truth, _down("orc"), ALONG)
    assert p.refused is None and p.cost_ft == 5 + 10 + 5
    out = _resolve(truth, MoveIntent(route=ALONG), profile=_down("orc"))
    assert out.status == "completed" and out.final_square == (4, 4)


def test_a_move_cannot_end_on_an_unconscious_creature() -> None:
    truth = _placed(_truth(with_hidden=False), _foe("orc", (2, 4)))
    p = _cost(truth, _down("orc"), ALONG[:2])
    assert (p.refused, p.refused_at) == (movement.OCCUPIED_END, "C5")


def test_an_unconscious_ally_is_passed_freely() -> None:
    truth = _placed(_truth(with_hidden=False), _foe("pal", (2, 4), side="party"))
    p = _cost(truth, _down("pal"), ALONG)
    assert p.refused is None and p.cost_ft == 15


# -- a dead creature's body --------------------------------------------------


def test_a_body_is_passed_as_difficult_terrain_and_can_be_stood_on() -> None:
    truth = _placed(_truth(with_hidden=False), _foe("orc", (2, 4)))
    p = _cost(truth, _dead("orc"), ALONG)
    assert p.refused is None and p.cost_ft == 5 + 10 + 5
    # Ending on it: the record saves the hero sharing the square.
    out = _resolve(truth, MoveIntent(route=ALONG[:2]), profile=_dead("orc"))
    assert out.status == "completed" and out.final_square == (2, 4)
    [move] = [u for u in out.updates if isinstance(u, MoveToken)]
    assert move.sharing == ("orc",)
    after = _staged(truth, out)
    orc = after.token("orc")
    assert orc is not None and orc.square == (2, 4)


def test_a_pile_of_bodies_is_one_square_of_difficult_terrain() -> None:
    # A body fell where another lay: the record holds both on C5.
    base = _truth(with_hidden=False)
    pile = (_foe("orc", (2, 4)), _foe("pal", (2, 4), side="party"))
    truth = base.model_copy(update={"tokens": (*base.tokens, *pile)})
    p = _cost(truth, _dead("orc", "pal"), ALONG[:2])
    assert p.refused is None and p.cost_ft == 10


def test_an_ally_s_body_is_difficult_terrain_too() -> None:
    truth = _placed(_truth(with_hidden=False), _foe("pal", (2, 4), side="party"))
    assert _cost(truth, HERO, ALONG).cost_ft == 15
    assert _cost(truth, _dead("pal"), ALONG).cost_ft == 20


def test_an_unseen_body_never_stops_the_move() -> None:
    hidden = _foe("orc", (2, 4)).model_copy(update={"hidden": True})
    truth = _placed(_truth(with_hidden=False), hidden)
    out = _resolve(truth, MoveIntent(route=ALONG), profile=_dead("orc"))
    assert out.status == "completed" and out.final_square == (4, 4)
    ends = _resolve(truth, MoveIntent(route=ALONG[:2]), profile=_dead("orc"))
    assert ends.status == "completed" and ends.final_square == (2, 4)
    # An unseen creature that is only down is passed, but not stood on.
    down = _resolve(truth, MoveIntent(route=ALONG), profile=_down("orc"))
    assert down.status == "completed" and down.final_square == (4, 4)
    short = _resolve(truth, MoveIntent(route=ALONG[:2]), profile=_down("orc"))
    assert short.status == "stopped" and short.final_square == (1, 4)


def test_the_record_shares_a_square_only_with_what_the_move_names() -> None:
    truth = _placed(_truth(with_hidden=False), _foe("orc", (2, 4)))
    hero = truth.token("hero")
    assert hero is not None and hero.square == (1, 4)
    step = MoveToken(base_revision=4, token_id="hero", route=ALONG[:2])
    with pytest.raises(UpdateRefused, match="occupied"):
        apply_all(truth, [step], current_revision=4, seed=1)
    shared = step.model_copy(update={"sharing": ("orc",)})
    after = apply_all(truth, [shared], current_revision=4, seed=1)
    moved = after.token("hero")
    assert moved is not None and moved.square == (2, 4)


# -- reading who is down or dead ---------------------------------------------


def _creature(
    *,
    hp: int = 20,
    dead: bool = False,
    treatment: str = "monster",
    conditions: tuple[str, ...] = (),
) -> TurnCreature:
    index = s1_index()
    stored = StoredCreature(
        creature_id=uuid4(),
        story_id=uuid4(),
        display_name="wolf",
        revision=1,
        binding=index.binding,
        state=CreatureState(
            template_record_key="animals.wolf",
            hit_points=HitPoints(current=hp, maximum=20, temporary=0),
            conditions=tuple(
                ConditionInstance(
                    instance_id=f"c{i}",
                    condition=c,  # type: ignore[arg-type]
                    visibility=ConditionVisibility.VISIBLE,
                )
                for i, c in enumerate(conditions)
            ),
            active_effects=(),
            death_state=DeathState(
                successes=0, failures=3 if dead else 0, stable=False, dead=dead
            ),
            zero_hit_point_treatment=ZeroHitPointTreatment(subject=treatment),  # type: ignore[arg-type]
        ),
    )
    return TurnCreature(stored, (), (), index)


def test_body_state_reads_death_zero_hit_points_and_conditions() -> None:
    assert body_state(_creature()) is None
    assert body_state(_creature(conditions=("prone",))) is None
    assert body_state(_creature(conditions=("unconscious",))) == "incapacitated"
    assert body_state(_creature(conditions=("incapacitated",))) == "incapacitated"
    assert body_state(_creature(conditions=("paralyzed",))) == "incapacitated"
    # A monster dies at 0 Hit Points; one treated as a character falls
    # unconscious and is dead only after its death saves fail.
    assert body_state(_creature(hp=0)) == "dead"
    assert body_state(_creature(hp=0, treatment="character")) == "incapacitated"
    assert body_state(_creature(hp=0, treatment="character", dead=True)) == "dead"


def test_the_turn_tells_the_mover_who_is_down_and_who_is_dead() -> None:
    subjects = {
        "orc": _creature(hp=0),
        "wolf": _creature(conditions=("unconscious",)),
        "imp": _creature(),
    }
    ids = {name: uuid4() for name in subjects}
    by_id = {ids[name]: s for name, s in subjects.items()}
    truth = _placed(
        _truth(with_hidden=False),
        *(
            Token(
                token_id=name,
                glyph=name[0].upper(),
                ref=f"creature:{ids[name]}",
                side="hostile",
                square=(2 + i, 6),
            )
            for i, name in enumerate(subjects)
        ),
        # A token no reader knows (a narrated monster) is left alone.
        Token(
            token_id="gob", glyph="G", ref="story:goblin", side="hostile", square=(6, 6)
        ),
        # Nor is a creature the store has no record of.
        Token(
            token_id="ghost",
            glyph="X",
            ref=f"creature:{uuid4()}",
            side="hostile",
            square=(7, 6),
        ),
    )

    def load(_story: UUID, ref: Any) -> Any:
        if ref.subject_id not in by_id:
            raise SubjectNotFoundError(f"creature {ref.subject_id}")
        return by_id[ref.subject_id]

    def resolve_mover(_story: UUID, _truth: Snapshot) -> Mover:
        return Mover(profile=HERO, rules=rules(), roller=("character", str(uuid4())))

    service = SpatialTurnService(
        None,  # type: ignore[arg-type]
        resolve_mover,
        subject_loader=load,
    )
    mover, spent, its_turn = service._priced(uuid4(), truth)
    assert mover is not None and spent is None and its_turn
    assert mover.profile.dead == frozenset({"orc"})
    assert mover.profile.incapacitated == frozenset({"wolf"})
    # With no reader wired, nobody is read as down.
    bare = SpatialTurnService(None, resolve_mover)  # type: ignore[arg-type]
    mover, _, _ = bare._priced(uuid4(), truth)
    assert mover is not None and not mover.profile.dead | mover.profile.incapacitated
