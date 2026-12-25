"""CRD Issue 15d (#231) M1: the recorded C27 successor's typed Reactions,
mapped completely and certified (``review-15d-m1/m1-c27-cert/``).

Every carrier of each schema-39 family is the printed entry with its printed
parameters (native27 table, ``monsters-A-Z.md``), the runtime's holder tables
name exactly those carriers, and the response the engine executes is read
from the holder's bound fact. An override of any C27 template (its typed
component or fact) leaves it uncertified, so nothing executes from it. The
superseded C26 binding and the eight stale templates are in
``test_certification``.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import (
    CreatureHitArmorClassReactionFact,
    CreatureReactionAllowanceFact,
    CreatureRollBonusReactionFact,
    EntrySection,
    RangeClass,
    RollContext,
)
from afterworlds.models.enums import RollPurpose
from afterworlds.pipeline.rpg import burst, hit_reactions, reaction_choices, reactions
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    RefusalKind,
    certify_template,
)
from tests.pipeline.rpg.test_certification import C27_RECORDS
from tests.pipeline.rpg.test_weapon_attacks import _creature
from tests.services.dnd5e_state.builders import real_index

M = "monsters."
#: Parry's printed Armor Class bonus, per stat block.
PARRY = {
    M + "bandits.bandit_captain": 2,
    M + "erinyes.erinyes": 4,
    M + "gladiator.gladiator": 3,
    M + "knight.knight": 2,
    M + "marilith.marilith": 5,
    M + "noble.noble": 2,
    M + "warriors.veteran_warrior": 2,
}
SPHINX = M + "sphinxes.sphinx_of_wonder"
MARILITH = M + "marilith.marilith"


def _carriers(kind: type) -> dict[str, list[tuple[str, Any]]]:
    out: dict[str, list[tuple[str, Any]]] = {}
    for key, record in real_index().records.items():
        for c in record.components:
            for ef in c.facts:
                if isinstance(ef.fact, kind):
                    out.setdefault(key, []).append((c.semantic_key, ef))
    return out


def test_every_parry_carrier_is_the_printed_entry() -> None:
    found = _carriers(CreatureHitArmorClassReactionFact)
    assert set(found) == set(PARRY)
    for key, held in found.items():
        [(component, ef)] = held
        f = ef.fact
        assert component == "reactions" and ef.span_ids, key
        assert ef.option_key is None and ef.supplied_by_override_id is None, key
        assert (f.entry, f.section, f.range_class, f.requires_holding_weapon) == (
            "Parry",
            EntrySection.REACTION,
            RangeClass.MELEE,
            True,
        ), key
        assert f.armor_class_bonus == PARRY[key], key
    assert {k for k, r in hit_reactions.OWN.items() if r.entry == "Parry"} == set(PARRY)


def test_burst_and_reactive_carriers_are_the_printed_entries() -> None:
    bursts = _carriers(CreatureRollBonusReactionFact)
    assert set(bursts) == {SPHINX} == set(burst.TEMPLATES)
    [(component, ef)] = bursts[SPHINX]
    f = ef.fact
    assert (component, f.entry, f.section) == (
        "reactions",
        "Burst of Ingenuity",
        EntrySection.REACTION,
    )
    assert f.rolls == (RollContext.ABILITY_CHECK, RollContext.SAVING_THROW)
    assert (f.also_others_within_ft, f.bonus) == (30, 2)
    allowance = _carriers(CreatureReactionAllowanceFact)
    assert set(allowance) == {MARILITH} == set(hit_reactions.EVERY_TURN)
    [(component, ef)] = allowance[MARILITH]
    assert (component, ef.fact.entry, ef.fact.section) == (
        "traits",
        "Reactive",
        EntrySection.TRAIT,
    )
    assert ef.fact.reactions_per_turn == 1


@pytest.mark.parametrize("template", sorted(PARRY))
def test_parry_executes_from_the_bound_fact(template: str) -> None:
    response = reaction_choices.executable(_creature(template, hp=300), "ac_bonus")
    assert response is not None
    assert (response.entry, response.amount, response.kind) == (
        "Parry",
        PARRY[template],
        "ac_bonus",
    )
    assert response.range_class is RangeClass.MELEE
    assert response.requires_holding_weapon is True


def test_burst_executes_from_the_bound_fact() -> None:
    response = reaction_choices.executable(_creature(SPHINX, hp=24), "roll_bonus")
    assert response is not None
    assert (response.entry, response.amount, response.within_ft) == (
        "Burst of Ingenuity",
        2,
        30,
    )
    assert response.purposes == reaction_choices.ROLL_PURPOSES
    assert RollPurpose.SAVING_THROW in response.purposes


def test_only_the_marilith_has_a_reaction_on_every_turn() -> None:
    assert reactions.every_turn(_creature(MARILITH, hp=300))
    for template in sorted(set(PARRY) - {MARILITH} | {SPHINX}):
        assert not reactions.every_turn(_creature(template, hp=300)), template


def test_no_other_creature_executes_a_reaction_response() -> None:
    for template in ("animals.wolf", "monsters.goblins.goblin_boss"):
        holder = _creature(template, hp=30)
        assert reaction_choices.executable(holder, "ac_bonus") is None
        assert reaction_choices.executable(holder, "roll_bonus") is None


def _overridden(template: str, component: str, how: str) -> Any:
    index = real_index()
    record = index.records[template]
    comps = []
    for c in record.components:
        if c.semantic_key == component:
            if how == "component":
                c = dataclasses.replace(c, supplied_by_override_id="house-rule")
            else:
                c = dataclasses.replace(
                    c,
                    facts=tuple(
                        dataclasses.replace(ef, supplied_by_override_id="house-rule")
                        for ef in c.facts
                    ),
                )
        comps.append(c)
    records = dict(index.records)
    records[template] = dataclasses.replace(record, components=tuple(comps))
    return dataclasses.replace(index, records=records)


@pytest.mark.parametrize(
    ("template", "kind"),
    [*((t, "ac_bonus") for t in sorted(PARRY)), (SPHINX, "roll_bonus")],
)
def test_a_house_ruled_holder_never_executes_its_response(
    template: str, kind: Any
) -> None:
    holder = _creature(template, hp=300)
    holder = dataclasses.replace(
        holder, index=_overridden(template, "reactions", "component")
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        reaction_choices.executable(holder, kind)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


@pytest.mark.parametrize("how", ["component", "fact"])
@pytest.mark.parametrize("template", C27_RECORDS)
def test_an_override_of_a_c27_template_is_refused(template: str, how: str) -> None:
    for component in (
        ("reactions", "traits") if template == MARILITH else ("reactions",)
    ):
        with pytest.raises(AdjudicationRefusal) as caught:
            certify_template(_overridden(template, component, how), template)
        assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
