"""Creators who could legally have made each created profile (CRD Issue 15d,
#231 M1), judged by the setup's own validation in
``test_created_profile_builds.py``.

* *Animate Objects* and *Summon Dragon* are level 5 Wizard spells
  (``spells.md``:396, :5266): a Wizard 9 has level 5 slots.
* *Giant Insect* is a level 4 Druid spell (:2741): a Druid 7.
* *Find Steed* is a level 2 Paladin spell (:2304): a Paladin 5.

Each is :func:`legal_character` (the builders' legal proficiency cohort,
which records the Sage background's +2 Intelligence and +1 Wisdom: no
Constitution, so the Hit Point maximum stands; no Dexterity, so Initiative
stands) with the fixed Hit Point gains recorded, its maximum the build's,
and the creating spell recorded as prepared. The Hit Points are fixed, not
rolled: the setup accepts either (``character-creation.md``:775).

The choices the level owes are made through the sheet's own pick path
(``feat_legality.edited``, which refuses a pick it does not offer): each
Ability Score Improvement as a feat with no Initiative effect (Savage
Attacker, then Grappler for the Wizard's second, with Grappler's +1 as
Strength; never Alert), and the starting XP the minimum for the level.
"""

from __future__ import annotations

from collections.abc import Callable

from afterworlds.models.dnd5e_state import (
    ActiveEffect,
    Dnd5eCharacterState,
    FeatSelection,
    GrantSource,
    HitPointGain,
    HitPoints,
    SpellAccess,
)
from afterworlds.pipeline.rpg import advancement, feat_legality
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from tests.services.dnd5e_state.builders import CLASSES, legal_character

#: Creating spell -> (creator class, level, Hit Point maximum the build
#: states with fixed gains and Constitution 13).
CREATOR = {
    "spells.animate_objects": ("classes.wizard", 9, 47),
    "spells.summon_dragon": ("classes.wizard", 9, 47),
    "spells.giant_insect": ("classes.druid", 7, 45),
    "spells.find_steed": ("classes.paladin", 5, 39),
}
#: The creating spell's Duration: Concentration sustains its creature.
CONCENTRATION = {
    "spells.animate_objects": True,  # spells.md:401
    "spells.giant_insect": True,  # :2746
    "spells.summon_dragon": True,  # :5271
    "spells.find_steed": False,  # :2309, Instantaneous
}
#: The feats taken through each class's Ability Score Improvement, in order.
FEATS = ("feats.savage_attacker", "feats.grappler")


def _pick(
    index: AuthorityIndex, state: Dnd5eCharacterState, wanted: Callable[[str], bool]
) -> Dnd5eCharacterState:
    """*state* with the one offered pick *wanted* accepts, made as the sheet
    makes it."""
    (key,) = [
        o.key
        for c in feat_legality.choices(index, state)
        for o in c.options
        if wanted(o.key)
    ]
    return feat_legality.edited(index, state, (key,), ())[0]


def creator(
    index: AuthorityIndex, spell: str, effect: ActiveEffect | None = None
) -> Dnd5eCharacterState:
    cls, level, hp = CREATOR[spell]
    subclass, die = next((s, d) for c, s, d in CLASSES if c == cls)
    state = legal_character(index, cls, level, subclass=subclass, hit_die=die)
    pool = f"{cls}:spells"
    access = [
        a
        for a in state.spell_access or ()
        # The builder's Fire Bolt is no Druid or Paladin cantrip.
        if cls == "classes.wizard"
    ]
    if cls == "classes.druid":
        access += [
            SpellAccess(
                pool_id=pool,
                spell_record_key="spells.druidcraft",
                mode="cantrip_known",
                source=GrantSource(record_key=cls),
            ),
            # Primal Order: Magician's extra cantrip.
            SpellAccess(
                pool_id=pool,
                spell_record_key="spells.guidance",
                mode="cantrip_known",
                source=GrantSource(
                    record_key="classes.druid.primal_order", component_key="magician"
                ),
            ),
        ]
    access.append(
        SpellAccess(
            pool_id=pool,
            spell_record_key=spell,
            mode="spellbook" if cls == "classes.wizard" else "prepared",
            source=GrantSource(record_key=cls),
        )
    )
    feats = list(state.feats or ())
    if cls == "classes.paladin":
        feats.append(
            FeatSelection(
                feat_record_key="feats.defense",
                source=GrantSource(
                    record_key="classes.paladin.fighting_style",
                    component_key="fighting_style",
                ),
            )
        )
    thresholds = advancement.thresholds(index)
    assert thresholds is not None
    state = state.model_copy(
        update={
            "hit_point_gains": (
                HitPointGain(method="level_1"),
                *(HitPointGain(method="fixed") for _ in range(level - 1)),
            ),
            "hit_points": HitPoints(current=hp, maximum=hp, temporary=0),
            "spell_access": tuple(access),
            "feats": tuple(feats),
            "experience_points": thresholds[level - 1],
            "active_effects": () if effect is None else (effect,),
        }
    )
    improvement = f"feat_legality:take:{cls}.ability_score_improvement:"
    for feat in FEATS[: 2 if cls == "classes.wizard" else 1]:
        state = _pick(
            index,
            state,
            lambda k, f=feat: k.startswith(improvement) and k.endswith(f":{f}"),
        )
    if cls == "classes.wizard":
        # Grappler's own +1 (Strength or Dexterity): Strength, so Initiative
        # stands.
        state = _pick(
            index,
            state,
            lambda k: k.startswith("feat_legality:raise:feats.grappler:")
            and k.endswith(":strength=1"),
        )
    return state


def sustaining(spell: str, instance: str = "made-1") -> ActiveEffect:
    """The creator's Concentration on *spell*, which sustains its creature."""
    return ActiveEffect(
        instance_id=instance,
        source=GrantSource(record_key=spell, component_key="effect"),
        concentration=True,
        cast_level=_LEVEL[spell],
    )


#: Each spell's level (its slot here: the lowest, cast at its own level).
_LEVEL = {
    "spells.animate_objects": 5,
    "spells.summon_dragon": 5,
    "spells.giant_insect": 4,
    "spells.find_steed": 2,
}
