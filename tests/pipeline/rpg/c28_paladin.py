"""C28 (schema 40) Paladin facts for tests only — CRD Issue 15d (#231) M2.

:mod:`afterworlds.pipeline.rpg.channel_divinity` reads Channel Divinity,
Divine Sense and Sacred Weapon as landed schema 40 classes, which the
selected C28 release types itself. The reviewed candidate
(``review-15d-m2/native-c28/candidate/c28.json``) stays the source: its
consumed rows are pinned by digest, and the selected release must type each
exactly as it does (:func:`mismatches`).
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from tests.pipeline.rpg.c28_pending import _entries
from tests.pipeline.rpg.c28_selected import as_candidate, fact_class

PALADIN: tuple[tuple[str, str], ...] = (
    ("classes.paladin.channel_divinity", "channel_divinity"),
    ("classes.paladin.channel_divinity", "divine_sense"),
    ("classes.paladin.oath_of_devotion.sacred_weapon", "sacred_weapon"),
)
#: SHA-256 of the consumed rows' facts, canonical JSON in :data:`PALADIN` order.
CONSUMED_SHA256 = "7a6997af883602b4ea7aaae40e8b174931f849a7ca535b44265d2d312b33971f"  # pragma: allowlist secret  # noqa: E501


def consumed() -> list[dict[str, Any]]:
    return [
        e["fact"]
        for where in PALADIN
        for e in _entries()
        if (e["record_key"], e["component_key"]) == where
    ]


def consumed_digest() -> str:
    canonical = json.dumps(consumed(), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def mismatches(index: AuthorityIndex) -> list[str]:
    """Each consumed (component, family) *index* does not type exactly as
    the candidate does; empty on the selected C28 release."""
    out = []
    for where in PALADIN:
        families = sorted(
            {
                e["fact"]["family"]
                for e in _entries()
                if (e["record_key"], e["component_key"]) == where
            }
        )
        out += [
            f"{where[0]}/{where[1]}:{f}"
            for f in families
            if not as_candidate(index, *where, fact_class(f))
        ]
    return out
