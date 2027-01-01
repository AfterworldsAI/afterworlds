# M2 inventory reconciliation (CRD Issue 15d, #231)

This is planning and regression tooling for M2. It decides no disposition,
moves no milestone and credits no row. M1 is not accepted. The findings are
in [m2-scope-findings.md](m2-scope-findings.md).

## Files

| File | Role |
| --- | --- |
| [m2_inventory.py](m2_inventory.py) | An offline, read-only CLI that uses only the standard library. It does not import `afterworlds` and runs no tests. |
| [triage.json](triage.json) | Reviewed, ordered scope rules (the first match wins), plus implementation review flags, clause splits and known answers. |
| [expected.json](expected.json) | Pinned digests and counts. Drift from them fails `check`. |
| `out/` | Generated output (the CSV and the record list). Git ignores it; regenerate it on demand. |

## Run (from any directory, Python 3.12)

```text
python -B review-15d-m2/preparation/inventory/m2_inventory.py summary    # reconciliation, M2 partition, areas, splits, flags
python -B review-15d-m2/preparation/inventory/m2_inventory.py check      # exit 1 on any error or drift
python -B review-15d-m2/preparation/inventory/m2_inventory.py selftest   # 17 mutation controls + 5 parser cases
python -B review-15d-m2/preparation/inventory/m2_inventory.py csv        # out/m2-planning.csv (5,803 rows)
python -B review-15d-m2/preparation/inventory/m2_inventory.py records    # records whose components differ
python -B review-15d-m2/preparation/inventory/m2_inventory.py diff --ref <git-rev>   # tag/disposition changes
python -B review-15d-m2/preparation/inventory/m2_inventory.py pin        # re-pin expected.json after a reviewed change
```

## Checks performed

- **Identity.** The
  [inventory](../../../docs/architecture/issue-15d-srd-inventory/inventory.json)
  is checked against the oracle named in its header, never against itself.
  - The oracle file's SHA-256 must equal `header.oracle_sha256`.
  - The id set is rebuilt from `representation.records` and `components`.
    Each id must appear exactly once.
  - These are errors: a missing, duplicate or unknown row, an orphan
    component, and an anchor that is not a line of the pinned SRD Markdown.
- **Triage.**
  - Every row must match a rule. The `keep-tag` catch-all matches only rows
    tagged M1, M3 or M4, so an M2-tagged row that no rule places is an
    error.
  - A rule that matches nothing is stale.
  - A rule may not use the scope `queue`: no row is left undecided.
  - Each split must state its M2 share and its deferred share. Each row it
    lists must exist and have scope `split`.
  - Each review flag must be used by at least one rule, and each rule's flag
    must be defined.
  - Every split and flag anchor must be a line of the pinned SRD.
- **Partition.** Every M2-tagged row (1,960 of them) must have the delta
  `in`, `partial`, `out:M3` or `out:M4`. Anything else is an error.
- **Known answers.** The reviewed rows in `known` must keep their expected
  scope, level, delta and flags. These rows guard level derivation and rule
  order. Examples:
  - Rogue Evasion → M4 at level 7.
  - Sneak Attack → `into:M1`.
  - Paladin's Smite → M3.
  - Dwarf Darkvision → M2.
  - Arrows → M2, Coin Values → M2, and Net → `split` (S-creation-purchase).
- **Drift.** The inventory digest and the counts by tag, disposition, scope,
  delta and rule hit are compared with `expected.json`. Any change stops
  `check` until someone reviews the triage and re-pins; examples are a
  successor oracle, a retag or a disposition move.

## CSV columns (labels, not claims)

| Column | Meaning |
| --- | --- |
| `tag` | The inventory milestone, which is the generator's provisional family tag ([srd_inventory.py](../../../src/afterworlds/pipeline/rpg/srd_inventory.py) `provisional_milestone`). |
| `scope` | This plan's call: `M1`–`M4`, or `split`. A `split` row has clauses in more than one milestone, or it is a record with mixed components that include M2. |
| `delta` | One of: `in`; `partial`; `out:Mx` (tagged M2 but not M2 work); `into:Mx` (tagged Mx but M2 work); or `related` (M2 depends on the row). |
| `split` | The split id from [triage.json](triage.json) `splits`, which states the M2 share and the deferred share. |
| `review_flag` | An implementation review flag (`IR-…`). M2 owns the row, but a named clause needs review during implementation. |
| `level`, `level_src` | The class level. It comes from the row's own `#### Level N:` source line (`own`), from its record's components (`record`), or from a subclass introduction (3). |
| `higher_levels` | Levels above 5 named in the row's source lines, or `table` when a clause scales by a Features-table column. Such a row stays `open` until complete v1. M2 adds per-level evidence notes for levels 1–5; see finding F5. |
| `evidence` | The strongest join that exists today: `guard`, `linked-open`, `cert-input`, `code-mention` or `none`. A `cert-input` row is an input of an operation's certificate fingerprint; that is a dependency, not proof. |
| `certificate_inputs`, `handling`, `judgment`, `sources` | Copied from the generated half of the inventory. |
| `heading_only` | Every source line of the row is a Markdown heading. Such a row is a candidate for the Owner's nonmechanical batch. |
| `proof` | "N linked (binding+digest match; not run)". The tests are not run here, and this is never a pass. |
| `reviewed_levels` | Class levels in `advancement.REVIEWED_LEVELS` that list this record, parsed statically. |
| `code_mentions` | Production files containing the id as a string literal. A mention does not mean execution, and keys built by concatenation are missed. |

## Limits

- The tool reads only the first line of each source span. A multi-line span
  or a table can therefore hide a higher-level clause; class progression
  tables, for example, are not scanned.
- `code_mentions` is lexical. It misses keys built by concatenation, such as
  `prose_holds._M + "troll.troll"`.
- The triage rules are the plan's reading of #231's milestone text and the
  cited SRD lines. Codex should review them as data.
