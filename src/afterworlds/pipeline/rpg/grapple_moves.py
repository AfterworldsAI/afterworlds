"""Forced movement on the map (#231 M2 P1-04): a Shove's push, and the
shared stager other forced moves call (Open Hand's Push, the martial lane).

A forced move goes straight away from its source, 5 feet a step: each step's
square is the mover's own plus the sign of the difference between the two
tokens' squares. It spends none of the mover's movement and provokes no
Opportunity Attack (playing-the-game.md:1096: "you don't provoke an
Opportunity Attack ... when you are moved without using your movement,
action, Bonus Action, or Reaction"). It is a typed ``MoveToken`` on the
existing record, staged as a :class:`.creature_moves.CreatureMovePlan` in
the Turn's order; the mapper is not changed.

Planned before any die, kept only when its operation's record moved the
mover (``"result": "pushed"``). Every refusal comes before any die: no
token, a square off the map, solid or walled, a hidden pit on the way (a
fall is not rolled here), a larger footprint, or an end square another
creature holds, or ground that isn't level (a push gives no heights, so it
is never put on a roof or a raised level). A Turn whose push can't be kept
atomically is refused: a ``creature_move`` after it, or a pause at or before
it; without a map the push stays recorded feet.

A Retaliation way's push is the one push after a pause (#231 M2): it is
judged as the Turn pauses (:func:`offer_gates`) and never blocks the Turn,
since only a chosen way is ever made; choosing one that couldn't be made is
refused before its die. A chosen push that landed is planned again on
delivery against the map's current revision and staged with that Turn, or
fails it whole (:func:`push_rest`).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from typing import TYPE_CHECKING, Any

from afterworlds.mapper import coords
from afterworlds.mapper.models import MoveToken, Square
from afterworlds.mapper.updates import UpdateRefused, apply_all
from afterworlds.mapper.views import player_snapshot
from afterworlds.models.dnd5e_state import SubjectReference
from afterworlds.models.rpg import RollProposal, SheetEffect
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.creature_moves import CreatureMovePlan
from afterworlds.pipeline.rpg.movement import MoveOutcome

if TYPE_CHECKING:
    from afterworlds.pipeline.rpg.spatial_turn import SceneTurn

#: A grid square's side (the map's 5-foot squares).
_SQUARE_FT = 5


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


def _sign(n: int) -> int:
    return (n > 0) - (n < 0)


def _token(scene: SceneTurn, who: SubjectReference) -> Any:
    token = scene.truth.token_by_ref(f"{who.kind}:{who.subject_id}")
    if token is None or token.square is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"{who.kind} {who.subject_id} has no token placed on the map",
        )
    if token.footprint != 1:
        # shortcut: "away" from a larger footprint's anchor square is not one
        # direction; a 1-square pair only until a footprint rule is typed.
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{token.token_id} fills more than one square, and a forced move's "
            "direction for it is not executed here",
        )
    return token


def _unseen() -> AdjudicationRefusal:
    """The party's refusal where the precise one rests on what they don't
    see (a hidden pit, an unexplored square): the detail is on __cause__."""
    return _refuse(RefusalKind.INVALID_SELECTION, "the push can't be resolved here yet")


def _off_level(
    scene: SceneTurn, token: Any, route: Sequence[Square], what: str
) -> AdjudicationRefusal | None:
    """Why *token* can't be moved along *route* by a move that gives no
    heights (#267), or ``None``: a ``MoveToken`` without ``z_ft`` walks the
    top surface of each square, so a token in the air, or a square with more
    than one surface (under a roof, beside a raised level), would land it
    somewhere the rules never moved it. Refused, never placed on top."""
    from afterworlds.mapper import heights

    def problem(snap: Any) -> str | None:
        if heights.is_aloft(snap, token):
            return f"{token.token_id} is in the air"
        z = heights.z_of(snap, token)
        for square in route:
            if not snap.on_map(square) or heights.surface_ft(snap, square) is None:
                continue  # rock or off the map: the mapper's refusal names it
            if heights.surfaces(snap, square) != (z,):
                return (
                    f"{coords.label(square)} is not level ground at "
                    f"{token.token_id}'s height"
                )
        return None

    found = problem(scene.truth)
    if found is None:
        return None
    precise = _refuse(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        f"a {what} that changes level isn't executed here: {found}",
    )
    if problem(scene.player) != found:
        return _unseen_of(what, precise)  # the truth's reason: not told
    return precise


def _unseen_of(what: str, precise: AdjudicationRefusal) -> AdjudicationRefusal:
    out = _refuse(
        RefusalKind.INVALID_SELECTION, f"the {what} can't be resolved here yet"
    )
    out.__cause__ = precise
    return out


def _party_reason(scene: SceneTurn, update: MoveToken) -> str | None:
    """Why the party's own view of the map would refuse *update*, or
    ``None`` where it would take it."""
    try:
        apply_all(
            scene.player,
            [update],
            current_revision=update.base_revision,
            seed=scene.record.seed,
        )
    except UpdateRefused as exc:
        return str(exc)
    return None


def forced_plan(
    scene: SceneTurn,
    mover: SubjectReference,
    feet: int,
    *,
    away_from: SubjectReference,
) -> CreatureMovePlan:
    """*mover* moved *feet* straight away from *away_from* on *scene*, as a
    dice-free plan the orchestrator stages; or a refusal, before any die."""
    if feet <= 0 or feet % _SQUARE_FT:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"a forced move of {feet} feet is not whole squares",
        )
    truth = scene.truth
    token, source = _token(scene, mover), _token(scene, away_from)
    start: Square = token.square
    step = (_sign(start[0] - source.square[0]), _sign(start[1] - source.square[1]))
    if step == (0, 0):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{token.token_id} shares its square with {source.token_id}: no "
            "direction is away",
        )
    route: tuple[Square, ...] = (start,)
    for _ in range(feet // _SQUARE_FT):
        here = route[-1]
        route = (*route, (here[0] + step[0], here[1] + step[1]))
    for square in route[1:]:  # a pit first: its refusal names it
        pit = truth.pit_at(square)
        if pit is not None:
            precise = _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"the push would move {token.token_id} over a pit at "
                f"{coords.label(square)}, and a fall is not rolled here",
            )
            if scene.player.pit_at(square) is None:
                raise _unseen() from precise  # a hidden pit is not told
            raise precise
    level = _off_level(scene, token, route, "push")
    if level is not None:
        raise level
    revision = scene.revision.revision
    update = MoveToken(base_revision=revision, token_id=token.token_id, route=route)
    try:
        after_truth = apply_all(
            truth, [update], current_revision=revision, seed=scene.record.seed
        )
    except UpdateRefused as exc:
        precise = _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{token.token_id} can't be pushed to {coords.label(route[-1])}: {exc}",
        )
        if _party_reason(scene, update) != str(exc):
            # The reason is the truth's, not the party's map (an unexplored
            # wall, a creature they don't see): not told.
            raise _unseen() from precise
        raise precise from exc
    outcome = MoveOutcome(
        token_id=token.token_id,
        status="completed",
        route=route,
        travelled=route,
        distance_ft=feet,
        movement_spent_ft=0,
        final_square=route[-1],
        stopped_by=None,
        refused=None,
        dash=False,
        disengage=False,
        source="forced",
        updates=(update,),
    )
    from afterworlds.pipeline.rpg.spatial_turn import SpatialTurnService

    updates = SpatialTurnService.updates_for(scene, outcome)
    after_truth = apply_all(
        truth, updates, current_revision=revision, seed=scene.record.seed
    )
    after = replace(
        scene,
        revision=scene.revision.model_copy(
            update={
                "revision": revision + 1,
                "parent_revision": revision,
                "snapshot": after_truth,
            }
        ),
        player=player_snapshot(after_truth),
        staged_first=(),
        before=None,
    )
    return CreatureMovePlan(
        mover=mover,
        token_id=token.token_id,
        scene=scene,
        outcome=outcome,
        after=after,
        seen_from=scene.player.token(token.token_id) is not None,
        seen_to=after.player.token(token.token_id) is not None,
    )


def push_of(proposal: RollProposal) -> tuple[SubjectReference, int] | None:
    """The pushed subject and feet of a Shove that names the push, or of a
    Flurry of Blows hit naming Open Hand's Push (its feet, which prepare
    checks against the typed ``push_ft``), else ``None``. Either goes
    straight away from the attacker."""
    sel = proposal.weapon_attack
    if sel is None:
        return None
    target = SubjectReference(kind=sel.target.kind, subject_id=sel.target.subject_id)
    if (
        sel.extra == "flurry_of_blows"
        and sel.open_hand_technique == "push"
        and sel.open_hand_push_ft is not None
    ):
        return target, sel.open_hand_push_ft
    if sel.unarmed_strike != "shove_option":
        return None
    if sel.shove_outcome != "push" or sel.push_ft is None:
        return None
    return target, sel.push_ft


Key = tuple[str, str]


def _key(ref: SubjectReference) -> Key:
    return (ref.kind, str(ref.subject_id))


def _links(
    pushed: SubjectReference,
    shover: SubjectReference,
    everyone: Mapping[Key, Any],
) -> list[tuple[Any, Any, SubjectReference]]:
    """Every grapple the push touches but the shover's own on the pushed
    creature (:func:`.grapple_ops._pushed_out` ends that one): ``(held
    subject, its Grappled instance, the grappler)``, on *pushed* or held by
    it."""
    out = []
    for subject in everyone.values():
        me = SubjectReference(
            kind="creature" if _is_creature(subject) else "character",
            subject_id=subject.subject_id,
        )
        for c in subject.stored.state.conditions or ():
            if c.condition.value != "grappled" or c.referent is None:
                continue
            on_pushed = me == pushed and c.referent != shover
            if on_pushed or c.referent == pushed:
                out.append((subject, c, c.referent))
    return out


def _is_creature(subject: Any) -> bool:
    from afterworlds.services.dnd5e_state.turn import TurnCreature

    return isinstance(subject, TurnCreature)


def _with_placed(
    scene: SceneTurn, everyone: Mapping[Key, Any], read: Any
) -> dict[Key, Any]:
    """*everyone* and, read-only through *read*, every placed token's
    subject it lacks."""
    out = dict(everyone)
    if read is None:
        return out
    for token in scene.truth.tokens:
        kind, _, sid = token.ref.partition(":")
        if kind in ("character", "creature") and (kind, sid) not in out:
            found = read(kind, sid)
            if found is not None:
                out[(kind, sid)] = found
    return out


def push_ends(
    plan: CreatureMovePlan,
    shover: SubjectReference,
    everyone: Mapping[Key, Any],
    read: Any = None,
    ended: frozenset[str] = frozenset(),
) -> tuple[SheetEffect, ...]:
    """The grapples *plan* carries out of range, ended (rules-glossary.md:842:
    a forced move leaves no choice to drag). Every placed subject is looked
    at (*read*, read-only); a grapple ends on its Grappled creature, which
    must be one this Turn read (*everyone*) to be written. An unread one, an
    unread grappler or a missing token refuses, before any die. *ended*: the
    instances an earlier landed push in the Turn already ended."""
    from afterworlds.mapper import heights
    from afterworlds.pipeline.rpg import grapple

    truth = plan.after.truth
    seen = _with_placed(plan.scene, everyone, read)
    out = []
    for held, instance, grappler_ref in _links(plan.mover, shover, seen):
        if instance.instance_id in ended:
            continue
        held_key = (
            "creature" if _is_creature(held) else "character",
            str(held.subject_id),
        )
        if held_key not in everyone:
            raise _refuse(
                RefusalKind.MISSING_STATE,
                "the push touches a grapple on a creature this Turn did not "
                "read, so its end can't be written with it: name that creature",
            )
        grappler = seen.get(_key(grappler_ref))
        held_ref = (
            f"{'creature' if _is_creature(held) else 'character'}:{held.subject_id}"
        )
        a = truth.token_by_ref(f"{grappler_ref.kind}:{grappler_ref.subject_id}")
        b = truth.token_by_ref(held_ref)
        reach = _range_ft(grappler) if grappler is not None else None
        gap = (
            heights.distance_between_ft(truth, a, b)
            if a is not None and b is not None
            else None
        )
        if reach is None or gap is None:
            raise _refuse(
                RefusalKind.MISSING_STATE,
                "whether the push carries a grapple it touches out of range is "
                "not established: its grappler or a token is not read",
            )
        if gap > reach:
            out.append(grapple._clear(held, instance))  # noqa: SLF001
    return tuple(out)


def plan_pushes(
    proposals: Sequence[RollProposal],
    delivered: int,
    actor_of: Mapping[int, SubjectReference],
    planner: Any,
    moves: Mapping[int, CreatureMovePlan],
    pauses_by: int | None,
    *,
    everyone: Mapping[Key, Any],
    read: Any = None,
) -> Pushes:
    """Each mapped push's plan, before any die, on the map as the Turn's
    planned moves leave it; *planner* is the Turn's creature planner
    (``None``: no map, the push stays recorded feet). *actor_of* names each
    push's shover; *pauses_by* the first index at which the Turn could pause
    for the Sojourner (``None``: it can't). *everyone*: the Turn's read
    subjects and the acting character, whose grapples a push touches.

    A later push is planned on each map the earlier ones may leave (each
    landed or resisted: a :data:`Branch`), with the grapples it ends there;
    :func:`kept` and :func:`with_ends` take the branch the records took.
    Any branch's refusal refuses the Turn, before any die."""
    out: Pushes = {}
    base = getattr(planner, "base", None) if planner is not None else None
    branches: list[tuple[Branch, Any, frozenset[str]]] = []
    for index, proposal in enumerate(proposals):
        if index < delivered:
            continue
        pushed = push_of(proposal)
        if pushed is None or _offered(proposal):
            continue  # a Retaliation way: offer_gates, then push_rest
        if base is None:
            # No map read this Turn: the push stays recorded feet, and a
            # grapple it touches (but the shover's own) can't be judged.
            if _links(pushed[0], actor_of[index], everyone):
                raise _refuse(
                    RefusalKind.MISSING_STATE,
                    "whether the push carries a grapple it touches out of range "
                    "is not established without the map",
                )
            continue
        if any(i > index for i in moves):
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{proposal.check_label!r} pushes on the map before a creature's "
                "move later in the Turn, which is planned before it: put the "
                "move first, or push in a later Turn",
            )
        if pauses_by is not None and pauses_by <= index:
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{proposal.check_label!r} pushes on the map in a Turn that can "
                "pause for the Sojourner at or before it, and a push resumed "
                "after a pause is not staged yet: push in a Turn of its own",
            )
        if not branches:
            earlier = [moves[i] for i in sorted(moves)]
            branches = [((), earlier[-1].after if earlier else base, frozenset())]
        if len(branches) >= 2**_MAX_PUSHES:
            # shortcut: each push doubles the maps planned; widen if a Turn
            # legally holds more mapped pushes than this.
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"more than {_MAX_PUSHES} pushes on the map in one Turn are not "
                "planned here: push again in a later Turn",
            )
        target, feet = pushed
        grown: list[tuple[Branch, Any, frozenset[str]]] = []
        for branch, scene, ended in branches:
            plan = forced_plan(scene, target, feet, away_from=actor_of[index])
            effects = push_ends(plan, actor_of[index], everyone, read, ended)
            out[(index, branch)] = (plan, effects)
            gone = ended | {json.loads(e.value_json)["instance_id"] for e in effects}
            grown += [
                ((*branch, True), plan.after, gone),
                ((*branch, False), scene, ended),
            ]
        branches = grown
    return out


def _offered(proposal: RollProposal) -> bool:
    """Whether *proposal* is a way of the Sojourner's Retaliation: one of
    the ways they choose among after the Turn pauses, so its push is never
    planned with the Turn (:func:`offer_gates`, :func:`push_rest`)."""
    from afterworlds.pipeline.rpg import retaliation

    return retaliation.is_offer(proposal)


def offer_gates(
    proposals: Sequence[RollProposal],
    delivered: int,
    actor_of: Mapping[int, SubjectReference],
    planner: Any,
    moves: Mapping[int, CreatureMovePlan],
    *,
    everyone: Mapping[Key, Any],
    read: Any = None,
) -> dict[int, str]:
    """#231 M2: each Retaliation way that pushes and could not be made as
    the Turn pauses, by index, with why (the party's wording, as
    :func:`forced_plan` refuses). Dice-free and never a refusal of the Turn:
    an unchosen way commits and blocks nothing. The sequence keeps these,
    and choosing one refuses that choice before its die
    (``service._retaliate``); the Sojourner chooses again. A way that can be
    made now is planned again on delivery (:func:`push_rest`)."""
    out: dict[int, str] = {}
    base = getattr(planner, "base", None) if planner is not None else None
    for index, proposal in enumerate(proposals):
        pushed = push_of(proposal)
        if index < delivered or pushed is None or not _offered(proposal):
            continue
        target, feet = pushed
        try:
            if base is None:
                if _links(target, actor_of[index], everyone):
                    raise _refuse(
                        RefusalKind.MISSING_STATE,
                        "whether the push carries a grapple it touches out of "
                        "range is not established without the map",
                    )
                continue
            if any(i > index for i in moves):
                raise _refuse(
                    RefusalKind.UNSUPPORTED_CAPABILITY,
                    "the push comes before a creature's move later in the Turn, "
                    "planned without it",
                )
            earlier = [moves[i] for i in sorted(moves) if i < index]
            scene = earlier[-1].after if earlier else base
            plan = forced_plan(scene, target, feet, away_from=actor_of[index])
            push_ends(plan, actor_of[index], everyone, read)
        except AdjudicationRefusal as exc:
            out[index] = str(exc)
    return out


def push_rest(
    scene: SceneTurn,
    proposals: Sequence[RollProposal],
    records: Sequence[Any],
    delivered: int,
    shover_of: Callable[[RollProposal], SubjectReference],
    everyone: Mapping[Key, Any],
    read: Any = None,
) -> tuple[int, CreatureMovePlan, tuple[SheetEffect, ...]] | None:
    """The Retaliation push the delivered *records* made (``"pushed"``),
    planned again on *scene*, the map's current revision, with the grapples
    it ends: ``(index, plan, effects)``, or ``None`` when none landed (an
    unchosen way, a saved push, a prone Shove). Raises where the push can no
    longer be made as the map and creatures now stand: that delivery fails
    whole, nothing applied (the stale-state rule of a paused Withdraw)."""
    due = [
        i
        for i in range(delivered, min(len(records), len(proposals)))
        if _offered(proposals[i])
        and push_of(proposals[i]) is not None
        and json.loads(records[i].modifiers_json or "{}").get("result") == "pushed"
    ]
    if not due:
        return None
    if len(due) > 1:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, "one Turn delivers one Retaliation push"
        )
    pushed = push_of(proposals[due[0]])
    assert pushed is not None  # noqa: S101 — filtered above
    shover = shover_of(proposals[due[0]])
    plan = forced_plan(scene, pushed[0], pushed[1], away_from=shover)
    return due[0], plan, push_ends(plan, shover, everyone, read)


def with_push_ends(
    records: Sequence[Any], index: int, effects: Sequence[SheetEffect]
) -> tuple[Any, ...]:
    """*records* with the grapples a delivered push ends added to its own
    record, applied with it (:func:`with_ends` for one push)."""
    out = list(records)
    if effects:
        out[index] = _ended(out[index], effects)
    return tuple(out)


def _ended(record: Any, effects: Sequence[SheetEffect]) -> Any:
    provenance = json.loads(record.modifiers_json or "{}")
    provenance["ended_by_push_on_map"] = [json.loads(e.value_json) for e in effects]
    return record.model_copy(
        update={
            "sheet_effects": (*record.sheet_effects, *effects),
            "modifiers_json": json.dumps(provenance, sort_keys=True),
        }
    )


#: A mapped push's plan and the grapples it ends, by its operation's index
#: and whether each earlier mapped push in the Turn landed.
Branch = tuple[bool, ...]
Pushes = dict[tuple[int, Branch], tuple[CreatureMovePlan, tuple[SheetEffect, ...]]]
#: Mapped pushes planned per Turn (each one doubles the maps planned).
_MAX_PUSHES = 4


def _taken(
    pushes: Pushes, records: Sequence[Any]
) -> list[tuple[int, CreatureMovePlan, tuple[SheetEffect, ...]]]:
    """The landed pushes, each on the branch the earlier records took."""
    out = []
    branch: Branch = ()
    for index in sorted({i for i, _ in pushes}):
        if index >= len(records) or (index, branch) not in pushes:
            break
        record = json.loads(records[index].modifiers_json or "{}")
        landed = isinstance(record, dict) and record.get("result") == "pushed"
        if landed:
            out.append((index, *pushes[(index, branch)]))
        branch = (*branch, landed)
    return out


def with_ends(records: Sequence[Any], pushes: Pushes) -> tuple[Any, ...]:
    """*records* with each landed push's grapple ends added to its own
    record (applied with it, atomically; a resisted push ends nothing)."""
    out = list(records)
    for index, _, effects in _taken(pushes, records):
        if effects:
            out[index] = _ended(out[index], effects)
    return tuple(out)


def first_pause(
    proposals: Sequence[RollProposal],
    hero: Any,
    subjects: Any,
    answering: Mapping[int, Any],
    adapter: Any,
    player_rolls: bool,
    resolver: Any,
) -> int | None:
    """The first operation at which the Turn could pause for the Sojourner,
    read as :func:`.service._moves_alone` reads it: a Retaliation offer, a
    post-roll Reaction or Relentless choice, a Grapple/Shove save or escape
    check asked, or (while they roll, or hold a reroll for a shown die) a
    die of their own character. ``None``: no pause."""
    from afterworlds.models.enums import RollVisibility
    from afterworlds.pipeline.rpg import grapple_ops, rerolls, retaliation

    me = ("character", str(hero.subject_id))
    rerolling = me in rerolls.holders(hero, subjects)
    for index, p in enumerate(proposals):
        actor, around = resolver(p, hero, subjects)
        shown = p.visibility is not RollVisibility.HIDDEN
        if (
            retaliation.is_offer(p)
            or (shown and any(a.chooser is not None for a in answering.get(index, ())))
            or adapter.may_ask_after_dice(p, hero)
            or grapple_ops.asks_sojourner(p, actor, around)
        ):
            return index
        if not (player_rolls or (rerolling and shown)):
            continue
        if p.operation in ("begin_turn", "end_turn"):
            if (
                p.operation == "begin_turn"
                and p.subject is not None
                and ((p.subject.kind, str(p.subject.subject_id)) == me)
            ):
                return index
            continue
        if me in adapter.savers(p, actor, around):
            return index
        if p.weapon_attack is not None and p.weapon_attack.unarmed_strike in (
            "grapple_option",
            "shove_option",
        ):
            continue  # the target's die, not the shover's
        # (A Flurry's Open Hand Push rolls the Monk's own attack first.)
        if p.operation and actor.subject_id == hero.subject_id:
            return index  # their character's own die
    return None


def kept(pushes: Pushes, records: Sequence[Any]) -> tuple[CreatureMovePlan, ...]:
    """The planned pushes whose operations' records moved their movers, each
    planned on the map the earlier pushes' records left."""
    return tuple(plan for _, plan, _ in _taken(pushes, records))


def _range_ft(grappler: Any) -> int | None:
    """The grapple's range: a character's Unarmed Strike reach (typed), a
    creature's longest eligible melee reach (its grapple is one of its
    attacks; which one is not recorded on the condition)."""
    from afterworlds.pipeline.rpg import grapple
    from afterworlds.pipeline.rpg.creature_moves import reaches_of
    from afterworlds.services.dnd5e_state.turn import TurnCreature

    if isinstance(grappler, TurnCreature):
        reaches = reaches_of(grappler)
        return max(reaches) if reaches else None
    assert grappler.index is not None  # noqa: S101 — read with its binding
    return grapple._reach_ft(grappler.index)  # noqa: SLF001


def reader(loader: Any, story_id: Any) -> Any:
    """A read-only reader of a placed token's subject through the service's
    *loader*: ``None`` where it can't be read (no loader, not of this
    story). It joins no commit; a refusal it supports changes nothing."""
    from afterworlds.models.rpg import SubjectRef

    def read(kind: str, sid: str) -> Any:
        if loader is None:
            return None
        try:
            return loader(story_id, SubjectRef(kind=kind, subject_id=sid))  # type: ignore[arg-type]
        except Exception:  # noqa: BLE001 — unreadable: judged as unread
            return None

    return read


def released_in(proposals: Sequence[RollProposal]) -> frozenset[tuple[Key, Key]]:
    """``(grappled, grappler)`` of every ``release_grapple`` in the Turn: a
    release is certain (no die), so its grappler may move away."""
    return frozenset(
        (
            (p.grapple_end.grappled.kind, str(p.grapple_end.grappled.subject_id)),
            (p.grapple_end.grappler.kind, str(p.grapple_end.grappler.subject_id)),
        )
        for p in proposals
        if p.operation == "release_grapple" and p.grapple_end is not None
    )


#: One move of the Turn: the map after it, and each token it moved (the
#: mover, and a creature it drags) with the squares it passed, in order.
Leg = tuple["SceneTurn", Mapping[str, tuple[Square, ...]]]


def leg_of(after: SceneTurn, outcome: MoveOutcome) -> Leg:
    """*outcome*'s leg: every token its ``MoveToken`` updates move."""
    return after, {
        u.token_id: tuple(u.route) for u in outcome.updates if isinstance(u, MoveToken)
    }


def intended_leg(scene: SceneTurn) -> Leg | None:
    """The Sojourner's whole intended move on *scene*, dice-free (a move an
    Opportunity Attack may stop is judged on all of it, so a stop short of
    its end, and each leg resumed after it, is judged with it)."""
    from afterworlds.pipeline.rpg.movement import planned

    if scene.intent is None or scene.mover is None:
        return None
    profile = scene.mover.profile
    _, travelled = planned(
        scene.truth, scene.player, profile, scene.mover.rules, scene.intent
    )
    return scene, {profile.token_id: travelled}


def check_drag_levels(legs: Sequence[Leg]) -> None:
    """Before any die: refuse a drag (a leg moving the mover and the creature
    it drags) over anything but level ground. The dragged token's
    ``MoveToken`` gives no heights (#267), so on a square with more than one
    surface (under a roof, onto a raised level) it would be put on top, a
    place the drag never took it."""
    from afterworlds.mapper import heights

    for after, paths in legs:
        if len(paths) < 2:
            continue

        def levels(snap: Any, paths: Mapping[str, Any] = paths) -> set[int]:
            return {
                h
                for route in paths.values()
                for square in route
                if snap.on_map(square)
                for h in heights.surfaces(snap, square)
            }

        if len(levels(after.truth)) <= 1:
            continue
        precise = _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "a drag that changes level, or passes under or beside a raised "
            "level, isn't executed here: drag over level ground, or release "
            "the creature first",
        )
        if len(levels(after.player)) <= 1:
            raise _unseen_of("drag", precise)  # the truth's level: not told
        raise precise


def check_ranges(
    legs: Sequence[Leg],
    hero: Any,
    subjects: Mapping[tuple[str, str], Any],
    *,
    read: Any = None,
    released: frozenset[tuple[Key, Key]] = frozenset(),
) -> None:
    """Before any die: refuse a Turn whose moves (the Sojourner's own, then
    each planned creature or companion move, *legs* in order) take a
    grapple's two creatures farther apart than its range at any square they
    pass. The grapple would end there (:842); the grappler's own move
    chooses instead (:832 Movable): drag the creature with it (a leg moves
    both, :func:`dragging`), or release it first. A ``release_grapple`` in
    the Turn is that choice made, so its pair is not held; any other such
    move refuses by name, before any die. Every placed token's subject is
    read (*read*, read-only, for one this Turn did not name); a pair neither
    of whose tokens a leg moved is not judged on it. Typed only where
    ``ending_a_grapple`` types the range end (C27: unchanged)."""
    from afterworlds.mapper import heights
    from afterworlds.pipeline.rpg import grapple
    from afterworlds.services.dnd5e_state.turn import TurnCreature

    if not legs or hero.index is None:
        return
    try:
        if not grapple.escape_rule(hero.index).ends_beyond_range:
            return
    except AdjudicationRefusal:
        return
    everyone = _with_placed(
        legs[0][0], {("character", str(hero.subject_id)): hero, **subjects}, read
    )
    for held in list(everyone.values()):
        held_kind = "creature" if isinstance(held, TurnCreature) else "character"
        for c in held.stored.state.conditions or ():
            if c.referent is None or c.condition.value != "grappled":
                continue
            pair = ((held_kind, str(held.subject_id)), _key(c.referent))
            if pair in released:
                continue
            grappler = everyone.get(pair[1])
            # An unread grappler with both tokens placed has no known range:
            # refused below as an unknown distance.
            reach = _range_ft(grappler) if grappler is not None else None
            for after, paths in legs:
                truth = after.truth
                a = truth.token_by_ref(f"{c.referent.kind}:{c.referent.subject_id}")
                b = truth.token_by_ref(f"{held_kind}:{held.subject_id}")
                if a is None or b is None or a.square is None or b.square is None:
                    continue
                moving = [t for t in (a, b) if t.token_id in paths]
                if not moving:
                    continue  # neither moved here: not this Turn's movement
                # Both moved (a drag): where they end. One: every square it
                # passed, against the other where it stands.
                # #267: up and down included; a passed square at the height
                # the token ends at (on the surface there when standing).
                gaps = (
                    [heights.distance_between_ft(truth, a, b)]
                    if len(moving) == 2
                    else [
                        heights.distance_between_ft(
                            truth,
                            moving[0].model_copy(update={"square": square}),
                            b if moving[0] is a else a,
                        )
                        for square in paths[moving[0].token_id]
                    ]
                )
                for gap in gaps:
                    if gap is None or reach is None or gap > reach:
                        precise = _refuse(
                            RefusalKind.INVALID_SELECTION,
                            f"this Turn's movement takes {b.token_id} "
                            + (
                                "to an unknown distance"
                                if gap is None
                                else f"{gap} feet"
                            )
                            + f" from {a.token_id}, which grapples it: the "
                            "grappler drags it with the move (drag), or releases "
                            "it first",
                        )
                        if any(after.player.token(t.token_id) is None for t in (a, b)):
                            raise _refuse(
                                RefusalKind.INVALID_SELECTION,
                                "this Turn's movement can't be resolved here yet",
                            ) from precise  # a token the party doesn't see
                        raise precise


GRAPPLED = "glossary.grappled"
MOVABLE = "movable"
#: shortcut: a paused move's rest is prepared again from its continuation,
#: which carries no drag; refused until the continuation carries it.
DRAG_INTERRUPTED = (
    "a drag isn't carried past an Opportunity Attack on the route yet; "
    "choose a route that triggers none, or release the creature first"
)


def drag_surcharge(grappler: Any, held: Any) -> int:
    """The extra feet each foot of the grappler's movement costs while it
    drags *held* (``rules-glossary.md``:832, Movable: *"every foot of
    movement costs it 1 extra foot unless you are Tiny or two or more sizes
    smaller than it"*), read from the typed ``glossary.grappled › movable``
    facts: the ``per_foot_surcharge`` the counterpart (the grappler) pays,
    its negated size qualifier, and the transport it permits. A release that
    types them otherwise refuses (``MISSING_AUTHORITY``); no value here is a
    constant."""
    from afterworlds.ingestion.mechanical.representation import (
        MovementCostFact,
        MovementTransportFact,
    )
    from afterworlds.pipeline.rpg import grapple

    index = grappler.index
    found = index.record(GRAPPLED) if index is not None else None
    facts = [
        f
        for c in (found.components if found is not None else ())
        if c.semantic_key == MOVABLE
        for f in c.facts
    ]
    costs = [f for f in facts if isinstance(f.fact, MovementCostFact)]
    carried = [f.fact for f in facts if isinstance(f.fact, MovementTransportFact)]
    unshaped = _refuse(
        RefusalKind.MISSING_AUTHORITY,
        f"{GRAPPLED}/{MOVABLE} is not typed as a permitted drag with a per-foot "
        "surcharge in this release",
    )
    if len(costs) != 1 or len(carried) != 1:
        raise unshaped
    cost, carry = costs[0], carried[0]
    if (
        _value(cost.fact.kind) != "per_foot_surcharge"
        or _value(cost.fact.amount) != "feet"
        or _value(cost.fact.payer) != "counterpart"
        or not isinstance(cost.fact.feet, int)
        or _value(carry.kind) != "permitted"
        or _value(carry.carrier) != "counterpart"
        or _value(carry.carried) != "subject"
    ):
        raise unshaped
    when = cost.qualifier.applies_when if cost.qualifier is not None else None
    if when is not None and (
        _value(when.kind) != "size_comparison"
        or not when.any_of
        or any(
            _value(t.measured) != "subject"
            or not (
                (t.category is not None and t.relation is None)
                or (
                    _value(t.relation) == "smaller"
                    and _value(t.reference) == "counterpart"
                    and isinstance(t.at_least, int)
                    and t.at_most is None
                )
            )
            for t in when.any_of
        )
    ):
        raise unshaped
    sizes = tuple(grapple._SIZES)  # noqa: SLF001
    # #231 M2 martial lane: Grappler's Fast Wrestler (feats.md:81), "You
    # don't have to spend extra movement to move a creature Grappled by you
    # if the creature is your size or smaller."
    waived = _fast_wrestler(grappler)
    if not waived and when is None:
        return int(cost.fact.feet)  # no size is read

    def surcharge(held_size: Any, grappler_size: Any) -> int:
        mine, theirs = sizes.index(held_size), sizes.index(grappler_size)
        if waived and mine <= theirs:
            return 0
        if when is None:
            return int(cost.fact.feet)
        met = [
            (
                held_size == t.category
                if t.relation is None
                else theirs - mine >= (t.at_least or 0)  # an int, checked above
            )
            for t in when.any_of
        ]
        return int(cost.fact.feet) if any(met) != bool(when.negated) else 0

    # Each printed size of a stat block that prints several is read; a drag
    # whose cost depends on which one refuses before any move (grapple.by_size).
    return grapple.by_size(
        "the drag's extra movement",
        surcharge,
        (held, "dragged creature"),
        (grappler, "grappler"),
    )


def _fast_wrestler(grappler: Any) -> bool:
    """Whether *grappler* holds Grappler, typed; held untyped, the drag
    refuses rather than charge a surcharge the feat may waive."""
    from afterworlds.pipeline.rpg import riders

    if not riders.holds_grappler(grappler):
        return False
    if not riders.grappler_typed(grappler.index):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{riders.GRAPPLER}/fast_wrestler can change this drag and is not "
            "typed under this rules release",
        )
    return True


def _value(x: object) -> object:
    return getattr(x, "value", x)


def dragging(profile: Any, grappler: Any, held: Any, truth: Any) -> Any:
    """*profile* (the grappler's mover) dragging *held*, which it grapples:
    the held token follows in its steps and each foot costs
    :func:`drag_surcharge` more (:mod:`.movement` prices and stages it).
    Refused before any die: *held* not grappled by *grappler*, no token, a
    larger footprint, or not beside the grappler (a grapple held from
    farther off is not dragged here)."""
    me = _ref_of(grappler)
    if not any(
        c.condition.value == "grappled" and c.referent == me
        for c in held.stored.state.conditions or ()
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "the mover drags only a creature it grapples",
        )
    token = truth.token_by_ref(f"{_ref_of(held).kind}:{held.subject_id}")
    mine = truth.token(profile.token_id)
    if token is None or token.square is None or mine is None or mine.square is None:
        raise _refuse(
            RefusalKind.MISSING_STATE, "the dragged creature has no token on the map"
        )
    if token.footprint != 1 or mine.footprint != 1:
        # shortcut: a larger body's trail isn't one square; widen with a
        # footprint rule for following.
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "a drag by or of a creature filling more than one square isn't "
            "executed here",
        )
    from afterworlds.mapper import heights

    # #267: up and down included, so one held on a level above isn't beside.
    gap = heights.distance_between_ft(truth, token, mine)
    if gap is None or gap > _SQUARE_FT:
        # shortcut: a grapple held from beyond 5 feet; follow at its reach
        # when a creature's grappling reach is recorded with it.
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "a drag of a creature held from beyond 5 feet isn't executed here",
        )
    return replace(
        profile,
        dragging=token.token_id,
        drag_extra_per_ft=drag_surcharge(grappler, held),
    )


def _ref_of(subject: Any) -> SubjectReference:
    return SubjectReference(
        kind="creature" if _is_creature(subject) else "character",
        subject_id=subject.subject_id,
    )
