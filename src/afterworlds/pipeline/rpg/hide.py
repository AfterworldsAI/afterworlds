"""The Hide action — #231 M2 everyday (``glossary.hide``,
``rules-glossary.md``:871-877; ``.claude-pr/m2-everyday/progress.md``).

A DC 15 Dexterity (Stealth) check while Heavily Obscured or behind
Three-Quarters or Total Cover, out of any enemy's line of sight. On a success
the hider has the Invisible condition while hidden, its check's total
recorded as the DC to find it with a Wisdom (Perception) check. Executable
only where the binding types the line-of-sight qualifier (C28
``fact_qualifiers``) and what ends it (C28 ``effect_ends_on``); C27 refuses
by name.

* **The check** is the check operations' own (:mod:`.checks`, ``HIDE``): a
  Stealth Help is spent by it, Primal Knowledge's choice follows the hidden
  check's standing preference, and Tactical Mind may follow a failure.
* **Concealment and no enemy able to see.** The concealment must be one the
  source admits (``hide_check.applies_when``) and match the stated light and
  per-enemy cover; then each enemy is judged unable to see the hider
  (:func:`_unseen_by_every_enemy`, :mod:`.vision`): a character's sight from
  its recorded senses, a creature's from its stat block's printed senses
  (C29), or from the GameMaster's statement where a sense decides and the
  binding leaves its Senses prose (C27, C28). The map refuses a stated cover or
  distance it contradicts (:func:`check_map`); an open line never proves
  sight in Darkness or fog.
* **A creature** hides with ``hide.hider`` (:func:`creature_hide`), its
  printed check rolled hidden, its Invisible backend-only.
* **Ends** after the hider's attack roll (the roll keeps Invisible's
  benefit, ":877 immediately after"), when it is found (:func:`find`), or
  by the GameMaster's attested sound or Verbal spell (``stop_hiding``).
  shortcut: the map validates a stated distance but does not supply one;
  pass the placement into :func:`prepare` if GameMasters omit it often.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from types import SimpleNamespace
from typing import Any, Literal

from afterworlds.ingestion.mechanical.representation import (
    AbilityCheckFact,
    AbilityScore,
    ConditionEffectFact,
    ConditionKind,
    DcKind,
    Skill,
)
from afterworlds.models.dnd5e_state import ConditionInstance, GrantSource
from afterworlds.models.enums import ConditionVisibility, RollVisibility
from afterworlds.models.rpg import (
    HideObserver,
    HideSelection,
    RollProposal,
    SheetEffect,
    SubjectRef,
)
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.ids import new_id
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnCreature,
    TurnSubject,
)

__all__ = [
    "HIDE",
    "SOURCE",
    "check_map",
    "creature_hide",
    "end",
    "find",
    "prepare_find",
    "same_turn",
    "prepare",
    "resolved",
    "standing",
    "typed",
]

HIDE = "glossary.hide"
_CHECK = "hide_check"
_HIDDEN = "hidden"
_STOP = "stop_hiding"
SOURCE = f"{HIDE}/{_HIDDEN}"
_ENDS_ON = frozenset(
    {
        "makes_sound_louder_than_whisper",
        "found_by_enemy",
        "makes_attack_roll",
        "casts_spell_with_verbal_component",
    }
)
_OUT_OF_SIGHT = "subject_in_enemy_line_of_sight"
_CONCEALMENT = {
    "three_quarters_cover": ("cover", "three_quarters"),
    "total_cover": ("cover", "total"),
    "heavily_obscured": ("obscurement", "heavily_obscured"),
}


def _v(x: object) -> str:
    return str(getattr(x, "value", x))


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


def check_fact(index: AuthorityIndex) -> AbilityCheckFact | None:
    """Hide's check, when typed with its line-of-sight qualifier."""
    component = index.component(HIDE, _CHECK)
    if component is None or len(component.facts) != 1:
        return None
    ef = component.facts[0]
    f, q = ef.fact, ef.qualifier.applies_when if ef.qualifier else None
    if not (
        isinstance(f, AbilityCheckFact)
        and f.dc_kind is DcKind.FIXED
        and f.ability is AbilityScore.DEXTERITY
        and f.skill is Skill.STEALTH
        and q is not None
        and _v(getattr(q, "perception", None)) == _OUT_OF_SIGHT
        and q.negated
    ):
        return None
    return f


def typed(index: AuthorityIndex) -> bool:
    """Whether *index* types Hide's check (with its line-of-sight
    qualifier), what hidden means, and what ends it."""
    from afterworlds.ingestion.mechanical.representation import EffectEndsOnFact
    from afterworlds.pipeline.rpg.recovery import typed_facts

    hidden = index.component(HIDE, _HIDDEN)
    facts = [ef.fact for ef in (hidden.facts if hidden else ())]
    finds = [
        f
        for f in facts
        if isinstance(f, AbilityCheckFact)
        and f.dc_kind is DcKind.RECORDED_CHECK_TOTAL
        and f.ability is AbilityScore.WISDOM
        and f.skill is Skill.PERCEPTION
        and f.against_subject
    ]
    invisible = [
        f
        for f in facts
        if isinstance(f, ConditionEffectFact)
        and f.condition is ConditionKind.INVISIBLE
        and _v(f.effect) == "applies"
    ]
    ends = typed_facts(index, HIDE, _STOP, EffectEndsOnFact)
    return (
        check_fact(index) is not None
        and len(facts) == 2
        and len(finds) == 1
        and len(invisible) == 1
        and len(ends) == 1
        and frozenset(_v(t) for t in getattr(ends[0], "on", ())) == _ENDS_ON
    )


INVISIBLE_ATTACKS = "glossary.invisible/attacks_affected"
_UNSEEN = "counterpart_sees_subject"


def unseen_advantage(index: AuthorityIndex, against: bool = False) -> bool:
    """Whether *index* types Invisible's Advantage on its holder's attack
    rolls (*against*: Disadvantage on attack rolls against it) with its C28
    qualifier: only where the other creature can't see it."""
    from afterworlds.ingestion.mechanical.representation import AdvantageFact

    shape = ("disadvantage", "against_subject") if against else ("advantage", "subject")
    component = index.component("glossary.invisible", "attacks_affected")
    mine = [
        ef
        for ef in (component.facts if component else ())
        if isinstance(ef.fact, AdvantageFact)
        and (_v(ef.fact.state), _v(ef.fact.roll.actor)) == shape
        and _v(ef.fact.roll.context) == "attack_roll"
    ]
    q = mine[0].qualifier.applies_when if len(mine) == 1 and mine[0].qualifier else None
    return (
        q is not None
        and _v(getattr(q, "perception", None)) == _UNSEEN
        and bool(q.negated)
    )


def _admitted(index: AuthorityIndex) -> set[str]:
    component = index.component(HIDE, _CHECK)
    when = component.applies_when if component is not None else None
    terms = {
        (_v(t.kind), _v(t.cover if t.cover is not None else t.obscurement))
        for t in (when.any_of_terms if when is not None else ())
    }
    return {name for name, term in _CONCEALMENT.items() if term in terms}


def standing(subject: TurnSubject) -> tuple[ConditionInstance, ...]:
    """*subject*'s Invisible condition from hiding."""
    return tuple(
        c
        for c in subject.stored.state.conditions or ()
        if c.condition is ConditionKind.INVISIBLE
        and c.source is not None
        and c.source.record_key == HIDE
    )


def _kind(subject: TurnSubject) -> Literal["character", "creature"]:
    return "creature" if isinstance(subject, TurnCreature) else "character"


def _ref(subject: TurnSubject) -> SubjectRef:
    return SubjectRef(kind=_kind(subject), subject_id=subject.subject_id)


def prepare(
    proposal: RollProposal,
    character: TurnCharacter,
    subjects: Mapping[tuple[str, str], TurnSubject],
) -> None:
    """Refuse a ``hide`` before any die; its check is :mod:`.checks`'."""
    from afterworlds.pipeline.rpg.conditions import cannot_act

    sel = proposal.hide
    if proposal.stop_hiding is not None:
        if sel is not None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "a hide either hides or attests its ending, not both",
            )
        if character.index is None or not typed(character.index):
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{HIDE}: what ends hiding is not typed under this binding",
            )
        if not standing(character):
            raise _refuse(RefusalKind.INVALID_SELECTION, "the character is not hidden")
        return
    if sel is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            "a hide states what conceals the hider and the enemies present",
        )
    if character.index is None:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY, "the character's binding was not resolved"
        )
    if not typed(character.index):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{HIDE}: 'out of any enemy's line of sight' and what ends hiding are "
            "not typed under this binding; nothing was written",
        )
    hider = _hider(proposal, character, subjects)
    assert hider.index is not None
    if sel.hider is not None and proposal.visibility is not RollVisibility.HIDDEN:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "a creature's hide is rolled hidden (visibility hidden)",
        )
    if sel.concealment not in _admitted(hider.index):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{sel.concealment} is not a concealment {HIDE}/{_CHECK} admits",
        )
    blocked = cannot_act(hider)
    if blocked:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, f"the hider cannot act ({blocked})"
        )
    _unseen_by_every_enemy(sel, hider, {**subjects, _key(character): character})
    if sel.hider is not None:
        _hider_check(proposal, character, subjects)  # its refusals, before any die


def _hider_check(
    proposal: RollProposal,
    actor: TurnCharacter,
    subjects: Mapping[tuple[str, str], TurnSubject],
) -> Any:
    """A creature hider's printed Dexterity (Stealth) check, rolled hidden."""
    from afterworlds.models.rpg import ContestParticipant
    from afterworlds.pipeline.rpg import contests
    from afterworlds.pipeline.rpg.capability import Operation

    sel = proposal.hide
    assert sel is not None and sel.hider is not None
    return contests._participant(  # noqa: SLF001 - the shared check procedure
        ContestParticipant(
            subject=sel.hider, ability="dexterity", skill="stealth", roll_hidden=True
        ),
        actor,
        subjects,
        Operation.HIDE,
        proposal.source_sight,
    )


def _key(subject: TurnSubject) -> tuple[str, str]:
    return _kind(subject), str(subject.subject_id)


def _hider(
    proposal: RollProposal,
    character: TurnCharacter,
    subjects: Mapping[tuple[str, str], TurnSubject],
) -> TurnSubject:
    """Who hides: the acting character, or a creature (``hide.hider``)
    typed for Hide under its own binding."""
    sel = proposal.hide
    assert sel is not None
    if sel.hider is None:
        return character
    found = subjects.get((sel.hider.kind, str(sel.hider.subject_id)))
    if not isinstance(found, TurnCreature) or found.index is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "a hide's hider is the acting character or a creature read here",
        )
    if not typed(found.index):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{HIDE}: hiding is not typed under the creature's binding",
        )
    return found


_DARK = frozenset({"darkness", "magical_darkness", "heavily_obscured"})
_RANK = {"none": 0, "half": 1, "three_quarters": 2, "total": 3}


def _unseen_by_every_enemy(
    sel: HideSelection,
    hider: TurnSubject,
    subjects: Mapping[tuple[str, str], TurnSubject],
) -> None:
    """Hide needs its concealment *and* every enemy unable to see the hider
    (``rules-glossary.md``:873), judged per enemy before any die: Total Cover
    hides from anyone; otherwise the light at the hider's space and the
    enemy's senses decide (:func:`.vision.sees`), a character's from its
    recorded senses, a creature's (untyped) from the GameMaster's statement
    wherever a sense would decide. A line the map shows open proves nothing
    in Darkness or fog, and Heavily Obscured never proves every enemy blind."""
    from afterworlds.pipeline.rpg import vision

    assert hider.index is not None
    me = _ref(hider)
    for enemy in sel.enemies:
        if enemy == me or (enemy.kind, str(enemy.subject_id)) not in subjects:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "each enemy is another subject read for this turn",
            )
    if not vision.typed(hider.index):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "whether an enemy can see the hider turns on light, obscurement and "
            "senses, which are not typed under this binding; nothing was written",
        )
    if sel.hider_light is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            "a hide states the light at the hider's space (hide.hider_light)",
        )
    from afterworlds.pipeline.rpg import channel_divinity

    # #231 M2 Paladin: a lit Sacred Weapon's Bright Light on the hider.
    channel_divinity.check_light(hider, sel.hider_light, "hide.hider_light")
    # #231 M2 everyday: a burning Torch, Lamp or Lantern (gear) likewise.
    vision.check_own_light(hider, sel.hider_light, "hide.hider_light")
    if sel.concealment == "heavily_obscured" and sel.hider_light not in _DARK:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"the hider's space in {sel.hider_light} light is not Heavily Obscured",
        )
    stated: dict[SubjectRef, HideObserver] = {}
    for o in sel.observers:
        if o.enemy not in sel.enemies or o.enemy in stated:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "each observer is a stated enemy, stated once",
            )
        stated[o.enemy] = o
    # A hider Invisible otherwise (not by hiding) is unseen but by the senses
    # that see the Invisible.
    invisible = any(
        c.condition is ConditionKind.INVISIBLE and c not in standing(hider)
        for c in hider.stored.state.conditions or ()
    )
    need = {"three_quarters_cover": "three_quarters", "total_cover": "total"}.get(
        sel.concealment
    )
    for enemy in sel.enemies:
        o = stated.get(enemy) or HideObserver(enemy=enemy)
        if need is not None:
            if o.cover is None:
                raise _refuse(
                    RefusalKind.MISSING_STATE,
                    "a hide behind cover states the hider's cover against each "
                    "enemy (hide.observers[].cover)",
                )
            if _RANK[o.cover] < _RANK[need]:
                raise _refuse(
                    RefusalKind.INVALID_SELECTION,
                    f"the hider is not behind {need.replace('_', '-')} cover "
                    "against every enemy",
                )
        observer = subjects[(enemy.kind, str(enemy.subject_id))]
        # An enemy's burning source near the hider lights its space.
        vision.check_own_light(
            observer, sel.hider_light, "hide.hider_light", o.distance_ft
        )
        if o.through_heavily_obscured and o.cover != "total":
            # Fog between them: stated unless its Blindsight reaches.
            seen, _ = vision.judge(
                observer,
                light=sel.hider_light,
                distance_ft=o.distance_ft,
                seen_invisible=invisible,
                stated=o.sees,
                field="hide.observers[].sees",
                through=True,
            )
        else:
            seen = _sight_of(observer, sel.hider_light, o, invisible)
        if seen:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "an enemy can see the hider; hiding needs every enemy unable to",
            )


def _sight_of(
    observer: TurnSubject, light: Any, o: HideObserver, invisible: bool
) -> bool:
    """Whether the enemy *observer* sees the hider: computed, else a
    creature's untyped senses leave it to *o*'s statement."""
    from afterworlds.pipeline.rpg import vision

    try:
        seen = vision.sees(
            observer,
            light=light,
            distance_ft=o.distance_ft,
            invisible=invisible,
            total_cover=o.cover == "total",
        ).sees
    except AdjudicationRefusal as refusal:
        # A creature's senses untyped: its sight is the GameMaster's.
        if not vision.stated_instead(observer, refusal):
            raise
        if o.sees is None:
            raise _refuse(
                RefusalKind.MISSING_STATE,
                "a creature's senses decide whether it can see the hider "
                "here and are not typed; state it (hide.observers[].sees)",
            ) from refusal
        return o.sees
    if o.sees is not None and o.sees != seen:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "hide.observers[].sees contradicts the enemy's sight from "
            "the light, its senses and the cover",
        )
    return seen


def _who(proposal: RollProposal, character: TurnCharacter) -> SubjectRef:
    """Who a ``hide`` hides: its creature, else the companion acting, else
    the hero."""
    sel = proposal.hide
    return (sel.hider if sel else None) or proposal.actor or _ref(character)


def check_map(
    proposal: RollProposal,
    character: TurnCharacter,
    subjects: Iterable[TurnSubject],
    placement: Any,
) -> None:
    """Refuse a hide's observer statement the scene's map contradicts
    (generic where a token is hidden): a stated cover more than the least
    the map's lines from that enemy screen (its best vantage), less than
    Total where every line is fully screened, or a stated distance the map
    measures otherwise. An open line is geometry only: it never proves
    sight into Darkness or fog."""
    sel = proposal.hide
    if sel is None or placement is None:
        return
    from afterworlds.mapper.geometry import sight_line
    from afterworlds.mapper.models import token_squares

    by_ref = {_ref(s): s for s in (character, *subjects)}
    hider = by_ref.get(_who(proposal, character))
    mine = placement.token(hider) if hider is not None else None
    for o in sel.observers:
        enemy = by_ref.get(o.enemy)
        theirs = placement.token(enemy) if enemy is not None else None
        if mine is None or theirs is None or hider is None or enemy is None:
            continue
        wrong: str | None = None
        lines = [
            sight_line(
                placement.snapshot, s, t, ignore=(mine.token_id, theirs.token_id)
            ).obstruction
            for s in token_squares(theirs)
            for t in token_squares(mine)
        ]
        if o.cover is not None and lines:
            least = min(_RANK[_MAP_COVER[x]] for x in lines)
            if _RANK[o.cover] > least or (least == _RANK["total"] != _RANK[o.cover]):
                wrong = "hide.observers[].cover does not match the scene's map"
        measured = placement.feet(hider, enemy)
        if o.distance_ft is not None and measured not in (None, o.distance_ft):
            wrong = (
                "hide.observers[].distance_ft does not match the scene's map "
                f"({measured} feet)"
            )
        if wrong is None:
            continue
        precise = AdjudicationRefusal(RefusalKind.INVALID_SELECTION, wrong)
        if not placement.hidden([hider, enemy]):
            raise precise
        from afterworlds.pipeline.rpg.aura_reach import _GENERIC

        raise AdjudicationRefusal(RefusalKind.INVALID_SELECTION, _GENERIC) from precise


_MAP_COVER = {
    "none": "none",
    "half": "half",
    "three_quarters": "three_quarters",
    "full": "total",
}


def _sense_reader(
    proposal: RollProposal,
    characters: Iterable[TurnSubject],
    hero: TurnCharacter,
    hiders: set[SubjectRef],
    *,
    prose: bool = False,
    distance_ft: int | None = None,
) -> Any:
    """Whether a subject (the hero, a companion, or a creature whose senses
    are typed) is one side of this attack, facing a same-Turn hider, with
    Blindsight or Truesight (ranged senses). With *prose*: instead, the first
    held prose sight source that sees the Invisible and could reach
    *distance_ft* (:func:`.vision.prose_sight`), or ``None``."""
    from afterworlds.pipeline.rpg import vision

    sel = proposal.weapon_attack or proposal.creature_attack
    assert sel is not None
    by = (
        proposal.creature_attack.attacker
        if proposal.creature_attack is not None
        else proposal.actor or _ref(hero)
    )
    for subject in characters:
        me = _ref(subject)
        facing = (by == me and sel.target in hiders) or (
            sel.target == me and by in hiders
        )
        if prose:
            held = vision.prose_sight(subject, distance_ft, sees_invisible=True)
            if facing and held:
                return held[0]
            continue
        senses = (
            [g.sense_record_key for g in subject.stored.state.senses or ()]
            if isinstance(subject, TurnCharacter)
            else [s for s, _ in vision.creature_senses(subject) or ()]
        )
        if facing and any(s in (vision.BLINDSIGHT, vision.TRUESIGHT) for s in senses):
            return True
    return False


def same_turn(
    proposal: RollProposal,
    earlier: Iterable[RollProposal],
    character: TurnCharacter,
    subjects: Iterable[TurnSubject] = (),
) -> None:
    """Refuse, before any die, an attack roll after a hide earlier this
    Turn that leaves unstated the sight it would turn on should the hide
    succeed (:func:`.attacks._conditions` asks only after the hide's die).
    A statement the hide's failure leaves unused is harmless; a hider
    already hidden is read as recorded."""
    hiders = {
        _who(p, character)
        for p in earlier
        if p.hide is not None and p.stop_hiding is None
    }
    attacker = proposal.actor or _ref(character)
    if not hiders:
        return
    from afterworlds.pipeline.rpg import vision

    # With vision typed a character observer's sight is computed from its
    # senses, a creature's from its typed printed senses (C29); an untyped
    # creature's, or any across fog, needs the GameMaster's statement.
    seeing = character.index is not None and vision.typed(character.index)
    read = {_ref(s): s for s in (character, *subjects)}
    weapon, creature = proposal.weapon_attack, proposal.creature_attack
    target = weapon or creature
    fog = target is not None and bool(target.through_heavily_obscured)

    def asked(observer: SubjectRef, stated: bool | None) -> bool:
        if stated is not None:
            return False
        if not seeing or fog:
            return True
        if observer.kind == "character":
            return False
        subject = read.get(observer)
        return subject is None or vision.creature_senses(subject) is None

    missing: str | None = None
    if weapon is not None:
        from afterworlds.pipeline.rpg import grapple_ops

        if not grapple_ops.live(proposal, character.index):
            if attacker in hiders and asked(weapon.target, weapon.target_sees_attacker):
                missing = "weapon_attack.target_sees_attacker"
            elif weapon.target in hiders and asked(
                attacker, weapon.attacker_sees_target
            ):
                missing = "weapon_attack.attacker_sees_target"
    if creature is not None:
        if creature.attacker in hiders and asked(
            creature.target, creature.target_sees_attacker
        ):
            missing = "creature_attack.target_sees_attacker"
        elif creature.target in hiders and asked(
            creature.attacker, creature.attacker_sees_target
        ):
            missing = "creature_attack.attacker_sees_target"
    op = "weapon_attack" if weapon is not None else "creature_attack"
    if seeing and target is not None and target.target in hiders:
        if target.target_at_aimed_location is False:
            # Refused on either branch of the hide's die, so here.
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                "an attack aimed where the unseen target isn't misses "
                "automatically, which play.combat/unseen_target leaves untyped; "
                "narrate the miss (no roll)",
            )
        by = read.get(creature.attacker if creature is not None else attacker)
        pinpointed = (
            target.target_on_shared_surface
            and by is not None
            and vision.tremor_typed(character.index)  # type: ignore[arg-type]
            and vision.locates(by, target.distance_ft)
        )
        if (
            missing is None
            and target.target_at_aimed_location is None
            and not pinpointed
        ):
            # Hidden, it is neither seen nor heard: the attack is aimed at a
            # location (unused should it be seen after all), unless the
            # attacker's Tremorsense pinpoints it.
            missing = f"{op}.target_at_aimed_location"
    held = (
        _sense_reader(
            proposal,
            (character, *subjects),
            character,
            hiders,
            prose=True,
            distance_ft=target.distance_ft,
        )
        if seeing and target is not None
        else None
    )
    if held:
        # Should the hide succeed, a held prose Truesight or Blindsight would
        # decide the sight after its die (vision.sees): refused here, first.
        raise vision.prose_sight_hold(held)
    if (
        missing is None
        and seeing
        and target is not None
        and target.distance_ft is None
        and _sense_reader(proposal, (character, *subjects), character, hiders)
    ):
        # Blindsight or Truesight would decide whether a hidden (Invisible)
        # subject is seen, and its range needs the distance.
        missing = f"{op}.distance_ft"
    if missing is not None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            "a hide earlier this turn may leave a subject of this attack hidden; "
            f"state {missing}",
        )


def _clear(subject: TurnSubject, instance: ConditionInstance) -> SheetEffect:
    return SheetEffect(
        target=instance.condition.value,
        operation="clear_condition",
        value_json=json.dumps({"instance_id": instance.instance_id}),
        subject_kind=_kind(subject),
        subject_id=subject.subject_id,
    )


def resolved(
    character: TurnSubject, outcome: str, total: int, hidden: bool = False
) -> tuple[SheetEffect, ...]:
    """A hide's effects after its check: on a success, the Invisible
    condition with *total* recorded (replacing an earlier hiding); none on a
    failure. A *hidden* roll's success stays backend-only, so the sheet
    doesn't reveal it."""
    if outcome != "success":
        return ()
    instance = ConditionInstance(
        instance_id=new_id(),
        condition=ConditionKind.INVISIBLE,
        visibility=(
            ConditionVisibility.HIDDEN if hidden else ConditionVisibility.VISIBLE
        ),
        source=GrantSource(record_key=HIDE, component_key=_HIDDEN),
        recorded_check_total=total,
    )
    return (
        *(_clear(character, c) for c in standing(character)),
        SheetEffect(
            target=ConditionKind.INVISIBLE.value,
            operation="apply_condition",
            value_json=instance.model_dump_json(exclude_none=True),
            subject_kind=_kind(character),
            subject_id=character.subject_id,
        ),
    )


def prepare_find(
    proposal: RollProposal,
    actor: TurnCharacter,
    subjects: Mapping[tuple[str, str], TurnSubject],
) -> tuple[TurnSubject, TurnSubject, ConditionInstance, Any]:
    """A search for a hidden subject, before any die: the seeker's Wisdom
    (Perception) check (:func:`.contests._participant`: a character's spends
    its Help, offers no Tactical Mind; a creature's printed) and the hider's
    recorded instance, or a typed refusal. One side is a creature, the
    other a character: an enemy finding a hidden character, or the acting
    character searching for a hidden creature."""
    from afterworlds.models.rpg import ContestParticipant
    from afterworlds.pipeline.rpg import contests
    from afterworlds.pipeline.rpg.capability import Operation

    sel = proposal.find
    assert sel is not None
    if sel.passive and proposal.visibility is not RollVisibility.HIDDEN:
        # A shown failure would tell the player that something hides.
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "a passive find is noticed or not without the player knowing: "
            "send it hidden",
        )
    everyone = {**subjects, _key(actor): actor}
    seeker = everyone.get((sel.seeker.kind, str(sel.seeker.subject_id)))
    hider = everyone.get((sel.hider.kind, str(sel.hider.subject_id)))
    if (
        seeker is None
        or hider is None
        or seeker.index is None
        or hider.index is None
        or isinstance(seeker, TurnCreature) == isinstance(hider, TurnCreature)
        or (isinstance(seeker, TurnCharacter) and seeker is not actor)
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "a find is an enemy creature seeking a hidden character, or the "
            "acting character seeking a hidden creature, both read here",
        )
    if not typed(hider.index):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{HIDE}: hiding is not typed under this binding; nothing was written",
        )
    held = standing(hider)
    if len(held) != 1 or held[0].recorded_check_total is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "the hider records no single hiding with its check total",
        )
    participant = ContestParticipant(
        subject=sel.seeker,
        ability="wisdom",
        skill="perception",
        roll_hidden=proposal.visibility is RollVisibility.HIDDEN,
    )
    check = contests._participant(  # noqa: SLF001 - the shared check procedure
        participant, actor, everyone, Operation.SEARCH, proposal.source_sight
    )
    from dataclasses import replace

    from afterworlds.pipeline.rpg import vision

    # #231 M2 everyday: what the seeker looks at (Lightly Obscured).
    unlit = vision.perception_sources(seeker, proposal.perception_sight)
    if unlit:
        check = replace(
            check, disadvantage_sources=(*check.disadvantage_sources, *unlit)
        )
    return seeker, hider, held[0], check


#: A find cites the Search action, never the hidden condition: a shown
#: search's request and record must not reveal that anything hides.
_SEARCH_SOURCE = "glossary.search/search_check"


def _roll_against(
    check: Any, dc: int, hidden: bool, dice: Any, source: str = SOURCE
) -> tuple[Any, int, Literal["success", "failure"]]:
    from afterworlds.models.enums import RollPurpose
    from afterworlds.pipeline.rpg.dice import RollRequest, request

    drawn = request(
        dice,
        check.expression,
        RollRequest(
            purpose=RollPurpose.SKILL_CHECK,
            roller=check.key,
            label=check.label("check"),
            modifiers=tuple((k, v, source) for k, v in check.breakdown.items()),
            source_refs=(source,),
            hidden=hidden,
        ),
    )
    total = drawn.chosen + check.modifier
    return drawn, total, "success" if total >= dc else "failure"


def _provenance(operation: str, check: Any) -> dict[str, object]:
    return {
        "operation": operation,
        "find" if operation == "search" else "hide": (
            _SEARCH_SOURCE if operation == "search" else SOURCE
        ),
        ("seeker" if operation == "search" else "hider"): check.ref.model_dump(
            mode="json"
        ),
        "breakdown": check.breakdown,
        "advantage_sources": list(check.advantage_sources),
        "disadvantage_sources": list(check.disadvantage_sources),
        "certificate": check.certificate.as_json(),
        "templates": check.templates,
    }


def creature_hide(
    proposal: RollProposal,
    actor: TurnCharacter,
    subjects: Mapping[tuple[str, str], TurnSubject],
    dice: Any,
) -> tuple[
    Any,
    int,
    int,
    Literal["success", "failure"],
    tuple[SheetEffect, ...],
    dict[str, object],
]:
    """A creature's Hide (:func:`prepare` judged it): its printed Dexterity
    (Stealth) check, rolled hidden against the fixed DC; on a success the
    Invisible condition, backend-only, with the total recorded. Returns the
    dice, total, DC, outcome, effects and provenance."""
    prepare(proposal, actor, subjects)
    hider = _hider(proposal, actor, subjects)
    assert hider.index is not None
    fact = check_fact(hider.index)
    assert fact is not None and fact.dc_value is not None
    check = _hider_check(proposal, actor, subjects)
    drawn, total, outcome = _roll_against(check, fact.dc_value, True, dice)
    return (
        drawn,
        total,
        fact.dc_value,
        outcome,
        resolved(hider, outcome, total, hidden=True),
        _provenance("hide", check),
    )


#: A passive find's dice: the established no-die shape (``expression ""``).
_NO_DIE = SimpleNamespace(expression="", raw_rolls=())


def passive_perception(check: Any) -> int:
    """The seeker's Passive Perception (``glossary.passive_perception``): 10
    plus its Wisdom (Perception) check modifier, the check's own typed inputs
    (a creature's printed Perception, else its Wisdom); +5 with Advantage,
    -5 with Disadvantage, neither with both. A Help is for a rolled check
    and is neither used nor spent."""
    from afterworlds.pipeline.rpg.everyday import HELP

    advantage = [s for s in check.advantage_sources if not s.startswith(HELP)]
    edge = bool(advantage) - bool(check.disadvantage_sources)
    return 10 + int(check.modifier) + 5 * edge


def find(
    proposal: RollProposal,
    actor: TurnCharacter,
    subjects: Mapping[tuple[str, str], TurnSubject],
    dice: Any,
) -> tuple[
    Any, int, Literal["success", "failure"], tuple[SheetEffect, ...], dict[str, object]
]:
    """The seeker's hidden check against the recorded total: the drawn dice,
    the total, the outcome, the effects (hiding ended on a success) and the
    provenance."""
    from afterworlds.pipeline.rpg import contests

    _, hider, held, check = prepare_find(proposal, actor, subjects)
    dc = held.recorded_check_total
    assert dc is not None
    assert proposal.find is not None
    if proposal.find.passive:
        total = passive_perception(check)
        outcome: Literal["success", "failure"] = "success" if total >= dc else "failure"
        return (
            _NO_DIE,
            total,
            outcome,
            end(hider) if outcome == "success" else (),
            {**_provenance("search", check), "passive": True},
        )
    drawn, total, outcome = _roll_against(
        check, dc, proposal.visibility is RollVisibility.HIDDEN, dice, _SEARCH_SOURCE
    )
    return (
        drawn,
        total,
        outcome,
        (*contests.spend_help(check), *(end(hider) if outcome == "success" else ())),
        _provenance("search", check),
    )


def end(hider: TurnSubject) -> tuple[SheetEffect, ...]:
    """Hiding ended: immediately after the hider's attack roll, or when an
    enemy finds it."""
    return tuple(_clear(hider, c) for c in standing(hider))
