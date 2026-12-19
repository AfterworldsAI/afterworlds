"""Write the queued-reply bodies for the hands-on playtest (section 1 of the
README): the setup Writer's two Dwarf Fighter proposals, built exactly as
``test_m1_playtest_on_published_release`` builds them. Each file is a body
for ``POST /__e2e__/provider/rpg_setup_writer`` on
``scripts/e2e_spine_server.py`` (test double; temp store only).

    python review-15d-m1/m1-playtest/owner_bodies.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE.parents[1])]

from tests.ingestion.mechanical.test_m1_playtest_on_published_release import (  # noqa: E402,E501
    LEVEL_1_MAX,
    _dwarf_fighter,
)

for name, state in (
    ("setup-writer-illegal.json", _dwarf_fighter(11, resilience=False)),
    ("setup-writer-legal.json", _dwarf_fighter(LEVEL_1_MAX, resilience=True)),
):
    body = {
        "tool_input": {
            "schema_version": 1,
            "gm_text": "Here is your Dwarf as written.",
            "result": {
                "kind": "character_proposal",
                "path": "completed_sheet",
                "character": state.model_dump(mode="json"),
                "unresolved": [],
            },
        }
    }
    (HERE / name).write_text(json.dumps(body, indent=1), encoding="utf-8")
    print("wrote", name)
