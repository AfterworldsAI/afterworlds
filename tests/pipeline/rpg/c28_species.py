"""C28 (schema 40) species facts for tests only -- CRD Issue 15d (#231) M2,
the hero lane's active species traits.

The selected release records these candidate facts
(``review-15d-m2/native-c28/candidate/c28.json``); positive tests read them
as recorded (:func:`species_index`, which fails rather than add any). The
frozen stand-ins below carry the candidate's payloads only for the
candidate's own shape checks and purpose-built negatives on an explicit
in-memory variant (:func:`tests.pipeline.rpg.c28_pending.with_pending`).
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any, ClassVar

from afterworlds.ingestion.mechanical.representation import fact_from_payload
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from tests.pipeline.rpg.c28_martial import BonusActionGrant
from tests.pipeline.rpg.c28_pending import _entries, require_recorded, without_families

#: The active species traits (record, component) whose C28 rows this lane reads.
ACTIVE: tuple[tuple[str, str], ...] = (
    ("character_origins.dragonborn", "breath_weapon"),
    ("character_origins.dragonborn", "draconic_flight"),
    ("character_origins.goliath", "giant_ancestry"),
    ("character_origins.goliath", "large_form"),
    ("character_origins.orc", "adrenaline_rush"),
)
#: Breath Weapon's damage type source (``trait_choice``).
ANCESTRY = ("character_origins.dragonborn", "draconic_ancestry")
#: The Dwarf's Stonecunning (activation and cost; its uses are not typed).
STONECUNNING = ("character_origins.dwarf", "stonecunning")


@dataclass(frozen=True, kw_only=True)
class UsesByProficiencyBonus:
    FAMILY: ClassVar[str] = "uses_by_proficiency_bonus"
    regained_on_finishing: tuple[str, ...]


@dataclass(frozen=True)
class Pending:
    """Any other schema-40 family (``area_save_attack``, ``trait_choice``,
    ``species_activation``, ``ancestry_benefit``, ...) keeps its payload; one
    subclass per family carries ``FAMILY`` on the class, as the product's
    ``recovery.pending`` reads ``type(fact).FAMILY``."""

    FAMILY: ClassVar[str] = ""
    payload: dict[str, Any]

    def __getattr__(self, name: str) -> Any:
        # The candidate's fields by name, nested rows likewise (``fact.dc.base``).
        try:
            return _attrs(self.__dict__["payload"][name])
        except KeyError:
            raise AttributeError(name) from None


def _attrs(value: Any) -> Any:
    if isinstance(value, dict):
        return SimpleNamespace(**{k: _attrs(v) for k, v in value.items()})
    if isinstance(value, list):
        return tuple(_attrs(v) for v in value)
    return value


_PENDING: dict[str, type[Pending]] = {}


def _pending(family: str) -> type[Pending]:
    if family not in _PENDING:
        _PENDING[family] = type(family, (Pending,), {"FAMILY": family})
    return _PENDING[family]


def _fact(payload: dict[str, Any]) -> object:
    family = payload["family"]
    if family == "uses_by_proficiency_bonus":
        return UsesByProficiencyBonus(
            regained_on_finishing=tuple(payload["regained_on_finishing"])
        )
    if family == "bonus_action_grant":
        return BonusActionGrant(
            grants=tuple(payload["grants"]), while_gate=payload.get("while_gate")
        )
    if family in ("uses_until_rest", "action_economy"):
        return fact_from_payload(payload)  # the C27 class
    return _pending(family)(payload)


def facts(*where: tuple[str, str]) -> dict[tuple[str, str], list[object]]:
    """The candidate's facts at each of *where* (default: all of :data:`ACTIVE`)."""
    return {
        w: [
            _fact(e["fact"])
            for e in _entries()
            if (e["record_key"], e["component_key"]) == w
        ]
        for w in (where or ACTIVE)
    }


def species_index(index: AuthorityIndex, *where: tuple[str, str]) -> AuthorityIndex:
    """*index* itself, which must record every candidate fact at *where*
    (default: all of :data:`ACTIVE`); nothing is ever added."""
    return require_recorded(index, *(where or ACTIVE))


#: The C27 families these components also use (a C27 binding keeps them).
_C27_FAMILIES = frozenset({"uses_until_rest", "action_economy"})


def family(fact: object) -> str:
    """A fact's family name, the candidate stand-in's or the landed class's."""
    return str(getattr(type(fact), "FAMILY", ""))


def without_at(
    index: AuthorityIndex,
    where: Iterable[tuple[str, str]],
    drop: Callable[[object], bool],
) -> AuthorityIndex:
    """*index* without the facts *drop* picks at the components *where* (a
    negative control on the selected release, in memory)."""
    at = set(where)
    records = dict(index.records)
    for record_key in {r for r, _ in at}:
        record = records[record_key]
        records[record_key] = dataclasses.replace(
            record,
            components=tuple(
                (
                    dataclasses.replace(
                        c, facts=tuple(f for f in c.facts if not drop(f.fact))
                    )
                    if (record_key, c.semantic_key) in at
                    else c
                )
                for c in record.components
            ),
        )
    return dataclasses.replace(index, records=records)


def c27_species(index: AuthorityIndex) -> AuthorityIndex:
    """*index* typing none of the species traits' schema-40 facts (as C27)."""
    where = {*ACTIVE, ANCESTRY, STONECUNNING}
    schema_40 = {
        e["fact"]["family"]
        for e in _entries()
        if (e["record_key"], e["component_key"]) in where
    } - _C27_FAMILIES
    return without_families(index, *schema_40)
