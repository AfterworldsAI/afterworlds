# M2 preparation: authority and coverage (CRD Issue 15d, #231)

This folder holds planning material and read-only tooling, bound to merged #266 (`98469ace`), C27, `15b-manifest-24` and `15b-d20-33`.
* It contains no product code, tests, inventory edits, recording or certification.
* M1 is not accepted.
* Nothing here is acceptance credit.

Start with [`m2-plan.md`](m2-plan.md), then [`contract-notes.md`](contract-notes.md).

| File | What it is |
| --- | --- |
| [`m2-plan.md`](m2-plan.md) | The plan: class and shared-rule status, prioritized data and runtime work, the GameMaster/deterministic split, successor and recertification outlook, decisions to surface, limitations |
| [`contract-notes.md`](contract-notes.md) | Proposed contract notes: the disposition review; Hit Point Dice and Lay on Hands under the existing decision protocol; progression with casting deferred; readiness of Tactical Mind, Sneak Attack and Extra Attack |
| [`data/readiness.json`](data/readiness.json) | Hand-written contracts behind the notes: quotes, current C27 families, required data, falsifiers, the published tests that flip or must keep passing, certificates, derived readings, the Owner's Lay on Hands decision with test vectors LOH-1…9; no Owner question pending |
| [`data/m2-coverage.json`](data/m2-coverage.json) | Generated. Contents: binding; 80 class rows (levels 1–5, six classes and their records, SRD subclasses); shared groups with C27 components, inventory rows and runtime constants naming each record; table-column, cell-value and heading reconciliation; the recertification lower bound and other pins; release pins; test leads; M2-tagged rows outside the probe, by kind. Components and inventory rows are summarized, not copied. |
| [`data/runtime-status.json`](data/runtime-status.json) | Hand-reviewed status (executes / guard / gap / unknown), each with a quoted code site |
| [`data/examples.json`](data/examples.json) | 16 hand-verified source-to-C27 examples (EX-01…EX-16) |
| [`data/proposed-facts.json`](data/proposed-facts.json) | Prioritized proposals P0–P3 for one integrated M2 candidate |
| [`tools/m2_probe.py`](tools/m2_probe.py) | The probe. It parses with `ast` and imports and executes nothing from `afterworlds` |

## Check against the checkout

With Python 3.12 and the standard library only (any working directory):

```
python review-15d-m2/preparation/authority/tools/m2_probe.py --check
```

It exits 0 only when every one of these holds:
* The regenerated data equals `data/m2-coverage.json`.
* The binding matches. This covers:
  * the oracle digest, schema, package and release;
  * the oracle files left after `oracle.py`'s supersession, which must be C27 alone;
  * the manifest and adapter;
  * agreement with the inventory header.
* Every class-table column has a reviewed authority mapping, and every typed column's level 1–5 cells equal C27.
* The scope matches the `classes.md` level headings.
* Every quote in the hand-reviewed files is still present in its file.
* Every example's and readiness item's C27 families (and example values) are unchanged.
* Every test function that `readiness.json` names exists.
* Every proposal target exists in C27.

After an intended change to C27, the code or the hand-reviewed files, rerun with `--write`. Then review the diff.
