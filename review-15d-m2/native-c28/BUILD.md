# C28 native builder and delta check (#231 M2): how to run, what is proven

REVIEW MATERIAL ONLY. Nothing here records, selects, publishes or activates anything, and nothing was written to `src/`, a store or a baseline.

Owned files: `build_c28_preview.py`, `delta_check.py`, `.gitignore` (`preview/`) and this file. The candidate, schema patch, tests and recovery lane belong to other workers and were only read.

**Status (30 Dec 2026): pinned to the worker's frozen increment 13 (`.claude-pr/m2-native/frozen-inc13/`, all nine `SHA256SUMS` verified independently), the latest stable freeze.** Ready-for-dry note: `.claude-pr/m2-builder/ready13.md`.

**Increment 13** is increment 12 plus flight, and nothing else. Diffed against inc12: 6 facts added, none removed, qualifiers identical, 3 handling moves and 6 leads added.
* **`flight_rule`** (new family): `glossary.fly_speed/fly_speed_use` (2, :810), `glossary.flying/falling` (2, :806) and `glossary.hover/hovering` (2, :899). `hover_holds_against` names `glossary.flying/falling`, a C27 component. Hovering keeps C27's `contextual_applicability` reason.
* **Two new touched batches, 12 in all:**
  * `movement-closure`: anchor `ba2bae69…`, render `db162c5e…`;
  * `reference-closure`: anchor `c4a017a7…`, render `14cf46bf…`.
  * Both renders come from the worker's `recovery/regen_closure.py` (`69d38758…`, pinned in the freeze) in `review-15d-m2/native-c28/recovery/out/`. Both are now in `RENDER_PINS`, and the builder's own `proposals()` loads them at their C27 anchor identities (schema 15).
* The builder needed only pins: its batch, reference, needle and variant handling is generic, and it produced the flight variants without code changes.

Increment 12 (the Codex inc8 `--dry` fix; still holds):
* Codex's increment-8 `--dry` found exactly one discrepancy: the Channel Divinity DC at classes.md:5599 sat on `breaking_your_oath`. It belongs to `channel_divinity`, whose C27 span `1fa2affa…` [554,679) holds the sentence.
* The worker corrected it in increment 12. The delta now re-derives it there too, independently. Codex ruled that Flurry of Blows' cost staying on its existing `feature_use_cost` is fine (no duplicate).
* Increment 11 was ported and probed on the way to 12. It is not separately pinned: 12 supersedes it.

**Increment 12** has 264 facts on 177 components, and the same 14 qualifier entries on 13 components. New since increment 8:
* the Channel Divinity DC moved to `channel_divinity`; `breaking_your_oath` now holds no C28 fact. `source_corrections.json` is **pinned**, and every mode checks it: each correction's clause is led to exactly its named span on its new component, the refused span is led nowhere, and the lane component states no fact from that line;
* new families:
  * `thrown_restraint` (Net);
  * `pack_contents` (7 packs; item references nested in a list);
  * `armor_don_doff` (`shield_action` names a record);
  * `magical_effect` (Breath Weapon; `of_family` must name a family beside it);
  * `gear_rule` (21 facts on 16 items; `action` and `for_rules` name records, `holds_item` and `requires_item` name equipment);
* `thrown_item_save.starts_burning` on all four thrown items (Alchemist's Fire names C27's Burning damage);
* five `gear_catalogue` facts, with `variant` and `amount` (the Weapons, Armor, Tools and Ammunition tables);
* `light_emission.cone` (Bullseye Lantern).

Increment 8's shapes, still handled:
* **A fact added to a structured C27 component** (`glossary.dodge/benefits_lost`, `facts_added_to_structured`). Its handling stays structured and its accepted `applies_when` stays. It binds no prose, so its own span is its C27 primary component claim (`c4ff6396…`, actions-pilot), as the inc8 lead states.
* **A qualifier scoped to an option** (Help, `option_key: assist_ability_check`). The target fact must be held once in that option's facts.
* **A third membership origin** (`added_obligations.json`, pinned in the worker's `SHA256SUMS`). Its 9 typed rows are each a candidate clause; its 3 Hide rows are C27-existing.
* **Refreshed sources.** Draconic Ancestry's `more_sources` clause is narrowed and its fact is unchanged; the clause gate holds it.

**Superseded status (30 December 2026):** the full run below was made at `f13b049b`, and Codex approved this C28 for recording on its three reports (raw, supplement, delta). See `README.md` and `review-15d-m2/recording-c28/`.

## Full inc13 run and its companion verifier (`verify_c28_report.py`)

**The run.** The full frozen-inc13 run at `f13b049b` wrote:
* the preview `e5bc63b3…`;
* the 12 `*-C28-PROPOSAL.json` files;
* the raw report `preview/c28-preview.unasserted.json` (`a7a86bb8…`).

It then failed two of the builder's assertions. The independent delta passed on that preview.
* **`assert_native`: 6 of 414 variants had no needle-holding finding.** These are `{ancestry_benefit, flight_rule, grapple_rule, item_check, perception_rule, rest_benefit}_dropped`.
  * Each drops one fact from a component that holds 2–6 facts of the same family. The family stays carried, so the needle "requires fact family …, which the component does not carry" cannot hold.
  * Native validation did refuse each one, with 1–2 findings. The needle was wrong, not the validator.
* **`assert_selection`: 124 records changed `component_schema_id`, not the 129 touched records.** The other 5 (`glossary.blinded`, `deafened`, `frightened`, `grappled`, `help`) gain only fact qualifiers. `component_schema_id` does not hash qualifiers.

**The verifier.** The builder, raw report, preview and candidate are unchanged and not rerun. `verify_c28_report.py` (`cdff8fcb…`) imports the pinned builder bytes (`1dfa893e…`) and checks:
1. **Integrity.**
   * the raw report's SHA-256 (pinned, or `--report`/`--report-sha256` for a fresh one);
   * its builder hash, preview bytes, schema, base, every pin, sandbox proof, committed oracles, selector files and store pins;
   * the 12 source proposals and the 12 C28 proposals, by digest and identity;
   * the batch derivation and sweep, recomputed and equal.
2. **Every original assertion, by the builder's own functions:** `assert_control`, `assert_preserved`, `assert_older`, `assert_native`, `assert_selection` and the top-level checks. Only two inputs are substituted, and each is proven first:
   * **The six, natively, in private mode (`--inputs`).** Each one-fact drop, using the builder's own editor, must produce exactly these findings, no more and no fewer:
     * `provenance fact[record, component, fact_key]: claim for an undeclared element`;
     * for flight and ancestry only, where the dropped fact was the family's only reading of a span: "expected rule … requires fact family '…' read from [span], and the component carries no fact of that family read from there".

     A true whole-family drop of each component is added. It must hold the original needle and each dropped fact's own claim finding. The other 408 variants come from the raw report unchanged; each must still hold its needle, and their digest is recorded.
   * **Selection, as exact sets over all effective records:**
     * `component_schema_id` changed on exactly the 124 fact records, equal to the report's list;
     * fact qualifiers, in direct and option scope with their applicability: C27's 12 all kept, plus exactly the candidate's 16 on 14 entries;
     * every component and option applicability unchanged;
     * the 5 qualifier-only records exactly, and the union exactly the 129 touched records.

     `assert_selection` then runs with that proven union.
3. **Outputs.** It writes a distinct supplement: `preview/c28-supplement-a7a86bb84366.unasserted.json` first, then, after every assertion, write-once `reports/c28-supplement-a7a86bb84366.json`. Both are labelled SUPPLEMENT; neither is the builder's report. Without `--inputs` it is a store-free diagnostic: it writes nothing and exits 3.

**Evidence here (store-free, not the private run).**
* The diagnostic on the prior report took 258 s and ended in exit 3, as designed. Everything except the six held:
  * integrity;
  * the original control, preservation, older-schema and selection assertions;
  * every selection-set check: 124 / 12→28 / 16 on 14 / applicability unchanged / 5 / 129.
* `.claude-pr/m2-builder/six_expect.py` (→ `six-expect.json`, `194f8f0f…`) computed the six expected finding sets from the preview alone. Their counts equal the raw report's native counts: ancestry 2, flight 2, and 1 for each of the rest. The extra findings are on spans `f38dab6d…` (Goliath giant_ancestry) and `33d3e633…` (fly_speed_use).
* Black, Ruff and mypy `--strict` (sandbox-inc13) are clean.

**Finding (not fixed here; the builder bytes are frozen):** the original `{family}_dropped` needle is wrong for any component holding two or more facts of the family. `component_schema_id` ignores qualifiers. The C29 builder must not copy either assumption.

## What the builder does (a port of `review-15d-m1/native-c27/build_c27_preview.py`)

The chain is C27's. The base is recorded C27 (schema 39), lifted by `5d-lift-schema-39-to-40`. Each touched batch is excised claim-based and its new proposal is accepted natively with SIMULATED evidence, in C27 anchor order. The control replays every loaded batch with nothing added and must give back C27 lifted. The run then covers the gate, reconstruction, selection and certification.

* **Batches.** The touched batches are fact components ∪ qualifier components, each read back from C27's acceptance records through prose bindings. They must equal the candidate's `batches` and `batch_anchors`.
* **Renders.** `RENDER_PINS` is a registry of every pinned render.
  * Each `--proposal BATCH=PATH` is checked three ways: its rendered SHA, its identity against C27's anchor (`load_proposal(expected_identity=…)`), and its schema.
  * A touched batch with no pin is refused.
  * `--dry` and the full run require every touched batch. In increment 12 that is all 10, including `core-play-dependencies`. The renders and pins are unchanged since increment 4.
* **Facts.** Spans are per fact and per clause, from the pinned `span_leads.json`, which must name this candidate's SHA.
  * Each lead's `clauses` must equal the fact's `source` then `more_sources` exactly, in order, and its span set must be exactly those clauses' spans.
  * `table_sources` are re-read against the SRD (line, quote and clause) but never claimed, because the table cells sit outside the component's bound spans.
  * A dropped, added or reordered clause is refused (`lead_clauses_not_the_source_clauses`).
  * `--dry` searches each clause's line again and must land on its stated span.
  * `more_sources` lines are re-checked against the SRD. Divine Sense's cost cites :5588 twice and :5590.
  * A moved component keeps its accepted reason.
  * Record-key fields are resolved and get broken variants. These include the family-scoped `item_stabilization.action` and `gear_rule.action`/`for_rules`, and the list-valued ones (`for_rules`).
  * `source_corrections.json` is pinned. Each correction's clause is led to exactly its span on its new component, the refused span is led nowhere, and the lane component states no fact from that line (`source_corrections_led_to_their_span`).
  * Every lead flag is now asserted in `--offline` too, not only in `--dry` and the full run.
* **Fact qualifiers** are built, not dropped. Each entry gives one `FactQualifier` per target fact, with:
  * one contextual `FACT_QUALIFIER` claim per span;
  * an `applies_when` that round-trips through `applicability_payload`;
  * each target fact held once.

  A qualifier can target an **accepted C27 fact**, not just an added one. For example, `play.exploration/heavily_obscured` gains the Blinded qualifier. Such a component:
  * must already be mixed in C27;
  * must state no accepted qualifier;
  * keeps its handling, facts and reason.

  Its qualifier claim must sit on a span bound to that component. Hide's accepted `applies_when` is kept.

  A qualifier on an actor-choice component names its option (`option_key`). Exactly:
  * the fact must be held once in that option;
  * `cases` reads it back through `qualifier_for(fact, option_key)`;
  * it must resolve in no other scope of the component, direct or another option (`qualifiers_resolving_outside_their_scope`);
  * moved to the direct scope, it must be refused natively (`qualifier_rescoped`).
* **Structured components gaining facts** (`STRUCTURED`, from `facts_added_to_structured`):
  * must be structured with facts in C27;
  * keep their handling and accepted applicability (`preserved` reports `structured_kept_handling_and_applicability`);
  * have, when they bind no prose, **exactly one** primary component claim, whose span is their own span. That span sets their batch and is where the span search looks. `derived_batches` reports `unbound_structured_have_exactly_one_primary_claim`, and `build_one` asserts it for its own batch.
  * `cases` requires the non-mixed candidate components to be exactly `STRUCTURED`, each `structured`.
* **Proof.**
  * `preserved` holds changed components to facts ∪ qualifiers exactly.
  * `cases` resolves every qualifier.
  * Schema refusals: under 39, exactly the facts needing 40 are refused, every qualifier is refused under 39 and admitted under 40, and the base is admitted under both.
  * Malformed variants:
    * placement, a family dropped, claims removed;
    * each reference field broken, including references nested in lists or deeper. Those are the first at each `starting_equipment` `options[].items[].any_of[]` path, every `redirect.*_of`, and `pack_contents`/`gear_catalogue` rows;
    * a pack item naming a non-equipment component, and `magical_effect.of_family` naming a family its component does not hold;
    * four per qualifier, plus `qualifier_rescoped` for an option-scoped one.

    Each variant must be refused by a finding naming its own broken reference. Needles are exact and may have ordered parts that must all appear in one finding:
    * a field-named reference: `{family}` … `names {broken ref}`. Native validation prints the outer field (`ancestry_benefit.chosen`), the inner one (`hit_damage_reduction_reaction.redirect.cost_uses_of`) or only the family (`gear_rule names` for equipment references);
    * a record: `{family}.{label} names {record}_absent`, where `label` is the name native validation prints (`gear_rule.for_rules` is checked as its `action`).
  * **Dropped-qualifier controls.** These leave C27's component, which native validation accepts, so `cases` must see the qualifier is gone.
* **Counts and rulings** are held to `EXPECT`/`RULINGS`.
  * `RULINGS` admits `codex_srd_readings_c28` (Divine Sense's cost is governed by Channel Divinity, :5588-90; Improved Critical covers weapons and Unarmed Strikes, :4793). These are **Codex SRD readings, not Owner rulings**.
  * It also admits `owner_choices_c28`: Lay on Hands, 27 Dec, and multiple grapplers choice A, 30 Dec, relayed.

## `delta_check.py` (independent, standard library only)

It imports no project code and reads neither the builder nor the candidate. `printed()` re-parses every C28 fact from the SRD Markdown, by heading, full sentence and table: 270 facts. The tables are:
* Adventuring Gear, Weapons, Armor (including its don/doff group rows) and Ammunition;
* Coin Values and Carrying Capacity;
* the tool entries, with their Gaming Set and Musical Instrument variants.

An entry may name its component by SRD item name (`@Net`). It is resolved through C27's equipment components, as kit items are.

**Increment 13: flight.** The Flying sentence (:806) is parsed for its two conditions, sorted, and for "Fly Speed is reduced to 0". "You can stay aloft in those circumstances if you can hover" and Hover's "Hovering while flying prevents you from falling" (:899) each give `hover_holds_aloft`, naming `glossary.flying/falling`. The delta asserts that component exists in C27. Fly Speed (:810) gives its two rules. `delta_check.NEW` is `c983d73c…`.

**Increment 11–12 notes.**
* **Channel Divinity DC.** It is parsed onto `channel_divinity`, Codex's `--dry` finding: C27 span `1fa2affa…` [554,679) holds :5599.
* **Capacities** are listed in schema 40's `CapacityUnit` order (pound, cubic_foot, gallon, pint), not printed order: the Barrel prints gallons first.
* **The Breath Weapon's `magical_effect`** cites :152 ("magical energy") and rules-glossary :1062. Its `of_family` is the family of the area attack that the Breath Weapon entry itself re-parses. `printed_qualifiers()` re-parses the 16 qualified facts the same way, including the accepted fact in `play.exploration/heavily_obscured` and Help's option-scoped one. Sentence triggers match mid-line as well as at the start of a line.

A component's own spans are its bound spans or, if it binds none, its primary component claim's spans (`own_spans`). A structured component gaining facts keeps its handling and accepted applicability. A qualifier's fact is looked up in its option's scope.

**Divine Sense.** The check parses Divine Sense's cost from the Channel Divinity section as `option_use_cost {option: divine_sense, uses: 1}`, on `classes.paladin.channel_divinity/channel_divinity`. That component owns the uses (:5590), and each use creates one effect, Divine Sense being the starting one (:5588). `divine_sense` itself carries only its action economy and `creature_detection`.

It asserts the preview is C27 plus exactly those facts and qualifiers, along with everything that moves with them:
* handling and reasons;
* one contextual claim per fact or qualifier on a span bound to its own component;
* rules;
* obligations;
* the lift;
* SIMULATED rows only on the touched batches.

Extend the entries from the SRD, never from the candidate.

## Commands

Run from the checkout root.

* **SANDBOX** is export(98469ace) + the frozen patch. This lane's copy is `.claude-pr/m2-builder/sandbox-inc13`. To rebuild a clean one: `venv\Scripts\python.exe -I .claude-pr/m2-builder/make_snapshot.py .claude-pr/m2-native/frozen-inc13/schema40.patch 67c4829816f2c61e31efa4b95ade0d27fad90e57fcff9614f87cf2b008064f38 NEW_EMPTY_DIR`. The builder re-proves the six sandbox pins and the schema hash on every run.
* **CAND** is `.claude-pr/m2-native/frozen-inc13`. Without `--candidate-dir`, the builder reads `candidate/`, which may have moved on and is then refused as "candidate moved".

```
# store-free diagnostic (writes nothing, not evidence)
venv\Scripts\python.exe -I review-15d-m2/native-c28/build_c28_preview.py --sandbox SANDBOX --candidate-dir CAND --offline P...
# span proof, then the full build (run by Codex; PRIVATE_DIR is a read-only copy holding rel/afterworlds.db and rel/leaves.json)
venv\Scripts\python.exe -I review-15d-m2/native-c28/build_c28_preview.py --sandbox SANDBOX --candidate-dir CAND --inputs PRIVATE_DIR P... --dry
venv\Scripts\python.exe -I review-15d-m2/native-c28/build_c28_preview.py --sandbox SANDBOX --candidate-dir CAND --inputs PRIVATE_DIR P...
venv\Scripts\python.exe -I review-15d-m2/native-c28/delta_check.py --preview review-15d-m2/native-c28/preview/srd-5-2-1-corpus-8781d4e0-a3b-c28-PREVIEW.json
```

`P...` is all 12 batches, all required (increment 13 touches each one):

```
--proposal actions-pilot=review-15d-m1/native-c23/preview/actions-pilot-C23-PROPOSAL.json
--proposal character-origins-feats=review-15d-m1/native-c26/preview/character-origins-feats-C26-PROPOSAL.json
--proposal checks-actions-rests=review-15d-m1/native-c25/preview/checks-actions-rests-C25-PROPOSAL.json
--proposal classes=review-15d-m1/native-c26/preview/classes-C26-PROPOSAL.json
--proposal combat-damage-breaking=review-15d-m1/native-c20/preview/combat-damage-breaking-C20-PROPOSAL.json
--proposal conditions-pilot=review-15d-m2/recovery-c28/out/conditions-pilot-RECOVERED-8781d4e0-a3b-PROPOSAL.json
--proposal core-play-completion=review-15d-m2/recovery-c28/out/core-play-completion-RECOVERED-8781d4e0-a3b-PROPOSAL.json
--proposal equipment=review-15d-m2/recovery-c28/out/equipment-RECOVERED-8781d4e0-a3b-PROPOSAL.json
--proposal rules-glossary-completion=review-15d-m1/recording-c23/recovery/out/rules-glossary-completion-RECOVERED-8781d4e0-a3b-PROPOSAL.json
--proposal core-play-dependencies=review-15d-m2/recovery-c28/out/core-play-dependencies-RECOVERED-8781d4e0-a3b-PROPOSAL.json
--proposal movement-closure=review-15d-m2/native-c28/recovery/out/movement-closure-RECOVERED-8781d4e0-a3b-PROPOSAL.json
--proposal reference-closure=review-15d-m2/native-c28/recovery/out/reference-closure-RECOVERED-8781d4e0-a3b-PROPOSAL.json
```

* Run `--dry` first. It runs the span search and prints `span_leads`; if the search disagrees with the leads, stop and send back the output.
* Keep the full run attached. Outputs are write-once: the preview and proposals go to `preview/` (git-ignored), and the reports go to `reports/`.

## Snapshot pins (increment 13, from `frozen-inc13/SHA256SUMS`, all nine verified independently)

| Input | SHA-256 |
| --- | --- |
| `schema40.patch` | `67c4829816f2c61e31efa4b95ade0d27fad90e57fcff9614f87cf2b008064f38` |
| SCHEMA_40_HASH | `c983d73c93968b987cd21553eb4e258d147e1f56745619f23f9fee658667fdbd` (also `delta_check.NEW`) |
| `c28.json` | `8f67d58055e9d4119354b9978670e032549647ca0159316f2eb0b1fff91872f7` |
| `span_leads.json` | `246fa89775325f187ff0b8eaab3df5d30c7872c8c2d368c0094325c921b908e0` (284 per-clause leads: 270 facts + 14 qualifiers) |
| `source_corrections.json` | `c40392bb7924fe5c1a91bee085c6948341b82a0ef7b87215f28a694c2cc10fd6` (unchanged; pinned and checked by the builder) |
| `added_obligations.json` | `5ff0c975ac0e78d412f2a859f1bcf17fde565abf47f09bc951099d7702c77b34` (unchanged; read here, not by the builder) |
| `regen_closure.py` | `69d387583c2f0e7ae0e4814ec18dccdd0eb1b87729e4c7354989ef8bbdf88d54` (equals `recovery/regen_closure.py`) |
| movement-closure / reference-closure renders | `db162c5e84ae542bc376e365b978d058e79bf74e4c1eecf76e67d269a77c7dd3` / `14cf46bf3f9abb755c938653965fae5f2c41f06295dd5b7ec319b0d0bf4f3b75` |
| sandbox oracle / persistence / projection | `5241aa5e…` / `2093f315…` / `643b8cbb…` (unchanged since increment 2) |
| sandbox representation / schema_lift / validation | `dd4b92bb…` / `37c6f593…` / `ba7aa88c…` |

`EXPECT`: 270 facts on 180 components, 14 qualifiers on 13 components, 163 moves, 12 batches. The rulings are unchanged from increment 4.

Previous pins:
* increment 12 (offline exit 0): patch `ef3cf8a2…`, schema `a31be89e…`, candidate `b89bea7d…`, leads `f2b332c4…`;
* increment 11 (ported, probed, superseded): patch `01ba8eb5…`, schema `ab6361c2…`, candidate `f30fa5e0…`, leads `2e20521f…`;
* increment 8 (Codex `--dry`): patch `5d66bd02…`, schema `8885edc1…`, candidate `76aed591…`, leads `c2936448…`.

All 12 renders load at their pin and C27 anchor identity. For example, rules-glossary-completion is `d184f15c…` with identity `38dc2df7…`, and core-play-dependencies is `6fcf0bce…` with identity `bff0773c…`. The recovered class-option-catalogues render (`6d11f46a…`) is **not** C27's (`f251bfdd…`) and is not pinned.

## Evidence obtained offline (scratch `.claude-pr/m2-builder/`, not evidence of the native build)

### Increment 13 (current)

Final script SHAs: builder `1dfa893ecb8547c87ecdc10687de7cf69d64256d4419619c6a2aac8951767b0e`, delta `f30a35f6777710a1b083da1c968556692c4af86adef00ffb444694e0ffcf55a3` (the CRLF working copy; the committed LF file is `255f71ab…`, same text, and per Codex gives the identical report). Verification was focused. Diffed against inc12, inc13 adds only flight, the two closure batches and a new representation/lift/validation. Each was checked here, and inc12's evidence below covers the rest. No full `--offline` mutation run was repeated.
* **Freeze.** All nine `SHA256SUMS` recomputed independently and matched. Both closure renders hash to the worker's pins, and the frozen `regen_closure.py` equals the tracked one.
* **Sandbox.** `make_snapshot.py` on the frozen patch reproduced the worker's six pins (`dd4b92bb…`, `37c6f593…`, `ba7aa88c…`; the other three unchanged).
* **Probe** (`probe_inc8.py` on inc13 → `probe-inc13.json`, `4e126dc5…`; store-free):
  * all lead flags true;
  * all batch flags true, including `every_component_in_its_bound_batch`, the moves being prose-bound in the base, and `reasons_kept_are_the_bases` (Hovering's `contextual_applicability`);
  * no base or base+candidate findings; 231 candidate facts need schema 40;
  * 206 malformed variants (inc12: 203), none unrefused. The new ones are `flight_rule_on_a_creature` and `hover_holds_against_broken` on both components, each refused by its exact finding;
  * 13 dropped-qualifier controls seen; `assert_cases` and the outside-scope mutation as in inc12.
* **Closure renders through the builder's own gate** (`closure_load13.py` → `closure-load13.json`, `442c153e…`). `proposals()` loads both at their pin, their C27 anchor identity (`ba2bae69…`, `c4a017a7…`) and schema 15. The two files swapped are each refused on the rendered digest.
* **Untouched replay, all 12 renders, the new lift** (`replay13.py` → `replay13.json`, `b4c0adff…`; this is `offline()`'s replay without the mutation sweep):
  * the sandbox proof held, and every `PINS` file matched;
  * all 12 loaded, none refused;
  * the replay equals C27 lifted: oracle `771333ce…`, everything outside acceptance equal, representation equal to recorded C27, lifts `38→39, 39→40`;
  * the store was never read.
* **Delta.** `printed()` vs the inc13 candidate: 270 = 270 facts on 180 = 180 components, 16 = 16 qualified facts, no differences. `delta_selfcheck`: PASS. The synthetic preview passes, C27-as-preview is refused, and all 35 seeds are refused; two are new, `flight_speed_zero_fall_dropped` and `hover_reference_dropped`.
* **Lint.** Black and Ruff are clean. mypy `--strict` against `sandbox-inc13` (`run_mypy.py`) reports no issues in either script.

### Increment 12 (superseded pins; evidence reused for what inc13 leaves unchanged)

Final script SHAs: builder `205b8846e881b9638e9dac5f99ec696ca623f8e7d850f9cbe9a3b753f4528d36`, delta `54dfb38097ad61d64726b6462738fb102436e65a6718726036ded30aa55fc027`. Verification was lean: one offline run, after the increment-12 freeze, plus focused probes. The extended negative suite was not rerun.
* **`--offline`, real CLI on `frozen-inc12` with all 10 renders, on the final builder: exit 0.** The report is `offline-inc12.json` (`a3bf04c5…`). Every `assert_offline` check held, now including every lead flag:
  * the sandbox pins and all 10 renders loaded, none refused;
  * 278 leads complete, in order and clause-equal, and `source_corrections_led_to_their_span`;
  * all 10 batches replay to C27 lifted (oracle `9d669a0d…`, lifts `38→39, 39→40`);
  * schema refusals: 225 candidate facts need 40;
  * no base or base+candidate findings;
  * 203 offline-judged malformed variants, each refused by a finding holding its exact needle, none unrefused;
  * all 13 dropped-qualifier controls seen;
  * `cases`: non-mixed exactly `{glossary.dodge/benefits_lost: structured}`, no qualifier resolving outside its scope, and no unresolved reference;
  * 264 fact rows and 16 qualifier rows;
  * the store was never read.
* **Probe** (`probe_inc8.py`, now on inc12; output in `probe-inc12.json`). It shows the same results, plus mutations that are each caught:
  * an extra non-mixed component, and the structured one missing (`assert_cases`);
  * Help's qualifier copied onto `assist_attack_roll` (reported in `qualifiers_resolving_outside_their_scope`).
* **Exact needles regained two variants.** The exact-needle change first left `redirect.cost_uses_of` (increment 8) and `gear_rule.holds_item`/`requires_item` unrefused. Each was a needle mismatch, not a validator gap: native validation refused each for its own broken reference. Fixed by the ordered-part needle; the findings are in the probe output.
* **`delta_selfcheck` on the final delta: PASS.**
  * 264 = 264 facts and 16 = 16 qualified facts, with no differences.
  * The synthetic preview passes, and C27-as-preview is refused.
  * All 33 seeds are refused. Five are new: `channel_dc_on_breaking_your_oath` (the increment-8 `--dry` defect), `pack_quantity_changed`, `light_cone_flipped`, `capacity_alternatives_dropped` and `net_escape_dc_changed`.
  * Against increment 11, the delta's only difference was the :5599 DC: the delta on `channel_divinity`, the candidate still on `breaking_your_oath`.
* **Lint.** Black and Ruff are clean. mypy `--strict` (MYPYPATH `sandbox-inc12` + C9 `scripts`) reports no error in either script; the two remaining errors are in unowned files.
* **Not rerun:** `negatives.py`. Its `expect_mismatch` needle still reads `'qualifiers': 14`; for increment 12 it would need 15.

### Increment 8 (superseded pins)

Final script SHAs: builder `2509f8ae89b4a9c8115e57d5ab90d669d7a840650b26719d42186090ba9108d7`, delta `8498c1382a7a03f9519f8e732d4f559cf21f9e93b25a8bc8941cbf66ee9650f8`. Verification was lean: only the shapes increment 8 changed. The extended negative suite was not rerun.
* **`--offline`, real CLI on `frozen-inc8` with all 10 renders: the full report was written, and the run then exited 1 on a stale guard.** The report is `offline-inc8.json` (`b3941bf0…`), from builder `a4c8ec00…`.
  * `assert_cases` still required every candidate component to be `mixed`. Increment 8 keeps `glossary.dodge/benefits_lost` `structured`, by design.
  * The guard is now exact: the non-mixed components must equal `STRUCTURED`, each `structured`. That is the only change from `a4c8ec00` to the final builder.
  * The full sweep was not rerun. Instead, `assert_offline` was applied in-process to the saved report, with only `cases.not_mixed` (a key the old builder did not emit) taken from `STRUCTURED`. Every other check passes:
    * all 10 renders loaded, none refused;
    * the leads are complete, in order and clause-equal (239);
    * all 10 batches replay to C27 lifted (oracle `e4bd8daa…`, lifts `38→39, 39→40`);
    * schema refusals: 186 candidate facts need 40;
    * no base or base+candidate findings;
    * 169 of the 365 malformed variants are judged offline, each refused for its own reason, none unrefused. The other 196 need the corpus and are judged only by the full run's `validate_candidate`;
    * all 13 dropped-qualifier controls seen, Help included;
    * every fact and qualifier round-trips and serializes as stated;
    * 225 fact rows and 16 qualifier rows;
    * the store was never read.
* **Probe on the final builder** (`probe_inc8.py`, store-free, no replay; full output in `probe-inc8.json`). Every check above that does not need the replay passes. Live `cases.not_mixed` is `{glossary.dodge/benefits_lost: structured}`, and `assert_cases` passes. Two mutations are each refused: an extra non-mixed component, and the structured component missing.
* **New record-field variants.** 22 were added. They cover `takes`, `grants`, `excluding`, `plus_class_level`, `while_active`, `after_using`, `extinguish_action`, and the family-scoped `action` on `item_stabilization`, `area_hazard`, `burning_area`, `item_check` and `sound`. Each is refused by a finding naming its own broken record.
  * The widening also closes a pre-existing gap: `area_hazard.action` (Ball Bearings and Caltrops) previously had no broken variant.
  * Disclosure: the inner-dataclass reference needle is now `names {record}/{component}_absent`, matched on the broken reference rather than the field path. Native wording names the outer field (`ancestry_benefit.chosen`), not `.chosen.choice`. This loosens the needle for every inner-dataclass variant, which still must name its own broken reference.
* **`delta_selfcheck` on the final delta: PASS.**
  * 225 = 225 facts and 16 = 16 qualified facts, with no differences.
  * The synthetic preview passes, and C27-as-preview is refused.
  * All 28 seeds are refused. Four are new: `structured_handling_changed`, `structured_applicability_dropped`, `option_qualifier_unscoped` and `gear_catalogue_cost_changed`.
* **`added_obligations.json` checked.** 9 typed rows are each a candidate fact or qualifier source clause. The 3 Hide rows (:873, :875 ×2) are C27-existing: `hide_check` is ability_check DC 15 Dexterity (Stealth), and `hidden` holds the Perception total DC and `condition_effect` Invisible.
* **Lint.** Black and Ruff are clean on both scripts. mypy `--strict`, with MYPYPATH set to `sandbox-inc8` plus the C9 `scripts` directory, reports no error in either script. The two remaining errors are in unowned files: `common.py:92` and `tests/services/dnd5e_state/builders.py:254`.
* **Not rerun:** the focused refusals in `negatives.py`. Its `expect_mismatch` needle still reads `'qualifiers': 14` and would need `15` for increment 8.

### Increment 6 (superseded pins)

The checks were rerun only where they depend on what changed. The final script SHAs are: builder `615d8ed4129803ef41761cdc6ca150134fd642d0b835d0c551df9bfb70b902a6`, delta `18cc534b7b84addb68ef1629c989bb81d919324cb4f8963643284da46c6e4f17`.
* **`--offline`, real CLI on `frozen-inc6` with all 10 renders, on the final builder: exit 0.** The report is `offline-inc6b.json` (`42f135d6…`). It shows:
  * 100 malformed variants, none unrefused. 13 of them are new nested-reference variants (10 `starting_equipment` `any_of`, 3 `redirect.*_of`), each refused by a finding naming its own broken reference;
  * the `play.exploration/heavily_obscured` dropped-qualifier control seen, and its qualifier variants refused;
  * 167/167 leads, in order, with clauses equal to the sources;
  * every `assert_offline` check held;
  * all 10 batches replayed to C27 lifted (oracle `bd3200da…`, lifts `38→39, 39→40`);
  * the store never read.
* **`delta_selfcheck`: PASS.** Facts are 154 = 154 and qualified facts 15 = 15, with no differences. All 24 seeds were refused (21 + 3 new: `accepted_fact_qualifier_dropped` on `play.exploration/heavily_obscured`, `trait_choice_damage_type_swapped` and `starting_equipment_quantity_changed`).
* **Focused refusals**, each matched on its own stderr needle:
  * `lead_clause_dropped`: the middle grapple_option clause removed, refused by `lead_clauses_not_the_source_clauses`;
  * `expect_mismatch`: `'qualifiers': 14`;
  * `qualifier_target_absent`.

  These three ran on the final builder. `full_needs_private_inputs` and `live_candidate_moved` ran on the builder before the nested-variant change, which neither case reaches.

  The rest of the negative suite does not depend on these changes and was not rerun. Its increment-4 results are below.
* **Lint.** Black and Ruff are clean. mypy `--strict` was run through `mypy.api` with MYPYPATH set to `sandbox-inc6`, which is a different invocation from increment 4's. It exits 1, but no error is in either script: the only error is in the repo's `tests/services/dnd5e_state/builders.py:254`, which is not owned here.
* **`table_sources`.** Three facts carry table sources. Their line, quote and clause are re-read in `rows()`, which also runs `--offline`, but they get no span claim.

### Increment 4 (superseded pins)

* **`--offline`, real CLI and real pin block on `frozen-inc4`: exit 0.** The report is in `offline-inc4.json`. Every `assert_offline` check holds:
  * the sandbox proof;
  * all 10 renders;
  * span leads complete and in order;
  * schema refusals;
  * no base or base+candidate findings;
  * no unrefused malformed variant;
  * every dropped-qualifier control seen;
  * the oracle round trip, and every fact and qualifier serialized as stated;
  * every qualifier resolving as stated;
  * the store never read.
* **Untouched replay.** All 10 batches are replayed with nothing added and give back C27 lifted: equal oracle identity, the representation equal to recorded C27, and lifts `38→39, 39→40`.
* **Refusals** (`negatives.py`, each case in its own process, matched on stderr only). Each case is refused for its own reason:
  * a moved live candidate;
  * `--offline` with `--inputs`;
  * a full run without `--inputs`;
  * an unknown or repeated `--proposal`;
  * no sandbox;
  * a wrong render, touched or untouched;
  * an unpinned render;
  * a pin pointing at another identity;
  * an `EXPECT` mismatch;
  * an offline store read;
  * require-all;
  * a component moved to another batch;
  * a qualifier naming a fact not held, refused by its own base+candidate finding;
  * a full run with an absent private directory, which passes the span-lead gate and then fails reading the database.
* **`delta_check`** (`delta_selfcheck.py` on `frozen-inc4/c28.json`): PASS.
  * Alignment: 99 = 99 facts and 13 = 13 qualified facts, with no differences.
  * The synthetic preview passes, and C27-as-preview is refused.
  * All 21 seeded defects are refused. Two of them are Divine Sense seeds: the cost put back on `divine_sense` in its increment-2 form, and `option_use_cost` naming another option. Both are refused at the per-component fact equality.
* **Lint.** Black, Ruff and mypy `--strict` (against `sandbox-inc4`) are clean on both scripts.
* **Fixed along the way.**
  * `schema_refusals` matched schema-40 vocabulary across vocabularies: ApplicabilityKind `perception` collided with skill `perception` on the glossary Lightly Obscured fact. It now matches applicability kinds in qualifiers only.
  * Increment 2 was never green: patch `65c2ef76`'s `perception_rule` placement check could not fire. The worker fixed this in increment 3.

## Not proven here

Only the store run can show these:
* the span search;
* native `validate_candidate` with the corpus;
* persistence and reconstruction of the qualifier and applicability fields;
* the gate, selection and certification;
* the delta on a real preview.

Codex should also check these readings before relying on the preview:
* `open_hand_dc_is_monks_focus_dc`: Push and Topple print no DC;
* the `:5588` Divine Sense cost clauses. They are now in the frozen leads, and `--dry` proves them against the bound span;
* **the per-clause span search itself.** Each clause's text must be found exactly once, in exactly one span bound to its own component, and that span must equal the clause's lead. Offline runs cannot exercise this, because it needs leaf text.
  * Codex's increment-8 `--dry` searched the 239 increment-8 leads. It reported exactly one discrepancy, :5599, now corrected. Its note names no other, so I read it as covering the structured, primary-claim and option-scoped leads too.
  * 45 leads have not been searched (284 − 239). Increment 12 added 39: the gear rules, packs, catalogues, the Net, Map, Acid, Alchemist's Fire and Breath Weapon `magical_effect`, the Bullseye Lantern, and the re-led :5599 clause. Increment 13 added 6, the flight clauses, which are the first leads in the two closure batches. Only the next `--dry` reaches them.
  * The closure renders were reproduced from tracked files by the worker's `regen_closure.py`. Here they are checked only at their pin and anchor identity; their native excise and accept happen only in the full run.
* **Readings (Codex readings in `reviewed.json`, not Owner rulings):**
  * `paladin_channel_divinity_dc_restated` is corrected in increment 12: the DC sits on `channel_divinity`.
  * The DC value's cited formula still differs. The worker cites `spells.md:244`; `delta_check` re-derives it from `character-creation.md:641` and Paladin Spellcasting Ability :5566. The values agree.
  * Flurry of Blows' `bonus_action_package` has `uses: None`, charged by its existing `feature_use_cost`. Codex ruled this fine (no duplicate).
  * Five new increment-12 readings are read here as stated, not re-ruled.
