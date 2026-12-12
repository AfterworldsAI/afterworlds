# CRD Issue 15d (#231): C19 native SIMULATED preview (review packet)

**Status: built, simulation only, awaiting Codex review and recording authorization.**
- The full native build passed on recorded C18, and so did the independent delta check.
- Nothing here is accepted, recorded, published or switched on.
- The acceptance evidence is labelled `SIMULATION ONLY - … not an Owner acceptance or authorization`.

## Preview identity

| | Value |
| --- | --- |
| Preview file | `preview/srd-5-2-1-corpus-8781d4e0-a3b-c19-PREVIEW.json`, 45,994,699 bytes |
| Preview SHA-256 | `d8415e0e4d78a98b307ae07fb0462eee8a19c0de437380f95371d84d44bf57a1` |
| Oracle identity | `245a05a432918905a19c3e7a9a646c0591ba8679cefba83390d2f3e9425a0007` |
| Projection | `4b8a3123-4f46-55f8-9692-fa6e31a940ae` |
| Payload hash | `b3e751bf0d5384b42b114b880b7bdea0680344a7917b07306eb26871e938a173` |
| Schema | `5d-representation-schema-31`, `a7a29f4e1f8e55453fd4cf2cc365adcfb5d027ffe39f6a392754f5443e33234c` |
| Lifts | recorded C18's, plus `5d-lift-schema-30-to-31` |

## What it builds

The C13/C15/C16 multi-batch chain is used with C17's handling moves, on top of **recorded C18** (schema 30). The raw candidate is `../candidate-c19/c19.json`: SHA-256 `14e61d2e5217bc901dbcb812624e352f84dd6a35c2f50b510adf987c9170dc7d`, at commit `7327ff7`, passing `V01`-`V58`.

- **Added:** 17 facts on 14 components in 3 batches. See the candidate's README for the table:
  - `checks-actions-rests`: 9 facts on 7 components;
  - `character-origins-feats`: 2 facts on 2 components;
  - `classes`: 6 facts on 4 components.
- **Handling:** 13 components move `prose_bound` → `mixed` and keep their irreducibility code. `glossary.short_rest/short_rest` was already `mixed` and gains its `rest_activity` beside its unchanged `rest_duration`.
- **Moves with them:** 22 `CONTEXTUAL` provenance claims (one per fact and span) and 15 expected rules (one per component and family).
- **Format:** schema 30 → 31 (commits `2738fdf9`, `38017ca8`, `cc201dc`, `f1dacc0`), recorded as the lift `5d-lift-schema-30-to-31`.
- **Control:** the same chain with nothing added gives recorded C18 lifted to 31.

## Bound inputs

| Input | Value |
| --- | --- |
| Base `oracles/srd-5-2-1-corpus-8781d4e0-a3b-c18.json` | SHA-256 `970426d2217a2cc05f3ff9e454700bdb426a9c11d2e39adeca1bee2b92d8a80f`, identity `f7dc123e8b817769aa0f28706464afdc4b58569cc3254eed2f4817e02d9d94c6`, projection `9fd11116-626e-53dc-bd57-3c55374e5cb1`, schema 30 `520db38e…5f78` |
| Accepted `checks-actions-rests` | `checks-actions-rests-PROPOSAL.json` (15c native packet), rendered `b9be25d90ee4fb998b298059eed9158808660a90775451e82548ace8a4ba7fe6`, identity `f459a65ded7f0f5eab59c6e57a357e8015efff973976aa17a89fb42c9422096d`, schema 19 |
| Accepted `character-origins-feats` | `character-origins-feats-C13-PROPOSAL.json`, rendered `2aa58b5ddc5d85c0640b08d823165ef2383bd8bb73ceb3685994f16228a578b1`, identity `236f1cb75e2a44f8075718586425cf60bc380903d0ffc5b8f8feabc5aba14150`, schema 25 |
| Accepted `classes` | `classes-C18-PROPOSAL.json`, rendered `2ee172fc66397faba90e82ae306bc67d13bd5bedc87e8bea3ecdb900128bc728`, identity `0c1b0b18591f865d11a782dca9c5946cd191eef8e3ad3b154ca8df65097fff8a`, schema 30 |
| Store / leaves | `9b427fff4d9ceebeff9ebe03f3d1d788cdb7ae1cb717786b48cb47c272e8c6f9` / `700b502bfd8091350677eb2ff8fe9263839829dc73638e0180ec2207c0f542f7` |
| SRD sources | `classes.md` `2012dfa3…e5bb`, `rules-glossary.md` `3fa8904b…5ead`, `character-origins.md` `76c92948…63af`, `playing-the-game.md` `7110c6ed…de76` (full digests in the candidate README and `reports/c19-preview.json` `pins`) |
| Native scripts (unchanged, pinned) | `common.py` `20761dc0…9b07`, `excise.py` `80a177b3…62a3` |

## How it was run

The commands ran from the checkout root with `venv/Scripts/python.exe` (Python 3.12). The run started on head `ce7dbccf`.

```
venv/Scripts/python.exe review-15d-m1/native-c19/build_c19_preview.py --inputs D:/AI/Claude/issue-15d-c11-native-work/inputs --rests "D:/AI/Claude/scratch/AW docs/issue2b-implementation/afterworlds/.claude/review-notes/issue-15c-native/preview/proposals/checks-actions-rests-PROPOSAL.json" --origins D:/AI/Claude/15d-c13-native/afterworlds/review-15d-m1/native-c13/preview/character-origins-feats-C13-PROPOSAL.json --classes D:/AI/Claude/15d-creature-xp-preview/afterworlds/review-15d-m1/native-c18/preview/classes-C18-PROPOSAL.json
venv/Scripts/python.exe review-15d-m1/native-c19/delta_check.py
```

**Selector files, as measured:**

| File | SHA-256 |
| --- | --- |
| `capability.py` | `855a1cac364169c18e70a3db11e32bae7fc7478ccf3d62618966111f198690da` |
| `oracle.py` | `278c38a1…95ff` |
| `MANIFEST.in` | `691654ba…a11f` |
| `pyproject.toml` | `6faabc3c…30ac` |

- They were unchanged over the run.
- `capability.py` was uncommitted when the run started. It was committed unchanged during the run, in `3fcfba93`. It holds:
  - the rest runtime's `_REST_PROCEDURE` binding of `play.d20_tests/only_one_heroic_inspiration` (:402);
  - the REST fingerprint `a7035eb7…f06d` (:947), which the rest runtime measured on C18.
- The other uncommitted runtime files under `src/` and `tests/` at start are listed in the report's `checkout` field. They are not selector files.

## Receipts

The builder printed `ALL PROOFS PASSED 1763 s`. The delta check printed `all checks passed`. It reproduced an existing `reports/c19-delta.json` byte for byte; another session had already run it on this preview.

| Artifact | SHA-256 |
| --- | --- |
| `build_c19_preview.py` (= report `builder_sha256`) | `8af7f623998645b31ce8fe87b23377262f0bbf87e648255608a2d953a9f94236` |
| `delta_check.py` | `d75a36b20b542b61c743732f790814f082aa5b6bc5b2592d04f660675925b00c` |
| `reports/c19-preview.json` | `9c9c3c48007c3d4af31a722e32101a1d986dcc3ea85bf73c3fbe62a2e92abd08` |
| `reports/c19-delta.json` | `42690a9889a22c958050459f5e744bd87ef8d67a6994a3ffbe69f0a24ca93af2` |
| `preview/checks-actions-rests-C19-PROPOSAL.json` (identity `850774468a6b36efd48186656e2f685c1024ccd622660ae14f5181b8471549e5`) | `0d505a283611c9dd79ac8494730bf51aab6f050785c307ee93418f29f13a35f6` |
| `preview/character-origins-feats-C19-PROPOSAL.json` (identity `6f4d4c4e58d709d673fd2cf4eb0fad990ffabfb51dbbfe82658d4cd52465f34c`) | `ef110cc40fdb86733323591bba87200cb6baf1df4c7f572bf446f418f331ba70` |
| `preview/classes-C19-PROPOSAL.json` (identity `de3ef5ac0959fc10172b3c284da1bea215c7f6748adbaf7b18bfc9ef17c93e49`) | `88b54e94a58c3bb82b12d70531ac78c3e18a6d6f961186d99830515054dd4af8` |

## Numbered checks

Every row is asserted by the builder (B) or the delta check (D), and named by its report key.

**N01-N02: inputs**

| # | Check | Result |
| --- | --- | --- |
| N01 | Every pin holds before and after the run: base, C17/C18/C19 candidates, four SRD files, native scripts (`pins_after`) | B: pass |
| N02 | Each accepted proposal matches its rendered SHA-256, identity and declared schema, and the base's schema anchor | B: pass |

**N03-N07: building the proposals**

| # | Check | Result |
| --- | --- | --- |
| N03 | Every candidate fact decodes, re-encodes byte-identically, has no invariant violation, and quotes its source line | B: 17 of 17 |
| N04 | Sweep: every non-blank line of Rage (13), both rests (25) and Unarmored Defense is typed, left prose or listed outside. Trance, Resourceful and Only One are typed exactly as listed (`sweep`) | B: pass |
| N05 | Each fact's spans are found by text search in its own component's bindings and equal the pinned `SPANS`. Rage Damage also uses the class table's span | B: pass |
| N06 | Nothing else of any accepted proposal moved | B: pass |
| N07 | Per batch, facts/claims/rules added: `checks-actions-rests` 9/13/9, `character-origins-feats` 2/2/2, `classes` 6/7/4. Handling moves total 13 | B: pass |

**N08-N13: what the preview changes**

| # | Check | Result |
| --- | --- | --- |
| N08 | Preview serialization round-trips byte for byte | B: pass |
| N09 | Replay control: nothing added gives recorded C18 lifted to 31. Identity `efe2e8fa…7997` both ways, representation equal to recorded C18, lifts `29-to-30`, `30-to-31` | B: pass |
| N10 | Only the 14 candidate components change, each only by its facts and handling. Components 3,956 → 3,956; facts 9,638 → 9,655 (+17) | B and D: pass |
| N11 | Every other fact in the release is unchanged. All 10 C17/C18 facts are byte-identical. `damage_response` 363 → 366. 22 named siblings are byte-identical, including Human size/speed/skillful/versatile/creature type, `d20_tests/base_ac`, `only_one_base_ac`, `heroic_inspiration`, `gaining_heroic_inspiration`, `rerolls`, Rage's `rage`/`duration`/`strength_advantage`, `classes.barbarian/progression` and `glossary.enemy/enemy` | B and D: pass |
| N12 | Provenance 52,388 → 52,410: 22 added, 0 removed, one contextual claim per fact and span, each on its own component's span (Rage Damage: plus the class table) | B and D: pass |
| N13 | Review units: 6 change, only by 15 added rules, one per component, family and spans | B and D: pass |

**N14-N16: acceptance rows and schema history**

| # | Check | Result |
| --- | --- | --- |
| N14 | Obligations: exactly the 7 touched records change, each gaining only its candidate families | B and D: pass |
| N15 | Acceptance: the 21 other batches' rows are identical in order. The 3 touched batches differ only in evidence fields. Their anchors are schema 31. SIMULATED evidence appears only on them | B and D: pass |
| N16 | Older schemas: `verify_lift` 30 → 31 over all six collections. C18 is legal under 30 and 31, and its lifted representation is unchanged. Every anchored schema (15, 16, 19, 20, 25, 27, 28, 30) has a lift path ending `30-to-31` | B: pass |

**N17-N21: native validation and the store**

| # | Check | Result |
| --- | --- | --- |
| N17 | `validate_candidate` on the preview: 0 findings | B: pass |
| N18 | 32 malformed variants are each refused with a named finding: Rage benefits and rests misplaced, reordered or dropped; Trance, Resourceful, the limit and Unarmored Defense off their kind; a limit of 0; a second Unarmored Defense; a repeated modifier; each new fact dropped | B: 32 of 32 |
| N19 | Declared at schema 30, the preview has 28 violations; at 31, none. All 14 new-family facts are refused under 30 and admitted under 31. The 9 Rage-record C17/C18 facts and 3 reused `damage_response` are admitted under both | B: pass |
| N20 | Feature cases read back from the preview. These include: Resourceful `long_rest`; limit `[1, player_character_in_group_who_lacks_it]`; Unarmored Defense `[10, [dexterity, constitution], shield]`; each playability family on exactly its one component; Rage Damage `[2,2,2,3,3,4,4]` at levels 1/3/8/9/15/16/20; rests and Trance as printed | B: pass |
| N21 | Persist, reconstruct and gate in a private store. Preview and C18-lifted reconstruct cleanly. Each passes its own gate; each is refused against the other's oracle | B: pass |

**N22-N25: selection and outcome**

| # | Check | Result |
| --- | --- | --- |
| N22 | Selection: recorded C18 is still selected byte for byte, at schema 30 under the schema-31 build, not superseded, and the only unsuperseded claimant. It equals the certified release `9fd11116…`, and every executable operation certifies on it except `contest` (`missing_authority`, by design since C11: it needs the Owner-adopted S1 component). The preview is in no committed oracle file | B: pass |
| N23 | The preview is not certified: `incompatible_certification` for every executable operation. That is expected for an unrecorded simulation; recertification belongs to recording | B: pass |
| N24 | Delivered readers see every other fact on the touched records unchanged (102 → 119 = +17) | B: pass |
| N25 | Committed oracle files and selector files were unchanged by the run | B: pass |

### Reported, not asserted: governing sets

This was measured against the selector bytes above. A recording must recompute it on its own head.

| Operation | What moves |
| --- | --- |
| `rest` | Governing set and fingerprint both move. Changed: `glossary.long_rest/{interruptions, long_rest, resuming, starting}`, `glossary.short_rest/{interruptions, short_rest, starting}`, `play.d20_tests/only_one_heroic_inspiration` |
| `knockout_recovery`, `stable_recovery` | Governing sets and fingerprints move |
| `weapon_attack`, `creature_attack` and every other operation | Unchanged. The Unarmored Defense component is in no governing set at these selector bytes; whether combat binds it is the combat runtime's to pin before recording |

## Not done (held)

- Codex verification of this preview.
- Owner recording authorization.
- Acceptance, recording, selector change, recertification and publication.
- The recorded C19 oracle that schema 31 needs before any release publishes. Until then, `test_accepted_release_publication` fails with SCHEMA_MISMATCH: the selected C18 declares schema 30, and the build implements 31.
- Unarmed Strike damage (deferred, see the candidate README).
- Push and merge.
