# CRD Issue 15d (#231) M1: the GameMaster's Heroic Inspiration award on recorded C25

**Status: focused diagnostics only.** This is not acceptance, and it is not full-gate or CI evidence.

Branch `crd-15d/m1-inspiration-c25`, base `fb8428f3`, uncommitted working tree shared with peers. I made no git writes. Nothing was published or activated outside pytest temporary stores, and no live provider was used.

Working note and handoffs: `.claude-pr/m1-award-scratch/award.md`.

## Authority

- **SRD 5.2.1 text.**
  - `playing-the-game.md`:417-425: the GameMaster can give Heroic Inspiration, and a character has at most one.
  - `rules-glossary.md`:865-869: a duplicate goes to a player character who lacks it, otherwise it is lost.
- **Recorded C25** (`oracles/srd-5-2-1-corpus-8781d4e0-a3b-c25.json`, SHA-256 `f0bb90a4…d54c`, projection `bca371d8-c6cb-56de-a846-c5a08bf1e119`, schema 37). The recorded file's SHA differs from the preview's `97e3e382…bf86`: recording re-stamps the review evidence (`record.out.txt`), and the projection is equal.
  - It types `play.d20_tests/gaining_heroic_inspiration` as one field-less `heroic_inspiration_award` (`HeroicInspirationAwardFact`).
  - The component keeps `gamemaster_latitude`. When and why to award stays the GameMaster's; the code adds no threshold.
- **Limit and spend:** C19 `only_one_heroic_inspiration` (`at_most 1`) and the C23 reroll, both unchanged.
- **Certification** (peer-owned): `capability.certify_award` over `AWARD_RULES`.
  - C24 pin: `3579333e…5406`.
  - C25 pin: `e57636d0…52da`.
  - `CERTIFIED_RELEASE` is `bca371d8-…`; the certification owner moved both.
  - Positive tests patch nothing: `c25_selected` asserts the certified values and returns recorded C25. Only the negatives patch (C24, before certification, the malformed `_pinned` shapes).
- **ADR-015b** (pauses, 15b-34 resume guard, Group 17 contests, Group 18 checkpoints, Final Audit Projection), amended by the status note of 2026-12-19 (proposed) for the award through a pause; **ADR-015c** (one player character).

## Behaviour

1. **Proposal.** `heroic_inspiration_award {reason}` (1-400 characters, extra fields forbidden). It has no recipient, so it goes to the story's character only: no NPC transfer, no stacking.
2. **Before any die** (`inspiration.check`), the Turn fails and nothing is written on any of these:
   - another release or a moved pin;
   - an override on either rule, or elsewhere in `play.d20_tests` except authentic S1;
   - the award untyped (C24) or in another shape (two facts, any field);
   - the limit not exactly one;
   - an unrecorded holding;
   - a contest in the Turn: Group 17 audits contests from the event ledger, which a die-less record does not join. This is the only Turn shape that refuses the award.
3. **After the Turn's operations** (`held_after`, `record`): gained or lost, settled on the holding the Turn's own records left. A hidden spend followed by the award gives gained; a same-Turn gain gives lost. The award is never spent on that Turn's dice.
4. **Delivered** as the Turn's last record, audited (`rpg_roll_audit`), applied and rolled back with the Turn:
   - in a Turn with no roll, Experience Points included;
   - beside rolls that resolve without a pause;
   - in a move interrupted for a Reaction. Its triggers are code-found and may be hidden creatures, so they never refuse the award;
   - after a fall the move adds. `_with_fall` takes the award off before the fall (so the fall's reroll never spends it) and gives it again after the fall's record (`inspiration.given`).
   - The award never costs an extra Turn.
5. **A pausing Turn keeps it** (a reroll offer, keep-going, any decision or player die; the ADR-015b status note of 2026-12-19):
   - `finished()` puts the reason on `SequenceStart.award`, which becomes `_Plan.award` in `plan_json` (backend only).
   - Delivery checkpoints give nothing.
   - The final delivery (`orchestrator._resume`, `due` unset) runs `inspiration.given`:
     - certification is checked again;
     - the outcome is settled on the holding the undelivered records leave;
     - the award is applied with them;
     - one die-less row is written after `sequences.complete`, in the same transaction.
   - Exactly once, through the completion compare-and-swap. A failed resume rolls back, and the retry gives it once. A replay is refused.
   - A fall that asks the Sojourner carries the award on its own sequence.
6. **Hidden context.**
   - The Writer gets fixed code text. Beside a hidden roll, that text does not tell gained from lost.
   - The reason stays only in the GameMaster's proposal, the backend audit row and, while pending, the sequence's backend `plan_json`.

## Prompt contract (v48, `docs/prompts/rpg_adjudication.md`; tool text in `caller.py`)

- **Award:** timing; a paused Turn's award lands once after its last roll (never award it again for the same deed); a contest refuses it; the duplicate rule; no request-driven awards.
- **Auras** (per `.claude-pr/m1-award-scratch/auras.md`):
  - naming a holder in `auras_in_range` applies its aura, so name only allies within reach (10 ft, or 30 ft from Paladin 18);
  - give the list for a Charmed or Frightened roller's ordinary check or attack while a Courage or Devotion holder is in the story;
  - one list covers at most one saver other than the holder.

## Runs (`venv/Scripts/python.exe scripts/run_focused_tests.py`, after C25 was recorded, certified and C24 superseded)

| Target | Result |
|---|---|
| `tests/pipeline/rpg/test_inspiration_award.py` | **15 passed** |
| `tests/pipeline/orchestrator/test_heroic_inspiration_award_turn.py` + `tests/ingestion/mechanical/test_heroic_inspiration_award_on_published_release.py` | **13 passed** (8 min 18 s) |
| Neighbours: `test_adjudication_service`, `test_bounded_checks`, `test_experience_award_turn`, `test_primal_specialty_turn`, `test_reroll_turn`, `test_aura_turns`, `test_contests`, `test_xp_advancement_on_published_release` | **196 passed, 3 failed** (see below) |
| Earlier, before the pause carry (superseded): the three award files + `test_falls` + `test_relentless_fall_turn` | 71 passed |
| **Final, the pause carry, on the settled tree:** the three award files + `tests/pipeline/rpg/test_falls.py`, `tests/pipeline/orchestrator/test_relentless_fall_turn.py`, `tests/pipeline/rpg/test_opportunity_attacks.py`, `tests/pipeline/orchestrator/test_reroll_turn.py`, `tests/pipeline/orchestrator/test_opportunity_attack_turn.py` | **145 passed** (10 min 46 s) |
| Ruff on the changed files and `src/afterworlds/pipeline`; `mypy src/` (full, 379 files), after the last source edit | clean |

The neighbour row above (196 passed, 3 failed) predates the pause carry and was not rerun in full. Its three failures are in the aura peer's file, explained below. Hashes at the final run: `final-hashes.txt`.

### What the witnesses prove

**Rule tests, on recorded C25 with nothing injected:**
- The real fact has no field, and `certify_award` gives the C25 pin.
- Gained, with provenance: certification, digests, binding `bca371d8`.
- A duplicate is lost, and the hidden-Turn wording is neutral.
- Spend then award gives gained; gain then award gives lost; another character's effect is ignored.
- Refusals:
  - an unrecorded holding;
  - two facts, or a fact with a field (`unsupported_capability`);
  - the limit absent or two;
  - an override elsewhere in the record, on either rule, or removing the award;
  - another release.
- S1 keeps the award.
- C24's content (lifted to schema 37) under C24's certification refuses by name (`missing_authority`).
- A story still bound to C24 is another release.
- C25 before its certification is refused at both steps: release unmoved, then pin unmoved.
- No operation's fingerprint moved from C24 to C25.

**Delivered Turns** (real orchestrator, pass, sequences and database; C25 recorded):
- A no-roll award is delivered, audited once and reloaded, and its reroll is spent on a later attack.
- Beside a shown attack: delivered in the same Turn, the last view and audit row, with no pause.
- A hidden natural 1 spends it under the standing preference, then the award gives gained. The Writer is not told "lost" or "reroll".
- **A Turn that pauses** (held, a shown 4 offering the reroll), run with the reroll taken and with it declined:
  - on the announce Turn, nothing is given and the sheet is unchanged; the Writer gets no award text, and the player's pending view has no reason;
  - the resume gives it once, after the attack's last die:
    - reroll taken: the held one is spent, then the award is **gained** (`before: false`);
    - reroll declined: the award is **lost** (`before: true`);
  - its audit row is last, on the resume Turn's id;
  - a replayed resume is refused, and still one award;
  - the MARKER reason is in no table except `rpg_roll_audit` and `action_resolution_sequences`, and in no log line.
- **A resume whose award pin moved** (negative, patched): the delivery fails `[incompatible_certification]` before anything lands, with no spend and no row. Back on the certified pin, one gained award is given.
- **A failed resume** (Writer down) rolls back the spend and the award. The retry gives one gained award.
- A failed no-roll delivery rolls back; the retry awards once.
- A duplicate is lost.
- C24 refuses with and without a roll, before any die.
- Beside a contest (S1 binding) the award is refused before any die, and nothing is written.
- **Beside a fall** (fall rig, raging Barbarian 11 on recorded C25): the audit is `Falling 10 ft` then the award, gained, and the reason never reaches the Writer.
- **A fall that asks Relentless Rage's question:**
  - the announce Turn gives nothing;
  - the resume gives the award after the fall and the save, once, on the resume Turn;
  - a replayed resume is refused.

**Adjudication service, a move interrupted for a Reaction** (the goblin's Opportunity Attack hits):
- with no sequence, the award follows the hit, gained, and `stopped_by` is unchanged;
- when the hit asks the Sojourner to keep going, `SequenceStart.award` holds the reason, the Turn's records and views carry no award, and no view carries the reason.
- **Not witnessed end-to-end:** no delivered Turn resumes a checkpointed interrupted move with an award pending, or delivers its later pause (`due`, which gives nothing). The move-interrupt rigs script adjudication instead of running the service, so carrying an award would need a new rig. Those paths run the same `_resume` and checkpoint code the reroll pause proves.
- Malformed awards (a recipient, empty, over 400 characters, an extra field) fail closed. The MARKER is in no result, log or table.

**HTTP on a temporary store publishing the committed C25 through the real gate** (`g1_store`):
- C25 under C24's certification is refused and writes nothing.
- Certified, the story is bound to `bca371d8`:
  - the award is delivered, its row bound to C25, and reloaded;
  - the Writer request carries the fixed sentence;
  - the forged holding is refused on `advance`/`repair` (422);
  - a duplicate is lost;
  - the reroll is spent through `/rpg/decisions` and `/rpg/sequences/{id}/resume`;
  - an award beside a shown check is delivered with nothing pending;
  - Experience Points plus the award land together;
  - held, an award beside a check that offers the reroll pauses the Turn:
    - no award row yet, and no reason on any player route during the pause;
    - kept through `/rpg/decisions`, then `/resume` gives it once (lost).
- Across the story, the MARKER is absent from:
  - every non-GameMaster provider request;
  - every player route (`pending-interaction`, `sheet`, `visible-state`, `turns`);
  - the logs;
  - every table except `rpg_roll_audit` and `action_resolution_sequences`.

### The three neighbour failures (not this change)

All three are in the aura peer's `tests/pipeline/orchestrator/test_aura_turns.py`:
- `test_an_immune_holder_is_hit_and_not_charmed[aura-of-devotion]`
- `test_an_immune_holder_is_hit_and_not_charmed[mindless-rage]`
- `test_a_paladin_6_saves_against_a_breath_with_its_aura`

**Cause:** that file overlays stand-in aura facts on the selected release. The selected release is now recorded C25, which already types them, so each component carries two facts. `auras.py` then refuses the shape: `unsupported_capability … typed in a shape this runtime does not execute`. This is the aura owner's to switch to recorded C25, as was done here for the award. The files involved are not mine.

### Leak readers checked

- `rpg_roll_audit` is read by:
  - `roll_evidence` and `ooc_outcomes`, which skip rows with an empty `expression`;
  - `creature_rewards`, which describes only rows that kill a creature;
  - `rpg_sheet._gm_awarded`, which reads only the operation.
- `operations/export.py` excludes "hidden RPG mechanics/audit" from Story exports.
- `operations/disposal` and `operations/lifecycle` delete rows; they do not show them.
- The refusal and schema-failure texts never carry the reason.

### C24 refusal: where it is now proved

With C25 recorded, the committed path can no longer publish C24. So:
- the HTTP C24 control became "C25 published under C24's certification: refused";
- the untyped-C24 refusal by name is proved at rule level and on the delivered-Turn rig, on recorded C24's content lifted to schema 37 under C24's certification.

### File hashes (SHA-256, at the time of the runs; peers edit the same tree)

| File | SHA-256 |
|---|---|
| `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c25.json` | `f0bb90a4f05dd71eda554cbcb6174cc8aeced30c239becb13bb3c16a5839d54c` |
| `src/afterworlds/pipeline/rpg/capability.py` (peer, read only) | `94652f8b7ba28d0e56ce7ae3017e6757475fdaae0dd73688fdad7ba676a7950a` |

The changed files were hashed again at the final run; see `final-hashes.txt`.

## Not run

- the full `pytest` with coverage. `mypy src/` in full did run after the last source edit: clean, 379 files;
- the wider neighbour batch (aura, contest, Experience Points, primal specialty) after the pause carry;
- pip-audit, detect-secrets;
- CI, Codex review;
- Graphify (denied in this session).

## Owner residue

- **The ADR-015b amendment needs acceptance with this PR** (status note of 2026-12-19, proposed). It has two parts:
  - the GameMaster's reason is held in the existing backend `action_resolution_sequences.plan_json` while the award is pending;
  - a final delivery writes one die-less `rpg_roll_audit` row with no event behind it. It is the only exception to "every final-delivery row is projected from a `RollEventPayload`".

  There is no new table, column, migration, event kind or owner. The alternative was a typed award event on the ledger: a new event kind, wider than this needs.
- **Invariant 11 (reconstructable from explicit logs):** a pending award lives only in `plan_json`, and its audit row has no ledger event behind it. This is the tradeoff being accepted.
- **Narrow hidden-wording edge:** on a fall's own sequence the resume's neutral wording looks only at that sequence's records. A hidden reroll spend delivered in the announce Turn no longer makes the award's text neutral.
- **Contests still refuse an award in the same Turn.** A contest's audit is its participant ledger (Group 17).
- **Pre-existing, not changed:** a Finesse pre-roll choice (`sequence._adjusted`) rebuilds the plan and drops `continuation`, `delivered`, `unreached`, `route_choice` and `fall`. Only `award` was added to what it keeps. This belongs to the sequence owner.
- **The duplicate is lost unasked** with one player character (ADR-015c).
- **Visible holding** and the hidden-roll preference for awarded characters belong to the UI/DTO peer. Keep `inspiration.LABEL` and `inspiration.AWARD` stable: `services/rpg_sheet._gm_awarded` reads them.
- **The certification peer's probe** (`review-15d-m1/m1-c25-cert/probe/probe_reads.py`) still calls the removed `inspiration.award` / `_BY`.
- **Shared files:** the #251 regression engineer edits `sequence.py` and `steps.py` (rerolls bound per operation). Our hunks are separate, and I did not touch theirs.
