"""CRD Issue 15d (#231) M2: the class language grants of C31.

``classes.rogue.thieves_cant/thieves_cant``: "You know Thieves' Cant and one
other language of your choice, which you choose from the language tables in
"Character Creation."" (``classes.md``:6972). ``classes.ranger.deft_explorer/
languages``: "You know two languages of your choice from the language tables"
(``classes.md``:6358). Both are a ``LanguageGrantFact`` citing the accepted
Standard and Rare table components, which together list the ``Language``
vocabulary; a chosen
language is one the character does not already know.

Judged through ``proficiency_legality`` like any grant: the known language
is a fixed grant (omitted: named, and added by the sheet's repair), the
choice a held choice (unmade: named, offered with its legal languages),
anything else refused. Base languages (Common and two Standard) stay
untyped and unjudged: they only count as known.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import DieSize, LanguageGrantFact
from afterworlds.models.dnd5e_state import (
    ClassLevel,
    Dnd5eCharacterState,
    GrantSource,
    HitPoints,
    LanguageGrant,
)
from afterworlds.models.dnd5e_vocabulary import Language
from afterworlds.pipeline.rpg import advancement, grants, sheet_legality
from afterworlds.pipeline.rpg import proficiency_legality as pl
from afterworlds.services import companions, rpg_setup, rpg_sheet
from afterworlds.services.dnd5e_state import service as character_service
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.errors import FailureCode, InvalidStateError
from tests.pipeline.rpg.c28_species import family, without_at
from tests.services.dnd5e_state.builders import legal_character, real_index
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_companion_bind import (
    Seeder,
    _bind,
    _proposal,
    _story,
)
from tests.services.dnd5e_state.test_sheet_advancement import LEVEL_1

ROGUE = "classes.rogue"
RANGER = "classes.ranger"
CANT = GrantSource(
    record_key="classes.rogue.thieves_cant", component_key="thieves_cant"
)
DEFT = GrantSource(record_key="classes.ranger.deft_explorer", component_key="languages")


def _legal(class_key: str) -> Dnd5eCharacterState:
    """A legal level 1 sheet of *class_key*, its level-1 Hit Points recorded."""
    die = DieSize.D8 if class_key == ROGUE else DieSize.D10
    state = legal_character(real_index(), class_key, 1, hit_die=die)
    return state.model_copy(update={"hit_point_gains": (LEVEL_1,)})


def _without_class_languages(state: Dnd5eCharacterState) -> Dnd5eCharacterState:
    """*state* as stored before C28 typed the class languages."""
    return state.model_copy(
        update={
            "languages": tuple(
                g
                for g in state.languages or ()
                if g.source.record_key not in {CANT.record_key, DEFT.record_key}
            )
        }
    )


def _language_choice(state: Dnd5eCharacterState) -> pl.OpenChoice | None:
    index = real_index()
    return next(
        (c for c in pl.open_choices(index, state) if c.kind == pl.LANGUAGE), None
    )


def _offered(choice: pl.OpenChoice) -> set[Language]:
    return {o.grant.language for o in choice.options}  # type: ignore[union-attr]


def test_the_release_types_both_grants_gained_at_rogue_1_and_ranger_2() -> None:
    """The bound facts read as the source prints them, and each feature is
    gained by its class progression (the entitlement keys are the records)."""
    index = real_index()
    cant = pl._language_fact(index, CANT)
    deft = pl._language_fact(index, DEFT)
    assert cant is not None and deft is not None
    assert (cant.known, cant.choose, deft.known, deft.choose) == (
        ("Thieves' Cant",),
        1,
        (),
        2,
    )
    for fact in (cant, deft):
        terms = pl._language_terms(index, fact)
        assert terms is not None and terms[1] == frozenset(Language)
    assert pl._language_terms(index, cant) == (
        frozenset({Language.THIEVES_CANT}),
        frozenset(Language),
    )
    levels = {
        (e.entitlement_key, e.level)
        for k in (ROGUE, RANGER)
        for e in index.progression(k)
    }
    assert {(CANT.record_key, 1), (DEFT.record_key, 2)} <= levels
    rogue = grants._classes(_legal(ROGUE))
    assert grants._gains(index, rogue, CANT.record_key) == 1
    ranger = grants._classes(_legal(RANGER))
    assert grants._gains(index, ranger, DEFT.record_key) == 0


def test_both_facts_cite_exactly_the_accepted_table_components() -> None:
    """Each fact cites both accepted C31 table components, which the binding
    holds unchanged; their union is the ``Language`` vocabulary
    (``test_dnd5e_vocabulary``), so no per-table split is kept."""
    index = real_index()
    for source in (CANT, DEFT):
        fact = pl._language_fact(index, source)
        assert fact is not None
        cited = {(r.record_key, r.component_key) for r in fact.from_tables}
        assert cited == pl.LANGUAGE_TABLES
    for record_key, component_key in pl.LANGUAGE_TABLES:
        assert index.component(record_key, component_key) is not None
    assert pl._TABLES not in index.overridden
    assert pl.language_label(Language.THIEVES_CANT) == "Thieves' Cant"
    assert pl.language_label(Language.COMMON_SIGN_LANGUAGE) == "Common Sign Language"


def test_a_legal_rogue_knows_thieves_cant_and_one_other() -> None:
    index = real_index()
    rogue = _legal(ROGUE)
    mine = [g for g in rogue.languages or () if g.source == CANT]
    assert [g.language for g in mine][0] is Language.THIEVES_CANT and len(mine) == 2
    assert pl.grant_failures(index, rogue) == ()
    assert _language_choice(rogue) is None


def test_a_rogue_without_its_languages_is_told_repaired_and_offered() -> None:
    """Thieves' Cant omitted is named and added by the repair (the fact fixes
    it); the other language is the player's: named, and offered as every
    table language the character does not know, never Thieves' Cant."""
    index = real_index()
    stored = _without_class_languages(_legal(ROGUE))
    details = [f.detail for f in pl.grant_failures(index, stored)]
    assert any("Thieves' Cant language, which is not recorded" in d for d in details)
    assert any("offers 1 language choice(s); 0 recorded" in d for d in details)
    paths = {f.path for f in pl.grant_failures(index, stored)}
    assert paths == {"languages"}
    repaired, changes = pl.repaired(index, stored)
    assert any("Thieves' Cant" in c for c in changes)
    choice = _language_choice(repaired)
    assert choice is not None and choice.remaining == 1 and choice.source == CANT
    known = {g.language for g in stored.languages or ()}
    assert known  # the builder's base languages
    assert _offered(choice) == frozenset(Language) - known - {Language.THIEVES_CANT}
    # The unmade choice names the same legal languages (what setup and bind
    # prompts see), every recorded base language excluded.
    (told,) = [d for d in details if "language choice(s)" in d]
    legal = set(told.split("; legal: ")[1].split(", "))
    assert legal == {lang.value for lang in _offered(choice)}
    pick = next(o for o in choice.options)
    after, told, _ = pl.edited(index, repaired, (pl.grant_key(pick.grant),), ())
    assert told == (f"{pl.describe(pick.grant)} from {pl.where(CANT)} chosen",)
    assert pl.grant_failures(index, after) == ()


@pytest.mark.parametrize("language", [Language.COMMON, Language.THIEVES_CANT])
def test_a_known_language_is_not_a_choice(language: Language) -> None:
    """Common (known from character creation) or Thieves' Cant itself as
    the Rogue's "other" language: never offered, and a key naming it is
    refused with nothing applied. Recorded directly, Common is refused as
    already known (the player may remove it and choose again); Thieves' Cant
    is the fixed grant, so the choice stays open."""
    index = real_index()
    stored, _ = pl.repaired(
        index,
        _without_class_languages(_legal(ROGUE)),
    )
    grant = LanguageGrant(language=language, source=CANT)
    with pytest.raises(InvalidStateError):
        pl.edited(index, stored, (pl.grant_key(grant),), ())
    recorded = pl.with_grants(stored, (grant,))
    found = pl.report(index, recorded)
    if language is Language.COMMON:
        ((wrong, failure),) = found.invented
        assert wrong == grant and "already knows" in failure.detail
        (finding,) = pl.findings(index, recorded)
        assert finding.removable and finding.grant == grant
        choice = _language_choice(recorded)
        assert choice is not None and Language.COMMON not in _offered(choice)
    else:
        assert found.invented == ()
        assert any("offers 1 language" in f.detail for f in found.unchosen)


def test_common_is_known_even_where_the_sheet_records_no_language() -> None:
    """Every player character knows Common (``character-creation.md``:204):
    on a Rogue recording no language at all it is never offered, and a
    Common pick is refused; a pick outside the tables cannot arise (every
    ``Language`` is in them), so only the offer's membership is shown."""
    index = real_index()
    bare, _ = pl.repaired(index, _legal(ROGUE).model_copy(update={"languages": None}))
    choice = _language_choice(bare)
    assert choice is not None
    assert Language.COMMON not in _offered(choice)
    assert _offered(choice) == frozenset(Language) - {
        Language.COMMON,
        Language.THIEVES_CANT,
    }
    common = pl.with_grants(
        bare, (LanguageGrant(language=Language.COMMON, source=CANT),)
    )
    ((_, failure),) = pl.report(index, common).invented
    assert "every player character knows Common" in failure.detail


def test_no_multiclass_entry_reaches_a_class_language_yet() -> None:
    """The ``_known_already`` shortcut rests on this: a first level in Rogue
    or Ranger (their entry skill choice) is refused through the gain."""
    index = real_index()
    fighter = legal_character(index, "classes.fighter", 1, hit_die=DieSize.D10)
    for class_key in (ROGUE, RANGER):
        assert advancement.gain_refusal(index, fighter, class_key) is not None


def test_a_language_from_a_feature_not_gained_is_refused() -> None:
    """Deft Explorer on a Ranger 1 (gained at 2): refused by name."""
    index = real_index()
    ranger = _legal(RANGER)
    wrong = pl.with_grants(
        ranger, (LanguageGrant(language=Language.GIANT, source=DEFT),)
    )
    ((grant, failure),) = pl.report(index, wrong).invented
    assert grant is not None and failure.code is FailureCode.INCONSISTENT
    assert "not gained" in failure.detail


def test_the_same_language_twice_in_one_choice_is_refused() -> None:
    index = real_index()
    two = advancement.gained_state(
        index,
        _legal(RANGER),
        RANGER,
        rpg_sheet.FIXED_GAIN,
    )
    giant = pl.grant_key(LanguageGrant(language=Language.GIANT, source=DEFT))
    with pytest.raises(InvalidStateError):
        pl.edited(index, two, (giant, giant), ())
    both = pl.with_grants(
        two, (LanguageGrant(language=Language.GIANT, source=DEFT),) * 2
    )
    assert any(
        "same choice twice" in f.detail for _, f in pl.report(index, both).invented
    )


def test_ranger_2_opens_two_languages_with_the_gain_and_the_gate_counts_them() -> None:
    """The gain offers Deft Explorer's languages (``gain_choices``, the
    player's) beside its Expertise; a gain without them is refused by the
    unchanged revision gate; with two offered languages it is whole."""
    index = real_index()
    one = _legal(RANGER)
    offered = rpg_sheet._gain_choices(index, one, RANGER)
    languages = next(c for c in offered if c.kind == pl.LANGUAGE)
    assert languages.remaining == 2 and languages.source == pl.where(DEFT)
    two = advancement.gained_state(index, one, RANGER, rpg_sheet.FIXED_GAIN)
    assert any(f.path == "languages" for f in pl.revision_failures(index, one, two))
    keys = tuple(o.key for o in languages.options[:2])
    expertise = next(c for c in offered if c.kind == pl.EXPERTISE)
    picked, told = rpg_sheet._gain_picked(index, two, (expertise.options[0].key, *keys))
    assert pl.revision_failures(index, one, picked) == ()
    assert sum("language" in t for t in told) == 2


def test_a_stored_rogue_without_languages_still_revises_and_levels() -> None:
    """A sheet stored before the class languages were judged is never
    refused for what it was: an unrelated revision and its next level add
    no language failure, and its open choice is not asked with the level."""
    index = real_index()
    stored = _without_class_languages(_legal(ROGUE))
    xp = stored.model_copy(update={"experience_points": 300})
    assert pl.revision_failures(index, stored, xp) == ()
    assert advancement.gain_refusal(index, stored, ROGUE) is None
    assert not [
        c for c in rpg_sheet._gain_choices(index, stored, ROGUE) if c.kind == "language"
    ]
    two = advancement.gained_state(index, stored, ROGUE, rpg_sheet.FIXED_GAIN)
    assert not [
        f for f in pl.revision_failures(index, stored, two) if f.path == "languages"
    ]


def test_a_stored_rogue_changing_its_languages_is_not_refused_for_the_old_choice() -> (
    None
):
    """The open choice names its legal languages, which move with the
    recorded ones; adding or removing a base language is still no new
    failure (``revision_failures`` compares the choice, not the list)."""
    index = real_index()
    stored = _without_class_languages(_legal(ROGUE))
    added = pl.with_grants(
        stored,
        (
            LanguageGrant(
                language=Language.GIANT,
                source=GrantSource(record_key="character_origins.human"),
            ),
        ),
    )
    removed = stored.model_copy(update={"languages": (stored.languages or ())[:1]})
    for proposed in (added, removed):
        assert proposed.languages != stored.languages
        assert pl.revision_failures(index, stored, proposed) == ()


def _unknown(state: Dnd5eCharacterState, n: int) -> list[Language]:
    """*n* languages *state* does not know (Common and Thieves' Cant aside)."""
    known = {g.language for g in state.languages or ()}
    skip = known | {Language.COMMON, Language.THIEVES_CANT}
    return [lang for lang in Language if lang not in skip][:n]


def _cited_to(
    state: Dnd5eCharacterState, class_key: str, *languages: Language
) -> Dnd5eCharacterState:
    return pl.with_grants(
        state,
        tuple(
            LanguageGrant(language=lang, source=GrantSource(record_key=class_key))
            for lang in languages
        ),
    )


def _language_failures(state: Dnd5eCharacterState) -> list[str]:
    return [
        f.detail
        for f in pl.grant_failures(real_index(), state)
        if f.path == "languages"
    ]


def test_a_rogue_citing_both_languages_to_the_class_is_whole() -> None:
    """A sheet recorded before the feature was typed, Thieves' Cant and one
    other language cited to ``classes.rogue`` itself: they are the feature's
    grant and choice. Nothing is missing or open, the repair adds nothing,
    and the next level asks no language; the sheet keeps its own sources."""
    index = real_index()
    base = _without_class_languages(_legal(ROGUE))
    legacy = _cited_to(base, ROGUE, Language.THIEVES_CANT, *_unknown(base, 1))
    assert pl.grant_failures(index, legacy) == ()
    assert _language_choice(legacy) is None
    repaired, changes = pl.repaired(index, legacy)
    assert repaired.languages == legacy.languages and not changes
    # A companion's stored sheet: the GM's completion lists no language.
    offers = companions.completion_offers(index, legacy)
    assert "missing_grants" not in offers
    assert not [c for c in offers.get("choices", ()) if c["kind"] == pl.LANGUAGE]
    assert not [
        c for c in rpg_sheet._gain_choices(index, legacy, ROGUE) if c.kind == "language"
    ]
    two = advancement.gained_state(index, legacy, ROGUE, rpg_sheet.FIXED_GAIN)
    assert two.languages == legacy.languages
    assert pl.revision_failures(index, legacy, two) == ()


def test_a_ranger_2_citing_two_languages_to_the_class_is_whole() -> None:
    """Deft Explorer's two languages cited to ``classes.ranger`` on a Ranger
    2: whole, and Ranger 3 asks none again."""
    index = real_index()
    two = advancement.gained_state(index, _legal(RANGER), RANGER, rpg_sheet.FIXED_GAIN)
    expertise = next(
        c
        for c in rpg_sheet._gain_choices(index, _legal(RANGER), RANGER)
        if c.kind == pl.EXPERTISE
    )
    two, _ = rpg_sheet._gain_picked(index, two, (expertise.options[0].key,))
    legacy = _cited_to(two, RANGER, *_unknown(two, 2))
    assert _language_failures(legacy) == []
    assert _language_choice(legacy) is None
    assert advancement.gain_refusal(index, legacy, RANGER) is None
    assert not [
        c
        for c in rpg_sheet._gain_choices(index, legacy, RANGER)
        if c.kind == "language"
    ]


def test_a_partial_class_citation_fills_only_what_it_records() -> None:
    """Only Thieves' Cant cited to the class: not missing, so the repair adds
    no second one; the other language stays the player's to choose, and a
    feature-cited pick completes it."""
    index = real_index()
    legacy = _cited_to(
        _without_class_languages(_legal(ROGUE)), ROGUE, Language.THIEVES_CANT
    )
    repaired, changes = pl.repaired(index, legacy)
    assert not changes
    choice = _language_choice(repaired)
    assert choice is not None and choice.remaining == 1
    assert Language.THIEVES_CANT not in _offered(choice)
    pick = pl.grant_key(choice.options[0].grant)
    after, _, _ = pl.edited(index, repaired, (pick,), ())
    assert pl.grant_failures(index, after) == ()
    assert [g.language for g in after.languages or ()].count(Language.THIEVES_CANT) == 1


def test_extra_class_cited_languages_cannot_pass_the_count() -> None:
    """A new sheet citing more languages to ``classes.rogue`` than its
    feature allows, or repeating the feature's own pick, is refused."""
    base = _without_class_languages(_legal(ROGUE))
    extra = _cited_to(base, ROGUE, Language.THIEVES_CANT, *_unknown(base, 3))
    assert any("entitles 1 choice(s)" in d for d in _language_failures(extra))
    (other,) = _unknown(base, 1)
    both = pl.with_grants(
        _cited_to(base, ROGUE, Language.THIEVES_CANT, other),
        (LanguageGrant(language=other, source=CANT),),
    )
    assert _language_failures(both)


@pytest.mark.parametrize(
    ("class_key", "cited", "why"),
    [
        (
            "classes.fighter",
            ROGUE,
            "a class this character does not have",
        ),
        (RANGER, RANGER, "grants no language at this level"),
    ],
    ids=["wrong-class", "ranger-1"],
)
def test_a_class_citation_the_class_does_not_give_is_refused(
    class_key: str, cited: str, why: str
) -> None:
    die = DieSize.D10
    state = legal_character(real_index(), class_key, 1, hit_die=die)
    wrong = _cited_to(state, cited, *_unknown(state, 1))
    found = _language_failures(wrong)
    assert any(why in d for d in found), found


def test_a_class_citation_on_a_multiclass_sheet_is_refused_as_ambiguous() -> None:
    """Which feature gave a class-cited language on a multiclass sheet is not
    told: refused by name, and nothing is attributed or added."""
    index = real_index()
    base = _without_class_languages(_legal(ROGUE))
    fighter = ClassLevel(
        class_record_key="classes.fighter", level=1, hit_die=DieSize.D10
    )
    multi = _cited_to(
        base.model_copy(update={"classes": (*(base.classes or ()), fighter)}),
        ROGUE,
        Language.THIEVES_CANT,
    )
    found = _language_failures(multi)
    assert any("multiclass character" in d for d in found), found
    _, changes = pl.repaired(index, multi)
    assert sum("Thieves' Cant" in c for c in changes) <= 1


def test_a_druid_citing_a_language_to_its_class_is_left_unjudged() -> None:
    """A class typing no language fact (Druidic is prose): unjudged."""
    druid = legal_character(real_index(), "classes.druid", 1, hit_die=DieSize.D8)
    assert _language_failures(_cited_to(druid, "classes.druid", Language.DRUIDIC)) == []


def test_base_languages_are_not_judged() -> None:
    """Common and a species- or creation-sourced language (no typed fact)
    are neither refused nor required: only known."""
    index = real_index()
    fighter = legal_character(index, "classes.fighter", 1, hit_die=DieSize.D10)
    assert fighter.languages
    bare = fighter.model_copy(update={"languages": ()})
    assert not [f for f in pl.grant_failures(index, bare) if f.path == "languages"]
    odd = pl.with_grants(
        fighter,
        (
            LanguageGrant(
                language=Language.ABYSSAL,
                source=GrantSource(record_key="character_origins.elf"),
            ),
        ),
    )
    assert not [f for f in pl.grant_failures(index, odd) if f.path == "languages"]


def test_an_untyped_binding_judges_no_class_language() -> None:
    """Controlled removal: with the facts gone (prose, as C27) nothing about
    the class languages is judged, offered or named missing; with them, the
    bare Rogue is told."""
    index = real_index()
    bare = _without_class_languages(_legal(ROGUE))
    prose = without_at(
        index,
        ((CANT.record_key, "thieves_cant"),),
        lambda f: family(f) == "language_grant",
    )
    assert not [f for f in pl.grant_failures(prose, bare) if f.path == "languages"]
    assert [f for f in pl.grant_failures(index, bare) if f.path == "languages"]


def _tables_missing(index: AuthorityIndex) -> AuthorityIndex:
    records = dict(index.records)
    record = records[pl._TABLES]
    records[pl._TABLES] = dataclasses.replace(
        record,
        components=tuple(
            c for c in record.components if c.semantic_key != "rare_languages"
        ),
    )
    return dataclasses.replace(index, records=records)


def _one_table_cited(index: AuthorityIndex) -> AuthorityIndex:
    def narrow(component: Any) -> Any:
        return dataclasses.replace(
            component,
            facts=tuple(
                (
                    dataclasses.replace(
                        f,
                        fact=dataclasses.replace(
                            f.fact, from_tables=f.fact.from_tables[:1]
                        ),
                    )
                    if isinstance(f.fact, LanguageGrantFact)
                    else f
                )
                for f in component.facts
            ),
        )

    records = dict(index.records)
    record = records[CANT.record_key]
    records[CANT.record_key] = dataclasses.replace(
        record, components=tuple(narrow(c) for c in record.components)
    )
    return dataclasses.replace(index, records=records)


@pytest.mark.parametrize(
    "variant",
    [
        _tables_missing,
        lambda i: dataclasses.replace(i, overridden=i.overridden | {pl._TABLES}),
        _one_table_cited,
    ],
    ids=["table-component-missing", "tables-overridden", "one-table-cited"],
)
def test_language_tables_not_held_unchanged_fail_closed(
    variant: Callable[[AuthorityIndex], AuthorityIndex],
) -> None:
    """A table component missing (suppressed) from the binding, the tables
    record changed by an override, or a fact citing other than both tables:
    the Rogue is told its languages cannot be judged, nothing is offered, and
    a recorded pick is not accepted as legal."""
    index = variant(real_index())
    bare = _without_class_languages(_legal(ROGUE))
    failures = pl.grant_failures(index, bare)
    assert any(
        f.code is FailureCode.MISSING_AUTHORITY and f.path == "languages"
        for f in failures
    )
    choice = next(
        (c for c in pl.open_choices(index, bare) if c.kind == pl.LANGUAGE), None
    )
    assert choice is not None and choice.options == ()
    assert pl.grant_failures(index, _legal(ROGUE)) != ()


def _rogue_sheet() -> Dnd5eCharacterState:
    index = real_index()
    state = _legal(ROGUE)
    top, why = sheet_legality.stated_maximum(index, state)
    assert top is not None, why
    return state.model_copy(
        update={"hit_points": HitPoints(current=top, maximum=top, temporary=0)}
    )


def _language_problems(problems: list[str]) -> list[str]:
    return [p for p in problems if "language" in p]


def test_the_prompts_ask_for_the_class_languages_and_cite_real_components() -> None:
    """Setup writer v8 asks the Sojourner; adjudication v61 gives the GM a
    companion's; the stale "reported as not recorded" instruction is gone,
    and every component either prompt cites types the fact."""
    from afterworlds.pipeline.rpg.service import load_adjudication_prompt
    from afterworlds.pipeline.rpg.setup_writer import RpgSetupWriterService

    setup = " ".join(RpgSetupWriterService()._system_prompt.split())
    gm = " ".join(load_adjudication_prompt().split())
    assert "*Version: v8* (2 January 2027" in setup
    assert "*Version: v61 (CRD Issue 15d, #231 M2 class languages on C31" in gm
    assert "; v60 (CRD Issue 15d, #231 M2, ADR-015b 15b-56" in gm
    assert "Never choose one for the Sojourner" in setup
    assert "never Common, Thieves' Cant or a language already recorded" in setup
    assert "Deft Explorer's two languages) is reported as not recorded" not in gm
    assert "Deft Explorer's two languages, each one the companion does not" in gm
    assert "and `completion` true, naming its `subject`" in gm
    assert "Every choice there is yours, never the Sojourner's" in gm
    # Recorded legal choices (bind lane's ``recorded_choices``) stand unless
    # the GM decides to change one, apart from what is missing.
    assert "list a companion's `recorded_choices`" in gm
    assert "These are not open and not missing; they are private to you." in gm
    assert "A recorded choice stands as recorded." in gm
    assert "only when you decide to change that choice" in gm
    assert "which stand unless you decide to change one" in gm
    index = real_index()
    for source in (CANT, DEFT):
        cited = (
            f'{{"record_key": "{source.record_key}", '
            f'"component_key": "{source.component_key}"}}'
        )
        assert cited in setup
        assert f"`{source.record_key}` / `{source.component_key}`" in gm
        assert pl._language_fact(index, source) is not None


def test_a_rogue_is_created_only_with_its_languages(
    table: Table, srd_content: Seeder
) -> None:
    """Setup's Accept judgement (the hero's creation): a Rogue without
    Thieves' Cant and its other language is refused, naming both; with them
    no language problem remains."""
    _story(table, srd_content)
    legal = _rogue_sheet()
    with table.factory() as s:
        _, bare, _ = rpg_setup._judge(
            s,
            table.package,
            _without_class_languages(legal).model_dump(mode="json"),
            [],
            now=NOW,
        )
        _, whole, _ = rpg_setup._judge(
            s, table.package, legal.model_dump(mode="json"), [], now=NOW
        )
    found = _language_problems(bare)
    assert any("Thieves' Cant" in p for p in found)
    assert any("offers 1 language choice(s)" in p for p in found)
    assert _language_problems(whole) == []


def test_a_rogue_companion_binds_with_the_gamemasters_languages(
    table: Table, srd_content: Seeder
) -> None:
    """The GameMaster states a companion Rogue's languages in its bind (it
    has no player): refused without them, naming the component to record;
    bound with them, and read back from the store."""
    story, _ = _story(table, srd_content)
    legal = _rogue_sheet()
    bare = _without_class_languages(legal)
    with table.factory() as s:
        _, problems = companions.judge(
            s,
            story,
            table.package,
            _proposal(sheet=bare.model_dump(mode="json"), picks=()),
            now=NOW,
        )
    found = _language_problems(problems)
    assert any(pl.where(CANT) in p for p in found), problems
    known = {g.language.value for g in bare.languages or ()}
    told = next(p for p in found if "; legal: " in p)
    listed = set(told.split("; legal: ")[1].split(", "))
    assert listed and not listed & (known | {"common", "thieves_cant"})
    sheet = _bind(
        table, story, _proposal(sheet=legal.model_dump(mode="json"), picks=())
    )
    with table.factory() as s:
        stored = character_service.read_character(s, sheet).state
    mine = [g for g in stored.languages or () if g.source == CANT]
    assert mine == [g for g in legal.languages or () if g.source == CANT]
    assert len(mine) == 2
    assert pl.grant_failures(real_index(), stored) == ()


def test_a_stored_rogue_is_repaired_and_chooses_its_language_on_the_sheet(
    table: Table, srd_content: Seeder
) -> None:
    """A Rogue stored before the class languages were typed: its review
    names both, the repair proposal adds Thieves' Cant, and the player's
    other language is offered (never Thieves' Cant or one known) and chosen
    through the sheet repair; a stale revision changes nothing, and the
    result reads back from the store and the player's sheet view."""
    from afterworlds.api.rpg_sheet import read_sheet_view
    from afterworlds.services.dnd5e_state.errors import StaleRevisionError
    from tests.services.dnd5e_state.test_sheet_repair import (
        in_story,
        reloaded,
        review,
    )

    stored = _without_class_languages(_rogue_sheet())
    story, sheet = in_story(table, srd_content, stored)
    found = review(table, story)
    assert {f.path for f in found.grant_problems} >= {"languages"}
    assert found.proposal is not None
    assert any("Thieves' Cant" in c for c in found.proposal.grants)
    (choice,) = [c for c in found.choices if c.kind == pl.LANGUAGE]
    assert choice.source == CANT and choice.remaining == 1
    known = {g.language for g in stored.languages or ()} | {Language.THIEVES_CANT}
    assert not known & _offered(choice)
    pick = pl.grant_key(choice.options[0].grant)
    with table.factory() as s, s.begin(), pytest.raises(StaleRevisionError):
        rpg_sheet.repair(
            s, story, None, expected_revision=9, confirm=True, now=NOW, choose=(pick,)
        )
    assert reloaded(table, sheet)[0] == 1
    with table.factory() as s, s.begin():
        rpg_sheet.repair(
            s, story, None, expected_revision=1, confirm=True, now=NOW, choose=(pick,)
        )
    revision, after = reloaded(table, sheet)
    assert revision == 2
    assert [g.language for g in after.languages or () if g.source == CANT] == [
        Language.THIEVES_CANT,
        choice.options[0].grant.language,  # type: ignore[union-attr]
    ]
    assert not [f for f in review(table, story).grant_problems if f.path == "languages"]
    view = read_sheet_view(table.factory, story)
    label = pl.language_label(choice.options[0].grant.language)  # type: ignore[union-attr]
    assert f"Thieves' Cant ({pl.where(CANT)})" in view.languages
    assert f"{label} ({pl.where(CANT)})" in view.languages
