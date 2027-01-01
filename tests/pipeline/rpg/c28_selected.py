"""Negative controls on the selected C28 release -- CRD Issue 15d (#231) M2.

The selected release types the schema 40 facts itself, so tests read it
unchanged. These variants remove a fact of one landed class from a component
(:func:`without`), or put another in its place (:func:`overridden`), in
memory only, so each reader's named refusal stays proven.
"""

from __future__ import annotations

import dataclasses
import inspect
from typing import Any

from afterworlds.ingestion.mechanical import representation
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.rules_authority.application import EffectiveFact


def fact_class(family: str) -> type:
    """The landed fact class of *family*."""
    [found] = [
        c
        for c in vars(representation).values()
        if inspect.isclass(c) and str(getattr(c, "FAMILY", "")) == family
    ]
    return found


def _edited(
    index: AuthorityIndex, record_key: str, component: str, kind: type, add: Any
) -> AuthorityIndex:
    records = dict(index.records)
    record = records[record_key]
    found = [c for c in record.components if c.semantic_key == component]
    assert len(found) == 1, component
    kept = tuple(f for f in found[0].facts if not isinstance(f.fact, kind))
    assert len(kept) < len(found[0].facts), f"{record_key}/{component} types no {kind}"
    added = (
        ()
        if add is None
        else (EffectiveFact(fact_key="c28-override", fact=add, span_ids=("c28",)),)
    )
    records[record_key] = dataclasses.replace(
        record,
        components=tuple(
            dataclasses.replace(c, facts=(*kept, *added)) if c is found[0] else c
            for c in record.components
        ),
    )
    return dataclasses.replace(index, records=records)


def without(
    index: AuthorityIndex, record_key: str, component: str, kind: type
) -> AuthorityIndex:
    """*index* with every *kind* fact removed from *record_key*/*component*."""
    return _edited(index, record_key, component, kind, None)


def overridden(
    index: AuthorityIndex, record_key: str, component: str, fact: Any
) -> AuthorityIndex:
    """*index* with *record_key*/*component*'s facts of *fact*'s class
    replaced by *fact* (a reshaped override)."""
    return _edited(index, record_key, component, type(fact), fact)


def typed(
    index: AuthorityIndex, record_key: str, component: str, kind: type
) -> list[Any]:
    """The *kind* facts the index types at *record_key*/*component*."""
    record = index.records[record_key]
    [c] = [c for c in record.components if c.semantic_key == component]
    return [f.fact for f in c.facts if isinstance(f.fact, kind)]


def _plain(value: Any) -> Any:
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {
            f.name: _plain(getattr(value, f.name)) for f in dataclasses.fields(value)
        }
    if isinstance(value, (tuple, list)):
        return [_plain(v) for v in value]
    return getattr(value, "value", value)


def candidate_payloads(record_key: str, component: str, family: str) -> list[Any]:
    """The reviewed candidate's payloads of *family* at the component."""
    from tests.pipeline.rpg.c28_pending import _entries

    return [
        {k: v for k, v in e["fact"].items() if k != "family"}
        for e in _entries()
        if (e["record_key"], e["component_key"]) == (record_key, component)
        and e["fact"]["family"] == family
    ]


def as_candidate(
    index: AuthorityIndex, record_key: str, component: str, kind: type
) -> bool:
    """Whether the selected release types *kind* at the component exactly as
    the reviewed candidate does (the candidate stays the reviewed source)."""
    reviewed = candidate_payloads(record_key, component, str(kind.FAMILY))
    found = [_plain(f) for f in typed(index, record_key, component, kind)]
    # A landed optional field the candidate's payload omits reads as unset.
    found = [
        {k: v for k, v in f.items() if k in r or v is not None}
        for f, r in zip(found, reviewed, strict=False)
    ]
    return bool(found) and len(found) == len(reviewed) and found == reviewed
