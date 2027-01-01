"""The everyday actions — #231 M2 (``.claude-pr/m2-everyday/progress.md``).

* **Help** (``glossary.help/assistance``, ``rules-glossary.md``:860-863), the
  attack option (``assist_attack_roll``): the helper distracts an enemy within
  5 feet; the next attack roll by one of its allies against that enemy has
  Advantage, until the start of the helper's next turn. Recorded on the enemy
  as an active effect (``caster`` the helper, ``targets`` the allies the
  GameMaster identified: code derives no allegiance), ended at that turn edge
  by :func:`.mastery.expiring` and spent by the first such weapon attack roll,
  hit or miss (:func:`help_effects`). It changes no other roll, so it is not
  an unexecuted effect (:data:`.mastery.EXECUTED_ELSEWHERE`).
* Help's ability-check option (``assist_ability_check``) executes once C28
  limits its Advantage to the helper's chosen skill or tool proficiency
  (``fact_qualifiers``); C27 states no limit and refuses it by name. Recorded
  on the one ally and spent by its next check with that skill or tool
  (:func:`check_help`). Help's first aid is ``stabilize``.
* **Bonus Action grants** (C28 ``bonus_action_grant``: Cunning Action,
  Adrenaline Rush): :func:`bonus_action_grants` reads them for the movement
  path; under C27 none is typed.

Dodge is :mod:`.dodge`. Hide stays out of the roster: its precondition
(Heavily Obscured or behind Three-Quarters or Total Cover) is untyped in C28.
"""

from __future__ import annotations

import json
from typing import Any

from afterworlds.ingestion.mechanical.representation import (
    AdvantageFact,
    EffectDurationFact,
    Skill,
)
from afterworlds.models.dnd5e_state import (
    ActiveEffect,
    Dnd5eCharacterState,
    EffectEnd,
    GrantSource,
    OptionChoice,
    RecordChoice,
    TurnBoundEnd,
    TurnCoordination,
    VocabularyChoice,
)
from afterworlds.models.rpg import RollProposal, SheetEffect
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
    certify,
    certify_template,
)
from afterworlds.pipeline.rpg.ids import new_id
from afterworlds.pipeline.rpg.mastery import reference
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnCreature,
    TurnSubject,
)

__all__ = [
    "BONUS_ACTION_GRANTERS",
    "HELP",
    "bonus_action_grants",
    "check_help",
    "check_map",
    "help_effects",
    "spend_check_help",
    "take_help",
]

HELP = "glossary.help"
_ASSISTANCE = "assistance"
_ATTACK_OPTION = "assist_attack_roll"
_CHECK_OPTION = "assist_ability_check"
_CHOSEN = "roll_with_helpers_chosen_proficiency"
#: Tools proficient by kind (``grants.tool_proficiency``).
_KINDED_TOOLS = frozenset({"gaming_set", "musical_instrument"})
#: The features C28 types as letting an action be taken as a Bonus Action.
BONUS_ACTION_GRANTERS: tuple[tuple[str, str], ...] = (
    ("classes.rogue.cunning_action", "cunning_action"),
    ("character_origins.orc", "adrenaline_rush"),
    # Patient Defense's and Step of the Wind's free halves (Disengage; Dash).
    ("classes.monk.monks_focus", "patient_defense"),
    ("classes.monk.monks_focus", "step_of_the_wind"),
)


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


def check_map(
    proposal: RollProposal,
    hero: TurnSubject,
    subjects: Any,
    placement: Any,
) -> None:
    """Refuse, before anything is written, a Help ``enemy_within_5_feet``
    the scene's map contradicts (#211: the map reports geometry, Sojourn
    decides): helper and enemy both placed precisely, farther than 5 feet
    apart. A coarse, stale or missing placement leaves the GameMaster's
    statement standing; a hidden token's refusal reveals nothing."""
    selection = proposal.help
    if (
        placement is None
        or selection is None
        or selection.enemy is None
        or not selection.enemy_within_5_feet
    ):
        return
    from afterworlds.pipeline.rpg.aura_reach import token_ref

    by_ref = {token_ref(s): s for s in (hero, *subjects)}
    actor = proposal.actor
    helper = by_ref.get(
        token_ref(hero) if actor is None else f"{actor.kind}:{actor.subject_id}"
    )
    enemy = by_ref.get(f"{selection.enemy.kind}:{selection.enemy.subject_id}")
    if helper is None or enemy is None:
        return
    feet = placement.feet(helper, enemy)
    if feet is None or feet <= 5:
        return
    precise = _refuse(
        RefusalKind.INVALID_SELECTION,
        f"help.enemy_within_5_feet: the scene's map places the enemy {feet} feet "
        "from the helper; Help distracts an enemy within 5 feet",
    )
    if not placement.hidden([helper, enemy]):
        raise precise
    raise _refuse(
        RefusalKind.INVALID_SELECTION, "this action can't be resolved here yet"
    ) from precise


def _typed_option(
    index: AuthorityIndex, key: str, context: str, qualifier: str | None
) -> tuple[AdvantageFact, EffectDurationFact] | None:
    """A Help option as typed: (its Advantage, its duration), each the one
    fact of its family on the option; the Advantage limited by exactly
    *qualifier* (``None``: unlimited); else ``None``."""
    record = index.record(HELP)
    if record is None:
        return None
    options = [
        o
        for c in record.components
        if c.semantic_key == _ASSISTANCE
        for o in c.options
        if o.semantic_key == key
    ]
    if len(options) != 1:
        return None
    facts = list(options[0].facts)
    adv = [f for f in facts if isinstance(f.fact, AdvantageFact)]
    end = [f.fact for f in facts if isinstance(f.fact, EffectDurationFact)]
    if len(adv) != 1 or len(end) != 1 or len(facts) != 2:
        return None
    a, d = adv[0].fact, end[0]
    assert isinstance(a, AdvantageFact)
    when = adv[0].qualifier.applies_when if adv[0].qualifier is not None else None
    limited = (
        when is None
        if qualifier is None
        else when is not None
        and str(when.kind) == qualifier
        and not when.negated
        and getattr(when, "perception", None) is None
    )
    if (
        not limited
        or str(a.state) != "advantage"
        or str(a.roll.actor) != "ally"
        or str(a.roll.context) != context
        or str(getattr(a, "use_limit", "")) != "next_qualifying_roll"
        or tuple(getattr(a, "requires_proficiencies", ()) or ())
        or str(d.until) != "start_of_turn"
        or str(d.whose) != "subject"
    ):
        return None
    return a, d


def _attack_option(
    index: AuthorityIndex,
) -> tuple[AdvantageFact, EffectDurationFact] | None:
    """Help's typed attack option (C27)."""
    return _typed_option(index, _ATTACK_OPTION, "attack_roll", None)


def _check_option(
    index: AuthorityIndex,
) -> tuple[AdvantageFact, EffectDurationFact] | None:
    """Help's ability-check option, executable once its Advantage is limited
    to a check with the helper's chosen proficiency (C28 ``fact_qualifiers``,
    ``rules-glossary.md``:860-861); C27 states no such limit."""
    return _typed_option(index, _CHECK_OPTION, "ability_check", _CHOSEN)


def _subject(
    ref: Any,
    character: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> TurnSubject | None:
    if ref.kind == "character" and ref.subject_id == character.subject_id:
        return character
    return subjects.get((ref.kind, str(ref.subject_id)))


def take_help(
    proposal: RollProposal,
    character: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    coordination: TurnCoordination | None,
) -> tuple[tuple[SheetEffect, ...], str]:
    """The ``help`` operation: the acting character takes the Help action's
    attack option. Pure: every refusal comes before any effect. Its action
    and the turn are the economy's (:func:`.economy.costs`)."""
    from afterworlds.pipeline.rpg.conditions import cannot_act

    sel = proposal.help
    if sel is None:
        raise _refuse(RefusalKind.INVALID_SELECTION, "help names no option")
    others = [
        n
        for n in (
            "weapon_attack",
            "creature_attack",
            "creature_save_effect",
            "contest",
            "encounter",
            "creature_move",
            "ready",
            "subject",
            "rage",
            "rest_step",
            "healing_item_id",
            "recipient_within",
            "utilize_as",
            "hit_defense",
            "grapple_end",
        )
        if getattr(proposal, n, None) is not None
    ]
    if others or proposal.reaction_to is not None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"help names its option only, not: {', '.join(others) or 'reaction_to'}",
        )
    index = character.index
    if index is None:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY, "the character's binding was not resolved"
        )
    certificate = certify(Operation.HELP, index)
    if sel.option == "ability_check":
        return _take_check_help(sel, character, subjects, coordination, certificate)
    if sel.skill is not None or sel.tool is not None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "help's attack option names no skill or tool",
        )
    typed = _attack_option(index)
    if typed is None:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{HELP}/{_ASSISTANCE} types no attack-roll assistance under this "
            "binding; nothing was written",
        )
    blocked = cannot_act(character)
    if blocked:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, f"the helper cannot act ({blocked})"
        )
    if sel.enemy is None or sel.enemy.kind != "creature":
        # shortcut: only a GameMaster creature is helped against; a character
        # enemy waits on a character-target consumer (none needed yet).
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "help's attack option names the enemy, a creature the GameMaster runs",
        )
    enemy = subjects.get(("creature", str(sel.enemy.subject_id)))
    if not isinstance(enemy, TurnCreature):
        raise _refuse(RefusalKind.MISSING_STATE, "the enemy was not read")
    if sel.enemy_within_5_feet is not True:
        # shortcut: the GameMaster's statement, as a melee attack's
        # target_within_5_feet; the map check is the scene's (#211).
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "the Help action distracts an enemy within 5 feet of the helper",
        )
    helper = reference(character)
    allies = []
    for ref in sel.allies:
        ally = _subject(ref, character, subjects)
        if ref.kind != "character" or not isinstance(ally, TurnCharacter):
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "help's allies are characters the turn read (the Sojourner's "
                "hero or a classed companion)",
            )
        if reference(ally) == helper:
            raise _refuse(
                RefusalKind.INVALID_SELECTION, "the helper is not its own ally"
            )
        allies.append(reference(ally))
    if not allies or len(set(allies)) != len(allies):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "help names each ally who could make the helped attack once",
        )
    if state_effects(enemy) is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the enemy records no active effects")
    effect = ActiveEffect(
        instance_id=new_id(),
        source=GrantSource(record_key=HELP, component_key=_ASSISTANCE),
        concentration=False,
        caster=helper,
        targets=tuple(allies),
        ends=_until_helpers_turn(helper, coordination),
    )
    provenance = {
        "operation": Operation.HELP.value,
        "certificate": certificate.as_json(),
        "option": _ATTACK_OPTION,
        "helper": helper.model_dump(mode="json"),
        "enemy": reference(enemy).model_dump(mode="json"),
        "allies": [a.model_dump(mode="json") for a in allies],
        "instance_id": effect.instance_id,
    }
    return (
        (
            SheetEffect(
                target="help",
                operation="apply_effect",
                value_json=effect.model_dump_json(),
                subject_kind="creature",
                subject_id=enemy.subject_id,
            ),
        ),
        json.dumps(provenance, sort_keys=True),
    )


def _until_helpers_turn(
    helper: Any, coordination: TurnCoordination | None
) -> EffectEnd:
    active = coordination.active if coordination is not None else None
    return EffectEnd(
        kind="special",  # type: ignore[arg-type]
        turn=TurnBoundEnd(
            boundary="start",
            of=helper,
            created_in_turn=(
                active.instance
                if active is not None and active.subject == helper
                else None
            ),
        ),
    )


def _chosen_proficiency(
    sel: Any, character: TurnCharacter, index: AuthorityIndex
) -> VocabularyChoice | RecordChoice:
    """The helper's chosen skill or tool proficiency, as the effect's
    selection; refused unless the helper holds it."""
    from afterworlds.pipeline.rpg.capability import TOOL_COMPONENTS
    from afterworlds.pipeline.rpg.proficiency_legality import (
        skill_proficiency,
        tool_proficiency,
    )

    state = character.stored.state
    if (sel.skill is None) == (sel.tool is None):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "help's ability-check option names one of the helper's skill or "
            "tool proficiencies: a skill or a tool",
        )
    if sel.skill is not None:
        try:
            skill = Skill(sel.skill)
        except ValueError:
            raise _refuse(
                RefusalKind.INVALID_SELECTION, f"{sel.skill!r} is not a skill"
            ) from None
        if not skill_proficiency(index, state, skill)[0]:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"the helper is not proficient in {skill.value}",
            )
        return VocabularyChoice(vocabulary="skill", value=skill.value)
    record, _, component = sel.tool.partition("/")
    if (record, component) not in TOOL_COMPONENTS:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{sel.tool!r} is not a tool of the Tools catalogue",
        )
    if record != f"equipment.tools.{component}" or component in _KINDED_TOOLS:
        # shortcut: an effect selection names a record only, so a tool sharing
        # ``equipment.tools`` or proficient by kind can't be named on it yet;
        # widen the selection model when one is needed.
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"helping a check with {sel.tool} can't be recorded yet; nothing "
            "was written",
        )
    if not tool_proficiency(index, state, record, component):
        raise _refuse(
            RefusalKind.INVALID_SELECTION, f"the helper is not proficient with {record}"
        )
    return RecordChoice(record_key=record)


def _take_check_help(
    sel: Any,
    character: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    coordination: TurnCoordination | None,
    certificate: Any,
) -> tuple[tuple[SheetEffect, ...], str]:
    """Help's ability-check option (C28): one ally near enough to assist
    has Advantage on its next check with the helper's chosen skill or tool,
    until the start of the helper's next turn. Recorded on the ally;
    spent by that check (:func:`check_help`). Nearness is the GameMaster's
    (the source gives it final say)."""
    from afterworlds.pipeline.rpg.conditions import cannot_act

    index = character.index
    assert index is not None
    if _check_option(index) is None:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{HELP}/{_ASSISTANCE}: helping an ability check is limited to a "
            "check using the helper's chosen skill or tool proficiency, which "
            "this binding does not type; nothing was written",
        )
    if sel.enemy is not None or sel.enemy_within_5_feet is not None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "help's ability-check option names no enemy",
        )
    blocked = cannot_act(character)
    if blocked:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, f"the helper cannot act ({blocked})"
        )
    chosen = _chosen_proficiency(sel, character, index)
    if len(sel.allies) != 1 or sel.allies[0].kind != "character":
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "help's ability-check option names one ally, a character the turn read",
        )
    ally = _subject(sel.allies[0], character, subjects)
    helper = reference(character)
    if not isinstance(ally, TurnCharacter):
        raise _refuse(RefusalKind.MISSING_STATE, "the ally was not read")
    if reference(ally) == helper:
        raise _refuse(RefusalKind.INVALID_SELECTION, "the helper is not its own ally")
    if state_effects(ally) is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the ally records no active effects")
    effect = ActiveEffect(
        instance_id=new_id(),
        source=GrantSource(record_key=HELP, component_key=_ASSISTANCE),
        concentration=False,
        caster=helper,
        targets=(reference(ally),),
        selections=(OptionChoice(option_key=_CHECK_OPTION), chosen),
        ends=_until_helpers_turn(helper, coordination),
    )
    provenance = {
        "operation": Operation.HELP.value,
        "certificate": certificate.as_json(),
        "option": _CHECK_OPTION,
        "helper": helper.model_dump(mode="json"),
        "ally": reference(ally).model_dump(mode="json"),
        "proficiency": chosen.model_dump(mode="json"),
        "instance_id": effect.instance_id,
    }
    return (
        (
            SheetEffect(
                target="help",
                operation="apply_effect",
                value_json=effect.model_dump_json(),
                subject_kind="character",
                subject_id=ally.subject_id,
            ),
        ),
        json.dumps(provenance, sort_keys=True),
    )


def _helps_check(effect: ActiveEffect) -> bool:
    return any(
        isinstance(s, OptionChoice) and s.option_key == _CHECK_OPTION
        for s in effect.selections or ()
    )


def check_help(
    character: TurnCharacter, skill: Skill | None, tool: tuple[str, str] | None
) -> tuple[str, str] | None:
    """A Help recorded on *character* that gives its check with *skill* or
    *tool* Advantage: (its source, the instance the check spends); one per
    check. ``None`` when none applies."""
    me = reference(character)
    for effect in character.stored.state.active_effects or ():
        if effect.source.record_key != HELP or not _helps_check(effect):
            continue
        if me not in (effect.targets or ()):
            continue
        hit = any(
            (
                isinstance(s, VocabularyChoice)
                and skill is not None
                and s.value == skill.value
            )
            or (
                isinstance(s, RecordChoice)
                and tool is not None
                and tool == (s.record_key, s.record_key.rpartition(".")[2])
            )
            for s in effect.selections or ()
        )
        if not hit:
            continue
        if character.index is None or _check_option(character.index) is None:
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"the character's {HELP} can change this check and is not typed "
                "under its binding",
            )
        return f"{HELP}/{_ASSISTANCE}", effect.instance_id
    return None


def spend_check_help(
    subject_id: Any, instance_id: str | None
) -> tuple[SheetEffect, ...]:
    """The effect ending a Help a check used (:func:`check_help`)."""
    if instance_id is None:
        return ()
    return (
        SheetEffect(
            target="help",
            operation="end_effect",
            value_json=json.dumps({"instance_id": instance_id}),
            subject_kind="character",
            subject_id=subject_id,
        ),
    )


def state_effects(subject: TurnSubject) -> tuple[ActiveEffect, ...] | None:
    return subject.stored.state.active_effects


def help_effects(
    attacker: TurnSubject, target: TurnSubject
) -> tuple[list[str], list[SheetEffect], dict[str, Any] | None]:
    """The Advantage a Help recorded on *target* gives *attacker*'s attack
    roll, the effect that spends it, and the Help's certificate; nothing when
    the attacker is not one of its allies (the helper's own attack among
    them). One Help is spent per roll: two helps on one enemy are two rolls'."""
    me = reference(attacker)
    for effect in target.stored.state.active_effects or ():
        if effect.source.record_key != HELP or me not in (effect.targets or ()):
            continue
        if _helps_check(effect):
            continue  # helps a check, not this attack
        index = attacker.index
        if index is None or _attack_option(index) is None:
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"the target's {HELP} can change this attack and is not typed "
                "under the attacker's binding",
            )
        spent = SheetEffect(
            target="help",
            operation="end_effect",
            value_json=json.dumps({"instance_id": effect.instance_id}),
            subject_kind=(
                "creature" if isinstance(target, TurnCreature) else "character"
            ),
            subject_id=target.subject_id,
        )
        certificate = certify(Operation.HELP, index).as_json()
        return (
            [f"{HELP}/{_ASSISTANCE}"],
            [spent],
            {
                "instance_id": effect.instance_id,
                "certificate": certificate,
            },
        )
    return [], [], None


def bonus_action_grants(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> dict[str, frozenset[str]]:
    """Each action record a gained feature lets the holder take as a Bonus
    Action, by the feature: C28's ``bonus_action_grant`` with no ``while``
    gate (Cunning Action: Dash, Disengage, Hide; Adrenaline Rush: Dash).
    Empty under C27, which types neither. Read by the movement path (Dash,
    Disengage) and by Hide's pricing (:mod:`.economy`)."""
    from afterworlds.ingestion.mechanical.representation import BonusActionGrantFact
    from afterworlds.pipeline.rpg.martial import class_level
    from afterworlds.pipeline.rpg.recovery import typed_facts

    out: dict[str, frozenset[str]] = {}
    species = state.species.record_key if state.species is not None else None
    for record, component in BONUS_ACTION_GRANTERS:
        gained = (
            species == record
            if record.startswith("character_origins.")
            else class_level(index, state, record) is not None
        )
        if not gained:
            continue
        found = typed_facts(index, record, component, BonusActionGrantFact)
        if len(found) != 1 or getattr(found[0], "while_gate", None) is not None:
            continue
        certify_template(index, record)  # an override refuses it here
        # One record may grant through two components (Monk's Focus).
        out[record] = out.get(record, frozenset()) | {str(g) for g in found[0].grants}
    return out
