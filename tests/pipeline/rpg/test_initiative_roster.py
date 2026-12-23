"""Issue #211 M2 — the historical creature-Initiative roster is generated, not
chosen: it is exactly the templates whose printed Initiative modifier (pinned
SRD 5.2.1 snapshot) equals the Dexterity modifier of their typed ability row.
No production path reads it; play rolls every printed modifier
(``test_printed_initiative.py``)."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pytest

from afterworlds.ingestion.mechanical.oracle import COMMITTED_ORACLE_DIR
from afterworlds.pipeline.rpg import initiative_roster
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind

_REPO = Path(__file__).resolve().parents[3]
_SNAPSHOT = _REPO / "docs" / "sources" / "community" / "dnd-5e-srd-markdown"
_ORACLE = COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c26.json"
_HEADING = re.compile(r"#{2,4} (.+?)\s*$")
_INITIATIVE = re.compile(r"\*\*Initiative\*\* ([+\-−]\d+) \((\d+)\)")


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def _printed() -> dict[str, list[int]]:
    printed: dict[str, list[int]] = {}
    for name in initiative_roster.SNAPSHOT_SHA256:
        heading = None
        for line in (_SNAPSHOT / name).read_text(encoding="utf-8").splitlines():
            if found := _HEADING.match(line):
                heading = found.group(1)
            if (found := _INITIATIVE.search(line)) and heading is not None:
                value = int(found.group(1).replace("−", "-"))
                printed.setdefault(_slug(heading), []).append(value)
    return printed


def _dexterity() -> dict[str, tuple[str, int]]:
    oracle = json.loads(_ORACLE.read_text(encoding="utf-8"))
    out: dict[str, tuple[str, int]] = {}
    for c in oracle["representation"]["components"]:
        rows = [
            f
            for f in c["facts"]
            if f.get("family") == "creature_ability_score"
            and f["ability"] == "dexterity"
        ]
        if rows:
            row = rows[0]
            mod = row["modifier"]
            if mod is None:
                mod = (row["score"] - 10) // 2
            out[c["record_key"]] = (c["semantic_key"], mod)
    return out


def test_the_snapshot_is_the_pinned_one() -> None:
    for name, digest in initiative_roster.SNAPSHOT_SHA256.items():
        assert hashlib.sha256((_SNAPSHOT / name).read_bytes()).hexdigest() == digest


def test_the_roster_is_generated_from_the_oracle_and_the_snapshot() -> None:
    printed = _printed()
    admitted = {
        key
        for key, (stem, modifier) in _dexterity().items()
        if printed.get(stem) == [modifier]
    }
    assert admitted == initiative_roster.DEXTERITY_ONLY
    # The goblin warrior's printed +2 is its Dexterity 15; the aboleth's +7
    # adds its Proficiency Bonus, so it is off this roster (it still rolls +7).
    assert "monsters.goblins.goblin_warrior" in admitted
    assert "monsters.aboleth.aboleth" not in admitted


def test_a_template_off_the_roster_refuses_as_unsupported() -> None:
    initiative_roster.require("animals.wolf")
    with pytest.raises(AdjudicationRefusal) as caught:
        initiative_roster.require("monsters.aboleth.aboleth")
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
