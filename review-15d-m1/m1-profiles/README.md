# M1: Initiative evidence for the 336 creature profiles

CRD Issue 15d (#231), milestone 1 exit: "Supply reviewed Initiative authority
for all 336 baseline creature profiles and demonstrate the correct printed
result or applicable source rule for each profile in a legal encounter."
This closes the "336 creature-profile rows link no proof" item
(`issue-15d-srd-playability.md`, M1 outstanding item 9). It proves no row
playable, and every row stays `open`.

*Rebound 26 Dec 2026:* now bound to the selected C27: oracle
`…-c27.json` (`test_the_evidence_runs_on_the_selected_c26` asserts it; the
node keeps its name because 337 inventory links name it), projection
`25e1654b-2db5-5d8a-b340-f0a060407f29`, and on this tree adapter `15b-d20-32`
and manifest `15b-manifest-24` (`capability.py`, as pinned by
`test_item_creature_binding.py`; the notes' tag reads
`ADAPTER_VERSION`). The C26 paragraphs below are as first written.
*Originally:* the selected C26: oracle `srd-5-2-1-corpus-8781d4e0-a3b-c26.json`,
projection `e2a302e9-ace9-542f-93cb-ba29ed6a16ca`, adapter `15b-d20-27`
(bumped by a peer edit in the shared tree's `capability.py`; its comment names
this Stalker change), manifest `15b-manifest-19`, base override set. There is one engine change: the
Invisible Stalker's standing Invisible is read at its Initiative roll
(`encounters._with_standing`; see the Stalker section below).

## What was there, honestly

* `test_printed_initiative.py` compares the engine with the C26 fact it reads,
  in one loop node for all 332 printed profiles. A wrong fact would pass, and
  the loop has no per-row node to link.
* That file also pinned the Invisible Stalker to **one d20**, which is wrong by
  the source. Both of its Stalker assertions now expect `2d20kh1` (the
  parametrized node IDs are unchanged, since the inventory links them).
* The AC1 catalogue's creature scan covers saves, damage, zero HP and turn
  start. It does not scan prose that changes a creature's own Initiative roll.

## What is added

`tests/pipeline/rpg/test_profile_initiative_evidence.py` has 687 nodes. Its
focused run, together with `test_standing_invisible.py`, passed 698 nodes in
1 min 33 s (FOCUSED DIAGNOSTICS ONLY).

* **Source-linked, per profile.** Each profile's printed `(modifier, score)` is
  parsed from its own stat block in the pinned markdown, at the inventory
  anchor; the heading must match the profile. It must equal C26's
  `CreatureInitiativeFact` (`…print_the_same_initiative[key]`, all 336 nodes).
* **Ordinary (323).** Each profile enters beside the Sojourner's wizard through
  `D20RulesSystemAdapter.resolve_roll`, made as production makes a newcomer.
  The Avatar of Death enters as a continuing creature. It rolls one d20 plus
  exactly the source modifier, at Initiative and on joining (one node per
  profile).
* **Sunlight (8).** The same check by the GameMaster's call: in the shade it
  rolls `1d20`, and in sunlight `2d20kl1`, at both doors. The block must print
  its sunlight trait.
* **Invisible Stalker (1).** A narrated, stored or recorded-Invisible Stalker
  rolls `2d20kh1` + 7 at both doors, naming `glossary.invisible/surprise`
  once. A control removes the trait reading, and the narrated Stalker is then
  reported (one d20).
* **Unprinted (4).** The block prints no entry, C26 has the null pair, and the
  creating spell's own line states the creator's count (`spells.md` 406, 2315,
  2750, 5275).
* **Membership.** Rows, binding creature records and classes partition the
  336. The source's own count of printed Initiative lines across every pinned
  file is 332, and the inventory's `initiative` reading agrees.
* **Omission control, independent of any runtime list.** A phrase scan
  (`SCAN`) runs over every profile's block. Each of its 44 source lines, across 17
  traits, has a reviewed disposition (`REVIEWED`); an unreviewed hit, a
  stale review or a new holder fails. A score check finds exactly two printed
  scores that are not 10 + the modifier.
* **Negative controls:**
  * dropping a review, adding a holder, or a stale review is reported;
  * dropping or doubling a profile in the partition is reported;
  * a mistyped source line differs from the binding;
  * reading Dexterity in place of the printed modifier, by monkeypatching
    `encounters.facts_of`, is reported for exactly the ordinary profiles whose
    source modifier differs (over 100, the Archmage among them);
  * removing the typed sunlight reading (`encounters._in_sunlight`) makes all
    eight refuse;
  * removing the standing-condition reading (`encounters._with_standing`)
    reports the Stalker.

## Links (`refresh.py`)

Linked IDs are selected from pytest's own collection, not composed by hand.
There are 823 distinct IDs: 687 in the evidence file, and the rest are
existing witnesses and the two new Stalker files. Focused runs passed:
* the existing witnesses: 113 adapter-level in 1 min 28 s, and 9 delivered
  over HTTP in 26 min 43 s (before the Stalker fix, and unaffected by it);
* after the fix: `test_printed_initiative.py` with
  `test_standing_invisible.py`;
* the evidence file with `test_standing_invisible.py` (698 nodes);
* the evidence file again after a typing edit (687 nodes);
* after the review additions: `test_standing_invisible.py`,
  `test_printed_initiative.py`, `test_encounters.py`,
  `test_sunlight_at_entry.py` and `test_created_creature_turns.py` together
  (216 passed in 1 min 43 s);
* the new HTTP Stalker node with the one existing HTTP node the fix
  invalidated, `test_a_held_template_kill_pays_nothing[unapplied_defense]`
  (2 passed, 26 min 37 s), then the HTTP node again after its disclosure
  checks were added (1 passed, 13 min 36 s). These are diagnostics, not the
linked-proof run. Peer sessions edited engine files (`attacks.py`,
`defense.py`, `saves.py`, `service.py` and others) and `test_weapon_attacks.py`,
whose `_attacker` and `_creature` this file imports, in the shared tree while
these runs took place. The runs therefore cover that moving tree, not a fixed
head. The integration owner's linked-proof run on the final head is the one
that counts.

| Class | Rows | Linked per row |
| --- | --- | --- |
| ordinary | 323 | own source node and both-door node; the Dexterity bypass control; shared |
| sunlight | 8 | own source and sunlight nodes; the sunlight bypass control; that template's `test_sunlight_at_entry.py` nodes; shared |
| always Invisible | 1 | own source node; the six narrated/stored/recorded nodes and the bypass control; its `test_printed_initiative.py` nodes; every `test_standing_invisible.py` node; the score check; shared |
| unprinted | 4 | own source and spell node; that template's `test_printed_initiative.py` refusal and placement nodes and its `test_created_creature_turns.py` nodes; shared |

* **Shared by all 336:** binding, membership, source review and three controls.
* **Explicit extras** (`EXTRAS`), for witnesses whose IDs do not name the
  template; every collected parametrization of each is linked:
  * the Otherworldly Steed's riding and Incapacitated-creator nodes;
  * the Draconic Spirit's unseen-spirit node;
  * the Avatar's newcomer refusal;
  * the Giant Fly's item-placement nodes in `test_item_created_creature_turns.py`
    and `tests/pipeline/orchestrator/test_item_created_creature_turn.py` (a
    peer's change). They replace the old recorded-placement refusal, whose node
    in `test_created_creature_turns.py` no longer exists.
* **Row notes** (`ROW_NOTES`) replace the class note where it would be untrue:
  * the Giant Fly and the Avatar of Death are created only by items that are
    not executed (the Ebony Fly figurine, the Mysterious Deck);
  * the Steed refuses when ridden or when riding is unstated.
* **Earlier output is replaced.** A row whose note begins with this script's
  own tag (`PRIOR`, any C-release) is replanned, not refused, so the C26 notes
  and proofs can be rebound. Self-tested.
* **Delivered Turns** (`POST /api/stories/{id}/turns`), linked only to the
  profile each one enters:
  * Archmage: start and join;
  * Gray Ooze: join (it also links the score check);
  * Kobold Warrior: three sunlight Turns;
  * Shadow: two;
  * Giant Insect: refused at both doors;
  * Invisible Stalker: a narrated Stalker at the start
    (`test_standing_invisible_on_published_release.py`);
  * *added 26 Dec 2026*, the six created profiles, in
    `tests/ingestion/mechanical/test_created_profiles_on_published_release.py`.
    The creator is a legal sheet that the setup's own validation passes with
    nothing left to choose (`created_profile_builds.py`,
    `test_created_profile_builds.py`), and the creature is already in play:
    * Giant Insect, Animated Object, Draconic Spirit: they join behind a
      concentrating creator with no die and keep that place across a reload.
      The creator's own start is refused. The Giant Insect also links the
      five no-creation controls.
    * Otherworldly Steed: unridden, it shares its creator's count across a
      reload; ridden, it is refused.
    * Avatar of Death: it rolls its printed +3 across a reload.
    * Giant Fly: stated unridden, it follows its creator at both doors. Ridden
      or unstated, it is refused at both doors.

*Added later on 26 Dec* (inv30 §4), as `EXTRAS`:
* **Legal creators.** Each of the six links its creator's setup node in
  `test_created_profile_builds.py`. That node is parametrized by spell; the
  Avatar and the Fly use the Summon Dragon Wizard 9. All six also link the
  two build controls.
* **Giant Insect riding controls.** Riding is the item's rule, not every
  after-creator placement's
  (`test_a_spell_creature_after_its_creator_still_needs_no_riding`). A
  disabled figurine leaves the spell path alone
  (`test_the_spell_path_is_unaffected_and_still_governed`).
* **Giant Fly binding.** The four figurine-binding nodes in
  `test_item_creature_binding.py`, plus the peer's prompt node and its
  no-origin printed-roll node.
* **Giant Fly note.** It now keeps two cases apart:
  * not summoned: it rolls the printed +1 (adapter level);
  * stated as the figurine's creature: it never rolls. Placed unridden,
    refused when ridden or unstated, refused when the figurine is disabled.
  * The delivered Turns witness only the stated origin.

`refresh.py --collect` on this tree (26 Dec 2026, after these links; writes
nothing): `profile rows 336 …`, `distinct linked IDs 873 of 938 collected`,
`already linked 336`, and all linked IDs collect. Neither `--dry` nor
`--write` was run. `test_refresh.py`: 5 passed.

Each row gains `proof` (header binding, the row's own `digest`, the tests) and
a `note` with an `Open:` residual. Its disposition is unchanged, so
`srd_inventory.check` reports the proof as `pending`, not credited. A record
row cannot close while its trait and action components are open (M4).

```text
venv/Scripts/python.exe review-15d-m1/m1-profiles/refresh.py --collect   # default
venv/Scripts/python.exe review-15d-m1/m1-profiles/refresh.py --dry       # + check, all assumed passed
venv/Scripts/python.exe review-15d-m1/m1-profiles/refresh.py --write     # integration owner only
venv/Scripts/python.exe -m pytest --no-cov review-15d-m1/m1-profiles/test_refresh.py
```

`--dry` on this tree printed:

```text
profile rows 336 {'always_invisible': 1, 'ordinary': 323, 'sunlight': 8, 'unprinted': 4}
distinct linked IDs 827 of 890 collected
already linked 0
check errors on profile rows 0 elsewhere 89
  1 x checked in '15b-d20-26', generated '15b-d20-27'
  88 x proof is not bound to the current adapter_version
pending (linked, not credited) 336
dispositions {'open': 5715, 'guarded_refusal': 88}
srd_inventory.check is not ok
```

**What the 89 errors are.** The shared tree's `ADAPTER_VERSION` is now
`15b-d20-27`, but the checked-in header and the existing proofs still say
`-26`. Zero errors on the profile rows does not mean their planned proofs are
current: they copy the header's `-26`, and pending proofs are not checked for
binding. The run before the bump had no errors.

**`--write` order.** `--write` refuses until the header's `adapter_version`
equals the code's (`require_bound`, self-tested), because proofs copy the
header binding. Regenerate the
header and rebind the other proofs first; the profile notes take their tag
from `ADAPTER_VERSION`.

The refresh reads the working inventory and refuses in four cases:

* the file is not byte-for-byte in `serialize_inventory` form (it is on this
  tree), so `--write` cannot rewrite unrelated bytes;
* a profile row is not `open` with no proof or note, unless it already holds
  exactly the refresh's output;
* a linked ID does not collect;
* the header or any other row changes.

**Linked-proof cost.** The write adds six files to `proof_tests` beside the
new one:
* the three published-release files (the Stalker's adds one HTTP node);
* `test_standing_invisible.py`;
* `test_created_creature_turns.py`;
* `test_sunlight_at_entry.py`.

*Added 26 Dec 2026:* the rebind adds five more files. Three are fast: the
peer's two item-placement files and `test_item_creature_binding.py`. The fourth
is `test_created_profile_builds.py`, which uses the store seed. The fifth is
the created-profiles HTTP module: 17 nodes on the shared session seed, about
9 to 10 minutes after the seed.

`run_evidence` runs whole files, and the published-release files are slow:
9 of their nodes took 27 minutes, and the Stalker's node with the re-run
reward node took 26 min 37 s. CI takes
the shards' outcomes instead, so CI adds no run. A local linked-proof run grows
accordingly. Dropping the `DELIVERED` links removes that cost, and with it the
delivered-Turn evidence. `test_srd_inventory.py` pins no linked-ID or
proved-row count, so the write moves no pin there. **Not run here:** `--write`, the linked-proof run and
`test_srd_inventory.py`; those are the integration owner's.

## Findings and legal limitations

* **Fixed: the Invisible Stalker's Initiative.**
  * The rules, checked in the pinned source:
    * "The stalker has the Invisible condition" (`monsters-A-Z.md`:10103);
    * "If you're Invisible when you roll Initiative, you have Advantage"
      (`rules-glossary.md`:992), and the printed 22 = 10 + 7 + 5 agrees;
    * surprise gives Disadvantage (`rules-glossary.md`:1435,
      `playing-the-game.md`:893);
    * the two together cancel to one d20 (`playing-the-game.md`:409).
  * Before: a narrated or stored Stalker recorded no condition and rolled
    `1d20+7`, because `conditions.effective` reads recorded conditions only.
  * Now: `encounters._creature` reads its Advantage through
    `_with_standing`, at both doors and for narrated newcomers and stored
    instances alike (`prepare_start` sends every rolled creature through
    `_creature`). It reads C26's typed
    `CreatureConditionGrantFact(Invisibility, trait, self, Invisible)` and
    adds the condition for that roll only, under the glossary rule's own
    label.
  * How each case behaves:
    * **No doubling.** A Stalker already recording Invisible adds nothing, and
      shares a roll with an unrecorded one.
    * **Surprise.** One d20, with both sources named, at the start and for an
      unaware arrival.
    * **Overrides.** Any override of the Stalker's template refuses through
      `certify_template`. `glossary.invisible/surprise` is in the governing
      set of both doors (tested).
    * **Suppression.** There is no typed suppression in C26. Any recorded
      active effect, Faerie Fire for example, refuses before any die (the
      existing `other_effects` guard).
    * **Unplaceable grants.** A grant whose section, subject, `applies_when`
      or qualifier this code cannot place refuses.
  * **Sibling audit.** In C26 only the Stalker carries a
    `CreatureConditionGrantFact` (a test pins this). The Will-o'-Wisp's
    Vanish gives Invisible only when used; it is recorded, so it stays
    `recorded_condition`. No other innate condition reaches Initiative.
  * **Nothing is persisted.** The creature document, sheet effects, the
    attack and defense routes and the scene are unchanged; the delivered Turn
    shows `conditions == []`.
  * **Disclosure, tested.**
    * The Advantage source, the expression and the two faces go only to
      `rpg_roll_audit`, which no API route reads (checked by grep of
      `src/afterworlds/api`).
    * For a shown start, the Writer's summary gives totals only. It names
      neither the condition, its rule nor `2d20`, both at the adapter (an
      exact summary pin) and over HTTP (the pending interaction, the Turn
      body and the Writer's "Combat begins" lines; this unmapped story has no
      scene).
    * An unseen Stalker's roll is recorded unseen and rolled apart from a seen
      one.
  * **Read-time, not persisted: a trade-off for the Owner.** Recording
    Invisible on the Stalker at entry would make `conditions.effective`
    carry it everywhere:
    * attacks against it would gain Disadvantage and its own attacks
      Advantage, closing the `unapplied_defense` hold;
    * the condition would appear on the sheet and scene surfaces, a new
      disclosure decision;
    * it would need lifecycle rules for removal and suppression.

    Those routes are peer-owned (attacks/defense, sheet), so the condition is
    read for the Initiative roll only. Encounters already under way keep their
    recorded order; nothing is re-rolled.
    *Since narrowed:* the attack routes now read the same grant at read time
    (`../m1-play/` item 2d), so only persistence for sheet and scene surfaces
    and its lifecycle would remain, and no current reader needs them.
  * **Supersedes a recorded reading.** `issue-15d-srd-playability.md`:396
    records "Invisible Stalker +7 (22) rolls +7 with one d20". The source
    settles the rule. *Restated* in that doc's "M1 current status
    (playability evidence …)".
  * **Residual (as found; since fixed).** Attacks by and against the Stalker
    read recorded conditions only. *Now* `attacks._conditions` reads the
    standing grant through `_with_standing`, and both directions refuse by
    name before any die (`../m1-play/` item 2d). The creature-XP family still
    holds it as `unapplied_defense`, whose stated reason is now stale.
* **Gray Ooze −2 (13).** No trait grants Advantage. A creature rolls with the
  modifier ("Use the modifier when you roll"), so the score never enters play
  and `d20 − 2` is right. This is a source oddity only; no note was found in
  `source_pin.json` or the 5c decisions.
* *Superseded 26 Dec 2026, for this item and the next.* Delivered Turns now reach
  all six on the published C27 store, with a legal creator and the creature
  already in play (see Links). Nothing casts the spell or activates the item.
  Two limits remain:
  * a creator concentrating on the creating spell cannot start a fight: the
    active effect is refused before any die (`checks._refuse_contributors`),
    which is an over-hold, not a rule;
  * a ridden Giant Fly is refused, because it is not typed.

  As first written:
* **Unprinted (4): seam only.** No cast route exists for their creating spells
  (Find Steed M3; Giant Insect, Animate Objects and Summon Dragon M4).
  * Refusal and creator-count placement are proved at the adapter with a
    hand-recorded `SummonOrigin`. Only the Giant Insect refusal is delivered.
  * No legal encounter can reach them in play today. Sequencing them against
    the M1 exit wording needs an Owner decision (item 6 of the M1 list). No
    disposition is recorded.
* **Created only by an unexecuted item: Giant Fly, Avatar of Death.** The
  adapter evidence covers a narrated Giant Fly, and an Avatar with recorded Hit
  Points. With the item's origin recorded, placement refuses, so their printed
  routes do not reach play.
* **Adapter-level membership, not delivery.** Delivered Turns witness only the
  shapes listed above (AC6's "representative members … membership and
  parameter checks for the other members").
* **Reviewed, not executed:**
  * Burst of Ingenuity (Sphinx of Wonder): an optional Reaction that can add 2
    to an ability check, Initiative included. A roll without it is legal, but
    the GameMaster is never offered it.
  * Aversion to Fire (Flesh Golem): safe only because all Fire damage to it
    refuses first. Fire damage taken outside the engine has no route to be
    recorded.
  * Vanish (Will-o'-Wisp): correct only when the Invisible condition is
    recorded.
  * Split and Animate Trees: their created creatures' placement remains an
    exclusion.
  * Giggling Magic: its effect on a *target's* Initiative is a character-side
    contributor, outside this scan.
* **Digest coverage.** A record row's digest covers the record and its
  component keys, not the Initiative fact's value. A changed printed modifier
  would therefore not invalidate the linked proof. The per-profile
  source-vs-binding node is the guard: it fails on any drift.

## Pins (flag for integration)

* **The new test:**
  * class counts 323 / 8 / 1 / 4;
  * 332 printed lines and 336 profiles;
  * the oracle name ends `-c26.json`, and the projection equals
    `CERTIFIED_RELEASE[2]`;
  * the `REVIEWED` holder sets;
  * the score anomalies {Stalker, Gray Ooze};
  * the spell line numbers above (tied to the source pin).
* **`refresh.py`:**
  * `COUNTS` (324 / 8 / 4 readings) and `PROFILES`;
  * the note tag reads `ADAPTER_VERSION`, so a successor recording relabels
    it on the next run; its proofs still need rebinding, as the styles
    refresh does;
  * the `DELIVERED` and `EXTRAS` node IDs.
* **The Stalker fix:**
  * It changes runtime Initiative for one template. The peer bump to
    `15b-d20-27` already names it.
  * `review-15d-m1/m1-evidence/evidence.py` (`STALKER_TRAITS`) links the
    original `test_standing_invisible.py` names, so none was renamed. It may
    add the three later ones: the Writer-view test, the unaware join and the
    governing-set test. The C26 certificate fingerprints govern
    components, not this code path, so no manifest pin moves (`-19` stays).
  * The inventory row `monsters.parts_of_a_stat_block/initiative` links the
    four `test_a_creature_rolls…` nodes (same IDs, now expecting
    `2d20kh1` for the Stalker). Its note says the printed profiles "roll d20
    plus the printed modifier" and should mention the Stalker's Advantage.
  * `issue-15d-srd-playability.md`:396, as above (restated there).
* Neither the inventory, `test_srd_inventory.py` nor the certification pins were
  edited. The refresh composes with other batches' refreshes because it reads
  the working file; run it after them.
* Graphify was not refreshed or queried for this work, on instruction (no
  graph rebuild in the shared tree).
