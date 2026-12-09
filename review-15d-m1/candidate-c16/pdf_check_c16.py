"""CRD Issue 15d -- raw candidate C16 against the official SRD 5.2.1 PDF.

REVIEW MATERIAL ONLY. Reads ``docs/sources/DnD5_5e_SRD_CC_v5_2_1.pdf`` with
the project's pinned ``pdfplumber`` and compares every printed CR line with
the candidate's facts, as a multiset (the PDF's two-column reading order is
not the markdown's line order). Writes ``pdf_check.json``.

    python review-15d-m1/candidate-c16/pdf_check_c16.py
"""

from __future__ import annotations

import collections
import hashlib
import json
import re
import sys
from pathlib import Path

import pdfplumber

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
PDF = REPO / "docs/sources/DnD5_5e_SRD_CC_v5_2_1.pdf"
CR = re.compile(
    r"CR (\S+) \((?:XP ([\d,]+)|([\d,]+) XP)(?:, or ([\d,]+) in lair)?; PB ([^)]+?)\)"
)


def main() -> None:
    cand = json.loads((HERE / "c16.json").read_text(encoding="utf-8"))
    printed = []
    with pdfplumber.open(PDF) as pdf:
        for page_no, page in enumerate(pdf.pages, start=1):
            text = " ".join((page.extract_text() or "").split())
            for m in CR.finditer(text):
                cr, xp, xp_after, lair, pb = m.groups()
                printed.append(
                    {
                        "page": page_no,
                        "cr": cr,
                        "xp": int((xp or xp_after).replace(",", "")),
                        "in_lair": int(lair.replace(",", "")) if lair else None,
                        "pb": pb.replace("’", "'"),
                        "value_before_xp": xp_after is not None,
                    }
                )

    def key(x: dict[str, object]) -> tuple[object, ...]:
        return (x["cr"], x["xp"], x["in_lair"], x["pb"])

    pdf_set = collections.Counter(key(x) for x in printed)
    md_set = collections.Counter(
        (
            f["printed"]["challenge_rating"],
            f["fact"]["experience_points"],
            f["fact"]["in_lair"],
            f["printed"]["proficiency_bonus"],
        )
        for f in cand["facts"]
    )
    archmage = [x for x in printed if (x["cr"], x["xp"]) == ("12", 8000)]
    out = {
        "pdf_sha256": hashlib.sha256(PDF.read_bytes()).hexdigest(),
        "pdf_cr_lines": len(printed),
        "candidate_facts": len(cand["facts"]),
        "multisets_equal": pdf_set == md_set,
        "only_in_pdf": sorted(map(str, (pdf_set - md_set).elements())),
        "only_in_candidate": sorted(map(str, (md_set - pdf_set).elements())),
        "pdf_value_before_xp": [
            [x["page"], x["cr"], x["xp"]] for x in printed if x["value_before_xp"]
        ],
        "pdf_cr_12_xp_8000": [[x["page"], x["pb"]] for x in archmage],
        "pdf_in_lair_lines": sum(x["in_lair"] is not None for x in printed),
        "pdf_cr_none_lines": sum(x["cr"] == "None" for x in printed),
    }
    (HERE / "pdf_check.json").write_text(
        json.dumps(out, indent=1, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    ok = (
        out["multisets_equal"]
        and out["pdf_cr_lines"] == 336
        and len(out["pdf_value_before_xp"]) == 4
        and out["pdf_cr_12_xp_8000"] == [[305, "+4"]]
    )
    print("PDF check", "passed" if ok else "FAILED", json.dumps(out)[:600])
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
