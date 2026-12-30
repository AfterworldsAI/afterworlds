# #231 M2 C28: accepted-input recovery (review material, not authority)

This folder recovers the accepted proposals that the native C28 build needs and that are absent from this checkout. It records nothing, changes no schema and authorizes nothing.

Run both scripts from the repository root:

```
python -I review-15d-m2/recovery-c28/regen_rebind.py
python -I review-15d-m2/recovery-c28/regen_native.py
```

Both read tracked files only and open no store. They write to the git-ignored `out/`, write-once. Every check is a hard refusal.

## Recovered

| Batch | C27 anchor identity | Schema | Route | `out/` rendering SHA-256 |
| --- | --- | --- | --- | --- |
| conditions-pilot | `cb758b9991e8a7ad859091d8d418f2204dd3a8f0eb9bc7c15fb28cf09c2b37fb` | 15 | rebind | `c1929b0a3a341ca84f1d5f4c5f7de3b9bcb0afb38e52edf92c4c464d5dc865d7` |
| core-play-dependencies | `bff0773c8f2bd790265a229eafc31f03f2b920cbef7e792291f3c9750b57b037` | 16 | rebind | `6fcf0bce229b81a18451bd3093b6c972c118aaa8b50d65056b3b2e22b1cfc4be` |
| core-play-completion | `a9330308d5905b1ab6c296d34b149c2bf95332b91e5a7c75e94c6c50a33becb6` | 19 | 15c native | `dc94ebd7f782a1a5532f2cc3868e1ea226467de186ea49f69714f6b7e453f6f8` |
| equipment | `b8c65454cae97f82cdb96c857aad84c70ba8c78e96fa24f1e95e89360e144a76` | 20 | 15c native + C7 | `5eb398b632b8dc226c22136df14e0b140408f27c5754ffbb115b7ccfba52c2ab` |

Identity and schema are checked against the C27 anchor (`919da727…392b`). The two native renderings also equal digests recorded independently in tracked files: `issue-15c-native/reports/proposals.json` and `issue-15c-c7-native/reports/c7-preview.json`. The two rebind renderings are pinned from this recovery's own first run, as in C23. Each output reloads with `load_proposal(expected_identity=anchor)` and re-renders byte-identical.

### `regen_rebind.py`: the C23 method

This follows `review-15d-m1/recording-c23/recovery/regen_rebind.py`. The input is the batch's single `accept_proposal` step in the tracked release-order `live-chain.json`:
- conditions-pilot: `issue-5d-conditions-pilot-REGEN-3fe24ff6-PROPOSAL.json`, `b6447a93…`;
- core-play-dependencies: `issue-5d-core-play-dependencies-playing-the-game-atoms-PROPOSAL.json`, `9aa7d009…`. Its REGEN-3fe24ff6 file is not the chain's input; it rebinds to `c3a4cb66…`.

The input is then rebound with `RECORD.py`'s function and `rebind-map.json` (`2e5ce31a…857c`). That map holds both bindings, copied from the C23 map, and 54 chunk-id pairs. The pairs agree with the C23 map where the two overlap.

### `regen_native.py`: the 15c method

These two anchors are native 15c products. The release-order rebind gives `96afa186…` for core-play-completion and `390f6367…` for equipment; neither is its anchor. The script:
1. Runs the tracked, pinned `issue-15c-native/scripts/build_proposals.py` (`build`) unchanged, at `schema_lift`'s schema-19 pair. All eleven of its batches must equal the tracked `reports/proposals.json` identity and rendering. This gives core-play-completion and the 15c equipment proposal `b01f54b9…`.
2. Adds the tracked raw C7 equipment facts (5 of 9) at the schema-20 pair. It uses `build_one` from `issue-15c-c7-native/build_c7_preview.py`, ported because importing that module locates a private store.

The builders' only store reads are replaced by `native-map.json` (`bcdbdcab…5142`, 1.26 MB). It holds identifiers only:
- the 8,809 old→new chunk pairs that the 15c replay swaps (each replay is also checked against the G1 anchors);
- 2,385 `claim_spans` decisions, keyed by a hint digest and a candidate-span digest;
- the C7 facts' chosen spans.

A missing entry refuses.

**Derivation.** Both maps were derived once, offline, from the C23 rel-old/rel-new release copies, opened read-only and hash-checked before and after. Leaf text came from a read-only copy of the rel-new database, which has the same release binding as G1.

## Scope basis

Each component's batch is the C27 accepted batch of its bound spans.
- The current candidate (`../native-c28/candidate/c28.json`) touches 6 batches. Of those, conditions-pilot and equipment had no render.
- The source lane and the supplement's `new_fact` rows add 5 more batches:
  - character-origins-feats and monsters, each with an anchored native preview;
  - rules-glossary-completion, reproducible by the C23 recovery;
  - core-play-dependencies and core-play-completion, recovered here.
- Rows marked `existing`, `runtime_only` or `out`, and the supplement's `auto` list, are already dispositioned. They need no new fact.
- The supplement's 220 `unreviewed` entries are not in C28 yet. None of the batches only they reach has an anchored render in this checkout: damage-and-hit-points, movement-closure, reference-closure, spellcasting, framing-coverage, character-creation-catalogue, character-creation-foundations and combat-turn-1. Spellcasting's C27 anchor (`1033979c…`) is the 15c build's output, so `regen_native.py`'s route would give it. The others are untested. None was recovered.
