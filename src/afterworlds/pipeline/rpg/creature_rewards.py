"""CRD Issue 15d (C16, #231 policy B): the printed Experience Points of one
creature defeated in an encounter (``monsters.md`` "Experience Points": *"XP
is awarded for defeating the monster in combat or otherwise neutralizing
it"*, the Game Master awarding it). :mod:`.encounter_rewards` names the
encounter, pools these and shares them; this module proves and prices one.

The value is the stat block's, never an amount the GameMaster states. A
defeat is proved only when every one of these holds:

* the creature is this story's, under a current binding, and this defeat
  has not been paid for (keyed by the creature and the occurrence, whichever
  settlement claimed it): a creature already paid for is paid again only as
  a renewed threat, see :func:`creature_reward`;
* ``killed``: it is dead now, and every delivered record whose own effects
  set its ``death_state`` dead ran within the encounter (the encounter
  bound to it when it was resolved; a record older than that binding, only
  by delivering Turns strictly inside its start and end Turns): a
  ``rpg_roll_audit`` row of a Turn resolved without a sequence, or a record
  on the event ledger of a *completed* action-resolution sequence. Whoever
  caused it (the character, a companion, another creature) and the roll's
  visibility are recorded, not conditions (Owner decision, #231). A sequence
  still awaiting the Sojourner or its narration is provisional and never
  evidence;
* ``neutralized``: it is alive, and the GameMaster determined the threat was
  neutralized under the SRD (a knockout, a surrender, a capture); that
  determination is the GameMaster's, kept with its rationale for review;
* the creature's template under its current binding is the one any death
  record certified (same digest), is reviewed for this reward
  (:data:`REVIEWED_TEMPLATES`), and states exactly one printed value with no
  in-lair alternative (the SRD defines no lair: held).

:data:`REVIEWED_TEMPLATES` is generated, not chosen: the 259 of the 336 C16
creature profiles screened for traits that change their death, their Hit
Points or attacks against them, and found to have none, with an unambiguous
printed value. The other 77 are held, each for a reason the pinned SRD
snapshot or its C16 fact shows (a lair value, 0 XP, the Archmage's printed
value disagreeing with its CR, a trait that replaces or conditions death,
revives it, changes its Hit Points where the engine does not, or is an
always-on defense the attack path did not read when screened, or a death
that triggers an effect the kill does not execute). Optional reactions are
not held. ``tests/pipeline/rpg/test_creature_reward_family.py`` regenerates
the list from the C16 oracle and the snapshot and pins both.

The screening is C16's and historical; a hold is lifted only by a separate
review of the 77, never by a later engine change alone. One such change: the
Invisible Stalker was held because the attack path did not read its
standing Invisible. Since C29 types creature senses (#231 M2), an attack on
it reads that sight and resolves correctly (Disadvantage for an attacker who
can't see it), but it is not reclassified for this reward, so a kill of it
still pays nothing
(``tests/ingestion/mechanical/test_creature_reward_family_on_published_release.py``,
``test_a_held_template_kill_pays_nothing[unapplied_defense]``).

Every refusal is the same fixed text (:data:`REFUSAL`), naming no creature,
so a claim on a creature the Sojourner never saw reveals nothing about it.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Session

from afterworlds.ingestion.mechanical.representation import (
    CreatureExperiencePointsFact,
)
from afterworlds.models.enums import ActionResolutionStatus
from afterworlds.models.rpg import ResolvedAdjudicationRecord, SheetEffect
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, certify_template
from afterworlds.pipeline.rpg.defense import facts_of

if TYPE_CHECKING:
    from afterworlds.services.dnd5e_state.authority import AuthorityIndex

#: Creature templates reviewed against the SRD text for this reward: an
#: ordinary death at 0 Hit Points (no trait that revives, delays or replaces
#: it, and no Hit Point change the engine skips) and one printed value. A
#: template outside it is refused, so a successor's new template or an
#: unreviewed lifecycle trait is never paid early.
REVIEWED_TEMPLATES: frozenset[str] = frozenset(
    {
        "animals.allosaurus",
        "animals.ankylosaurus",
        "animals.ape",
        "animals.archelon",
        "animals.baboon",
        "animals.badger",
        "animals.bat",
        "animals.black_bear",
        "animals.blood_hawk",
        "animals.boar",
        "animals.brown_bear",
        "animals.camel",
        "animals.cat",
        "animals.constrictor_snake",
        "animals.crab",
        "animals.crocodile",
        "animals.deer",
        "animals.dire_wolf",
        "animals.draft_horse",
        "animals.eagle",
        "animals.elephant",
        "animals.elk",
        "animals.flying_snake",
        "animals.frog",
        "animals.giant_ape",
        "animals.giant_badger",
        "animals.giant_bat",
        "animals.giant_boar",
        "animals.giant_centipede",
        "animals.giant_constrictor_snake",
        "animals.giant_crab",
        "animals.giant_crocodile",
        "animals.giant_eagle",
        "animals.giant_elk",
        "animals.giant_fire_beetle",
        "animals.giant_frog",
        "animals.giant_goat",
        "animals.giant_hyena",
        "animals.giant_lizard",
        "animals.giant_octopus",
        "animals.giant_owl",
        "animals.giant_rat",
        "animals.giant_scorpion",
        "animals.giant_seahorse",
        "animals.giant_shark",
        "animals.giant_spider",
        "animals.giant_toad",
        "animals.giant_venomous_snake",
        "animals.giant_vulture",
        "animals.giant_wasp",
        "animals.giant_weasel",
        "animals.giant_wolf_spider",
        "animals.goat",
        "animals.hawk",
        "animals.hippopotamus",
        "animals.hunter_shark",
        "animals.hyena",
        "animals.jackal",
        "animals.killer_whale",
        "animals.lion",
        "animals.lizard",
        "animals.mammoth",
        "animals.mastiff",
        "animals.mule",
        "animals.octopus",
        "animals.owl",
        "animals.panther",
        "animals.piranha",
        "animals.plesiosaurus",
        "animals.polar_bear",
        "animals.pony",
        "animals.pteranodon",
        "animals.rat",
        "animals.raven",
        "animals.reef_shark",
        "animals.rhinoceros",
        "animals.riding_horse",
        "animals.saber_toothed_tiger",
        "animals.scorpion",
        "animals.spider",
        "animals.swarm_of_bats",
        "animals.swarm_of_insects",
        "animals.swarm_of_piranhas",
        "animals.swarm_of_rats",
        "animals.swarm_of_ravens",
        "animals.swarm_of_venomous_snakes",
        "animals.tiger",
        "animals.triceratops",
        "animals.tyrannosaurus_rex",
        "animals.venomous_snake",
        "animals.vulture",
        "animals.warhorse",
        "animals.weasel",
        "animals.wolf",
        "monsters.air_elemental.air_elemental",
        "monsters.animated_objects.animated_armor",
        "monsters.animated_objects.animated_flying_sword",
        "monsters.animated_objects.animated_rug_of_smothering",
        "monsters.ankheg.ankheg",
        "monsters.assassin.assassin",
        "monsters.awakened_plants.awakened_shrub",
        "monsters.awakened_plants.awakened_tree",
        "monsters.axe_beak.axe_beak",
        "monsters.azer.azer_sentinel",
        "monsters.bandits.bandit",
        "monsters.bandits.bandit_captain",
        "monsters.basilisk.basilisk",
        "monsters.bearded_devil.bearded_devil",
        "monsters.behir.behir",
        "monsters.berserker.berserker",
        "monsters.black_dragons.black_dragon_wyrmling",
        "monsters.black_dragons.young_black_dragon",
        "monsters.blink_dog.blink_dog",
        "monsters.blue_dragons.blue_dragon_wyrmling",
        "monsters.blue_dragons.young_blue_dragon",
        "monsters.brass_dragons.brass_dragon_wyrmling",
        "monsters.brass_dragons.young_brass_dragon",
        "monsters.bronze_dragons.bronze_dragon_wyrmling",
        "monsters.bronze_dragons.young_bronze_dragon",
        "monsters.bugbears.bugbear_stalker",
        "monsters.bugbears.bugbear_warrior",
        "monsters.bulette.bulette",
        "monsters.centaur.centaur_trooper",
        "monsters.chimera.chimera",
        "monsters.chuul.chuul",
        "monsters.cloaker.cloaker",
        "monsters.cloud_giant.cloud_giant",
        "monsters.cockatrice.cockatrice",
        "monsters.commoner.commoner",
        "monsters.copper_dragons.copper_dragon_wyrmling",
        "monsters.copper_dragons.young_copper_dragon",
        "monsters.couatl.couatl",
        "monsters.crawling_claw.swarm_of_crawling_claws",
        "monsters.cultists.cultist",
        "monsters.cultists.cultist_fanatic",
        "monsters.darkmantle.darkmantle",
        "monsters.death_dog.death_dog",
        "monsters.doppelganger.doppelganger",
        "monsters.dragon_turtle.dragon_turtle",
        "monsters.dretch.dretch",
        "monsters.drider.drider",
        "monsters.druid.druid",
        "monsters.dryad.dryad",
        "monsters.earth_elemental.earth_elemental",
        "monsters.ettercap.ettercap",
        "monsters.ettin.ettin",
        "monsters.fire_elemental.fire_elemental",
        "monsters.fire_giant.fire_giant",
        "monsters.frost_giant.frost_giant",
        "monsters.fungi.violet_fungus",
        "monsters.gargoyle.gargoyle",
        "monsters.gelatinous_cube.gelatinous_cube",
        "monsters.ghast.ghast",
        "monsters.ghost.ghost",
        "monsters.ghoul.ghoul",
        "monsters.gibbering_mouther.gibbering_mouther",
        "monsters.gladiator.gladiator",
        "monsters.gnoll.gnoll_warrior",
        "monsters.goblins.goblin_boss",
        "monsters.goblins.goblin_minion",
        "monsters.goblins.goblin_warrior",
        "monsters.gold_dragons.gold_dragon_wyrmling",
        "monsters.gold_dragons.young_gold_dragon",
        "monsters.gorgon.gorgon",
        "monsters.gray_ooze.gray_ooze",
        "monsters.green_dragons.green_dragon_wyrmling",
        "monsters.green_dragons.young_green_dragon",
        "monsters.green_hag.green_hag",
        "monsters.grick.grick",
        "monsters.griffon.griffon",
        "monsters.grimlock.grimlock",
        "monsters.guards.guard",
        "monsters.guards.guard_captain",
        "monsters.half_dragon.half_dragon",
        "monsters.harpy.harpy",
        "monsters.hell_hound.hell_hound",
        "monsters.hill_giant.hill_giant",
        "monsters.hippogriff.hippogriff",
        "monsters.hobgoblins.hobgoblin_captain",
        "monsters.hobgoblins.hobgoblin_warrior",
        "monsters.homunculus.homunculus",
        "monsters.imp.imp",
        "monsters.incubus.incubus",
        "monsters.knight.knight",
        "monsters.kobold.kobold_warrior",
        "monsters.lamia.lamia",
        "monsters.mages.mage",
        "monsters.manticore.manticore",
        "monsters.medusa.medusa",
        "monsters.merfolk.merfolk_skirmisher",
        "monsters.merrow.merrow",
        "monsters.mimic.mimic",
        "monsters.minotaur_of_baphomet.minotaur_of_baphomet",
        "monsters.mummies.mummy",
        "monsters.night_hag.night_hag",
        "monsters.nightmare.nightmare",
        "monsters.noble.noble",
        "monsters.ogre.ogre",
        "monsters.otyugh.otyugh",
        "monsters.owlbear.owlbear",
        "monsters.pegasus.pegasus",
        "monsters.phase_spider.phase_spider",
        "monsters.pirates.pirate",
        "monsters.pirates.pirate_captain",
        "monsters.priests.priest",
        "monsters.priests.priest_acolyte",
        "monsters.pseudodragon.pseudodragon",
        "monsters.purple_worm.purple_worm",
        "monsters.quasit.quasit",
        "monsters.red_dragons.red_dragon_wyrmling",
        "monsters.red_dragons.young_red_dragon",
        "monsters.remorhaz.remorhaz",
        "monsters.roc.roc",
        "monsters.roper.roper",
        "monsters.rust_monster.rust_monster",
        "monsters.sahuagin.sahuagin_warrior",
        "monsters.salamander.salamander",
        "monsters.satyr.satyr",
        "monsters.scout.scout",
        "monsters.sea_hag.sea_hag",
        "monsters.shadow.shadow",
        "monsters.silver_dragons.silver_dragon_wyrmling",
        "monsters.silver_dragons.young_silver_dragon",
        "monsters.skeletons.minotaur_skeleton",
        "monsters.skeletons.skeleton",
        "monsters.skeletons.warhorse_skeleton",
        "monsters.specter.specter",
        "monsters.sphinxes.sphinx_of_wonder",
        "monsters.sprite.sprite",
        "monsters.spy.spy",
        "monsters.stirge.stirge",
        "monsters.stone_giant.stone_giant",
        "monsters.stone_golem.stone_golem",
        "monsters.storm_giant.storm_giant",
        "monsters.succubus.succubus",
        "monsters.tarrasque.tarrasque",
        "monsters.toughs.tough",
        "monsters.toughs.tough_boss",
        "monsters.treant.treant",
        "monsters.unicorn.unicorn",
        "monsters.vampires.vampire_familiar",
        "monsters.vampires.vampire_spawn",
        "monsters.warriors.veteran_warrior",
        "monsters.warriors.warrior_infantry",
        "monsters.water_elemental.water_elemental",
        "monsters.werebear.werebear",
        "monsters.wereboar.wereboar",
        "monsters.wererat.wererat",
        "monsters.weretiger.weretiger",
        "monsters.werewolf.werewolf",
        "monsters.white_dragons.white_dragon_wyrmling",
        "monsters.white_dragons.young_white_dragon",
        "monsters.wight.wight",
        "monsters.will_o_wisp.will_o_wisp",
        "monsters.winter_wolf.winter_wolf",
        "monsters.worg.worg",
        "monsters.wraith.wraith",
        "monsters.wyvern.wyvern",
        "monsters.xorn.xorn",
    }
)

REFUSAL = (
    "an encounter's Experience Points are paid only for creatures defeated in "
    "an ended encounter, once each, under a reviewed stat block, and shared "
    "among the party members who helped; this claim is not one, so none are "
    "paid"
)

Outcome = Literal["killed", "neutralized"]


class Unproved(Exception):
    """A defeat this module cannot prove. Its message is the operator's
    reason; it names no creature. :mod:`.encounter_rewards` logs it once and
    answers with :data:`REFUSAL`."""


@dataclass(frozen=True)
class CreatureReward:
    """A proven defeat and the printed value it pays."""

    creature_id: UUID
    template: str
    experience_points: int
    outcome: Outcome
    #: Which of the creature's paid defeats this is: 0 for its first, one
    #: more for each renewed threat (the ledger's key with the creature).
    occurrence: int
    #: The delivered records of its death (none for a neutralization), the
    #: binding its printed value was read under and, for a renewal, the
    #: earlier paid defeat it follows with the GameMaster's determination.
    evidence: dict[str, Any]


def printed_experience_points(index: AuthorityIndex, template: str) -> tuple[str, int]:
    """*template*'s certified digest on *index* and the one printed value it
    pays, or :class:`Unproved`. Membership in :data:`REVIEWED_TEMPLATES` is
    the caller's check."""
    try:
        digest = certify_template(index, template)
    except AdjudicationRefusal:
        raise Unproved("template not certifiable") from None
    printed = [
        f
        for f in facts_of(index, template)
        if isinstance(f, CreatureExperiencePointsFact)
    ]
    if len(printed) != 1 or printed[0].in_lair is not None:
        raise Unproved("no single printed value without a lair variant")
    if printed[0].experience_points < 1:
        raise Unproved("prints no Experience Points")
    return digest, printed[0].experience_points


def _sets_dead(effects: list[SheetEffect], creature_id: UUID) -> bool:
    """Whether a record's own effects set *creature_id* dead."""
    return any(
        e.subject_kind == "creature"
        and e.subject_id == creature_id
        and e.target == "death_state"
        and e.operation == "set"
        and json.loads(e.value_json).get("dead") is True
        for e in effects
    )


def _described(provenance: dict[str, Any], visibility: str, key: str) -> dict[str, Any]:
    """What a death record says about itself, for the private record: what
    caused it (any actor, any visibility: neither is a condition of
    payment) and the template digest it certified, if any."""
    described = {
        "operation": provenance.get("operation"),
        "actor": provenance.get("actor") or provenance.get("attacker"),
        "target": provenance.get("target"),
        "visibility": visibility,
        "digest": (provenance.get("templates") or {}).get(f"creature:{key}"),
    }
    # The encounter it ran in, bound at resolution; absent on older records.
    if "in_encounter" in provenance:
        described["in_encounter"] = provenance["in_encounter"]
    return described


def death_records(
    session: Session, story_id: UUID, creature_id: UUID
) -> list[dict[str, Any]]:
    """Every delivered record whose own effects set *creature_id* dead, by
    whoever caused it, each with the Turns that delivered it. A sequence
    still awaiting the Sojourner or its narration is provisional and never
    counted; a creature set dead with no such record has none."""
    from afterworlds.persistence.orm.rpg import (
        ActionResolutionEventORM,
        ActionResolutionSequenceORM,
        RpgRollAuditORM,
    )

    found: list[dict[str, Any]] = []
    key = str(creature_id)
    # A Turn resolved without a sequence: its audit row is its record.
    for row in session.execute(
        sa.select(RpgRollAuditORM)
        .where(
            RpgRollAuditORM.story_id == str(story_id),
            RpgRollAuditORM.sequence_id.is_(None),
            RpgRollAuditORM.sheet_effects_json.contains(key),
        )
        .order_by(RpgRollAuditORM.global_sequence)
    ).scalars():
        effects = [
            SheetEffect.model_validate(e) for e in json.loads(row.sheet_effects_json)
        ]
        if _sets_dead(effects, creature_id):
            found.append(
                {
                    "source": "rpg_roll_audit",
                    "audit_sequence": row.global_sequence,
                    "turn_ids": [row.turn_id],
                    **_described(json.loads(row.modifiers_json), row.visibility, key),
                }
            )
    # A completed sequence: each operation's record is on the event that
    # completed it, a roll or a decision; the Turns that delivered the
    # sequence are its origin and its audit rows.
    for sequence, event in session.execute(
        sa.select(ActionResolutionSequenceORM, ActionResolutionEventORM)
        .join(
            ActionResolutionEventORM,
            ActionResolutionEventORM.sequence_id
            == ActionResolutionSequenceORM.sequence_id,
        )
        .where(
            ActionResolutionSequenceORM.story_id == str(story_id),
            ActionResolutionSequenceORM.status
            == ActionResolutionStatus.COMPLETED.value,
            ActionResolutionEventORM.mechanical_provenance.contains(key),
        )
        .order_by(
            ActionResolutionEventORM.created_at, ActionResolutionEventORM.event_id
        )
    ).all():
        turns = sorted(
            {sequence.originating_turn_id}
            | set(
                session.execute(
                    sa.select(RpgRollAuditORM.turn_id).where(
                        RpgRollAuditORM.sequence_id == sequence.sequence_id
                    )
                ).scalars()
            )
        )
        for item in json.loads(event.mechanical_provenance).get("records", []):
            record = ResolvedAdjudicationRecord.model_validate(item["record"])
            if _sets_dead(list(record.sheet_effects), creature_id):
                found.append(
                    {
                        "source": "action_resolution_events",
                        "sequence_id": event.sequence_id,
                        "event_id": event.event_id,
                        "turn_ids": turns,
                        **_described(
                            json.loads(record.modifiers_json),
                            record.visibility.value,
                            key,
                        ),
                    }
                )
    return found


def paid_defeats(session: Session, creature_id: UUID) -> list[dict[str, Any]]:
    """*creature_id*'s defeats already paid, oldest first, each with its
    ``occurrence`` and its anchor: a C16 individual reward (no longer
    written; occurrence 0, the Turn that paid it) or an encounter settlement
    (its encounter and the sequence of the edge that ended it). A defeat is
    paid once; a creature may be defeated again only as a renewed threat."""
    from afterworlds.persistence.orm.dnd5e_state import (
        RpgCreatureRewardORM,
        RpgXpSettlementCreatureORM,
        RpgXpSettlementORM,
    )

    found: list[dict[str, Any]] = []
    legacy = session.get(RpgCreatureRewardORM, str(creature_id))
    if legacy is not None:
        found.append(
            {
                "source": "rpg_creature_rewards",
                "occurrence": 0,
                "turn_id": legacy.turn_id,
            }
        )
    for row, settlement in session.execute(
        sa.select(RpgXpSettlementCreatureORM, RpgXpSettlementORM)
        .join(
            RpgXpSettlementORM,
            RpgXpSettlementORM.settlement_id
            == RpgXpSettlementCreatureORM.settlement_id,
        )
        .where(RpgXpSettlementCreatureORM.creature_id == str(creature_id))
        .order_by(RpgXpSettlementCreatureORM.occurrence)
    ).all():
        found.append(
            {
                "source": "rpg_xp_settlement_creatures",
                "occurrence": row.occurrence,
                "settlement_id": settlement.settlement_id,
                "encounter_id": settlement.encounter_id,
                "end_edge_sequence": settlement.payload["encounter"][
                    "end_edge_sequence"
                ],
            }
        )
    return found


def creature_reward(
    session: Session,
    story_id: UUID,
    creature_id: UUID,
    outcome: Outcome,
    *,
    within: Callable[[dict[str, Any]], bool],
    now: str,
    renewed: str | None = None,
    follows: Callable[[dict[str, Any]], bool] = lambda _prior: False,
) -> CreatureReward:
    """The printed reward for *creature_id*'s defeat, or :class:`Unproved`.

    ``killed``: it is dead now, and every delivered record of its death is
    *within* the encounter (a creature that died before
    the fight, or after it, or with no record, is not a defeat of it).
    ``neutralized``: it is alive; that the threat was neutralized is the
    GameMaster's determination, kept with its rationale for review. Either
    way it is this story's, under a current binding whose template is
    reviewed and prints one value, and this defeat is unpaid: the creature
    has no paid defeat and *renewed* is ``None``, or its latest paid defeat
    is one the encounter *follows* (began after) and *renewed* is the
    GameMaster's determination that it became a threat again, kept with
    that defeat as this one's anchor. Renaming the defeat or settling it in
    another encounter is no renewal: the later encounter must begin after
    the earlier defeat's, and a kill must still lie within it."""
    from afterworlds.services.dnd5e_state.turn import load_turn_creature

    prior = paid_defeats(session, creature_id)
    if prior and renewed is None:
        raise Unproved("already paid")
    if renewed is not None and not prior:
        raise Unproved("a renewal with no earlier paid defeat")
    if prior and not follows(prior[-1]):
        raise Unproved("a renewal not after its earlier paid defeat")
    renews = {} if not prior else {"renews": {**prior[-1], "determination": renewed}}
    try:
        creature = load_turn_creature(session, story_id, creature_id, now=now)
    except Exception as exc:  # noqa: BLE001 -- unknown, foreign or stale: one answer
        raise Unproved(f"creature not readable ({type(exc).__name__})") from None
    state = creature.stored.state
    template = state.template_record_key
    dead = state.death_state is not None and state.death_state.dead
    if template not in REVIEWED_TEMPLATES:
        raise Unproved("template not reviewed")
    if creature.index is None:
        raise Unproved("authority not resolved")
    digest, experience_points = printed_experience_points(creature.index, template)
    records: list[dict[str, Any]] = []
    if outcome == "killed":
        if not dead:
            raise Unproved("not dead")
        records = death_records(session, story_id, creature_id)
        if not records:
            raise Unproved("no delivered record of its death")
        if not all(within(r) for r in records):
            raise Unproved("its death is not within the encounter")
        if any(r["digest"] not in (None, digest) for r in records):
            raise Unproved("template changed since the defeat")
    elif dead:
        raise Unproved("a neutralized creature is dead")
    binding = creature.stored.binding
    return CreatureReward(
        creature_id=creature_id,
        template=template,
        experience_points=experience_points,
        outcome=outcome,
        occurrence=prior[-1]["occurrence"] + 1 if prior else 0,
        evidence={
            "records": records,
            "template_digest": digest,
            # The whole binding, so the printed value can be read again
            # under it later (``ooc_outcomes``).
            "package_uuid": str(binding.package_uuid),
            "release_version": binding.release_version,
            "projection_uuid": str(binding.mechanical_projection_uuid),
            "override_set_uuid": str(binding.override_set_uuid),
            **renews,
        },
    )
