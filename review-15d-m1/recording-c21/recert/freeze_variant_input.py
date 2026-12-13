"""Freeze the runtime cases' in-memory C21 variants for the behaviour matrix.

Run once, while recorded C20 is still selected and the variants still exist
(before C21 is selected and the fixtures are retired). Each ``MODULE:FUNC``
returns an ``AuthorityIndex``: the selected release with C21's shapes
injected in memory (``tests.pipeline.rpg.test_danger_sense:c21_variant``).
Each ``MODULE:NAME@COMPONENT`` is a ``{record key: fact}`` dictionary a test
injects on that component through a ``facts_of`` patch
(``tests.pipeline.rpg.test_regeneration:C21@traits``); only its facts are
frozen, as only they were injected. Every component where a variant differs
from the selected C20 index is written, canonically, to
``diagnostic-variant-input.json`` with the variant's module and its SHA-256,
so ``behaviour_matrix.py`` rebuilds the variant from recorded C20 by path
and never imports a test fixture:

    python -c "import sys; sys.path[:0] = ['src', '.']; import runpy; \
sys.argv[1:] = ['tests.pipeline.rpg.test_danger_sense:c21_variant', \
'tests.pipeline.rpg.test_regeneration:C21@traits']; \
runpy.run_path('review-15d-m1/recording-c21/recert/freeze_variant_input.py', \
run_name='__main__')"

Refuses to overwrite an existing input, when C20 is not the selected
release, when a variant removes a fact, and when two variants disagree on a
component.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE))

from behaviour_matrix import (  # noqa: E402
    C20_PROJECTION,
    VARIANT_INPUT,
    canon,
    compact,
)


def component_view(comp: Any) -> dict[str, Any]:
    from afterworlds.ingestion.mechanical.projection import applicability_payload
    from afterworlds.ingestion.mechanical.representation import fact_payload

    return {
        "facts": sorted(canon(fact_payload(f.fact)) for f in comp.facts),
        "applies_when": canon(compact(applicability_payload(comp.applies_when))),
        "handling": comp.handling.value,
    }


def differences(selected: Any, variant: Any) -> dict[str, dict[str, Any]]:
    """Per component the variant changed: its added facts, applicability and
    handling. A variant that removes a selected fact refuses."""
    out = {}
    for key, record in variant.records.items():
        for comp in record.components:
            new = component_view(comp)
            old = component_view(selected.component(key, comp.semantic_key))
            if new == old:
                continue
            gone = sorted(set(old["facts"]) - set(new["facts"]))
            if gone:
                raise SystemExit(f"FREEZE REFUSED: {key} removes {gone}")
            out[f"{key}/{comp.semantic_key}"] = {
                "record_key": key,
                "component_key": comp.semantic_key,
                "added_facts": sorted(set(new["facts"]) - set(old["facts"])),
                "applies_when": new["applies_when"],
                "handling": new["handling"],
            }
    return out


def injected(
    selected: Any, facts: dict[str, Any], component: str
) -> dict[str, dict[str, Any]]:
    """A facts-only injection (``{record key: fact}``, read on *component*
    in place of any selected fact of its family, as ``test_regeneration``'s
    ``facts_of`` patch does): only the added facts, no handling or
    applicability, since the injection sets neither. A selected fact of the
    same family would be replaced, not kept, so it refuses."""
    from afterworlds.ingestion.mechanical.representation import fact_payload

    out = {}
    for key, fact in sorted(facts.items()):
        payload = fact_payload(fact)
        old = component_view(selected.component(key, component))["facts"]
        if any(json.loads(f)["family"] == payload["family"] for f in old):
            raise SystemExit(f"FREEZE REFUSED: {key} replaces a selected fact")
        out[f"{key}/{component}"] = {
            "record_key": key,
            "component_key": component,
            "added_facts": [canon(payload)],
        }
    return out


def main() -> None:
    if VARIANT_INPUT.exists():
        raise SystemExit(f"FREEZE REFUSED: {VARIANT_INPUT.name} exists")
    from tests.services.dnd5e_state.builders import real_index

    selected = real_index()
    projection = str(selected.binding.mechanical_projection_uuid)
    if projection != C20_PROJECTION:
        raise SystemExit(f"FREEZE REFUSED: selected {projection} is not C20")
    components: dict[str, dict[str, Any]] = {}
    sources = []
    for spec in sys.argv[1:]:
        module_name, name = spec.split(":")
        name, _, component = name.partition("@")
        module = importlib.import_module(module_name)
        path = Path(module.__file__ or "").resolve()
        sources.append(
            {
                "variant": spec,
                "file": path.relative_to(REPO).as_posix(),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        )
        variant = getattr(module, name)
        rows = (
            injected(selected, variant, component)
            if component
            else differences(selected, variant())
        )
        for key, row in rows.items():
            if components.setdefault(key, row) != row:
                raise SystemExit(f"FREEZE REFUSED: variants disagree on {key}")
    if not components:
        raise SystemExit("FREEZE REFUSED: no variant changes anything")
    payload = {
        "selected_projection": projection,
        "sources": sources,
        "components": [components[k] for k in sorted(components)],
    }
    with VARIANT_INPUT.open("x", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(payload, indent=1, sort_keys=True) + "\n")
    print(VARIANT_INPUT.name, hashlib.sha256(VARIANT_INPUT.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
