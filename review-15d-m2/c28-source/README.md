# CRD Issue 15d (#231) M2 — C28 source extraction

**Status: review material only.** Nothing here is accepted, recorded or published. It proposes no schema, changes no runtime, and touches no user store. Its purpose is to give the C28 shape review and the native successor builder exact source clauses, parameters, exceptions and provenance leads. They should not have to re-read the SRD.

The Owner accepted M1 on 29 Dec 2026 (#231 issuecomment-8210087565). `review-15d-m2/preparation/README.md` and its authority packet still describe M1 as not accepted. They were not edited here.

## Binding

- C27 oracle `srd-5-2-1-corpus-8781d4e0-a3b-c27.json`, SHA-256 `919da727…8f392b`, schema `5d-representation-schema-39`, code base `98469ace`.
- Six SRD Markdown files, plus four files from the authority packet (`proposed-facts.json`, `m2-coverage.json`, `runtime-status.json`, `contract-notes.md`). Their pins are stored in `c28-source.json` and re-checked on every run.
- The row shape reuses the C27 candidate (`review-15d-m1/native-c27/candidate/`): `{record_key, component_key, fact, source:{file,line,quote,clause}, more_sources, table_sources}`. Clauses are markup-free, sit on one line, and occur exactly once in their section. Lines are found by heading and wording, never by line number.

## Files and commands

| File | Role |
|---|---|
| `derive_c28_source.py` | Holds the reviewed rows and writes `c28-source.json`. Rows carry parameters (value plus the exact fixing words), exceptions, chooser, reuse, shape, `m2_need`, the C27 state and a span lead. |
| `c28-source.json` | Generated output (99 rows, 172 clauses). |
| `dispositions.json` | Disposition for each in-scope component that has no row (325 entries). Scratch authoring aid: `.claude-pr/m2-source/author_dispositions.py`. |
| `check_c28_source.py` | Independent check. It writes `check.json`. |

```
python -I review-15d-m2/c28-source/derive_c28_source.py
python -I review-15d-m2/c28-source/check_c28_source.py
```

The check verifies the following:
- pins and exact regeneration;
- each quote and line is current, and each clause is plain, appears once and sits on one line;
- parameter evidence is quoted and fixes the stated value;
- exception evidence is in its section;
- each span lead is bound to its own component with the stated length;
- spans already claimed by C27 facts are acknowledged in `reuse`;
- no C27 fact elsewhere points at a row's component without being cited (its walker self-tests on Persistent Rage → Rage);
- no duplicate component and no structured target;
- the Sneak Attack and Martial Arts columns and the typed counts (Second Wind 2, Channel Divinity 2, Action Surge 1);
- exactly one disposition for each of the **460 components / 191 records** in M2 scope;
- every P1, P2, P3-02 and P3-03 target is covered;
- the `typed_mixed` admission: no bound span longer than 40 characters may be left unclaimed.

It also runs **21 seeded mutations**. Each one counts as refused only when the specific check it targets fails.

Last run: `pass`. Black and Ruff are clean (E501 is waived per file, since those long lines are verbatim SRD text).

## Coverage

Rows cover:
- **P1:** Extra Attack ×5; Sneak Attack plus its column; Martial Arts ×4 plus its column; Grapple/Shove; Second Wind / Tactical Mind / Tactical Shift; Action Surge; Short/Long Rest; Temporary HP duration.
- **P2:** Cunning Action; Focus, Flurry, Patient Defense, Step of the Wind; Help, Dodge, Hide; Reckless Attack, Frenzy, Steady Aim, Stunning Strike; Cunning Strike ×4; Open Hand ×4; Uncanny Dodge; Deflect Attacks; Improved Critical; Hunter's Prey; Colossus Slayer; Horde Breaker; Divine Sense; Sacred Weapon; Fast Hands; Jumper; Savage Attacker; Alert; Adrenaline Rush; Brave; Giant Ancestry; Breath Weapon; Uncanny Metabolism; Potion of Healing; Healer's Kit.
- **Nonspell P3:** Lay on Hands, following R-LOH (each amount 1..R is an option, plus a separate 5-point Poisoned cure, with no amount parameter). The Channel Divinity DC sentence (R-CD-1). Grants only for Draconic Flight and Large Form.

Dispositions: extracted 99, structured 20, judgment 16, typed_mixed 114, executes_today 14, m3_casting 43, m4_or_later 32, runtime_only 33, reference_only 26, loadout_only 14, no_mechanical_clause 11, typed_elsewhere 4, **open_not_proposed 34**.

Span leads: paragraph 150, sentence run 12, sole bound span 1, none 0.

## Findings

1. **Proposal targets that name records, not components.** `glossary.grappling` expands to 4 components, one of them (grappled_condition) already structured. The same applies to `classes.fighter.tactical_shift`, `classes.rogue.cunning_strike`, `classes.monk.uncanny_metabolism` and `open_hand_technique`. Before C28, the proposals should name components.
2. **Wrong component in P1-07.** P1-07 names `glossary.temporary_hit_points`, but C27 binds the Long Rest end of Temporary HP to `play.damage_and_healing/duration`. The row uses the bound component.
3. **Already typed in C27, so cited in `reuse` and not restated:**
   - the Second Wind, Focus and Channel Divinity counts (progression);
   - Long Rest healing and Exhaustion −1 (EX-16);
   - Grappled condition effects;
   - Help options, Dodge advantage, Hide DC and cover;
   - the healing cap (`receiving_healing`);
   - the Channel Divinity DC via `spell_save_dc_formula`;
   - Sneak Attack dice doubling on a critical.
4. **Siblings that M2 scope needs but no proposal covers (added as SIB rows):**
   - species Size ×9, needed for the Grapple/Shove size limit;
   - Prone "attacks against", needed by Shove, Topple, Trip and Hill's Tumble;
   - Darkvision ×6 and Stonecunning, needed because senses-light is M2;
   - Fey Ancestry, Gnomish Cunning, Naturally Stealthy, Halfling Nimbleness;
   - Grappler ×3 and Powerful Build;
   - Temporary HP no-stacking and not-healing; the dead can't regain HP;
   - Remarkable Athlete movement, the Hunter's Prey choice and swap, the Fast Hands Bonus Action, and the Channel Divinity uses.
5. **open_not_proposed (34), in scope with no proposal.** Each needs a P-row or a deferral:
   - Weapon Mastery Long Rest swap ×5 (its span is unclaimed in C27);
   - the Paladin/Ranger prepared-spell and spell-list sheet half (the inventory lane split);
   - background equipment ×4;
   - starting at higher levels;
   - Thieves' Cant and Deft Explorer languages;
   - ASI/Skilled "repeatable";
   - Draconic Ancestry damage type;
   - invisible/concealed and discerning sight;
   - improvised weapons ×3;
   - gear.m2-use ×8 (ball bearings, bell, book, caltrops, crowbar, holy water, rope, torch);
   - search/study skills.

## Unresolved shape cases (for the shape review; not decided here)

- **Column types.** The Martial Arts die column (die size versus an integer `quantity`) and the Sneak Attack dice column.
- **Extra Attack.** Scope, and how "instead of once" composes with Fighter's later siblings at levels 11 and 20.
- **Class-level addends.** Second Wind, the Lay on Hands pool (5 × level), Deflect Attacks and Uncanny Metabolism. `fall_damage_reduction.reduced_by` is the only C27 precedent.
- **Uses counted by Proficiency Bonus.** Adrenaline Rush, Breath Weapon, Giant Ancestry. `uses_until_rest` holds only integers.
- **Character Reactions.** Uncanny Dodge and Deflect Attacks; Parry exists only for creatures.
- **Save DC with a non-spell ability.** Grapple/Shove, Focus, Cunning Strike, Breath Weapon (compare `spell_save_dc_formula`).
- **Granted actions taken as a Bonus Action.** Cunning Action, Step of the Wind, Fast Hands.
- **Sight and line-of-sight predicates.** Hide, invisible, Darkvision (#211).
- **Lay on Hands amount.** It stays an option list per R-LOH. "Parameterized adjustments" remains a Known Unknown for M3.

## Limitations

- **Span leads come from length matching against recorded C27 spans; the text was not compared.** They must be confirmed by the native builder's `--dry` span search against the private store, which this work did not run. The weakest lead is `breaking_your_oath` (sole bound span of 551 characters over the blockquote sidebar).
- **`typed_mixed` is admitted on provenance coverage only.** No semantic review was done of whether the existing facts fully express the clause.
- `runtime_only` and `executes_today` entries were not re-traced into runtime code beyond `runtime-status.json`.
- The runtime source of a character's size (needed for the Grapple/Shove limit) was not traced.
