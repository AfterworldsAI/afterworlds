# CRD Issue 15d — Full SRD 5.2.1 playability in RPG Mode (#231)

Status: milestone 1 in progress. Nothing is published or activated, and no
milestone is accepted. Only the Owner closes #231. #255 (C25, Heroic
Inspiration, auras and the four M1 regression fixes) is merged at
`0f8a5830`, #256 (M1 integrated play) at `5d2d3a96`, #257 at `0eecdc10`,
#258 at `ee8e56a7`, #259–#264 through `cb0f884b`, and #265 at `08caa06a`.
The current status is "M1 readiness (owner play and legality)". It
supersedes every earlier
status section where they differ, including "M1 current status (integrated
review on C27, 26 December 2026)". Earlier sections stay as dated records.

## Evidence binding

The milestone-1 figures and checks in this document's original body were
established against the binding below. Later dated sections name their own
successor; neither table says those figures were rechecked on a later one.

| Item | Value |
| --- | --- |
| Base code revision | `113c2ff` (main after #230), with the C11 recording (`review-15d-m1/recording-c11/`) |
| Package / release | `1299484e-c72d-509b-bd8d-d0169ee1f8d2` / `5.2.1-corpus.8781d4e0-a3b` |
| Accepted successor | C11, `srd-5-2-1-corpus-8781d4e0-a3b-c11.json`, SHA-256 `787e3068…28af` (C10 `ebaf532c…59d3` superseded by digest) |
| Representation schema | `5d-representation-schema-24` |
| Projection | `b6f63629-5934-50cb-b5fd-169681743dba` |
| Override set | empty (the base binding every certificate pins) |
| Adapter / manifest | `15b-d20-15` / `15b-manifest-11` (Rage on the recorded C18, projection `9fd11116-…`, local) |
| Pinned source | `docs/sources/community/dnd-5e-srd-markdown/` |

### Current recorded binding (C19)

*Superseded:* the runtime and the inventory header now bind C21. See "C21: current status (13 December 2026)". The C19 text below is
kept as dated.

The committed inventory and branch head now bind the recorded C19 (`a0615137`,
`review-15d-m1/recording-c19/`). Only what the inventory header pins, and what
its check regenerates, is current for C19: the values below. Historical counts
and proofs elsewhere keep the binding they were dated against.

| Item | Value |
| --- | --- |
| Accepted successor | C19, `srd-5-2-1-corpus-8781d4e0-a3b-c19.json`, SHA-256 `bac6df17…10e7` (C18 `970426d2…a80f` superseded by digest) |
| Representation schema | `5d-representation-schema-31` |
| Projection | `4b8a3123-4f46-55f8-9692-fa6e31a940ae` |
| Override set | empty (`521a6242-…`) |
| Adapter / manifest | `15b-d20-16` / `15b-manifest-12` |
| Records / components | 1,847 / 3,956 |

The inventory header records the current values, and its check fails when any
of them moves, so the inventory cannot silently outlive its binding.

## The source-to-play inventory

`docs/architecture/issue-15d-srd-inventory/inventory.json` holds one row per
accepted record (1,847) and per accepted component (3,956): 5,803 rows. It is
generated **from the accepted successor outward**
(`src/afterworlds/pipeline/rpg/srd_inventory.py`,
`python scripts/srd_inventory.py generate`), so a rule with no operation still
has a row.

Each row's **generated** half:

* identity (`record` or `record/component`), kind, parent, child components;
* source anchor: the earliest of the row's accepted spans, as `file:line` and
  heading path in the pinned source, recomputed with CRD Issue 5c's own leaf
  identities (all 9,961 span leaves resolve); and `sources`, every location
  of the row's spans in source order, so a multi-span row (1,128 draw on more
  than one file) keeps its complete membership. Generation fails unless every
  one of the artifact's 10,495 spans belongs to a row;
* handling, judgment (irreducibility) code, fact families and option keys;
* an evidence digest over the component, its options and facts, and its
  source span identities;
* joins: `certificate_inputs`, the manifest operations whose certificate
  fingerprint includes the component (held operations marked, and the
  contest marked as requiring the S1 supplement's override set). This is a
  fingerprint dependency, **not execution evidence**, and credits nothing.
  S1's authored `play.d20_tests/contest` is not in the base binding, so the
  header lists it under `certificate_inputs_outside_binding`. Each printed
  creature attack/save-effect entry sits on the one component whose typed
  fact names it (`roster_admitted` / `roster_off`; generation fails on an
  entry with no owner or several), and each profile record carries its
  `initiative` reading as combat entry executes it: `admitted` (rolls its
  printed modifier), `sunlight` (the same, with a typed Disadvantage applied
  from the GameMaster's sunlight determination), `guarded` (printed, refused by a retained guard) or `unprinted` (its
  creating effect places its turn).

Each row's **reviewed** half: `disposition`, `owner`, `milestone`, `proof`,
`transition`, `note`. Regeneration keeps it by identity, and keeps a row the
successor no longer generates until it is retired with a reason (so the
check still reports the removal). A new row starts `open`, owner
`crd-15d`, with a provisional milestone (priority findings, creature
Initiative and sheet legality M1; martial classes, origins, everyday rules M2;
other classes and spells of levels 0–3 M3; the rest M4). Milestones are
planning, not claims; reviewers move rows.

**Source accounting.** Generation also fails unless every unit of the
release's source files (the thirteen content files and Legal Information:
10,464 units) is either spanned by an accepted component, and so reaches a row
(9,961), or covered by an accepted 5d review unit: as an excluded group with
its accepted reason (450 headings, subclass mottos and legal text) or as
supporting material (53). The header records these counts and the excluded
reasons. The 450 are existing Owner-accepted 5d classifications. They stay
visible without inflating the executable denominator.

Reconciliation with the issue's independent counts (tested):
1,847 / 3,956; 240 judgment components over 134 records; 23 manifest
operations, one held; 390 of 616 creature entries admitted over 278 of 336
profiles (227 off-roster); 324 of 336 profiles Initiative-admitted, 8
`sunlight`, 4 unprinted.

### Dispositions

| Disposition | Meaning | Closed at release? | Needs |
| --- | --- | --- | --- |
| `open` | not yet playable | no | owner, milestone |
| `guarded_refusal` | precise tested refusal before any wrong result or mutation | no | passing proof |
| `playable` | every legal use demonstrated | yes | passing proof covering every option |
| `proposed_nonmechanical` / `proposed_gm_judged` | awaiting Owner approval or route proof | no | — |
| `nonmechanical` | Owner-approved exception | yes | approval for the exact digest |
| `gm_judged` | Owner-approved wholly GM-judged clause | yes | approval for the exact digest and passing proof of a reachable in-play decision |

A `proof` names exact pytest node IDs (class and parameter included) and the
binding it ran on: package, release, projection, override set, adapter and
manifest version, plus the evidence digest it proved. The override set must
apply to the row: the base (empty) set, or S1's
(`ffcb9a48-901a-5fe7-9e80-9054b05a9097`) for a rule the contest reads; a
rule only the contest reads needs S1.

**Who judges what.** The check proves that linked evidence exists, passes and
is bound to the current release; it cannot judge whether the evidence is
semantically sufficient for the rule. Sufficiency of ordinary proof is
reviewed by Codex under #231, and one PR or family proof may back several
rows. No per-row sign-off is recorded. Explicit Owner acceptance remains for
classified exceptions (`approvals.json`), milestones, semantic candidates
(reviewed successors) and final closure.

The check runs every linked test (`run_evidence`: pytest over the linked
files under the checkout's own `src`, recording each exact node's outcome;
the node list travels in a file and the file arguments in bounded batches,
so v1-scale evidence stays within Windows' command-line and environment
limits) and reports each as `passed`, `skipped` (including xfail), `failed`
(any phase, or its file failed to collect) or `absent` (no such collected
test). Only `passed` credits a claim. The inventory's own tests are never
evidence.

**Pending claims.** A proof linked to a row that does not (yet) claim it,
and an Owner approval whose row is still `proposed_…` because its route
proof cannot be provided yet, are kept and reported as pending. They are
never credited: the row stays open and fails the release check, and no one
has to delete the claim to keep CI green.

**Transitions.** The check compares the inventory with the prior accepted
inventory (the PR's base commit; an absent file means every row is new and
compares against `open`). An identity removed relative to it needs a
reasoned retirement; the base's retirements cannot be dropped or changed;
and a disposition differing from it needs `transition: {from, to, reason}`
matching the change.

### CI contract

`tests/pipeline/rpg/test_srd_inventory.py::test_the_checked_in_inventory_passes_the_development_check`
regenerates membership and runs every linked proof, and the CI job step
`SRD inventory — transitions against the accepted base` runs
`python scripts/srd_inventory.py check --baseline <PR base sha>`. They fail on:

* a header field (oracle digest, projection, override set, supplements,
  schema, adapter, manifest, exclusions, counts, source accounting)
  differing from what the committed successor generates;
* a missing identity (unmapped), a duplicate, or a checked-in identity the
  successor lacks without a reasoned entry in `header.retired`;
* any stale generated field;
* a `playable`, `guarded_refusal` or `gm_judged` row without linked proof,
  with linked evidence absent, skipped or failed, with an inventory test as
  evidence, bound to another binding or an inapplicable override set; a
  `playable` proof not covering every option;
* a proof whose recorded digest differs from the current evidence digest
  (reported separately as **invalidated**);
* a `nonmechanical`/`gm_judged` row without an approval for its exact digest
  in `approvals.json`, or an approval whose row carries neither it nor its
  `proposed_` form;
* a closed record row with any component not closed;
* a removal, erased retirement or unrecorded disposition change relative to
  the baseline.

`check --release` additionally fails on any row not closed. `report` prints
open-row counts by milestone, disposition and owner, then every open row as
`OPEN <milestone> <owner> <disposition> <id>`, plus pending claims. Each
failure has a negative control driven through `check()` in the same test
module, including regeneration from a mutated artifact (a renamed clause
shows as an unexplained removal and an unmapped identity, and regenerating
keeps it failing until retired; an unanchored clause, an ownerless creature
entry or an unaccounted source unit refuses generation) and the
exact-outcome runner on passing, skipped, xfail, failing, uncollectable and
mistyped (class, parameter, helper) node IDs.

A successor (C11 and on) is reconciled by regenerating: added identities
appear open, changed ones invalidate their proofs, removed ones fail until
retired with a reason.

**Not modelled yet (cannot close a row today).** Splitting a component into
clause rows, per-level/variant applicability, and the AC1 contributor
comparison are later slices. Until then a row closes only as a whole: every
named option must be proven, and a record cannot close over an open
component.

*Later (CRD Issue 15d, C21):* a first AC1 comparison now exists for one
batch: saves, creature damage, turn start and zero HP. See
`issue-15d-ac1-contributor-comparison.md`. It is not wired into the
inventory and closes no row. Checks, attacks, falls and Initiative are
carried over there, not compared. The statement above still holds for
inventory rows, and neither AC1 nor milestone 1 is complete.

*Later (22 December 2026, `crd-15d/m1-combat-styles`, not yet run in CI):*
"runs every linked proof" now holds locally only. In CI, each shard records
its own outcomes (`scripts/srd_evidence_plugin.py`). The development check
is deselected from the shards and runs once in the gate job. Both checks
read those outcomes through `srd_inventory.shard_evidence`. It refuses a
missing, duplicate, foreign-run or foreign-commit file, and any node outside
the gate's own collection. Only a recorded `passed` is credited. See "CI
evidence reuse" in the 22 December status.

## Milestone 1 status

*Dated.* For the current M1 status, see "M1 current status (combat styles
on C26, 22 December 2026)", which supersedes every earlier status section
where they differ.

Delivered in the first PR: the inventory, its CI and release checks, and the
v1 scope in Construction Readiness and ADR-015 Decision 7. The 23 priority
findings are M1 rows, each with its finding as a note.

**Protected (guarded refusal, rows still open):** Thaumaturge
(`classes.cleric.divine_order/thaumaturge`) and Magician
(`classes.druid.primal_order/magician`). Their bonus (Wisdom modifier, minimum
+1, on Intelligence (Arcana or Religion) / (Arcana or Nature) checks,
`classes.md:2176`, `:3450`) is prose-bound in C10 and C11, and the check path rolled
those checks without it. `checks.ORDER_CHECK_BONUSES` now refuses such a
check before any die unless the alternative role (Protector, Warden) is
proven, since 2b records the role choice only through that role's weapon and
armor grants. Ordinary validation and readiness accept any well-formed grant,
so `grants.chosen_option` validates every grant citing the role against the
role's typed `WeaponAndArmorGrantFact` (its `chosen_option_of`, the armor or
weapon category, the gain level); one the source does not grant (a Medium
"Protector") refuses as an invalid selection, a role with no typed grant as
missing authority. The role choice is subject-specific authority outside
the operation's fingerprint, so a check that rolls on it certifies the order
record per subject (`certify_template`, its digest in the record's
`authorities`), and any override of the order, such as a PROSE REPLACE that
leaves the typed grant intact, refuses as an incompatible certification. An
unrelated Intelligence skill, a legal Protector or Warden and a character
without the feature still roll; a bypass test shows the omission the guard
prevents, and a delivered-Turn witness runs both outcomes through the
orchestrator. Executing the bonus needs a typed fact in a reviewed successor,
which needs Owner acceptance; the candidate is not prepared in this PR.

Still open in milestone 1:

* a witnessed result or precise tested refusal for each other priority finding;
* the contributor comparison of AC1 (a source-reviewed inventory of effects
  that modify checks, saves, attacks, damage, falls and turn/zero-HP
  triggers, with a controlled negative test). The saves, creature damage,
  turn start and zero-HP batch is compared, with controlled negatives, in
  `issue-15d-ac1-contributor-comparison.md`. Its open findings are assigned
  to #231 families there. Checks, attacks and falls are not yet compared;
* sheet legality at creation and advancement (AC2): the Hit Point maximum
  check is built but not in force under C12 (see "Sheet legality: Hit Point
  maximum"); every other field is untouched;
* subclass gain-level and activation validation;
* Initiative for the 4 unprinted profiles, and for the Shadow, Vampire Spawn
  and Vampire in sunlight (the other 329 roll their printed modifier; see
  "Combat entry" and "Sunlight at combat entry");
* the first Owner batch of proposed non-mechanical and wholly GM-judged rows.
  None is proposed yet. Every row is an accepted component whose spans C11
  classifies as substantive or supporting authority (headings and legal text
  are already the accepted exclusions above), so a proposal needs a
  clause-by-clause reading, not a derivation from `handling` or judgment
  codes.

Rows do not yet carry several fields the issue names: proof code revision,
product entry point, level/variant, dependencies and clause splits. They will
be added as the families that need them start closing rows.

## Combat entry (Owner decisions of 6 December 2026)

Governing: [combat-entry decision](https://github.com/AfterworldsAI/afterworlds/issues/231#issuecomment-7450731573)
and [arrival timing](https://github.com/AfterworldsAI/afterworlds/issues/231#issuecomment-7453181843).
Adapter `15b-d20-10`, manifest `15b-manifest-10` (new operation
`join_encounter`; `start_encounter` and it certify
`monsters.parts_of_a_stat_block/hit_points` and `/initiative` as well, so
their fingerprint moved). Local branch `crd-15d/combat-entry`; nothing is
merged or activated.

**What ordinary play does now.**

* A narrative mention creates nothing. Only a combatant named by
  `start_encounter` or `join_encounter` is checked.
* A combatant with an instance is reused as stored: same id, current Hit
  Points, conditions, binding.
* A combatant without one is a `newcomer`: the GameMaster names its stat
  block (the scene lists the binding's creature records under `stat_blocks`),
  a display name and, optionally, the source's treat-as-a-character
  exception. Code mints the id (`uuid5` of the Turn and the placeholder),
  reads the block under the story's exact binding, and creates the instance
  through `dnd5e_state.service.create_creature` **in the delivered Turn's
  transaction**, with the `start_encounter`/`join` event (`encounters.admit`).
  The audit row's provenance lists each admission. Hit Points are the printed
  number.
* A combatant the story already placed on the map (mapper #211 M3: a token
  whose ref is `story:` and its own place-local token id, e.g.
  `story:goblin`) is named with that token id in `encounter.tokens`, for a
  newcomer or for a stored creature that has no token there. Code ties the
  binding to the map the GameMaster was shown (`map_id` is code-owned) and
  refuses before any die a token that is absent or already stands for
  someone, a token or subject named twice, a subject that is not a creature
  combatant of the story, and a creature that already has a token on that
  map. Labels are never matched. At delivery, after the Turn's own map
  updates and in the same transaction as the instance and the order,
  `encounters.bind` stages one `rebind_token` update (a compare-and-swap of
  the token's ref from `story:<token>` to `creature:<id>`; square, coarse
  placement, side and `hidden` untouched) on that map, which must be the
  story's. A binding the map cannot take fails the Turn and everything rolls
  back, so a retry binds once. The audit row's provenance lists each binding
  (`bound`) and the map revision records the update with its Turn. A
  combatant with no token needs no map.
* The newcomer's placeholder is replaced by walking the validated proposals
  and rewriting only creature subject references, across every operation of
  the Turn; labels, item ids and other fields are never touched, and another
  operation that names the newcomer gets the "enters combat in this Turn"
  refusal.
* `join_encounter` (edge kind `join`, migration `0054`): at the start of a
  round, with no turn active and the top of the order next. Arrivals roll
  Initiative, with Disadvantage when listed as unaware (`surprised`);
  standing combatants keep totals and relative order; the round then runs
  from the top of the new order, so an arrival can act first. The
  GameMaster's `tie_order` names everyone afterwards, standing combatants in
  their current order.
* Awareness and visibility are separate inputs: `surprised` is awareness; the
  operation's `visibility` (`hidden`) keeps an unseen arrival's record,
  name and stat block in backend audit only. The Initiative order is on no
  player surface. For a combatant on the map, whether the party has seen it
  is the map's to say and not the proposal's: see "Review correction".
* Specific timing: a creature whose recorded `summon.source` carries a
  `CreatedCreatureTurnFact` other than `own_roll` is refused at both entry
  points before any die; it is never rolled in as an ordinary combatant.

**Retry safety.** Nothing is written before delivery. A refused or blocked
Turn, or a Turn paused for the Sojourner's own Initiative die, leaves no
instance and no order; the resumed Turn creates both. A redelivery fails on
the instance's primary key or the coordination compare-and-swap and rolls
back. Other operations of the entry Turn cannot name a newcomer, and a Turn
whose move is interrupted for a Reaction admits none (its checkpoints
re-read every subject from the store).

**2b surface change.** `create_creature` (service and store) accepts an
optional caller-fixed `creature_id`. Nothing else in 2b changed; combat entry
is now a production caller of the creation service.

**Evidence** (`tests/ingestion/mechanical/test_combat_entry_on_published_release.py`,
through `POST /api/stories/{id}/turns` on the published C11 release): entry
at Initiative and acting on the stat block; a join at a round boundary that
acts first, and its mid-round refusal; an unaware, unseen arrival; a wounded
individual returning by join and in a later fight; two individuals on one
stat block; an uninvolved bystander; failed entry, repeated proposal,
double creation and a paused entry.

**Still open (rows stay open).**

* Mapper #211 owns placement. The new creature's id is the identity a token's
  `ref` (`creature:<id>`) consumes; nothing here places or re-points a token.
* 4 of 336 profiles still refuse at Initiative because they print no
  Initiative entry (see "Review correction"), and 3 more refuse when in
  sunlight (see "Sunlight at combat entry").
* Created-creature placements other than `own_roll` (`after_creator`,
  `on_creator_turn`, `shares_creator_count`, and Split's
  `inherits_creator_count`) are guarded refusals: their creating effects
  (Split, summoning spells and items) are not executable operations yet.
* Rolled stat-block Hit Points (the source's alternative to the number), a
  character joining a fight under way, and Initiative ties among characters.
* A story individual with no instance has no recorded link to a Story Bible
  cast entry: 2b's creature state has no such field, and the scene's name and
  id are how the GameMaster re-identifies it. See "Surfaced for the Owner".

### Review correction (6 December 2026)

**Printed Initiative.** The Owner requires an ordinary creature or NPC to
enter at Initiative and on joining at the start of a round. `encounters.
_creature`, which both entry points share, no longer consults
`initiative_roster.py` or rebuilds the modifier from Dexterity. It reads the
profile's one C11 `CreatureInitiativeFact` and rolls a d20 plus the printed
`modifier` (`monsters.parts_of_a_stat_block/initiative`: "Use the modifier
when you roll", now a governing component of `start_encounter` and
`join_encounter`, so their shared fingerprint moved to `1d5a47f9…`). The
printed `score` is the source's alternative to rolling and is never used.

| Reading | Profiles | What happens |
| --- | --- | --- |
| `admitted` | 327 | d20 + printed modifier. 110 of them differ from the Dexterity modifier (Archmage +7 against +2). Unusual printed readings are used as recorded: Gray Ooze −2 (13) rolls −2, Invisible Stalker +7 (22) rolls +7 with one d20. |
| `guarded` | 5 | Drider, Kobold Warrior, Specter, Wight, Wraith: Sunlight Sensitivity is a typed Disadvantage on the creature's own ability checks that code cannot place (it does not read sunlight), so the existing trait guard still refuses before any die. Four of the five were refused the same way while on the roster. **Superseded by the Owner's sunlight ruling: see "Sunlight at combat entry".** |
| `unprinted` | 4 | Animated Object, Otherworldly Steed, Giant Insect, Draconic Spirit print no Initiative entry (C11 records the null pair as a positive statement). Each is created by a spell that prints its turn placement (`CreatedCreatureTurnFact`). None is rolled in: with its origin recorded the creating effect's placement refuses first, as before; without one, the missing entry refuses; and a narrated one refuses earlier on Hit Points its stat block does not print as a number. |

The other guards are unchanged and independent of the printed number: an
override of the template, an active effect, an equipped or attuned magic
item, a trait on the creature's checks or Initiative, and the Advantage and
Disadvantage of recorded conditions and surprise. The roll's breakdown key
is `initiative_modifier` (it was `dexterity_modifier`), which is also the
label of the die's modifier line.

`initiative_roster.py` is kept, byte for byte, as evidence only: the accepted
C11 derivation under `review-15d-m1/` imports it and records its file digest,
and its test still proves that the 220 rostered profiles' printed modifier
equals their Dexterity modifier, so their totals did not change. Its
docstring therefore still describes issue #211 M2; no code path calls
`require`.

**An unseen arrival.** `_resolve_encounter` took the record's visibility from
the proposal, so a `shown` join of a combatant on a hidden token was recorded
`shown` and its Initiative die was a public step. Whether the party has seen
a mapped combatant is now code-held: the orchestrator passes the map's hidden
non-party tokens with `MapTokens`, and `encounters.mint` writes the
selection's code-owned `unseen` (a combatant bound this Turn to a hidden
token, or a stored creature already standing on one; whatever a model put
there is overwritten, and the tool schema does not offer it). An unseen
combatant's die is requested hidden and is never shared with a seen
creature's; an operation in which nobody is seen is made hidden whole. A
start or join that also brings someone the party sees stays public, the
Sojourner's own die stays theirs, and the Writer's label ("Combat begins",
"Joins combat") names no one. The map already kept the token off the player
view and the Writer never received the GameMaster's free-text label; those
protections were in place and are unchanged.

**Evidence.** `tests/pipeline/rpg/test_printed_initiative.py` (all 336
profiles through the shared path, checked against the inventory; the four
unprinted both ways; non-Dexterity and unusual readings at start and join),
`tests/ingestion/mechanical/test_combat_entry_correction_on_published_release.py`
(through `POST /api/stories/{id}/turns`: Archmage at Initiative, Archmage and
Gray Ooze joining, Giant Insect refused at both doors, a `shown` join of a
hidden token recorded hidden, and a mixed start in a player-rolled story).

**Boundaries.**

* A sequence paused under earlier code with a creature's Initiative die
  already accepted would not resume: the die's modifier label changed with
  the breakdown key. Nothing is deployed, so no such sequence exists.
* Only entry is corrected. A later operation naming a combatant the map
  still hides (`begin_turn`, an attack) takes the proposal's visibility as
  before; the same defect family, not changed here.
* Nothing typed carries a standing Advantage on Initiative for the Invisible
  Stalker; none is invented.

### Sunlight at combat entry (Owner ruling of 6 December 2026)

Governing: [eight-profile finding](https://github.com/AfterworldsAI/afterworlds/issues/231#issuecomment-7455343503)
and [Owner ruling](https://github.com/AfterworldsAI/afterworlds/issues/231#issuecomment-7456565786).
Local, on `crd-15d/combat-entry`. C12 is recorded and selected locally
(`review-15d-m1/recording-c12/`); nothing is merged, published or activated.

**Who does what.** The GameMaster determines whether a combatant is in
sunlight where and when it enters, from the conditions already established
(location, shelter, time, active spell effects). Code applies the stat
block's typed consequence by the ordinary Advantage/Disadvantage rules. The
Sojourner is never asked.

* `encounter.sunlight` (prompt contract v22, tool schema) carries one call
  per shared position: `subjects`, `exposure` (`sunlight`, `none`,
  `ambiguous`, `established` with `same_as`) and `basis`. The scene lists the
  eight stat blocks that need a call (`sunlight_stat_blocks`) and the
  encounter's recorded findings.
* `encounters._creature`, shared by `start_encounter` and `join_encounter`,
  no longer refuses a trait whose only condition is the typed
  `subject_in_sunlight` and whose effect on the roll is plain Disadvantage.
  In sunlight its entry (for example
  `monsters.kobold.kobold_warrior/Sunlight Sensitivity`) joins the roll's
  Disadvantage sources. With surprise it is still two dice, lowest kept, and
  both sources are recorded. Every other trait on the roll still refuses.
* **A proposal that leaves the call out** (or calls `established` with no
  recorded finding to reuse) is completed before the entry is prepared
  (`RpgAdjudicationPassService._sunlight_determined`). The GameMaster is
  asked once, on the request it has just read (same stable prefix, scene and
  recorded findings) plus a `[Sunlight clarification]` block naming those
  combatants, each under the `request` number of its operation, through the
  forced `determine_sunlight` tool. A well-formed answer for a still-missing
  combatant of the operation whose `request` it carries is taken (`sunlight`,
  `none`, `ambiguous`, or `established` naming a recorded finding). One extra
  provider call at most, never a loop; the Sojourner is not asked. Its
  tokens and latency are added to the pass's usage. **Only the GameMaster's
  own `ambiguous` reaches the coin below.** A provider failure or refusal on
  that call, a missing tool block, an answer that is not well-formed calls,
  one that does not match what its `request` asked (see "Sunlight at later
  rolls"), or one that still leaves an asked combatant without a usable call
  is the
  pass's typed failure (`AdjudicationPassError`, or the provider refusal),
  handled like a failure of the proposal call: nothing is rolled, flipped or
  written, and no ambiguity of the scene is inferred from a bad answer. The
  completed calls are part of the proposal the sequence stores, so a resume
  asks nothing and flips nothing. The pure layer still refuses a call-less
  entry (`invalid_selection`) as a backstop for callers that bypass the
  service.
* **Ambiguous.** Code flips one fair coin per call (`1d2`, 1 is sunlight) on
  the dice rails, before any Initiative die: `RollPurpose.DETERMINATION`,
  always hidden, the creature's and never the Sojourner's. Combatants in one
  call share the coin and, if identical, still share one Initiative roll.
* **Preserved.** Each finding (`in_sunlight`, `decided` by `gamemaster` or
  `coin`, `basis`) is on the record's event, in the `start_encounter` / `join`
  edge payload (so `coordination.replay` rebuilds it), on
  `Encounter.sunlight` (latest per combatant) and in the audit provenance
  with each coin. A later roll's determination is kept the same way (see
  "Sunlight at later rolls"). A Turn resumed after the Sojourner's own die serves the
  accepted coin again (the sequence's die ledger), and a delivered Turn's
  finding is replayed from the event log. A Turn that never delivered wrote
  nothing, coin included, exactly like its Initiative dice (see "Retry
  safety"): if it is adjudicated again, the determination is made again.
* **Same circumstances, changed conditions.** A later arrival that shares a
  recorded finding's position and time is called `established` with
  `same_as`; code copies that finding, coin included, and flips nothing. A
  fresh call is a reassessment and replaces the combatant's finding. Whether
  circumstances are the same is the GameMaster's reading; code has no
  position-and-time key of its own (see "Surfaced for the Owner").
* **Hidden information.** The basis and the coin are on no player or Writer
  surface. An unseen combatant's roll stays hidden as before. A seen
  creature's Disadvantage shows as it does for surprise (two dice).
* Generic light is not sunlight: nothing here reads a torch, a lit area or
  the map's `indoors` flag.

**The eight profiles.**

| Profiles | Authority | At entry |
| --- | --- | --- |
| Drider, Kobold Warrior, Specter, Wight, Wraith | typed in C11 (Sunlight Sensitivity) | roll the printed modifier, with Disadvantage in sunlight (`sunlight`) |
| Shadow, Vampire Spawn, Vampire | typed in C12 (Sunlight Weakness; Sunlight) | the same (`sunlight`) |

**C12 (accepted 6 December 2026).** The Owner accepted the native preview at
`ea6e5e7` for recording under schema 24. It is recorded, verified by a
write-once rerun and selected: `review-15d-m1/recording-c12/` (file
`9feca735…44c8`, projection `1093cf94-…`; C11 kept and superseded by digest).
The interim list `SUNLIGHT_PROSE_BOUND` and the `sunlight_guarded` reading
are removed.

**Sunlight at later rolls (review remediation).** Review confirmed a defect
family in the first delivery: a later saving throw or contest check read the
boolean its creature's entry had recorded (`prepare_turn` copied
`Encounter.sunlight` onto `TurnCreature.in_sunlight`), so a Shadow that
entered at A1 in sunlight and moved to B1 in shade still saved with
Disadvantage, and the same rolls outside a tracked fight were refused. The
Owner's ruling asks for the conditions at the roll's actual position and
time, reassessed when they change. Corrected at the contract:

* **The call is on the roll.** `RollProposal.sunlight` carries the same
  `SunlightCall` shape for an operation other than an entry: one call for
  each creature that makes a saving throw (a save effect's target, the
  target of a hit whose effect asks a save, a Topple's target) or a contest
  check in that operation and whose stat block turns it on sunlight
  (`D20RulesSystemAdapter.sunlight_rollers`). Nothing reads
  `Encounter.sunlight` unasked; `prepare_turn` no longer copies it.
* **Applied to that operation alone.** The preflight checks the calls
  before any die (`encounters.check_roll`: each names a creature that rolls
  there, once; every such creature has one; an `established` names a
  recorded finding). `_resolve_one` settles them (`encounters.settle_roll`)
  and hands the result to that operation's view of the creature only
  (`encounters.lit`), so a second roll in the same Turn is determined for
  itself. With no determination a roll still refuses (`missing_state`)
  rather than roll on a guess; the pass prevents that case, below.
* **Omission.** `_sunlight_determined` now covers these operations as well
  as entries: the same single clarification, listing each creature with the
  roll it is asked about, and the same failure split.
* **Ambiguous.** One fair hidden coin per call (`RollPurpose.DETERMINATION`,
  1 is sunlight), drawn inside the operation's scope before its own dice, so
  it is a step of the sequence: a Turn paused for the Sojourner's die
  resumes on the accepted coin, and an operation already resolved is folded
  from its record and determined by nobody again.
* **Reassessed, and reused when unchanged.** A fresh call is a
  reassessment. In a tracked fight it replaces the encounter's finding for
  that creature (`coordination.reassess`, a `sunlight` actor-turn event with
  the findings in its payload; migration 0055; `coordination.replay`
  rebuilds it). `established` reuses the latest finding, coin included, so
  an unchanged exposure is not re-flipped; within a Turn it may name what an
  earlier operation of that Turn is certain to settle
  (`encounters.recorded_before`). Outside a tracked fight there is no
  finding to name: each roll is determined afresh, and its determination is
  kept in the roll's audit provenance (`modifiers_json`, `sunlight`) and on
  its record.
* **Changed circumstances are the GameMaster's reading.** Code compares no
  position or time: #211 owns authoritative spatial state, and the scene has
  no typed sunlight, shelter or time fact. The call is made in the live
  context (the map, the scene, the recorded findings with their bases), and
  the contract tells the GameMaster to use `established` only when nothing
  relevant changed. One mechanical guard is reused, not invented: a sunlight
  call is treated like the other stated spatial facts, so a call about a
  creature that an earlier operation of the same Turn can move (a Push, a
  creature move that stops short) is refused to a later Turn.
* **History.** Delivered start and join events, their payloads and replay
  are unchanged. Records and proposals gain a field that defaults to empty.

**Sibling audit (defect family: a stated circumstance read from a cached
value).** Trigger: the review finding above. Inspected every reader of
`TurnCreature.in_sunlight` and of the `subject_in_sunlight` predicate.
`saves._creature_trait` (all save paths: `creature_effects`,
`creature_attacks` riders, `attacks` Topple) and `contests._creature`:
**patched** (they read the operation's determination). Initiative
(`encounters._exposed`, `_settle`): **already safe** (its own call at the
entry). `lifecycle.prepare` (a death saving throw) reaches the predicate
through `saves.refuse_contributors`: with no call path it now refuses
(`missing_state`) for a sunlight-bearing creature, where a tracked fight's
finding used to let it roll without applying the Disadvantage: **patched by
the same change** (refusal; executing it is **out of scope**). The creature's
own attack rolls (`attacks.py`, `stated` predicate): **already safe**
(refused), executing them **out of scope**.

**Identities.** Adapter `15b-d20-10` and manifest `15b-manifest-10` are
unchanged: this unpublished branch introduced them, and no governing set or
fingerprint moved on C12 (23 operations). `CERTIFIED_RELEASE` moves to C12's
projection; the three templates' digests move, so their C11 creature
certificates are stale. Inventory regenerated (three `traits` rows gain their
fact and digest, three profile rows read `sunlight`; no row added or retired,
no disposition moves). ADR-015b gains the `DETERMINATION` purpose note.

**Evidence.** `tests/pipeline/rpg/test_sunlight_at_entry.py` (all eight
profiles at both entry points: sunlight, none, coin heads and tails,
undetermined; surprise; shared and separate coins; reuse, reassessment and
replay; the coin's request), `tests/pipeline/rpg/test_sunlight_determination.py`
(what counts as missing, which answers are taken, who is left for the
pass to fail, usage, a malformed answer; what an `established` call may name
across a Turn; saves and contests from the roll's determination on the
recorded C12; a contest through `adjudicate` after a move into shade, out of
one, unchanged, outside any fight, and twice in one Turn; a resumed Turn
folding a settled check), `tests/pipeline/rpg/test_sunlight_at_roll.py` (a
Shadow's Topple save through `adjudicate`: moved into shade, unchanged
exposure with its coin, no tracked fight, the omitted call, a valid
`ambiguous` answer, seven failed clarifications with no die drawn),
`tests/ingestion/mechanical/test_sunlight_at_roll_sequences.py` (through the
orchestrator, the sequence and the event log, with S1 in memory: the
reassessment logged and replayed and reused by the next Turn, one coin across
a pause and resume, a failed clarification leaving nothing),
`tests/ingestion/mechanical/test_sunlight_at_entry_on_published_release.py`
(through `POST /api/stories/{id}/turns`: ordinary start and join in one
GameMaster call; an omitted call recovered by a decisive answer at start and
by an existing finding at join; five kinds of unusable answer failing the
Turn with nothing rolled or tracked; an answered ambiguity settled by one
hidden coin with one clarification, a pause, and a resume that asks and
throws nothing; findings in the event log and replay; nothing on a player or
Writer surface; a Shadow's Initiative in and out of sunlight on the recorded
C12). The later-roll cases run with S1 in memory, not through the HTTP API,
whose published binding has no S1.

**Boundaries.**

* Standing findings live on the encounter and end with it. A later fight is a fresh
  determination; the earlier finding remains in the event log and audit.
* Initiative, contests and saving throws are covered. These creatures' own
  attack rolls still refuse on the `stated` predicate (`attacks.py`),
  unchanged; none of the eight has a roster-admitted attack entry.
* A reassessment happens when a roll that turns on sunlight is made, not as
  an operation of its own: a *Daylight* cast changes nothing until the next
  such roll, whose call then says so.
* A death saving throw by a sunlight-bearing creature refuses
  (`missing_state`): no operation carries a determination for it.
* Outside a tracked fight nothing holds a finding between Turns, so two
  rolls there that the GameMaster each calls `ambiguous` are two coins.
* Whether `established` still holds is the GameMaster's reading in the live
  context; code does not check it (#211 owns spatial state), so a mistaken
  `established`, after a creature's move in the same Turn included, reuses
  the earlier finding.
* A clarification's answers name the roll as well as the creature (PR #237
  review). Each operation asked about carries a code-owned `request` number
  (its place in the Turn's proposals), every answer gives the `request` it
  answers, and it settles that operation alone: a creature that rolls in two
  operations is asked about twice and determined for each, whatever order
  the answers come in. Creatures of one operation may share a call (one
  position, one coin). `request` is routing only and is not stored on the
  call. An answer with no `request`, for a `request` not asked, for a
  creature not asked about under it, or a second one for a creature already
  answered there fails the pass like any failed clarification, before any
  die; one answer never settles two operations.
* Proved through the normal entry points: a Topple's target, a save effect's
  target and a contest. The hit-effect save of a creature's attack takes the
  same `saves.prepare` and the same call and has no sunlight case of its
  own; a save a committed move's own effect forces is prepared before the
  operation's call is applied, so against a sunlight-bearing target it
  refuses (`missing_state`) rather than roll.
* A sequence stored before this change with an unresolved sunlight-bearing
  roll carries no call and refuses on resume. None exists: C12 and these
  rolls have not left this branch.
* The GameMaster is not shown the map's `indoors` flag or the world state's
  `time_of_day` in the mechanical scene; it reads location and time from the
  story context it already has.
* The vampires' 20 Radiant damage at the start of a turn in sunlight is not
  executed and stays prose in C12.

## Sheet legality: Hit Point maximum (AC2, first slice)

The [C13 recording](../../review-15d-m1/recording-c13/README.md) applies the Owner's December 7 acceptance of the native preview at `822b6540`. The recorded package adds 43 HP facts on 18 components under schema 25. The source inventory keeps its rows open pending ordinary play evidence.

New characters proposed on a C13 binding are checked before acceptance. Character state stores the maximum and the evidence for how each level contributed to it. For the first level the evidence is `level_1`. Later levels use `fixed` or `rolled` with the raw die result. Each later gain has a minimum of 1 after Constitution. The checker reads class amounts and held increases from the binding and keeps current HP, temporary HP, and maximum reductions separate. C12 lacks the required rules.

The validator applies Dwarven Toughness from creation and Draconic Resilience from its Sorcerer acquisition level. It uses the Constitution modifier at the time each level was gained and applies later increases retroactively. If different possible acquisition histories imply different maxima, it requests evidence before accepting one.

The revision service checks affected changes before writing, including changes to holdings that support a Constitution adjustment. It accepts missing historical evidence on repair and protects already recorded level and gain entries. Unrelated revisions can proceed. Tests exercise the sheet validator and service through the recorded binding. The [recertification matrix](../../review-15d-m1/recording-c13/recert/behaviour-matrix.json) lists the before-and-after cases.

Remaining AC2 evidence includes the ordinary product path for the twelve class core-trait components, initial and later HP gains, Constitution increases, multiclass HP, Dwarven Toughness and Draconic Resilience.

### Player sheet repair and gaining a level

The repair is PR #241 (`crd-15d/repair-review`), merged at `78b6bf5e`. Gaining a level is on `crd-15d/xp-advancement`, which carries that merge and the recorded C14 (PR #242, merged). Nothing is published or activated. No inventory row changes disposition.

**What the player can do.** In an RPG story in play, the sidebar's Sheet panel (`frontend/src/RpgSheetPanel.tsx`) reads `GET /api/stories/{id}/rpg/sheet` and shows the level, Experience Points, whether the stored Hit Point maximum is the one the build states, the next level's threshold, and either the levels that can be gained or why none can (below). When the maximum is illegal or not established it offers a repair through `POST /api/stories/{id}/rpg/sheet/repair`:

* **Evidence only.** The request carries the reviewed sheet revision, `confirm`, and, for a sheet that records no Hit Point evidence, one entry per level: `level_1`, `fixed`, or `rolled` with the die result. Any other field is refused by the contract. `services/rpg_sheet.repair` rebuilds the state from the stored sheet inside the transaction, computes the maximum with `sheet_legality.stated_maximum` and changes `hit_point_gains` and `hit_points` only. `revise_character` (whole-state replacement, judged for Hit Points alone) is not reachable from any route.
* **Review, then confirm.** `confirm: false` writes nothing and returns the change (maximum and current Hit Points, before and after). Confirming sends the same evidence at the same revision. Current Hit Points move only when they exceed the corrected maximum less any recorded `maximum_reduction` (`rules-glossary.md` "Hit Points"; the effective maximum `pipeline/rpg/damage.py` already reads): stored 30 with a reduction of 10 and 25 current, corrected to 18, leaves 8, and the preview states the reduction. Temporary Hit Points, the reduction itself and every other field are untouched. A request that would change neither the maximum nor the evidence is refused, so the repair never moves current Hit Points alone.
* **Refused, unwritten:** a revision other than the one reviewed (`409 sheet_revision_stale`, so a repeated request cannot apply twice); an unresolved roll or in-flight turn of the story (`409 turn_in_flight`, the same events that hold a 2b adoption); a superseded binding (`409 sheet_authority_unavailable`); evidence for levels that already record it, an out-of-range die result, a wrong count, a maximum that cannot be established, nothing to change, or any repair while a correction waits for the GameMaster (`422`). The panel shows the reason, drops its review and re-reads the sheet; it replays nothing.
* **Recorded evidence stays final** (as merged). Supplying evidence is possible once, for a sheet that has none.

**How a sheet comes to need it.** Setup on a binding that states the Hit Point rules (C13) refuses an unevidenced or illegal maximum, so a new character never does. A sheet accepted under an earlier binding is refused under it once the package moves on (the panel then shows that its rules binding is not current, and nothing else), and reaches the current binding only by 2b adoption, which leaves its state untouched. `test_a_sheet_adopted_onto_a_binding_with_the_rule_is_repaired_there` models that path with the real adoption service: the package's binding moves by an activated override-set change, and the earlier binding's content lacks the gain rule. It is not a C12-to-C13 projection move on a published release. Every repair witness is a single-class Fighter. **Adoption has no route or UI** (`issue-2b-character-state.md`, "No production creation or request route"), so in the product as it stands **no ordinary player can reach the repair**: a new character never needs it, and an older one cannot arrive.

**A correction a recorded reduction would leave with no maximum (Owner ruling, 7 December 2026).** When the corrected maximum is at or below the sheet's recorded `maximum_reduction`, the repair is not refused and not written: it is held for the GameMaster. The ruling was given in the session that built this and is recorded here; it is not yet on #231.

* **The player's part.** The review says the GameMaster settles it, that death is possible, and that the outcome cannot be chosen or previewed; the only controls are "Send to the GameMaster" and "Back". Confirming sends the same request as any repair (evidence, revision, `confirm`; the contract still refuses every other field). It writes one `held` event (the evidence and the sheet revision; the corrected maximum is recomputed from them) and no field of the sheet. While it waits the view carries `correction_held`, the panel offers no repair, and a second repair is refused. The play view then disables the typed action and a move on the map and offers "Send turn for the GameMaster's ruling", which sends a fixed in-character line and keeps the typed draft for afterwards (`frontend/src/StoryView.tsx`; `StoryView.test.tsx`).
* **The GameMaster's part.** The story's next Turn is the correction's own. The orchestrator loads the held correction before adjudication, refuses a Turn that also carries a map move, route answer or trigger (pipeline error, nothing written, the hold stays), and calls `RpgAdjudicationPassService.settle_correction`: the code-owned facts (stored and corrected maximum, the reduction, current Hit Points, the encounter round when one is tracked) and one forced tool, `determine_reduction`, answering `{timing, basis}`. The player cannot supply the answer: the repair request has no outcome field and only the provider's tool call is read. The Turn's own text is still part of the context the GameMaster reads (the stable prefix is assembled once), so that it "establishes nothing about the reduction" is a prompt instruction (`docs/prompts/rpg_adjudication.md`, v23, "When a sheet correction waits"), not a code rail. The basis stays in the event; it is not shown to the player or the Writer.
* **What code does with the answer** (`services/rpg_sheet.settle`, in the Turn's delivery transaction, against the held revision):
  * `expired`: the reduction is cleared and the repair finishes as an ordinary one (current Hit Points only capped).
  * `active_same_round` (offered only while an encounter round is tracked, and refused without one): the SRD rule applies (`playing-the-game.md`, "Instant Death": a creature whose Hit Point maximum reaches 0 dies). Maximum corrected, current Hit Points 0, `death_state.dead`.
  * `active_later_round`: no retrospective death for a GameMaster or system error. The reduction is lowered to the corrected maximum less 1, so the character keeps an effective maximum of 1; current Hit Points are capped at 1 and never raised.
  * `unresolved`: the story so far does not settle it. Nothing on the sheet changes, a `deferred` event releases the hold, ordinary Turns go on, and the player may send the correction again.
  * A character already dead stays dead, and one at 0 Hit Points stays at 0, under every answer. Nothing heals.
* **Failure.** A provider failure, a refusal or an answer outside the tool's schema is the pass's typed failure: nothing is written, no timing is defaulted, and the correction is asked again on the next Turn. A Turn that fails after the determination rolls back with it. A sheet revised between hold and settlement fails the revision check and writes nothing.
* **Who pays for that Turn (Owner decision, 8 December 2026).** Afterworlds does. The decision was given in the session that built this and is recorded here and in ADR-013's amendment; it is not yet on #231. The turn route charges nothing for a delivered hosted Turn whose own `settled` or `deferred` event carries its `turn_id`, and records `hosted_turn_cost_waived` in the entitlement ledger: the cost `TurnCostPolicy` computes and the reason, with no balance moved (`EntitlementService.waive_hosted_turn_cost`, idempotent per Turn; a Turn is never both waived and charged). An exhausted balance does not block the correction. When a Turn without a move is submitted, the server reads the hold itself (`api/access_path.probe_held_correction`, in its own session). With an active subscription whose only obstacle is `credits_exhausted`, `select_access_path` then selects hosted with `correction_only`. The orchestrator delivers such a Turn only as the correction's own. It refuses an out-of-character Turn before any further pass, and any Turn that reaches the Writer without the correction's ruling, as a pipeline error that writes and charges nothing. Nothing the client sends (the play view's "I pause for a moment." included) waives or admits a Turn. No subscription, an inactive one, a move, RPG resume and Branching begin keep the ordinary block, and runnable BYOK keeps precedence and records no hosted cost.
* **Readings made here, for the Owner to confirm.** "Same round" needs a round to compare, and the stored reduction records neither its cause nor when it was applied, so the GameMaster reads the story and code only gates the answer on a tracked encounter; outside one, death is not offered. The 1 Hit Point floor is applied to the effective maximum by lowering the reduction, not by raising the maximum above what the build states. The held Turn is spent on the determination and does not also resolve an action.

**What a repair leaves behind.** The supplied evidence stays on the sheet (`hit_point_gains`) and the revision counter moves. A held correction is reconstructable from `rpg_sheet_corrections` (migration `0056`): append-only `held`, `settled` and `deferred` events per story, each with the sheet revision, and for a settlement the Turn, the timing, the basis and the Hit Point values before and after. An ordinary repair still has no event: the 2b store keeps the current document only, and the seam writes an application log line. See "Surfaced for the Owner".

**Gaining a level (C14, this branch).** The source has one rule: the GameMaster awards Experience Points, and a level is reached when the total equals or exceeds the Character Advancement table's number (`rules-glossary.md:788`, `character-creation.md:653`; multiclassing uses the same table, `:895`). Both halves are now built; the section below supersedes the earlier "why no level can be gained" (C13 had no table and no award).

* *The award.* The adjudication tool (`pipeline/rpg/caller.py`, prompt v25 "Awarding Experience Points") admits `experience_award {basis, reason, …}` only in a Turn that proposes no roll and no trigger; anything else is a typed `INVALID_SELECTION` and the Turn writes nothing. The source has two kinds of award, and the tool keeps them apart:
  * `basis: "challenge"` with the GameMaster's `amount` (≥ 1): a challenge overcome or an adventure completed (`rules-glossary.md:788`, "awarded by the Game Master"; no amount is fixed). This is the GameMaster's judgment and nothing else in the story gates it: no stored creature, dead or alive, hidden or not, blocks it.
  * `basis: "creatures"`: defeating or otherwise neutralizing a monster, whose XP is the printed value its CR fixes (`monsters.md:203-207`; `rules-glossary.md:1364`, Stat Block "CR"), never an amount the GameMaster states. The selected package keeps that value as prose (`monsters.parts_of_a_stat_block.challenge_rating`, `experience_points` prose-bound, `no_identified_structured_use`; `CreatureChallengeFact` carries the CR but no XP), so on C14 and C15 the adjudication pass refused it before anything was written. *Pooled per encounter (`crd-15d/encounter-xp-pool`, prompt v29, #231 policy B and the Owner's decisions on it; see "Encounter settlement" below), which replaced the solo payment described next:* the claim names every defeated creature and every helper, each with a private rationale, never an amount; how a defeat is proved there supersedes the solo proof below. *Paid on C16 (`crd-15d/solo-creature-xp`, prompt v27, superseded):* the claim named one creature by its scene id and carried no amount (an amount is refused). `pipeline/rpg/creature_rewards.creature_reward` pays the creature's bound printed XP only when all of these hold, and otherwise refuses with one fixed `unsupported_capability` text that names no creature (the reason is logged, not returned): the story has exactly one character; the creature has not been paid for; it is this story's current creature and is dead; its template is reviewed (`REVIEWED_TEMPLATES`, then the Wolf only; 259 profiles since, see "Creature Experience Points (C16)") and certifies; its C16 fact is one printed value with no lair variant; and exactly one delivered record shows the character's own `weapon_attack`, targeted at that creature and not hidden, setting its `death_state` dead, under the template digest still bound. Delivered records are direct `rpg_roll_audit` rows (no sequence) and the provenance records of *completed* action-resolution sequences, roll or decision events (a melee kill passes through the knockout decision); an active or ready sequence is provisional and does not count. A dead creature alone, the GameMaster's prose, or a supplied amount proves nothing. The pass prices the award before the Writer; the orchestrator re-proves it at delivery inside the Turn's transaction, writes the sheet and its `awarded` event (`basis: "creatures"`, `amount_from: "stat_block"`), and records the creature in `rpg_creature_rewards` (migration `0058`, keyed by creature, its event unique), so the same creature is paid once across Turns and retries, a failed delivery rolls all of it back, and a concurrent second payment fails on the key. Each wolf is its own creature. Held cases are listed under "Unsupported legal cases".
  * **Encounter settlement (#231 policy B and the Owner's decisions on it, `crd-15d/encounter-xp-pool`, 8 December 2026).** *Authority:* this slice's first assignment of 8 December 2026 states that #231 policy B is approved and gives it as: "GM identifies party members who materially helped, including nondamaging support; pool encounter XP, divide it equally among identified helpers and round down once. Two Wolves worth 50 each shared by three give 33 apiece. Include NPC companions where the GM identifies them." The integration assignment of the same day relays these as the Owner's decisions: exact personal XP posts immediately even if the amount indirectly hints at concealed facts; only the personal XP, its total and ordinary level availability are published, never the helper count, identities or a hidden breakdown; payment has no target-observation or roll-visibility prerequisite; support and companion contributions count; every defeated target and helper is bound to the particular encounter; duplicate payouts are prevented; nonlethal neutralization pays when the GameMaster determines the threat was genuinely neutralized in accordance with the SRD; a mere dead roster entry earns no ally or enemy credit; an older ended encounter is not abandoned when newer ones exist; the full private rationale is kept for later out-of-character verification by a separate worker; companion shares are durable and stat-block progression is separate from payout. Neither statement is on #231 or PR #244 at the time of writing; this quotes the assignments, not the Owner. The SRD has no division rule (`monsters.md:205`, `rules-glossary.md:788` and `:1364` say only that characters receive a monster's XP, awarded by the Game Master), so the policy is Afterworlds' ruling, not a source reading. The separate visibility-stamp branch (`crd-15d/visible-creature-reward`, an observed-kill requirement) is obsolete under these decisions and is not merged. *The claim (prompt v29):* `experience_award {basis: "creatures", defeated: [{kind: "creature", subject_id, outcome: "killed" | "neutralized", rationale}, …], helpers: [{kind, subject_id, contribution}, …], reason}`, no amount, in a Turn with no roll. The retired shapes (one `creature`; `helpers` alone; a defeat or helper without its rationale) fail the proposal schema and are refused in the fixed text. *What code proves* (`pipeline/rpg/encounter_rewards.encounter_settlement`): each subject is named once; no defeated creature has an open association with the story's character or party (`dnd5e_creature_associations`: a companion, so an ally's death earns no one anything); the encounter is an **ended**, unsettled one read from its logged edges (`rpg_turn_edges`: the `start_encounter` with its id, every `join`, its `end_encounter`) whose roster (everyone in those orders, leavers included) holds every named subject. Candidates are tried newest first and the first in which everything proves is settled, so an older ended encounter stays settleable after newer ones. Each defeat goes through `creature_rewards.creature_reward`: unpaid (by this ledger or the earlier solo `rpg_creature_rewards`, keyed by creature); this story's current creature; a reviewed template that certifies and prints one value with no lair variant; then, for `killed`, dead now with at least one delivered record whose own sheet effects set its `death_state` dead (a direct `rpg_roll_audit` row, or a record on a *completed* sequence's event ledger), whoever caused it and at any visibility, every such record delivered within the encounter, and any digest a record certified equal to the bound one; for `neutralized`, alive now (the end of its threat is the GameMaster's determination, kept with its rationale; one named neutralized that is dead is refused). A creature helper that is dead must have died within the encounter (a dead roster entry is no helper) and not to the character's own `weapon_attack` (that is a foe). *Within the encounter* means the record's operation ran while that encounter was tracked: `resolve_turn` binds every newly resolved operation whose own effects set a creature dead (the records `death_records` reads; no other operation's provenance changes), in a direct Turn or a sequence (resumed or not), to the encounter its coordination tracked at that point, before the operation's own edge (`in_encounter` in its audit provenance, `null` outside any). A record resolved before that binding existed is read as before: every Turn that delivered it (an audit row's Turn; a sequence's originating Turn and each Turn that audited it) has a `turns.timestamp` at or after the Turn that logged the start and at or before the Turn that logged the end. A claim that leaves out a roster creature the party is proved to have killed there (not a companion, its kill payable unnamed, and a death record dealt by the character's `weapon_attack`, the character, a companion or a named creature helper, at any visibility) is refused in the fixed text and may be corrected; a body anyone else left, a neutralization and a renewal stay the GameMaster's. The share is `pool // helpers`, rounded down once (two Wolves, 100, three helpers: 33 each, remainder 1). *What is written:* delivery re-settles inside the Turn's transaction from the same claim and must equal what the pass priced, then writes, all or nothing: `rpg_xp_settlements` (unique per story and encounter, and per Turn; its `payload` is the private record, below), `rpg_xp_settlement_creatures` (keyed by creature, so a defeat pays once across settlements; `evidence` holds its death records, outcome, template and binding), one `rpg_xp_shares` row per helper by identity (exactly one of `sheet_id` or `creature_id`), and, when the character's share is at least 1, the sheet and its `awarded` event (`amount_from: "encounter_share"` and the `settlement_id`, nothing about the encounter, pool or helpers). A character the GameMaster does not name is not paid, its sheet does not move, and the Writer is told nothing about Experience Points. A companion's share is durable in `rpg_xp_shares` by its identity; its creature document and revision do not move, because stat-block progression is separate from payout (see "Surfaced for the Owner"). The Writer is told only the character's own amount, its new total and that a level is the Sojourner's to take from the sheet; the sheet view carries the ordinary `advancement_available`. Every refusal is the one fixed text, the reason logged for the operator only. Migration `0059`; the record is its existing JSON `payload`, so no migration is added. *For later review:* the private record's fields are listed in `review-15d-m1/xp-advancement/EVIDENCE.md`, "Private settlement record".
  * **Combined #231 candidate (8 December 2026, local integration on `crd-15d/c16-encounter-awards`: `crd-15d/encounter-xp-and-ooc` with `crd-15d/ooc-roll-evidence` at `54400f2f`, the hosted OOC diagnostic billing of `crd-15d/ooc-billing` at `b92d6c39`, and the documentation of `crd-15d/encounter-xp-pool` at `4a1b2469`).** It supersedes the settlement description above where they differ. *Claim* (prompt v29–v31, `models.rpg.ExperienceAwardProposal`): the GameMaster names every creature `defeated` (`killed`, by whoever struck it and however the roll was shown, proved by `creature_rewards.death_records` within the encounter: the encounter each operation was bound to when resolved (`in_encounter`), or, for an older unbound record, only when every delivering Turn lies strictly between the start and end Turns, since a boundary Turn cannot order the operation against the edge (`encounter_rewards._within`); or `neutralized` while alive, the GameMaster's determination) with a private rationale, every helper with a private contribution, `renewed` for a creature whose earlier defeat was paid (migration `0060`), and optionally on each defeat and each helper but the character `knowledge {known, anchor}`: the GameMaster's judgment, anchored in the story, of whether the character knows of it. Any ended, unsettled encounter holding every named subject may be settled, newest first. *Private evidence* (`encounter_rewards._settle_in`, schema 1, the settlement row's payload): the claim's rationales and judgments, the encounter's edges and roster, each defeat's template, printed amount and evidence (its death records and the whole rules binding it was priced under), the pool, divisor, share, remainder and `disclosure`. The `awarded` event names only the character's amount and the settlement id. *Writer:* the character's own amount and total only, never other recipients, the pool, the rationales or the disclosure (`RpgAdjudicationPassService`, `test_two_wolves_shared_by_three_helpers_pay_33_apiece_once`). *Disclosure* is `known` only when every defeat and other helper is judged known, `hidden` only when one is judged unknown, otherwise `unknown`. A token seen or unseen at Initiative, or an Invisible condition on the killing roll, decides nothing: the merged branch's Initiative-based classifier was not carried over, because what was secret when it happened may since have been revealed and the reverse. *OOC anomaly questions* (`pipeline/rpg/ooc_outcomes`, wired through `api/pipeline_wiring._make_rpg_ooc_outcomes` into the orchestrator's OOC path, read-only, no model call): an Experience Point question is matched to the award of the amount named, its event linked to its settlement by id, and the settlement checked key by key against its own schema-1 record and the creature and share rows, then each paid amount read again as the value its stat block prints under the recorded binding (`creature_rewards.printed_experience_points`, an exact-binding replay). Records that disagree, or amounts that add up but are not the printed values, are a platform error (`OocVerdict.ERROR`); a `known` cause is explained without names or counts and with what the check does not prove (who counted as defeated or helping); `hidden` gets the one fixed secret reply; `unknown`, an older record, or an amount that cannot be read again is confirmed but left unexplained (`unverified`), never called intended. Every reply is a fixed text chosen by the typed verdict from the records alone: it never depends on the Sojourner's guess, and a follow-up guess without a question about the outcome reaches the ordinary OOC Writer, which is given no recipient, rationale, judgment or status. Rolls are as built on `crd-15d/ooc-roll-evidence` (`pipeline/rpg/roll_evidence`: a hidden modifier proved from the ledger is the only secret roll reply). *Billing* (ADR-013, "Amendment — the OOC diagnostic Turn that confirms an Afterworlds error"): on hosted access only a Turn whose own check returns `error` is waived (`ooc_platform_error_confirmed`); every other verdict, and every unrecognized OOC question, is ordinary OOC billing; the verdict is never read from the client. Evidence: `tests/ingestion/mechanical/test_ooc_anomaly_questions.py`, `tests/ingestion/mechanical/test_ooc_diagnostic_billing.py`, `tests/api/test_access_path.py`, `tests/pipeline/rpg/test_ooc_outcomes.py`, `tests/pipeline/rpg/test_roll_evidence.py`, and the settlement tests above; see `review-15d-m1/xp-advancement/EVIDENCE.md` "Combined #231 candidate" for what ran.
  * **Settlement attribution (`crd-15d/settlement-attribution`, prompt v32, 8 December 2026).** It supersedes the attribution rules above where they differ. *Authority:* the assignment of 8 December 2026 states: "price creatures the party genuinely defeated or neutralized, regardless of last hit, then pool XP and share among material helpers. GM owns contextual attribution; the system owns proven operations, amounts, and completeness." This quotes the assignment, not the Owner. *Defect:* the former completeness check (`_foe_killed`) read a party killing blow as proof of a foe, so a helpful ally the character felled by accident could be neither a helper (refused as "a creature the character killed") nor left out (refused as an omitted foe kill), only priced as a defeated enemy; and a death dealt by anyone outside the party blocked nothing, so it could be silently omitted. *Rule:* the claim carries the GameMaster's explicit disposition of every roster creature that died in the fight, kept in the settlement's private record: `defeated` (materially overcome by the party, whoever struck the last blow; priced), a helper (a fallen ally, even felled by the party's own blow, takes a share and is never priced), or `excluded {kind, subject_id, rationale}` (overcome by another side alone, or fallen without helping; neither priced nor paid). *Cross-checks* (`encounter_rewards._settle_in`): an excluded creature has a delivered death record within the encounter; a dead helper died within it, to whoever's blow; a defeat is proved as before. *Completeness* (`_casualty`): a roster creature left unnamed that is not a companion and whose kill within the encounter would pay unnamed blocks the claim, whoever dealt the death, before anything is written; the corrected claim settles. Who struck and any side the map drew a token on are evidence for the GameMaster, never eligibility; no faction model is added. In a three-way fight with two 50-XP threats, one overcome by the party and one by an independent faction alone, the claim names the first `defeated` and the second `excluded`: the pool is 50. The record keeps schema 1 and adds `excluded` (each with its rationale and death records); the OOC check reads the record's other keys as before. Evidence: `tests/ingestion/mechanical/test_creature_reward_on_published_release.py`.
  * After this split, what stops a creature's defeat being paid as a `challenge` amount is the prompt alone: a dead creature neither proves who earned the defeat nor identifies a living one neutralized, so no code rail tells the two apart. The orchestrator writes a challenge award at delivery through `rpg_sheet.award_experience` against the sheet revision, with an `awarded` event in `rpg_sheet_advancements` (migration `0057`, append-only, unique per Turn), so a Turn retried after a failed delivery awards once (tested), and a second award for a Turn that already has one is refused (tested at the service). Replay of a delivered Turn is not separately tested. The Writer is told the amount and the new total, not the reason. No route lets a player award anything (`test_the_player_gains_a_level_and_never_awards_experience`).
* *Eligibility.* `pipeline/rpg/advancement.thresholds` reads the bound C14 rows (all twenty, contiguous, strictly rising, or it refuses as `MISSING_AUTHORITY`); the view carries `next_level_at`, `reached_level`, the blockers, one `offer` per class held and one (`class_level` 1) per other class of the binding. Levels are gained one at a time; with enough Experience Points for several, each is its own reviewed gain.
* *The gain.* `POST /api/stories/{id}/rpg/sheet/advance` (`class_record_key`, `method`, `confirm`, against the revision, and `roll` only against a stored die request, below; no amount or level accepted) previews, then writes one revision through `rpg_sheet.advance`: class level, level history, the Hit Point gain under C13 (`stated_maximum`, Constitution modifier, minimum 1), the class's Hit Point Dice pool, and usage-counter maxima from the class progression, with an `advanced` event holding the before and after values. The validator and readiness checks must pass on the result or nothing is written. Current Hit Points do not move: the source adds the gain to the Hit Point maximum (`character-creation.md:775`).
* *The die.* The method is chosen before any result exists, and no result is replaced on a retry. Each offer says who rolls (`rolled_by`).
  * Under `ai_rolls` the server rolls the Hit Point Die only on confirmation, in the write's transaction, and the result reaches the player only with the commit. A preview rolls nothing; a failure after the roll rolls back unseen (tested); the same request again is stale (`409`), so a seen result is never rolled again.
  * Under `player_rolls` confirming `rolled` stores the request (a `pending` event: class, level, die; the sheet does not change) before the player rolls, and the view carries it as `die_request`. Retrying returns the same request with no new event. While it is open the fixed value, another class and a result outside the die are refused; a result sent before the request, or in a preview, is refused. The player then sends one result (`roll`), rolled in the browser (secure randomness, sent as soon as it is drawn) or reported from a physical die, as `player_rolls` already allows for any roll (ADR-015b 15b-16 puts anti-cheat out of scope). The level is written with `rolled_by: "player"`; the request is closed, and the same or a different result sent again is stale. A request stays the player's if the story's dice later change hands.
  * Why not the action-resolution `pending_roll_requests` (15b): a pending roll there is a step of an active narration sequence with a non-null originating Turn, consumed by advancing that sequence toward narration, with a closed `RollPurpose` vocabulary; it would also be one of the `blocking_events` that refuse a sheet change. A level gained between Turns has none of those, so reuse would change the 15b contract. The request is kept in the advancement log instead.
* *Admitted cells, fail closed.* A level brings whatever the class progression lists, and the typed facts do not say which of those need a player choice (Fighting Style, a subclass, Metamagic) or change a sheet field the product cannot yet write (speed, Unarmored Movement). `advancement.REVIEWED_LEVELS` names the cells reviewed against the SRD text as needing neither: Barbarian 2, Fighter 2 (adds the Action Surge counter), Fighter 5, Rogue 2, Rogue 5. At run time the binding's entitlements at that level must equal the reviewed set and no known count may rise, or the gain is refused with the features named.
* *A first level in a new class (C15, this branch).* Offered and confirmed through the same view and route; a further level in a class already held has no prerequisite. Before the roster check, `advancement.gain_refusal` reads from the bound (effective) package: the key must be a class record; the C15 `multiclass_prerequisite` (its least score, for the new class and every current class) against each class's `class_primary_ability`, an `any_of` row met by one ability and an `all_of` row by all, as printed (this slice's instruction, 8 December 2026: preserve the printed any/all; not a recorded Owner Decision), scores read through `grants.ability_score`; then the class's `as_a_multiclass_character` facts (`MulticlassProficiencyGrantFact`, `MulticlassSkillProficiencyChoiceFact`), where any grant or choice is refused by name because the sheet cannot yet record a grant made at a gain. The level 1 starting proficiencies are never applied: entry adds a `ClassLevel` at 1 with the class's bound Hit Point Die, the Hit Points for a level after 1 (`MulticlassHitPointsFact` in `stated_maximum`), a separate pool for a different die, and the class's level 1 counters. A second alternative base Armor Class (Barbarian's or Monk's Unarmored Defense, Draconic Resilience) is a choice (`character-creation.md` "Armor Class") and is refused. An override on the class, its entry record or a reviewed feature refuses, as for any cell; the species check applies at the character level reached. Admitted: **Monk 1** only (Martial Arts, Unarmored Defense; the entry record grants nothing). Every other class is refused for its entry grants and level 1 features, both named (Fighting Style and Weapon Mastery, Expertise, Thieves' Cant, Divine or Primal Order, spells, Eldritch Invocations). After entry, Monk's Unarmored Defense refuses Armor Class in play (`ARMOR_CLASS_CONTRIBUTORS`, witnessed) and Martial Arts refuses the Monk's own weapon attacks (`ATTACK_CONTRIBUTORS`, read from code), as for any Monk.
* *Deletion.* `rpg_sheet_advancements` is in the terminal disposal registry (`operations/disposal.py`, CRD Issue 22), so a deleted Story's awards, die requests and levels are removed and the verification sweep finds none (`test_terminal_disposal_removes_the_advancement_log`, with a negative control run by hand). The sheet-correction log (`rpg_sheet_corrections`, migration `0056`) is registered beside it, from PR #241.

**Remote boundary (ADR-021 D6/D8).** The routes reach the owner through `api/rpg_sheet.RpgSheet` on `app.state`, wrapped remotely in the same `ScopedSeam` as the orchestrator and RPG action seams: a direct call with no trusted scope, another account's scope or a scope bound to another Story is refused before a sheet is read or written, and the call holds the account fence (`test_owning_service_seams_refuse_unscoped_and_cross_account_calls`). No policy is added. The RPG setup seam (`api/rpg_setup.py`) is reached only through the Story guard and has no such wrapper; it is not changed here.

**Evidence.** `tests/services/dnd5e_state/test_sheet_repair.py` (real database, the selected C14 records behind the binding, which carry C13's Hit Point facts unchanged: evidence supplied, previewed and confirmed; every other field byte-equal; a lowered maximum and its current Hit Points; each refusal unwritten; the pending-sequence hold; a binding with no rule; the adoption path; the bound C14 table and a repair that is not a way to a level; the API seam's views and error envelope), `tests/api/test_rpg_sheet_routes.py` (over HTTP: the contract refuses any field but evidence; a story with no accepted character; other stories; the route list), `tests/api/test_remote_isolation.py` (both routes in the foreign-story probes), `frontend/src/RpgSheetPanel.test.tsx`. For the held correction: `test_sheet_repair.py` (the hold writes one event and no sheet field; each timing's settlement; death needs a round; dead and 0 Hit Points preserved; a revised sheet lapses; no outcome field), `tests/services/dnd5e_state/test_sheet_correction_turn.py` (the real orchestrator and adjudication pass with a scripted provider: the next Turn asks and settles; failure, refusal and a malformed answer write nothing; deferral; rollback and re-ask; a dead character stays dead), `tests/persistence/test_migration_0056_sheet_corrections.py`. For a level: `tests/services/dnd5e_state/test_sheet_advancement.py` (the table read from the binding; the roster checked against every class's progression at levels 2 to 5, with a negative control; below the threshold; no table; Fighter 2 fixed and server-rolled with the 1 Hit Point minimum; a server die lost with its transaction; the player's die requested first, retried, refused while open in every other form, used once and stale after; a request kept when the dice change hands; several levels until a choice; a Fighter/Rogue multiclass gain; an illegal result refused; stale and repeated requests; an award once per Turn; a level gained over HTTP through the real routes under both dice modes, with the sheet seam on the seeded store), `tests/services/dnd5e_state/test_experience_award_turn.py` (the real orchestrator: an award delivered and then a level gained from the sheet; a Writer failure rolls back and the retry awards once; unusable awards write nothing, and a creature reward, with or without an amount, fails typed in fixed text), `tests/ingestion/mechanical/test_xp_advancement_on_published_release.py` (over HTTP: a challenge award delivers beside a hidden dead creature and a living one, neither named in the response; a creature reward is refused for both, pays nothing, names neither, and the next challenge award delivers), `tests/persistence/test_migration_0057_sheet_advancements.py` (the log as the ORM states it, its constraints, and terminal disposal), `tests/ingestion/mechanical/test_creature_reward_on_published_release.py` (the production orchestrator on the published C16 release. Settlement through ordinary Turns: Initiative for the character, two Wolves, a Guard and a Mastiff, the character clubbing each Wolf dead on its own turn, the encounter ended; the GameMaster names both Wolves killed and the character, Guard and Mastiff as helpers, and each gets 33 of 100, remainder 1; the Writer is told 33 and the total and none of the pool, helper count, rationales, reason or ids; the private record's fields, the companions' documents and revisions unchanged, and the `awarded` event holding only its own amount and the settlement id; the same claim again and after a reload refused, and a pooled Wolf's own proof as already paid; a later challenge award independent; a character not named is not paid, writes no `awarded` event and the Writer hears nothing; a Writer failure rolls back and the retry settles once; a hidden thrown-Dagger kill and a Guard's Spear kill on its own turn both paid, each recorded with its operation, visibility and actor; a neutralized living Wolf paid beside a killed one, and one named neutralized that is dead refused; an older ended encounter settled after a newer one ended, then the newer; a kill outside any encounter and the retired claim shapes refused; a bystander, another story's creature, an unknown id and another story's character refused as not in any unsettled encounter, a repeated subject refused, and a killed Wolf refused as a helper; the character's animal companion refused as a defeated creature, killed or neutralized, and kept as unnamed; a Wolf killed before the fight, one killed after it and one set dead with no record refused, and a dead roster entry refused as a helper; a defeat the earlier solo reward paid refused if named again; at delivery a changed settlement or amount is stale and a second delivery of one settlement fails on the keys; the roster and window read from an edge log, a joiner included, an encounter still under way passed over, newest first. The proof driven directly: a `player_rolls` kill proved through "no knock out", and "knock out" not a kill but a neutralization; a thrown Dagger shown or hidden proved from its audit row with its Turn; a `player_rolls` Dagger from its roll event; a nonfatal hit not a kill; a dead creature with no record, a held template (the Zombie), a lair variant, an unknown or another story's creature, a changed digest and a death outside the window refused by their reasons), `tests/ingestion/mechanical/test_creature_reward_family_on_published_release.py` (each through a tracked encounter and its settlement: kills of a Rat, a Giant Rat, an Ogre and a Tyrannosaurus Rex paying 10, 25, 450 and 3,900; a real kill of one member of each held trait class (Zombie, Lemure, Shield Guardian, Dust Mephit, Invisible Stalker) refused; a Fighter 1 with 100 Experience Points killing a Death Dog, the settlement failing once at the Writer and paying 200 once on retry, reaching exactly 300, refused again on a fresh engine, which reads level 2 as reached, then Fighter 2 gained through the advancement seam), `tests/pipeline/rpg/test_creature_reward_family.py` (the family regenerated from the C16 oracle and the pinned snapshot; every held reason checked against its source; every admitted template's printed value, CR table value and absence of held-trait wording; every stat-block sub-heading a known section; each paying its value on the bound index; a negative control that every lifecycle-held block would fail the admitted check; a missing fact refused), `tests/persistence/test_migration_0058_creature_rewards.py` (the table, one reward per creature and per event, the refused downgrade, terminal disposal), `tests/persistence/test_migration_0059_xp_settlements.py` (the three tables as the ORM states them, once per encounter, per Turn and per creature, one recipient per share and one share per recipient, no negative share, the refused downgrade, terminal disposal), the route and remote-boundary tests above (the advance route), `frontend/src/RpgSheetPanel.test.tsx` (server and player dice; see `review-15d-m1/xp-advancement/EVIDENCE.md` for what ran). That a correction-only Turn never awards Experience Points: `test_a_correction_only_turn_never_awards_experience` (settled, deferred, and an award smuggled into the ruling, which is refused unwritten and uncharged). For who pays: `tests/services/dnd5e_state/test_correction_turn_cost.py` (the turn route's worker flow, `_submit_turn_sync`, with the real orchestrator and adjudication pass on a real database: settled and deferred Turns at a positive and a zero balance are not charged and record the waived cost; a failed correction Turn costs nothing and the hold admits the retry; an ordinary Turn sending the play view's text is charged, and blocked at zero balance before any provider call; a move, an out-of-character Turn, no subscription and an inactive one are not admitted or not delivered; an out-of-character Turn with credits beside a hold is charged; BYOK records no hosted cost; the orchestrator refuses a correction-only Turn with nothing held; the waiver is idempotent, excludes a charge and replays), `tests/api/test_access_path.py` (the waiver rows of the selection matrix).

**Unsupported legal cases (rows stay open).**

* Gaining a level outside the admitted cells above: every level that brings a choice (Fighting Style, subclass, Ability Score Improvement, spells or other known counts, Metamagic, Expertise), every level that changes a sheet field the product cannot yet write, every class not reviewed, and a first level in any new class but Monk (`character_creation.multiclassing/*`, `/choose_class`, `/class_features`: its entry grants and level 1 choices), or with a second Armor Class calculation. Each is refused with its reason before any write. Monk entry is exercised end to end on a Fighter (service and over HTTP on the published C15 release, re-run on C16 on 8 December 2026), with an unmet prerequisite refused unwritten. A gain is exercised end to end for Fighter 2 (also over HTTP on the published release, `test_xp_advancement_on_published_release.py`) and for Rogue 2 on a Fighter (multiclass); every admitted cell, Barbarian 2, Fighter 2 and 5, Rogue 2 and 5, is gained on the bound package by `test_every_admitted_cell_gains_a_valid_sheet` (valid sheet, the class's counters at the new level, a spent use kept, one more Hit Point Die, nothing else moved). The rows stay `open`.
* **What the gained features do in play.** Gaining a level grants no execution: the five admitted cells record nothing but the level, its Hit Point evidence and counters, and every feature they bring is read in play from the class level, exactly as for a character created at that level. Where a feature can change an operation, the operation's existing guard refuses before any die (milestone 1's "precise, tested refusal"), so **a gained level can turn a working operation into a refusal**:
  * Fighter 2, *Tactical Mind* (`CHECK_CONTRIBUTING_FEATURES`): every ability check the Fighter makes is refused. A level 1 Fighter's check works; after gaining level 2 it refuses (`test_a_gained_level_brings_its_features_guards_into_play`).
  * Barbarian 2, *Danger Sense* (`SAVE_CONTRIBUTORS`, Dexterity): the Barbarian's Dexterity saves are refused (same test). *Reckless Attack* is an optional activation the attack path cannot select, so it never applies; the Barbarian's attacks are unchanged by the gain.
  * Fighter 2, *Action Surge*: the counter is written, but no operation spends it, so a second action is not available.
  * Fighter 5, *Extra Attack*: a second attack roll in one Attack action is refused as `missing_authority` (`pipeline/rpg/economy.py`; prose-bound), as for any character. *Tactical Shift* has no operation (it modifies Second Wind, which itself has none). The Proficiency Bonus rises to +3 wherever it is read.
  * Rogue 2, *Cunning Action*: no Bonus Action Dash, Disengage or Hide operation exists.
  * Rogue 5, *Uncanny Dodge* (`ARMOR_CLASS_CONTRIBUTORS`): attacks against the Rogue are refused. *Cunning Strike* has no operation; the Rogue's own attacks were already refused at level 1 by Sneak Attack.
  * Not witnessed by a test here: the Rogue 5 and Fighter 5 bullets and Action Surge are read from the code named, not run against a gained sheet.
  Each is the feature's own open row (milestone 2 martial delivery), not a defect in gaining the level; none mutates state wrongly. Milestone 1 (#231) accepts exactly this: a precise, tested refusal before any incorrect result or mutation, with the refusal kept open for final playability. The level is therefore gained when the awarded level itself produces a valid sheet, and the feature rows stay open; this is not an Owner choice.
* **Creature rewards.** Paid only as "Encounter settlement" describes: per ended encounter, for the creatures the GameMaster names defeated and code proves, under a reviewed template (259 profiles), divided among the GameMaster's helpers. Held (typed refusal in the same fixed text, unwritten): the 77 held templates (see "Creature Experience Points (C16)"), a lair variant, a creature named killed whose death no delivered record sets (a path that writes none) or whose death record lies outside the encounter, a death in a sequence that is checkpointed but not completed, a companion named defeated, a kill outside any tracked encounter, and a second settlement of an encounter or creature. Limits of what is built: a creature left unnamed when its encounter is settled cannot be paid later, since the encounter settles once; "within the encounter" is by Turn timestamp only for records resolved before operations were bound to their encounter (there a record in the Turn that started or ended it counts whatever its order inside that Turn); a left-out kill is enforced only when the party dealt it (a kill by an unnamed non-companion ally can still be omitted, and the character's kill of a non-companion ally must be named or the encounter does not settle); a companion is recognized only by an open association, so an ally with none is the GameMaster's judgment, kept with its rationale for review; a `neutralized` defeat is checked only as alive, its genuineness being the GameMaster's determination for the reviewer; a helper's material contribution is never code-checked. That a challenge award does not pay a creature's defeat stays prompt-bound.
* A sheet whose level was raised to the gain minimum and whose Constitution later increased (`MISSING_STATE` on the level): no evidence field records when an increase was gained, so the repair refuses it.
* A sheet with an illegal maximum on a binding that states no Hit Point rule (C12 and earlier): not judged, no repair offered.
* Repair of anything but the Hit Point maximum, its evidence and the proficiency and training grants the sheet's sources fix (see "Sheet legality: proficiencies and training"): Speed, Armor Class, resistances, Hit Point Dice, a choice not made, an invented grant (AC2 fields not started, below).
* Correction of recorded evidence (C13 decision D3), and adoption from the product.
* Not exercised: a level gained on a published release (the HTTP test seeds the recorded records into a test store, not a release), the repair route end to end on a published release over HTTP (the seam is driven on a real database; the HTTP tests cover the contract and the empty case), and a browser test.

* AC2 fields not started: Speed, Armor Class, resistances and other derived
  fields; the number of Hit Point Dice and multiclass pooling; omitted or
  invented grants other than a Hit Point increase and the proficiency and
  training grants below; subclass gain-level and activation.

## Sheet legality: proficiencies and training (AC2, local batch on `crd-15d/proficiency-legality`)

Built in local commits on top of #245's head (`638d2266`); in no PR, not run in CI, unpublished. `pipeline/rpg/proficiency_legality.py` reconciles the five grant fields (saving throws, skills, weapons, armor training, tools) against the typed C16 facts on the bound package, and the three owning paths use it.

*What a sheet must record.* The initial class's level-1 Core Traits (`core_traits`, context `level_1_character`); each later class's "As a Multiclass Character" traits (`<class>.as_a_multiclass_character`), never its starting set; the background's and species' origin grants; feats' grants, once per selection; and class features gained (Primal Knowledge, Disciplined Survivor, Slippery Mind by their gain level, College of Lore Bonus Proficiencies by its eligibility). A qualified weapon grant ("Martial weapons that have the Light property") is recorded per weapon, expanded from `WeaponCategoryFact`/`WeaponPropertyFact` (Monk: hand crossbow, scimitar, shortsword; Rogue: those and rapier, whip). Fixed grants that overlap between sources (Fighter then Paladin Martial weapons; a Criminal Rogue's Thieves' Tools) are each recorded with their own source. A historic binding whose initial class types no level-1 grant at all, and whose record no applied override touched, is not judged (C16 types the save, armor, weapon and skill-choice families for all twelve classes). A binding that types some families but lacks one, or overrides one away, is judged: each field the absent family decides (the initial class's four; a later class's multiclass grant and skill choice) is refused by name, `missing_authority`, "states no typed … under this binding, so … cannot be judged against it", and the other families are judged and repaired as usual. C16 states no override of any grant.

*Play.* Saves, checks, attacks and Armor Class read proficiency and training through `proficiency_legality`'s readers (`save_proficiency`, `skill_proficiency`, `tool_proficiency`, `weapon_proficiency`, `armor_training`), which wrap the `grants` readers. A "not proficient" answer is refused before any die when a held source states that value as a fixed grant the sheet does not record (`missing_state`, naming the source and directing the repair) or when the field is unjudgeable on the binding (`missing_authority`; not for skills, which only choices decide, so a skill-choice gap is named by review and not guarded in play). A value recorded by any valid source is answered once by the reader and never reaches the guard, so overlapping sources keep one bonus per roll; on a historic binding (an override marker alone does not change that) the readers add nothing. Every save is prepared before any die, including Topple's and a creature rider's. Proved with `tests/pipeline/rpg/test_proficiency_play_guards.py`: a Fighter missing its Strength save is refused for Strength saves only, while its Athletics climb check rolls and its Constitution and Dexterity saves resolve; after `repaired` the Strength save carries the bonus once. A Soldier missing Athletics is refused for the climb check before the die is called. Through the operations, with no die called: a longsword attack by a Fighter without Martial weapons, a Wolf's bite against a Fighter holding a Shield without Shield training (Armor Class), and the Sphinx's Mind-Rending Roar against a Wizard without its Wisdom save. The trained versions resolve. Nothing is written on a refusal because no roll record exists to apply. An unmade choice has no known value, so it is reported by review but not guarded in play. The play fixtures that built the bare `complete_character` Wizard (no Wisdom save) now take its fixed grants through `repaired`.

*Checked against the SRD, not the facts alone.* `tests/pipeline/rpg/test_proficiency_legality.py` transcribes each class's Core Traits and multiclass lines (`classes.md`) and the origin grants (`character-origins.md`) by hand and checks a legal cohort for all twelve classes at levels 1, 3 and 15 against them; the transcription and the C16 facts agree everywhere.

*Paths.*
* **Setup.** `validate_candidate` names, before Accept writes: a fixed grant omitted (`missing_state`), a grant no held source gives or a starting grant on a later class (`inconsistent`), a choice not fully made (`missing_state`, "offers N skill choice(s); M recorded, choose K more"), too many picks or one pick twice (`inconsistent`). Proved on a real database by `test_sheet_proficiencies.py` (the problems `validate_candidate` returns). Accept re-runs `validate_candidate` and raises before `create_character` when it returns any problem (`rpg_setup.accept_character`); that refusal is exercised end to end only by the extended CRD Issue 21 setup flow test (an omitted Wisdom save refused at proposal and at Accept, 422), which could not be run here (`httpx2` is not installed in the available interpreter).
* **Repair.** The sheet review lists `grant_problems`; repair restores a lost source when exactly one missing fixed grant has the same value, and adds the remaining omitted fixed grants. It is previewed first (`proposal.grants`), confirmed through the same owner route and revision check as the Hit Point repair, and changes nothing else. It never makes a choice and never removes a grant on its own: both are left and named, and only the player's own named picks and removals change them (below, "The player's picks and removals"). A held Hit Point correction gets no grant repair until it is settled (proved: the held proposal lists no grants, confirming writes nothing, the omission stays named). Proved through the API seam on a real database: preview writes nothing, confirmation writes revision 2 with only the two grant fields changed, the remaining choice and invented save are still named, and no proposal repeats. A grant recorded twice from two sources (a Criminal Rogue's Thieves' Tools; a Fighter/Paladin's Martial weapons, armor and Shields) passes the judge; a Criminal Rogue stored with the background's record only is repaired to both through the owner path, reloads at revision 2, and setup validation reports nothing on the grant fields for it (real database); and it is answered once by the play readers (`grants.tool_proficiency`, `skill_proficiency`, `armor_training`, `weapon_proficiency` return a boolean or multiplier; none counts records).
* **Revision and advancement.** `revise_character` refuses a revision that adds a grant failure the stored sheet did not have; failures the sheet already carried do not block it. A Fighter stored with lost provenance, omitted training, an unmade choice and an invented save still gains level 2 with the same failures and no new ones (no regression of a valid old binding). The `advanced` event records each grant field a gain changed (proved for an entry, below; a gain in a class already held changes none).
* **First level in a new class.** `_entry_grants` no longer refuses every entry: the entry record's fixed grants are written by `gained_state` and the event records them. An entry whose multiclass traits include a choice (Bard: a skill and a musical instrument; Ranger, Rogue: a skill) is refused by name, since the level request takes no selection. **Not product-reachable:** every first level but Monk is still refused for its level-1 features or choices (`REVIEWED_LEVELS`, Weapon Mastery and the like), and Monk's entry grants nothing, so the grant write is proved only with the refusal patched out: Wizard 1 → Fighter, through `gained_state` and through `rpg_sheet.advance` on a real database (the Fighter's multiclass traits written and nothing else, the `advanced` event's before/after carrying the armor and weapon fields, the sheet reloaded at revision 2 with no grant failure).
* **Frontend.** `RpgSheetPanel` lists the grant problems and the grants a repair puts right; `schema.ts` was edited by hand to the two new DTO fields (not regenerated; the worktree has no `node_modules`, so neither the panel test added nor the generator ran).
* **The player's picks and removals (local, `crd-15d/proficiency-repair`).** The grant repair no longer waits on Hit Point provenance: with no evidence recorded or offered, a repair leaves the Hit Points as stored and changes grants only (proved on a level 2 Fighter with no evidence: revision 2, only `armor_training` and `skill_proficiencies` changed, the evidence still asked). The view lists each choice not fully made with its legal picks (`grant_choices`; every candidate skill, and tool per typed kind, judged by the same `grants` check as a recorded pick, less what that choice already took) and each recorded grant no held source entitles (`grant_findings`), with the evidence that would establish it: "a source this character holds that grants it, or a recorded GameMaster ruling authorizing it; this sheet records neither". No override is inferred: C16 states none and the sheet records none. The player may name such a grant for removal (each pick of an over-taken choice is listed, so which to drop is theirs); a grant the binding cannot judge (`missing_authority`, e.g. tool Expertise) is listed with "typed authority … in the story's Rules Package" as its evidence and is not removable. A repair request names picks and removals only by the keys the view offered; any other key, a valid grant named for removal, or a key named twice is refused unwritten (422), and a stale revision is 409. A choice is made whole: a partial pick would leave a different unmade-choice failure, which the revision gate refuses as new, at preview as on confirmation. A pick recorded twice under one choice leaves its second slot offered, so one request removes the repeat and picks another (proved, preview and confirm). While the repair on offer is a held one, no pick or removal is offered. Previewed first; the proposal names every grant added, chosen, re-sourced or removed with its value and source, and the confirmation is logged with that proposal. A held correction takes no pick or removal (refused, nothing written), and nothing is offered while one waits. Removal keeps no before-image beyond that log line: it rides the open "No event log for a sheet revision" item, option (a). Proved through the API seam on a real database (`test_sheet_proficiencies.py`). `schema.ts` edited by hand again; the generator, `tsc` and the panel test added for the overlap warning were not run (no `node_modules`; `npm` denied in that session).

*Sibling defect fixed.* `grants._skill_grant_count` required a choice's record to be in a class progression before checking its subclass eligibility, so College of Lore's Bonus Proficiencies (a subclass record) were refused for every Lore Bard 3+, in setup and in play. Defect family: a held-source check that ignores subclass eligibility. Inspected: the skill, tool, save, weapon, armor and feat checks in `grants.py`; the skill choice path was the only one that reaches a subclass record (patched, with a regression test); the save, weapon, armor and tool paths are already safe because no fact they read can come from a subclass record: a scan of every proficiency, training and Expertise fact on the bound C16 package finds `eligibility` only on `classes.bard.college_of_lore.bonus_proficiencies` (a skill choice), and every other such fact sits on a class's `core_traits` or multiclass record, a progression-gained class feature (`gain_levels`), an origin, or a feat.

*A choice repeating another source's grant (Owner Decision A, built).* A Sage Fighter may choose History. The choice is spent (it counts toward the list's number and no further pick is owed), both grants stay recorded with their own sources, and the bonus applies once: the play readers answer a boolean or a multiplier, never a count (`grants.skill_proficiency`, `tool_proficiency`). It is not a failure anywhere. The player sees it before confirming: setup's candidate carries `notes` (`RpgCharacterCandidate`, `RpgCharacterCandidateDTO`), one line per overlapping choice in SRD skill names ("Sage already gives History. Choosing History for Fighter spends that choice and adds no second Proficiency Bonus. Keep it, or choose another option for Fighter."), shown by `RpgSetupPanel` above an Accept that stays enabled; the GM's setup block lists them as `candidate_note:` so a request to choose again reaches the GM, and a new proposal recomputes them. Only the choice is offered for change; a fixed grant never is, and fixed/fixed overlaps produce no note. The surface is the setup candidate review: no pick-list UI exists, so choosing again means a new GM proposal or pasted sheet. A tool's name in a note is its record key titled ("Calligraphers Supplies"), since the package types no printed tool name. The setup Writer's `[RPG Setup]` block gains `candidate_note:` lines; no prompt contract document was changed for it. Unchanged and still refused: a pick-list naming one value twice, an option the list does not offer, more picks than its count, and a choice not made. Where the choice is available: setup (GM-led or pasted sheet, then Accept). Advancement takes no selection (an entry needing a choice is still refused by name), and repair never makes a choice, so for them the proof is that a stored overlap is not named as a grant problem, gets no repair, and is kept through a level gain. Proved: `test_proficiency_legality.py` (skill and tool overlaps legal and read once, the note text, choosing again clears it, genuine illegal choices still refused; the tool overlap is proved at the judge and play reader only, not through setup) and `test_sheet_proficiencies.py` on a real database (the setup candidate's note through `apply_envelope` and the view seam, the GM block line, choosing again, Accept storing both History grants, and a stored overlap reviewed, unrepaired and advanced). The panel test (`RpgSetupPanel.test.tsx`) was added but not run (no `node_modules` in the worktree); the HTTP setup flow (`tests/api`) was not run (`httpx2` is not installed).

*Rolls certify the sources they use (adapter `15b-d20-11`).* Which record grants a proficiency (a background, a class's Core Traits or multiclass traits, a subclass feature) and which feature's Weapon Mastery choice covers a weapon are subject-specific authority outside every operation's fingerprint, as the Divine/Primal Order was. A check (and each contest side) using a skill or tool proficiency, a save using a saving-throw proficiency, and a weapon attack using a weapon proficiency certify the deciding grant's source record per subject (`certify_template`; `source:<record>` in a check's or save's `authorities`, an attack's `templates`). Checks and saves certify every recorded grant of the skill, tool or ability (so under Decision A an override of either of two overlapping sources refuses); attacks and armor certify the first covering grant, the one the reader admits. A Strength or Dexterity attack, save or ability check (Initiative included; #231 M2 R-ARMOR) made in worn armor certifies the worn row and the training that spares it the untrained-armor Disadvantage, or, untrained, `equipment.armor` for that Disadvantage; a row's typed Stealth Disadvantage reaches only Dexterity (Stealth) checks, a Shield changes no check, and no other check reads armor, and a character target's Shield bonus certifies its Shield training (`target_source:<record>` in a weapon or creature attack's `templates`). An attack that uses a mastery property, Cleave or Nick's extra attack also certifies the Weapon Mastery feature (`feature:<record>`). Any override of such a record refuses as an incompatible certification before any die; rolls that use no such grant are unaffected. A PROSE REPLACE of a single-component Weapon Mastery feature is caught first by the choice's schema (invalid selection); the certification itself is shown for that feature only on a constructed index marking the record overridden. Runtime behaviour changed with no governing set or fingerprint moved, so only the adapter moves (`15b-d20-10` → `15b-d20-11`, manifest `15b-manifest-10` unchanged; precedent `1d0f5569`), and the inventory header and the Thaumaturge/Magician proofs are re-bound. Proved by `tests/pipeline/rpg/test_roll_source_certification.py` (a Sage History check, a Thieves' Tools check, a contest side, a Rogue's Dexterity save against a creature effect, a Fighter's Sap mace attack and Nick extra attack, a Wizard/Fighter's Longsword, Leather armor and Shield by the Fighter's multiclass traits; real PROSE REPLACE overrides of the background, class Core Traits and multiclass record) and one delivered Turn, for the check only (`tests/pipeline/orchestrator/test_roll_source_turn.py`). Death saves read no proficiency or training; Initiative reads armor training only when armor is worn. A Lore Bard's Bonus Proficiencies are admitted but no check rests on them yet: a Lore Bard 3's checks still refuse on unexecuted contributors (Jack of All Trades, Peerless Skill). Combined with Barbarian 1 entry, `grants.weapon_mastery` executes Barbarian's Melee restriction, and an entered Barbarian's Flail (Sap) attack through the adjudication turn service certifies `feature:classes.barbarian.weapon_mastery` and the multiclass traits' `source:` digest; an override of either refuses before any die, and a Fighter's and Barbarian's overlapping Flail choices stay separate, apply Sap once and certify both features (`test_roll_source_certification.py`). No orchestrator rig delivers an ordinary character weapon attack yet, so the delivered-Turn proof remains the check's.

*Held, not decided in code.*
* Grants from chosen options (Divine Order Protector, Primal Order Warden, `WeaponAndArmorGrantFact`): not judged, since the sheet does not record the option chosen.
* Tool Expertise: `missing_authority`; skill Expertise counts are judged by the existing `grants` rule.
* Feat-granted picks (Skilled) are judged per acquisition: each selection of a repeatable feat chooses its own picks, distinct within that selection (`feats.md:55-57`). A pick's selection is the `FeatSelection` whose `choice_ids` cite its choice; picks citing none are judged only on whether some division among the selections is possible, and no selection is assigned to them by report or repair. A feat taken at a level gain is not reachable.

*Repair uses the setup judge (built).* The player's repair offers and accepts picks by the same rules as setup (`open_choices`, `edited`), which supersedes "repair never makes a choice" above for the player's own picks. Primal Knowledge is offered the Barbarian list less every skill held from a source not known to be gained after it (Owner Decision B, below). A second Skilled selection may repeat the first's skill (warned as an overlap), and a player's pick cites no selection. Equal unlabelled Skilled picks that divide are of different selections whichever they are, so they now get the overlap note too (904c24b9 gave none). A refused pick does not fill its choice, so the player removes it and picks a replacement in one request: removal alone would leave the choice unmade, which the revision gate refuses. Previews now run that gate too. For a repeat, the repeat itself is refused; for an impossible unlabelled division, a pick whose removal lets the rest divide is refused. Grants are named with the choice they cite, so two selections' equal picks are told apart. Identical grants share one key, so a sheet needing two identical removals cannot be put right in one request. Feasibility for unlabelled picks is a capacity (max-flow) check, so an impossible legacy division is refused at once.

## Character Advancement table (C14)

The [C14 recording](../../review-15d-m1/recording-c14/README.md) applies the Owner's December 7 acceptance of the native preview at `ee894b31`. The C14 package (schema 26, superseded by C15) adds the SRD Character Advancement table as 20 typed rows on `character_creation.level_advancement` › `character_advancement`: the Experience Point total that reaches each level 1 to 20 and its Proficiency Bonus. C14 carries C13's Hit Point facts unchanged.

At recording no delivered code read the rows; the advancement flow above now does (`advancement.thresholds`). Recertification found no governing set moved and no behaviour changed: every operation certifies on C14, the Proficiency Bonus reader returns the same twenty values (equal to the rows'), and all 27 Hit Point cases answer as on C13 ([behaviour matrix](../../review-15d-m1/recording-c14/recert/behaviour-matrix.json)). A challenge award stays the Game Master's act (`glossary.experience_points`, prose, `gamemaster_latitude`); a creature's XP is source-fixed but prose-bound in C14 (`no_identified_structured_use`), so a creature reward was refused on C14 (C16 now types the value; see "The award"). Nothing typed grants XP or a level.

## Multiclass entry prerequisites (C15)

The [C15 recording](../../review-15d-m1/recording-c15/README.md) applies Codex's December 8 approval of the native preview at `7fa8d956`, given under the Owner's standing delegation to approve recordings of verified SRD data (the Owner did not approve C15 personally). The C15 package (schema 27, superseded by C16) types each class's Primary Ability on its `core_traits` (`class_primary_ability`, keeping the printed "or"/"and" as `any_of`/`all_of`) and the Multiclassing prerequisite (`multiclass_prerequisite`: at least 13 in the primary ability of the new class and of the current classes). C15 carries C14's facts unchanged.

No delivered code reads the new facts yet. Recertification found no governing set moved and no behaviour changed: every operation certifies on C15, and all 27 Hit Point cases and every other fact on the touched records answer as on C14 ([behaviour matrix](../../review-15d-m1/recording-c15/recert/behaviour-matrix.json)). How a printed "or" row meets the rule is a source reading the candidate leaves open, not product policy. The advancement path now reads these facts for a first level in a new class (above, "Gaining a level"), taking an `any_of` row as met by any one ability under this slice's instruction (a source reading, not a recorded decision: see "Surfaced for the Owner"); the adjudication operations still read none, so certification is unaffected.

## Creature Experience Points (C16)

The [C16 recording](../../review-15d-m1/recording-c16/README.md) applies Codex's December 8 approval of the native preview at `d51179ea`, given under the Owner's standing delegation to approve recordings of verified SRD data (the Owner did not approve C16 personally). The recorded package (selected; schema 28) types the XP each creature's stat block prints, `creature_experience_points {experience_points, in_lair}`, one fact on each of the 336 creature profiles; 27 also print an in-lair value, and both printed values are kept. The Archmage's stat block prints 8,000 and that is the fact; the CR 12 table's 8,400 is recorded as a source discrepancy, not typed. C16 carries C15's facts unchanged.

At recording no delivered code read the new facts; the creature reward (see "The award" and "Encounter settlement") now reads them, only through a reviewed template. Recertification found no governing set or fingerprint moved; every creature template digest moved (one new fact on each profile) and no other record's did, and every other fact on the 336 creature records is identical to C15's ([governing components](../../review-15d-m1/recording-c16/recert/governing-components.json), [behaviour matrix](../../review-15d-m1/recording-c16/recert/behaviour-matrix.json)). An encounter's XP is pooled and divided (#231 policy B, "Encounter settlement"); nothing decides when a creature is "in lair" (SRD 5.2.1 defines no lair), so a creature that prints a lair value is held.

*The reviewed family (`crd-15d/solo-creature-xp` at `4dc13601`, integrated here).* `creature_rewards.REVIEWED_TEMPLATES` admits 259 profiles: those screened for traits that change their death, their Hit Points or attacks against them, and found to have none the engine does not execute, with an unambiguous printed value. Optional reactions (Parry, Redirect Attack, Deflect Missile and the like) are not held: the creature may decline them, so a kill without them is a legal outcome. `tests/pipeline/rpg/test_creature_reward_family.py` regenerates it from the C16 oracle and the pinned snapshot (the files and digests `initiative_roster` pins). Each of the 336 profiles is admitted or held for a reason the test checks against the snapshot or its fact. Each admitted block prints the C16 value, which equals the CR table's value and is at least 1, and carries no lifecycle wording. Each admitted template certifies and pays its printed value on the bound index. The same gate applies to a `neutralized` defeat, though most lifecycle holds concern death. The 77 held, by class:

* lair value printed: 27;
* 0 XP printed: 8 (the six spell or magic-item creatures, the Seahorse, the Shrieker);
* Archmage: 8,000 printed, 8,400 in the CR 12 table: 1;
* death replaced or conditioned (Undead Fortitude ×2, the Troll's and the Troll Limb's Regeneration, the Hydra's Multiple Heads): 5;
* revives (every *Restoration* trait, the Balor's Death Throes): 22;
* Hit Points the engine never applies, so a recorded death can be premature (Regeneration at 1+ Hit Points on the Shield Guardian and the Oni, the four Absorptions, Split on the Black Pudding and the Ochre Jelly): 8;
* a death that triggers an effect the kill does not execute (Death Burst on four mephits and the Magmin): 5. This class is held by engineering choice: the death itself is final.
* an always-on defense the attack path does not read (the Invisible Stalker's "has the Invisible condition"; `conditions.effective` reads recorded conditions only): 1. *(As screened on C16. The attack path now reads it, but the hold stands until the held templates are reviewed; see "Invisible Stalker now" in the M2 section.)*

The source review is `review-15d-m1/creature-xp-family/FAMILY.md`. The damage path itself has no lifecycle gate: it kills each held lifecycle creature by the generic monster death (the open Zombie and Troll priority findings; Death Burst is not executed either). Those are the damage family's open rows; the reward does not pay on them. All held templates stay open.

## Barbarian 3 and the Primal Knowledge exchange (local, `crd-15d/proficiency-legality`)

These commits are local. They are not in a PR, have not run in CI, and are not published. The exchange began as a Human's Skilled feat only (`ec2ff914`, integrated at `8842d01f`); the commit after `8842d01f` widens it to any eligible earlier choice under option A, and a later commit to linked exchanges (chains; see "Linked exchanges" below).

**Authority.** The Owner's rulings on #231 were relayed by the 9 December 2026 assignments; they are not the Owner's own messages, and they were not recorded on #231 at the last check. They extend Owner Decision B: Primal Knowledge must give a Barbarian-list skill the character was not proficient in when it gained the feature. The first ruling allowed moving a Human's Skilled pick. The Owner then picked **option A**: the exchange runs through *any* eligible earlier skill choice, and fixed grants remain.

The ruling covers a character who already holds all six skills on the list (Animal Handling, Athletics, Intimidation, Nature, Perception, Survival). The player then makes a choice:

1. Move one list skill that an eligible earlier skill choice gives to Primal Knowledge.
2. Choose a new, untrained skill for that same choice, from that source's own legal options under the bound package.

Every other grant and its provenance is kept, and nothing is substituted without the player seeing it.

**Which sources may move.** Any player choice the bound package types is a candidate, as `report` keys its picks. That covers:
* a class's level-1 skill choice (Ranger's three, `classes.ranger/core_traits`);
* a later class's multiclass skill choice (`<class>.as_a_multiclass_character`, kind `multiclass`);
* a species trait's choice (Elf *Keen Senses*: Insight, Perception or Survival; Human *Skillful*: any skill);
* a feat's choice (Skilled, under the selection its pick cites).

A fixed grant never moves: a background's two skills, or any `SkillProficiencyGrantFact`. This supersedes the earlier "Skillful never moves" reading. Skillful is a choice, so its pick moves like any other.

**What is offered.** `proficiency_legality.primal_exchanges` offers exchanges only when Primal Knowledge, judged as for any new pick, has no option left. Each exchange is one standing skill pick of another choice that meets two conditions:
* **Earlier, by the record.** The sheet must record it as made before Primal Knowledge (`_when` before `_primal_level`), under a selection it names (`_acquisition`). An undated pick, or a repeated feat's pick citing no selection, is not offered: which choice changes, and when, must be known. A pick made after Primal Knowledge never bars it, so it is never needed and never offered (`test_a_later_pick_is_not_moved_and_not_invalidated`, `test_a_pick_the_sheet_does_not_date_never_moves`).
* **Alone gives the skill.** The pick is moved to Primal Knowledge, and under Decision B that Primal Knowledge pick must then be neither invented nor undated. So a skill another earlier source also gives is not freed, and neither copy of a duplicate holding moves to Primal Knowledge. Examples: a Soldier's Athletics also held through Skilled, or Perception from both Skillful and Skilled (`test_a_skill_another_source_also_gives_is_not_freed_by_moving`, `test_duplicate_holdings_never_move_to_primal_knowledge`).

The replacement options are that same choice's own open options after the move, so the bound authority restricts them. Keen Senses offers only Insight, Perception or Survival; Ranger offers its eight; Skilled and Skillful offer any skill. Each must be a skill (not a tool) the character does not hold after the move. With the move made, the sheet must judge no grant wrong that it did not already: nothing recorded, earlier or later, is invalidated in retrospect.

So the Barbarian's own level-1 picks have no new skill of their own once the list is exhausted: their list then has no untrained skill to take. Under the linked-exchange ruling they move only in a chain.

**Linked exchanges (Owner ruling, relayed by the 10 December 2026 assignment).** The freed choice may instead take a skill another eligible earlier choice gives, whose choice then does the same: any finite legal chain, ending in one new skill. The Owner's example: Ranger's Nature moves to Primal Knowledge, Skilled's Stealth moves into the Ranger's choice, and Skilled takes Arcana, which is new (`test_the_owners_linked_example_moves_a_ranger_pick_through_a_chain`, on a Human Soldier Ranger 1 / Barbarian 2 holding every Barbarian and every Ranger skill, so the Ranger pick moves *only* through a chain).

* *The offer is a graph, not a list of chains.* `primal_exchanges` returns one `Exchange` per eligible pick (each dated before Primal Knowledge under a named selection; identical picks once). Each carries `first` (it alone gives a Barbarian skill, so it may move to Primal Knowledge), `replacements` (the new skills its choice may take) and `then` (the picks that may move into its choice: another choice's, legal for it, not the skill that left it). Each pick is judged once, with one `report` and one `open_choices`. A pick's choice changes once in a chain, so what it may take depends on that choice alone, and the character's skills are the same along any chain. Enumerating chains instead grows with their number: 420 chain-and-new-skill combinations on the plain Human Barbarian, against 6 picks.
* *The request names one chain:* `relinquish` (the pick moved to Primal Knowledge), `chain` (each pick moved into the choice the one before it left, in order) and `replacement`. `exchange_refusal` walks it: a `first` pick, then picks each in the one before's `then`, no choice changed twice (no cycles, no duplicated move), then a new skill of the last one's. `exchanged` builds the whole result in one pass (`_chained`: each moved grant replaced in place by the next one's skill under its own source and `choice_id`, its choice record reselected), refuses it if any grant is judged wrong that was not before, and names every move.
* *Ordinary duplicate rules (engineering reading; confirm).* Decision B binds only the move to Primal Knowledge (the pick must alone give its skill) and the final new skill (untrained). An interior move is judged by the ordinary judge: it may make a Decision A overlap (a skill another source also gives, kept and counted once; `test_a_chain_may_move_a_duplicate_as_an_ordinary_overlap`) but never repeats a value within one acquisition. Chains are offered even where a single move would do.
* *Chronology.* Every choice in a chain must be dated before Primal Knowledge: the exchange is made when it is gained, so a later choice never changes.
* *Absent evidence is not unavailability.* When no chain is open, `primal_unplaced` asks whether one would be through picks the sheet does not place (undated, a repeated feat's pick citing no selection, or Primal Knowledge's own level unknown). If so, the level is refused with `proficiency_legality.unplaced_refusal`, naming those picks and the evidence to record, and nothing else is offered. Otherwise no chain exists on this sheet, whatever it records, and ruling C applies (below).
* *Every offered chain is legal.* `test_every_offered_chain_is_legal_and_keeps_every_skill` walks every chain the graph admits on four builds (each choice changed once). Each chain ending in a new skill passes `picks_refusal`, judges clean, names every move, and keeps every skill held before, plus exactly the new one. Every `first` pick starts a completing chain. shortcut: the graph's pruning ignores the once-per-choice rule, so a pick may be offered onward whose own onward picks are all of choices the chain already changed (for example Skillful → Skilled → the Barbarian's choice on the Human Barbarian). The panel hides such a step (`completes`), and the server refuses it.

**The exchange itself.** `exchanged` applies it, and both level-up and legacy repair use it:
* The moved grant is replaced in place by the new pick, under the same source and the same `choice_id`.
* A cited `ChoiceRecord`'s selection is updated. A pick binds to a choice record only through its `choice_id` (`grants._require_selected`).
* A `classes.barbarian.primal_knowledge` grant of the moved skill is added.
* Every other grant, feat selection and choice is unchanged, checked against the exact grant order in `test_the_exchange_frees_the_moved_skill_and_keeps_the_rest` and `test_the_keen_senses_exchange_keeps_every_other_grant`.

The proposal names both lines, each with the exact source and choice ("… from classes.ranger/core_traits moved to …/primal_knowledge", "… from classes.ranger/core_traits chosen in its place"). The offer labels each move by its source and each replacement by the choice it fills ("insight proficiency for character_origins.elf/keen_senses"). The panel's replacement step reads "Then choose a new skill in place of <the move's label>".

**Gaining Barbarian 3.** `REVIEWED_LEVELS` admits `("classes.barbarian", 3)` with Barbarian Subclass, Primal Knowledge, Rage and Weapon Mastery.

This supersedes the earlier statements in "Player sheet repair and gaining a level" and its open rows: the five admitted cells, every subclass level being refused, and "subclass gain-level" being unstarted. For Barbarian 3 only, there are now six cells, and a subclass is recorded when the level is gained. Those lines are left as written to avoid conflicts with the integration branch's edits to this document.

The subclass is an explicit player pick from `advancement.REVIEWED_SUBCLASSES`. Its only entry is Path of the Berserker with Frenzy, and Frenzy applies only while raging, so it never applies here. A subclass is offered only when its bound features at that level equal the reviewed set and no override touches them; otherwise the level is refused by name.

The offer carries the subclass options and either the Primal Knowledge options (the ordinary path) or the exchanges. The view's `offers[*]`, the advance request (`subclass`, `primal_knowledge`, `exchange`) and the player's panel all take them, with every pick named by the key the offer gave.

**Refusals and records.** Picks are judged before any die and before a player's roll request is stored (`picks_refusal`, then the revision gate's grant half on the gained state). Anything else is refused by name with no write (422):
* a missing, extra or unknown pick;
* an exchange on the ordinary path;
* a trained skill chosen for Primal Knowledge;
* a move that is not offered (a fixed grant, a duplicate holding, a choice with nothing new to take), or a replacement not offered for that exact source (the refusal names it);
* a chain step not offered: a pick of the same choice, a fixed grant, or a choice the chain already changed (the refusal names the choice that still needs a skill).

A stale revision is refused with no write (409). An open `player_rolls` request keeps its picks and their reviewed lines, and refuses different ones.

The `advanced` event records:
* the picks and the recorded lines;
* the before-images of `skill_proficiencies`, `choices` and `classes` (invariant 11).

**The separate Rage benefit.** The Rage counter rises from 2 to 3 with the spent use kept. The Primal Knowledge Rage clause (Strength checks while raging) is read from the class level. A Barbarian's checks are still refused before any die by `CHECK_CONTRIBUTING_FEATURES`, which names Rage and then Primal Knowledge. Rage activation is not built, so that row stays open.

**Proved on a real database** in `tests/services/dnd5e_state/test_primal_knowledge_exchange.py`:
* the ordinary path through the sheet seam;
* the exchange through the API seam (`read_sheet_view`, `run_sheet_advance`): previewed, then confirmed, then reloaded at the new revision with the moved skill, the new skill, the subclass and the Rage counter; the same request again is stale;
* invalid selections writing nothing across both dice modes, both methods and confirm;
* the `player_rolls` request keeping its picks;
* **legacy repair (AC2):** a stored Barbarian 3 whose Primal Knowledge repeated a level 1 pick. Labelled and unlabelled Skilled picks are both covered: one request removes the repeat and makes the exchange, previewed then confirmed. An exchange without the removal is refused, as is a move of a fixed grant or of a Barbarian pick with nothing new to take;
* **the ordinary Elf Soldier Ranger 1 / Barbarian 2** (both Barbarian levels gained by `advancement.gained_state`; the sheet validates and judges clean). Its gain moves Ranger's Nature, Stealth taking its place, through the API seam: offered with the source named, previewed, confirmed, reloaded, Rage at 3 with the spent use kept, the event naming the picks, a retry stale (409), and the check guard naming Primal Knowledge. Its legacy repair (Primal Knowledge stored as the Soldier's Athletics) removes the repeat and moves Keen Senses' Perception, Insight taking its place, then a retry is stale.

The Owner's linked example (Nature from the Ranger, Stealth from Skilled, Arcana new) runs through the same seams on a real database: offered with `choice`, `first` and `then`, previewed with every move named and nothing written, confirmed in one request, reloaded, the event's `picks` carrying the `chain`, a retry stale. It is also stored with a `player_rolls` request (the chain shown again on the view; the same picks without it refused while the request is open; the result gains the level with it), and made by a legacy repair together with the removal of a repeated Primal Knowledge pick.

On the bound package, without a database: the Ranger and Keen Senses offers (`test_an_elf_soldier_ranger_moves_a_class_or_keen_senses_pick`), Barbarian first with Ranger entered later (the multiclass pick moves, `test_a_class_entered_later_moves_its_multiclass_pick`), duplicate holdings, and chronology (a later pick neither moved nor invalidated; an undated pick never moved).

`test_every_admitted_cell_gains_a_valid_sheet` now gains Barbarian 3 with the first offered picks.

**Frontend.** `RpgSheetPanel` shows the subclass, Primal Knowledge and exchange pickers and the recorded lines before confirming, and shows the exchange in the grant repair form. The exchange picker is built one step at a time. It lists the `first` picks. For each pick chosen, it offers the new skills for the choice that pick leaves, or the picks that may move into that choice (only those of choices not yet changed that can still end in a new skill). It sends the whole chain once, for preview and then for confirmation. With no chain (ruling C), the level and repair forms list the offered domains as radio choices, labelled with their skill, beside "Forgo this choice"; there is no text field, and only an offered pair or forgoing is sent. `schema.ts` is regenerated from the resolved DTOs (`scripts/dump_openapi_schema.py`, then `openapi-typescript`); as elsewhere in the schema, a field defaulting to `false` is required in the generated types, so the panel sends `forgo: false` beside a domain and the fixtures carry `forgo` and `primal_knowledge_fallback`.

**Open and interpreted.**
* *A list exhausted with no chain: ruling C (Owner rulings relayed 10 December 2026; not the Owner's own message, and not on #231 at the last check).* Exchanges stay skill-only. When every list skill is held and no chain ends in a new skill, the order is fixed in the level offer, the repair review and `proficiency_legality.specialized` alike: a new skill, then a chain, then missing evidence, then the fallback.
  * **Missing evidence.** `primal_unplaced` finds picks the sheet does not place through which a chain would be open. The level is refused with `proficiency_legality.unplaced_refusal`, naming them; the repair view shows the same sentence (`grant_fallback_blocked`); no domain is offered or taken until the evidence is recorded.
  * **No path.** The player is offered narrower domains of the skills the character is already proficient in (`primal_fallback`), and accepts one or explicitly forgoes the choice. The domains come from an authored, setting-neutral list (`proficiency_legality._DOMAINS`, three or four per skill, such as Survival's *Tracking* or *Weather signs*). The player never has to invent one, and a whole skill is never its own specialty. No story text, Story Bible entry or provider call is read to build the list, so it gives no hint the player has not earned. Either answer completes Barbarian 3 with the same Rage counter (2→3, spent use kept) and the same check guard; the Rage clause is read from the class level.
  * **Validated as offered.** `specialized` refuses any pair the offer did not contain (free text, a whole skill, a skill not held), an answer beside an exchange, and a domain together with forgoing; `picks_refusal` gives the player-facing sentence first. Nothing is written on refusal.
  * **Effect (Owner ruling).** The narrower the subject, the deeper the knowledge the GameMaster grants of it in play; checks use the usual skill modifier, existing Expertise included. No bonus, Advantage or Expertise is added, and the SRD's Expertise (`rules-glossary.md:790`) is not equated with it. The recorded line says so to the player ("… chosen as a survival specialty …: the GameMaster grants deeper knowledge of it in play, and checks use the usual survival modifier"). The play reader is the GameMaster branch's (see "Primal Knowledge specialty in play").

  The answer reuses the existing optional `skill_specializations` field (`SkillSpecialization`: source, skill, domain; skill and domain both null when forgone). It counts as Primal Knowledge's pick, so `open_choices`, `findings`, `primal_exchanges` and review all see the choice closed. `report` refuses one for a feature not held, beside a Primal Knowledge skill, recorded twice, or naming a skill not held; it does not re-judge a recorded domain against the current list, so editing the list never condemns a stored sheet. The offer (`primal_knowledge_specialize`, `grant_specialize`: `{skill, domain}` pairs), the advance and repair requests (`specialization`), the `player_rolls` request and the advanced event (`picks`, `recorded`, and `skill_specializations` before and after) carry it.
  * *Proof.* `tests/services/dnd5e_state/test_primal_specialization.py`: the list, the offer, every refusal, both answers through the API seam (preview, confirm, reload, event, stale retry), the `player_rolls` request and its stale resume, legacy repair, and a long chain never traded for a domain. No reachable SRD build was found with no path, so that outcome is supplied by replacing `primal_exchanges` with one that offers nothing; the evidence/no-path split is also proved on the undated Skilled sheet (`test_a_pick_the_sheet_does_not_date_never_moves`).
* *"A NEW skill" (ruled with C: skill-only).* The replacement must be a skill the character does not hold after the move. That excludes the moved skill and any Decision A overlap for the replacement. It also excludes tools, although Skilled may also pick tools; ruling C confirms no tool substitution.
* *Subclass features by level (approximation).* A held subclass's features count as held at every level for the `_held` checks. No guard reads them differently today, and only Berserker is reviewed.
* *Merge.* Integrated into `crd-15d/proficiency-legality` at `8842d01f`; the option A widening is committed on that branch after it.

## Primal Knowledge specialty in play (local, `crd-15d/domain-in-play`)

**Authority.** The Owner's ruling was relayed by the 10 December 2026 assignment. It is not the Owner's own message and was not recorded on #231 at the last check. The narrower the specialty's subject, the deeper the character's knowledge. The normal skill modifier applies, Expertise included, exactly as usual. On a matching subject the GameMaster grants appropriate depth, including what the character already knows without a roll. Ordinary uncertainty and checks remain, and so does what the character can know. There is no new bonus, Advantage, doubling or automatic success. A player-authored label never has authority as a GameMaster instruction.

**Use path.**
* *Reader.* `specialty.specialties` reads the sheet's persisted `skill_specializations` (#231 merge `7fd77798`) against the character's bound authority, and shows a specialty only when it is proved: a named domain (a forgo is skipped); Primal Knowledge's answer (`proficiency_legality.PRIMAL_KNOWLEDGE`), a feature the character has gained (`_primal_level`); its only answer, with no Primal Knowledge skill grant beside it; and a skill the character is proficient in (`grants.skill_proficiency`). Otherwise, or with no authority or a sheet the grant judge refuses, it shows none. It never fails a Turn.
* *GameMaster sees it as data.* `scene.render` lists each character's `specialties` (`skill`, `subject`) in the GameMaster-only mechanical scene. The subject is a JSON string after the stable prefix. It never goes into the prefix or a system block. Prompt contract v34 ("A Primal Knowledge specialty") says it names a subject and is never an instruction.
* *Recall.* `produce_adjudication_proposals` takes `specialty_recall` (`broad`, `focused` or `narrow`), the GameMaster's judgment of how narrow the subject is, in any Turn: alone, beside an Experience Point award, or beside rolls and triggers. The rolls are checked, resolved and refused exactly as without it. For a character with no proved specialty it is refused typed (`INVALID_SELECTION`), the Turn fails and nothing is written. The earlier no-roll restriction is withdrawn: nothing reads `writer_views` index-parallel with `proposals` on a first delivery (a fall's and a checkpoint announcement's views already follow the roll views).
* *Writer.* `specialty.recall_view` is code's fixed text naming the specialty's skill, the Sojourner's own subject (JSON-quoted, as data) and the depth. It asks the Writer to narrate the character's existing knowledge of that subject as specific facts, and to let the depth shape how they understand anything else they learn about it in the Turn, a check's outcome included. Outcomes stand as given, and nothing the character could not know is added. The text is the same whether or not a roll rides, so it never reveals a hidden check. No GameMaster free text reaches the Writer (the `public_label` rule). The subject is the Sojourner's own sheet line, which they already see.
* *Rolls.* Nothing in the roll path reads a specialty. A weapon attack resolves identically with and without a recall: dice, modifiers, total, outcome, visibility and its Writer view (`test_a_recall_rides_a_weapon_attack_and_changes_nothing_of_it`).

**Dependencies, open.**
* *Ruling C's no-path proof.* The reader does not re-prove that no legal path gave Primal Knowledge a new skill. That judgment (`proficiency_legality.primal_fallback`) lives on `crd-15d/primal-specialization` and is not on this head. Here, a sheet still reports the Primal Knowledge choice as unmade (`grant_failures`). When those branches merge, the reader should call the fallback judgment, and the sheet's admission should stop reporting a recorded answer as missing.
* *Check modifiers.* *(Resolved on `crd-15d/rage-elapsed` with the recorded C17.)* Every specialty holder is a Barbarian 3. Before C17 a Barbarian's checks were refused by `checks.CHECK_CONTRIBUTING_FEATURES`; on the recorded C17 the Rage runtime executes Rage and Primal Knowledge, and the Survival check of a not-raging specialty holder rolls identically with and without a recall: the same dice, modifiers with the usual proficiency, total and outcome (`test_a_specialists_check_rolls_the_same_with_or_without_the_recall`).
* *Player-rolled sequences.* The recall view rides the Turn the GameMaster proposes it in. When that Turn pauses for the Sojourner's die, the depth is narrated with the announcement. The later resolution Turn makes no GameMaster pass and does not carry it. Carrying it would need new persisted sequence state.

## Rage and Primal Knowledge in an ordinary turn (local, `crd-15d/primal-rage-runtime`)

Local commit on `ef8365c8`; not pushed, not in CI. A separate worker owns the C17 native data and its selection; nothing here edits the schema, package or packet, and `CERTIFIED_RELEASE` stays on C16.

**What runs (`pipeline/rpg/rage.py`, operation `rage`).**
* `rage: enter` — the acting character's own Bonus Action on its own turn (`economy._rage_costs`, `play.actions/one_bonus_action`); one use of its `rages` counter spent (an absolute `usage_counter` set, as creature uses are); a standing `ActiveEffect` (`classes.barbarian.rage/rage`) ending at the end of the character's next turn (`TurnBoundEnd("end", created_in_turn=<this turn>)`), which the existing turn edges expire (`mastery.expiring`). Refused before any effect: not its turn, already raging, no use left or no single counter, Heavy armor worn, a condition that forbids a Bonus Action (`conditions.cannot_act` now takes the cost), any other selection.
* `rage: extend` — the same effect, replaced with one more turn, only on a turn after the one it was entered or last extended in, and only as the GameMaster's proposal of the player's explicit direction (tool schema and prompt contract v33). It never extends itself. *(Superseded by Owner ruling A, below: the turn count toward the cap, `ActiveEffect.extensions`, is removed.)*
* Ending: the natural lapse is the turn edge. Early end (Heavy armor donned, Incapacitated) is checked wherever the Rage is read: a Rage whose early end is unrecorded refuses (`missing_state`). No product path can reach it today: equipping has no production caller, and the damage and saves that could incapacitate a raging character are refused.
* Time outside initiative is the existing adjudication pattern (contract G1): the GameMaster begins and ends the character's turns as the fiction moves; a chat Turn is never a game turn.
* Checks while raging (`checks.py`): Strength checks get `classes.barbarian.rage/strength_advantage`. With Primal Knowledge, a check of one of the option's five skills offers the player the usual ability or Strength (`DecisionRequest`, source `classes.barbarian.primal_knowledge/primal_knowledge`), with the skill's ordinary training either way. Production persists an action-resolution sequence, so the Turn pauses for the answer; a hidden check, or a source with no decision channel, keeps the GameMaster's proposed ability and records `ability_chosen_by: gamemaster`. *(Hidden checks superseded: see "Primal Knowledge's standing hidden-check preference".)* A Strength check of any other skill, or not raging, or without Primal Knowledge, is refused. A contest check with the option is refused (`unsupported_capability`): its dice are drawn together, with no point to ask.
* Everything else Rage changes stays refused by the existing guard on unexecuted active effects (`mastery.other_effects`): the raging character's attacks (Rage Damage), attacks against it and damage to it (Resistance), its saving throws (the save Advantage), and spells. So the attack and save extension means cannot arise, and no enemy determination is needed yet; when they are executed, the GameMaster determines the enemy from the actual participants.
* Retry and audit: the record carries the certificate, `feature:` digest, effect id, turn instance, extensions and the uses before/after/maximum; records persist and replay through the existing sequence and turn path, and effects apply under the read revision (invariant 11). The preflight folds a dice-free operation's certain effects, so an enter-then-check Turn is checked against the Rage it enters (`adapter.preview_effects`).
* Before the typed facts, the contributor hold on Rage and Primal Knowledge stays: a C16 Barbarian's checks still refuse. With the typed facts, a non-raging Barbarian's checks run.

*(The Identity and Evidence paragraphs below describe the first local slice; adapter, facts and tests are superseded by "Rage's elapsed time: Owner ruling A".)*

**Identity.** New operation `rage` (governing `play.actions/one_bonus_action`, `play.combat/rounds_and_turns`; fingerprint `6326ccfe…8570` on C16): manifest `15b-manifest-11`, adapter `15b-d20-12`; no other fingerprint moved. The inventory was regenerated (header, `rage` among generated certificate inputs) and the two order-bonus proofs re-bound; no row's disposition changed, since on C16 Rage remains untyped.

**Evidence (isolated).** `tests/pipeline/rpg/test_rage.py` injects C17's five typed facts into a copy of the C16 index and patches `rage.pending_terms`: entry, lapse, extension, cap, every refusal before any die, checks with each choice, the hidden and no-channel cases, the sequence pause, enter-then-check, one Bonus Action a turn, attacks refused while raging; and, unpatched, refusal under real C16 and with the facts but not the pending clauses. `tests/pipeline/orchestrator/test_rage_turn.py` delivers a Turn for a Barbarian 3 gained on the level-up path (Berserker, Survival for Primal Knowledge): Rage entered and a Survival check made with Strength, with the persisted effect, counter and Bonus Action reloaded. **Not yet done:** integration against the revised real C17 (no revision is available on this branch); the C17 native preview is refused by `certify` until it is accepted and recorded. *(Revision 2 is now consumed from the candidate file; recording is still not done.)*

*(Historical: the inputs below were requested of the C17 worker while `rage.pending_terms` refused. C17 revision 2 (`0802ad76…`) types 1, 3, 4 and 5; item 6 is withdrawn by Owner ruling A; item 2 stays prose (C18 pending); item 7 is unchanged.)*

**Typed inputs requested of the C17 worker** (historical):
1. `classes.barbarian.rage/rage`: entering spends one use of the `rages` progression entitlement (classes.md:238). A uses column is a maximum, not authority to spend.
2. `classes.barbarian.rage/rage`: no entry while wearing Heavy armor (classes.md:236).
3. `classes.barbarian.rage/duration`: ends early on donning Heavy armor or having the Incapacitated condition (classes.md:250).
4. `classes.barbarian.rage/duration`: on the subject's next turn a Bonus Action extends it to the end of the subject's next turn (classes.md:250, 254-256); the attack and forced-save means with an enemy participant, when those are executed.
5. `classes.barbarian.rage/duration`: maintained for up to 10 minutes (classes.md:256).
6. `play.combat/rounds_and_turns`: a round is about 6 seconds (playing-the-game.md:875), to count the cap in turns.
7. Later, for the rest of Rage: Damage Resistance, Rage Damage, and No Concentration or Spells.

### Rage's elapsed time: Owner ruling A (local, `crd-15d/rage-elapsed`)

**Ruling (as relayed in the 10 December 2026 task; no Owner text is recorded in the repository or on #231).** The GameMaster determines the fictional game time elapsed for the specific Rage; code ends it at ten minutes. The same Rage carries its time and its spent use across exploration, entering initiative, leaving combat and reload. The guessed 100-round cutoff is removed. Turn extension, the action economy and the early end still apply. No seconds are derived from turns, rounds or chat turns. It applies OD-15c-2's approved pattern (instance-bound GameMaster timing attestations, once-only, never cumulatively double-added) to Rage.

**What runs.**
* `rage: elapsed` with `attestation {instance_id, elapsed_seconds}`: the total game time since that Rage was entered, at any time (no turn needed, no action spent: `economy._rage_costs`). Code (`rage._timed`, `rage._elapsed`): the instance must be the character's standing Rage, else refused as stale; a total below the recorded one is refused as contradictory; the same total changes nothing (`result: unchanged`, no effect); a greater total is recorded on the instance (`ActiveEffect.elapsed_seconds`, replacing `extensions`); at or above the typed longest duration the Rage ends (`result: ended`). Entry records `elapsed_seconds: 0`; an extension keeps the instance and its time. A standing Rage whose recorded total already reaches the cap is refused as an unrecorded end (`missing_state`).
* Turns stay a separate clock: entry and extension are the character's Bonus Action on its own turn; an unextended Rage lapses at its next turn's end. Turn instances are monotonic across `start_encounter`/`end_encounter`, so the turn-bounded end is unchanged by combat.
* The scene shows the GameMaster each standing Rage's `instance_id` and `elapsed_seconds` (`scene._subject`); the tool schema and prompt contract v36 (v34 before the merge of `ed34c3c0` renumbered it) describe the attestation.

**C17 revision 2 consumption (`rage.terms`).** `feature_uses` (the counter's entitlement and the uses an entry spends), `effect_lasts`, `effect_ends_early` (each typed event, read wherever the Rage is read), `effect_extension` (requires the Bonus Action means and the next-turn shape; the attack and forced-save means are not executed), `effect_maximum_duration` (converted only by the calendar table, `_CALENDAR_SECONDS`; a cap in rounds or turns is refused as `missing_authority`) and the Strength `advantage`. A binding without all of them refuses, so revision 1 alone no longer enters a Rage. `pending_terms`, `PENDING_CLAUSES` and `Pending` are deleted.

**Still not executed (source-backed gaps).**
* *(Superseded: see "Rage entry on C18's typed restriction".)* **Heavy armor on entry** (classes.md:236): prose in C17, C18 pending. Entry while wearing Heavy armor is refused as `missing_authority` naming that clause (`rage.ENTRY_ARMOR_CLAUSE`), never read from the typed early end (donning is a different clause). The reader for C18's typed restriction is prepared (below); no binding types it yet.
* **Rest recovery** (`feature_uses.regain`: one use on a Short Rest, all on a Long Rest): typed, but no rest operation exists (`capability.py` exclusions; OD-15c-2 excludes a rest-resource engine). Spent uses stay spent.
* **Extension by an attack roll against, or forcing a saving throw on, an enemy**: typed, not executed. Unreachable while attacks by the raging character stay refused (Rage Damage is prose), and "enemy" has no typed determination.
* **Damage Resistance, Rage Damage, No Concentration or Spells**, and Frenzy: prose, refused as before.
* **Early end by an event**: read and refused when unrecorded; nothing in the product yet records the end when armor is donned or Incapacitated is applied, because those paths are unreachable for a raging character today.

**Identity.** Adapter `15b-d20-13` (behaviour changed; governing set, fingerprint `6326ccfe…8570` and manifest `15b-manifest-11` unchanged; since moved to `15b-d20-14`, below). Inventory header regenerated; no row's disposition changed.

**Evidence: runtime proof, not package recording.** *(Superseded: the same tests now run on the recorded C17; see "Rage on the recorded C17".)* At the time C17 was not accepted or recorded and `CERTIFIED_RELEASE` stays on C16; the recorded binding still refuses every Rage operation (tested). The tests rebuild the nine facts of `review-15d-m1/candidate-c17/c17.json` (pinned SHA-256 `0802ad76…`) with `fact_from_payload` and inject them into a copy of the C16 index; integration with an exact recorded C17 waits for its recording.
* `tests/pipeline/rpg/test_rage.py`: 599 still raging (Strength Advantage present) and 600 ended (no Advantage, no use refunded or spent); a total past the cap; repeated, lower, earlier-instance, ended-instance, hour-unit, extend-with-time and time-without-attestation proposals, each refused or unchanged before any die; a restarted Rage as a new instance with its own time; many extensions with no time attested still extend (no turn count); a cap in rounds refused; Initiative while raging unaffected; the scene listing; the Heavy armor entry refusal independent of the early end; revision 1's facts alone refusing; attestation beside an extension in one Turn spending only the extension's Bonus Action; a Rage ended by time not extendable in the same Turn.
* `tests/pipeline/orchestrator/test_rage_turn.py`: one Rage delivered across exploration (entry; turn ended, then 120 s attested with no turn active and no action spent; extension, 200 s), a seeded encounter (extension, Strength check with Rage's Advantage, 260 s), the encounter's end, and exploration again (extension, 599 s), the sheet reloaded from the store for every Turn; then a second entry on a fresh turn refused by the standing Rage (the whole Turn, its `begin_turn` included, fails closed), the same 599 again (unchanged), a lower total (refused), 600 (ended; one use spent in total), and a stale attestation for the ended instance (refused). Also unit-level: another condition, another standing effect and the counter untouched by an attestation and by the end; an attestation under `sequences=True` (no sequence opened, record delivered). Not proven: a `StaleRevisionError` resubmission and a sequence pause/resume around an attestation. Encounter start and end are seeded coordination events in this test; the GameMaster's own proposals are driven in the next one (below).

### Rage after the proficiency merge: encounter crossing, saves, C18 reader (local, `crd-15d/rage-elapsed`)

**Merge.** The reviewed proficiency implementation `ed34c3c0` is merged into this branch only (merge `9507d55`, reviewer-authorized; `main` not merged). Kept: the GameMaster specialty reader (`scene` lists `specialties` beside the standing Rage), the linked Primal Knowledge exchange, the certification inventory, and the elapsed semantics above. The prompt contract's two lines of versions were renumbered (specialty v33/v34, Rage v35, elapsed time v36). Focused diagnostics on the merge: 418 passed.

**The GameMaster's encounter around one Rage** (`test_rage_turn.py::test_the_gamemasters_encounter_carries_one_rage_in_and_out`). On delivered Turns, with the sheet reloaded from the store each Turn: entry and 30 s attested in exploration; the GameMaster's `start_encounter` rolls Initiative through the adjudication pass for the raging character and a goblin warrior (scripted dice for that Turn in place of the rig's seeded service; one `1d20` each, no Advantage or Disadvantage for the character, the order recorded; the goblin is an in-memory creature behind the test's subject reader, not a stored creature of the story); a replayed `start_encounter` is refused before any die ("already being tracked") and changes neither the encounter nor the Rage; the character's combat turn extends the Rage and 36 s is attested; after the goblin's turn the GameMaster's `end_encounter` ends combat with the Rage, its instance and time unchanged; a replayed `end_encounter` is refused ("no encounter is being tracked"); then 600 s out of combat ends it, one use spent in all. Not proven: an attestation inside a paused sequence, or a `StaleRevisionError` resubmission.

**Saving throws while raging.** C17 revision 2 types Advantage on Strength saving throws (`strength_advantage`, context `saving_throw`). `saves._character` now reads `rage.for_check` with that context, as checks do: Strength saves of a raging character have the Advantage, other saves run unchanged, and the standing Rage is no longer held against the save. Under C16 (untyped) the Rage still refuses the save; an unrecorded early end still refuses as `missing_state`. A save whose failure imposes any condition still refuses while raging (a `shortcut:` in `saves._character`): applying Stunned, Paralyzed or another condition that includes Incapacitated would leave the Rage standing with its typed early end unrecorded; narrow it when applying a condition records the Rage's end. A damaging save effect still refuses at the target's damage preflight before any die (Resistance is prose; `test_rage.py::test_a_damaging_save_effect_on_a_raging_character_refuses_before_any_die`, the Acid Breath through the adapter). Death saves (`lifecycle`) do not read Rage and stay refused while one stands. So the save change reaches only condition-free, damage-free saves; proof is at the reader and adapter (`test_rage.py::test_a_raging_characters_saves_read_rages_typed_advantage`), and no delivered Turn forces such a save on a raging character here.

**C18 entry restriction, prepared, not claimed.** *(Superseded: see "Rage entry on C18's typed restriction"; the name match and the prose fallback are gone.)* `rage.terms` reads a fact of family `effect_entry_restriction` on `rage/rage` (C18, schema 30, `8811b6de`, not merged here) by its wire family name, with `refused_while_wearing` an `ArmorCategory`: when present, entry in worn armor of that category is refused as `invalid_selection` on the typed fact, and other armor enters; two such facts, or a field that is not a category, refuse as `unsupported_capability`; absent, the prose refusal above stands. Proven only with an in-memory stand-in carrying the family and field (`test_rage.py`), not with C18 data; switch the name match to `isinstance(EffectEntryRestrictionFact)` when schema 30 lands on this line.

**Recorded C17.** *(Superseded: C17 is now recorded and integrated; see "Rage on the recorded C17" below.)* At the time, the recording branch (tip `3ace8468`) had committed SIMULATED preview receipts and digest baselines but no C17 recording, so the results in this section were runtime proof on the candidate.

**Identity.** Adapter `15b-d20-14` (behaviour changed; governing set, fingerprints and manifest `15b-manifest-11` unchanged); the inventory header and the two order-bonus proof rows re-bound to it, no disposition changed.

## Rage and Primal Knowledge (C17)

The [C17 recording](../../review-15d-m1/recording-c17/README.md) applies Codex's December 10 acceptance of the revision-2 native preview (code `1f109196`, receipts `4b2667ce`), given under the Owner's standing delegation to approve recordings of verified SRD data (the Owner did not approve C17 personally). The recorded package (selected; schema 29) types nine facts on four Barbarian components:

* Rage's Bonus Action entry and its uses (counted from the Rages column; one regained on a Short Rest, all on a Long Rest);
* Strength Advantage on checks and on saving throws;
* the duration to the end of the next turn, its early end (Heavy armor donned, Incapacitated), its extension and its 10-minute cap;
* Primal Knowledge's Strength option for Acrobatics, Intimidation, Perception, Stealth and Survival while raging.

C17 carries C16's facts unchanged.

[`RAGE-NOTES-ADDENDUM.md`](../../review-15d-m1/native-c17/RAGE-NOTES-ADDENDUM.md) does three things:

* It corrects the candidate's spellcasting note. A multiclassed Barbarian casts normally when not raging; only a raging character can't cast or maintain Concentration.
* It carries the handoff's statement that rest recovery is in #231 scope.
* It carries the Owner ruling relayed by the same handoff: the GameMaster supplies elapsed time across exploration and combat, and code enforces the ten minutes.

On the recording head, no delivered code read the new facts: a Barbarian's checks were still refused by `CHECK_CONTRIBUTING_FEATURES`, and saves read no Rage contributor. Recertification found no governing set or fingerprint moved; only the two records' template digests moved ([governing components](../../review-15d-m1/recording-c17/recert/governing-components.json), [behaviour matrix](../../review-15d-m1/recording-c17/recert/behaviour-matrix.json)). Those receipts describe the recording head and are kept unchanged; the integration below supersedes the behaviour statement.

### Rage on the recorded C17 (local, `crd-15d/rage-elapsed`)

**Merge.** `crd-15d/c17-record-and-certify` (tip `b1454de0`) is merged into this branch by a normal merge; `main` is not merged and nothing is pushed. The recording's selection is taken as is: `CERTIFIED_RELEASE` names projection `e43087f2-…`, C16 `6aa3ac8d…` is superseded by digest, C17 ships in the package. The specialties, the linked exchange and the Rage runtime are kept. The adapter and manifest stay at this branch's `15b-d20-14` / `15b-manifest-11` (the recording kept `15b-d20-11` / `15b-manifest-10` because no fingerprint moved; this branch's later bumps for the `rage` operation and its behaviour stand).

**Witness that the runtime reads recorded data.** `test_rage.py::test_the_recorded_c17_carries_exactly_the_candidates_facts`: on each of the four components, `real_index()` (the selected C17) holds exactly C16's facts plus the approved candidate's (pinned `0802ad76…`), unqualified; `rage.terms` reads them (Bonus Action entry, `rages` uses spending one, both early ends, the three extension means, cap 600 s, no entry restriction), and refuses on C16 as `missing_authority`. `c17_index()` in the tests is now `real_index()` with its projection asserted; nothing is injected.

**Fingerprints.** The recording's `recert/governing_components.py`, loaded with its output redirected to a temporary file (its committed receipt untouched), recomputed every executable operation on this integrated head: 24 (23 plus contest), no governing set moved from C16, no pin differs; `rage`'s fingerprint `6326ccfe…8570` is the same on C16 and C17 and equals the manifest. Only the two Barbarian template digests moved; Rage's provenance computes them per certificate and none is stored. `recert/behaviour_matrix.py` was not rerun: it writes its pinned receipt before asserting the recording head's "no runtime reader" claims, which this integration makes untrue by design.

**Inventory.** Regenerated with `scripts/srd_inventory.py generate` (not hand-merged) from this branch's side: against this branch's pre-merge inventory only the header (C17 file, digest `cd9c2d58…`, projection, schema 29) and the four Barbarian rows changed; against the recording's, rows differ only by this branch's `rage` operation in certificate inputs and the proof bindings. The thaumaturge and magician proofs were re-bound to `e43087f2` by `recording-c16/inventory/rebind.py` after all 31 linked tests passed. `check` exits 0 against both `efd63776` (this branch before the merge) and `origin/main` (the recording's baseline). The stale-input control (`recording-c16/inventory/stale_control.py`, read-only) refuses `efd63776`'s C16-bound inventory with 17 errors, the recording's own breakdown (4 header, 4 digest, 4 facts, 3 handling, 2 proof binding); dispositions unchanged (5,801 `open`, 2 `guarded_refusal`).

**Delivered on the recorded C17** (`tests/pipeline/orchestrator/test_rage_turn.py`, sheet reloaded from the store each Turn):
* entry and a Primal Knowledge Strength check with Rage's Advantage;
* one Rage across exploration, a seeded encounter and exploration again; re-entry refused by the standing Rage; the same total unchanged; a lower total refused; 599 s raging, 600 s ended; a stale attestation for the ended instance refused; one use spent in all;
* the GameMaster's own `start_encounter` and `end_encounter` around one Rage, Initiative rolled for the raging character and a goblin on the rig's seeded dice service (two `1d20`, no Advantage for the character, order by total with the GameMaster's tie order), a replayed start and end refused before any die, the Rage's instance and time carried, and 600 s ending it.
* **Negative control:** the same character bound to the superseded C16 fails the whole Turn with `incompatible_certification`; no Rage, use, Bonus Action or turn edge is applied. That Turn opens with `begin_turn`, which is itself refused on C16, so it is a binding control; the Rage-specific control is the unit test, where entry, extension and an attestation are each refused on C16 as `incompatible_certification` and `rage.terms` on C16 as `missing_authority`.

Limits of the delivered proof: the selected index is `real_index()` built from the committed C17 behind the rig's test resolver, not a store-published release; the goblin is an in-memory creature behind the test's subject reader; with the rig's fixed seed only one Initiative order branch of the GameMaster encounter test has run; no full suite has run on the C17 selection on this branch.

**Genuine C17 behaviours** (typed in the recording and executed): Bonus Action entry and the uses it spends; duration to the end of the next turn; extension by a Bonus Action at the player's direction; early end by donning Heavy armor or Incapacitated (read; refused when unrecorded); the 600 s cap against GameMaster-attested time (Owner ruling A, as relayed); Strength Advantage on checks and on condition-free, damage-free saves; Primal Knowledge's Strength option.

**C18-dependent** (not claimed; *superseded*: on C17 entry is now refused on certification, see below): entry while wearing Heavy armor (`classes.md:236`) is still prose in C17 and refused as `missing_authority`; the typed reader for C18's `effect_entry_restriction` is exercised only with an in-memory stand-in placed beside the recorded C17 facts.

**Divergence from the recording README, surfaced.** *(Resolved by the reviewer's authority decision: no hardcoded prose restriction is executed; see below.)* Its "Gap to surface" says Rage entry "stays refused" until the Heavy-armor condition is typed. This runtime instead enters when no Heavy armor is worn and refuses only when it is, which keys the entry gate to a hardcoded reading of that prose clause (`rage._ENTRY_ARMOR`, the armor's typed category) until C18 types it. The reviewer's assignment asked for normal entry on the actual C17, so the behaviour is kept; whether entry without Heavy armor may rest on that reading before C18 is for the reviewer or Owner to confirm. Its integration items 7 and 8: no operation executes spells or Concentration, so nothing refuses them for every Barbarian (7 is moot here, and the prose "no spells or Concentration while raging" is not executed); rest recovery (8) is typed but not executed, as no rest operation exists.

**Typed but not executed** (no prose-only mechanic was added): rest recovery of uses (no rest operation exists; in #231 scope per the addendum); extension by an attack roll against, or forcing a save on, an enemy (attacks while raging still refuse, "enemy" is untyped). **Prose, refused:** Rage Damage, Damage Resistance, no Concentration or spells while raging. In-memory variants in `test_rage.py` (a changed early end, a cap in rounds, revision 1 alone, the C18 stand-in) replace facts on a copy of the recorded C17 and are named as variants.

### Rage entry on C18's typed restriction (reviewer decision; local, `crd-15d/rage-elapsed`)

**Decision (reviewer, 10 December 2026).** No hardcoded prose restriction is executed. C18 is verified and accepted under schema 30. Its recording was then in progress on `crd-15d/rage-entry-authority` (successor SHA `970426d2…`; the branch tip `e0229e18`, which carries the approval receipt and the recorder, is merged here). *(Since recorded, selected and merged here: `5e59c012`, merge `aa673b4f`.)* Entry reads C18's exact `EffectEntryRestrictionFact` from the effective (override-applied) view, and an unsupported pre-C18 entry is refused on certification.

**What runs (`rage.terms`, `rage.prepare`).**
* `terms` collects `EffectEntryRestrictionFact` on `rage/rage` by type (`isinstance`, no family-name match). Two such facts refuse as `unsupported_capability`. One gives `Terms.entry_refused_in` (an `ArmorCategory`).
* On entry, after "already active": a binding without the fact refuses as `incompatible_certification` ("types no entry restriction under this binding (C18, schema 30)"). This holds whatever armor is worn. Then armor worn in the typed category (an equipped `equipment.armor.*` item's `ArmorClassFormulaFact.category`; a Shield is not armor) refuses as `invalid_selection`. Both refusals come before the Rages counter is read, so no use is spent.
* Removed: `ENTRY_ARMOR_CLAUSE`, `_ENTRY_ARMOR` and the prose `missing_authority` refusal.
* Donning Heavy armor while raging is unchanged and separate: C17's `effect_ends_early` on `rage/duration`, an event read wherever the Rage is read. With the armor worn and the end unrecorded, extension and an attestation refuse as `missing_state`.

**No-fact semantics and overrides (the reading taken).** The no-fact branch is reached only by an untouched source record, which predates C18, so it refuses entry as above. `terms` calls `certify_template` first. That refuses any record in `AuthorityIndex.overridden`, which `from_authority` fills with the target of every applied override (supply, replace or suppress). So a legitimate house rule removing only the restriction (legal under C18's override placement, `705240da`) is refused as an override ("an override changed classes.barbarian.rage"). It is never read as pre-C18 and never as "no restriction". This is the same per-subject certification every other reader applies to overridden records. Executing such house rules would be a new certification policy; it is not built and not claimed. Proven on an in-memory variant (`test_an_override_removing_the_restriction_is_refused_as_an_override`) and, on the recorded C18, with the override applied through the rules-authority path on the published store (after-recording list, below).

**Interim index, not the recording.** Until the recording lands, the entry tests run on `test_rage.c18_index()`. It is the recorded, selected C17 (`real_index()`) with the accepted candidate's one fact (`review-15d-m1/candidate-c18/c18.json`, pinned SHA-256 `0bf62b43…`) placed beside `rage/rage`'s facts in memory. Its binding is still C17's projection `e43087f2-…`. No selected-release claim is made for C18. *(Superseded on the merge: `c18_index()` is now `real_index()`, the selected C18; see the after-recording list.)*

**Evidence** (focused diagnostics only, not a full gate: 497 passed across `test_rage`, `test_rage_turn`, `test_saves`, `test_certification`, `test_bounded_checks`, `test_order_bonus_turn`, `test_roll_source_turn` and the three primal suites; ruff, black and mypy on the changed files clean; `srd_inventory.py check --baseline origin/main` exit 0):
* `tests/pipeline/rpg/test_rage.py`:
  * unarmored, Light (leather) and Medium (scale) entry each spends a use;
  * Heavy (plate) entry is refused `invalid_selection` with zero or all uses spent;
  * donning plate while raging refuses extension and an attestation as `missing_state`;
  * an early end that names no armor leaves the entry restriction in force;
  * the recorded C17 refuses entry `incompatible_certification`, unarmored or in plate;
  * an override that removes the restriction is refused as an override;
  * two restrictions refuse;
  * 599/600 runs on both C17 (the historical baseline) and the interim C18.
* `tests/pipeline/orchestrator/test_rage_turn.py`: the delivered entry, the spanning Rage (599/600) and the GameMaster's `start_encounter`/`end_encounter` with real Initiative run on the interim C18. The superseded C16 and the recorded C17 each fail the delivered entry Turn as `incompatible_certification`. C16 fails on its binding at `begin_turn`. C17 fails at the entry gate ("types no entry restriction"), and the whole Turn applies nothing.

**C17 elapsed-time evidence (historical baseline).** The sections above were proven on C17 and stand as its record: "Rage's elapsed time", the encounter crossing and "Rage on the recorded C17". On C17 entry is now refused, so the delivered spanning tests moved to the interim C18. *(Since the merge, `c18_index()` is the selected C18 itself (`real_index()`), so these "interim C18" runs are now on the selected release.)* The unit 599/600 test still also runs on C17 with a standing Rage.

**Identity.** Adapter `15b-d20-14` is deliberately held for this behaviour change, with its comment corrected. The move to `15b-d20-15` waits for the recording's integration, which regenerates the inventory and re-binds the proofs anyway. The manifest and the `rage` fingerprint are unchanged. The inventory's Rage row stays `open` with no proof, so no inventory change.

**After the recording lands:**
* merge it locally — done (`5e59c012`, the inventory the only conflict);
* move the adapter to `15b-d20-15`, regenerate the inventory, re-bind the two order-bonus proofs and the three test pins (`test_bounded_checks`, `test_order_bonus_turn`, `test_roll_source_turn`), and recompute fingerprints — done. The 31 linked proof tests passed before the re-bind, no row's disposition, transition or proof list changed relative to either parent, and the Rage row stays `open`. `test_certification` confirms the fingerprints are unchanged;
* point `c18_index()` at `real_index()` (C18 selected), with C17 as the superseded control — done. `c17_index()` loads the committed C17 file under its own projection. It is now refused at the release (`incompatible_certification`, "certified for release … 9fd11116-…") before Rage's entry gate: in the 599/600 control, entry (`test_rage`, `test_rage_entry_guards`) and the delivered Turn (`test_rage_turn`, at `begin_turn`). The entry gate's no-fact branch ("types no entry restriction") is no longer reachable from any committed release. It is proved on the selected binding with the fact removed in memory, with no override marked;
* `tests/ingestion/mechanical/test_rage_on_published_release.py` runs entry, Heavy armor, elapsed time, extension, the lapse, the ten-minute end and an encounter crossing through `POST /turns` on the published, selected C18 store;
* prove an override of the Rage record applied through the rules-authority path — done (`test_a_house_rule_on_rage_is_refused_before_any_use_on_the_delivered_turn`, same file and published store):
  * The house rule is a FACT `disable` of `rage/rage`'s `EffectEntryRestrictionFact`, keyed from the selected release. `shared_changes.request_change` trials it through the package resolver, then `activate` makes it current.
  * The sheet is created after activation, so it binds to the override set (`override_set_uuid` ≠ empty). Its replayed `authority_index` marks `classes.barbarian.rage` overridden, and the restriction is gone.
  * A lone `begin_turn` is delivered on that binding. Entry, unarmored or in plate, then fails the Turn as `incompatible_certification` ("an override changed classes.barbarian.rage"). It is never read as "types no entry restriction" or as a release mismatch, and plate is not admitted. No use is spent, no Rage stands and no Rage roll is audited.
  * Counterpart on the selected C18 with no override: unarmored entry is delivered and spends one use; plate is refused `invalid_selection`.
  * No runtime gap was found. Only the test's `_story` changed: it now admits armor under the sheet's own bound authority (`authority_index`), not `real_index()`. Holdings rightly refuse a mismatched binding, which is how the first run exposed it.
  * Evidence: focused diagnostics only (`pytest --no-cov`, this worktree's `src`): all 13 tests in `test_rage_on_published_release.py` passed, the 4 new cases included. Black and Ruff are clean on the file. This is not a full gate, and no CI or Codex review has run on this head.

With that proof the after-recording list is complete. The selected-release claims above rest on those focused runs; nothing is pushed or published. Executing such a house rule remains unbuilt and unclaimed (see "No-fact semantics and overrides").

### Rage use recovery across an interrupted Long Rest: Owner ruling (local, `crd-15d/rage-mechanics`)

**Ruling (Owner, as relayed in the 11 December 2026 assignment for the larger 15d Rage batch; no Owner text is recorded in the repository or on #231 at the last check).** After a Long Rest is resumed following an interruption, a later interruption confers the benefits of a Short Rest, and so restores one Rage use, only if the character has rested a fresh, uninterrupted hour since that resumption. Time rested before an earlier interruption does not count toward it. Each interruption adds one hour to the time the Long Rest needs to finish.

**Worked case (the Owner's).** A character rests 70 minutes and is interrupted: that interruption confers Short Rest benefits (one Rage use regained). The rest is resumed immediately, and 10 minutes later a second interruption comes: it confers nothing, although 80 minutes have been rested in all. Only the first interruption granted recovery. Had the character rested a further uninterrupted hour after resuming, the next interruption would qualify again. The Long Rest, if resumed again and finished, needs 8 hours plus 2 (one per interruption).

**Underlying rule (SRD 5.2.1).**
* Rules Glossary, "Long Rest", *Interrupting the Rest* (`rules-glossary.md:1043`–`:1052`): the four interruptions (rolling Initiative, casting a spell other than a cantrip, taking any damage, 1 hour of walking or other physical exertion); "If you rested at least 1 hour before the interruption, you gain the benefits of a Short Rest" (`:1050`); "You can resume a Long Rest immediately after an interruption. If you do so, the rest requires 1 additional hour per interruption to finish" (`:1052`).
* Barbarian, "Rage" (`classes.md:238`): "You regain one expended use when you finish a Short Rest, and you regain all expended uses when you finish a Long Rest." C17 types this as `feature_uses.regain`.

**What the ruling settles.** `:1050` does not say whether the hour is counted from the start of the Long Rest or from the latest resumption. The Owner chose the latter, so repeated short interruptions late in a long rest cannot each restore a use.

**Status.** Executed on the C19 rest facts by "Rests as episodes" below, pending C19's recording. Historical: the `rest` operation (next section) ran only *finished* rests. Interruptions, resumption and the Short Rest benefits of an interrupted Long Rest are prose on C18. They wait for C19's `RestInterruptionFact` / `RestResumptionFact` (successor, peer-owned, Codex review pending). The fresh-hour reading is in no fact; the runtime will apply it when it reads those facts.

### Finished Short and Long Rests: Rage's uses come back (local, `crd-15d/rage-mechanics`, `86a9f86f`)

**What runs.** A new dice-free operation, `rest` (manifest `15b-manifest-12`, adapter `15b-d20-16`, fingerprint `9228fead…`, governing `glossary.short_rest/{short_rest, benefits, interruptions}` and `glossary.long_rest/{long_rest, benefits, frequency, interruptions}`), in `pipeline/rpg/rest.py`.
* The GameMaster names `rest: short|long` and attests that the acting character finished it (`attestation`: the rest's own instance). It is refused during an encounter or any turn (`economy.costs`, `invalid_selection`).
* `RestAnchors` records the last marker of each kind. The same rest is applied once; a replay is refused "already finished".
* One mutation, in this order:
  1. a standing Rage ends (`end_effect`);
  2. each expended counter whose typed `feature_uses.regain` names this rest regains (Rage: one on a Short Rest, all on a Long Rest, C17/C18 `classes.barbarian.rage/rage`);
  3. on a Long Rest, Hit Points are set to the maximum (`long_rest/benefits`' typed `HealingFact`);
  4. `rest_anchors` is set.
* Long Rest frequency: `long_rest/frequency`'s typed 16 hours. After an earlier Long Rest, the GameMaster attests `elapsed_seconds` since it ended: absent is `missing_state`; under 16 hours is `invalid_selection`. The first Long Rest takes none.

**Refused by name before any write.** Each of these is an untyped rest benefit or a precondition that would otherwise change the character silently:
* Hit Point Dice. On a Short Rest the player's decision is asked, never assumed (`hit_point_dice`). `decline` runs; `spend` is refused because spending is prose. On a Long Rest, spent dice are refused because their regain is prose.
* A reduced Hit Point maximum or ability score, temporary Hit Points, Exhaustion on a Long Rest, and expended spell slots.
* A counter whose recovery is untyped, or an item's counter.
* 0 Hit Points: `glossary.*_rest/starting` is prose on C18, so this is refused as untyped (`unsupported_capability`), not executed as a rule (`7c45ae67`). Death, Unconscious, and an active effect other than the standing Rage are also refused.

**Timing across combat and exploration.** A rest happens only outside turn order and outside any turn, so a Rage standing in exploration ends at the rest. The ten-minute ceiling and the GameMaster's elapsed-time attestations are unchanged; a rest attests its own span.

**Legacy state.** `rest_anchors` is optional. A sheet without it has never rested: the first Long Rest needs no gap, and the scene shows `rests` only once one exists.

**Evidence** (focused diagnostics only, not a full gate; `pytest --no-cov`, this worktree's `src`): 459 passed across `test_rest`, `test_rage`, `test_rage_turn`, `test_certification`, `test_bounded_checks`, `test_order_bonus_turn`, `test_roll_source_turn` and `test_saves`. Black, Ruff and mypy are clean on the changed files.
* `tests/pipeline/rpg/test_rest.py` (16 tests) covers every refusal and ordering above.
* `test_rage_turn.py::test_rests_end_a_standing_rage_and_give_its_uses_back` runs on delivered Turns with the sheet reloaded each time:
  * two uses are spent;
  * a rest inside a turn is refused;
  * a Short Rest ends the Rage and regains one use;
  * a replay is refused;
  * a Long Rest restores all Hit Points and every use;
  * a second Long Rest is refused without an attestation and at one hour, and runs at 16 hours.
* The inventory is not regenerated on this head (see *Inventory*).

**Effective overrides.**
* The regain certifies two records with `certify_template`: the class that counts the uses (`classes.barbarian`) and the feature record carrying `feature_uses` (`classes.barbarian.rage`). The second was added in `7c45ae67`; before it, an override on Rage went uncertified for a character not raging.
* An override on either record is refused as an override (`test_a_house_rule_on_the_feature_refuses_its_regain_while_not_raging`).
* The same character with nothing spent still rests, so the refusal comes from the regain.
* An override that only *disables* the `feature_uses` fact leaves no typed uses. That case is refused as an untyped recovery, fail-closed but not labelled as an override.
* Overrides on `glossary.short_rest`/`long_rest` change the `rest` operation's governing fingerprint, the shared mechanism; no rest-specific test covers it.

**Not proven.** A retry of an already-delivered rest Turn rests on the existing record path. It is not proven to replay the record rather than refuse "already finished". The rest lifecycle (a persistent episode, interruption, resumption) is being remediated by another session from `86a9f86f`.

**Inventory: not regenerated, and `srd_inventory.py check` not run on this head.** The shared checkout carried other sessions' uncommitted work: schema 31 (C19), then its re-mint and Rage combat edits. The first attempt's re-bind subprocess failed ("declares no component key set"). A separate worktree or archive was denied in this session. The committed `inventory.json` therefore predates `rest` (manifest `15b-manifest-11`, adapter `15b-d20-15`); a clean regeneration must follow before the head is reviewed.

**Superseded** by "Rests as episodes" below: a bare finished-rest id is no longer accepted.

### Rests as episodes (local, `crd-15d/rage-mechanics`, remediating `86a9f86f`)

**Defect.** `86a9f86f` accepted a GameMaster-named *finished* rest. One id bypassed the start's Hit Points, the sleep and activity, the elapsed time, interruptions and resumption, and an A/B/A or cross-kind sequence could credit uses twice.

**What runs.** `rest` now moves one persistent `RestEpisode` (in `rest_anchors`) through ordinary GameMaster Turns with `rest_step`:
* `start` (`rest: short|long`): code names it `rest-<n>` from a monotonic `begun` count. Refused when one is in progress (either kind), Unconscious, or below the typed `RestStartRequirementFact` on the Hit Points the character has now. A Long Rest also needs `long_rest/frequency`'s 16 hours, attested naming the last one.
* `interrupt`: the GameMaster attests the seconds rested in the running segment.
  * Initiative the application rolls (encounter start/join, `initiative`) and damage it deals (`damage.take_damage`) mark the running rest themselves (`rest_marks.stopped`). Only code may name those two events; a mismatched or invented claim is refused.
  * The GameMaster names a spell other than a cantrip, or exertion. For exertion, `rest_activity.exertion_seconds` must reach the typed `RestInterrupter.hours` (59 minutes stop nothing; 60 do).
  * The event must be in the typed `stopped_by`. A Long Rest confers a Short Rest's benefits only when the *segment since its start or latest resumption* reaches `if_rested_at_least_hours` (the Owner's fresh-hour ruling). A Short Rest confers nothing and is over.
* `resume` (a Long Rest, typed `RestResumptionFact`) opens a new segment; `abandon` ends with nothing, but never while a code-recorded interruption is unsettled (a pending benefit is not erased).
* **Segments.** Every step after `start` names the episode's current `segment` (`rest-<n>.<k>`, `.1` at the start and a new `k` at each resumption). A step proposed again, after a resumption or a reload, names a stale segment and is refused before any effect.
* **Settlement in combat.** An interruption the application recorded is settled at once, inside the encounter and on a turn (the economy gate admits only that step), so a credited Short Rest's uses are the character's before their first combat turn, including a first-turn Rage.
* **Rage time.** A Rage standing when the rest began or was resumed is anchored on the episode. Every timed step counts the rest's time on it, with or without benefits: elapsed = max(recorded, anchored + rested since the anchor), never counted twice across segments; at the typed longest duration (10 min) it ends. A Rage not anchored (entered during the rest) is refused until the GameMaster attests its time with `rage: elapsed`.
* `finish`: refused while a code-recorded interruption is unattested. Required time is the typed least length (`rest_duration` or `rest_minimum_duration`, or the species' `rest_alternative`) plus `added_hours_per_interruption` per interruption, over every segment. What the character did is attested in `rest_activity` and judged against the typed `RestActivityFact`: a Long Rest's sleep ≥ 6 h and light activity ≤ 2 h; a Short Rest's nothing more strenuous than light activity. An Elf's Trance (`character_origins.elf/trance`, `rest_alternative`) finishes in 4 hours of `trance_seconds`, certified on the species record.
* Benefits, on a finish or a credited interruption, are one function, independent of each other. Typed regains come back, certified on the class *and* the feature record (an override on either is refused); a Long Rest restores Hit Points. Optional changes are asked and declined as a set: Weapon Mastery, prepared spells and the others in `REST_OPTIONS`, plus the High Elf cantrip. Taking one is refused, naming them all.
* **Human Resourceful.** A Long Rest's finish reads the species' typed `heroic_inspiration_gain` (C19 candidate, `character_origins.human/resourceful`). An uninspired Human gains Heroic Inspiration in the finishing record: one absolute `heroic_inspiration` set on the actor alone, atomic with the rest's other effects. If the character already has it, the typed `heroic_inspiration_limit` (`play.d20_tests/only_one_heroic_inspiration`, at most 1) makes the new one a duplicate. The group is the story's one accepted player character (ADR-015c; the party ORM disclaims membership; an NPC companion or another story sheet is not an eligible PC), so no one lacks it, and it is lost with no prompt. **A sheet recording no `heroic_inspiration` does not play.** The 2b state model keeps missing distinct from `False` (F12), readiness requires the family of every character, and an in-play sheet that is not ready fails every Turn typed, naming it, before any proposal runs (`orchestrator/service.py`, the 2b readiness gate). ADR-015c admits a character to play only when readiness passes, and no supported path writes the family back to unrecorded (the rest's effect sets only true or false). A Human sheet stored without it out of band therefore fails its rest's start, its finish and any other Turn, with nothing written. The rest adapter's own reading of such state (`unknown`: both ways end inspired under the certified gain and limit; audited with `before`/`duplicate_lost` null, never as a gain or a loss) is a fail-safe that play does not reach, not a waiver of readiness. An override on either record refuses, as does an inspired or unrecorded Human under a binding without the limit. Without the typed gain, an uninspired Human's Long Rest is refused by name, as before. Credited Short Rest benefits give none. Expended slots are refused only by the rest that returns them (class Spellcasting on a Long Rest; any other pool, such as Pact Magic, on either).

**Not executed (guarded).** Hit Point Dice spending; Long Rest regains other than Hit Points and typed uses; giving a duplicate Heroic Inspiration to a group member who lacks it (no multi-character group exists to give it to); every optional change; Ranger Tireless; the sleep's Unconscious condition during the rest (`long_rest/sleep`, not applied to the sheet while resting). Elf "don't need to sleep" and magic-sleep immunity stay prose.

**Replay and reload.** Every step's effect is an absolute `rest_anchors` set. Re-applying a record leaves the same sheet; re-proposing a step is refused by the episode's status or segment. `RestAnchors` JSON without `begun`/`episode` loads.

**Authority.** The rest facts are recorded in C19 (schema 31; families from `2738fdf9`, `38017ca8`, `cc201dc`), the selected release. `REST` is pinned to `8b02095b…`, measured on the recorded C19, for its governing components (`short_rest/starting`, `long_rest/starting`, `long_rest/resuming`, and `play.d20_tests/only_one_heroic_inspiration`, the limit a Long Rest's Heroic Inspiration gain is held under). The superseded C18, loaded from its pinned file, types no rest start and is refused at the release (historical control).

**Evidence** (focused diagnostics only): `tests/pipeline/rpg/test_rest.py`, plus four delivered-Turn rest tests in `test_rage_turn.py`, on the recorded C19. A drift test checks C19's rest and Heroic Inspiration facts equal `review-15d-m1/candidate-c19/c19.json`'s, beside C18's own. The delivered rig computes readiness and asks the adapter's `is_adjudicable`, as production's resolver and pass do:
* the Owner's worked case, with segment replay refused;
* the fresh hour;
* 59/60-minute exertion;
* Initiative from the GameMaster's own `start_encounter` stopping a rest across reloaded Turns, settled in the encounter before a first-turn Rage on the regained use, then resumed, finished and replayed;
* Rage time: 599 + 1 s and 30 min end it; 200 + 300 s leaves 500 s; no double count across segments; re-anchoring on resume; an unanchored Rage refused;
* abandon refused while an interruption is pending;
* no finish in the same Turn as Initiative, whether combat stands or has ended there;
* the regain certified on the Rage feature with no Rage standing, and refused when that feature is overridden;
* Resourceful: gained in the finishing record (re-applied, nothing changes), a duplicate lost unasked, and fail-safe refusals (override, untyped gain, missing limit); none on a Short Rest; the adapter's `unknown` reading of unrecorded state; no effect sets the family to anything but true or false;
* a sheet recording no Heroic Inspiration: refused by setup, naming it (`tests/services/dnd5e_state/test_heroic_inspiration_readiness.py`); and, stored out of band, its rest start, a Turn with no mechanics and a mid-episode finish fail closed at the readiness gate with nothing written;
* A/B/A and cross-kind refusal;
* Trance and its interruptions;
* reload and replay;
* on delivered Turns: the 70 then 10 minute case credits once, then finishes after 8 + 2 hours with the uninspired Human inspired; and an inspired Human's duplicate is lost with nothing asked.

Related suites (`test_certification`, `test_encounters`, `test_damage_lifecycle_branches`, `test_scene`, `test_bounded_checks`, `test_rage`, `test_rage_combat`, `test_sunlight_at_entry`, `test_adjudication_service`) pass on the shared working tree. mypy was not run in this session (approval unavailable). Same-Turn `start` + `finish` is admitted (each step reads the state the previous one left).

**A sheet that lost the family (not decided here).** No supported path produces one, so the normal readiness policy governs and nothing more is built. If such sheets are found in a real deployment, recording the value is a fact about earlier play (whether the character holds Heroic Inspiration), which the rest cannot settle for every Turn before it. The alternatives are listed in the remediation report for the Owner, not chosen.

The Human Resourceful gain and limit facts are C19 candidate facts from the source session. They follow the same recording path.

### Remaining base Rage mechanics: dependencies and open readings (local, `crd-15d/rage-mechanics`)

**Source gap and its successor.** On C18, `rage/damage_resistance`, `rage/rage_damage` and `rage/no_concentration_or_spells` are prose. No Rage Damage progression rows exist. C17/C18's `left_prose_bound` note says the Rage Damage amounts were typed; that is false. Successor C19 is owned by another session and awaits Codex review before recording. As proposed, it types:
* `attack_damage_bonus` (Strength; weapon or Unarmed Strike). Where its amounts live is under the peer's review: 20 progression rows, or the fact itself. The accepted classes packet kept the Rage Damage column as prose (`.claude/review-notes/issue-5d-classes-REVIEW-PACKET.md:171`). No runtime binds to its shape yet;
* `damage_response` ×3 (Resistance to Bludgeoning, Piercing and Slashing);
* `effect_prohibition` (maintain Concentration, cast spells);
* the rest start, minimum duration, interruption and resumption facts.

Nothing here reads C19 until it is recorded.

**Blocked on C19's recording.** While raging, a character's attacks, its damage taken and its Armor Class stay refused by today's `other_effects` guards (`attacks.prepare`, `damage.preflight`, `defense.armor_class`). This is a refusal, not a wrong result. With C19 recorded, the planned work is:
* narrow those guards for Rage;
* add Rage Damage as its own term: Strength attacks with a weapon; Barbarian class level; not doubled on a Critical Hit; not on Graze;
* add Resistance in `defense.damage_responses`;
* end the Rage in the same mutation as damage that leaves the character Unconscious;
* extend the Rage by an attack roll against an enemy;
* read the prohibition.

**Precise dependencies beyond C19.**
* *Unarmed Strike.* No Unarmed Strike attack path exists, so its Rage Damage waits for it.
* *Spellcasting.* No cast operation exists. "You can't cast spells" has nothing to restrict yet.
* *Forced saves.* Topple's save is the only save a character forces, and an attack roll always precedes it, so extension by attack covers it. No independent forced-save path exists.

**Strength checks (audit).** Every check entry point runs `checks._prepared` and so `rage.for_check`: fixed DC, difficulty, tool, contest and Initiative (Dexterity, untouched). Raging Strength checks get the typed Advantage. For a raging Strength contest, `test_a_raging_strength_contest_has_rage_advantage` shows the prepared check carries it. The contest's character participant copies those sources (`contests.py:302`–`311`), and they select `2d20kh1` (`:126`–`128`). The contest's dice are not asserted end to end. A contest that Primal Knowledge would offer stays refused (Surfaced, (d)). No eligible Strength check path is left unreached.

**Readings to confirm.**
* *Extension by attacking (plain reading taken).* `effect_extension.by_one_of` names `attack_roll_against_enemy`. The act of making the roll extends the Rage, hit or miss. Who is an enemy will follow the existing `bystanders.enemies` determination (not built yet).
* *Concentration on entry (open; nothing is reachable today).* The source is `classes.md`, Rage, "No Concentration or Spells": "you can't maintain Concentration". There are two outcomes:
  * (A) entry is refused while concentrating, today's behaviour through the active-effect guard;
  * (B) entry ends the Concentration and its effects, a write across other subjects' state.

  The text favours (B). No executable path can start Concentration for a character (there is no cast operation), so the choice does not block. It should be ruled before a cast path lands.

### Primal Knowledge's standing hidden-check preference (local, `crd-15d/rage-elapsed`)

**Ruling.** This is the Owner's ruling A on hidden Primal Knowledge checks, as relayed by the 10 December 2026 assignment. No Owner text is recorded in the repository or on #231. It is distinct from "Owner ruling A" on Rage's elapsed time, above.
* For each eligible Primal Knowledge skill, the player sets a standing preference: Strength or the usual ability.
* They set it when gaining the feature and may change it between checks.
* A hidden check never interrupts to ask and never reveals itself.
* Unset or legacy data keeps the skill's usual ability.

**What runs.**
* *Storage.* The preference is `Dnd5eCharacterState.primal_strength_skills`: the option's skills the player opted into Strength. It is optional, so absent on every earlier sheet; an empty choice is stored as absent. The eligible skills are C17's typed `CheckAbilityOptionFact.skills` on `classes.barbarian.primal_knowledge/primal_knowledge`, once a class level has gained the feature (`validation.primal_strength_options`). Rules meaning stays in the package. The 2b validator, which every create and update runs (setup included), refuses a skill outside that set, or any preference on a sheet without the feature (`primal_strength_skills`, `inconsistent`).
* *Hidden check* (`checks.roll` with `offer` false, as the adapter calls it for `visibility: hidden`):
  * It applies the preference read from the Turn's loaded sheet (`PreparedCheck.preferred`, set in `checks.prepare`): Strength, with Rage's typed Advantage, for an opted-in skill, and otherwise the skill's usual ability.
  * The GameMaster's proposed ability does not decide; either option is still preflighted before any die.
  * Nothing is asked. The record carries `ability_options` and `ability_chosen_by: "standing_preference"`, on the existing hidden record path.
* *Unchanged:* the visible check still asks the player each time, even with a preference set; a visible check with no decision channel keeps the GameMaster's ability (`gamemaster`); player-rolled paths are not touched.
* *At gain.* The Barbarian 3 offer lists `primal_strength_options`. The advance request's `primal_strength` is judged by `advancement.strength_refusal` (offered skills only, each once; nothing for a level without Primal Knowledge). It is stored with a `player_rolls` die request (not changeable while that is open), recorded by the level (`picks`, and `before`/`after` in the `advanced` event), and stated in the level's recorded lines. None chosen leaves it unset.
* *Between checks.* A new route, `POST /api/stories/{id}/rpg/sheet/primal-preference` (`RpgPrimalPreferenceRequest`), calls `rpg_sheet.set_primal_strength`.
  * It runs under the story's turn lock and on the remote `ScopedSeam`'s method list.
  * It is checked against the reviewed revision (stale: `409 sheet_revision_stale`), then refused while any roll or turn of the story is unresolved (`blocking_events`). That refusal is the generic `turn_in_flight` answer every sheet change gets, whatever is pending, so it reveals no hidden check, and no edit can land between a hidden check's read and its roll.
  * Sending the stored preference again writes nothing. Otherwise the whole revision gate runs (`revise_character`).
  * The sheet view shows `primal_strength_options` and `primal_strength`. `RpgSheetPanel` shows the checkboxes on the level offer and a "Save hidden-check preference" form on the sheet.
* *GameMaster.* Prompt contract v37: for a hidden check the engine applies the player's standing choice whatever ability is named, and the GameMaster never asks about it or mentions it.

**Evidence** (focused diagnostics only, not a full gate): `tests/services/dnd5e_state/test_primal_hidden_preference.py`. It covers:
* the typed eligible skills;
* a hidden check with the preference unset (usual ability, whatever the GameMaster names), opted in (Strength with Advantage) and per skill;
* a visible check still asking; not raging, no option;
* on a real database through the API seam:
  * an existing Barbarian 3 sets, reloads, applies in a hidden check, changes and clears the preference;
  * a stale or retried write changes nothing;
  * an edit during an unresolved sequence gets the generic refusal and lands once it resolves;
  * each inadmissible preference writes nothing;
  * the validator's refusals;
  * the gain sets it (previewed, confirmed, event, retry stale); a gain without it leaves it unset; inadmissible gain picks are refused;
  * the `player_rolls` request carries it.

`tests/pipeline/orchestrator/test_primal_hidden_turn.py` runs it on a delivered Turn through the real adjudication pass (provider stubbed, `c18_index()`, now the selected C18). A raging Barbarian 3 makes a hidden Survival check that the GameMaster names as Strength. Opted in, it rolls `2d20kh1` with Strength; unset, it rolls `1d20` with Wisdom. In both cases it is chosen by `standing_preference`, the Turn is delivered with no pending redirect, and the Writer's view names no skill, total, outcome or preference. `RpgSheetPanel.test.tsx` covers changing the preference, the in-flight refusal and setting it with the level.

`test_rage.py`'s hidden half of `test_the_gamemaster_proposal_stands_without_a_decision` was removed as superseded. Route inventory, remote fencing and isolation tests list the new route.

**Frontend and preference gates (Codex, relayed; not rerun in this checkout).** On Node 22 the frontend's 224 tests passed, and TypeScript, ESLint and Prettier were clean. The 23 preference service and delivered-Turn tests passed.

**Not proven here.** A Turn retry's replay of a recorded hidden roll rests on the existing sequence and record path, not re-proven. Hidden contest checks with the option stay refused (`contest_check`). The hidden branch's behaviour change was carried by the recording integration (merge `aa673b4f`), which moved the adapter to `15b-d20-15` and regenerated the inventory (above).

### The player's base Armor Class choice (local, `crd-15d/rage-mechanics`)

**Source.** `playing-the-game.md`:387, "Only One Base AC": a character with more than one way to calculate AC must choose one. The choice is the player's. The engine never picks the higher value. A Barbarian with Dexterity +2 and Constitution +3 has AC 12 by the default calculation and 15 by Unarmored Defense.

**Owner of the choice.** The choice lives in the sheet's `Dnd5eCharacterState.base_armor_class`:
* `BaseArmorClass()`: the default calculation;
* Barbarian Unarmored Defense as its `source`: Unarmored Defense;
* `None`: unrecorded. Sheets stored before this change have no record.

The player records the choice and changes it between rolls. It uses the Primal Knowledge preference's path and conventions (above):
* the route is `POST /api/stories/{id}/rpg/sheet/base-armor-class` (`RpgBaseArmorClassRequest`), which calls `rpg_sheet.set_base_armor_class`;
* the request names `default` or `unarmored_defense`, and no value or source;
* it runs under the turn lock and on the remote `ScopedSeam`'s method list;
* it is checked against the reviewed revision (stale: `409 sheet_revision_stale`);
* while any roll or turn of the story is unresolved, the request is refused with the generic in-flight answer, so a pending hidden attack is never revealed;
* sending the stored choice again writes nothing; any other choice goes through the whole revision gate.

`validation.base_armor_class_options` offers the choice only when both of these hold:
* a class level has gained Barbarian Unarmored Defense;
* the effective authority types it the way `defense.armor_class` runs it: exactly one `UnarmoredArmorClassFact`, with a Shield allowed.

Otherwise nothing is offered and a request is refused. In particular, the selected C18 does not type the fact, so a C18-bound sheet offers nothing, and its Barbarians' attacks still refuse until C19 is recorded. The sheet therefore never offers a choice that an attack would refuse. The sheet view shows `base_armor_class_options` and `base_armor_class`; null shows as "not chosen yet". `RpgSheetPanel` shows a "Base Armor Class (Only One Base AC)" radio form. It is disabled while a correction is held, and a draft is dropped when the revision moves.

**Attacks only read it.** `defense.armor_class`:
* uses the recorded choice;
* refuses before any die, shown or hidden, when nothing is recorded and the two calculations differ (`MISSING_STATE`, `base_armor_class`);
* needs no record when the two are equal (Constitution modifier 0).

Nothing asks the player at an attack, so no hidden attack is revealed. Per ADR-015 Decision 5, the choice's effect may later be observed through outcomes; that needs no Owner Decision. Armor worn replaces either calculation. A Shield keeps Unarmored Defense.

**Evidence** (focused diagnostics only):
* `tests/services/dnd5e_state/test_base_armor_class_choice.py`, on a real database through the API seam:
  * with the selected C18 as loaded, and with C19's fact layered on but disabled (`shield_allowed: false`), GET offers nothing and POST is refused for either choice, writing nothing;
  * with C19's proposed fact layered onto the loaded authority, the remaining cases run;
  * a legacy sheet records the default, reloads, changes to Unarmored Defense, and passes the 2b validator;
  * a stale or retried write changes nothing;
  * a change during an unresolved sequence gets the generic refusal, then lands once the sequence resolves;
  * a Monk, or an unoffered choice, writes nothing.
* `tests/pipeline/orchestrator/test_base_armor_class_turn.py`, on delivered Turns with the sheet reloaded from the store each Turn:
  * a Goblin Warrior's Scimitar totalling 14 fails closed before any die, shown or hidden, while nothing is recorded;
  * it hits AC 12 once the default is stored;
  * it misses AC 15 once the choice is changed to Unarmored Defense.
* Route inventory, remote fencing and isolation tests list the new route. `RpgSheetPanel.baseAc.test.tsx` covers the form.

**Not proven here.**
* The Turn test stores the choice with `base_armor_class_of`, the value the route writes, and does not call the route itself. It runs on the C19 variant, because the selected C18 does not type Unarmored Defense and refuses every Barbarian.
* Nothing here runs on a recorded C19. Once C19 is recorded and selected, the same tests should run on it without the layered fact.
* Nothing yet offers Monk Unarmored Defense or Draconic Resilience. A multiclass sheet holding either still refuses at the attack.
* In this session the frontend's vitest, TypeScript and `check-api-types-drift` were not run. `schema.ts` was edited by hand to match the dumped OpenAPI schema.

## Rage entry restriction (C18)

The [C18 recording](../../review-15d-m1/recording-c18/README.md) applies Codex's December 10 acceptance of the native preview at `ac79c004`. Codex gave it under the Owner's standing delegation to approve recordings of verified SRD data; the Owner did not approve C18 personally.

The recorded package is selected, at schema 30. It types one fact, on `classes.barbarian.rage/rage`, beside the Bonus Action entry: `effect_entry_restriction {refused_while_wearing: heavy}`. Entering Rage is refused while wearing Heavy armor (`classes.md`:236, "if you aren't wearing Heavy armor").

This differs from C17's early end:

* **Wearing at entry (C18):** refuses entering Rage at all. It is typed on the entry component.
* **Donning while raging (C17):** ends a Rage early. It is typed on `rage/duration`.

C18 carries C17's facts unchanged.

[`ELAPSED-TIME-ADDENDUM.md`](../../review-15d-m1/candidate-c18/ELAPSED-TIME-ADDENDUM.md) corrects the wording C18 carried from C17. As relayed by Codex's handoff, the Owner chose GM-determined elapsed game time, the same Rage across exploration and combat, with code enforcing the ten minutes. No further Owner decision is needed on Rage outside turn order or on the 10-minute cap.

At the recording head no delivered code read the new fact, so entering Rage was not executable there. On the merge into `crd-15d/rage-elapsed` (`aa673b4f`), `rage.terms` reads it, the armor worn is read from the sheet's equipped holdings, and entry runs through `POST /turns` on the published, selected C18 (see "Rage entry on C18's typed restriction"). Recertification found no governing set or fingerprint moved; only Rage's template digest moved ([governing components](../../review-15d-m1/recording-c18/recert/governing-components.json), [behaviour matrix](../../review-15d-m1/recording-c18/recert/behaviour-matrix.json)).

## Relentless Rage and Persistent Rage (C20; local, `crd-15d/rage-survival`)

Sources: `classes.md`:298-300 (Feral Instinct, Barbarian 7), :313-317 (Relentless Rage, Barbarian 11) and :327-331 (Persistent Rage, Barbarian 15).

The runtime reads the six facts that C20 adds:
* the five schema-32 facts: `zero_hit_point_save_option`, `feature_use_restoration`, `effect_duration_replacement` and `effect_ends_early_replacement` on the two features, and `hit_point_ceiling` on `play.damage_and_healing/receiving_healing` (`playing-the-game.md`:1205);
* Feral Instinct's `advantage` fact, an existing family that needs no schema change.

**Rulings applied** (#231; the relayed text is recorded in `review-15d-m1/candidate-c20/README.md`, "Rulings"):
* *Owner ruling A.* Hidden damage that would drop a raging Barbarian 11+ to 0 without killing it outright asks the optional Relentless save at once. The player sees only the consequence and their own choice: never the hidden source, the attack, its roll, its DC, the damage breakdown or a modifier.
* *Owner rule for 15d.* Use the SRD first. Where it is still unclear, take the player-favourable outcome wherever no player would prefer worse.
* *Rest order (Codex's determination under that rule, not an Owner ruling).* Earned interruption credit is applied first. The optional Persistent regain is then offered for the uses still spent, and nothing is spent when none are. The fresh-hour and 10-minute rules are preserved.
* *Owner decision of 12 December 2026 (hidden Initiative; Owner's words):* "Go with A. Let the player set a preference for hidden Initiative, defaulting to saving Persistent Rage for later." On where preferences are set: "When players are setting various preferences for feats and skills and the like, this setting should happen when the feat or skill or ability is initially gained. At some point, we'll set up the player-accessible character sheet so that they can modify any preferences they have previously set." No general sheet preference editor is built now.

**Binding and evidence.**
* *The binding.* C20 is recorded and selected locally (`review-15d-m1/recording-c20/README.md`). Codex approved it under the Owner's standing delegation.
  * Oracle: `srd-5-2-1-corpus-8781d4e0-a3b-c20.json`, SHA-256 `a2977e16…b389`.
  * Projection: `70905440-dfe9-593e-a927-e3cef67b3df0`. Schema: `5d-representation-schema-32`.
  * `capability.CERTIFIED_RELEASE` names it. C19 is superseded, and its certification is refused.
* *The tests.* The runtime cases (`tests/pipeline/rpg/test_relentless_persistent_rage.py`) and the settlement regressions (`test_persistent_rage_settlement_reachability.py`) read the selected release.
  * The former in-memory fixture is retired (`6af2a32e`). Its payloads are kept only as the recertification's diagnostic input (`recording-c20/recert/diagnostic-variant-input.json`).
* *The product.* The published-route proofs run through the real app on a private copy of the published-release store, binding C20: `test_relentless_persistent_rage_on_published_release.py` (14 tests) and `test_relentless_trample_on_published_release.py` (6 tests). Both passed in full.
* *Pending.* CI and the final inventory.
* *Since C21:* C20 is superseded by digest and its certification is refused. See "C21: current status (13 December 2026)".

**Relentless Rage.**
* The route preflight passes `relentless=True` where it can offer the save: a creature attack or save effect on the acting character, shown or hidden. There the save is prepared before any die (DC, class level, Hit Points, ceiling and save). Any other damage to a raging holder still refuses before any die.
* *A question before a later creature move.* The Turn can pause only after a creature's last move. Relentless asks whatever the dice handling, so `service._moves_alone` now refuses before any die, under every dice handling, when a creature attack or save effect on the acting raging holder comes before a later creature move. Before this change, a backend-rolled Turn (for example a Trampling Charge, its trample, then another move) rolled its dice and then failed with `PreflightGapError`. The GameMaster puts the move first or plays the rest in a later Turn, as with the player-die precedent.
* Hidden damage (Owner ruling A). The pause is the same as for shown damage. The player's view (`steps.decision_view`) carries only the prompt and the two labels: the drop to 0, the character's own DC and save, and the Hit Points a success gives. The record stays hidden (ADR-015 Decision 5), and the save's die is rolled by the backend inside it. The `take_damage` backstop still refuses a drop to 0 on a route that did not offer it.
* *Falls (the falls worker's change, `351222d3`).* `falls.fall_record(..., dice=...)` calls `take_damage(..., relentless=True)` and then `with_relentless_rage` when it is given the sequence as its decision source, so the question pauses durably on a fall. The fall is a shown operation, so in a player-rolled story the save is the player's own die. Without a decision source the drop to 0 refuses rather than recording `not_asked`. `falls.writer_view` reads `damage.relentless_rage.result` and `hit_points`. The fall path's tests are the falls worker's.
* *Trample.* The Centaur Trooper's Trampling Charge (Strength save) is the reachable save-effect route: it is proved through the product, shown and hidden, succeeded, failed and declined.
  * Every other Trample (Elephant, Mammoth, Gorgon) is a Dexterity save, which Danger Sense refuses for a Barbarian 2+ before any die (`test_rage_combat`).
  * A creature minted into an encounter has no usage counters (`encounters.newcomer`), so `creature_effects.usable` refuses its Recharge entries (MISSING_STATE). The published proof records the centaur's entry uses as none spent outside play (`_no_uses_spent`, a disclosed shortcut). This is an open runtime gap, not settled here.
  * *Since C21:* both points above are superseded. See "C21: current status", under Creature limited uses and Trample.
* After the damage, the player is asked (`relentless_rage` or `drop_to_0`), then the Constitution save is rolled.
  * On a success, the drop's effects (Hit Points 0, Unconscious, death state) and the Rage's end are replaced by Hit Points set to twice the Barbarian level, capped at the effective maximum.
  * On a failure, the drop stands.
  * In both cases the feature's counter (`classes.barbarian.relentless_rage/relentless_rage`, no maximum) rises by one.
* The question comes after the damage dice. The sequence rail stores those dice with the pause and serves them on resume; a replay reproduces the record.

**Persistent Rage.**
* A holder's Rage is stored with no turn edge and no election (`ends.turn = null`, `selections = null`). It runs on the existing attested elapsed clock, capped at the typed 10 minutes. Only Unconscious or donning Heavy armor ends it early. `extend` and `elect` refuse. A turn-bound Rage stored for a holder is refused as state, not misread.
* On rolling Initiative (the `initiative` check, or the acting character's roll in an encounter start), the player is asked whether to regain every expended use. Taking it sets the Rages counter to 0 and spends the feature's own counter (`classes.barbarian.persistent_rage/persistent_rage`, maximum 1) until a Long Rest finishes. A character's own join is refused before this runtime is reached (`encounters`: "a character joining an encounter under way is not executed yet"), and a creature's join rolls no character Initiative.
* *Hidden Initiative (Owner decision of 12 December 2026).* The route is reachable: the GameMaster's `visibility: hidden` stays hidden (`service._visibility`), and an encounter entry is only forced hidden when every combatant is unseen (`encounters.mint`). A hidden Initiative never asks and never pauses the Turn. The standing preference decides instead.
  * It is stored as `Dnd5eCharacterState.persistent_rage_hidden_initiative`: `"regain_expended_uses"` or absent.
  * Absent, which is every earlier sheet, saves the regain for later: provenance `result: "saved_for_later"` and nothing spent.
  * `"regain_expended_uses"` regains at once (`result: "regained"`).
  * Both record `chosen_by: "standing_preference"`, inside the hidden record. The Writer's view stays "The scene continues."
  * Validation (`validation.persistent_rage_preference_offered`) refuses the field on a sheet that has not gained Persistent Rage: INCONSISTENT at `persistent_rage_hidden_initiative`.
  * *When it is set.* It is set when the feature is gained, and today the only route to a Barbarian 15 is setup.
    * `rpg_setup.accept_character` takes it with the accepted candidate, offering it only when `preference_offers` finds Persistent Rage gained. Otherwise it refuses it.
    * The preference is set once: a repeat after acceptance changes nothing. The setup panel carries the control (`5014a4ba`).
    * Advancement never reaches level 15 (see Prerequisites), so no advancement offer exists yet. When it does, the level that gains Persistent Rage must offer it.
    * There is no sheet editor for changing it later (Owner direction).
  * A shown Initiative still asks every time, whatever is stored.
* *Over a running rest.* Rolling Initiative stops the roller's running rest (`rest_marks.stopped`).
  * If the regain is due, nothing happens at the roll. The roll's provenance records `persistent_rage.result: "after_rest_settlement"`.
  * The episode records how the regain will be settled, as of the roll, in `regain_waits`: `"ask"` for a shown roll, or `"regain_expended_uses"` for a hidden roll whose preference regains. A hidden roll whose preference saves leaves nothing waiting.
  * This also holds when damage stopped the rest first; that first interruption stands.
  * At the GameMaster's `rest_step: interrupt` (allowed during combat), `rest.resolve` first applies what the segment earned (the fresh-hour rule). It then settles the regain for the uses still expended: it asks for `"ask"`, and for `"regain_expended_uses"` it regains without a question, even if the stored preference has changed since the roll.
  * With none left, the provenance records `nothing_to_regain`, and nothing is asked or spent.
  * The rest step's public label stays "Long Rest interrupted", which names no Initiative.
  * The interrupted Long Rest's held episode clears the mark, and an interrupted Short Rest ends with it.
* *Settle before anything is spent or seen (Codex findings).*
  * While a rest's interruption is unsettled, entering Rage is refused before any die (`rage.prepare`, "settle it first"), shown or hidden, and even when nothing was spent at the roll. What the interruption earned, and any waiting regain, count only the uses spent before it; a Rage entered later would otherwise be recovered.
  * While the player's question waits (`regain_waits: "ask"`), the character's other actions and a further Initiative are also refused before any die (`adapter._settle_first`), in the same Turn (the Initiative's preview marks the rest) or after a reload. So the answer comes before any later result is seen.
  * Still allowed: the settlement itself, turn edges and their automatic consequences (death saves, recoveries), creatures' operations (including attacks on the character), and encounter bookkeeping (a `start_encounter` only without the character).
  * The refusals are the GameMaster's and name no roll.
  * *No dead end (checked against the supported operations).*
    * Between the roll and the settlement, the only operations that can reach the character are creatures' operations and turn edges.
    * Of the credited benefits' refusals (`rest._benefits`), those operations can bring about only Unconscious, by dropping the character to 0. A creature's hit condition (e.g. the Wolf's Prone) is no benefit refusal. Only the character's own weapon attack (Mastery) or Rage adds an active effect, and the gate refuses both.
    * Unconscious ends through the character's own recovery, which the gate admits: the turn's death save, Stable recovery and knockout recovery. The settlement then runs: credit first, then the offer. It leaves the creature's conditions in place.
    * Regressions: `tests/pipeline/rpg/test_persistent_rage_settlement_reachability.py`.
    * Death ends play for the character, and the mark goes with the sheet.
  * The GameMaster's signal is the scene's `rests` (`rest_anchors`, with `stopped_by` and `regain_waits`), under prompt contract `rpg_adjudication.md`:125-126: settle a `stopped_by` as soon as possible, even in combat.
  * A settlement step that refuses changes nothing, so the regain keeps waiting. An example is a credited segment whose benefits `_benefits` refuses because the character is Unconscious by then.
  * On the production rail (the pass service with `sequences=True`), the rest step pauses for an `"ask"` question even though it rolls no dice. A hidden roll's waiting regain settles without a pause. The turn preview has no decision source, so it shows the credit and never the regain.
* The turn preview (`preview_effects`) cannot contain the regain, since it is the player's later answer. So a Turn that rolls Initiative and then enters Rage with no use left refuses at preflight.

**Rests.** `rest._regained` resets the Relentless counter on finishing a Short or Long Rest, or on a credited Long Rest interruption. That interruption is a Short Rest's benefits under the Owner's fresh-hour ruling, which is preserved unchanged. It resets the Persistent counter only on finishing a Long Rest.

**Legacy state.** A sheet from before C20 has neither counter and reads as never used, since both features were refused until now. It has no hidden-Initiative preference either, which reads as "save for later". A counter stored in another shape refuses. An override on either feature, or on `play.damage_and_healing` where the ceiling is read, is reported as an override.

**Readings taken (ordinary SRD rules).**
* :315 "your Hit Points instead change": a success never reaches 0, so the holder never falls Unconscious and the Rage stands.
* :317 "each time you use this feature": a use is a save made, success or failure. Declining, or a route with no decision source, is no use.
* :317 the DC resets on a Short Rest's benefits, including a credited Long Rest interruption. :329 the regain returns only on finishing a Long Rest.
* :329 "regain all expended uses": with none expended, nothing is offered or spent.
* :315 "twice your Barbarian level" is the Barbarian class level, held under the Hit Point ceiling. A reduced maximum caps it.
* :315 "and don't die outright": massive damage, or an attack clause that kills at 0 Hit Points, is dying outright, with no save. An example of such a clause is the Gibbering Mouther's Bite (`monsters-A-Z.md`:7000, "The target dies if it is reduced to 0 Hit Points by this attack").

**Prerequisites (with evidence).**
* *Reaching a Barbarian 7, 11 or 15 sheet.* Gaining a level stops at Barbarian 3 (`advancement.py`, `REVIEWED_LEVELS`). The legitimate route to these levels is RPG setup's `accept_character`, which validates any class level up to 20 (`rpg_setup.py` `validate_candidate`). The published proofs create their Barbarian 11 and 15 this way.
* *Feral Instinct (Barbarian 7, `classes.md`:300) is executed.* Its typed Advantage is added in `checks._prepared` for every Initiative: the `initiative` operation and the encounter's `initiative_check`. It is certified by digest, so an override refuses. Surprise's Disadvantage cancels it to 1d20 by the existing rule. A binding where it is untyped keeps it a refused contributor by name, and a typed fact of another shape refuses.
* *`capability.py`.* The ceiling component is not pinned in an operation's governing set. Instead, the whole `play.damage_and_healing` record is certified by digest (`# shortcut:` in `rage.relentless_save`). C20's recertification found no governing set or fingerprint moved from C19.

**Proven, and where.**
* *On the published route* (the real app on the published-release store's copy):
  * setup of a real Barbarian 11 and 15;
  * Feral Instinct's Advantage;
  * a hidden hit asking Relentless at once, revealing nothing hidden (succeeded, failed, declined);
  * the Initiative regain, with its replay spending nothing;
  * declining, or a full counter, spending nothing;
  * the hidden-Initiative preference set at setup (set, absent, and a shown roll still asking);
  * the running-rest regain, credit first;
  * the Trampling Charge, shown and hidden.
* *On the pass service's sequence rail:*
  * The Relentless question, shown and hidden, pauses after the bite's recorded dice, and resumes and replays on the sequence dice.
  * The Persistent regain pauses when shown, both at the roll and at a rest's settlement, and never pauses when hidden.
* *Not yet:* CI, the final inventory, and a full-suite run on the final head.

**Adjacent finding: knockout recovery.** `lifecycle` knockout recovery would grant a Short Rest's benefits without these resets. It is unreachable for a legal character: only the acting character's own weapon attack applies `knock_out` (`attacks.py`:1517), self-targeting is refused (`attacks.py`:1067), creature routes never pass it, and production makes one sheet per story (`api/story_bootstrap.py`:228-231). It is not expanded here. When a second character can be knocked out, it should run the same typed Short Rest regains.

## C21: current status (13 December 2026)

This section supersedes earlier statements of the current binding and the
branch's local status. Earlier sections and their receipts stay as dated
records. It records evidence only. It activates nothing, closes no milestone
and closes no inventory row.

**Branch and binding.** The branch is `crd-15d/creature-uses-and-saves`,
based on `6ed68bdf` (the #249 merge). C21 was recorded and selected in
`ed964964`, and the inventory was bound to it in `0a6b14b5`. The C21 recording is
`review-15d-m1/recording-c21/README.md`, approved by Codex under the Owner's
standing delegation (`codex-approval-2026-12-13.md`, `approver_is_owner`
false).

| Item | Value |
| --- | --- |
| Selected successor | C21, `srd-5-2-1-corpus-8781d4e0-a3b-c21.json`, SHA-256 `53e9da06…5832` (C20 `a2977e16…b389` superseded by digest, its certification refused) |
| Representation schema | `5d-representation-schema-33` (lift `5d-lift-schema-32-to-33`) |
| Projection | `cb7617d4-474c-57bb-8582-445d6d544202` (`capability.CERTIFIED_RELEASE`) |
| Manifest | `15b-manifest-13`: only `begin_turn`'s fingerprint moved (`87e613c6…` → `56bb5622…`) |
| Adapter | `15b-d20-17` (Codex-confirmed bump for this branch's runtime behaviour; `-16` is the value published on `main`) |
| Prompt contract | `rpg_adjudication.md` v42 (creature rests and zero-HP auras, added in `cb544e8e`) |
| Inventory header | C21: `53e9da06…`, schema 33, projection `cb7617d4-…`, `15b-manifest-13`, `15b-d20-17` (`0a6b14b5`; see Inventory) |

**Which binding applies to what.**
* *New results.* Every result from this branch's runtime certifies as
  C21, `15b-manifest-13` and `15b-d20-17`, and a sequence's provenance says
  `d20_rules_system_adapter/15b-d20-17`. The adapter version is provenance
  only: no resume, replay or stored-record path compares it.
* *Recorded C21 evidence.* The approved recording keeps the value of its
  run. `recording-c21/recert/governing-components.json` labels
  `adapter: 15b-d20-16`. No recertification check reads that label, and the
  fingerprints and governing sets do not depend on it, so the report is not
  rerun or edited. The behaviour matrix does not read a version.
* *The inventory.* Its header and every proof bind C21, `15b-manifest-13`
  and `15b-d20-17`. The migration regenerated the header from `capability`
  and re-bound the carried proofs.

C21 adds five facts. Danger Sense gets an Advantage on Dexterity saves unless
the Barbarian is Incapacitated. `creature_regeneration`, new in schema 33,
types the Regeneration of the Troll, Troll Limb, Oni and Shield Guardian.

**What changed in play on this branch.**
* *Danger Sense* (`4307817d`) executes on C21. Its Incapacitated exclusion
  is applied, and an override or another typed shape refuses.
* *Creature limited uses* (`fa22acff`). A creature minted into an encounter
  starts with every printed use, none spent. A spent entry refuses before any
  die, and a Recharge d6 is kept in the record. Proved on the published route
  by `test_creature_uses_on_published_release.py`: Hell Hound Recharge, Vrock
  1/Day, and a hidden breath that reaches no public surface.
* *Trample.* The C20 workaround (`_no_uses_spent`) is removed (`39fac22d`).
  The Centaur's Trampling Charge proof now uses the creature as
  `start_encounter` mints it and checks that the charge spends its Recharge.
  On C21, Danger Sense no longer refuses a Dexterity-save Trample (Elephant,
  Mammoth, Gorgon) for a Barbarian 2+. The save is rolled with Advantage.
  This is witnessed at the adapter (`test_danger_sense.py`, Elephant) but not
  through a delivered Turn.
* *Creature rests* (`cb544e8e`, `8e49df81`). A rest names the creature in
  `subject`, with the creature's own `rest_anchors`. Recharge uses return on
  a Short or Long Rest, and X/Day uses on a Long Rest. Damage or Initiative
  stops only that creature's running rest. Nothing rests a creature by
  itself. The public label reads "A creature's Short/Long Rest", so the
  Writer does not narrate the character resting.
  * *Published route.* `test_creature_rest_on_published_release.py` passed
    all 5 tests in a focused run at `4ab2daf1`. Four of them are linked
    inventory proof.
  * *Separate test (not linked).*
    `test_a_refused_hidden_creature_rest_names_nothing_at_the_api` covers a
    hidden rest naming a creature no story holds, alone or beside the
    character's shown rest in either order. Through the turn route, the
    response, the public views and the Turn history give only the refusal's
    kind, and nothing is written. Shown, the same refusal names the creature.
* *Zero HP.*
  * Undead Fortitude executes for the Zombie and the Ogre Zombie, including
    the Radiant and Critical Hit exclusions.
  * Regeneration executes for all four creatures. A Troll or Troll Limb at 0
    falls Unconscious instead of dying. Acid or fire marks its next turn
    suppressed (`regeneration_suppressed`). At turn start it regains, or dies
    if suppressed.
  * `c5e1911c` validates the turn-start outcome before the Troll wakes or
    dies.
  * `46660ffc` keeps the Regeneration read (`below_minimum`) beside a
    creature's turn-start death save.
  * Regeneration is proved at the seams (`test_regeneration.py`), and for
    the Troll on the published route through delivered Turns with real turn
    edges (`042ab4b2`). Each case is read fresh from the store:
    * A Troll at 2 of its 94 Hit Points dropped to 0 lies Unconscious. At its
      own turn it regains 15 and wakes Prone (`remains_prone`).
    * A second Troll, untouched, goes from 2 to 17 and is not Prone.
    * A Troll dropped by a Hell Hound's fire bite is marked suppressed. At
      its turn it dies with no save, still Unconscious, and the mark clears.
  * `test_undead_fortitude_on_published_release.py` passed all 12 tests in a
    focused run at `042ab4b2`. Eleven are linked inventory proof: the
    Zombie cases and both Troll cases.
  * *Separate test (not linked).* The Vampire's refusal at 2 Hit Points is
    not linked, because the Vampire row is held.
  * The Troll Limb, Oni and Shield Guardian have no published-route
    witness.
* *Subclass gain levels* (`40a0b5d2`). Save, check and Armor Class
  contributors are held from their typed gain level (`grants.gained_by`).
  This removes the Devotion, Fiend, Champion and Hunter over-refusals that
  the C20 comparison recorded.
* *Auras on zero-HP saves* (`cb544e8e`, `40a0b5d2`). An ally's
  save-affecting aura now refuses before any die on a dying subject's
  turn-start death save, Relentless Rage and Undead Fortitude. A fall reads
  the aura's range from the map (`bystanders.fall_auras`). The aura's bonus
  itself is never executed; the save is refused or rolls.
* *GameMaster contract* (`docs/prompts/rpg_adjudication.md`, `cb544e8e`).
  The creature-rest step names its `subject`. `begin_turn` for a dying
  subject gives `auras_in_range`, and that field now also covers a hit whose
  damage can bring a zero-HP save. Range is the GameMaster's attestation
  except on a fall.
* *Hidden refusals* (`19f3111e`, AC6). Suppose a Turn has any hidden
  proposal and its adjudication fails after the proposals are read. The
  Turn then fails with the refusal's kind and only "the GameMaster's
  adjudication of this Turn could not be completed". The detail stays on the
  chained cause and in a warning log line. This applies to the whole Turn,
  shown proposals included. A failure before any proposal is read, or in a
  shown-only Turn, is raised unchanged. See `test_creature_rest_turn.py`
  (`test_a_mixed_turn_with_a_hidden_refusal_names_nothing_hidden` and its
  siblings).

**Milestone 1 findings on these paths.**
* The Troll and Zombie priority finding is executed.
* "External aura discovery omits the start-turn death save" is now a
  precise tested refusal, so the row stays open.
* The Defensive Tactics and Dark One's Own Luck guards now refuse only from
  their gain levels.
* Still silent: Dwarven Resilience, Shadowy Form, Heroic Rally, Heroic
  Inspiration and Stroke of Luck on saves, Orc and Goliath, and Dark One's
  Blessing. The other paths' priority findings (checks, attacks, falls,
  Initiative) were not re-compared.
* So the milestone 1 exit condition is not met. See
  `issue-15d-ac1-contributor-comparison.md`.

**Inventory (verified, `0a6b14b5`).** The C21 migration
(`review-15d-m1/recording-c21/inventory/`) ran once against the C20
baseline. `inventory.json` and its pins in `test_srd_inventory.py` were
committed together.
* *Evidence.* All 445 linked node IDs collected and passed (`not passed {}`).
  The run wrote 5,803 rows.
* *Stale control.* It failed as expected (`ok False`, 97 errors).
* *Credited.* Six rows moved `open` → `guarded_refusal`, each with a
  transition: Danger Sense, Zombie, Ogre Zombie, Oni, Dark One's Own Luck
  and Defensive Tactics. That takes the guarded rows from 25 to 31.
* *Partial, still open.* Seven rows link proof for the clauses that execute.
  Each note ends with what is still open:
  * Troll: Loathsome Limbs;
  * Troll Limb: Troll Spawn;
  * Shield Guardian: Bound and Spell Storing;
  * limited usage: the Cloaker's rest Recharge;
  * Aura of Protection: the holder's own other saves;
  * Aura of Devotion: no witness isolates the aura;
  * Defy Death: its hold is reached through Indomitable first.
* *Held, still open.* Heroic Rally and the Vampire's traits, with no proof.
* *Nothing closed.* No row is `playable` or otherwise closed.

Linked tests are the 445 inventory proofs. The focused module runs above
are separate evidence, and each one names the tests it adds that are not
linked.

**Version bump (13 December 2026).** Codex confirmed both version gaps
recorded earlier on this branch. The adapter moves to `15b-d20-17`, under
the precedent in "Adapter version" below. The prompt moves to v42 by
prepending its entry to the version line, with the contract text unchanged.
* *Active pins moved.* `test_bounded_checks.py`,
  `test_order_bonus_turn.py` and `test_roll_source_turn.py`.
* *Unchanged.* Test names and node IDs, and every fingerprint.
* *Test run.* Those three files with `test_certification.py` reported
  `442 passed`. That is focused diagnostics only.
* *No code pin for the prompt.* The prompt version has none in `src/` or
  `tests/`.

**Not claimed.**
* Full AC1 (checks, attacks, falls and Initiative not compared).
* The aura's bonus.
* A delivered-Turn witness for a Dexterity-save Trample, and for
  Regeneration on the Troll Limb, Oni and Shield Guardian.
* Activation, milestone 1 completion and Owner acceptance.

## C23 current status (14 December 2026)

This section supersedes, where they differ, the C21 status above and earlier
statements of what play refuses, including the `unprinted` Initiative row
under "Review correction (6 December 2026)". For each contributor's guard
and probe, see `issue-15d-ac1-contributor-comparison.md` (its M1, C22 and
C23 sections). It describes the code, tests and prompt as read
on 14 December 2026. It closes no milestone or inventory row and activates
nothing.

**Binding.** C23 (`srd-5-2-1-corpus-8781d4e0-a3b-c23.json`,
`feef6b38…224c`, schema 35, projection `4e35ede4-…`) is recorded and
selected, and `capability.CERTIFIED_RELEASE` names it. C22 is kept byte for
byte as its predecessor. Codex approved C23 under the Owner's standing
delegation; the Owner did not approve it personally
(`review-15d-m1/recording-c23/`). C23 types 11 facts on 8 components:
Retaliation, Halfling Luck, Heroic Inspiration, the one-die reroll limit, the
Unarmed Strike and Gift of the Depths' Swim Speed. The executable operations
are re-pinned under the unpublished `15b-manifest-14`. `ADAPTER_VERSION` is
`15b-d20-18`, superseding the 13 December `15b-d20-17` record above. `-18`
covers every play change in this unpublished PR, including those made after
it was set; it does not move again before publication. The adjudication
prompt is v45.

**Inventory.** `inventory.json` binds C23 (schema 35, `15b-d20-18`,
`15b-manifest-14`), written by the M1 contributor migration
(`review-15d-m1/m1-contributors/inventory/`) and committed at `31bb5c8b`
with its pins in `test_srd_inventory.py`. All 863 linked cases passed on
`2063d49e`, and the stale C21 control was rejected with 201 errors
(`.claude-pr/inv22-scratch/codex-c23.log`). The inventory holds 5803 rows:
85 `guarded_refusal` (31 → 85, 54 credited) and 5718 `open`. No row is
`playable` and none closes. C22 was recorded and selected in its turn; only
its inventory write was not run, so the migration goes from C21 straight to
C23.

**Owner decisions.**
* Retaliation, choice A (14 December 2026): it is offered to the Sojourner
  after qualifying damage and never taken for them.
* The GameMaster determines when the source exceptionally stays hidden as the
  character strikes back (`source_remains_hidden`, Disadvantage).
* Ambushes and plot information are preserved: the question is anonymous.
  It may indicate proximity (the damage came from within 5 feet), but it
  hides the source's identity and plot facts (no creature, entry, damage or
  number), and an untriggered offer leaves only a hidden record.
* Find Steed, D2 a (5 December 2026): an unridden steed whose creator is
  capable shares its creator's count, and the printed Ties rule orders the
  tie. The ridden (controlled mount) and Incapacitated (immediately after
  its creator, acting independently) branches are the source's, kept beside
  D2 a; reading the Incapacitated branch as governing when both hold is an
  engineering reading.

**Engineering readings, not Owner decisions.** These need no Owner approval.
* *Codex's:* Luck rerolls a 1 on either d20 under
  Advantage or Disadvantage; after a reroll only that same die may be
  rerolled again; damage absorbed by Temporary Hit Points still triggers
  Retaliation; a hidden roll takes Luck (free, never worse).
* *Heroic Inspiration on a hidden roll* is saved unless the holder's standing
  preference, set when Resourceful is gained, rerolls a natural 1. This
  applies the Owner's standing hidden-roll preference guidance
  (`rerolls.py`).
* *`unseen_by_source`* (Advantage when the source can't see the character)
  and Blinded's Disadvantage on the Retaliation attack apply the typed
  combat rules.

**What plays now.**
* *Halfling Luck and Heroic Inspiration* execute as post-roll rerolls in the
  shared dice path (`rerolls.py`) where C23 types them. A shown roll asks; a
  hidden roll never asks. A Halfling's D20 Tests, Initiative included, no
  longer refuse for Luck.
* *Brave* refuses by name, before any die, only a save to avoid the
  Frightened condition. The Halfling's other saves roll.
* *Retaliation* (`retaliation.py`). When a creature's attack or save effect
  can damage the character from within 5 feet while their Reaction is
  unspent, the GameMaster offers it as `weapon_attack` proposals: one per
  melee weapon in hand and one Unarmed Strike Damage option. Code checks the
  offer before any die, and the player chooses after qualifying damage. A
  hidden roll no longer holds a Berserker 10+. Still held before any die: an
  Unarmed Strike's Grapple or Shove (on C28 and later, typed and added by
  the engine; see "Retaliation offers within the Turn bound"), a creature's Opportunity Attack on the
  moving character, a committed move's own effect (`follows_move`), and any
  creature damage that does not carry the offer.
* *Orc Relentless Endurance* is not refused on all damage. Damage to an Orc
  above 0 Hit Points refuses before any die only when:
  * its most, less Temporary Hit Points, could drop the Orc to 0;
  * the route does not know its most (a character's weapon attack, a damage
    term with runtime addends);
  * an earlier operation of the same Turn can already damage it
    (`adapter.relentless_targets`), which over-refuses some Multiattacks.

  Damage that can never drop it rolls. An actual drop to 0 still refuses at
  the seam.
* *Initiative, all 336 profiles* (`test_printed_initiative.py`):
  * 332 print a modifier.
    `test_every_printed_profile_rolls_its_printed_modifier_through_the_adapter`
    enters each, at encounter start and on joining, through the production
    `resolve_roll` with scripted dice. It asserts one d20, a total of the
    face plus exactly the printed modifier, and no refusal. The 8 sunlight
    profiles enter with the GameMaster's shade determination. The Avatar of
    Death enters as a continuing creature, because its Hit Points are its
    summoner's and it cannot be a newcomer.
  * 4 print none (Animated Object, Otherworldly Steed, Giant Insect, Draconic
    Spirit) and are never rolled. A narrated newcomer refuses on Hit Points
    its stat block does not print as a number. A stored instance with no
    recorded origin refuses on the missing entry.
* *Created creatures* (`created_turns.py`): placement, not creation. A stored
  creature is placed on its creator's count, with no die of its own, only
  when all of these hold:
  * its recorded origin is the spell whose stat block it is;
  * that spell types one placement on the recorded component;
  * its creator is recorded and it is not dismissed;
  * any sustaining effect its origin records is still on its creator.

  Animated objects, giant insects and draconic spirits act immediately after
  their creator. Other placements (an item's, a trait's, Simulacrum's, a
  split ooze's) refuse. Casting these spells, or creating a creature with its
  origin, is not executed in play: placement applies only to a creature
  already stored with that origin.
* *Find Steed's steed.*
  * Its creator is Incapacitated: it acts immediately after its creator.
  * Otherwise the GameMaster states `riding`. Unridden, it shares its
    creator's count and the tie order settles the tie (D2 a). Ridden, it refuses,
    because controlled-mount movement is not executed. Unstated, duplicate
    or misplaced riding also refuses.
  * The same check runs at each `begin_turn`, so a steed mounted, or whose
    creator recovered, since it entered gets no turn silently.
  * Not executed: reordering a steed already in the order when its creator
    gains or loses the Incapacitated condition. When an earlier operation of
    the same Turn could Incapacitate the creator, the placement refuses.
* *Gift of the Depths.* C23 types its Swim Speed. `test_gift_of_the_depths`
  runs on C23, with C22 as a pinned historical control.

**Still held, unchanged by C23 (examples, not a complete list).** Other
rerolls and replacements (Indomitable, Stroke of Luck); feature Reactions
other than Retaliation (Cutting Words for a Lore Bard 3, Storm's Thunder, the
missile Gloves); Dark One's Blessing on every Fiend Warlock 3+ weapon attack;
all damage to a Goliath with Stone Giant or no recorded ancestry; and the
other M1 guards (Sneak Attack, Thief's Reflexes, Remarkable Athlete, Heroic
Rally, Slow Fall, the Ring of Feather Falling and more). Heroic Warrior stays
silent: a Champion 10's turn begins without the Heroic Inspiration it may
give itself, though a held one now rerolls. The comparison document lists
each.

**Not claimed.** Row closures, CI or full gates, publication, activation,
milestone 1 completion and Owner acceptance.

## C24 current status (16 December 2026)

This supersedes the C23 status above where they differ, including its
"Still held" list and its statement that `15b-d20-18` would not move again.
It closes no milestone or inventory row and activates nothing. For each
contributor's guard and probe, see the "C24 batch" section of
`issue-15d-ac1-contributor-comparison.md`.

**Binding.** C24 is recorded and selected
(`srd-5-2-1-corpus-8781d4e0-a3b-c24.json`, `b7216657…acdb`, schema 36,
projection `6f4cce5b-dca9-5dca-bdc3-9dc9c64a0d57`). C23 (`feef6b38…224c`)
is superseded by digest and kept byte for byte. Codex approved C24 under the
Owner's standing delegation for recordings of verified SRD data; the Owner
did not approve it personally
(`review-15d-m1/recording-c24/codex-approval-2026-12-16.md`).
`capability.CERTIFIED_RELEASE` names C24, with `15b-d20-19` /
`15b-manifest-15` (`-18`/`-14` are on `main`). Two governing sets grow with
the code: `begin_turn` (Bloodied and the Hit Point ceiling, for Heroic
Rally) and `weapon_attack` (no stacking of Temporary Hit Points, for Dark
One's Blessing).

**Inventory.** `inventory.json` binds C24, written by the C24 migration
(`review-15d-m1/m1-combat-contributors/inventory/`) with its pins in
`test_srd_inventory.py`. The write ran all 1020 linked IDs (all passed) and
rejected the stale C23 control. A refresh then updated the Orc, Heroic
Warrior, Thaumaturge and Magician notes and links for the hidden-roll
preferences and the Order role checks, changing no disposition. It holds
5803 rows: 86 `guarded_refusal` (85 → 86, Heroic Warrior) and 5717 `open`.
No row is `playable`. C24 adds and retires no identity.

**What C24 delivers (9 components, 12 facts).** Executed means a witnessed
result in the named path; rows stay open.

| Component | Executed | Still guarded or open |
| --- | --- | --- |
| `classes.fighter.champion.remarkable_athlete/remarkable_athlete` (Fighter 3) | Advantage on Initiative | Athletics masked by Tactical Mind (M2); the critical-hit move masked by Improved Critical |
| `classes.fighter.champion.heroic_warrior/heroic_warrior` (Fighter 10) | Turn start in a tracked encounter without Heroic Inspiration: shown, asked (gain or decline); hidden, never asked, the stored `heroic_warrior_hidden_turn` decides (absent: gained; `decline`: not). Persisted; a later roll in the Turn can spend it | A dying Champion 10 refuses before the death save |
| `classes.fighter.champion.survivor/heroic_rally` (Fighter 18) | Bloodied at 1+ HP: regain 5 + Constitution modifier at turn start, capped at the maximum, in preview and Turn | Changed Bloodied or ceiling rule refuses |
| `classes.cleric.divine_order/thaumaturge`, `classes.druid.primal_order/magician` | + max(1, Wisdom modifier) on Intelligence (Arcana, Religion / Nature) when the role is proven: one extra cantrip, cited as the role's, a level-0 `cantrip_known` on the class's bound spell list | Neither role: `MISSING_STATE`; both, off-list, levelled or two cited: `INVALID_SELECTION`; no bound list: `MISSING_AUTHORITY`; an override of the class: `INCOMPATIBLE_CERTIFICATION` |
| `classes.monk.slow_fall/slow_fall` (Monk 4) | Outside a tracked encounter: Reaction asked; 5 × Monk level off before Resistance; 0 damage, no Prone | In a tracked encounter, or with no decision source: refused by name |
| `magic_items.ring_of_feather_falling/ring_of_feather_falling` | Worn and attuned, fall ≤ 60 ft: no damage, lands standing | Deeper falls (multi-round descent, #211) |
| `character_origins.orc/relentless_endurance` | Drop to 0, not killed outright, use left, on a creature's attack on the acting Orc and on falls: shown, asked; hidden, the stored `relentless_endurance_hidden_drop` decides (absent: saved; `use`: 1 HP). Once per Long Rest; with Relentless Rage, Rage first | Routes that cannot ask that player (another character's weapon attack; a non-acting Orc) keep the `most` refusal. Save-effect route has no linked witness |
| `classes.warlock.fiend_patron.dark_ones_blessing/dark_ones_blessing` (Warlock 3) | The holder's own weapon-attack hit that drops a creature the GameMaster names an enemy: Charisma modifier + Warlock level (min 1) Temporary Hit Points; larger kept; a different source is the player's choice when shown | Lethal hit with `target_is_enemy` unstated: `MISSING_STATE`. The 10-foot bystander clause: refused by name (no field states who stands within 10 ft) |

Also from the C24 runtime guards (no new authority): Sneak Attack refuses
only Finesse or Ranged attacks; Goliath attacks refuse only Fire, Frost, Hill
or no recorded ancestry; Creature Evasion executes; several creature traits
(Multiple Heads, Death Burst, Absorption below the maximum, Aura of
Authority, start-turn auras and triggers, Freeze, Aversion to Fire) moved
from silent to guarded. A dying Paladin's own aura is inactive, so its death
save rolls.

**Delivered-Turn witnesses (orchestrator).** Champion (`test_champion_turn.py`:
Heroic Warrior asked, persisted, stale resubmit and replayed resume refused;
Thaumaturge bonus), falls (`test_falls_c24_turn.py`: Slow Fall and the Ring),
Orc (`test_relentless_endurance_c24_turn.py`: used, declined, spent), Fiend
(`test_fiend_turn.py`: gain persists after reload, choice of held source,
rollback, no double grant) and `test_m1_contributor_turns.py` (Heroic Rally
now heals; Sneak Attack with a Finesse dagger refuses by name).

**Hidden-roll preferences.** `heroic_warrior_hidden_turn` and
`relentless_endurance_hidden_drop` are set where their feature is gained
(setup, or the level that gains it) through the setup and sheet services,
API and UI; `heroic_inspiration_hidden_reroll` (spending on a hidden natural
1) is now also offered at Champion 10. A hidden roll never asks. Absent =
gain for Heroic Warrior applies the Owner's standing hidden-roll guidance as
relayed (ADR-015b); it is an engineering reading, not a personal Owner
decision. Witnesses: `test_hidden_acquisition_preferences.py`,
`test_setup_hidden_acquisition_preferences.py`,
`test_hidden_heroic_warrior_turn.py`,
`test_hidden_relentless_endurance_turn.py`. The linked
`test_a_hidden_begin_turn_refuses_rather_than_reveal_the_offer` keeps its
node ID; it now asserts the gain.

**Playtest boundaries.**
* Champion features are reachable by setup only: advancement reviews
  Fighter 2 and 5, not 3, 10 or 18. The level-gain preference offers are
  wired and tested beneath that refusal, unlinked.
* An Order role is proven only by a cantrip cited as the role's. Neither
  the setup writer nor the prompt asks the GameMaster to cite it, so a
  Thaumaturge recorded under `classes.cleric` refuses those checks
  `MISSING_STATE`, with no repair route.
* Slow Fall plays only outside a tracked encounter; the Ring only to 60 ft.
* Relentless Endurance plays only on routes that can ask the Orc's player,
  or on hidden drops by the stored preference.
* Hidden-roll preferences are set at gain only (no standing editor).
* Superseded, kept as dated text: the C23 section's "held" or "silent"
  statements for Dark One's Blessing, Remarkable Athlete, Heroic Rally,
  Slow Fall, the Ring and Heroic Warrior; and, for AC2, "Milestone 1
  status" ("every other field is untouched", "subclass gain-level …
  validation") and the "AC2 fields not started" list under "Player sheet
  repair and gaining a level" (Hit Point Dice, multiclass pooling and
  subclass gain level are now judged; see `review-15d-m1/m1-ac2/README.md`).

**Residuals for the next batch.**
* Dark One's Blessing bystander clause (needs a GameMaster fact: holders
  within 10 ft and enmity; prompt contract change).
* Slow Fall in a tracked encounter (the mover's Reaction read and spent with
  the fall); Ring falls deeper than 60 ft (#211).
* Relentless Endurance on routes that cannot ask (over-refusal).
* Order role: the setup writer and prompt citing the role, and a repair
  route for existing sheets. Class cantrips are not checked against the
  class list (AC2). A cantrip both known from the class and cited for the
  role is accepted (player-favorable). Any override of the Cleric or Druid
  record refuses the bonus (conservative over-refusal).
* Priority findings still bare `open` (partial):
  * Aura of Devotion: no witness isolates it;
  * Aura of Protection: its bonus is not executed;
  * the Troll's traits: Regeneration executes, the rest of the row is
    partial;
  * Heroic Inspiration's other gains: the GameMaster's award and
    Resourceful.

  The other 19 priority rows are `guarded_refusal`. The Sneak Attack,
  Stroke of Luck, Thief's Reflexes, Goliath ancestry and Defensive Tactics
  rows still refuse their applicable cases. The rest execute where the row
  notes say.
* AC1 findings kept open: start-turn and Aura of Authority holders outside
  an encounter (only the Turn's subjects are seen; in an encounter the
  roster is read and the GameMaster states range); Bound and Confer Fire Resistance; Gift of the Protectors
  for other named creatures; Multiple Heads below the maximum and Death
  Burst under character treatment (over-holds); Greater Magic Resistance on
  nonmagical effects (over-hold); falls bypass the prose preflight.
* Not typed in C24, precise refusals kept: Stroke of Luck, Thief's
  Reflexes, Goliath Stone's Endurance and Storm's Thunder reactions, Sneak
  Attack's extra damage, Hunter 7/15, Aura of Protection/Courage bonuses.
* AC2 dependencies: species senses, size and languages, and character
  condition immunities are typed in neither C23 nor C24; an established sheet
  missing a subclass has no picker.
* Unwitnessed clauses: Orc save-effect route; Blessing on a Graze,
  Opportunity Attack, Retaliation or Cleave; Goliath Storm, Frost, Hill and
  none (code only); Heroic Warrior re-offer on a later turn.

**Evidence (focused diagnostics).**
* Inventory: the migration's linked run (1020 passed,
  `review-15d-m1/m1-combat-contributors/inventory/README.md`), plus the
  refreshed rows' linked IDs.
* Focused suites on the C24 binding: Champion and Order, Orc and the
  preferences, the delivered Turns (Champion, Orc, falls, Fiend, Order,
  both hidden preferences), M1 contributor Turns, the AC1 comparison, the
  inventory checks other than the full linked-evidence check (which the
  migration ran) and AC2 derived legality all pass. Details are in
  `.claude-pr/c24-scratch/docs.md` and the peer notes beside it.
* Frontend: 244 of 244 tests pass on Node 22.24.0.

**Not claimed.** Row closures, M1 completion, CI or full gates (full suite,
coverage, pip-audit, detect-secrets), Codex review, publication, activation
and Owner acceptance.

## M1 protections integration (17 December 2026; `crd-15d/m1-protections`)

This supersedes the C24 status above where they differ; that section is kept
as dated text. Its "`-18`/`-14` are on `main`" is now `-19`/`-15` (#252,
`fdf3e992`). Nothing here is published or activated, and no row closes.
Evidence index: `review-15d-m1/m1-protections/README.md`.

**Binding.** Still the selected C24 (schema 36, projection
`6f4cce5b-dca9-5dca-bdc3-9dc9c64a0d57`); `CERTIFIED_RELEASE` is unchanged.
Adapter `15b-d20-20`, manifest `15b-manifest-16`. Two governing sets grow
with the code: `creature_attack` and `creature_save_effect` now govern
`play.damage_and_healing/no_stacking_temporary`, because both now grant Dark
One's Blessing to a bystander holder. No other fingerprint moved
(`review-15d-m1/m1-protections/recert/`).

**Combat (`review-15d-m1/m1-fall-drop/README.md`).**
* Dark One's Blessing's bystander clause executes on a weapon attack, a
  creature attack and a creature save effect, from the GameMaster's
  `enemies_within_10_feet` (prompt contract v46), and on a Retaliation.
  Unstated where another's drop is possible, the operation refuses before
  any die, naming nobody. Each named holder other than the reducer is
  certified for the operation under its own binding (`fiend.refuse_before`):
  a holder whose binding changes the no-stacking rule refuses
  `INCOMPATIBLE_CERTIFICATION` before any die; one stated out of range is
  not read.
* A fall's damage runs the creature-damage preflight before its die
  (Gift of the Protectors, a condition's or active effect's damage
  response, Relentless Rage and Orc readiness). This closes the C24
  residual "falls bypass the prose preflight" for the Turn's character.
* Slow Fall in a tracked encounter still refuses, now before the fall's
  die.

**Sheets and setup (`review-15d-m1/m1-ac2/README.md` batch 2 and "Later on
this branch"; `review-15d-m1/m1-origin-setup/README.md`).**
* Invented grants from a source that types none are named and removable.
* `advance` runs the whole revision gate before any die.
* Missing origin choices (Draconic Ancestry, Elven Lineage, Fiendish
  Legacy) are named. On an existing sheet the player picks one through
  sheet repair (preview, confirm, reload). At GM-led setup the Sojourner
  picks one on the setup screen (`POST /{story_id}/rpg/setup/origin-choice`,
  `RpgSetupPanel`); the pick becomes a new candidate revision, and Accept
  stores it. ADR-015c records the operation. The setup writer prompt (v2)
  records a choice only as the Sojourner states it.
* A pick replaces an incompatible origin grant only with the player's
  confirmation: it removes a recorded species entry that only the pick makes
  wrong (Cold Resistance when Red is picked; an Elf's 30 ft. when Wood Elf
  is), listed in the preview or the candidate's notes and written only on
  confirmation or Accept. Nothing is inferred from a recorded effect. This
  is an engineering reading surfaced for review, not an Owner Decision.
* The Divine/Primal Order role is judged at setup and on existing sheets by
  the readers play uses (`pipeline/rpg/order_roles.py`). Neither role,
  both, an off-list role cantrip or two citing cantrips are named; a
  cantrip cited to the class proves no role. An existing sheet offers the
  role through repair, and a class-cited cantrip off the class's list is
  named and replaceable. The revision gate refuses only a new Order fault.
  This replaces the C24 residual "Order role: the setup writer and prompt
  citing the role, and a repair route for existing sheets" and the
  playtest boundary "with no repair route".

**Inventory.** The refresh tool and its data are in
`review-15d-m1/m1-protections/inventory/`. They rebind every proof to
`-20`/`-16`. The no-stacking row's certificate inputs become `creature_attack`,
`creature_save_effect` and `weapon_attack`. Four notes and their links are
updated: Dark One's Blessing, Slow Fall, fall damage, and Gift of the
Protectors (still partial). No disposition changes (86 `guarded_refusal`,
5717 `open`). The Dark One's Blessing row includes seven holder-binding
IDs (declared injected controls). The final evidence run linked 1113 IDs,
ran the 296 affected ones with none failing and wrote 5803 rows
(`.claude-pr/c25-scratch/proof-write.log`); the other 817 links are
carried, not rerun.

**Boundary surfaced.** A Sojourner's fall has no manifest certificate. Its
shared rules are fact-shape checked, and its features are certified per
subject. Certifying the move with an operation needs an Owner decision.

**Residuals.** These are carried from the C24 status, less the closed
bystander clause, fall preflight and Order-role routes:
* a non-acting holder's keep-or-take: no route asks that player, so the
  operation refuses before any die; no default has been decided;
* the 10-foot statement is the GameMaster's and is not cross-checked
  against the map (#211);
* Slow Fall in a tracked encounter (refused before the die);
* the opportunity-trigger move has no delivered-Turn witness of the fall
  guard;
* the generic fall-refusal wording;
* a level gain reaching the Order revision gate has no database witness
  (the fixtures stop earlier at `level_history`);
* an established sheet missing a subclass has no picker.

**Evidence (focused diagnostics).** The runs listed in the three READMEs
above. In integration: `frontend/src/api/schema.ts` regenerated from
`dump_openapi_schema` through `openapi-typescript`; the frontend suite on
Node 22, 250 passed; the API, GM-led setup (including remote access) and
sheet-route tests, 85 passed.

**Not claimed.** Row closures, M1 completion, CI or full gates, Codex
review, publication, activation and Owner acceptance.

## M1 playtest readiness (18 December 2026; `crd-15d/m1-playtest-readiness`)

This section supersedes the two above where they differ. Its binding,
inventory counts, aura and Heroic Inspiration statements are in turn
superseded by "M1 status on C25 (19 December 2026)" and "M1 current status
(integrated, 19 December 2026)".

**Evidence baseline.** `6512ce5c` (#253 merged) plus this batch, as
delivered in its PR. Results named below are focused diagnostics, run by
each slice while the batch was integrated. They are not the PR's CI, which
is the integrated evidence, and nothing here anticipates its result.

Evidence index and exit matrix: `review-15d-m1/m1-playtest/README.md`.

**Binding.** Still the selected C24; `CERTIFIED_RELEASE` is unchanged.
* The batch moves to adapter `15b-d20-21` and manifest `15b-manifest-17`
  (`review-15d-m1/m1-playtest-cert/`).
* The certification recheck reports that no executable operation's
  governing set moved from `6512ce5c`.

**What the batch adds.**

*Combat* (`review-15d-m1/m1-playtest-combat/`):
* Aura of Devotion is isolated: a save refusal names every relevant
  contributor.
* A no-save Charmed or Frightened rider on an immune holder, or on a
  covered ally, is refused before any die. This covers Aura of Devotion,
  Aura of Courage and Mindless Rage; before, each was applied silently.
* Aura of Protection has a witness for the holder's own save.
* Loathsome Limbs is guarded by a Slashing cap, and the cap over-holds.
* Superior Defense (Monk 18) was silent; it is now refused at an eligible
  turn start.

*Bystanders* (`review-15d-m1/m1-playtest-bystanders/`):
* Bound and Confer Fire Resistance are refused before any die on weapon
  attacks, creature attacks and creature save effects, from the
  GameMaster's `auras_in_range`. `docs/prompts/rpg_adjudication.md` moves
  to v47.
* A damaging fall within 60 ft of a living Shield Guardian is refused before
  the fall's die, on both move paths.
* A Warlock 3+ with no subclass, or a foreign one, counts as a possible Dark
  One's Blessing bystander.

*AC1* (`issue-15d-ac1-contributor-comparison.md`, "M1 AC1 reconciliation
after peer integrations"):
* 94 rows, 326 cases. No applicable case is silent.
* Four over-holds are recorded, each with a finding and an owner.
* The comparison with the shared-damage and priority-defense files: 270
  passed (focused diagnostic).

*Falls* (`review-15d-m1/m1-playtest-falls/`):
* Slow Fall executes in a tracked encounter, spending the mover's actual
  Reaction.
* The opportunity-trigger move has a delivered-Turn witness of the fall
  guard.

*Fall certification* (`review-15d-m1/m1-playtest-cert/`):
* A fall is certified by pinned component sets (`capability.FALL_RULES`),
  adapter-owned, under no new manifest operation.
* This replaces the Owner decision that "M1 protections integration"
  listed as needed. That README surfaces it as an engineering reading for
  review.

*Sheets* (`review-15d-m1/m1-playtest-sheet/`):
* A legacy sheet missing a subclass picks one through sheet repair.
* A class feature recorded as a subclass is named.
* The Order gate is witnessed on a real level gain.
* Play refuses a subclass feature whose holding is unknown, pointing to
  repair.

*Crosswalk defenses* (`review-15d-m1/m1-priority-defenses/`):
* The production move pricer dropped the character's holdings. That is
  fixed, so armor changed between moves now reprices live.
* Delivered-Turn witnesses now cover:
  * Shadowy Form's light and Psychic/Radiant exceptions;
  * Defensive Tactics;
  * Goliath ancestries;
  * Monk 2 Unarmored Defense;
  * Stroke of Luck.

*Playtest* (`tests/ingestion/mechanical/test_m1_playtest_on_published_release.py`;
1 passed as a focused diagnostic). It plays the issue's M1 Owner playtest
path through HTTP on a temporary published C24 store:
* Create, refusing an inconsistent and then an invented sheet at Accept.
* Start a fight with the Archmage, which the pre-correction roster refused.
* A formerly silent Poison defense.
* Repair a grant and a maximum. Both are test-only seeded legacy sheets,
  because no product route makes a new sheet that needs repair.
* Advance to level 2. The stale `409` and the player-invalid `422` are
  kept apart, and Speed, Armor Class, resistances, proficiencies and Hit
  Points are read back through the play readers.

**Inventory.**
* At `6512ce5c`: 5803 rows (86 `guarded_refusal`, 5717 `open`), with proofs
  bound to `-20`/`-16`.
* The batch's refresh (`review-15d-m1/m1-playtest-inventory/`) rebinds to
  `-21`/`-17` and links the batch's witnesses.
* If the refresh's checks pass, three rows move from `open` to
  `guarded_refusal`: Aura of Devotion, Aura of Protection and the Troll.
  That gives 89 `guarded_refusal` and 5714 `open`. Those counts hold only
  once the refresh has run and passed.
* Heroic Inspiration stays `open`.

**Open against the M1 exit wording.**
* Refused, not executed. The auras need typed facts in a reviewed
  successor:
  * Aura of Devotion's Immunity;
  * Aura of Protection's bonus;
  * Loathsome Limbs, which also over-holds Slashing;
  * Superior Defense;
  * Bound and Confer Fire Resistance.
* Heroic Inspiration: the GameMaster's award has no route.
* Refused, not executed:
  * Goliath use or decline;
  * Stroke of Luck's replacement.
* Masked, not refused by their own rule:
  * Shadowy Form in Darkness;
  * Monk 3+ Unarmored Defense;
  * Remarkable Athlete's Athletics.
* Sheet repair on the player path serves only legacy sheets. Setup and the
  revision gate refuse every fault it repairs, so the playtest's repair
  steps use test-only seeding.
* No authorized store for live-GM play on C24, and no evidence of live
  prompts.

**Sibling notes.** Several slice notes record peer gaps as open that later
slices in this batch closed. This section and the AC1 reconciliation
supersede them:
* "falls do not call the check" (bystanders, combat);
* `not_probed` for Bound and Confer;
* `superior_defense` applicable-silent;
* the AC1 failures they observed mid-integration.

**Not claimed.** Row closures, the M1 exit, Owner acceptance, CI or full
gates, Codex review, publication and activation.

## The GameMaster's Heroic Inspiration award (local, `crd-15d/m1-inspiration-c25`)

Supersedes "the GameMaster's award has no route" in the sections above.
Mechanism, C25 need and shared files: `.claude-pr/m1-award-scratch/award.md`.

**Source.** `playing-the-game.md`:417-425 ("Your GM can give you Heroic
Inspiration for a variety of reasons"; Only One at a Time) and
`rules-glossary.md`:865-869 (a duplicate is lost unless given to a player
character who lacks it). The occasion is GameMaster latitude
(`play.d20_tests/gaining_heroic_inspiration`): no threshold, count or rate.

**Route.** The adjudication tool carries `heroic_inspiration_award {reason}`, set out in prompt v48 under "Awarding Heroic Inspiration".
- It has no recipient field, so the award always goes to the story's one character (ADR-015c), and extra fields are refused.
- It comes **after the Turn's operations**, in the Turn where it is earned, so it never costs an extra Turn.

`pipeline/rpg/inspiration` works in two steps:
- `check`, before any die, makes every refusal: an untyped award, another release, an override, the limit, or an unrecorded holding. On a refusal the Turn fails and nothing is written.
- `record`, after resolution, settles only the outcome, on the holding the Turn's own records left (`held_after`):
  - a same-Turn spend is followed by a **gained** award;
  - a same-Turn gain makes it **lost**;
  - it is never spent on the Turn's own dice.

The result is a code-owned record with no die. It is delivered as the Turn's last record, audited, applied and rolled back with the Turn:
- in a Turn with no roll (Experience Points beside it);
- beside rolls that resolve without a pause, a move interrupted for a Reaction included;
- after a fall the move adds: it is taken off before the fall, so the fall's reroll never spends it, and given again after the fall's record (`inspiration.given`).

It is refused, before any die, only beside a contest, whose audit is its participant ledger (Group 17).

The Writer gets fixed code text. Beside a hidden roll, that text does not tell gained from lost. The reason stays in the backend. The spend is unchanged (`rerolls.py`).

**Through a pause (ADR-015b status note, 2026-12-19).** The award no longer vanishes when the Turn pauses for the Sojourner (a reroll, keep-going, any decision or player die):
- The award waits on the sequence: `SequenceStart.award`, then `_Plan.award` in `plan_json`. That is the only place it is stored before delivery, and it is backend only.
- Delivery checkpoints give nothing.
- The final delivery (`_resume`, with `delivery.due` unset) gives it after the last operation:
  - certification is checked again;
  - the outcome is settled on the holding the undelivered operations leave;
  - it is applied with them;
  - one die-less audit row is written after the ledger's rows (`complete`), in the same transaction.
- It lands exactly once: the sequence's compare-and-swap completion and the transaction. A failed resume rolls it back, and the retry gives it once. A replay is refused.
- A fall that asks the Sojourner carries the award on its own sequence.
- Pre-existing, left as is: a Finesse pre-roll adjustment rebuilds the plan and drops its other optional fields (continuation, route choice, fall). The award is kept explicitly there.

**Authority.** The award executes only on the certified release, with no override, where the bound package types two things:
- the award on `gaining_heroic_inspiration`;
- the limit of one on `only_one_heroic_inspiration`.

Recorded C25 types the award as a field-less `heroic_inspiration_award` and keeps `gamemaster_latitude`.

Certification is the certification owner's `capability.certify_award`: the pinned pair `AWARD_RULES`, then the shared record-level override policy, where authentic S1 is accepted.
- **On C24's content the award refuses by name** (`missing_authority`).
- C25 published but not yet certified refuses (`incompatible_certification`).
- No operation's fingerprint moved from C24 to C25 (tested).

**Evidence:** `review-15d-m1/m1-c25-award/README.md`. These are focused diagnostics only, on recorded C25 as certified in `capability` (nothing patched on the positive paths; only the C24, before-certification and malformed negatives patch).

**On the owner's sheet (built in the same working tree).** `RpgSheetViewDTO` carries `heroic_inspiration` (held, not held, or null when unrecorded), the stored `heroic_inspiration_hidden_reroll` and `heroic_inspiration_preference_offered`. A character whose first Heroic Inspiration is a delivered GameMaster award is offered the existing hidden-roll preference through `POST /api/stories/{story_id}/rpg/sheet/heroic-inspiration-preference`:
- unset by default (save on hidden rolls), never set for the player, and never blocking play or advancement;
- Resourceful and Heroic Warrior choices made at setup or advancement stand, and the sheet refuses to change them;
- the view never carries the GameMaster's reason or the award's giver.

Evidence: `review-15d-m1/m1-c25-sheet/README.md`, with `tests/ingestion/mechanical/test_heroic_inspiration_sheet_on_published_release.py` (ownership, stale revision, reload, spent vs held, a second award, an award beside a roll, an existing Resourceful choice, the untyped award), `tests/services/dnd5e_state/test_heroic_inspiration_award_preference.py` and `frontend/src/RpgSheetPanel.heroicInspiration.test.tsx`. The holding is not on the visible-state panel.

**Row.** The C25 inventory migration (`review-15d-m1/m1-c25-inventory/README.md`) links the award and sheet witnesses on `play.d20_tests/gaining_heroic_inspiration`, `glossary.heroic_inspiration/heroic_inspiration` and `only_one_heroic_inspiration`. Its dry run moves `gaining_heroic_inspiration` from `open` to `guarded_refusal`; the glossary row stays `open` (giving a duplicate away has no route). The inventory is not yet written.

## M1 status on C25 (19 December 2026; `crd-15d/m1-inspiration-c25`)

*Dated.* Superseded by "M1 current status (integrated, 19 December 2026)"
below. In particular, by #255's merge and this batch:
* its four checklist items are fixed and ticked in #231;
* the inventory it calls "prepared but not written" is written on C25;
* the adapter in the working tree is `15b-d20-23`;
* the masked defenses now have seam witnesses.

This supersedes "Milestone 1 status" and "M1 playtest readiness (18 December
2026)" where they differ. It describes an uncommitted working tree on base
`fb8428f3` (#254 merged). Every result cited is a focused diagnostic from the
linked note, not CI, full gates or acceptance.

**Binding.** Recorded C25 is selected and certified in the worktree:
projection `bca371d8-c6cb-56de-a846-c5a08bf1e119`, oracle
`srd-5-2-1-corpus-8781d4e0-a3b-c25.json` (`f0bb90a4…d54c`), schema 37,
adapter `15b-d20-22`, manifest `15b-manifest-18`. C24 (`6f4cce5b-…`) is
superseded and refused on every executable operation. Codex approved the
recording under the Owner's standing delegation; the Owner did not approve it
personally. No operation or fall fingerprint moved; the award pin is
`e57636d0…52da`. Evidence: `review-15d-m1/recording-c25/README.md`,
`review-15d-m1/m1-c25-cert/README.md`.

**Integrated on C25.**
* The GameMaster's Heroic Inspiration award, including through a pause (the
  section above; `review-15d-m1/m1-c25-award/README.md`).
* The holding and the awarded character's hidden-roll preference on the
  owner's sheet (the section above; `review-15d-m1/m1-c25-sheet/README.md`).
* Aura of Protection, Aura Expansion, Aura of Courage, Aura of Devotion and
  Mindless Rage now execute where certified and typed in the recorded shape;
  otherwise they refuse by name before any die
  (`review-15d-m1/m1-c25-auras/README.md`; admission in
  `review-15d-m1/m1-c25-cert/README.md`).
* The four #254 regressions, below (`review-15d-m1/m1-c25-regressions/README.md`).
* The inventory and AC1 migration, prepared but not written: its dry run
  touches 18 rows, links 1412 IDs and gives 90 `guarded_refusal` and 5713
  `open` (`review-15d-m1/m1-c25-inventory/README.md`).

**Ledger exception, proposed for acceptance by merge.** The ADR-015b status
note of 2026-12-19 (proposed) amends the Final Audit Projection: when a paused
Turn's final delivery gives the award, it writes one die-less
`rpg_roll_audit` row after the ledger's rows, in the same transaction, with no
`RollEventPayload` behind it. While pending, the GameMaster's reason lives
only in `action_resolution_sequences.plan_json` (key `award`). There is no new
table, column, migration, event kind or owner. This is the Invariant 11
tradeoff the award note records; it takes effect only if the Owner accepts it
with the merge.

**Outstanding M1 checklist (GH #231, "Milestone 1 regression checklist").**
Each item has a fix and a regression test in this working tree. Each stays
open until both have merged and the evidence is linked.
- [ ] **Rage and unrelated saves** (PR #248). `saves.py` reads Rage
  preservation only while Rage has effects.
  `tests/pipeline/rpg/test_m1_c25_regressions.py::test_a_rage_override_never_blocks_a_wizards_save[no-condition|paralyzed]`;
  control `::test_a_rage_override_still_refuses_the_raging_barbarians_save`.
- [ ] **Resourceful after a Long Rest** (PR #251). `steps.py` resets the
  spend per operation; `sequence.py` binds fall reroll holders from the state
  the Turn's records left.
  `::test_a_long_rest_lets_a_later_operation_spend_heroic_inspiration_again`;
  controls `::test_a_short_rest_gives_no_heroic_inspiration_back` and
  `::test_one_operation_still_spends_heroic_inspiration_once`.
- [ ] **Heroic Rally** (PR #252). `champion.py` caps healing at the reduced
  maximum. `::test_heroic_rally_stops_at_the_reduced_maximum`; control
  `::test_heroic_rally_without_a_reduction_heals_in_full`.
- [ ] **Divine Order repair** (PR #253). `order_roles.py` lets the role's own
  cantrip stay. `::test_both_roles_recorded_may_keep_the_role_cantrip[thaumaturge|magician]`,
  `::test_two_cantrips_on_one_role_may_keep_either`,
  `tests/services/dnd5e_state/test_order_role_retained_cantrip.py::test_both_roles_recorded_keeps_guidance_through_the_sheet`;
  control `::test_a_cantrip_known_from_a_surviving_source_is_still_excluded`.

**Remaining limitations** (each recorded in the linked note).
* Award: a contest in the same Turn still refuses it; no delivered witness
  resumes a checkpointed interrupted move with an award pending, or delivers
  its later pause (`due`); on a fall's own sequence the neutral hidden wording
  looks only at that sequence's records; a duplicate is lost unasked
  (ADR-015c). (`m1-c25-award`)
* Sheet: with `reroll_natural_1` set, a hidden natural 1 spend shows "not
  held"; that note asks the Owner whether this is acceptable. A GameMaster-awarded
  character who later gains Heroic Warrior is offered the preference again at
  that level. The holding is not on the visible-state panel. (`m1-c25-sheet`)
* Auras: allegiance is the GameMaster's naming. One `auras_in_range` per
  operation, except that an area effect may now name a holder per target in
  `creature_save_effect.aura_coverage` (prompt v49); an attack whose list is
  asked about two or more other subjects still refuses. (`m1-c25-auras`,
  `m1-c25-cert`; integrated on `crd-15d/m1-integrated-play`, below.)

**Integrated saves and auras (`crd-15d/m1-integrated-play`, on `0f8a5830`).**
Working tree only; focused diagnostics, not CI or acceptance. Coordination:
`.claude-pr/m1-integrated-scratch/auras.md`.
* PR #255 review: an aura-covered death save recorded the face as its total
  (8 + 3 shown as 8). `RolledDeathSave.total` is now face + bonus. The audit
  row, the Writer (shown: 11; hidden: no number) and a resumed sequence
  record all carry 11. The raw roll and the natural 1/20 stay the face's.
  Before the fix, 6 of the new nodes fail; the uncovered control passes.
* A per-target `aura_coverage` covers only the targets it names. It is
  validated before any die: a known holder, only asked subjects, and not
  in both fields. A delivered breath on the character and a stored wolf
  shows the bonus and authority on the character's save only. The bare list
  for both savers still fails the Turn before any die.
* Sibling found: a holder that is itself one of the savers (a Paladin inside
  the breath) was left out of the question, so its allies' saves silently
  went without its aura. It is now asked about. Scope review: the initial
  saves against one `creature_save_effect` are simultaneous
  (`playing-the-game.md:1168`), so its coverage is read from the state before
  the effect, whichever order the targets are listed in; the effect's own
  damage cannot undo it. Refused by name before any die only when an earlier
  operation in the Turn could change the holder, or when a covered target's
  later zero-HP save (e.g. Undead Fortitude) needs a new read.
  (`m1-integrated-auras`)
* The roster admits no multi-target save effect that applies Charmed or
  Frightened. Per-target Immunity is therefore witnessed in `auras.cover`
  and `immunities` and on a one-target Roar through the service, not on a
  multi-target effect.
* `aura_coverage` refuses a creature holder or a repeated holder.
* Immunity provenance: an operation record now carries `aura_immunities` with
  the granting holder, whether it is suppressed, and the feature's
  `certify_template` digest. This applies whenever an executed Courage,
  Devotion or Mindless Rage Immunity covers an asked subject's existing or
  possible Charmed or Frightened.
* A paused death save's audit keeps per-die rows: the first die carries the
  aura's modifier, and the reroll die is bare, as for every reroll. The
  composed total lives on the sequence record.
* Regressions: no witness of a fall after a spend in one sequence, or of a
  delivered Turn with a Long Rest between two rolls; the class-cantrip repair
  offers still exclude every known cantrip. (`m1-c25-regressions`)
* Inventory: no row is playable; the final migration run is the Owner's.
* From "M1 playtest readiness", still open: Loathsome Limbs, Superior
  Defense, Bound and Confer Fire Resistance, Goliath use or decline and
  Stroke of Luck's replacement are refused, not executed; the three masked
  defenses; legacy-only sheet repair; no live-GM store or live prompt
  evidence.

**Superseded statements in sibling notes.**
* `review-15d-m1/m1-playtest/README.md` and "M1 playtest readiness":
  "Binding. Still the selected C24", adapter `-21`/manifest `-17`, the
  inventory counts 89/5714, "Heroic Inspiration: the GameMaster's award has
  no route", and Aura of Devotion's Immunity and Aura of Protection's bonus
  as "refused, not executed". C25 binds, the versions are `-22`/`-18`, the
  prepared counts are 90/5713, the award is routed, and both auras execute.
* `review-15d-m1/m1-c25-award/README.md`: "Visible holding and the hidden-roll
  preference … belong to the UI/DTO peer" is built
  (`m1-c25-sheet`). The three `test_aura_turns.py` neighbour failures were
  the aura fixture's; the aura note's later run of that file passes.
* `review-15d-m1/m1-c25-cert/README.md`, "Remaining": the 31
  `test_auras.py` fixture failures are fixed (`m1-c25-auras`: 182 passed);
  the inventory rebind to `-22`/`-18` is prepared (`m1-c25-inventory`).
* `review-15d-m1/recording-c25/README.md`, "Certification": "`auras.py`
  now checks release authority". The shipped reader dropped its per-reader
  release check; admission is `certify_template` per feature, and the release
  is certified once per operation (`m1-c25-cert`).
* `review-15d-m1/m1-c25-sheet/README.md`, "Gaps": "`c25_selected` patches
  `CERTIFIED_RELEASE` and `AWARD_FINGERPRINT` until certification lands".
  Certification has landed; `c25_selected` now asserts the certified values
  and patches nothing (`m1-c25-award`).
* `review-15d-m1/m1-c25-auras/README.md`: the `mypy` error at
  `service.py:1857` in the award block. The award note records a clean full
  `mypy src/` (379 files) after its last source edit.

**Not claimed.** Row closures, the M1 exit, Owner acceptance of the ledger
exception or of any milestone, CI or full gates, Codex review, the inventory
write, publication and activation.

## M1 current status (integrated, 19 December 2026; `crd-15d/m1-integrated-play`)

*Dated.* Merged as #256 (`5d2d3a96`). Superseded by "M1 current status
(damage reporting and hands-on play, 20 December 2026)" where they differ.

**What it describes.** Base `0f8a5830` (#255 merged) plus an uncommitted,
multi-slice working tree, the one M1 integration PR in preparation.
* Every result below is a focused diagnostic from the linked note, not CI,
  full gates, Codex review or acceptance.
* Slices ran while peers edited shared files, so each note names the tree it
  ran on. The PR's gates must be rerun on its final head.
* No new M2 family is delivered. The batch adds no fact and no operation.

### Binding, versions and inventory

* **Release.** Recorded C25, selected and certified (projection
  `bca371d8-c6cb-56de-a846-c5a08bf1e119`, oracle `…-c25.json`
  `f0bb90a4…d54c`, schema 37). Unchanged.
* **Versions.** Adapter `15b-d20-22` → `15b-d20-23` in the working tree,
  because runtime behaviour changed. Manifest `15b-manifest-18` is unchanged.
  The C25 recertification passed: no governing set and no operation, fall or
  award fingerprint moved (`review-15d-m1/m1-integrated-inventory/README.md`).
* **Inventory.** Written on C25 at `0f8a5830`: 5803 rows, 90
  `guarded_refusal`, 5713 `open`, 0 playable.
  * The integrated refresh is prepared, not written: 7 rows, 1438 linked IDs,
    rebound to `-23`, with no disposition change.
  * The Owner runs it (`review-15d-m1/m1-integrated-inventory/refresh.py`).
  * Until that write, `test_srd_inventory.py`'s committed-inventory check is
    expected to fail on the version.
* **M1 rows that link no proof:**
  * the 336 creature-profile rows, whose Initiative loop passes (121 passed
    on this tree);
  * 71 creation/advancement rows, not assessed row by row;
  * the Expertise rows;
  * the new capstone, Writer-view and Expertise-guard tests.

### #231 Milestone 1 regression checklist: fixed in #255

Ticked in #231's "Milestone 1 regression checklist", with evidence in
`review-15d-m1/m1-c25-regressions/README.md` (tests in
`tests/pipeline/rpg/test_m1_c25_regressions.py` unless named).
- [x] **Rage and unrelated saves** (PR #248):
  `::test_a_rage_override_never_blocks_a_wizards_save[*]`; control
  `::test_a_rage_override_still_refuses_the_raging_barbarians_save`.
- [x] **Resourceful after a Long Rest** (PR #251):
  `::test_a_long_rest_lets_a_later_operation_spend_heroic_inspiration_again`;
  controls `::test_a_short_rest_gives_no_heroic_inspiration_back`,
  `::test_one_operation_still_spends_heroic_inspiration_once`.
- [x] **Heroic Rally** (PR #252): `::test_heroic_rally_stops_at_the_reduced_maximum`;
  control `::test_heroic_rally_without_a_reduction_heals_in_full`.
- [x] **Divine Order repair** (PR #253):
  `::test_both_roles_recorded_may_keep_the_role_cantrip[*]`,
  `::test_two_cantrips_on_one_role_may_keep_either`,
  `tests/services/dnd5e_state/test_order_role_retained_cantrip.py::test_both_roles_recorded_keeps_guidance_through_the_sheet`;
  control `::test_a_cantrip_known_from_a_surviving_source_is_still_excluded`.

**Ledger exception: acceptance not recorded.** #255 merged the award's
ADR-015b status note of 2026-12-19, which amends the Final Audit Projection
(see "M1 status on C25"). The note still reads "proposed" in
`docs/decisions/adr-015b-structured-rpg-roll-lifecycle.md`. Whether the merge
was the Owner's acceptance is for the Owner to record; this document does not
infer it.

### What the batch adds

1. **Saves and auras** (`review-15d-m1/m1-integrated-auras/README.md`; 530
   passed).
   * **Death-save total.** An aura-covered death save records face + bonus
     (8 + 3 = 11). This is consistent across the record, the audit row, the
     shown Writer view and a resumed sequence; a hidden view shows no
     number. The natural 1 and 20 stay the face's. This was a PR #255 review
     finding.
   * **Per-target coverage.** `creature_save_effect.aura_coverage`
     (`[{holder, covers}]`, prompt `rpg_adjudication` v49): a holder covers
     only the targets it names. Validated before any die: an unknown,
     creature or repeated holder, a holder named twice, and a subject not
     asked about are all refused.
   * **Same breath.** The initial saves against one area effect are
     simultaneous (`playing-the-game.md`:1168), so a Paladin inside the
     breath covers its named allies from the state before the effect, in
     either list order.
   * **Holder among the savers.** A sibling defect is fixed: a holder that
     was itself a saver was never asked about the others, so their bonus was
     silently dropped.
   * **Immunity provenance.** An executed Courage, Devotion or Mindless Rage
     Immunity now records its holder and certified digest
     (`aura_immunities`).
2. **Sheet legality, AC2** (`review-15d-m1/m1-integrated-sheet/README.md`).
   * **Expertise choices.** An unmade Expertise choice is named at creation,
     advancement and repair, and is repairable, including remove-and-replace.
     This covers Rogue 1, Bard 2, Ranger 2 and Wizard 2 Scholar. Witnessed by
     `test_expertise_legality.py` (10 passed) and 877 passed across
     `dnd5e_state` and the sheet/setup APIs.
   * **Protector and Warden.** One recorded with only part of its training
     is named and repaired.
   * **Expertise play guard** (`checks.py`). A proficient skill check that an
     unmade Expertise could double is refused before the die, asking for the
     choice (`tests/pipeline/rpg/test_expertise_check_guard.py`).
   * **Setup Writer prompt v3.** It asks for every Expertise choice and for a
     role's whole training, and treats a named unmade choice as a question
     for the Sojourner.
   * The guard and v3 supersede that README's residuals "Play guard" and
     "Setup prompt". **No recorded run of either.**
3. **Capstone fixed increases** (`.claude-pr/m1-integrated-scratch/capstones.md`;
   12 new tests, 169 passed with neighbours).
   * Primal Champion (Barbarian 20) and Body and Mind (Monk 20) were silently
     omitted: C25 types neither, and stored scores are base scores.
   * A read of an increased ability by a holder that records no increase now
     refuses by name. A Barbarian 20's maximum is "not established" at
     setup.
   * This resolves the masks note's "Body and Mind" lead. Executing the
     increases needs a reviewed successor.
4. **Masked contributors: seams exercised**
   (`review-15d-m1/m1-integrated-masks/README.md`; 21 passed). Each test keeps
   the production refusal, then lifts one outer guard as a diagnostic
   control.
   * Monk 3–19 AC beneath Deflect Attacks: 15, 12 with a Shield, 13 in
     Leather. This is a new seam test plus a Turn.
   * Remarkable Athlete's Athletics beneath Tactical Mind: reused.
   * Shadowy Form in Darkness: a new Turn with the sight guard lifted.
   * Stroke of Luck on Initiative: inapplicable, because Initiative cannot
     fail (`classes.md`:7050, `playing-the-game.md`:190, 891).
   * The ordinary-turn regressions due when each guard is lifted are listed
     in that note.
5. **Player-facing Writer views** (`.claude-pr/m1-integrated-scratch/gaps.md`,
   "Gaps 3 and 4").
   * **Own damage.** A shown record that damages the player character hands
     the Writer the damage taken and rolled, the responses applied, and the
     Hit Points before and after. Only the character carries
     `hit_points_before`, a new damage-provenance field.
   * **Initiative.** A shown start hands the Writer each seen roll and the
     acting order; a join hands its own rolls only.
   * **Kept private:**
     * hidden records ("The scene continues.");
     * unseen combatants (no name, total or count);
     * a creature's damage and Hit Points.
   * **Resume.** A resumed Turn rebuilds the same text from the stored
     record.
   * **Evidence:**
     * unit and Turn tests (84 passed, with a 19-file sweep);
     * the published hidden-arrival tests (8 passed, fresh store), including
       a mixed start paused for the player's die and resumed.
6. **The Owner playtest on C25** (`review-15d-m1/m1-integrated-play/README.md`).
   * One story over HTTP on a temporary published store; see the walkthrough
     below.
   * The 336-profile Initiative table is regenerated on C25 (324 printed,
     8 sunlight, 4 unprinted) and its tests pass (121).

### Owner playtest walkthrough (M1)

The issue asks: create and advance a character, repair an inconsistent
sheet, exercise a formerly silent defense, start a fight with a previously
refused creature, and review the protected and open rows.

**Read first, nothing to set up.** Every expected outcome below is taken from
a delivered run on a freshly built temporary published C25 store:
`tests/ingestion/mechanical/test_m1_playtest_on_published_release.py` (node
`…_on_the_selected_c24`, a name kept for its inventory link).
* Result: 1 passed, 468.5 s, on tree `efdd5393…8140`, the same before and
  after the run.
* Whether that tree already held the Expertise guard, setup v3 and the
  capstone guard is not recorded. None of them reaches this Dwarf Fighter
  1–2: it has no Expertise and no capstone, and the setup Writer is
  scripted.
* Scripted: the provider transport (setup Writer and GameMaster) and the
  dice. Everything else is the real app and the real store.

**Columns.**
* "Mode" is how the Owner can see the step:
  * **hands-on**: in the built app with the e2e launcher
    (`scripts/e2e_spine_server.py`, following "Hands-on in the built app" in
    `review-15d-m1/m1-playtest/README.md`). GameMaster proposals are still
    queued by hand and dice are real, so the numbers differ.
  * **scripted**: only the delivered run shows it.
* "Writer" lines are the code text handed to the narration. The e2e Writer
  is scripted and does not narrate them; they can be read at
  `/__e2e__/provider/calls`.

| # | Step | Mode | Expected outcome |
|---|---|---|---|
| 1 | Create a Dwarf Fighter 1 proposed with maximum 11 and no Poison Resistance | hands-on | Both faults named; Accept `422`; nothing stored |
| 2 | Re-propose with an invented Swim Speed and Fire Resistance | scripted (hands-on needs a hand-edited setup body; `owner_bodies.py` makes only the illegal-maximum and legal ones) | Both named as not granted by their cited source; `422` |
| 3 | Legal proposal; Accept; complete setup | hands-on | In play; sidebar "Fighter 1", 12/12; sheet maximum 12, no problems |
| 4 | Athletics check at Fighter 1 | hands-on | Rolls. Writer: "Strength (Athletics) check: rolled 11, vs DC 15, — failure" |
| 5 | Start a fight with an Archmage (outside the pre-correction roster) and a Venomous Snake | hands-on | Archmage rolls its printed +7. Writer: "Combat begins. Initiative: you 4, Hiss 22, Vess 8. Acting order: Hiss (22), Vess (8), you (4)." |
| 6 | Formerly silent defense: the snake's Bite on a sheet that omits Poison Resistance | **scripted** (legacy sheet seeded) | Poison still halved from the typed grant. Sidebar HP 12 → 7. Writer: "Bite: rolled 19, — success. You took 5 damage (rolled 6; Resistance applied). Your Hit Points: 12 → 7." Hands-on, the legal sheet records the Resistance, so the same line appears with real dice |
| 7 | Repair the omitted grant (preview, then confirm) | **scripted** (legacy only) | The preview writes nothing; the confirm adds Dwarven Resilience; reload clean |
| 8 | The GameMaster awards 300 XP; Level up, Confirm level | hands-on | Level 2, maximum 20, current HP unchanged. Repeat confirm `409 sheet_revision_stale`; at the fresh revision `422` (900 XP needed) |
| 9 | The same Athletics check at Fighter 2 | hands-on | **Refused, no Turn:** "…`classes.fighter.tactical_mind` can contribute to this check and is not executable here". No die, record or sheet change. Every check of a Fighter 2+ refuses until Tactical Mind executes (M2) |
| 10 | Fighter 2 starts a fight with a Giant Ape (+5; also outside the old roster) | hands-on | Initiative still rolls (it cannot fail). Writer: "Combat begins. Initiative: you 13, Grak 14. Acting order: Grak (14), you (13)." |
| 11 | Restart the server; reload; end the fight | hands-on (restart the launcher) | The same sidebar and sheet; the fight is still running and ends on the restarted app. The stored order is checked by the scripted run only, because no player surface shows it |
| 12 | Repair a maximum of 30 with no HP evidence, supplying level 1 and fixed | **scripted** (legacy only) | Named, with asks for levels 1 and 2. Preview 30 → 20; confirm; survives a restart |

**Not reachable in a playtest today** (each refused by name before any die,
or out of reach):
* checks by any Fighter 2+ (Tactical Mind);
* a Barbarian 20 at setup; a Monk 20's Dexterity or Wisdom reads;
* Superior Defense, Loathsome Limbs, Bound and Confer Fire Resistance,
  Goliath use or decline, Stroke of Luck's replacement, Sneak Attack damage;
* the 4 unprinted creatures entering from their spells;
* any live GameMaster: no authorized store, and no live-prompt evidence.

**Review of protected and open rows.** Use
`review-15d-m1/m1-integrated-play/priority_rows.py` (read-only) for the 23
priority rows at the head: 22 `guarded_refusal`, and
`glossary.heroic_inspiration/heroic_inspiration` `open`. That row's
duplicate give-away has no recipient under ADR-015c. The clause-by-clause M1
exit review is `.claude-pr/m1-integrated-scratch/gaps.md`.

### Remaining limits

* **Refused, not executed:**
  * Superior Defense, Loathsome Limbs, Bound and Confer Fire Resistance;
  * Goliath use or decline, Stroke of Luck's replacement;
  * Tactical Mind (every Fighter 2+ check);
  * the capstone increases;
  * Sneak Attack damage (M2).
* **Over-holds, recorded in AC1:** `loathsome_limbs`,
  `relentless_endurance`, `death_burst`, `greater_magic_resistance`. Aura
  refusals stay narrow and named, for three cases:
  * an earlier operation could change the holder;
  * a covered target's later zero-HP save;
  * a non-area operation with one list for two or more subjects.
* **Award:**
  * a contest in the same Turn refuses it. Lifting that needs a prompt
    version and a wider ADR-015b exception
    (`review-15d-m1/m1-delivery/award.md`);
  * a duplicate is lost unasked (ADR-015c).
  * Closed on `crd-15d/m1-damage-playtest`: a checkpointed interrupted move
    and its later pause now have delivered witnesses. A fall's sequence
    after a hidden spend in its announce Turn now words the award
    neutrally (same note).
* **Owner's sheet:**
  * a hidden natural-1 spend shows "not held" (a question for the Owner);
  * the preference is re-offered at Heroic Warrior;
  * the holding is not on the visible-state panel.
* **Sheet:**
  * player-path repair serves legacy sheets only;
  * Weapon Mastery and Fighting Style choices are unjudged;
  * no admitted level gains Expertise yet;
  * languages, senses, size and condition immunities are typed in no
    release.
* **Regressions:**
  * no witness of a fall after a spend in one sequence, or of a Long Rest
    between two rolls in one delivered Turn;
  * the class-cantrip repair offers exclude every known cantrip.
* **Writer views:**
  * they reach the player only through narration, and are unproven with a
    live Writer;
  * the sidebar and `GET /scene` show no order;
  * a stored creature is "another creature";
  * temporary Hit Points and death-save failures are not described.
* **Multi-target Immunity:** Charmed or Frightened Immunity on a multi-target
  effect is unwitnessed, because no roster effect applies it.
* **Creatures:** the 4 unprinted profiles need their creating spells: Find
  Steed (M3); Giant Insect, Animate Objects and Summon Dragon (M4). The
  Avatar of Death is stored-only.
* **AC1:** the catalogue is a hand-maintained phrase scan, with blanket rows
  for spells and magic items. Recurrence protection is only as complete as
  the scan.
* **Not run:**
  * the full suite with coverage, pip-audit, detect-secrets, CI and Codex;
  * the inventory write and `test_srd_inventory.py`;
  * the Expertise guard and setup v3 tests;
  * Graphify refresh (denied in these sessions).
* No live provider, publication or activation.

### Superseded statements in sibling notes

* `review-15d-m1/m1-integrated-sheet/README.md`, "Residuals": the play guard
  and the setup prompt are built (item 2 above).
* `review-15d-m1/m1-integrated-masks/README.md`, "Lead: Monk 20 Body and
  Mind": confirmed and guarded, with Primal Champion (item 3).
* `.claude-pr/m1-integrated-scratch/gaps.md`, playtest findings 3 and 4: built
  (item 5).
* "M1 playtest readiness" and "M1 status on C25", "Masked, not refused by
  their own rule": each mask now has a seam witness (item 4).
* `review-15d-m1/m1-integrated-play/README.md`, the run of 518.7 s: the
  468.5 s run supersedes it for the Writer column.

**Not claimed.**
* Row closures, the M1 exit, or Owner acceptance of M1 or of the ledger
  exception.
* CI, full gates, Codex review, the inventory write, publication and
  activation.

## M1 current status (damage reporting and hands-on play, 20 December 2026; `crd-15d/m1-damage-playtest`)

*Dated.* Merged as #257 (`0eecdc10`). Superseded by "M1 current status
(contributor precision and choice repair, 20 December 2026)" where they
differ.

**What it describes.** The integrated M1 PR on `5d2d3a96` (#256 merged),
from three slices (`review-15d-m1/m1-damage/`, `m1-delivery/award.md`,
`m1-owner-play/`).
* Every result below is a focused diagnostic, not CI, full gates, Codex
  review or acceptance. Full CI is pending on the PR head.
* No new M2 family, fact or operation. No inventory row changes
  disposition.

### Binding, versions and inventory

* **Release.** Recorded C25 (projection
  `bca371d8-c6cb-56de-a846-c5a08bf1e119`, schema 37). Unchanged.
* **Versions.** Adapter `15b-d20-23` (on `main`) → `15b-d20-24`, because
  runtime behaviour changed (`capability.py`).
  Manifest `15b-manifest-18` unchanged. The recertification
  (`review-15d-m1/m1-damage-inventory/recert.py`, output
  `governing-components.json`) records no governing set, operation, fall or
  award fingerprint moved from `5d2d3a96`. The three tests that pin the
  adapter version now read `-24` (`test_order_bonus_turn`,
  `test_roll_source_turn`, `test_bounded_checks`).
* **Inventory.** Written on `-24`
  (`review-15d-m1/m1-damage-inventory/refresh.py`): all 1483 linked IDs ran
  and passed, 5803 rows, 90 `guarded_refusal`, 5713 `open`, 0 playable. No
  disposition changes.
  * It adds notes and proofs to 3 rows:
    `character_origins.dwarf/dwarven_resilience`,
    `play.d20_tests/gaining_heroic_inspiration`,
    `play.d20_tests/only_one_heroic_inspiration`.
  * The 12 presentation tests (11 in `test_damage_reporting_m1.py`, one fall
    test) are stated as unlinked: they prove the Writer view, not a rule,
    and mint no proof for any `play.damage_and_healing` row.

### The two #256 P2 Writer-summary fixes

Both #256 review findings are one defect family: the Writer's damage line
(`adapter.own_damage`) was built from provenance that did not carry the facts
it stated. Reproduced on base (`.claude-pr/m1-damage-scratch/test_repro_base.py`):
one Acid Breath, actor 20 HP saves, ally 40 HP fails, damage scripted to 10.

| Order | `5d2d3a96` | Now |
|---|---|---|
| actor first | `You took 5 damage (rolled 5). You took 10 damage (rolled 10). Your Hit Points: 20 → 30.` | `Acid Breath. You took 5 damage (rolled 10; halved to 5). Your Hit Points: 20 → 15.` |
| ally first | `You took 10 damage (rolled 10). You took 5 damage (rolled 5). Your Hit Points: 40 → 15.` | the same as actor first |

1. **Only the acting character's damage and Hit Points**
   ([r4992351942](https://github.com/AfterworldsAI/afterworlds/pull/256#discussion_r4992351942)).
   A hit's provenance now names its `character_id`; `own_damage` matches
   hits by that identity and reads "after" only from the actor's own
   effects. With no actor, no damage line is written, so nothing is "you" by
   default. Every production caller passes the acting sheet id
   (`rpg/service.py`, four sites; `sequence.py` on resume;
   `falls.fall_record`).
2. **The roll before the save**
   ([r4992351948](https://github.com/AfterworldsAI/afterworlds/pull/256#discussion_r4992351948)).
   `creature_effects` halves before `take_damage`, so `rolled` was the halved
   amount. The hit now records `rolled_before_save`, and the line reads
   `rolled X[; halved to Y][; <response> applied]`. No damage arithmetic
   changed.

**Sibling paths** (`review-15d-m1/m1-damage/README.md`, "Sibling paths
checked"):
* patched: the fall view (same identity read; now actor-filtered);
  temporary Hit Points absorbing all or part; a drop to 0 ("fall
  Unconscious"); death ("You die."); damage at 0 (the failed death-save
  count);
* already safe: repeated hits in one Turn, other halving paths (only
  `creature_effects` halves first), Relentless Rage and Relentless
  Endurance, hidden records;
* safe direction: a record stored before this change has no
  `character_id` and gets no damage line on resume, rather than a wrong one.

**Regression scope.**
* `tests/pipeline/rpg/test_damage_reporting_m1.py` (new, 15): the real pass
  with scripted dice. Identity in both orders, ally only, hidden, no actor
  or an older record; a failed save in full; Poison Breath on a Dwarf, failed
  save resisted (10 → 5) and successful save halved then resisted
  (10 → 5 → 2); repeated hits; temporary Hit Points; drop to 0; massive
  damage; damage at 0.
* `tests/pipeline/orchestrator/test_writer_damage_views_turn.py` (rewritten,
  6): delivered Turns with a second stored sheet as the ally.
  * **Direct and resumed** (a Halfling Luck pause, then the reroll), each in
    both target orders; ally only; **hidden** ("The scene continues.", no
    damage text).
  * Each asserts the single literal line, that none of the ally's 10, 40 or
    30 appears, both sheets' stored HP (15 and 30), and the persisted
    `rolled_before_save` / `rolled` / `taken` (10 / 5 / 5) against the dice
    script, independently of the summary under test. #256's resumed test,
    which compared the line with the field under test, is replaced.
* `test_writer_views_m1.py` (the same record viewed by another character has
  no "you"), `test_falls.py` (a fall into temporary Hit Points),
  `test_opportunity_attacks.py` (the "keep going?" checkpoint tells the hero
  its hit), `test_fall_certification.py` (two movers now record different
  provenance; the certificate is unchanged).
* Negative controls (scratch, 3 passed): restoring #256's identity match, or
  dropping `rolled_before_save`, makes the new tests fail.

### Heroic Inspiration award across interrupted moves

`review-15d-m1/m1-delivery/award.md`; ADR-015b's proposed status note is
updated to match.
* **Delivered witnesses** (`test_award_interrupted_move_turn.py`, new, 5):
  a checkpointed move gives the award once, on its final delivery; a later
  pause (`due`) gives nothing, through a failed attempt and its retry; a
  failed final delivery rolls back and the retry gives it once; after a
  hidden spend inside the move the award is worded neutrally; after a shown
  spend it is gained.
* **Fixed hint leak.** A fall's own sequence after a hidden spend in its
  announce Turn said "gives", revealing the hidden spend. One boolean,
  `award_hidden`, now travels in the sequence plan (no table, column,
  migration or event kind; older plans load `false`). Witness:
  `test_heroic_inspiration_award_turn.py::test_a_fall_sequence_after_a_hidden_spend_tells_the_award_neutrally`;
  its negative control fails with the flag forced false.
* **Still refused before any die:** an award in a Turn with a contest. See
  "Remaining limits".

### Owner playtest walkthrough (M1, hands-on)

`review-15d-m1/m1-owner-play/README.md` replaces the hand-queued route in
#256's walkthrough. Run:

```powershell
venv\Scripts\python.exe review-15d-m1/m1-owner-play/play.py
```

* **The real app**: `create_app` with the production resolver, readiness and
  binding, served on `127.0.0.1` over a disposable copy of a freshly built
  published C25 store. Every player and GameMaster action is an HTTP request
  to it.
* **Scripted, in process**: the provider transport (the runner queues the
  setup Writer's sheet and the GameMaster's proposal; code still validates
  them) and the backend dice (the Owner picks each d20 face). No network,
  live key or user store.
* **Test-only seeding**: the two legacy-sheet steps (3 and 11), because no
  product route can store those faults.
* After each step it prints the player's own surfaces, the code lines handed
  to the Writer, and PASS/FAIL against #256's numbers; a changed choice is
  shown "not checked". The runner computes no rules.

| # | Step (default choice) | What the Owner should see |
|---|---|---|
| 1 | Create a Dwarf Fighter 1: illegal, invented, then legal proposal | Maximum 11 and the missing Poison Resistance named, `422`, nothing stored; invented Swim Speed and Fire Resistance named, `422`; the legal sheet in play on C25, HP 12/12 |
| 2 | Athletics at Fighter 1 (d20 12) | "Strength (Athletics) check: rolled 11, vs DC 15, — failure" |
| 3 | Seed a legacy sheet without Poison Resistance | A grant problem on `damage_responses` |
| 4 | Archmage and Venomous Snake (d20 2, 20, 1) | Archmage's printed +7; the snake acts first |
| 5 | The snake's Bite (d20 15) | "You took 5 damage (rolled 6; Resistance applied). Your Hit Points: 12 → 7."; sidebar 12 → 7 |
| 6 | Repair the omitted grant | Preview writes nothing; confirm stores Poison Resistance |
| 7 | 300 XP, Level up (fixed) | Level 2, maximum 20, HP still 7; repeat `409`, fresh revision `422` |
| 8 | Athletics at Fighter 2 | Refused, no Turn: names `classes.fighter.tactical_mind` |
| 9 | Giant Ape (d20 11, 9) | 13 against the ape's printed 14; ape first |
| 10 | Restart, reload, end the fight | Same sidebar, sheet and stored order; ends on the restarted app |
| 11 | Seed a legacy maximum 30, repair (level 1, fixed) | Named; preview 30 → 20; confirm |
| 12 | Restart again | The repaired sheet is identical |

Then the read-only row review:
`python review-15d-m1/m1-integrated-play/priority_rows.py`.

**Runs** (focused, against C25, while the slices were still being
integrated):
* `tests/ingestion/mechanical/test_m1_owner_play.py` (same runner, default
  answers): 1 passed, 645 s uncached; 1 passed, 124 s cached.
* `play.py` at every default and with choices (legal sheet first, Bite d20
  1, an invalid answer re-asked, rolled HP d10 6): 0 failed in both. With
  the Bite missed, HP stayed 12.
* The runner checks the damage numbers and Hit Points and only prints the
  Writer sentence. The step-5 wording is unchanged by the damage fix (a hit
  on the actor with no save), and
  `test_m1_playtest_on_published_release.py` asserts it literally.

**Not reachable in a playtest today:** unchanged from #256's walkthrough
(Tactical Mind for every Fighter 2+ check, the capstones, Superior Defense,
Loathsome Limbs, Bound and Confer Fire Resistance, Goliath use or decline,
Stroke of Luck's replacement, Sneak Attack damage, the 4 unprinted
creatures, any live GameMaster). Browser mode was never run; without a
built `frontend/dist`, `play.py` offers terminal play only.

### Evidence (focused diagnostics, 20 December 2026)

* The inventory write ran all 1483 linked IDs: 0 not passed.
* The changed source and test files with their neighbours
  (`test_encounters`, `test_relentless_persistent_rage`, `test_rage_combat`,
  `test_retaliation`, `test_weapon_attacks`, `test_opportunity_attacks`,
  `test_auras`), Black clean: 633 passed.
* An opportunity-attack rerun on the integrated tree: 22 passed.
* Earlier slice runs, reused: award files 23 passed and `mypy src/` clean
  (`m1-delivery/award.md`).
* detect-secrets on the staged change: clean.

### #231 tracking boxes

The two "Open M1 regressions from #256" boxes in #231 stay **unchecked**
until this PR merges.

### Remaining limits

"Remaining limits" of the 19 December section still hold, except:
* **Closed here:** the award's checkpointed interrupted move and its later
  pause (delivered witnesses); the fall-sequence award wording; Writer views
  now describe temporary Hit Points, a drop to 0, death and failed death
  saves.
* **Still open:**
  * an award beside a contest is refused before any die. Lifting it needs a
    prompt version (`rpg_adjudication.md` states the refusal) and a wider
    ADR-015b exception, while the first exception's acceptance is not
    recorded ("Ledger exception: acceptance not recorded");
  * `to_writer_view`'s `actor` defaults to `None`: a future caller that
    omits it drops the damage line silently (never misattributes). The
    interrupted-move final delivery is witnessed only through the award
    tests, not with a damage-line assertion;
  * Writer views still reach the player only through narration and are
    unproven with a live Writer;
  * the hands-on runner scripts the GameMaster and setup Writer; repair
    still serves legacy sheets only.
* **Pending:** full CI (the full suite with coverage, pip-audit) and Codex
  review on the PR head; the browser path; Graphify (`.local-tools/` is
  absent in this worktree).
* No live provider or live Writer, publication or activation.

**Not claimed.**
* Row closures, the M1 exit, Owner acceptance of M1, of the ADR-015b status
  note or of its ledger exception, or closure of #231.
* CI, full gates, Codex review, publication and activation.

## M1 current status (contributor precision and choice repair, 20 December 2026; `crd-15d/m1-contributors-and-repair`)

This supersedes every earlier status section where they differ. It
describes the integrated PR on `0eecdc10`. Evidence is in
`review-15d-m1/m1-precision/` (AC1), `m1-choice-repair/` (AC2),
`m1-owner-play/` (the playtest) and `m1-repair-inventory/` (versions and
inventory).
* Results are focused diagnostics, not CI, full gates, Codex review or
  acceptance.
* No new M2 family, fact or operation. No inventory row changes
  disposition.

### Since the last status

* **#257 merged** (`0eecdc10`): the damage-reporting fixes, the award across
  interrupted moves, and the hands-on Owner runner.
* **#231's two "Open M1 regressions from #256" boxes are checked**, as
  relayed in the integration assignment of 20 December 2026: only the
  acting character's damage and HP, and the roll before the save. The
  regression tests are listed under "The two #256 P2 Writer-summary fixes"
  above.

### Binding, versions and inventory

* **Release.** Recorded C25 (projection
  `bca371d8-c6cb-56de-a846-c5a08bf1e119`, schema 37), unchanged.
* **Versions.** Adapter `15b-d20-24` (on `main`) → `15b-d20-25`, because
  runtime behaviour changed. Manifest `15b-manifest-18` is unchanged. The
  three adapter pins read `-25`.
* **Recertification** (`review-15d-m1/m1-repair-inventory/recert.py`):
  passed. No governing set, operation, fall or award fingerprint moved from
  `0eecdc10`. The digests equal the damage batch's, so
  `m1-damage-inventory/governing-components.json` stays the fingerprint
  record.
* **Inventory** (`m1-repair-inventory/refresh.py`). The dry run touches 7
  rows and keeps 5803 rows, 90 `guarded_refusal` and 5713 `open`. All 1529
  linked IDs collect (1483 before). For the linked-proof run and the
  inventory write, see the PR.
  * Prepared by the dry run, not yet written:
    * notes and linked proofs on `character_origins.orc/relentless_endurance`
      and `classes.cleric.divine_order/thaumaturge`;
    * partial proofs, rows staying `open`, on `weapon_mastery` for the
      Fighter, Barbarian, Rogue, Paladin and Ranger.
  * Stated unlinked: the Death Burst and Greater Magic Resistance witnesses
    (creature trait groups) and the Fighting Style feat-provenance tests.

### AC1: three over-holds narrowed, one Troll over-hold left

Details: `docs/architecture/issue-15d-ac1-contributor-comparison.md`, "M1
contributor precision". Each case below refuses before any die where it
still refuses.
* **Greater Magic Resistance.** Only the effects the source labels magical
  refuse. A Rakshasa now saves against a breath.
* **Relentless Endurance.** A character's weapon attack on an Orc rolls when
  its damage bound cannot drop the Orc, and refuses by name when it can.
* **Death Burst.** Under character treatment, only damage or a death save
  that could kill refuses. A non-lethal drop leaves the holder Unconscious.
* **Loathsome Limbs (Troll): still an over-hold.** A damaged Troll's Slashing
  is held when the earlier damage might have come from another turn. Making
  it precise needs a per-turn Slashing record (new persistence and event
  shape).

### AC2: class-choice repairs

Details: `review-15d-m1/m1-choice-repair/README.md`.
* **Class and Order-role cantrips.** One request can now repair to any legal
  end state. A cantrip that would be known twice is refused with nothing
  written. A cantrip cited to an Order the character has not gained is named
  and removable. The #253 rule still stands.
* **Weapon Mastery** (`mastery_legality.py`, new). Setup, the revision gate,
  the sheet and its repair judge the count and the kinds for all five
  classes.
  * Barbarian: Simple or Martial Melee only.
  * Fighter: any Simple or Martial kind.
  * Paladin, Ranger and Rogue: proficiency-limited. A kind is legal only if
    the character is proficient with that weapon. Play is built to use the
    same check (`grants.mastery_kind_refusal`); before, any kind recorded
    for these three classes made every weapon attack refuse. The play
    witnesses (a chosen Club applies Slow) are in `test_mastery_legality.py`.
    Their last recorded run, on an earlier shared tree, had 7 failures. The
    linked-proof run is their first evidence of passing; see the PR. The
    proficiency faults and sheet repair are witnessed for the Rogue only.
  * At setup, an unmade choice is a note, not a refusal. The Sojourner makes
    it on the sheet afterwards.
* **Fighting Style.** A feat cited to a class or subclass feature the
  character has not gained is named and removable. Which feat a gained style
  takes is still unjudged: C25 types no feat choice for it.
* **Shared fixture.** `builders.with_legal_grants` now records Weapon
  Mastery choices, so every legal fixture with that feature records the
  choice. Its effect on the 72 dependent test files has not been verified.
  Only the full suite on the final head can show it.

### Owner playtest (M1, hands-on)

From the repository root (`review-15d-m1/m1-owner-play/README.md`):

```powershell
venv\Scripts\python.exe review-15d-m1/m1-owner-play/play.py
```

* **Terminal.** Press Enter to keep each default; any other answer is your
  own choice. The first run builds a fresh published C25 store (a few
  minutes). To reuse a store, pass `--store path\to\store.db` or set
  `CRD21_G1_STORE`. The store is copied and never written.
* **Browser.** Run `npm --prefix frontend run build` once. Then answer `b`
  to the first prompt and open <http://127.0.0.1:8015>. Do what each prompt
  says in the app, then press Enter. Reload only when a prompt asks.
* **Rows.** Afterwards, review the protected and open rows (read-only):
  `python review-15d-m1/m1-integrated-play/priority_rows.py`.
* **Browser runs** (Playwright through the same runner):
  * A browser playthrough from a freshly built store passed 47 checks, 0
    failed, in 9.1 min. That run used an earlier revision that reloaded
    before every action.
  * The final runner passed 47 checks, 0 failed, 0 not checked, on a cached
    store, with only the 3 prompted reloads.
  * Not run: a human-driven browser session, any non-default choice in the
    browser, and the browser test in CI. The browser test has its own
    Playwright config and is outside the default e2e suite.
* The GameMaster, setup Writer and dice stay scripted. The two legacy-sheet
  seeds stay test-only.

### Dated claims reconciled

These statements in earlier sections are no longer true:
* "Over-holds, recorded in AC1: `loathsome_limbs`, `relentless_endurance`,
  `death_burst`, `greater_magic_resistance`" (19 December). Only
  `loathsome_limbs` remains.
* "Weapon Mastery and Fighting Style choices are unjudged" (19 December).
  Weapon Mastery is judged. For Fighting Style, only which feat a gained
  style takes is still unjudged.
* "The class-cantrip repair offers exclude every known cantrip" (19
  December). An offer now excludes only a cantrip that no pick moves.
* "Browser mode was never run" (20 December, #257). See the browser runs
  above.
* "The two 'Open M1 regressions from #256' boxes stay unchecked" (20
  December). Both are checked.

### M1: outstanding dependencies besides the Owner playtest

These remain for the M1 exit and are not future families:
1. **This PR's gates.** The full suite with coverage on the final head,
   including the shared-fixture ripple; pip-audit; detect-secrets; CI; and
   Codex review. Also the inventory's linked-proof run and write, and
   `test_srd_inventory.py`.
2. **AC1 over-holds and their siblings.** These are refusals on inapplicable
   cases. Each needs to be delivered, or deferred by the Owner:
   * the Loathsome Limbs per-turn Slashing record;
   * ordinary Magic Resistance, which refuses every save for 34 holders;
   * Relentless Endurance on a Multiattack's second operation.
3. **AC1 recurrence protection.** The catalogue is a hand-maintained phrase
   scan, with blanket rows for spells and magic items. It needs a reviewed
   statement of what it can and cannot catch, accepted or extended
   (`.claude-pr/m1-integrated-scratch/gaps.md`).
4. **AC2 residue:**
   * a gained Fighting Style's feat needs a reviewed typed successor (the
     feat choice, a Fighting Style feat category and prerequisites);
   * an unmade Weapon Mastery is unguarded in play (needs an adapter change
     and recertification);
   * two identical faulty cantrip entries need two requests.

   Player-path repair serving legacy sheets only is by design, because
   setup and the revision gate refuse every fault first.
5. **Priority finding still `open`:**
   `glossary.heroic_inspiration/heroic_inspiration`. The duplicate
   give-away has no recipient under ADR-015c. It needs a reviewed
   disposition or a tested refusal, not new execution.
6. **Initiative for all 336 profiles.** The 4 unprinted profiles are proven
   only at the seam. They enter play only through their creating spells
   (Find Steed in M3; Giant Insect, Animate Objects and Summon Dragon in
   M4). The M1 exit asks for each profile "in a legal encounter", so their
   sequencing needs an Owner decision. No disposition is recorded.
7. **Owner records:**
   * the ADR-015b award status note and its ledger exception, both still
     "proposed" in the ADR;
   * the earlier engineering readings in "Surfaced for the Owner".
8. **Award beside a contest.** It is still refused before any die. Lifting
   it needs a prompt version and a wider ADR-015b exception.
9. **Rows that link no proof**, last assessed 19 December:
   * 336 creature-profile rows (a linking migration);
   * 71 creation/advancement rows, which need assessment row by row.

**Future families.** For M1, #231 accepts a precise, tested refusal, and
these stay open for later milestones. Most refuse by name before any die.
The exceptions:
* the Bound and Confer Fire Resistance refusal deliberately names nothing;
* no spell or magic-item route exists yet.

Milestones marked † are read off #231's level bands rather than a recorded
assignment.
* **M2:** Tactical Mind (every Fighter 2+ check) and Sneak Attack damage.
  †Goliath use or decline, rests (including the Long Rest mastery swap),
  and mastery count growth at Barbarian 4/10 and Fighter 4/10/16 (the
  levels above 5 fall in M4).
* **M3:** the 4 unprinted profiles' Find Steed, and †a character spell
  route, which must call `refuse_magic_resistance`.
* **M4:**
  * the 4 unprinted profiles' Giant Insect, Animate Objects and Summon
    Dragon;
  * †Superior Defense, Stroke of Luck's replacement, the capstone
    increases, Bound and Confer Fire Resistance, and magic-item routes;
  * †executing Loathsome Limbs and Greater Magic Resistance's automatic
    success.

### Remaining limits

The 20 December (#257) limits still hold, except as reconciled above.
* Writer views reach the player only through narration and are unproven
  with a live Writer.
* No live provider, publication or activation.
* Graphify was not run for this documentation update.

**Not claimed.**
* Any row closure or playable claim, the M1 exit, or Owner acceptance of M1,
  the ADR-015b status note or its ledger exception. Closure of #231 is not
  claimed either.
* CI, full gates, Codex review, the inventory write, publication and
  activation.

## M1 current status (combat styles on C26, 22 December 2026; `crd-15d/m1-combat-styles`)

This supersedes every earlier status section where they differ. It
describes the integrated PR's uncommitted working tree on `ee8e56a7` (#258).
* Every result below is a focused diagnostic, not CI, a full gate, Codex
  review or acceptance.
* No row closes. Nothing is published or activated.
* The inventory is still being migrated: for its final outcome, see the PR.

Evidence:
* `review-15d-m1/recording-c26/`: the recording;
* `m1-c26-cert/`: certification;
* `m1-styles-sheet/` and `m1-styles-play/`: Fighting Style;
* `m1-troll/`: Loathsome Limbs;
* `m1-exhaustion/` and `m1-magic/`: Exhaustion and Magic Resistance;
* `m1-styles-inventory/`: the inventory migration.

### C26: schema 38, recorded, selected and recertified

* **Approval.** Codex approved the C26 preview and its source readings on 20
  December 2026, under the Owner's standing delegation for verified SRD
  recordings. The Owner did not approve it personally
  (`recording-c26/codex-approval-2026-12-20.md`).
* **Recording.** C26 was recorded on 21 December over the unchanged recorded
  C25:
  * file `srd-5-2-1-corpus-8781d4e0-a3b-c26.json`, SHA-256 `66910f56…9440`;
  * identity `b9d65f10…3b70`, projection
    `e2a302e9-ace9-542f-93cb-ba29ed6a16ca`;
  * schema `5d-representation-schema-38`, lift
    `5d-lift-schema-37-to-38`.

  C25 (`f0bb90a4…d54c`) is superseded by digest and kept byte for byte.
* **What C26 types.** 15 facts on 15 components:
  * the four Fighting Style feats (Archery, Defense, Great Weapon Fighting,
    Two-Weapon Fighting), with their category and effects;
  * the Fighter, Paladin and Ranger Fighting Style features, and the
    Champion's Additional Fighting Style;
  * the Blessed Warrior and Druidic Warrior cantrip options;
  * the Troll's Loathsome Limbs.

  13 components move from `prose_bound` to `mixed`.
* **Selection.** The selection is made in the worktree only.
  `CERTIFIED_RELEASE` names C26. Manifest `15b-manifest-18` → `-19`; adapter
  `15b-d20-25` → `-26`. A story bound to C25 is now refused on every
  operation as a superseded release.
* **Recertification.** Both scripts passed on the recorded C26
  (`m1-c26-cert/recert/`).
  * Only four pins moved, all with code:
    * `end_turn`: it gains the Bloodied, Hit Point, stat-block Hit Points
      and initiative-order components the Limbs reads.
    * `weapon_attack`, `creature_attack` and `creature_save_effect`: each
      gains `glossary.magical_effect/magical_effect`.
  * The C26 data moved no pin. Its facts sit on nine per-subject records,
    which readers certify per subject.
  * One exclusion is narrowed: a typed Troll Limb is no longer an
    unexecuted creature creation.
  * The full `test_certification.py` run (460 passed) is from C25, before
    the Magical Effect change. On C26, its C25 and C24 superseded matrices
    and the selected-release tests pass (52).

### Three gameplay tracks: what executes on C26

**1. Fighting Style (sheet and play).**
* **Sheet.**
  * The Sojourner chooses one of the four style feats at setup or on the
    sheet. A Paladin or Ranger may instead take the Warrior option's two
    list cantrips. The Champion's additional style must differ from every
    held feat.
  * A Fighter may choose or replace the style at Fighter 2 and 5.
  * A legacy sheet's invented, duplicate or surplus entry is named and
    removable.
  * A refused pick writes nothing.
  * The frontend sheet panel shows the choice.
  * Evidence: an HTTP test on a private published-C26 test store chooses
    Defense, reloads, sees AC +1, then replaces it with Archery at Fighter 2.
* **Play.**
  * Archery: +2 on ranged weapon attacks.
  * Defense: +1 AC in body armor, on and off turn.
  * Great Weapon Fighting: counts damage faces of 1–2 as 3 on two-handed
    melee. Raw faces are kept, and player-rolled pools must report each face.
  * Two-Weapon Fighting: adds the ability modifier on the Light/Nick extra
    attack.
  * Each read certifies the feat, the style feature it cites and the class.
    An override refuses before any die.
  * A pending roll stored before the change still resumes, and tampering
    refuses.
  * Two-Weapon Fighting also runs as an ordinary turn.
* **Pending choices.** An unmade style is offered in `grant_choices` and the
  setup notes. It blocks nothing and grants nothing. It is deliberately not
  a `grant_problem`, unlike an unmade Weapon Mastery (Owner decision below).
* **Unadmitted levels.** No progression gate opened:
  * Fighter 1 as a new class stays outside `REVIEWED_LEVELS`;
  * Champion 7, Paladin 2 and Ranger 2 remain unadmitted level gains, so
    their style choices exist at setup and on the sheet only.

  Hence:
  * no Paladin or Ranger attack with a style is witnessed;
  * a Champion 7's own weapon attack still refuses on Improved Critical;
  * there is no Warrior cantrip replacement on a level gain, and no casting
    of those cantrips.
* **Still refused by name:** a style feat taken through an Ability Score
  Improvement, because no prerequisite reader exists.

**2. Troll: Loathsome Limbs, with Exhaustion's D20 reduction.**
* **Limbs.**
  * Each hit's Slashing is tallied per turn instance (`turn_slashing`). Two
    hits in one Turn add up, and an ended fight's tally never counts.
  * At any turn's end, a typed, alive, Bloodied Troll with a use left and at
    least 15 Slashing that turn does the following:
    * spends one of its 4/Day uses;
    * gains one Exhaustion level per missing limb;
    * creates a 14 HP Troll Limb, placed directly after it.
  * Regeneration's next Hit Point regain regrows the limb and clears that
    Exhaustion. Fire or Acid suppression does not.
  * The Troll and Limb templates are certified at the `end_turn` and
    `begin_turn` preflights and again at trigger time.
  * A delivered story on stored rows covers severance, a full rollback and a
    retry that severs exactly once, regrowth and a second severance. Its binding, authority
    index and template loader are rig stand-ins.
  * The Slashing hold now applies only to an untyped (C25) Troll.
* **Exhaustion.** Each Exhaustion level reduces a D20 Test by 2, read from
  the typed `glossary.exhaustion/d20_tests_affected`. This applies to:
  * character and creature attacks;
  * saves and death saves;
  * checks;
  * character and creature Initiative;
  * creature contests.

  A target's Exhaustion no longer refuses a weapon attack (an over-refusal
  removed). A total of level 6 still refuses.
  * On C26, the −2 is pinned on the Troll's Rend through the real adapter.
  * The 12-test Exhaustion file ran on C25 and is not shown rerun on C26.
  * No delivered-Turn witness exists.
  * Passive scores and Grapple or Shove escapes were not audited.

**3. Ordinary Magic Resistance (34 holders).**
* **Now.** The trait gives Advantage only against an effect the reviewed
  `prose_holds.MAGICAL_EFFECTS` table labels magical. Otherwise:
  * a nonmagical effect (a breath, Topple or a death save) rolls one die;
  * an unclassified effect refuses by name.
* **Governance.** The shared Magical Effect rule is now governed by the
  three routes.
* **Sweep of all holders over four production routes.**
  * 27 holders behave as above.
  * The six Legendary Resistance holders still refuse every route
    (a separate AC1 row).
  * The Archmage's roar, breath and Topple refuse on its conditional
    condition immunity, which `defense.py` matches against any damage. This
    is a possible sibling over-refusal and is not classified.
* **Bindings.** The runs predate the C26 selection and are not shown rerun
  on it.
* **Future routes.** Spell and magic-item routes do not exist. When they
  land, they must pass `magical=True`.

### Migration

* **Release.** C25 → C26 is selected, and C25-bound stories are refused as
  superseded. A C25 index judges, offers and holds no style, so a legacy
  sheet is never refused for one.
* **Persistence.** Migration 0061 adds `placed_after` coordination events
  for the limb's placement.
* **Inventory.** `m1-styles-inventory/refresh.py` is prepared. The write is
  the Owner's run, and the final result is in the PR. Its dry run on C26
  shows these changes:
  * Header: C26 oracle, projection, schema 38, adapter `-26`, manifest
    `-19` and the narrowed exclusion.
  * The 15 typed components re-pin.
  * Six rows gain `end_turn`.
  * `glossary.magical_effect` gains the three routes.
  * Two rows move `guarded_refusal → open` with partial proofs, and none
    closes:
    * `feats.archery/archery`;
    * `monsters.troll.troll/traits`.
  * Exhaustion and the other three style feats gain partial proofs and stay
    `open`.
  * Its earlier play-file blocker (the `_with_facts` fallback) was removed
    on 22 December.
* **AC1.** New keys: `exhaustion_d20`, `defense`, `great_weapon_fighting`,
  `two_weapon_fighting` and `rage_damage`. Rage Damage is a newly found
  contributor, already executed, and reopens nothing. `loathsome_limbs`
  moves from hold to execution. Details:
  `issue-15d-ac1-contributor-comparison.md`.

### CI evidence reuse (design; unverified until this PR's CI run)

* **Measured on the #258 run:**
  * Job 156430154614 (shard 0) spent 8,429 s of its 11,927 s in
    `test_the_checked_in_inventory_passes_the_development_check`, a nested
    rerun of every linked proof.
  * The gate's `check --baseline` reran them again (about 2 h 15, as the
    Owner supplied).
* **Change.** The CI contract note above describes it. Without
  `SRD_EVIDENCE_FROM`, local runs are unchanged.
* **No timing claim** is made before this PR's CI run.

### Dated claims reconciled

These statements in earlier sections are no longer true:
* **Release and versions** (20 December): "Recorded C25 …, schema 37",
  adapter `-25`, manifest `-18`. Now: recorded C26, schema 38, `-26` and
  `-19`.
* **Loathsome Limbs** (20 December): "still an over-hold", and its needed
  "per-turn Slashing record". The record is built. A typed Troll's Slashing
  executes. The hold remains only on an untyped binding.
* **Ordinary Magic Resistance** (20 December): "refuses every save for 34
  holders". It now refuses only an unclassified effect, plus the Legendary
  Resistance holders and the Archmage cases above.
* **Fighting Style** (20 December): "Which feat a gained style takes is
  still unjudged", and that it "needs a reviewed typed successor". C26 types
  it, and setup, the sheet and Fighter 2/5 judge it. Only the
  Ability Score Improvement route remains.
* **M4 "executing Loathsome Limbs"** (20 December). It executes now for a
  typed Troll. The limb's rolled HP, its map token and Troll Spawn remain.
* **Certification gaps** (21 December cert notes): "the Troll templates and
  a style's feature record are not certified in play". Both were certified
  by 22 December. Untyped regenerators still certify nothing, as since C21.

### M1: outstanding besides the Owner playtest

1. **This PR's gates:** the full suite with coverage on the final head
   (including fixture fallout from the new style choices); pip-audit;
   detect-secrets; CI, including the first proof of the shard-evidence
   design; and Codex review.
2. **Inventory:** the C26 write, the linked-proof run and
   `test_srd_inventory.py`.
3. **Open test pins:**
   * `test_heroic_inspiration_award_on_published_release.py:143,149` still
     pins C25 (recording owner).
   * The three `test_regeneration.py` C25 holds were restated by the AC1
     session on 22 December. No run of them is recorded.
4. **Track residue:**
   * the Ability Score Improvement style route;
   * no Paladin or Ranger style attack;
   * Champion 7's Improved Critical refusal;
   * Legendary Resistance;
   * the Archmage's conditional immunity;
   * Exhaustion without a delivered Turn;
   * from the Troll README: the limb's 14 HP instead of 4d6, no map token
     (#211), no Troll Spawn, temporary HP counted as Slashing, and Slashing
     outside an active turn uncounted.
5. **Unchanged from 20 December:** items 3–9 of that list, and the AC2
   residue besides Fighting Style.

### Decisions for the Owner (no ruling recorded)

* **Exhaustion 6 by severance.** As built, it kills no Troll, because
  Regeneration's "dies only if" supersedes Exhaustion's death. This is
  unreachable in play today.
* **A pending style.** It is shown as a choice, not also as a grant
  problem.
* **The `guarded_refusal → open` moves** for Archery and the Troll.
* **Uncertified untyped regenerators** (C21).

**Not claimed.**
* Any row closure or playable claim, the M1 exit, or Owner acceptance of C26
  or of M1. Closure of #231 is not claimed either.
* CI, full gates, Codex review, the inventory write, publication,
  activation and any CI speedup.
* Graphify was not run for this documentation update.

## M1 current status (playability evidence, 22 December 2026; `crd-15d/m1-playability-evidence`)

This supersedes every earlier status section, and both earlier M1
outstanding lists, where they differ. It describes the uncommitted working
tree on `4625fc4f` (the merge of #259).
* Every result below is a focused diagnostic, not CI, a full gate, Codex
  review or acceptance. No row closes. Nothing is recorded, published or
  activated. M1 is not claimed met or accepted.
* **#259's gates are resolved.** CI run 51210244489 on the merge `4625fc4f`
  passed 12 of 12 jobs, with 95% coverage, in about 3 h 15. The C26
  inventory write landed with it (header `15b-d20-26`).
* **This PR's gates have not run.** The coordinator runs the full gates
  next; the PR states their results.

### Binding

Recorded C26 (`e2a302e9-ace9-542f-93cb-ba29ed6a16ca`) and manifest
`15b-manifest-19` are unchanged. The adapter moves `15b-d20-26` → `-27`
for runtime behavior only. The recertification passed for 25 executable
operations, with no governing set, pin or exclusion moved
(`review-15d-m1/m1-cert/`).

### What changed, with evidence

| Change | Evidence |
| --- | --- |
| **Unmade Weapon Mastery.** An attack with a weapon a pending pick could cover refuses by name before any die. The player can complete the pick on the sheet (HTTP witness). | `m1-play/` item 1, `m1-legality/` §3 |
| **Conditional creature defenses.** The Archmage's and Vampire Familiar's conditional Charmed Immunity and the Half-Dragon's chosen resistance no longer refuse unrelated damage. | `m1-play/` items 2, 2b |
| **Protective Magic (Archmage, Mage, Lich).** An attack-roll hit was dealt with Shield silently not offered. It now refuses by name before any die while a Reaction and use may remain, and plays otherwise. | `m1-play/` item 2c, `m1-ac/` |
| **Legendary Resistance (32 holders).** A save refuses only when a die could fail it. | `m1-play/` item 3 |
| **Relentless Endurance, non-acting Orc.** A later operation is preflighted on the summed earlier bounds (seam witness). | `m1-play/` item 4 |
| **Invisible Stalker.** Its typed standing Invisible is read at Initiative (start and join: `2d20kh1`, one d20 under surprise) and by both attack directions. An attack on or by it refuses by name before any die (sight is not executable). Nothing is persisted. | `m1-profiles/`, `m1-play/` item 2d |
| **Initiative for the 336 profiles.** Each printed value is checked against its source and binding, and each profile is rolled at both doors, with omission controls. | `m1-profiles/` |
| **Sheet repair and the ASI style route.** Identical faulty entries clear in one request. A Fighting Style feat taken through an Ability Score Improvement is judged at setup, revision and repair, and plays. | `m1-legality/` §1–2 and runtime |
| **71 creation/advancement rows and duplicate Heroic Inspiration.** The rows are assessed one by one, and the duplicate has a recommended disposition. | `m1-proofs/` (`STATUS.md`) |
| **AC1.** New scans and rows, with a coverage statement for "AC1 recurrence protection". | `m1-ac/`, `issue-15d-ac1-contributor-comparison.md` ("M1 playability batch") |
| **Integrated inventory refresh** (not written). | `m1-evidence/` |

### Dated claims reconciled

These statements in earlier sections are no longer true:
* **Invisible Stalker at Initiative (`:396`):** "+7 (22) rolls +7 with one
  d20". The source gives Advantage (`rules-glossary.md`:992), so it rolls
  `2d20kh1`.
* **Stalker in attacks (`:833`):** "the attack path does not read it". It
  now does, and refuses. The creature-XP `unapplied_defense` hold stays, but
  its docstring reason (`test_creature_reward_family.py`:25) is stale.
  *Later (M2, C29 senses): the attack no longer refuses; an attacker who
  can't see it has computed Disadvantage. The XP hold still stands pending a
  review of the held templates; see "Invisible Stalker now" in the M2
  section.*
* **Legendary Resistance (22 December, #259):** "the six holders still
  refuse every route". C26 types 32 holders, and they refuse only as above.
* **Archmage conditional immunity (22 December):** "a possible sibling
  over-refusal". It is fixed. The Archmage's hits are now held by
  Protective Magic while a use may remain.
* **AC2 and track residue (item 4 of the 20 and 22 December lists):**
  * "an unmade Weapon Mastery is unguarded in play": it is refused;
  * "two identical faulty cantrip entries need two requests": one request
    is enough;
  * "the Ability Score Improvement style route": it is judged and plays;
  * "no Paladin or Ranger style attack": witnessed at the adapter. Those
    level gains stay unadmitted.
* **Relentless Endurance on a Multiattack's second operation:** it is no
  longer refused outright.
* **Open test pins (22 December, item 3):**
  * the Heroic Inspiration award test already pins C26;
  * the `test_regeneration.py` C25 holds are deliberate negative controls,
    and ran (61 passed, `m1-cert/`).
* **The Heroic Inspiration duplicate and items 6 and 9 (20 December):** they
  are restated in the list below.
* **Stale elsewhere, left to its owner:** the AC1 catalogue's
  `magic_resistance` finding (`ac1_contributors.json`:3777) still says
  "the 6 with Legendary Resistance … still refuse" and that the Archmage
  refuses.

### M1: remaining besides the Owner playtest (supersedes both earlier lists)

1. **Gates for this PR:** the full suite with coverage on the final head;
   pip-audit; detect-secrets; CI; and Codex review.
2. **Inventory:**
   * Every proof is still bound to `-26`, so `test_srd_inventory.py` and the
     linked-proof run fail until the proofs are rebound to `-27`.
   * `m1-evidence/refresh.py` rebinds them and applies the profile, proofs
     and AC1 plans. Its last `--dry` showed 10 pending items, all from peers
     still editing.
   * Then come its attached no-flag run, the write and
     `test_srd_inventory.py`.
3. **Refused or silent legal play (each needs a witness or a precise
   refusal):**
   * **Improved Critical.** Every Champion, and so every Fighter 3+ weapon
     attack, refuses. Executing 19–20 needs a typed successor.
   * **Discovered optional Reactions.** These are silent today, and so
     wrong answers, and stay explicitly open in M1:
     * Parry ×7, Riposte, Whirlwind of Sand, Redirect Attack, Reflexive
       Antennae, Protection and Deflect Missile;
     * Split, Burst of Ingenuity, and Shield against Magic Missile.

     Counterspell waits on a character spell route. Only Protective Magic is
     guarded.
   * **Protective Magic's hold** refuses every hit, including one that +5 AC
     could not turn. A refusal, as against silence, reveals whether a
     Reaction or use remains. Detail withholding on a hidden attack is
     untested.
   * **Legendary Resistance's choice** after a save that can fail, and death
     saves, still refuse.
   * **Over-holds:**
     * the Archmage's Charmed refuses with no Mind Blank;
     * Rakshasa Piercing;
     * the Vampire Familiar's unread exception;
     * Relentless Endurance ignores Temporary Hit Points, and its
       non-acting witness is seam-level.
   * **The Invisible Stalker's attacks** refuse by name, both ways. Its
     Wind Swipe refuses earlier.
   * **Four spell-created profiles** (Find Steed; Giant Insect, Animate
     Objects, Summon Dragon) are proven at the seam only. Sequencing them
     against "in a legal encounter" is the already-recorded open Owner item.
     The Giant Fly and Avatar of Death are created only by unexecuted items.
   * **Exhaustion** has no delivered Turn. Passive scores and escapes are
     unaudited.
   * **Troll residue:** the limb has 14 HP instead of 4d6; there is no map
     token (#211) and no Troll Spawn; Temporary Hit Points count as
     Slashing; out-of-turn Slashing is uncounted.
   * **An Opportunity Attack or Retaliation** with an uncovered weapon
     refuses its Turn. This is unwitnessed.
   * **An award beside a contest** is still refused before any die.
4. **Creation and advancement** (`m1-proofs/STATUS.md`):
   * 16 runtime gaps: ability-score generation, languages, the background
     feat, starting equipment, XP against level, Passive Perception, spell
     DC and attack, species size and trinkets;
   * 11 `no_play_mechanic` rows need dispositions;
   * `bonus_feats_at_level_20` carries an M1 label;
   * a player character can be `unaligned`;
   * there is no ASI chooser, because level 4 is unadmitted;
   * the other ten classes' ASI rows are unlinked;
   * the multiclass sheet view raises without `level_history`
     (pre-existing).
5. **The Heroic Inspiration duplicate:** a reviewed disposition is
   recommended (lost, with no second player character under the
   single-sheet session). Its row stays open, and two sibling notes are
   stale.
6. **Owner records, unchanged:**
   * the ADR-015b status note and its ledger exception;
   * the earlier readings under "Surfaced for the Owner";
   * the four decisions under "Decisions for the Owner" (22 December).

**Pins and links to carry:**
* `tests/pipeline/rpg/test_m1_playability.py` is untracked. The AC1
  catalogue and its probe import need it in the same commit.
* The C26 counts pinned by the catalogue (32 Legendary Resistance holders,
  4 conditional defenses) and by the profile evidence (323 / 8 / 1 / 4;
  332 printed lines).
* The `m1-profiles` and `m1-proofs` TAGs name `-27`.
* `monsters.parts_of_a_stat_block/initiative`'s note should mention the
  Stalker's Advantage.

**Not claimed.** Any row closure, the M1 exit, Owner acceptance, closure of
#231, this PR's gates, the inventory write, publication and activation.
Graphify was not run for this update.

## M1 current status (creature Reactions, 23 December 2026; `crd-15d/m1-creature-reactions`)

This supersedes every earlier status section, and the 22 December
outstanding list, where they differ. It describes this PR's tree on
`51525934`.
* Results here are focused diagnostics. The inventory proof, full gates, CI
  and Codex review outcomes are in the PR, not here.
* No row closes. No Reaction executes. Nothing is recorded, published or
  activated. M1 is not claimed met or accepted.
* **#260** merged as `51525934`. As relayed: 12 checks green, 95% coverage,
  2 h 52 m 49 s on `aab78fbe`. Its inventory header is `15b-d20-27` /
  `15b-manifest-19`.

Evidence is in `review-15d-m1/`:

| Directory | Covers |
| --- | --- |
| `m1-hit/` | attack-roll Reactions |
| `m1-split/` | Split, and Relentless Endurance's Temporary Hit Points |
| `m1-reactive/` | Reactive, Reactive Heads, provokers and unseen-reactor redaction |
| `m1-burst/` | Burst of Ingenuity, including overridden authority |
| `m1-contract/` | GameMaster contract v50 |
| `m1-more/` | AC2 level order |
| `m1-reactac/` | AC1 |
| `m1-reactcert/` | certification |
| `m1-reactinv/` | inventory refresh |
| `m1-reactdoc/` | this integration, and stale-claim signposts |

### Binding

* **Release.** Recorded C26 (`e2a302e9-ace9-542f-93cb-ba29ed6a16ca`) is
  unchanged. No recorded fact moved.
* **Versions** (verified, `m1-reactcert/`):
  * `15b-manifest-19` → `-20`: exactly nine operations' fingerprints move.
    These are the check, save, contest, Initiative, encounter-entry,
    `stabilize` and `begin_turn` operations, whose rollers Burst reads.
    They now govern `glossary.reaction/reaction`.
  * `15b-d20-27` → `-28`, for the runtime changes below.
  * No other set, pin or exclusion moved.
* **Code-held Reaction tables.** These are `hit_reactions.OWN`, `BYSTANDER`
  and `EVERY_TURN`, `split.TERMS`, `reactions.EXTRA_OPPORTUNITY` and
  `burst.TEMPLATES`.
  * Tests pin them to the source.
  * The reviewer verified them against SRD 5.2.1 for guarding purposes
    (23 December). Their words: "no Owner ruling needed for guards or
    confirmed level evidence".
  * The tables authorize holds only, not execution.
* **Prompt v50.**
  * `auras_in_range` has a rule per marker.
  * The scene marks a sphinx `check_save_reaction`.
  * `[]` asserts that no holder applies. It is never a decline.

### Delivered, guarded and unresolved

**Preserved ordinary play (over-refusal controls, not new delivery).** These
cases rolled before this batch and still roll beside the new holds. Each is
witnessed at the seam, and those marked † also through a delivered Turn.
* **Parry and Riposte** against a ranged or thrown attack.
* **Deflect Missile** against melee, or when its Recharge is spent.
* **Any holder** that is dead, unable to react, or whose Reaction is spent.
  An Incapacitated Knight rolls (†).
* **The Marilith's Parry** after a Reaction taken in the active turn.
* **Split** with a bound that cannot Bloody the ooze, under 10 Hit Points,
  or with its Reaction spent.
* **Burst** with both uses spent, the list stated `[]` (†), or beside an
  attack roll.

**Delivered (changed behaviour).**
* **Relentless Endurance's Turn gate** now counts Temporary Hit Points.
* **`taken_in_turn`** is recorded on a spent Reaction.
  * Replay reproduces it.
  * A legacy record dumps in its stored form, so a paused sequence resumes.
* **Prompt v50 and the scene marker** (see Binding).
* **Damage bounds.** Weapon bounds now equal the most a roll can total
  (critical multiplier and typed minimum). A creature attack's conditional
  term counts only when facts fixed before the die leave it reachable.
* **AC2.** A sheet with classes and no `level_history` asks for the level
  order and offers a repair path. Before, a multiclass sheet raised a 500
  and a single-class sheet blocked advancement. The order is pre-filled for
  a single class, and the player confirms it.
  * Evidence: an HTTP test, and the frontend component tests.
  * As relayed, strict `tsc`, formatting and the three component tests
    were rerun green, and the regenerated OpenAPI TypeScript matches
    `schema.ts`.

**Guarded: a precise refusal before any die or mutation, row open.** Each
has a controlled negative (its table emptied → silent) at the seam. Each
also has one in AC1, except provokers.
* **The target's own Reaction to an attack roll** (`hit_reactions.OWN`):
  * Parry ×7, Riposte, Whirlwind of Sand, Redirect Attack, Reflexive
    Antennae and Deflect Missile;
  * on both attack `prepare` routes, which by route argument covers
    Opportunity Attacks, Ready, Retaliation, Cleave, Nick and Multiattack.
    Those routes are not separately witnessed, except the Multiattack
    preflight case;
  * delivered Turn: a Fighter's Club at a Knight. A hidden Turn withholds
    the detail.
* **Protection (Shield Guardian, bystander).** Named, it refuses; unstated,
  it asks (`missing_state`); `[]` checks.
* **Split.** It refuses Lightning or Slashing at any amount, and damage
  whose bound (with the Turn's earlier bounds) could Bloody the ooze.
  Production path: a 12/12 jelly refuses with Hit Points unchanged and no
  XP.
* **Burst of Ingenuity.** It covers every check, save, contest and
  Initiative roller, and the fall's Relentless Rage save, while a story
  Sphinx of Wonder can answer.
  * Its own roll refuses whatever is named.
  * Another roller's unstated list asks.
  * Delivered: an Athletics check gives `PIPELINE_ERROR`, and the same check
    with `[]` is delivered.
  * Under overridden authority:
    * a fall save that rolls only because the sphinx's Reaction is spent
      certifies the Reaction rule;
    * a house-ruled sphinx refuses `INCOMPATIBLE_CERTIFICATION` wherever
      it bears on the roll.

    Both were fixed after review (`m1-burst/`, "Overridden authority").
  * A standalone death save is not a gap. `adapter.py`:902 refuses it
    alone, and a dying subject's save goes through `begin_turn`, which is
    covered.
* **Reactive (Marilith).** Its Opportunity Attack refuses on a Reaction
  spent on an earlier or unrecorded turn, or one that would end its Ready.
  Its Parry is held unless spent in the active turn. `taken_in_turn` is
  recorded, a legacy sequence resumes, and replay matches.
* **Reactive Heads (Hydra).** Its Opportunity Attack offer refuses when its
  one recorded Reaction is spent, when it holds a Ready, or when one move
  gives more than one trigger.
* **Provokers.** A GameMaster creature's route past a spent Marilith
  (earlier turn) or a spent Hydra is refused as provoking. It is witnessed
  at the seam only: there is no delivered Turn and no AC1 case.
* **Unseen reactors.** If the party cannot see the reactor, a Sojourner
  move's Reactive or Reactive Heads refusal reaches the player in a generic
  form. The precise refusal is kept as the cause. A seen reactor's refusal
  is unchanged. Evidence: a delivered Turn (`m1-reactive/`, round 4).

**Qualified claim.** "Each profile is rolled at both doors" (22 December)
still holds at the adapter. Through the service, a Sphinx of Wonder with a
use left or unrecorded now refuses its own `start_encounter` and
`join_encounter` Initiative, and rolls when both uses are spent.

**Unresolved: residual wrong answers and missing precision.**
* **Wrong answers still possible:**
  * A GameMaster's `[]` while a roster start-turn aura or Aura of
    Authority is in range silently omits it. Those holders have no scene
    marker (m1-contract residual 1).
  * `[]` for Burst or Protection is taken as the GameMaster's spatial fact,
    with no map cross-check.
  * Split has no resolution backstop. A future damage addend outside the
    bounds could Bloody it silently.
  * A paused Relentless Rage fall save does not recheck the sphinx's
    revision or position on resume.
  * Past history cannot be audited:
    * moves where a spent Hydra was passed over before the guard;
    * a Marilith Ready dropped by an earlier take.
  * Protection's story-wide discovery runs through Bound's table
    (`service._shared_holders`). Executing or removing Bound would silence
    it.
* **Over-holds (refused legal play):**
  * every hit that a Reaction could answer, including one the AC bonus
    cannot turn (AC1 case 1);
  * every earlier-turn Marilith, and every spent Hydra (its heads are
    unrecorded);
  * legacy `taken_in_turn` records, read as an unknown turn;
  * conditions never ruled out:
    * Parry and Riposte's "while holding a weapon";
    * Redirect Attack's ally;
    * the Rust Monster's metal;
  * Protection's 5 ft, approximated by Bound's 60 ft;
  * a fall outside a tracked encounter beside an able sphinx;
  * story-wide burden: any able sphinx in the story makes every check, save
    and Initiative fail without a list, and there is no re-ask.
* **Precision not audited:**
  * Protective Magic still reads projected conditions (no reachable case).
  * Other Reaction reads were not audited for projection (see the
    preflight comment, `service.py`:2829–2841).
* **Disclosure (AC6).**
  * In a shown Turn, a refusal reveals whether a Reaction or use remains,
    and Split's refusal reveals its Hit Point band.
  * These pre-existing refusals on the move path still name tokens read
    from the true map, which can include unseen ones:
    * darkness;
    * unmeasurable distance;
    * an unread creature.

    The batch did not change them, and whether to redact them needs its
    own decision.
  * A misnamed list can show a creature's uuid in the summary. This also
    predates the batch.
* **Untested in play.** A multiclass sheet with no order is refused by name
  in an operation. That is read from the code; no Turn tests it.
* **Re-ask promises.** `enemies_within_10_feet` and `target_is_enemy` still
  promise a re-ask that does not exist (m1-contract residual 5).
* **Unreachable, open:** Shield against Magic Missile, and Counterspell.
  * No route casts Magic Missile, and `pipeline/rpg` has no match for it.
  * There is no character spell route, and creature spellcasting is
    excluded.

**Future GameMaster and player choices, and state gaps.** None is built.
Each choice needs schema, prompt, validation and an audit event.
* **A typed take-or-decline route for creature Reactions.** It lifts every
  over-hold above legally. `decline_reaction` today admits Opportunity
  Attacks only. A pre-die choice cuts against "no forced choices", so a
  post-roll route is the better shape.
  * A familiar or Pact of the Chain sphinx's Reaction is the Sojourner's.
* **Reactive's duration.**
  * 15b-42 keeps a spent Reaction until the taker's next turn. It allows
    one record per combatant, and a Ready ends on any take.
  * Executing the per-turn regain needs an ADR-015b 15b-42/48
    reconciliation.
* **Reactive Heads.** No state records the head count, or the
  Opportunity-Attack-only Reactions it gives. Executing it needs both.
* **Executing Split.** This needs:
  * a typed successor;
  * the GameMaster's choice;
  * a size field;
  * creation at the original's count;
  * map tokens (#211).
* **Burst's +2.** This needs a controller decision route and ordering
  against other post-roll alterations.

### Dated claims reconciled

These statements in earlier sections are no longer true:
* **"Discovered optional Reactions … silent today"** (22 December, item 3).
  All ten are guarded, and Reactive, Reactive Heads and provokers are
  added. Only Shield and Counterspell remain, and they are unreachable.
* **"Relentless Endurance ignores Temporary Hit Points"** (item 3). It
  counts them now. The non-acting witness is still seam-level.
* **"The multiclass sheet view raises without `level_history`"** (item 4;
  `m1-legality/README.md`:203). It is fixed.
* **Inventory "bound to `-26`"** (item 2). #260 rebound it to `-27`. It now
  needs `-28`/`-20`.
* **The service preflight comment** said "refusal paths only grow with a
  subject's conditions". That was false for Reaction holds, and the comment
  is corrected (comment only).
* **Stale lines in this batch's lane READMEs** are signposted in
  `m1-reactdoc/README.md`. The lane files themselves are kept as written.

### M1: outstanding besides the Owner playtest (supersedes the 22 December list)

1. **This PR's gates, CI and Codex review:** see the PR.
2. **Inventory:**
   * rebind proofs to `-28`/`-20` and link this batch's evidence
     (`m1-reactinv/`). The final proof and write are in the PR;
   * update the three sphinx Initiative documents (`m1-burst/` item 3);
   * a disposition per Reaction row: `open` or `guarded_refusal`.
3. **Refused or silent legal play.** This covers the guarded and
   unresolved items above, and these, carried from 22 December:
   * Improved Critical (every Champion and Fighter 3+ attack);
   * Protective Magic's over-hold;
   * Legendary Resistance's choice after a save that can fail, and death
     saves;
   * the over-holds on the Archmage's Charmed, Rakshasa Piercing and the
     Vampire Familiar;
   * Relentless Endurance's seam-only non-acting witness;
   * the Invisible Stalker's attacks and Wind Swipe;
   * four spell-created profiles at the seam;
   * Exhaustion with no delivered Turn, and passive scores and escapes
     unaudited;
   * the Troll residue;
   * an Opportunity Attack or Retaliation with an uncovered weapon;
   * an award beside a contest.
4. **Creation and advancement** (`m1-proofs/STATUS.md`): unchanged, except
   that the multiclass view crash is fixed.
   * 16 runtime gaps;
   * 11 `no_play_mechanic` rows;
   * `bonus_feats_at_level_20`;
   * `unaligned`;
   * no ASI chooser;
   * the other ten classes' ASI rows.
5. **The Heroic Inspiration duplicate:** unchanged.
6. **Open gaps carried for later decision** (no ruling recorded):
   * the GameMaster's Reaction decision route;
   * Reactive's duration (15b-42/48);
   * the Hydra's head count;
   * redaction of the pre-existing move-path refusals;
   * the 22 December Owner records, unchanged.

**Not claimed.** This status claims none of the following:
* any row closure or playable claim;
* executing any creature Reaction;
* the M1 exit;
* Owner acceptance;
* closure of #231;
* publication or activation.

Graphify was not run for this update.

## M1 current status (Reaction choices on C27, 24 December 2026; `crd-15d/m1-reaction-choices`)

This supersedes the 23 December outstanding list, and earlier status
sections where they differ. It describes this PR on `08ffd5e7` (#261
merged).
* The results below are focused diagnostics. Full gates, CI and Codex
  review outcomes are in the PR.
* The PR, its proposed ADR-015b amendment (15b-52) and the M1 playtest
  remain under Owner review. M1 is not claimed met or accepted.
* No row closes and no full playability is claimed. Nothing is published
  or activated.

### Binding and authority

* **Release C27.**
  * Projection `25e1654b-2db5-5d8a-b340-f0a060407f29`, schema 39.
  * Oracle `srd-5-2-1-corpus-8781d4e0-a3b-c27.json`, SHA-256
    `919da727a285b704fd216b4f9b7795d7364a26fb6f370e1c7ab3ca89628f392b`.
  * Recorded 2026-12-25T06:55:56Z. Codex approved it under the Owner's
    standing delegation.
  * It is the selected release. Recorded C26 (`e2a302e9-…`) is superseded
    by digest, and `CERTIFIED_RELEASE` names C27.
* **Versions.** `15b-manifest-21` / `15b-d20-29`.
  * Six operations may now decide a Reaction after the die: `weapon_attack`,
    `creature_attack`, `fixed_dc_check`, `difficulty_check`, `tool_check` and
    `creature_save_effect`.
  * They now govern `play.actions/reaction_timing` and
    `glossary.ready/readied_reaction`, so their fingerprints move.
  * No other operation, fall or award pin moved.
  * Slow Fall keeps its existing `slow_fall_reaction` fall pin. Its timing
    is not re-governed, and no decision is pending on it.
* **Typed authority only.** A response's parameters come only from the
  holder's own bound, certified C27 fact:
  * `creature_roll_bonus_reaction` (Burst of Ingenuity);
  * `creature_hit_armor_class_reaction` (the seven Parries);
  * `creature_reaction_allowance` (the Marilith's Reactive).

  The rules for these facts:
  * No code table executes. The name tables remain discovery keys only, so
    a C26-bound story still holds.
  * A malformed, unsourced, duplicated or override-supplied fact refuses.
    An override that touches the template refuses
    `INCOMPATIBLE_CERTIFICATION`.
  * The tests read the real typed C27 facts. The schema-39 stand-ins are
    retired, and only controlled negatives edit a real fact.
* **Reactive on a Sojourner's move.** The Sojourner-move route runs under
  no operation certificate, a pre-existing #211 gap. A renewed Reaction, or
  a kept Ready, offered on that route therefore certifies the Reaction rule
  as `decline_reaction` pins it, and refuses otherwise.
* **State.** `ReactionSpent.every_turn` marks a record that kept a Ready.
  It is omitted from the dump when false, so older documents are unchanged.
* **Prompt v51.** It adds the forced `decide_reaction` tool and the
  creature save effect's `reaction_coverage`.

### Reactions by holder and surface

Status key:
* **executes**: built and witnessed on C27; credit follows Owner review;
* **held**: a precise refusal before any die or mutation, and the row stays
  open;
* **unreachable**: wired, but no production path can reach it.

| Holder / Reaction | Answers | Chooser and surface | Status |
| --- | --- | --- | --- |
| Sphinx of Wonder, Burst of Ingenuity (no summon) | a shown ability check or save in `fixed_dc_check`, `difficulty_check`, `tool_check` or `creature_save_effect` | GameMaster, backend only | **executes**: a take adds +2 and spends a use and the Reaction; a decline is recorded. For a creature's save effect, the GameMaster states range per saver in `reaction_coverage`, as a spatial fact. One eligible sphinx with exact coverage is asked on each covered save in turn, its own included, until its first take spends its Reaction. **held**: unresolved range; more than one holder that could answer; Initiative, contests and the fall's Relentless Rage save (their totals do not read the bonus); no action-resolution sequence |
| Burst on a Sojourner's familiar (Pact of the Chain, Find Familiar) | the same rolls | the Sojourner, through the generic decision UI: faces and label only on a shown roll. A hidden roll never asks, and the use is kept | **unreachable**: no production path creates a familiar (`CreatureState.summon` has readers only). Acquiring one is M3 spellcasting. The route is witnessed from a legal seeded familiar |
| Parry ×7 (the Knight and six others: +2/4/3/2/5/2/2) | a melee attack roll that hits, is not a natural 20, and totals below AC + amount | GameMaster, backend only: `take`, `decline` or `inapplicable` | **executes**: a take turns the hit into a miss, so no damage die is drawn. A ranged attack, a thrown weapon's included, does not trigger Parry, so it rolls as an ordinary attack and is not held. **held**: no action-resolution sequence; a Turn whose move triggered Opportunity Attacks; an attack after a turn's start that followed an earlier attack in the same delivery; a record naming no turn; Reactive known only by name while holding a Ready |
| Marilith, Reactive (typed per-turn allowance) | one Reaction on every turn of combat | GameMaster | **executes**: renewal on a later turn; a Ready kept beside a different Reaction; a second take in one turn refused. **held**: a record naming no turn, and name-only (C26-bound) cases |
| Riposte, Whirlwind of Sand, Redirect Attack, Reflexive Antennae, Deflect Missile, Protection (Shield Guardian), Reactive Heads (Hydra), Split | as on 23 December | GameMaster | **held**, unchanged |
| A player's Retaliation (Berserker), answered by the GameMaster's Parry | Retaliation's attack against the Knight | the Sojourner takes Retaliation; the GameMaster answers the Parry on the delivering Turn | **executes**: see Evidence |
| Shield, Counterspell | Magic Missile, a spell | n/a | **unreachable**: no casting route (M3) |

No Sojourner-controlled Parry holder exists. The generic decision UI would
serve one. `inapplicable` is a GameMaster-only answer and is never served to
a player.

### Decision paths

1. **The GameMaster in the same adjudication** (before any Sojourner pause).
   The pass asks once with the forced `decide_reaction` tool, on its own
   request plus one block. The stable prefix is reused, and the usage is
   summed into the pass. It then resolves again, serving the dice already
   drawn (snapshot equality checked). Each restart folds only the steps
   not yet accepted. So a run with several GameMaster questions serves
   every accepted die and answer exactly once, and its question numbering
   does not drift.
2. **The GameMaster after a Sojourner pause** (their die, a reroll, or
   their familiar's choice).
   * The advancement calls no provider. It commits the pause with chooser
     `gamemaster` and reports the sequence ready for narration, with no
     pending decision.
   * `submit_decision` refuses a GameMaster snapshot.
   * The delivering Turn asks the GameMaster, then calls
     `ActionResolutionService.answer_gamemaster`. The answer is
     compare-and-set on the revision, with the offered option checked.
   * The Turn then delivers: the final delivery, or a delivery checkpoint
     (15b-50) if the Sojourner is asked again.
3. **The Sojourner.** The decision view offers `take:<holder>` and
   `decline`. The answer goes through `submit_decision` and is replayed from
   the ledger.

The step number shown to the Sojourner counts only their own dice and
choices, so a GameMaster answer, a decline included, does not move it.

**The GameMaster's weapon attestation (Parry).**
* A `take` or `decline` must name the weapon the holder is holding.
* No weapon established in hand is `inapplicable`. It is recorded and
  replayed as itself, never as a decline.
* The weapon names on the question are hints only. Any weapon held
  qualifies.

### Audit contract

* **The roll event** is immutable. It keeps the die, the base AC or DC, and
  the outcome as rolled.
* **A direct record** is a GameMaster answer in the same adjudication, with
  no sequence, written by `orchestrator/service.py`.
  * Its `dc` is the **base AC**.
  * Each take is stated in its provenance as `reactions[]`, with `added`,
    `response`, `chooser` and `die`. Every answer is under
    `reaction_decisions`.
  * The record's total and outcome are the answered result.
* **The sequence ledger-derived audit row.**
  * A roll bonus is a `reaction` modifier, so the total is the face plus
    the row's own modifiers.
  * An AC bonus makes the row's `dc` the **effective, raised AC** that the
    outcome is judged against.
  * A die rerolled before the Reaction states the take once, on its last
    reroll's row.

### Out-of-character roll evidence

* **Ledger-backed rolls.** Where a take was delivered, the reader proves it
  from the record's takes against the proved die:
  * the Sojourner's own Burst is `PUBLIC`, with the amount it added;
  * a GameMaster's take, or any Parry, is `INTENDED_HIDDEN`. The raised AC,
    the holder and the amount are never emitted.
* **Direct GameMaster records** (no sequence) are unprovable. They stay
  `UNVERIFIED`, as every sequence-less roll does. They never state the raw
  die as final, and never name a holder, an amount or a raised AC.

### Evidence (focused diagnostics only)

* **A player's Retaliation answered by the GameMaster's Parry**
  (`tests/pipeline/orchestrator/test_retaliation_parry_turn.py`), **4
  passed**.
  * It runs under production orchestration. Only the dice and provider are
    scripted, with the index and holdings rig used by the existing
    Retaliation Turn tests. No summon is involved.
  * The authority is recorded C27 (the Knight's typed Parry) and C23
    Retaliation.
  * The announce Turn pauses for Retaliation, and a fresh service reloads
    the pause.
  * The player takes the attack. The GameMaster's question is held
    privately, with no provider call.
  * The delivering Turn asks once and applies the answer.
  * From the store: the Knight takes 2 on a declined Parry and 0 on a
    parried attack, and each Reaction is spent only when taken.
  * The resumed audit row's `dc` is AC + 2 on a take.
  * A replayed resume is refused and changes nothing.
  * Player surfaces never name Parry or the Knight, and a hidden attack is
    omitted from the announce views.
  * Cases: shown take/take, shown take/decline, hidden take/take, and shown
    let-go.
* **Delivered Turns** (`test_reaction_choice_turns.py`,
  `test_parry_turns.py` and `test_gamemaster_resume_turn.py`, all under
  `tests/pipeline/orchestrator/`), **22 passed** on C27. They cover:
  * the GameMaster's Burst and Parry take, decline and `inapplicable`;
  * the familiar's pause, reload, take and decline on resume with no second
    die;
  * a player-rolled d20 followed by the familiar's question;
  * a stale submission refused;
  * a blocked resume rolled back and delivered once on retry;
  * hidden checks never asked;
  * Parry's pre-die hold where no decision can be asked;
  * audit rows whose total equals the face plus their stated modifiers.

  The familiar belongs to a legal Warlock 1 with Pact of the Chain, seeded
  as stored state. No summoning route is added.
* **An independent focused run, 55 passed.** It covered the three files
  above, `test_retaliation_parry_turn.py`, `test_m1_reactive_turn.py` and
  `tests/pipeline/rpg/test_gamemaster_resume.py`.
  * The last of these includes two GameMaster questions in one run. It
    checks that exactly three dice are drawn and that each step and answer
    is held once, including after a further restart.
* **The seam and authority**: `test_reaction_choices.py`,
  `test_burst_of_ingenuity*.py`, `test_m1_hit_reactions.py`,
  `test_m1_reactive*.py` and `test_coordination.py`. They cover positives
  on the real selected index and the controlled negatives above.
* **AC1.** Every Reaction-row case matches. This includes the
  typed-authority bypasses: removing the C27 fact reports each executing
  family, and also emptying the name tables reports it as an omission.
* **Frontend.** `RpgPendingInteraction.test.tsx`: 31 passed, typecheck
  clean.

### Accepted M1 limitations

* **A provider refusal on a later GameMaster ask.** The refusing pass
  leaves no result, so the usage of earlier asks in that Turn is not
  reported on it. The Turn has failed and is not billable. This is carried
  for M1, with no billing-policy change.
* **A hidden roll never asks** the Sojourner about their familiar's
  Reaction, and the use is kept. This is the standing default for hidden
  limited resources.
* **A reload while a GameMaster question waits** shows the ordinary
  "Narrate the resolved action" control. A reload never resumes by itself
  (15b-32).

### Dated claims reconciled

These statements in earlier sections are no longer true:
* **23 December: "No Reaction executes."** Burst (GameMaster), Parry ×7
  and the Marilith's renewal now execute on C27.
* **The over-hold on "every hit that a Reaction could answer"** (AC1
  case 1). It is lifted for Parry, which is now asked after the die.
* **The over-hold on "every earlier-turn Marilith".** It is lifted under
  the typed allowance. A record naming no turn stays held.
* **Parry's "while holding a weapon" never ruled out.** The GameMaster now
  attests it on the question. Riposte stays held.
* **"Burst's +2 needs a controller decision route", "a typed
  take-or-decline route" and "Reactive's duration needs a 15b-42/48
  reconciliation".** All three are built, and 15b-52 is proposed for them.
* **"The tables authorize holds only."** This still holds for the tables.
  Execution reads typed facts, never a table.
* **Inventory "needs `-28`/`-20`".** This PR rebinds it to C27.

### Inventory

This PR rebinds the inventory header to C27:
* projection `25e1654b-2db5-5d8a-b340-f0a060407f29`;
* oracle `srd-5-2-1-corpus-8781d4e0-a3b-c27.json`;
* `15b-d20-29` / `15b-manifest-21`.

It closes **0 rows**. Every Reaction row keeps an open disposition: what
executes awaits Owner review of the PR and playtest, and the rest stays
guarded or open as above.

### M1: remaining besides the Owner playtest (supersedes the 23 December list)

1. **Owner review** of this PR, of 15b-52 and of the M1 playtest. Row
   closures and their evidence links follow that review.
2. **Reaction holds** (the **held** cells above):
   * Initiative, contests and the fall save under Burst;
   * unresolved range, and more than one holder answering one roll;
   * a GameMaster-owned summon, which refuses;
   * distance, which is never measured (range is the GameMaster's stated
     fact);
   * Parry's interrupted-move and same-delivery holds (ranged attacks are
     not held: they do not trigger Parry);
   * Riposte, Whirlwind of Sand, Redirect Attack, Reflexive Antennae,
     Deflect Missile, Protection, Reactive Heads and Split.
3. **Production acquisition gaps.** No familiar can be acquired, and
   Shield and Counterspell have no casting route. Both belong to M3
   spellcasting.
4. **Carried from 23 December:**
   * the GameMaster's `[]` beside a roster start-turn aura or Aura of
     Authority;
   * `[]` for Burst or Protection taken as the spatial fact;
   * Split's missing backstop;
   * the paused Relentless Rage save not rechecking the sphinx;
   * unauditable past Hydra and Marilith history;
   * Protection's discovery through Bound's table, and its 5 ft
     approximated by 60 ft;
   * Redirect Attack's ally and the Rust Monster's metal;
   * a fall outside a tracked encounter beside an able sphinx;
   * the story-wide Burst burden (an unstated list asks);
   * Protective Magic's projected conditions;
   * the AC6 disclosure items, and redaction of the move-path refusals;
   * the untested multiclass no-order refusal;
   * the re-ask promises (`enemies_within_10_feet`, `target_is_enemy`);
   * Reactive Heads' head count;
   * Split's execution needs;
   * the 23 December refused-or-silent list (Improved Critical through an
     award beside a contest);
   * the creation and advancement gaps;
   * the Heroic Inspiration duplicate.
5. **Pre-existing, unchanged:** a creature's readied door is not counted
   in the preflight ledger. Delivery spends it once, and no duplicate
   spend is possible.

**Not claimed.** This status claims none of the following:
* full SRD playability, or any row closure;
* the M1 exit;
* Owner acceptance of the PR, of 15b-52 or of the playtest;
* CI or review results;
* closure of #231;
* publication or activation.

Graphify was not run for this update.

## M1 current status (Reaction resolution on C27, 25 December 2026; `crd-15d/m1-reaction-resolution`)

This supersedes the 24 December list where they differ. It describes the
integrated branch on `87864fde`. Merged #262 includes 15b-52, and this PR
proposes its amendment 15b-53; both await Owner review. No row closes, M1 is not
claimed met, and nothing is published or activated. The test results cited
are focused diagnostics only, not full gates, CI or review results.

### Binding

* Release C27, unchanged (no new oracle).
* Versions `15b-manifest-22` / `15b-d20-30`. `contest`, `start_encounter`
  and `join_encounter` join the Reaction-answer operations; their pins move
  (contest `4138635e…`, start/join `ca2d3783…`), and no other pin moves.
  A test pins that every runtime-answerable operation is certified for it.
* Prompt v52: the top-level `reaction_coverage` for a contest and for
  Initiative; several holders asked in turn.
* Inventory: the header binds C27 with `15b-d20-30` / `15b-manifest-22`
  and the current Reactions exclusion. It closes **0 rows**.

### Resolution rules (SRD 5.2.1 first; no Owner tradeoff found)

* **Several holders add.** No same-name rule covers creature traits, so two
  Bursts on one roll each add 2. Under Simultaneous Effects the turn's
  owner orders simultaneous effects; identical +2s commute, so nothing is
  offered. Each holder decides independently, asked in a fixed order
  (GameMaster holders by id, then the Sojourner's own), which replays
  identically.
* **Contests and Initiative** read the bonus. Range per roller is the
  GameMaster's stated fact; a shared Initiative roll is answered for its
  whole group; ties follow the answered totals and then `tie_order`.
* **Windows.** A take spends the holder's Reaction for the rest of the
  resolution; a turn start in the run renews it as the commit does (own
  turn; a typed per-turn holder every turn). A decline spends nothing. A
  later attack on a Knight that already parried lands with no question. A
  Burst holder whose own turn starts later in the same Turn is asked
  again after that turn start (AC1 `burst_of_ingenuity` case 34, formerly
  an over-hold).
* **Eligibility at binding.** Each Burst holder is judged again on the
  state the die is rolled in. Before this fix, a holder with a timed
  Incapacitated condition, such as Stunned, counted as able at preflight
  because the condition might lapse at a turn edge, and it was then bound
  without a second check. A Stunned sphinx could be asked about a check
  before its stun lapsed, or after an unrelated edge that left it Stunned.
  Now it is asked only once the condition has actually lapsed, and a holder
  with no daily use left is not asked
  (`tests/pipeline/rpg/test_burst_eligibility.py`).
* **Falls.** A fall is scanned at announce for any total one eligible
  reroll could leave. Before this, a reroll that dropped a raging Barbarian
  to 0 HP rolled Relentless Rage's save beside an able sphinx unscanned.
  Where only the reroll could reach the save, this now over-holds.
* **New entrant.** A newcomer sphinx's take on its own entry Initiative is
  applied to the state it is created with in the same Turn (before, the Turn
  failed after the GameMaster was asked). Its Reaction is spent until its
  first turn. The same holds when the start pauses for the Sojourner's own
  Initiative die and is reloaded. The delivering Turn asks the GameMaster
  once per holder and roll, then creates the sphinx once, under the id the
  announcing Turn minted.

### Visibility

| Who | Sees |
| --- | --- |
| GameMaster | Each question: the holder, Reaction, amount and roll facts; the total includes earlier takes on that die, but not which holder took them. |
| Sojourner, own familiar, shown roll | The faces and the roll's label only. Never another holder's answer, an amount, a total, a DC or an AC. |
| Sojourner, hidden roll | Not asked; the use is kept. A GameMaster sphinx is still asked on a hidden Initiative start (backend only). |
| Out-of-character evidence | GameMaster takes are `INTENDED_HIDDEN`. Beside a GameMaster take, only the Sojourner's own +2 is shown. A take on a several-roller operation is `UNVERIFIED`. |
| Player's Initiative line (`adapter.initiative_line`) | Each seen roll's total and the seen acting order. The total is truthful: a GameMaster +2 is in it, unexplained, a numerical anomaly the Owner accepts. It never shows the record's `reaction` key, the holder, its trait or its id. An unseen roll or combatant is left out entirely, so hidden plot and ambushes stay protected. |

### Still held (precise, before any die)

* Burst on the `initiative` operation, a first-aid check, a death save or
  a fall's Relentless Rage save.
* Burst chosen by the GameMaster in a Turn whose move triggered
  Opportunity Attacks. The guard is vacuous for Parry, because on an
  interrupted move every attack targets the mover, a character.
* A fall where only an eligible reroll could reach Relentless Rage's save
  beside a bearing holder: an over-hold (see Falls).
* Every 24 December hold not listed as lifted below.

Lifted:
* contests;
* Initiative at a start or join;
* several holders on one roll;
* Parry after a turn start that followed an earlier attack;
* Burst by a holder whose own turn starts later in the same Turn.

### Evidence (focused diagnostics, 25 December 2026)

These runs were made before final integration and were not repeated on the
integrated tree. A focused run passed 256 tests:
* `test_burst_of_ingenuity.py` (two sphinxes take/take +4, take/decline,
  decline/take; per-roller coverage);
* `test_initiative_burst.py` and the delivered `test_initiative_burst_turn.py`
  (newcomer fold with its negative control);
* `test_burst_contests.py` and `test_reaction_question_budget.py`;
* `test_reaction_choice_turns.py` (a GameMaster and a familiar take on one
  die; the player question carries no GameMaster holder, total or DC;
  unchanged on a replayed resume);
* `test_roll_evidence.py`, `test_c27_certification.py`,
  `test_m1_reaction_prompt.py`, `test_gamemaster_resume.py`; and
* `test_fall_reroll_burst_turn.py`.

A separate pytest run without coverage passed the 5 Parry-window tests:
`tests/pipeline/rpg/test_m1_parry_windows.py` and the delivered
`tests/pipeline/orchestrator/test_parry_window_turns.py`. They cover a take,
after which the next attack lands unasked; a decline, after which the
holder is asked again; and a Marilith renewed at another creature's turn
start.

Added on the integrated branch, and not counted in the runs above:
* `tests/pipeline/orchestrator/test_newcomer_burst_resume.py`. It runs four
  delivered cases: a newcomer or a stored bystander sphinx as the holder,
  each with a take or a decline. Each case uses a player-rolled Initiative
  die, a reload, the GameMaster's question on the delivering Turn, and the
  Writer's Initiative line. The stored bystander is one the player does not
  see.
* AC1 `burst_of_ingenuity` case 34 for the lifted later-own-turn hold, with
  its pair, case 35.
* `tests/pipeline/rpg/test_burst_eligibility.py` (3 cases). A stun lapses at
  the sphinx's own turn start, so only the later check asks it. A stun that
  survives an unrelated edge means no check asks it, even with a take
  scripted.

Limits:
* **Hidden entrant.** A newcomer that is unseen (a hidden map token) is not
  exercised on the resume path.
* **A Parry holder spending its Reaction again in one window is
  unreachable.**
  * The preflight's action economy refuses an attack on a holder inside
    its own turn before any die, so "Parry, then its own Ready" never
    reaches the dice.
  * A creature's own Reaction-spending operation (its Opportunity Attack,
    a Ready firing) exists only as a trigger decision. Triggers are
    admitted only on an interrupted Sojourner move, whose Turn holds no
    attack on a creature.
  * Within a run, a second post-roll take by one holder is refused.
* **Not witnessed end to end:** a delivered own-turn Parry renewal. It
  exceeds the five-proposal limit, and the knockout projection blocks it.
  The renewal is covered at run level.
* **Parry against a moving holder.** No rig witnesses end to end the
  GameMaster's Parry on the Sojourner's Opportunity Attack against a moving
  holder. A Knight cannot move at all (a pre-existing #211 gap).
* **The GameMaster's question** shows a total that includes earlier takes
  on that die, but not which holder took them. A shared Initiative roll
  names one member as its roller, and the prompt says it stands for the
  group.
* Familiars are seeded state; no route acquires one (M3).
* Distance is never measured.
* A contest take's `UNVERIFIED` result follows from code order and is not
  pinned by a test.

### M1: remaining besides the Owner playtest (supersedes the 24 December list)

1. **Owner review** of this PR, 15b-52 and 15b-53, and the M1 playtest.
2. **The holds above**, and the 24 December items not lifted here. The
   carried "paused Relentless Rage save not rechecking the sphinx" is fixed
   on the reroll path, with the over-hold above.
3. **Open:**
   * Falls (unverified): when the Sojourner's move triggers Opportunity
     Attacks, the fall scan reads the landed map without the Turn's creature
     moves. If those moves come before the fall in the fiction, it reads a
     stale sphinx position. This needs a fiction-order decision or #211
     work.
   * Per-die final totals, if several-roller takes should be proved rather
     than `UNVERIFIED` (optional).

**Not claimed:** row closure, the M1 exit, Owner acceptance, CI or review
results, closure of #231, or publication or activation.

## M1 current status (Reaction coverage on C27, 25 December 2026; `crd-15d/m1-reaction-coverage`)

This section supersedes the 25 December "Still held" and "remaining" lists
where they differ. It describes the uncommitted working tree from
`fa3aab04` (#263 merged), as integrated. It proposes ADR-015b amendment
15b-54.
* Nothing is claimed for review or acceptance: no row closes, M1 is not
  claimed met, and nothing is recorded, published or activated.
* No gate, CI or Codex result is claimed here. Those belong to the PR.
* Lane notes are in `.claude-pr/m1-styles-scratch/*29.md`. protect29's
  round 2 governs over its round 1. Where a note differs from the tree,
  the tree governs.

### Binding

* **Release.** C27, unchanged. There is no new oracle, fact or override.
* **Versions.** `15b-manifest-23` / `15b-d20-31`.
  * `initiative`, `stabilize`, `begin_turn` and `death_saving_throw` join
    `_ANSWERING_OPERATIONS`. Only their four pins move.
  * The Reactions line of `EXCLUSIONS` changes.
  * The recert is at `review-15d-m1/m1-reaction-coverage-cert/`.
* **Prompt v53.**
* **Inventory.** It is being rebound from `15b-d20-30` / `15b-manifest-22`
  to `-31` / `-23` (inventory lane). It closes **0 rows**.

### What changed (SRD 5.2.1 first; no new rule semantics)

* **Burst of Ingenuity now answers three more rolls.** It is no longer held
  on the `initiative` operation, first aid's check or a turn start's death
  save (`begin_turn`).
  * **Why these qualify.** Burst triggers on "an ability check or a saving
    throw" (`monsters-A-Z.md`:15976). Initiative is a Dexterity check
    (`playing-the-game.md`:891). First aid is a DC 10 Wisdom (Medicine)
    check (:1243). A death save is a saving throw (:1231–1237).
  * **The death save.** The +2 counts toward the 10. A natural 1 or 20 is
    read from the die's face (:1237), and the holder is still asked on one.
  * **Fixed silent wrong answer.** `lifecycle.roll` used to drop the bonus.
    A take would have spent the use and the Reaction without adding 2.
  * **Certificate gate.** Each route is answerable only while every
    certificate it rests on governs the Reaction-answer rules
    (`service._ANSWERABLE_ONCE_CERTIFIED`). Otherwise the hold returns.
  * **`reaction_coverage`.** These are single-roller routes, so it still
    refuses there (`INVALID_SELECTION`), as 15b-53 provides.
* **New refusal before any die (`rpg/service._moves_alone`).** A
  Sojourner-chosen (familiar) Reaction on a shown roll is refused when a
  creature moves later in the Turn. That question would pause the Turn
  before its last move (15b-50). Hidden rolls never ask, so they are exempt.
* **Map cross-check of stated ranges (`aura_reach`).**
  * **What it does.** Where the landed map places tokens on detailed
    squares, a stated range the map contradicts is refused
    (`INVALID_SELECTION`) before any die.
  * **When a naming is refused:**
    * a holder is named beyond its printed reach of every creature it is
      named for. This covers the roster traits, Burst's 30 ft and Bound's
      60 ft for the Shield Guardian;
    * a Gibbering Mouther (distance only), or a hezrou in reach along a
      line not blocked by Total Cover, is left out;
    * a Sphinx of Wonder is left out while within 30 ft of a roller, or is
      placed in range of a roller the map puts beyond 30 ft.
  * **When nothing is judged.** The map only refuses. It never lifts a
    hold, runs an effect or bypasses a check. Nothing is judged:
    * on a coarse or missing placement;
    * on an unread creature, which never counts as beyond reach;
    * on tokens an earlier operation of the Turn can move (a Push, a
      `creature_move` mover, a planned move or a `follows_move` source);
    * on a Turn interrupted for Opportunity Attacks or a triggered Ready;
    * on a resumed sequence. The check ran at announce, and the map is not
      re-read, so a map change between pause and resume is not rechecked.
  * **Omissions.** An omission is judged only for a holder that surely
    works and that no earlier operation can change. Otherwise the
    GameMaster's `[]` stands.
  * **The flow.** The orchestrator passes the landed map
    (`aura_reach.Placement`) to `adjudicate`. `prepare_turn` narrows it per
    operation. Nothing new is persisted.
* **Emanations and Total Cover.**
  * **The rule.** An Emanation is an area. A creature whose every line to
    its holder is blocked by Total Cover is outside it (`rules-glossary.md`:221,
    :758–764).
  * **What prompt v53 tells the GameMaster.** This applies to Stench, Fear
    Aura, Aura of Authority and the Paladin's Aura of Protection
    (`classes.md`:5623). Plain distances are not areas, and walls do not
    shorten them: Gibbering, Vile Appearance, Burst, Bound and Protection's
    5 ft.
  * **What code measures.** Only an omitted hezrou. Everything else here,
    including a named Emanation holder behind a wall, the Ghast and Aura of
    Protection, rests on the GameMaster.
  * **Played outcome.** Aura of Protection executes, so this SRD reading
    changes play. An ally behind Total Cover from the Paladin no longer
    gains it once the GameMaster follows v53.
* **Scene markers and the GameMaster contract (v53).**
  * **New markers.** A roster holder carries `start_turn_aura` or
    `aura_of_authority`, plus `aura_feet`. A Fiend Warlock who may hold Dark
    One's Blessing carries `drop_reward`.
  * **One test per marker.** The prompt states each one. The GameMaster
    states what the engine does not record: ally, enemy, 24-hour immunity,
    the hag's Beast/Humanoid and true-form sight, and obstructions.
  * **Re-ask promises removed.** `enemies_within_10_feet` and
    `target_is_enemy` no longer promise one. A needed null field fails the
    Turn.
  * **Map refusals.** The prompt says the engine does not ask again and the
    Turn fails.
* **Split backstop.**
  * **The check.** `split.after_damage` checks the damage actually taken
    after `take_damage` and before any write. It runs on the weapon, Graze,
    creature-attack and creature save-effect routes.
  * **The refusal.** It uses the preflight's detail and surfaces as
    `PreflightGapError`, so the Turn is `PIPELINE_ERROR` with HP unchanged.
  * **When it fires.** It is reachable only through a bound defect, because
    the preflight fires first.
* **Protection and Protective Magic.**
  * **Protection's story-wide discovery.** It now reads `SHARED_DAMAGE ∪
    hit_reactions.BYSTANDER` (`service._shared_holders`), so removing or
    executing Bound no longer silences it. A controlled negative backs
    this.
  * **Protection's 5 ft.** A map-based lift was tried and withdrawn, because
    C27 types no Protection reach. A named guardian therefore stays held
    wherever the map places it. `check_bound` refuses only a named guardian
    beyond Bound's 60 ft of every creature the operation can damage, and
    only when every one of them is read.
  * **The `damage_cover` marker** needs no change while Bound stays in
    `SHARED_DAMAGE`.
  * **Protective Magic.** Only a recorded condition rules it out, not a
    projected one.
* **Falls.**
  * **Bound story token.** Where a record of the fall's Turn binds a story
    token to a Sphinx of Wonder, that token places the sphinx for the fall
    scan.
  * **Sphinx admitted that Turn.** It holds the save unless out of range.
  * **Before.** Both were read as off the map, so the Relentless Rage
    question was asked beside them.
* **Disclosure (AC6).** There are four separate mechanisms. The precise
  reason is kept on `__cause__` or in the log.
  1. **A hidden roll proposal** (pre-existing). This applies once a hidden
     proposal has reached the checked set (`proposed`). `service.adjudicate`
     then fails the whole Turn with its refusal kind and a generic detail.
     The current Turn is blocked, and nothing names what was hidden.
  2. **A shown GameMaster `creature_move` of an unseen creature** (fixed).
     Before, the planner's refusal reached the party with the creature, its
     route and squares, because mechanism 1 covers hidden proposals only.
     * `SpatialTurnService.creature_planner` now wraps the plan
       (`seen_plan`). When the creature has no token in the party's view,
       the refusal becomes "the GameMaster's creature move can't be
       resolved here", with the same kind.
     * A seen creature's refusal is unchanged.
     * Proven on a delivered Turn,
       `test_m1_creature_move_disclosure_turn.py`, with a pre-fix failure
       as its control.
  3. **An unseen reactor or token.**
     * **The Sojourner's map move.** The move path's darkness,
       unmeasurable-distance and unread-creature refusals, on both
       Opportunity Attack and Ready, now reach the party generically and
       carry no hidden detail. A creature-loader error is wrapped the same
       way, and a seen reactor's refusal is unchanged
       (`test_m1_move_disclosure_turn.py`).
     * **Map contradiction.** One involving a token the party is not shown
       is generic too.
  4. **A fall refused after its die.** The summary is now "the move could
     not be resolved", with the reason logged. The pit stays hidden, and no
     holder is named. A retry draws a fresh fall die. This is not a redraw,
     because the refused Turn rolled back.
* **Numerical results and hidden sources.** This follows the Owner's
  hidden-information decision: the visible numerical result is reported
  truthfully, and its secret source is withheld. A GameMaster +2 shows in
  the total and outcome of standalone Initiative, a death save, first aid
  and the Initiative line, unexplained. A self-rolled 8 that succeeds
  against the public DC 10 is an example. No player surface, roll evidence
  or Writer view names the holder, the trait or the amount.

### Still held (precise, before any die)

* **Burst on a fall's save.** This includes a sphinx entering that Turn,
  and the over-hold where only a reroll reaches Relentless Rage's save.
  * Narrowing it needs a `steps`/`sequence` hook that refuses only the
    reroll option, so Keep stays answerable (fall29 §4). Not built.
* **Burst chosen by the GameMaster** in a Turn whose move triggers
  Opportunity Attacks.
* **A familiar's question before a later creature move** (new; above).
* **A map contradiction** (a new refusal, not a hold).
  * It fails the Turn with no re-ask. The GameMaster must restate on a
    later Turn.
  * **Tradeoff:** this is fail-closed and keeps the GameMaster's authority
    over the fact. The alternative would let the map silently override
    their list.
  * **Consequence.** A Gibbering Mouther within 20 ft behind a wall, with
    `[]`, now fails the Turn. Gibbering is a plain distance, not an area.
* **Protection's 5–60 ft over-hold**, until a typed reach exists.
* **Every 24 December and 25 December hold not lifted here.**

### Evidence (focused diagnostics only, as reported by each lane)

These files are cited, not rerun for this update. The counts came from a
moving tree, so they are not final-head evidence.
* **Seam and pass level:**
  * `test_burst_turn_rolls.py` and `test_ac1_burst_turn_rolls.py`;
  * `test_m1_split_backstop.py`;
  * `test_m1_protection_reach.py`: roster omissions and namings, including
    a hezrou along an open line and behind a wall; staleness; unread
    creatures; Bound; Protection discovery; and override refusal;
  * `test_m1_roster_markers.py` and `test_fall29_move_order.py`.
* **Delivered Turns** (under `tests/pipeline/orchestrator/`):
  * `test_burst_turn_rolls_turns.py`: Initiative with backend dice, and a
    player-rolled death save resumed through Stable after the recovery d4;
  * `test_burst_first_aid_turns.py`: first aid, take and decline, after
    reload. On a take the outcome is a Stable subject with one use spent;
    a replayed resume changes nothing; and a failed delivery rolls back and
    then delivers once;
  * `test_m1_aura_map_turn.py`: Burst's map check, including a hidden
    sphinx with no hint, a moved hero, and a resumed check that reads no
    map;
  * `test_m1_roster_markers_turn.py`;
  * `test_m1_move_disclosure_turn.py` and
    `test_m1_creature_move_disclosure_turn.py`;
  * `test_fall_bound_holder_turn.py`.
* **Published release:** `tests/ingestion/mechanical/test_split_backstop_on_published_release.py`.
* **Controlled negatives.** Each lane pairs its change with a removal
  control, as reported in its note.
* **Not witnessed on a delivered Turn:**
  * the roster map checks and `check_bound` (pass level only);
  * hidden first aid, and first aid's knocking-out mode;
  * a familiar, or a creature under character treatment, on a death save;
  * a paused Turn resumed across `-30`→`-31`.

### Dated claims reconciled

* **"Distance is never measured"** (25 December limits; 15b-52 range
  bullet). The map is now measured, but only to refuse a contradiction
  (see above).
* **"Falls (unverified): the fall scan reads a stale sphinx position"**
  (25 December, Open). Already safe. A move that triggers Opportunity
  Attacks admits no creature move (`_moves_alone`, pinned by
  `test_fall29_move_order.py`). Untriggered creature moves stage after the
  Sojourner's own, so the scan reads the fiction's order.
* **"The move-path refusals still name tokens"** and the redaction decision
  (23 December AC6). These are now redacted for unseen reactors, and for a
  shown creature move of an unseen creature.
* **"No delivered first-aid witness"** (lane notes). A first-aid Turn is
  now delivered.
* **24 December carried items, disposed:**
  * `[]` beside roster auras: narrowed by the markers and the map check.
    Still unfalsifiable:
    * the Ghast, Sea Hag and Pit Fiend;
    * an ally beside a Captain;
    * the Protection wearer;
    * any `[]` with no detailed map.
  * `[]` for Burst or Protection: Burst is cross-checked both ways. For
    Bound, only a named guardian beyond 60 ft is refused.
  * Split's missing backstop, Protection's discovery through Bound, and
    Protective Magic's projected conditions: delivered.
  * The re-ask promises: removed (v53).
  * Past Hydra history: no stored state is wrong, so there is nothing to
    patch (def29 §2).

### Remaining M1 commitments besides the Owner playtest

These are separate from the typed execution in the next list.

1. **Owner review.** This covers this PR, 15b-52, 15b-53 and the proposed
   15b-54, and the M1 playtest. No row closes before it.
2. **This PR:**
   * the inventory rebind to `-23`/`-31` with the new evidence;
   * the required gates on the final head, including AC1;
   * the follow-ups in `.claude-pr/m1-styles-scratch/doc29.md`.
3. **Holds above**, and the 24 December unlifted holds:
   * unresolved range, and a GameMaster-owned summon;
   * Parry's interrupted-move hold;
   * a fall outside a tracked encounter beside an able sphinx;
   * the story-wide burden: every able holder makes its list required on
     the rolls it bears on;
   * Riposte, Whirlwind of Sand and Deflect Missile.
4. **Disclosure still open:**
   * a shown Turn's refusal can reveal a remaining Reaction or use, and
     Split's Hit Point band;
   * a misnamed list can show a uuid;
   * `prose_holds.refuse_authority` names the Captain's trait on its own
     shown roll;
   * GameMaster refusals outside the planner, such as a charge `read`, were
     not checked for unseen creatures;
   * the generic fall summary gives no next step.
5. **Carried unchanged:**
   * the 23 December refused-or-silent list (Improved Critical through an
     award beside a contest);
   * the untested multiclass no-order refusal;
   * the creation and advancement gaps;
   * the Heroic Inspiration duplicate;
   * the creature's readied door missing from the preflight ledger;
   * optional per-die totals for several-roller takes.

### Waiting on typed successors, #211 or M3 (not M1 patches)

Each needs reviewed typed authority. The 24 December rule applies:
execution never reads a name table or a prose constant.

* **Split execution.** Needs the trigger, the 10 HP and Bloodied clauses,
  even division and the size step, the GameMaster's choice, a size field,
  copies at the original's count, and tokens.
* **Reactive Heads.** Needs the head count (`monsters-A-Z.md`:9763), the
  Opportunity-Attack-only extra Reactions (:9765), and head state.
* **Marilith legacy records.** Needs a read-side fallback from the logged
  `reaction` edge. Detecting a pre-guard dropped Ready also needs the log.
  Proposed in def29 §3; not built.
* **Rust Monster's metal** (:14476, :14484). Needs material, magical state,
  creature item records and 5 ft adjacency.
* **Goblin Boss's ally.** Needs an ally relation, sizes, adjacency and the
  full roster.
* **Protection and Protective Magic responses.** Neither has a typed
  response. Protection's 5 ft reach has no typed fact either.
* **Shield, Counterspell and familiar acquisition** (M3).

Graphify was not run for this update.

## M1 current status (integrated review on C27, 26 December 2026; `crd-15d/m1-integrated-review`)

This section was the current M1 status for #265. "M1 readiness (owner
play and legality)" below supersedes it where they differ;
it stays as the dated #265 record. It supersedes the 25 December
"Remaining M1 commitments" and the carried 23 December list where they
differ. Earlier sections stay as dated records. It describes the
uncommitted working tree from `cb0f884b` (#264 merged). It proposes
ADR-015b amendment 15b-55 and an ADR-015c amendment for the setup-screen
increase pick.
* Nothing is claimed for review or acceptance. No row closes, M1 is not
  claimed met, and nothing is recorded, published or activated.
* No gate, CI or Codex result is claimed. Every result below is a focused
  diagnostic (`--no-cov`) on a moving tree.

### Binding

* **Release.** C27, unchanged: projection
  `25e1654b-2db5-5d8a-b340-f0a060407f29`, override set `521a6242-…`. There
  is no new oracle, fact or override.
* **Versions.** `15b-manifest-24` / `15b-d20-32`, one bump for this PR
  (`capability.py`). No fingerprint moves. One `EXCLUSIONS` line moves (the
  created-creature placement line), and one certified pin is added
  (`capability.ITEM_CREATURES`).
* **Prompts.**
  * `rpg_adjudication.md` is v54.
  * `rpg_setup_writer.md` is v4. Proposal `ability_scores` are the
    generated scores before any increase (`character-creation.md`:483).
  * A background's increase is asked and recorded as `ability_adjustments`
    citing the background. It is never also added to the scores.
  * A feat's own increase is the Sojourner's pick on the setup screen.
* **Inventory.** Not rebound. The tooling in
  `review-15d-m1/m1-integrated-review-inv/` refuses every write until the
  reviewed software commit is pinned in its README. It closes **0 rows**.

### What changed (SRD 5.2.1 first; no new rule semantics)

**Sheet legality (AC2): feats, increases, base scores and starting XP.**
The new `pipeline/rpg/feat_legality.py` reuses the certified readers play
already uses (`grants.ability_score`, `grants._feat_entitled`,
`grants.feat_grant_identity`, `fighting_style`).
* **Setup** (`services/rpg_setup.py::_judge`). These are refused before
  Accept:
  * an invented feat, or an omitted fixed background feat;
  * a base score outside 3–18 (`character-creation.md`:298–351);
  * an increase off its pattern or list;
  * starting XP other than the level's minimum (`character-creation.md`:112,
    :839).

  An increase or feat still to choose is a `candidate_problem` that names
  every option, and Accept waits for it. The maximum and every check are
  judged with the pick applied. How the pick is made:
  * **A background's increase, or a feat.** The GameMaster asks the
    Sojourner and records the stated pick in the proposal.
  * **A held feat's own increase** (for example, a level-4 start's Ability
    Score Improvement). The Sojourner picks it on the setup screen. It is
    offered one at a time under short `feat-increase-N` keys, through the
    existing origin-choice route (`rpg_setup.feat_increase_offers`). The
    setup panel shows it as "Choose your ability score increase". The pick
    is recorded by the sheet's own repair path and the candidate is judged
    again. A maximum the pick makes wrong is a candidate problem for the
    GameMaster to restate. See ADR-015c, Decision 2, proposed 26 December.
* **Sheet** (`services/rpg_sheet.py`). Review offers the open feat and
  increase choices, and removal of invalid ones, through the existing
  generic `grant_choices` / `grant_findings`. No DTO or frontend schema
  changes.
  * Repair applies picks and removals before the maximum is put right, so a
    Constitution increase raises the maximum and leaves current HP alone.
  * Revision refuses a newly wrong entry. A stored fault may shrink but never
    change or grow.
  * Removing one selection of a repeatable feat takes its own increases and
    records. New choice ids never collide with kept ones.
* **Advancement** (`rpg_sheet._blocking`). A level is refused, with nothing
  written, while a feat or increase is wrong (`INCONSISTENT`) or still open
  (`MISSING_STATE`).
* **Play** (`pipeline/rpg/open_increases.py`).
  * **The rule.** An operation that reads an ability that an unrecorded
    mandatory increase may raise is refused before any die, naming the
    choice. Other abilities read as usual.
  * **Where it applies.** Attacks, auras, Champion, checks, defense, Fiend,
    saves and the spatial turn read scores through it.
  * **Scope.** Setup now requires every increase before Accept. What
    reaches the guard is a stored legacy sheet with an increase still
    unrecorded.
  * **Not guarded.** Two cases on legacy sheets only:
    * An earned Ability Score Improvement with no feat taken yet. Its
      increase is not a choice until the feat is chosen.
    * A stored maximum that is low while a Constitution increase stays open.
      Guarding it would refuse all damage and healing to that sheet. The
      sheet repair raises the maximum when the pick is made.

**Created creatures: the Figurine's Giant Fly** (`created_turns.py`,
`scene.py`, `caller.py`, prompt v54).
* **When it follows its creator.** "Takes its turn immediately after you
  on your Initiative count" (`magic-items.md`:2094) is executed only when
  both of these hold:
  * the Fly's stored origin is the Figurine of Wondrous Power;
  * the GameMaster states that nobody rides it.

  The check runs at start, at join and as each of its turns begins. A
  ridden Fly, or one whose riding is not stated, is refused before any die.
  "Can be ridden as a mount" (:2100) types no ridden turn, so it is not
  executed. The scene marks such a creature `needs_riding`.
* **The pin.** `capability.ITEM_CREATURES` is a certification association.
  * **What it binds.** It ties the Fly's stat block to the item it nests
    under, so the figurine record is certified on every read. A test proves
    it against C27: the pin equals every magic-item nested stat block whose
    entry types `after_creator`.
  * **What it does not supply.** No rule text. The placement executed is
    the release's own typed `CreatedCreatureTurnFact`.
  * **Overrides.** With the figurine origin, a disabled figurine is refused
    (`MISSING_AUTHORITY`), and so is an overridden one
    (`INCOMPATIBLE_CERTIFICATION`). The Fly is never rolled instead.
* **Narrated or other origins.** Without the named figurine origin, a
  Giant Fly is a normal creature and rolls its printed Initiative. No
  decision is needed.
* **Still refused.** The other figurine creatures and the other seven
  `after_creator` items, whose stat blocks are not nested under their item.

**Created profiles in a legal encounter (M1 Initiative exit).**
* **Delivered on the production app** with legal, setup-validated
  creators. The join door is delivered for the Animated Object, Giant Insect
  and Draconic Spirit. The start door and later turns, across a reload, are
  delivered for the Otherworldly Steed, Giant Fly and Avatar of Death.
* **Creators.** `tests/ingestion/mechanical/created_profile_builds.py`
  builds them, and `test_created_profile_builds.py` validates them.
* **Correction.** The Avatar of Death rolls its printed +3 at both doors.
  Earlier notes said its placement refuses.

**Readied door in the preflight ledger** (`rpg/service._ledger`). A
creature's `close_door` that answers its own readied door now spends that
creature's Reaction in preflight, as delivery already did. A later
operation of the Turn is judged with the Reaction spent. A resume past the
15b-50 checkpoint does not spend it again.

**Party-facing refusals (AC6)** (`pipeline/rpg/disclosure.py`).
* **Where it applies.** The orchestrator runs `disclosure.public_error`
  wherever a refused Turn becomes `pipeline_error_summary`. That covers:
  * the main Turn;
  * the GameMaster-question resume loop;
  * the resume's `prepare_delivery`.

  Seams, certificates and the AC1 comparison still read the precise refusal,
  and the precise text is logged.
* **What becomes generic.** The text becomes generic: "this action can't be
  resolved here yet; choose another action", with the kind kept. This
  happens when the text names any of these:
  * another creature's trait, state, remaining Reaction or use;
  * a creature template key;
  * a uuid that is neither the acting sheet nor a token the party sees;
  * a hidden token's id.

  Otherwise the acting sheet reads "your character", and a seen token reads
  as its party label.
* **Falls and moves.** Both fall summaries and an unseen reactor's move
  refusal now share `spatial_turn.MOVE_REFUSED`: "this move can't be
  resolved here yet; choose another route". So nothing marks a pit.
* **Reactors.** A seen reactor's protected refusal is reworded too. This
  supersedes the 25 December "a seen reactor's refusal is unchanged".
* **Charges.** A charge the map contradicts no longer states the attacker's
  feet. An unreadable route no longer echoes its squares.
* **The resume API.** `api/rpg_actions.py`:200 maps an
  `ActionResolutionError` to its predefined code only, through the
  `ACTION_ERRORS` table, so its message never reaches the player.

**Combat witnesses.** These add delivered-Turn witnesses only; none changes
a result.
* **Held before any die, shown and hidden, with no audit row** (no
  Champion 3+ or Fighter 3+ attack can be made while Improved Critical is
  held):
  * Improved Critical;
  * the Invisible Stalker;
  * a Dagger on the Rakshasa;
  * Legendary Resistance on a Topple.
* **Exhaustion.** Delivered at levels 0, 1 and 2 (no term, −2 and −4).
* **Uncovered weapon.** An Opportunity Attack or Retaliation with an
  uncovered weapon pick is held precisely: the Opportunity Attack before the
  move is staged, and Retaliation before the triggering die.
* **Charmed.** The Sprite's Enchanting Bow (`monsters-A-Z.md`:16330) makes
  the Archmage's and the Vampire Familiar's conditional Charmed Immunity
  reachable. Each refuses by name.
* **Tests.** `tests/pipeline/rpg/test_m1_combat30.py` and
  `tests/pipeline/orchestrator/test_m1_combat30_turns.py`.

**Zero HP and Troll.** These are delivered or disposed.
* **Relentless Endurance on a non-acting Orc** is delivered
  (`tests/pipeline/orchestrator/test_non_acting_orc_turn.py`).
* **The Troll residue:**
  * Temporary HP counts as Slashing taken, settled by
    `playing-the-game.md`:1253.
  * Out-of-turn Slashing is pinned on the weapon route. The other routes were
    found unreachable by reading only.
  * The limb uses its printed 14 HP. The SRD permits the printed number
    (`monsters.md`:87), and every creature uses it. No decision is needed.

**Heroic Inspiration duplicate.** "Lost" remains the product outcome. The
mechanism is creation: one sheet per story (`story_bootstrap`,
`uq_rpg_session_states_story_id`). It is not "no Turn reads one", because
the subject loader reads any sheet of the story.

**CI mechanics** (`scripts/ci_test_shards.py`, `.github/workflows/ci.yml`).
* **Listing.** Shards list tracked test modules from `git ls-files` under
  pyproject's `testpaths` and no longer import the suite. Each shard writes
  its node list from its own pytest session.
* **Exactness.** The gate's single full `pytest --collect-only` remains the
  exactness check against the union of the shards.
* **Shared store.** The published-release store is built once per pytest
  session. The `g1_seed` fixture lives in
  `tests/ingestion/mechanical/conftest.py`, and the seed is frozen read-only
  with a digest check (`tests/ingestion/mechanical/shared_seed.py`).
* **Animals split.** Nine recording-chain tests moved verbatim out of
  `test_animals_proposal.py`. The first CI run of this PR (run 52038963945,
  `db242efc`) measured them at 136 s first setup plus 5,157 s of calls, all
  in one shard (90m12). So they are split 5+4:
  * `test_recording_chain_after_animals.py` holds framing through Equipment
    class-eligibility. Its weight is 3,251 s, all measured.
  * `test_recording_chain_reference_routes.py` holds reference alternatives
    through the final-ten oracle. Its weight is 3,195 s: 2,041 s measured,
    plus setup, plus an estimated cold rebuild of the earlier recordings of
    up to 1,018 s.
* **Unchanged:** required checks, stamps, `shard_evidence`, the coverage
  threshold, pip-audit and the inventory checks.
* **Timings.** The 5+4 weights are a model. The next CI run is the evidence
  for them.
* **New failure mode.** A module that fails to import now fails only its own
  shard, not the assignment step.

### Evidence (focused diagnostics only; not CI or final-head evidence)

* **Delivered Turns and the production app.** Under `tests/pipeline/orchestrator/` unless a path
  is given:
  * `test_m1_open_increase_turn.py`. The play guard, with a control (a check
    the increase cannot raise plays) and the lift after the sheet pick.
  * `test_item_created_creature_turn.py` and
    `test_item_creature_binding_turn.py`. The Fly unridden, ridden and
    unstated, and a disabled figurine, with a goblin control.
  * `tests/ingestion/mechanical/test_created_profiles_on_published_release.py`.
    The six created profiles across a reload.
  * `test_non_acting_orc_turn.py`.
  * `test_m1_combat30_turns.py`.
  * `test_m1_refusal_disclosure_turn.py`.
  * `tests/ingestion/mechanical/test_e2e_gm_led_setup_on_published_release.py`.
    The scripted GM-led setup on the published store asks for the Sage
    increase and accepts the stated pick. Its negative control proposes the
    sheet with the increase stripped, which is refused.
* **Seam and service level:**
  * `tests/services/dnd5e_state/test_m1_setup_feat_increase.py` covers the
    setup-screen increase pick through the production setup seams, then
    Accept and reload. Unoffered, duplicate and stale picks change nothing;
  * `tests/services/dnd5e_state/test_setup_prompt_v4.py`;
  * `tests/services/dnd5e_state/test_m1_build_choice_guards.py`;
  * `test_m1_feat_legality.py`;
  * `test_m1_feat_choice_ids.py`;
  * `test_m1_open_increase_sheet.py`;
  * `tests/pipeline/rpg/test_item_creature_binding.py`;
  * `test_item_created_creature_turns.py`;
  * `test_m1_turn_state.py` (the readied-door ledger);
  * `test_m1_refusal_disclosure.py`;
  * `test_m1_combat30.py`.
* **Setup validation of the creators.**
  `tests/ingestion/mechanical/test_created_profile_builds.py`.
* **Controlled negatives:**
  * with the ledger's door branch disabled, 4 of 5 door tests fail;
  * with the disclosure classifier removed, Split leaks;
  * a suppressing override refuses the Fly;
  * a wrong maximum and missing XP are judged for the creators.

  The AC1 comparison's own controls are recorded in the AC1 document.
* **No delivered witness:**
  * the readied-door ledger;
  * the charge-contradiction text;
  * a multi-operation Relentless Endurance bound.
* **No browser witness:**
  * the setup-screen increase pick;
  * the Playwright GM-led spine with the stated increase.

  Neither vitest nor Playwright was run in these lanes.

### Holds and open items (precise, before any die or write)

* **Setup.** Several Ability Score Improvements are offered one per
  revision, so each is picked in turn. The scripted GM-led composer
  supports only the Sage.
* **Advancement.** Level 4 (the ASI), casters, Paladin and Ranger 2, and
  levels above 5 are still refused (`REVIEWED_LEVELS`).
* **Untyped dependencies:** languages, ability-generation methods and size.
* **Unjudged choices:** feat prerequisites met only after increases, and
  Magic Initiate's own choices.
* **Created creatures:**
  * the start door for a creator concentrating on its spell
    (`checks._refuse_contributors` refuses every active effect but Rage).
    This is an over-hold, and the join door is the route;
  * a ridden Fly and the other item creatures;
  * a mid-round summon;
  * item possession and use.
* **A Fly whose figurine is disabled after it joined.** It keeps its
  standing place until its next `begin_turn`, which refuses. This is the
  existing standing tolerance (`encounters._standing`).
* **Improved Critical, Protective Magic's +5 and Legendary Resistance.**
  Each needs a typed successor or a GameMaster post-die save route.
* **Conditional defenses:**
  * The Archmage's Charmed is a correct hold. Mind Blank is "cast before
    combat" (`monsters-A-Z.md`:10900), and no route records it.
  * The Vampire Familiar needs a master relation. The Rakshasa needs the
    attacker in `damage_responses`.
* **Sight.** The Invisible Stalker and Wind Swipe need a senses model (M4).
* **Readied door.** A delivered-Turn witness of a creature's readied door
  through real adjudication needs a new rig. It is seam-level only.
* **Disclosure residue.** A hold that fires only while a Reaction or use
  remains is still a signal, because redaction cannot hide that a refusal
  happened. A GameMaster `check_label` naming an unseen creature is the
  GameMaster's own text.
* **Award beside a contest.** Refused before any die. Lifting it needs a
  prompt change and a wider ADR-015b exception.
* **Carried unchanged** from 24–25 December:
  * the fall Burst hold;
  * the GameMaster's Burst after Opportunity Attacks;
  * a familiar's question before a later creature move;
  * map contradictions;
  * Protection 5–60 ft;
  * Parry's interrupted move;
  * Riposte, Whirlwind of Sand and Deflect Missile;
  * the multiclass no-order refusal;
  * optional per-die totals.
* **Typed successors, #211 or M3:** unchanged from the 25 December list.

### Dated claims reconciled

* **"Exhaustion with no delivered Turn, and passive scores and escapes
  unaudited"** (23 December). Exhaustion is delivered. No executor reads a
  passive score: passive comparisons are a manifest exclusion. An escape is
  an ordinary check, which applies Exhaustion.
* **"An Opportunity Attack or Retaliation with an uncovered weapon"** and
  **"Relentless Endurance's seam-only non-acting witness"** (23 December).
  Both are witnessed on delivered Turns.
* **"The Troll residue"** (23 December). Disposed as above.
* **"Four spell-created profiles at the seam"** (23 December). These are
  delivered by join door. Their start door stays held.
* **"The creature's readied door missing from the preflight ledger"** (25
  December). Fixed.
* **25 December disclosure items 1–5.** The text is patched at the
  boundary. The residue is listed above.
* **"No ASI chooser"** and **"a missing increase is never required"**
  (creation and advancement gaps). Setup now requires every feat and
  increase before Accept: the GameMaster asks for a background's, and the
  setup screen offers a feat's own. The sheet offers both for legacy sheets.
  The level-4 gain stays held.
* **C23 "Other placements (an item's, …) refuse"** (14 December). Placement
  is now the spell's, or the magic item's for its own nested stat block
  (the Giant Fly only).
* **"No executable entry imposing Charmed"** (22 December). The Sprite's
  Bow imposes it.
* **"The inventory rebind to `-23`/`-31`"** (25 December). The rebind is
  now to `-24`/`-32`.

### Owner M1 playtest checklist

**What the Owner can run.** Run
`venv\Scripts\python.exe review-15d-m1/m1-owner-play/play.py` from the
repository root.
* **Browser.** Run `npm --prefix frontend run build` once, answer `b` at
  the first prompt, and open <http://127.0.0.1:8015>.
* **Terminal.** Press Enter to keep each default.
* **Scripted by the runner:** the setup Writer, the GameMaster and the
  backend dice (you pick each d20 face). No live GameMaster is wired for a
  playtest.
* **The release.** The runner's labels say C25, but it binds the live
  certified release (C27).

The runner's 12 steps
(`tests/ingestion/mechanical/m1_owner_play.py`), with the screens they use:

1. **Create a Dwarf Fighter 1 through GM-led setup.** Use *Your stories*,
   then *Create* (Mode RPG), then *RPG setup*, *Confirm world*, *Use this
   Rules Package*, the conversation and *Accept character*. An illegal
   proposal and an invented one are each named under *Outstanding problems*
   and refused. The legal one is accepted.
2. **Athletics at Fighter 1.**
3. **Legacy sheet with Poison Resistance omitted** (seeded; no product
   route stores it). The sheet panel names the grant problem.
4. **Archmage and Venomous Snake enter Initiative.**
5. **The snake's Bite.** The formerly silent defense applies, and the
   sidebar HP drops.
6. **Repair the omitted grant.** Use *Review repair*, then *Confirm
   repair*.
7. **The GameMaster awards 300 XP, then Level up.** Use *Fighter level 2*,
   *Fixed value*, *Review Fighter level 2* and *Confirm level*. The maximum
   rises and current HP does not.
8. **Athletics at Fighter 2.** Refused, naming
   `classes.fighter.tactical_mind`. A refusal on the character's own
   feature stays readable.
9. **A Giant Ape enters Initiative.**
10. **Restart, reload, then end the fight.**
11. **Legacy maximum of 30** (seeded). Repaired to the build's value.
12. **Restart.** The repaired sheet is identical.

Then review the rows (read-only):
`python review-15d-m1/m1-integrated-play/priority_rows.py`.

**Witnessed by tests only, not by the runner.** No Owner-runnable route
reaches these yet:
* **Setup.**
  * A Sage increase is asked as a problem and accepted once stated
    (`tests/ingestion/mechanical/test_e2e_gm_led_setup_on_published_release.py`).
  * A Wizard 4's Ability Score Improvement increase is picked on the setup
    screen, and then the maximum is restated
    (`tests/services/dnd5e_state/test_m1_setup_feat_increase.py`).
  * An invented feat, a base score outside 3–18 and wrong starting XP are
    refused (`test_m1_build_choice_guards.py`, `test_m1_feat_legality.py`).
* **Sheet.** Increase and feat picks, and removal of an invented feat
  (`test_m1_feat_choice_ids.py`, `test_m1_open_increase_sheet.py`). An open
  increase refusing a roll before any die
  (`tests/pipeline/orchestrator/test_m1_open_increase_turn.py`).
* **Created creatures.** Stored with an origin, because casting and item
  use are not executed. This includes the Figurine's Giant Fly: stated
  unridden it follows its creator, and ridden or unstated it is refused
  (`tests/ingestion/mechanical/test_created_profiles_on_published_release.py`,
  `tests/pipeline/orchestrator/test_item_created_creature_turn.py`).
* **Generic party refusals** for another creature's secret, and the shared
  move text (`tests/pipeline/orchestrator/test_m1_refusal_disclosure_turn.py`).

**Readiness risks.**
* The runner has no step for the new setup and sheet guards. Adding one
  would need a runner change.
* A human-driven browser session with non-default choices has never been
  run.
* Rerun `tests/ingestion/mechanical/test_m1_owner_play.py` on the merge
  candidate.

### Remaining M1 commitments besides the Owner playtest (supersedes 25 December and the 23 December carried list)

1. **Owner review** of this PR, of ADR-015b 15b-52 through 15b-55, of the
   ADR-015c setup-screen increase amendment and of the M1 playtest. No row
   closes before it.
2. **Gates on the final head, in the PR's one CI run:**
   * the full suite with coverage, AC1, Ruff, Black, mypy, pip-audit and
     detect-secrets;
   * frontend vitest and the Playwright E2E. Neither has run on these
     changes;
   * the first measured shard timings for the CI changes.
3. **Inventory.** After the software commit, the rebind to `-24`/`-32`,
   with one `--collect` and one `--dry`. The write needs authorization.
4. **One open AC2 reading (M1).** "For an existing character with missing
   provenance, request the needed evidence or choice before the affected
   operation" bears on a legacy sheet whose stored maximum stays low while
   a Constitution increase is open. There are two options:
   * refuse all damage and healing to that sheet until the pick is made;
   * play on the stored maximum until the sheet repair raises it, as built.

   This is the only genuine tradeoff found in this batch.

### M1 versus v1

* **M1 exit.** Every priority finding needs a witnessed correct result or a
  precise, tested refusal before any die or write. Each hold above meets
  that bar, and its row stays open for final playability. Also required:
  * AC2's build, rejection and repair at creation and advancement;
  * the 336-profile Initiative demonstration (the created profiles join or
    start as listed above);
  * the inventory and CI checks operating.

  M1 is not claimed met until items 1–4 above are done.
* **Not M1 (owned later by the milestone table):**
  * level 4+ and caster advancement (M2/M3);
  * the Concentration creators' start door, Shield, Counterspell and
    casting (M3);
  * senses, the Invisible Stalker's attacks and Wind Swipe (M4);
  * languages, ability-generation typing and size, which are outside AC2's
    listed fields and need typed successors;
  * every typed-successor and #211 item.

  v1 requires all of them, with zero open rows.

### Remaining before the merge candidate

* **`tests/pipeline/rpg/test_c22_grant_runtime.py::test_a_weapon_attack_reads_a_night_spirit_targets_light`.**
  Its Night Spirit target records no Boon increase (`feats.md`:169), so the
  guard correctly refuses its AC.
* **The `capability.py` `-32` history comment** still says a Fly "with no or
  another origin is refused, never rolled". Code rolls it as an ordinary
  creature. The comment also omits the other runtime changes in this
  version: the ledger door, the disclosure boundary and the open-increase
  guard.

Graphify was not run for this update.

## M1 readiness (owner play and legality; `crd-15d/m1-owner-play-and-legality`)

This record supersedes "M1 current status (integrated review on C27, 26
December 2026)" where they differ. That section and earlier ones stay as
dated evidence.
* This PR's description records its CI run and its inventory binding.
* M1 acceptance and every row closure remain the Owner's.

### Baseline: #265

* **Merge.** #265 merged as `08caa06a`. CI on its final head `3cbbb9c1`,
  run 52050526584: 16/16 jobs green, and its 3,649 linked tests all passed.
* **What it settled.** It bound the inventory at `15b-manifest-24` /
  `15b-d20-32`. It also corrected the Night Spirit fixture and the `-32`
  history comment.
* **What it supersedes** in the section above:
  * "Remaining M1 commitments" items 2 and 3;
  * "Remaining before the merge candidate".

### Binding

* **Release.** C27, unchanged (projection
  `25e1654b-2db5-5d8a-b340-f0a060407f29`, override set `521a6242-…`). No
  fact, operation, governing set, pin, exclusion, description or fingerprint
  moves.
* **Versions.** The manifest stays `15b-manifest-24`. The adapter moves to
  `15b-d20-33`, one bump for this PR, because runtime behavior changed.
  The `capability.py` history entry records why.
* **Prompts.** Unchanged: `rpg_adjudication.md` v54 and
  `rpg_setup_writer.md` v4.
* **Inventory.** `review-15d-m1/m1-owner-play-legality-inv/` rebinds every
  proof to `-33`. It also links the new evidence to the rows it bears on:
  * feat prerequisite and Repeatable;
  * ability modifiers;
  * readied Reaction;
  * Relentless Endurance.

  No row closes.

### What this PR changes (SRD 5.2.1 first; no new rule semantics)

1. **The Hit Point maximum while a Constitution increase is open**
   (`pipeline/rpg/open_maximum.py`).
   * **Authority.** It is decided by existing authority:
     * AC2: "request the needed evidence or choice before the affected
       operation";
     * ADR-0003: the stored maximum is the source of truth, so it is the
       least the maximum can be.
   * **How much it can rise.** By the Constitution modifier steps × level
     (`character-creation.md`:810). The steps are read from the typed
     open-increase projection (`feat_legality.open_increases` / `reach`)
     with typed caps. On C27, background increases, the Ability Score
     Improvement and Grappler cap at 20, and each Epic Boon at 30.
   * **What refuses.** An operation is refused before any die, naming the
     sheet choice, only where its outcome could differ within that range:
     * damage that could kill by the maximum (`playing-the-game.md`:1219,
       :1239);
     * a Bloodied read in the band (`rules-glossary.md`:269);
     * a missing-Hit-Points read at the stored maximum;
     * a Long Rest's full restoration (`rules-glossary.md`:1035).
   * **Within one Turn.** A later operation that damages such a sheet waits
     for a later turn.
   * **Everything else.** Every other read uses the stored maximum.
   * **An unreadable Constitution** counts as an unknown rise, which asks
     for the choice.
   * **Sheet repair.** It asks for the choice before lowering the maximum,
     or before holding a reduction the pick may survive, wherever the
     stored sheet can take the pick. Otherwise the repair goes first and
     the later pick raises the maximum.
   * **Supersedes** two passages in the section above:
     * the "Not guarded … a stored maximum that is low while a Constitution
       increase stays open" bullet;
     * "Remaining M1 commitments" item 4.
2. **Typed caps in the open-increase guard** (`open_increases.py`). An open
   increase whose cap the recorded score already meets no longer refuses
   that ability.
3. **Feat prerequisites, repeats and repair** (`grants._feat_entitled`,
   `feat_legality`).
   * **Ability minimums.** A feat's ability minimum is judged when the feat
     is taken (`feats.md`:13).
     * Origin increases count. The feat's own increase never does
       (`feats.md`:75). An invalid origin increase qualifies nothing.
     * Unmet in every order: illegal, with removal offered.
     * Met only by a still-open increase: the refusal asks for that choice.
     * Met only by another level-gained feat's increase: not established.
       Setup refuses it, and play refuses before any die.
   * **Repeats.** A second selection of a feat with no Repeatable subsection
     (`feats.md`:17) is illegal. On C27, exactly Ability Score Improvement,
     Magic Initiate and Skilled are repeatable. A background's fixed feat
     is never offered for removal.
   * **Removal and pick in one repair.** One repair may remove a feat
     selection and pick a kept selection's increase.
     * The pick is mapped to the same selection after the removal.
     * A pick on a removed selection, or on a key the sheet did not offer,
       is refused.
     * Without removals, the path is unchanged.
   * **Supersedes** the hold "Unjudged choices: feat prerequisites met only
     after increases".
4. **Advancement.**
   * A sheet holding a non-repeatable Origin feat twice is refused a level,
     with nothing written.
   * The offered removal puts it right, then the level is gained and
     survives reload.
   * This sits beside the existing witness of a level that waits for an
     open increase and is then gained.
5. **A fall beside damage to the mover** (`rpg/service._adjudicate`,
   `orchestrator/service.py`). The pass is told that the move fell. An
   operation that can change the mover's Hit Points is refused before its
   dice, needing a later Turn. The delivery-level refusal stays as the
   backstop.
6. **Delivered witnesses** (tests only), in
   `test_m1_delivered_gap_turns.py`:
   * a creature's readied door, adjudicated and resumed;
   * a non-acting Orc threatened only by a Multiattack's sum;
   * an unseen charge the map contradicts.

   These supersede the "No delivered witness" list and the "Readied door …
   seam-level only" hold.
   * **Limit.** The ledger's door branch itself is discriminated only at
     the seam (`test_m1_turn_state.py`).
7. **The Owner playtest runner.**
   * It has 15 steps, and step 16 is the rows review.
   * It names the certified release, not C25.
   * This supersedes "The runner's labels say C25", the "12 steps" list,
     the readiness risk "no step for the new setup and sheet guards", and
     the missing browser witness of the stated increase.
8. **AC1.** `night_spirit` cases 7–10 and a controlled negative for the
   open-maximum guard. See the AC1 document, "M1 owner play and legality".
9. **Damage bounds after the target's response** (`damage.preflight`,
   `fiend._could_drop`; PR #266 P2).
   * **What changed.** Every drop or death bound the preflight hands a held
     trait is now the most the target can take after this type's response
     (`damage._modified`, as Split's already was). That covers:
     * the open maximum;
     * Relentless Endurance, and so the Turn's summed bound;
     * Gift of the Protectors;
     * Death Burst;
     * Multiple Heads;
     * Loathsome Limbs.
   * **Dark One's Blessing** takes the largest of the damage's types, and a
     type chosen at use is doubled.
   * **Mixed types.** Each route preflights every type it can deal with the
     whole bound, so a mix is never under-bounded.
   * **Unchanged protections.** Immunity bounds nothing, Vulnerability still
     doubles, and an unknown bound still refuses.
   * **Hydra and Troll.** Neither types a response on C27, so their bound is
     unchanged.

### Evidence files

* **Delivered Turns** (`tests/pipeline/orchestrator/`):
  * `test_m1_open_maximum_turn.py`: shown and hidden refusal, a control, a
    guard-bypass negative that kills on the understated maximum, and the
    lift after the sheet pick;
  * `test_m1_open_increase_cap_turn.py`;
  * `test_m1_feat_prerequisite_turn.py`;
  * `test_m1_fall_beside_damage_turn.py`, with a controlled negative that
    draws the Bite's dice when the pass is not told of the fall;
  * `test_m1_delivered_gap_turns.py`.
* **Sheet, setup and advancement through production routes**
  (`tests/services/dnd5e_state/`):
  * `test_m1_open_maximum_sheet.py`;
  * `test_m1_feat_prerequisite_order.py`;
  * `test_m1_feat_combined_repair.py`;
  * `test_m1_duplicate_origin_feat_advance.py`.
* **Seam** (`tests/pipeline/rpg/`):
  * `test_m1_open_maximum.py`;
  * `test_m1_open_maximum_caps.py`;
  * `test_m1_open_increase_projection.py`;
  * `test_m1_open_maximum_responses.py` and `test_m1_damage_bound_responses.py`
    (item 9). The second includes a delivered Turn of the Orc's summed
    bound.
* **Old expectations changed deliberately.**
  * In `test_bounded_checks.py`, a non-repeatable duplicate is now
    `INVALID_SELECTION`.
  * `test_m1_heavy_armor_open_increase.py`'s characters now store class
    Hit Points and Hit Dice, so each case stays an armor witness and does
    not meet the maximum guard.
* **Owner runner.** `tests/ingestion/mechanical/test_m1_owner_play.py`
  (terminal). `frontend/e2e/m1-owner-play.spec.ts` plays all 15 steps in the
  built app: 72 checks passed, 0 failed and 0 not checked, step 15
  included.

### Owner M1 playtest: recipe and boundaries

* **Recipe.** `review-15d-m1/m1-owner-play/README.md`, sections "Run it"
  and "Walkthrough (defaults)". Run
  `venv\Scripts\python.exe review-15d-m1/m1-owner-play/play.py` from the
  repository root. For the browser, run `npm --prefix frontend run build`
  once, answer `b` and open <http://127.0.0.1:8015>.
  * **Steps 1–12** are as listed in the section above.
  * **Step 13.** A Sage Wizard 1 through GM-led setup. The increase is asked
    for. An off-list increase is asked again. A recorded +2 Strength is
    refused by code (`422`, nothing stored). The Sojourner's own pick is
    accepted, and the maximum is derived from it.
  * **Step 14.** Restart. The sheet is identical.
  * **Step 15.** A legacy Sage with its increase unrecorded. An Intelligence
    check is refused with no die, naming the sheet choice. A Charisma check
    plays. The sheet pick repairs the sheet, and the Intelligence check then
    plays.
  * **Step 16.** Review the rows read-only with
    `review-15d-m1/m1-integrated-play/priority_rows.py`.
* **Boundaries.**
  * The setup Writer, the GameMaster and the backend dice are scripted. No
    live GameMaster is wired.
  * The store is a temporary copy. Its hosted credits are a test-only seed.
  * After a non-default choice, values that depend on it are reported as
    "not checked".
  * Step 13's first two refusals come from the scripted GameMaster. The
    code's refusal is the recorded +2 Strength.
* **Witnessed by tests only, with no runner route:**
  * the setup-screen Ability Score Improvement pick, which needs a level-4
    start;
  * legacy repair of an invalid feat or increase;
  * the maximum guard in play;
  * feat prerequisite refusals;
  * the combined removal and pick;
  * the duplicate-feat level-up;
  * the fall beside damage;
  * the three delivered gap witnesses.

### Protected and still open

Rows stay open in both lists until final playability.
* **Protected** (a witnessed correct result or a precise, tested refusal
  before any die or write):
  * the #265 list above;
  * reads of the maximum while a Constitution increase is open;
  * increase caps;
  * feat minimums, non-repeatable repeats and combined repair, at setup, on
    the sheet and at advancement;
  * a fall beside damage to the mover;
  * drop and death bounds after the target's damage response;
  * the readied door, the summed Relentless Endurance bound and the charge
    contradiction, on delivered Turns.
* **Still open** (precise holds; the #265 list stands except where
  superseded above):
  * **Feat acquisition order.** No state records the level at which a feat
    was gained. So a feat qualified only by an earlier level-gained feat's
    increase is refused at setup and before any die in play. That
    provenance arrives with level-4+ progression, which records each feat
    as it is gained. `REVIEWED_LEVELS` still refuses level 4+ and casters
    (M2/M3).
  * **Magic Initiate twice.** "A different spell list each time" is
    untyped. An earned Ability Score Improvement with no feat chosen, and
    an unchosen subclass feature, are not yet choices to guard.
  * **Legacy maximum with no Hit Point evidence.** Play reads the stored
    maximum (ADR-0003). The review asks for each level's Hit Point
    provenance before any correction. No build value is claimed for such a
    sheet.
  * **Legacy maximum that contradicts recorded evidence.** Play reads the
    stored maximum. The review names the inconsistency and offers the
    repair. Setup and advancement refuse an inconsistent maximum, and no
    play path writes one.
  * **Constraints of the guards** (refusals before any die, not wrong
    answers):
    * a second damaging operation of one Turn on such a sheet waits for a
      later turn;
    * a raging target's second damaging operation in one Turn is held. The
      Turn's view adds the first hit's possible Unconscious, which ends
      Rage. This predates the change;
    * with removals in one repair, an increase of a feat taken in that same
      repair is picked in a following repair;
    * the Long Rest, Bloodied-rider, missing-Hit-Points and Heroic Rally
      holds have no delivered Turn;
    * when a fall Turn's operations are refused, the fall die already drawn
      is discarded, and a retry rolls it again. This predates the change.

### M1 exit (issue #231, milestone 1)

**Exit condition, in full:** "The generated inventory and CI checks
operate. Every priority finding above has a witnessed correct result or a
precise, tested refusal before any incorrect result or mutation. A refusal
remains open for final playability. Sheet validation passes AC2 below.
Validate subclass gain levels and applicable activation conditions. Supply
reviewed Initiative authority for all 336 baseline creature profiles and
demonstrate the correct printed result or applicable source rule for each
profile in a legal encounter."

**Owner playtest, in full:** "Create and advance a character, repair an
inconsistent sheet, exercise a formerly silent defense and start a fight
with a previously refused creature. Review the protected and still-open
rows."

Each milestone ends with the Owner's playtest and recorded acceptance of the
demonstrated scope.

How this PR bears on each clause:
* **Inventory and CI.** The checks operate as of #265. This PR's run and
  binding are recorded in the PR.
* **Priority findings.** This PR adds the protections above. Their refusals
  stay open.
* **AC2.** Build, rejection and repair are witnessed at creation, on the
  sheet and at advancement through the reviewed levels (`REVIEWED_LEVELS`). Missing provenance is asked for
  before the affected operation.
* **Subclass gain levels and activation conditions.** Unchanged by this PR.
  The earlier records stand.
* **The 336 profiles.** Unchanged since #265.
* **The Owner playtest.** The runner covers every listed act. Running it
  and accepting M1 are the Owner's.

Graphify was not run for this update.

### M2 (issue #231, milestone 2): martial party

*Status: proposed, pending Owner merge (amendments M-4 and M-5 of the M2
candidate). The Owner accepted M1 on 29 December 2026
([#231 comment](https://github.com/AfterworldsAI/afterworlds/issues/231#issuecomment-8210087565))
and authorized M2. This section records rulings the Owner already made; it
grants no new approval.*

* **OD-M2-1 (Owner, 27 December 2026):** "One Sojourner directs one hero.
  The GM runs classed companions with their own persistent sheets, XP and
  advancement." The M2 martial party is the hero plus GameMaster-run classed
  companions; there is no multiplayer and no other control model.
* **Lay on Hands (Owner, 27 December 2026):** "Use the existing choices in
  M2. Let the player select any legal amount, with a separate 5-point cost
  to cure Poisoned." Each legal amount is a fixed option on the existing
  decision protocol; the cure costs 5 points that restore no Hit Points. The
  general numeric-entry protocol stays the Known Unknown *Parameterized
  adjustments*.
* **SRD readings, not Owner decisions:** a companion's zero-Hit-Point
  treatment is the GameMaster's per individual (`playing-the-game.md`:1215),
  recorded at bind with no default ("like a character" recommended); a
  companion's Heroic Inspiration grant is recorded, only the hero expends
  it, and a companion's duplicate may go to the hero by the GameMaster's
  choice (`rules-glossary.md`:867, :869).
* **Ability-generation method (#231 AC2, setup prompt v5):** a GM-led build
  asks the Sojourner which method they used (Standard Array, Point Cost, or
  scores they rolled) and records it as `ability_score_method`; it is never
  inferred and never rolled for them. Until it is recorded, setup lists it
  as a candidate problem and Accept waits. A recorded method is judged
  whole (array permutation; Point Cost 8–15 within 27 points; rolled 3–18
  only). An imported completed sheet, a bound companion and an existing
  sheet without a method stay playable and are never asked or re-judged.
* **Owner route:** the hero plus GM-run companions through creation, combat,
  an exploration or social check, recovery and advancement, then reload.
* **#211 boundary (M-4, resolved as consumption):** companion tokens
  (`character:<companion id>`, placed by narration like the hero's), the
  GameMaster's companion move (the `creature_move` pattern, priced by
  `price_character` on the companion's own sheet and holdings), the reactor
  partition by controller, and the companion Opportunity Attack through the
  hero's existing weapon Opportunity Attack path with the GameMaster as
  chooser, consume #211's existing scene and route queries. The RPG callers
  (`spatial_turn.py`, `creature_moves.py`, `movement.py`) change; no mapper
  app or query changes. A companion is visible to the player only as far as
  a seen token and the narration show it.
* **Who resolves a roll (K-04, built):** each roll resolves on its `actor`.
  This applies both before any die and in `resolve_turn`: an open companion's
  sheet, with the hero among the other subjects, or the hero's
  (`service._resolver_of`). The sequence's character, the Writer's "you" and
  the visible state stay the hero's. A durable replay prepared on the hero
  therefore resolves a companion's roll on the companion, and an effect the
  adapter leaves unaddressed is addressed to it. A companion's rest is the
  exception: rest.py takes the hero as the Turn's character and the
  companion as the rest's `subject` (A-20).
* **Companion choices (Owner companion policy, 30 December 2026):** the
  GameMaster answers every choice a companion's features offer, privately,
  in the same adjudication (`decide_companion_choice`), and the Sojourner is
  never prompted for one. This includes Persistent Rage at a *hidden*
  Initiative. The Owner's 12 December ruling ("hidden Initiative never
  asks") concerns the Sojourner and their standing preference. A companion
  holds no standing preference (the one shared list,
  `rpg_setup.PLAYER_PREFERENCES`, is refused at bind and at
  `companion_advance`), so the GameMaster decides each time.
* **Pauses (K-06, built):** a companion's own operations never pause. The
  hero's own die or Reaction may pause a Turn that carries them. The
  companion's operations before the pause are recorded at the checkpoint and
  folded from their records on resume, never run again. "A delivered Turn
  begins at most one actor turn" stands (U-1 is not lifted): the companion's
  turn begins in an earlier Turn when a creature's turn begins after it.
* **Companion Opportunity Attack (split at the exit, Owner-accepted 30
  December 2026):** the companion's Reaction is the GameMaster's, so nothing
  waits for an answer. The GameMaster states it in the Turn: the creature's
  move ends at the edge of the companion's reach, the companion's
  `weapon_attack` (or a `decline_reaction` naming it) follows with its
  `actor` and `reaction_to`, and the rest of the move follows that. Code
  validates the split before any die: the rest leaves the companion's reach
  at its first step, where it sees the mover and can react. This replaces
  M-4's "through the hero's Opportunity Attack path": that path's
  continuation walks the rest of a route only on the Sojourner's resume.
* **Companions persist and advance (OD-M2-1, built; not Owner-accepted).**
  - A companion is bound, released and resumed by the GameMaster's `companion_bind`, `companion_release` and `companion_resume` in delivered Turns. Its sheet, holdings and history outlive a release.
  - An encounter's XP is pooled and split equally among the helpers the GameMaster names, a companion included (`encounter_rewards`, policy B). Only the hero's share reaches the player.
  - A companion advances by the GameMaster's `companion_advance`, under the same legality as the hero's gain, with the GameMaster answering its choices.
* **Grappled with several grapples (Owner decision A, 30 December 2026; `review-15d-m2/grapple/decision.md`):**
  - Each active grapple is judged separately: it imposes Disadvantage on an attack whose target is not its own grappler, and the roll has Disadvantage once however many impose it.
  - This executes only where the release types the C28 qualifier (`condition_qualifiers.py`).
* **Flight (Owner decision B, 30 December 2026): the mapper geometry is exclusively Claude Duet's (#211).**
  - #231 owns the flight rules and the consumer (`pipeline/rpg/flight.py`, `FlightGeometry`). The interface is `review-15d-m2/flight/duet-interface.md` (`afterworlds.flight/1`, draft revision 2, with the Codex review); its fixtures are `fixtures/flight-v1.json`.
  - This narrows M-4's "no mapper query changes": flight needs mapper storage, updates and queries, all of them Duet's.
  - **Status (31 December 2026).** Duet's #267 geometry is merged into this branch (`dd672a30`, reconciled in `13538755`). RPG flight integration is in progress in the flight lane. At this check no production wiring binds `FlightGeometry`, so a spoken flight on the map is still refused by name before anything moves or is charged.
  - **Acceptance:** fixture and module tests are diagnostics only. The Owner's flight test and joint live flight tests with Duet are still required.
  - The drag, sight, hazard and teleport handoffs sit beside it in `review-15d-m2/flight/`.
* **Worn armor on checks (R-ARMOR, 31 December 2026).** Checks apply worn armor's typed training penalty and Stealth column. The paragraph "Rolls certify the sources they use" above has the details.
* **Retaliation offers within the Turn bound (31 December 2026; prompt contract v57).**
  - **Defect.** Once Shove and Grapple were typed (C28), every Retaliation needed up to five offers plus the attack that triggered it. That is over the five-proposal bound (`ADJUDICATION_MAX_ROLLS_PER_TURN`), so no legal Retaliation could be proposed with a weapon and a free hand.
  - **Representation.** The GameMaster offers each melee weapon in hand, or one Unarmed Strike when holding none. `retaliation.expand` adds every Unarmed Strike way left out from the typed binding, after the unchanged raw bound check and before any check or die.
  - **Derived ways.** Damage, Shove push (the typed `push_ft`), Shove prone, and Grapple with a free hand. Shove and Grapple are added only against a target within their typed size limit (`target_max_sizes_larger`); the completeness check requires the same set.
  - **The creature's save.** It is the GameMaster's `RetaliationJudgment.target_save`, in both the model and the provider tool schema (`caller.py`). Missing where Shove or Grapple is typed, the Turn is refused by name before any die.
  - **What stays the same.**
    - The expanded group is checked as before.
    - The player chooses one way and only that offer resolves.
    - The Reaction is spent once.
    - Option IDs keep their order. A sequence stores the expanded list, so a resume never re-derives.
    - Offering every way explicitly is still accepted.
  - **Bound.** The raw bound is still five. Expansion adds at most four ways to a group (fewer where the GameMaster named some), and a Turn has at most two groups, since each needs its own trigger among the five.
  - **Question text.** "An Unarmed Strike's Grapple and Shove can't be resolved here yet" is now said only where they are untyped. A question stored with it still replays (`retaliation.reproduces`).
  - **Live output budget (not resolved here).**
    - The provider's 512 output tokens (`ADJUDICATION_MAX_TOKENS`) are unchanged.
    - By a character estimate, turn edges, the Bite and one weapon offer are about 1,500 characters (roughly 380-500 tokens). That is marginal.
    - The pre-C28 shape with a separate Damage offer was over the budget already.
    - The adapter does not check a `max_tokens` stop; only schema validation stands between a cut-off and the proposals.
    - Two weapons, or a Multiattack answered twice, do not fit. A Multiattack with two triggers is six raw proposals even compact, so it is refused before any die, as before.
    - **Resolved for #231 M2 (31 December 2026; Codex-verified defect, solution A approved).**
      - **Why.** A companion bind carries its complete sheet. The route's Wren is 8,312 compact JSON characters and Oska 7,039; a complex five-proposal Turn is about 4,500. All three were over 512 tokens.
      - **Decision.** `ADJUDICATION_MAX_TOKENS` is 4096, the setup Writer's cap, for the main adjudication ask only. The four clarification asks (reduction, sunlight, choice, reaction) keep the earlier 512, set explicitly as `ADJUDICATION_CLARIFICATION_MAX_TOKENS`. Each ask is still a single call.
      - **Cut-off refused.** `ProviderCallResult.truncated` is reported by both adapters: Anthropic `stop_reason` `max_tokens` or `model_context_window_exceeded`; OpenRouter `finish_reason` `length`. All five adjudication call sites refuse it as `AdjudicationPassError` before reading it, including a schema-valid prefix: nothing it names is applied, and the failed Turn writes nothing. Dice drawn earlier in the pass, before a clarification, are discarded with it. OpenRouter arguments cut mid-JSON stay the shared `ProviderCallError`, now naming the limit.
      - **Unchanged.** The five-roll bound, one companion operation per Turn, payer, entitlement routing, BYOK, fallback eligibility, streaming (off), and retries (none).
      - **Evidence.** Native installed-SDK response fixtures through both real adapters (`tests/pipeline/provider/test_adapter_cut_off.py`); orchestrator Turns on a real database for award, bind, roll prefix and ordinary Turn. Each clarification ask has a cut-off test that also pins its 512 cap: sunlight and reduction (`tests/services/dnd5e_state/test_adjudication_cut_off_turn.py`), reaction (`test_reaction_question_budget.py`, where every reaction ask checks its cap), and choice (`tests/pipeline/orchestrator/test_companion_choice_cut_off.py`). The size check is a character estimate at an assumed 2.5 characters per token, not a token count. Wren would stop fitting only below about 2.03 characters per token. No tokenizer or model guarantees this.
      - **Limits.** No live provider call was made. Whether a live non-streamed `max_tokens` stop returns a partial tool input or an empty one is not verified; either way it is refused.
      - **Cost.** The main ask can now produce up to 4096 output tokens instead of 512. A Turn's worst case is 4096 plus 512 for each clarification asked. Settlement charges the tokens actually produced (`entitlement/policy.py`): answers of the old size cost the same, and only longer main answers cost more. No price changes.
      - **Clarification schemas.** Estimated at every string's schema maximum and 2.5 characters per token, reduction, choice and reaction (asked one question at a time) fit 512.
      - **Open: sunlight.** Its `sunlight` array is unbounded: one call per position, each with a basis of up to 400 characters. By estimate, three differently placed sunlight-sensitive creatures with maximal bases already pass 512. Such an answer is refused as a cut-off, never read. Raising that ask's cap is not decided here.
      - **Pre-existing, unchanged.** A failed adjudication pass, a cut-off one included, is not settled. That gap belongs to CRD Issue 13.
  - **Open: Retaliation still refused on two routes (production gaps the bound had masked).**
    - **On a map.** `grapple_moves.plan_pushes` refuses a mapped Shove push at or after the Turn's first pause, and a Retaliation offer is a pause. On any map scene since C28, every Retaliation is refused before any die. Options: stage the push to resume after the pause, or a ruling on offering a way that can't execute in this Turn.
    - **Against a multi-size creature.** `grapple._size` cannot pick one size from a stat block printing several (37 of 336, such as Knight, Bandit, Cultist and Commoner). Once Shove or Grapple is typed, every Retaliation against them is refused. Options: a stored creature size, or legality checked across every printed size.
* **The Fighter's half-Speed moves (AC3, 31 December 2026; prompt contract v58, v57 kept in its history).**
  - **Rules.** Remarkable Athlete (`classes.md:4799`, Champion 3) after a Critical Hit, and Tactical Shift (`classes.md:4757`, Fighter 5) after Second Wind with a Bonus Action: move up to half the Speed without provoking Opportunity Attacks. C29 types both as `half_speed_unprovoked_move` (`pipeline/rpg/athlete.py`).
  - **Choice.** At that moment the holder is asked Move or Stay, through the generic pending decision; a companion's choice is the GameMaster's. With no decision source the holder stays.
  - **On a map.** The squares (`athlete_route`, `tactical_route`) or an advance decline (`athlete_move` / `tactical_move` false) are given before any die, through the Withdraw planner. Omitting both on an eligible operation is refused before any die. A different square after seeing the result takes a new Turn.
  - **Five-roll bound.** The move is a field of its operation and takes no proposal. An operation with squares must be the Turn's last (an inherited shortcut), so with Extra Attack a later attack goes in the next Turn, or the earlier attacks decline the move.
  - **Not offered.** On a hidden roll (the move would reveal the hit, as Withdraw refuses at `withdraw.py:207`), on a Reaction's attack, or on a Grapple or Shove. A stated move there is refused, and each record names the reason.
  - **Off the map.** Half the walking Speed. As with Withdraw, none of the turn's movement is spent.
  - **Visibility (closed locally, same v58).** The GameMaster can no longer withhold these moves by hiding the hero's own action.
    - The hero's own Second Wind by a Tactical Shift holder is refused hidden before any use or die (`athlete.prepare`), telling the GameMaster to propose it shown.
    - The hero's own hidden melee attack was already refused before any die (`service._decisions_offered`); its message now names Remarkable Athlete and says to propose it shown.
    - Ordinary own ranged attacks are shown per the prompt and the `visibility` schema text. A hidden ranged attack stays the GameMaster's judgment for an outcome beyond the character's notice (a shot into obscurity). It offers no move and asks nothing, so a hidden hit is never betrayed, as Withdraw refuses at `withdraw.py`.
    - A companion's visibility stays the GameMaster's: its hidden Second Wind or ranged attack records the move as not offered (`hidden`).
    - No new preference is needed: these choices are made knowingly on shown rolls.
    - *Limit.* "Beyond their notice" for a ranged attack is not checked by code. The map is not read to judge it, so no hidden fact is inferred. A GameMaster could still hide an ordinary ranged shot against the prompt; that move is then withheld, and the record names it.
  - **Playtests.** The M1 and M2 scripted routes have no Champion or Fighter 5, so no holder is reached, and their evidence stands.
* **Binding and versions (local, 31 December 2026, Pacific).** The locally recorded, selected and certified release is C30 (schema 42, `47a65e5a-…`; `review-15d-m2/recording-c30/`, `review-15d-m2/native-c30/`). The single M2 bump is still `15b-manifest-25` / `15b-d20-34` (ADR-015b version note). Nothing is published or activated.
  - C30 is C29 (schema 41, `a79a4d5d-…`) under the schema-only lift `5d-lift-schema-41-to-42`: 113 manifest rows now render their enumeration. No fact or acceptance changes, and no component schema id, template digest, operation, fall, award, grapple, flight or S1 pin moved. Only the projection changed, so a store bound to C29 is refused on its projection.
  - C29 moved no governing set either; it typed creature Senses.
  - The inventory is regenerated locally and still under review (not committed); its header now names C30 (the inventory lane's work).
* **Sight for one attack (PR #268 Codex P2, local).** Every reader of "the target can see the attacker" now reads the attack's own resolved sight (`vision.attack_sight`, from light, senses and conditions, or the GameMaster's `target_sees_attacker` where the engine has no answer): Uncanny Dodge, Dodge, Redirect Attack and the hit-defense record shortcut. A `hit_defense.sees_attacker` statement that contradicts the computed sight is refused before any die (`INVALID_SELECTION`), without saying which way. Where vision is untyped or a subject carries projected conditions, each reader keeps its earlier reading. Sight-independent defenses (Deflect Attacks, Stone's Endurance) are never held to it. Focused tests: `tests/pipeline/rpg/test_m2_attack_sight_readers.py`.
* **Invisible Stalker now (supersedes the M1 dated claims on its attacks).** Since C29 types creature senses, its standing Invisible is read as sight, not refused as untyped. An attack on it by an attacker who can't see it rolls with computed Disadvantage; a Blindsight or Truesight that reaches it sees it, and the attack rolls plainly (a sense's range needs the stated distance, else the attack refuses before any die). As the attacker it has Advantage exactly where its target can't see it, but its delivered Wind Swipe still refuses earlier on its own unexecuted mechanics (`tests/pipeline/rpg/test_m1_standing_attacks.py`, M1 test IDs kept). Its creature-XP hold (`unapplied_defense`) is unchanged: that screening is C16's and historical, and a hold is lifted only by a separate review of the 77 held templates, never by an engine change alone (`creature_rewards.py`). A kill of it still pays nothing. Reviewing that hold is future work.
* **The Net.** Escaping a Net is typed and tested (`thrown.py`, `net_escape`; `test_m2_gear_turns.py`). Destroying a Net (damage to an object) is still refused by name.
* **M2 stays open.** Closing it needs all of these; nothing here claims acceptance:
  - the integrated merge candidate;
  - the Owner's playtest of the route;
  - the Owner's flight test and joint flight tests with Duet.

  Current implementation, gaps and dependencies are in `review-15d-m2/README.md`.

## Surfaced for the Owner

* **Rage and Primal Knowledge (policy to confirm).** See "Rage and Primal
  Knowledge in an ordinary turn". (a) *Resolved by the Owner's ruling on
  hidden checks:* the player's standing per-skill preference decides, never
  the GameMaster's proposal (see "Primal Knowledge's standing hidden-check
  preference"). (b) *Resolved by Owner ruling A:* the
  10-minute cap is the GameMaster's attested elapsed time for the Rage, no
  longer a count of turns (see "Rage's elapsed time"). (c) *Built for
  finished rests:* a GameMaster-attested Short or Long Rest regains Rage's
  typed uses (see "Finished Short and Long Rests", superseded by "Rests as
  episodes", which executes interruptions on the unrecorded C19 facts). Hit Point Dice spending and other untyped rest
  benefits are refused by name. (d) A contest check that Primal Knowledge would offer is refused
  until a contest can ask. (e) Outside initiative, Rage's time is the turns
  the GameMaster begins and ends, the existing pattern for every
  turn-bounded effect.

* **Primal Knowledge specialty: points of interpretation** (see "Primal Knowledge specialty in play").
  * *Recall only in a no-roll Turn.* This narrows the ruling. "Including what the character already knows without a roll" makes the no-roll recall one case, not the only one. As built, a recall beside any roll fails the Turn, including a weapon attack or a move that triggers Opportunity Attacks, and a check's narration gets no depth. The alternative is a separate ledger entry (as `rpg_creature_movement` is), which carries the depth beside rolls without touching `writer_views`. This does not block today, because every specialty holder's checks are refused, but it will once Barbarian checks execute.
  * *Depth tiers.* The GameMaster reports `broad`, `focused` or `narrow`, and the Writer gets fixed text: "a sound working knowledge of its common facts", "a detailed knowledge, less common facts included" and "a deep, specific knowledge, down to fine details a generalist would miss". The tiers and their wording are an engineering reading of "the narrower the subject, the deeper the knowledge". Please confirm them.

* **Primal Knowledge when every list skill is held (option A, ruled).** See
  "Barbarian 3 and the Primal Knowledge exchange". The Owner picked option
  A (relayed): the exchange runs through any eligible earlier skill choice
  (class, multiclass, Keen Senses, Skillful, Skilled), and fixed grants
  remain. The linked-exchange ruling (relayed 10 December 2026) extends it
  to any finite chain, which is now built. With no chain, ruling C (relayed
  10 December 2026) is built: offered narrower domains of skills already
  known, or forgoing, either completing the level and its Rage benefit;
  missing evidence is refused by name first. Readings to confirm: the moves
  inside a chain follow the ordinary duplicate rules (a Decision A overlap
  is allowed, a repeat within one acquisition is not); the offered domains
  are an authored, setting-neutral list rather than ones drawn from the
  story's setting (no setting source is read, to avoid hints and paid
  calls); and every skill the character is proficient in is offered, not
  only the Barbarian list.
* **Gaining a level (built on this branch).**
  The table is C14 (recorded) and the award is the GameMaster's operation
  (the earlier recommendation 2a); see "Gaining a level (C14, this
  branch)". The Hit Point Die under `player_rolls` (C13 D2's in-play half)
  is built as the earlier recommendation, a stored request before the
  roll, on the instruction of 8 December 2026 ("Finish the normal player
  roll path using stored pending rolls where supported, confirm no reroll
  on retries"); the request is kept in the advancement log because the
  15b pending-roll table does not support a roll outside a Turn (see "The
  die"). That instruction is recorded as engineering direction, not as a
  wider Owner Decision on C13 D2. Settled by the sources, not Owner
  choices: a level raises the Hit Point **maximum** only
  (`character-creation.md:775`, "add the total … to your Hit Point
  maximum"), so current Hit Points do not move; Experience Points are the
  GameMaster's award (`rules-glossary.md:788`), so a Sojourner's request
  awards nothing; a gained level whose feature an operation's guard
  refuses is milestone 1's precise refusal, gained when the level itself
  yields a valid sheet, with the feature's row left open (#231 milestone 1).
  A challenge or adventure award is the GameMaster's discretion
  (`rules-glossary.md:788`); a creature's XP is its printed stat-block value
  (`monsters.md:203-207`), never the GameMaster's amount. It is paid per
  ended encounter as "Encounter settlement" describes, under the Owner's
  decisions relayed there (any party member's kill at any visibility, a
  GameMaster-determined neutralization, helpers named with their
  contributions). Engineering choices for the Owner to confirm: a reviewed
  template allowlist (`creature_rewards.REVIEWED_TEMPLATES`, 259 profiles)
  stands in for typed facts about special lifecycles, and gates a
  neutralization too; holding the Death Burst creatures (the death is
  final, but the kill does not execute the burst) is reversible; "within
  the encounter" is judged by the delivering Turns' timestamps
  (superseded: see the combined #231 candidate above); a companion
  is recognized by an open association only; the claim names its defeats
  explicitly, so a creature left unnamed when its encounter settles is
  never paid; a kill outside a tracked encounter is not paid. The reward is
  consumed per creature in `rpg_creature_rewards` (migration `0058`, no
  longer written) and `rpg_xp_settlement_creatures` (`0059`); no cap is
  added.
* **What Experience Points do for a stat-block companion (open, not
  decided in code).** Policy B gives a named NPC companion a share; the
  share is recorded by the creature's identity in `rpg_xp_shares` and
  nothing else moves. No existing authority says what happens when such a
  creature has gained "enough" XP: SRD 5.2.1 ties XP to *character*
  advancement only (`character-creation.md:651-653`, the Character
  Advancement table; `rules-glossary.md:788`), a stat block has a Challenge
  Rating and no level or XP total (`monsters.md:203-207`), and neither
  `known_unknowns.md`, the accepted ADRs nor the 2b state model
  (`CreatureState`, no XP or level field) addresses it. Affected boundary:
  any reader that turns a creature's `rpg_xp_shares` total into a change of
  its stat block, Hit Points, CR or state (none exists). Options:
  (a) record only, as built: the share is the companion's, kept for audit
  and for a later rule, and never changes its stat block;
  (b) the GameMaster may move a companion to another stat block (a higher
  CR of the same kind) at a threshold the Owner sets, through the 2b state
  service with its identity, wounds and conditions kept;
  (c) a companion that should advance becomes a character with a class
  sheet (a 2b and setup change);
  (d) companions receive no share (contradicts policy B as assigned).
  The integration assignment of 8 December 2026 relays the Owner's
  decision that companion shares are durable and stat-block progression is
  separate from payout: that is (a) as built, and it leaves whether and how
  a companion later progresses (b or c) open, each needing its own ruling
  and state work.
  The roster of admitted cells (`REVIEWED_LEVELS`) widens only by review
  against the SRD text or by typed facts that mark a choice.
  The adjudication tool gains a field (prompt v25) without moving
  `ADAPTER_VERSION`, following the held correction, which added its tool
  field the same way: the version covers the d20 operations and their
  certification, and an award is not an operation. Confirm, or bump it.
* **A first level in a new class (C15, built locally on
  `crd-15d/advancement-on-c15`, unpublished).** Open for the Owner: how a
  printed "or" Primary Ability row meets the prerequisite. The C15 recording
  left it open; this slice reads `any_of` as met by any one ability, on the
  instruction of 8 December 2026 ("preserving printed any/all"), recorded
  as engineering direction, not an Owner Decision. Confirm, or rule
  otherwise. Settled by the sources, not Owner choices: entry grants only the
  `as_a_multiclass_character` traits, never the level 1 starting set
  (`character-creation.md` "Proficiencies"); its Hit Points are a level
  after 1 (`:899`). Monk and Barbarian are admitted; every other class's
  entry needs a level 1 choice the sheet cannot record at a gain, and is
  refused by name. Barbarian 1 (local, `crd-15d/proficiency-barbarian-entry`)
  is the first entry that takes a choice: its Weapon Mastery's two kinds are
  picked on the level-up offer from the bound rule's admitted kinds (Simple
  or Martial, and Melee from each weapon's own `WeaponRangeClassFact`; the
  28 SRD rows), refused before any die when wrong, and recorded with the
  gain under the feature's component and schema; `grants.weapon_mastery`
  now executes the same Melee restriction in play. Residuals, not built:
  Rage activation and effects, Unarmored Defense (refused by the Armor
  Class guard, as Monk's), the Long Rest mastery swap, mastery count growth
  at later levels, and Rogue's own Weapon Mastery (its rule types no
  category and requires proficiency; `grants.weapon_mastery` refuses any
  recorded Rogue choice as an invalid selection, a wrong verdict for a
  legal pick, so a Rogue/Barbarian holding one cannot use either mastery in
  play; the entry itself still commits; *since 20 December 2026
  (`crd-15d/m1-contributors-and-repair`):* the Rogue's, Paladin's and
  Ranger's kinds are judged by proficiency, and play uses the same check,
  see "M1 current status (contributor precision and choice repair)"). A Rogue's weapon attack is also
  refused before any roll by the Sneak Attack guard. Each class's Weapon
  Mastery choice is recorded separately under its own feature; distinct
  choices may name the same kind, and its mastery then applies once. The
  Melee restriction `grants.weapon_mastery` now executes is a runtime
  change carried by the batch's unpublished `15b-d20-11` adapter move
  ("Rolls certify the sources they use").
  The entry's fixed proficiency grants are now written (local batch,
  "Sheet legality: proficiencies and training"); Bard, Ranger and Rogue
  entry also needs a proficiency choice and is refused for it. A level-up
  view now lists one line per other class.
* **Overlapping proficiencies (decided: A; built).** Owner Decision A, as
  relayed by the 9 December 2026 assignment for this batch (not the Owner's
  own message; no ruling is recorded on #231 at the last check): a player
  may choose a skill or tool a different source already grants; the choice
  is spent, both grants stay attributed, and one Proficiency Bonus applies;
  the overlap is shown at the player's entry surface before confirmation,
  to keep or choose again. Built as "A choice repeating another source's
  grant" above; the question as it was put follows.
  The SRD states how a choice is made ("Choose 2: Acrobatics, Animal
  Handling, Athletics, History, Insight, Intimidation, Persuasion,
  Perception, or Survival", `classes.md:4524`) and that the bonus is not
  doubled ("Your Proficiency Bonus can't be added to a die roll or another
  number more than once", `playing-the-game.md:474`), but no SRD 5.2.1 text
  says whether a choice may name a proficiency the character already has.
  Concrete case: a Sage ("Skill Proficiencies: Arcana and History",
  `character-origins.md:53`) Fighter choosing History. Outcomes: (A) the
  pick is legal and redundant, so the player has one fewer distinct skill;
  (B) the pick must be another option, so the player gets two new skills.
  Impact: which skills and tools a player actually ends with at setup and
  at every later choice. Before the ruling a chosen duplicate was held
  (`missing_authority`, choose another); that hold is removed. Fixed
  overlaps between sources were and are accepted, each with its source.
  Two source-text corrections to the Option A build (9 December 2026):
  * Primal Knowledge says "another skill of your choice from the skill
    list available to Barbarians at level 1" (`classes.md:282`). **Owner
    Decision B** (relayed by the 9 December 2026 assignment, which kept
    Decision A for every other choice): its pick must be a skill the
    Barbarian was not already proficient in, from any source, when they
    gain the feature. Built for new choices (setup, the player's repair
    picks) and stored sheets (review and repair):
    * A pick that a source gained earlier already gives (a Soldier's
      Athletics, the Barbarian level 1 picks, a Rogue's skill chosen at
      character level 1 before Barbarian 3) is refused. The earlier grant
      stands, no keep-it note is offered, it is not offered as an option,
      and repair never re-sources the pick. The player removes it and picks
      another in one request.
    * A source gained later (a Rogue entered at character level 4 choosing
      the same skill) is an ordinary Decision A overlap. It is legal and
      noted, and it never makes the Primal Knowledge pick wrong, so a later
      pickup invalidates nothing retrospectively.
    * When is read only from recorded evidence: `level_history`, the
      progression level of each feature, and the feat selection a pick
      cites. Grant order is not used. Where that does not place the other
      source, `missing_state` asks for the evidence. The pick is neither
      refused nor passed, gets no note, and the player may replace it. This
      happens for Skilled picks that cite no selection, when the feat came
      from both an origin and a later Ability Score Improvement.
    * Same-level sources count as not earlier.
    * Residual: an Ability Score Improvement gained both before and after
      Primal Knowledge, with one feat selection from it, is also undated.
      The sheet does not record which gain took the feat.
    * No typed fact states "another", so `proficiency_legality` names the
      choice in code (`_NEW_SKILL`).
    * Proved by `test_proficiency_legality.py` (Soldier, Rogue-first and
      Rogue-later chronology, offers barred both ways, undated Skilled) and
      `test_sheet_proficiencies.py` on a real database, through setup
      validation and the player's repair seam.
  * Skilled is "_Repeatable._" (`feats.md:57`), and each selection gives
    its own three choices. Acrobatics once in each of two selections is an
    Option A overlap, noted on the later pick, and does not count as a
    repeated choice. See "Held, not decided in code" above for how
    selections are told apart.
* **Pre-existing grant faults do not block play (engineering choice to
  confirm).** A sheet stored with grant faults is named on review and
  offered the fixed-grant repair, but its revisions and level gains are
  refused only for faults they add. Alternative: refuse any revision of a
  faulty sheet until repaired (would block advancement for every sheet
  stored before this check that has an unmade choice until its player makes
  it through the repair).
* **A repair under a reduction that leaves no maximum (decided 7 December
  2026; built).** The Owner chose the held correction: see "A correction a
  recorded reduction would leave with no maximum". Still open under it:
  the three readings listed there; recording the ruling, and the
  8 December decision that Afterworlds pays for the correction's Turn, on
  #231; whether repeated deferrals of a re-sent correction, each a waived
  Turn, need a limit (none is set); a way for
  the player to withdraw a held correction (none is built: the next Turn
  settles or defers it); and the reduction itself, which nothing in play
  writes yet (2b F9: "applying it is 15c's"), so today a reduction exists
  only on a sheet that arrived with one.
* **Self-reported evidence on repair (C13 D2, as merged).** A sheet with no
  evidence may report any in-range die result for each past level, so its
  player can record the highest legal maximum. The route exposes that
  merged behaviour and adds no origin field. Alternatives: (a) as delivered;
  (b) accept only the fixed value for a level the product did not roll;
  (c) accept a reported roll only when the story's `dice_handling` is
  `player_rolls`.
* **Adoption from the product.** A sheet on a superseded binding cannot be
  repaired or played until adopted, and 2b adoption has no route. Whether
  the Sheet panel should offer "adopt the current rules" is new product
  surface; not built here.
* **No event log for a sheet revision (invariant 11).** 2b stores a
  character's current document and a revision counter; a revision through
  `rpg_sheet` (merged with C13, and now reachable by a player's repair)
  keeps no before-image and no record of who changed what. A repair can
  lower current Hit Points between turns. A held correction is the
  exception: it has its own event log (`rpg_sheet_corrections`), and so
  are an award and a level gained (`rpg_sheet_advancements`, with
  before and after values).
  Alternatives for the rest: (a) as delivered,
  with the application log line; (b) an append-only sheet-revision event
  (a migration and a 2b store change) written in the repair's transaction.
  Recommended: (b). Advancement does not wait on it: a level gained has
  its own record.
* **Hit Point legality (decisions needed).** Evidence and options are in
  `review-15d-m1/candidate-c13/DECISION-EVIDENCE.md`:
  D1 authorize the native preview of C13 (until a successor is recorded,
  creation stays unvalidated and advancement refuses); D2 whether a die
  result the Sojourner reports counts as a recorded roll (invariant 10);
  D3 whether recorded evidence may ever be corrected; D4 which operations
  wait for missing evidence (as delivered: advancement and repair only);
  D5 whether the attunement increase belongs in the stored maximum; D6 two
  source readings (the minimum with the fixed value; a minimum followed by a
  modifier increase).

* **Parameterized adjustments (Known Unknown).** `known_unknowns.md` keeps
  upcasting and variable resource recovery open, pending an Owner scope
  decision and an ADR-015b parameter contract. CRD Issue 15d's requirement
  (for example *Fireball*'s slot scaling) appears to answer the scope half.
  The typed parameter contract is still an ADR-015b amendment, needed before
  milestone 3 casts.
* **Adapter version (decided under existing precedent, for review).** The
  guard changes runtime behaviour (Thaumaturge Religion checks rolled under
  `15b-d20-8` on `main`; they now refuse) without moving any governing set or
  fingerprint. ADR-005c binds certification to the adapter version, and
  `issue-15c-bounded-d20.md` treats a version as covering the behaviour of
  the branch that introduced it, so a published version is not reused for
  new behaviour: the adapter is now `15b-d20-9` (manifest unchanged), and the
  inventory header and the two proofs are re-bound to it. ADR-015b's C10
  recertification kept its versions because no fingerprint moved *and* no
  runtime behaviour changed; here behaviour changes. The version is
  provenance only; no resume or stored-record path compares it.
* **C11 recording (5 December 2026).** The Owner accepted C11 for recording;
  it is recorded and selected (`review-15d-m1/recording-c11/`). Only
  `creature_attack`'s fingerprint moved (Find Familiar's effect gained its
  turn fact), so the manifest moves to `15b-manifest-9`; adapter code is
  unchanged. The inventory was regenerated from main `113c2ff`: 413 component
  rows gain facts and digests (73 change handling), no identity is added or
  removed and every disposition is kept. The two guarded-refusal proofs were
  re-run (31 linked tests pass) and re-bound; their digests did not move. The
  new facts are recorded authority only: every new row stays `open`, and no
  operation reads them yet (combat entry now reads the Initiative entries;
  see "Review correction"). The 220 then-admitted profiles' printed
  Initiative equals their Dexterity modifier in C11.
* **Sunlight at Initiative (decided 6 December 2026; three follow-ups).**
  The Owner's ruling is implemented: see "Sunlight at combat entry". Open:
  1. **C12.** Resolved: accepted and recorded on 6 December 2026
     (`review-15d-m1/recording-c12/`).
  2. **Same circumstances.** Code reuses a finding when the GameMaster names
     it (`established`). It cannot itself tell that two entries share a
     position and time: the scene has no typed sunlight, time or shelter
     state. Alternatives: (a) keep the GameMaster's reading, as delivered;
     (b) add a typed scene fact (for example per map area and time of day)
     that code compares, which is new #211 / world-state scope.
  3. **`RollPurpose.DETERMINATION`.** The coin needed a roll purpose. One was
     added to the ADR-015b vocabulary with an amendment note, as `RECHARGE`
     was. Confirm, or name the existing purpose it should use.
  4. **A coin on an undelivered Turn.** Resume and replay reuse the coin. A
     Turn that fails or is blocked before delivery persists nothing, so a
     second adjudication flips again. Nobody saw the first coin and the
     Initiative dice behave the same way. Keeping it would mean writing a
     determination before delivery, against the atomic-delivery rule (AC6).
     Alternatives: (a) as delivered; (b) persist the coin ahead of delivery.
  5. **A missing determination.** Resolved by the Owner's instruction of
     6 December 2026: obtained automatically (one clarification; the hidden
     coin only for an answer of `ambiguous`; a failed or malformed
     clarification fails the pass). One consequence to confirm:
     (a) *A second GameMaster call.* The adjudication pass was single-call;
     an omission now costs one more call on the same request, billed with the
     pass. The alternative with no extra call is to flip at once on any
     omission, which gives the coin to scenes that were not ambiguous.
     (b) *A failure of that call.* Resolved in review remediation: a
     provider failure, a malformed answer or an incomplete one fails the
     pass like the proposal call; none falls back to the coin.
  6. **The interim list.** Resolved: removed with C12 recorded.
  7. **Saves and contests outside a tracked fight.** Resolved in review
     remediation: those operations carry their own sunlight call and coin
     (see "Sunlight at later rolls").
  8. **Conditions that change mid-fight.** Resolved in review remediation:
     each later roll is determined for itself, and a fresh call replaces
     the finding.
* **Combat entry: identity across the story (decision needed only if wanted).**
  An individual's persistent identity is its creature instance. If the Owner
  wants a narrated individual tied to its Story Bible cast entry so that code,
  not the GameMaster, prevents a second instance of the same cast member, the
  alternatives are (a) a `cast_member` reference on creature state (a 2b
  schema change) or (b) leave re-identification to the GameMaster from the
  scene, as delivered. Evidence: `SubjectReference` already admits
  `cast_member`; `CreatureState` has no field holding one.
* **Combat entry: the scene's stat-block list.** Every adjudication request
  now carries the binding's 336 creature record keys so a newcomer can be
  named. It is outside the cached stable prefix. Listing them only on demand
  needs a second GameMaster call, which the single-pass design does not have.
