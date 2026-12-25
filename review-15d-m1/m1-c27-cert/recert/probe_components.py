"""Print the source spans of named components on the selected release, to tie
each governed key to its printed text (#231 M1, C27 certification).

    venv/Scripts/python.exe -I review-15d-m1/m1-c27-cert/recert/probe_components.py \
        glossary.ready play.actions
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.dont_write_bytecode = True


def main() -> None:
    sys.path[:0] = [str(REPO / "src"), str(REPO)]
    from tests.services.dnd5e_state.builders import real_index

    index = real_index()
    for record_key in sys.argv[1:]:
        record = index.record(record_key)
        assert record is not None, record_key
        for c in record.components:
            fields = {
                k: v
                for k, v in vars(c).items()
                if "span" in k or "line" in k or "handling" in k
            }
            print(record_key, c.semantic_key, fields)
            for ef in c.facts:
                print("   fact:", ef.fact)


if __name__ == "__main__":
    main()
