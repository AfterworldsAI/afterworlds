"""The mechanical scene the GameMaster selects identities from — CRD Issue 15c.

The adjudication pass names subjects, held weapons, attack entries and
recovery instances by id; :func:`render` lists the ones that exist, so every
id a proposal can name is one code put in front of the GameMaster. It is a
GameMaster-only block of the adjudication request, after the shared stable
prefix (which it never changes), and is never given to the Writer.

It carries identities and the state selection needs (hit points, the
zero-HP lifecycle, conditions, the active turn); never a DC, an AC, a
modifier or a rolled recovery interval. Hidden conditions are listed and
labelled: hidden state is backend-visible (ADR-015 Decision 5) and the
adjudication pass is backend.
"""

from __future__ import annotations

import json
from typing import Any

from afterworlds.ingestion.mechanical.representation import (
    AmmunitionSupplyFact,
    CreatureAttackFact,
    CreatureSaveEffectFact,
    RecordKind,
)
from afterworlds.models.dnd5e_state import TurnCoordination
from afterworlds.pipeline.rpg import (
    aura_reach,
    burst,
    bystanders,
    created_turns,
    creature_clauses,
    creature_effects,
    encounters,
    fiend,
    prose_holds,
    specialty,
)
from afterworlds.pipeline.rpg.capability import TOOL_COMPONENTS, AdjudicationRefusal
from afterworlds.pipeline.rpg.defense import facts_of
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnCreature,
    TurnSubject,
)
from afterworlds.services.dnd5e_state.validation import species_open, species_options

__all__ = ["render"]


def _subject(subject: TurnSubject, acting: bool) -> dict[str, object]:
    state = subject.stored.state
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    out: dict[str, object] = {"kind": kind, "subject_id": str(subject.subject_id)}
    if isinstance(subject, TurnCreature):
        out["name"] = subject.stored.display_name
        out["template"] = state.template_record_key  # type: ignore[union-attr]
        # #231 M1: it can change the damage a creature it covers takes.
        shared = prose_holds.SHARED_DAMAGE.get(out["template"])  # type: ignore[call-overload]
        if shared is not None:
            out["damage_cover"] = shared[0]
        # #231 M1: its Reaction can change another's check or save (.burst).
        if burst.holds(subject):
            out["check_save_reaction"] = burst.ENTRY
        # #231 M1: its recorded origin makes it a mount whose riding the
        # GameMaster states as it enters and as its turns begin.
        if created_turns.ridable(subject):
            out["needs_riding"] = True
        # #231 M1: a roster trait changing another's turn start or roll
        # (prose_holds.check_covering), with its printed reach.
        reach = aura_reach.REACH.get(out["template"])  # type: ignore[call-overload]
        if reach is not None:
            marker = (
                "start_turn_aura"
                if out["template"] in prose_holds.START_TURN_AURAS
                else "aura_of_authority"
            )
            out[marker] = reach[0]
            out["aura_feet"] = reach[1]
        if subject.index is not None:
            facts = facts_of(subject.index, out["template"])  # type: ignore[arg-type]
            out["attack_entries"] = sorted(
                f.entry for f in facts if isinstance(f, CreatureAttackFact)
            )
            out["save_effect_entries"] = sorted(
                f.entry for f in facts if isinstance(f, CreatureSaveEffectFact)
            )
            enemy_only = sorted(
                f.entry
                for f in facts
                if isinstance(f, CreatureSaveEffectFact)
                and creature_effects.enemy_only(f)
            )
            if enemy_only:
                out["enemy_only_effects"] = enemy_only
            # Entries whose hit asks for a charge, or allows a follow-up.
            charges: dict[str, int] = {}
            follow_ups: dict[str, str] = {}
            for f in facts:
                if not isinstance(f, CreatureAttackFact):
                    continue
                try:
                    plan = creature_clauses.plan(subject, f)
                except AdjudicationRefusal:
                    continue
                charge = (
                    plan.charge_ft
                    if plan.charge_ft is not None
                    else creature_clauses.rider_charge_ft(f)
                )
                if charge is not None:
                    charges[f.entry] = charge
                if plan.follow_up is not None:
                    follow_ups[f.entry] = plan.follow_up
            if charges:
                out["charge_feet"] = charges
            if follow_ups:
                out["follow_up_attacks"] = follow_ups
            out["spent_uses"] = sorted(
                c.counter_id.rsplit("/", 1)[-1]
                for c in state.usage_counters or ()
                if c.expended
            )
            # A source-open Humanoid's species (bounded species input): the
            # recorded one, or the code-generated options to record from.
            key = subject.stored.state.template_record_key
            if species_open(subject.index, key):
                held = subject.stored.state.species
                binding = subject.index.binding
                current = held is not None and (
                    held.mechanical_projection_uuid,
                    held.override_set_uuid,
                ) == (binding.mechanical_projection_uuid, binding.override_set_uuid)
                out["species"] = (
                    held.species_record_key if held is not None and current else None
                )
                if not current:
                    out["species_options"] = list(species_options(subject.index))
    else:
        out["name"] = subject.stored.character_name
        out["acting"] = acting
        # CRD Issue 15d (#231): Primal Knowledge specialties, the subject in
        # the Sojourner's own words; a JSON string here, never an instruction.
        out["specialties"] = list(specialty.specialties(subject))
        # It can change other creatures' saves (an aura, Improve Fate).
        out["save_aura"] = bool(bystanders.aura_holders([subject]))
        # #231 M2 (K-10): an open companion's next level and the keys of
        # every choice it takes, for companion_advance; absent when it has
        # not the Experience Points (or its sheet is not in order).
        if subject.zero_hit_point_treatment is not None and subject.index is not None:
            from afterworlds.services.companions import (
                completion_offers,
                level_offers,
                recorded_choices,
            )

            offers = level_offers(subject.index, state)
            if offers:
                out["next_level"] = offers
            # What its stored sheet leaves open (a base AC never chosen, a
            # class language now typed), for companion_advance's completion;
            # apart from it, choices already recorded with their legal values
            # (optional: a recorded choice stands).
            from afterworlds.services.dnd5e_state.errors import StateServiceError

            try:
                completing = completion_offers(subject.index, state)
                recorded = recorded_choices(subject.index, state)
            except (AdjudicationRefusal, StateServiceError):
                # An unreadable sheet lists nothing; a completion still refuses
                # it by name.
                completing, recorded = {}, {}
            if completing:
                out["sheet_completion"] = completing
            if recorded:
                out["recorded_choices"] = recorded
        # #231 M1: a drop it is near or makes can give it Temporary Hit
        # Points (Dark One's Blessing, or a sheet that could hold it).
        try:
            rewarded = fiend.holds(subject) or fiend.may_hold(subject)
        except AdjudicationRefusal:
            rewarded = True  # an unreadable sheet: the fields cost nothing
        if rewarded:
            out["drop_reward"] = True
        out["weapons"] = [
            {"item_id": str(i.item_id), "record": i.record_key, "equipped": i.equipped}
            for i in subject.items
            if i.record_key.startswith("equipment.weapons.")
        ]
        # #231 M2 gear: held armor and Shields, worn or not, for don_doff.
        # Record keys and the worn flag only, never an Armor Class.
        armor = [
            {"item_id": str(i.item_id), "record": i.record_key, "worn": i.equipped}
            for i in subject.items
            if i.record_key.startswith("equipment.armor.")
        ]
        if armor:
            out["armor"] = armor
        # #231 M2 gear: held adventuring gear, for a check's aid_item_id.
        gear = [
            {
                "item_id": str(i.item_id),
                "item": f"{i.record_key}/{i.component_key}",
                "quantity": i.quantity,
            }
            for i in subject.items
            if i.record_key.startswith("equipment.adventuring_gear")
        ]
        if gear:
            out["gear"] = gear
        from afterworlds.pipeline.rpg import channel_divinity, light  # #231 M2

        if lit := light.shown(subject) + channel_divinity.shown(subject):
            out["light"] = lit
        # Held tools, with a Gaming Set's or Musical Instrument's kind.
        out["tools"] = [
            {"tool": f"{i.record_key}/{i.component_key}", "kind": i.tool_variant}
            for i in subject.items
            if (i.record_key, i.component_key) in TOOL_COMPONENTS
        ]
        # Held ammunition (C7 typed supply), with how many are left.
        if subject.index is not None:
            out["ammunition"] = [
                {
                    "item_id": str(i.item_id),
                    "record": i.record_key,
                    "quantity": i.quantity,
                }
                for i in subject.items
                if any(
                    isinstance(f, AmmunitionSupplyFact)
                    for f in facts_of(subject.index, i.record_key)
                )
            ]
    hp = state.hit_points
    if hp is not None:
        out["hit_points"] = {
            "current": hp.current,
            "maximum": hp.maximum,
            "temporary": hp.temporary,
        }
    death = state.death_state
    if death is not None:
        out["zero_hp"] = (
            "dead"
            if death.dead
            else (
                "stable"
                if death.stable
                else "dying" if hp is not None and hp.current == 0 else None
            )
        )
        if death.stable_recovery is not None:
            out["stable_recovery_instance_id"] = death.stable_recovery.instance_id
    from afterworlds.pipeline.rpg import burning, hazards, thrown  # #231 M2 gear

    if burning.burning(subject) is not None:
        out["burning"] = True
    if (oil := thrown.oiled(subject)) is not None:
        out["oiled"] = oil[0].instance_id  # its drying is attested by this id
    if hazards.speed_zero(subject):
        out["speed_zero_until_its_next_turn"] = True
    if placed := hazards.shown(subject):
        out["hazards_placed"] = placed  # instance ids to name; no squares
    out["conditions"] = [
        {
            "instance_id": c.instance_id,
            "condition": c.condition.value,
            "visibility": c.visibility.value,
            "source": (
                f"{c.source.record_key}/{c.source.component_key or '-'}"
                if c.source is not None
                else None
            ),
            # #231 M2: an attested-timed one (Poison), for its end_turn's
            # attestation of the total since it was applied.
            **(
                {"elapsed_seconds": c.elapsed_seconds}
                if getattr(c, "elapsed_seconds", None) is not None
                else {}
            ),
        }
        for c in state.conditions or ()
    ]
    # A standing Rage, for the GameMaster's elapsed-time attestation.
    raging = [
        {"instance_id": e.instance_id, "elapsed_seconds": e.elapsed_seconds}
        for e in state.active_effects or ()
        if (e.source.record_key, e.source.component_key)
        == ("classes.barbarian.rage", "rage")
    ]
    if raging:
        out["rage"] = raging
    # #231 M2 gear: a change of armor in progress, for the GameMaster's
    # attestation of the time spent on it (``don_doff`` ``elapsed``).
    changing = [
        {
            "instance_id": e.instance_id,
            "item_id": str(e.item_id),
            "elapsed_seconds": e.elapsed_seconds,
        }
        for e in state.active_effects or ()
        if (e.source.record_key, e.source.component_key)
        == ("equipment.armor.category", "category")
    ]
    if changing:
        out["armor_change"] = changing
    # #231 M2 gear: the item_grant keys already received (each once only).
    granted = getattr(state, "item_grants", None)
    if granted:
        out["item_grant_keys"] = [g.grant_key for g in granted]
    bought = getattr(state, "purchases", None)
    if bought:
        out["purchase_keys"] = [p.purchase_key for p in bought]
    purse = getattr(state, "currency", None)
    if purse:
        out["currency"] = {str(k): v for k, v in purse.items()}
    # The rests last finished, for a rest's once-only id and Long Rest timing.
    anchors = getattr(state, "rest_anchors", None)
    if anchors is not None:
        out["rests"] = anchors.model_dump(exclude_none=True)
    return out


def _encounter(coordination: TurnCoordination | None) -> dict[str, Any] | None:
    """The tracked encounter (issue #211 M2): the Initiative order, the round,
    whose turn is next and, when any is held, each readied action (M2c)."""
    encounter = coordination.encounter if coordination is not None else None
    if encounter is None:
        return None
    out: dict[str, Any] = {
        "order": [
            {
                "kind": e.subject.kind,
                "subject_id": str(e.subject.subject_id),
                "initiative": e.total,
            }
            for e in encounter.order
        ],
        "round": encounter.round,
        "next": {
            "kind": encounter.next_subject.kind,
            "subject_id": str(encounter.next_subject.subject_id),
        },
    }
    if encounter.readied:
        out["readied"] = [r.model_dump(mode="json") for r in encounter.readied]
    if encounter.sunlight:
        # CRD Issue 15d: each sunlight finding an entry or a later roll
        # settled, for a roll in the same circumstances to name
        # (``established``).
        out["sunlight"] = [f.model_dump(mode="json") for f in encounter.sunlight]
    return out


def _sunlight_stat_blocks(index: AuthorityIndex) -> list[str]:
    return sorted(
        key
        for key in index.records
        if index.kind(key) is RecordKind.CREATURE
        and encounters.sunlight_bearing(index, key)
    )


def render(
    actor: TurnCharacter,
    others: list[TurnSubject],
    coordination: TurnCoordination | None,
) -> str:
    """The GameMaster-only scene block: subjects (the acting character first),
    and whose turn is active."""
    active = coordination.active if coordination is not None else None
    scene = {
        "subjects": [_subject(actor, True)]
        + [
            _subject(s, False)
            for s in others
            if not (isinstance(s, TurnCharacter) and s.subject_id == actor.subject_id)
        ],
        "active_turn": (
            {
                "kind": active.subject.kind,
                "subject_id": str(active.subject.subject_id),
                # What this turn has already spent (actions, once-per-turn uses).
                "spent": (
                    [u.key for u in coordination.uses]
                    if coordination is not None
                    else []
                ),
            }
            if active is not None
            else None
        ),
        "encounter": _encounter(coordination),
        # CRD Issue 15d: the stat blocks a combatant with no instance yet
        # (a start_encounter or join_encounter newcomer) may name.
        "stat_blocks": (
            sorted(
                key
                for key in actor.index.records
                if actor.index.kind(key) is RecordKind.CREATURE
            )
            if actor.index is not None
            else []
        ),
        # Those of them that roll Initiative differently in sunlight: such a
        # combatant's entry needs an encounter.sunlight call.
        "sunlight_stat_blocks": (
            _sunlight_stat_blocks(actor.index) if actor.index is not None else []
        ),
    }
    return (
        "Mechanical scene (GameMaster only; name ids only from here):\n"
        + json.dumps(scene, sort_keys=True)
    )
