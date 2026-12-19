# Opinion fusion in same-as

Plan: "Make it so!" (Q, 2026-12-19, ordering the plan below)
- [x] Tests first: `uv run --frozen pytest tests/test_fusion.py -q`. Done when it fails only because `same_as` has no fusion names yet. | Evidence: collection error "cannot import name 'Band' from 'same_as'", nothing else.
- [x] Implement `src/same_as/fusion.py` and its exports: `uv run --frozen pytest tests/test_fusion.py -q`. Done when every test passes. | Evidence: 25 passed, including E 0.854, 0.931 and 0.85 and d 0.23.
- [x] Add a README Fusion example and make the README test run every block: `uv run --frozen pytest tests/test_readme.py -q`. Done when both README examples run. | Evidence: 3 passed (two blocks plus the count check).
- [x] Set version 0.2.0 and check the whole package: `uv run --frozen pyright`. Done when pyright reports 0 errors, the two test files pass and `git status` shows only intended files. | Evidence: pyright reports 0 errors; 28 passed in test_fusion.py and test_readme.py. `uv lock` wrote the user exclude-newer blocks, which were removed, so the lock diff is the version line only. `UV_NO_CONFIG=1 uv sync --locked` accepts it. `git status` shows pyproject.toml, uv.lock and tests/test_fusion.py.
- [ ] Push and open the PR (needs Q's order): `gh pr checks <n> --repo propstore/same-as --watch`. Done when CI is green.
- [ ] econtop follow-up (needs the pushed commit): set `evidence_source` in `identity.link` and repin same-as, `uv run --frozen pytest tests/test_identity.py -q`. Done when it passes on its own econtop branch.

## Goal

same-as gives one pair of records a fused, trust-weighted opinion that they name one thing, and a band for it, from every assertion and withdrawal about the pair. This ports Mongoose `$same_as` #11933 (`opinion`, `band`, `rule_opinion`) and `$claims:belief` #14891, read in `mongoose.db.2026-12-17T0118`.

Q decided on 2026-12-19 that this belongs in same-as. econtop's entity system for news context needs it (econtop `agent-notes/entity-system-for-news.md`, branch `entity-system-for-news`). No code until Q says "make it so". Push and PR need Q's order.

## State

- Steps 1 to 4 are done and committed on `opinion-fusion`. Step 5 waits on Q's order to push; step 6 needs the pushed commit.
- Base: origin/master `dcdbc4b`, which is the commit econtop pins (`same-as @ ...dcdbc4bb...`). Local `master` is behind it.
- Consumers: only econtop (`identity.py`, `who.py`, `abroad.py`, `ownership.py`, `ownership_facts.py`). propstore no longer imports same_as.

## What Mongoose does (read at the verbs named)

- A claim from one source, by one rule, is evidence. The rule's `weight` counts for. Each `compared` field that differs adds the rule's `against` count (#11933 `claim`).
- Rules in `.rules` (weight, against):
  - stated-key 10, 2
  - shared-id 8, 2
  - author-title 3, 2
  - formula-name 3, 2
  - name-place 4, 2
  - performer-date-venue 6, 2
  - not-same 2, 0
- Per source, its claims are counted once each by producer token (the assertion id). Then `Opinion.from_evidence(r, s, 0.5)` is discounted by the holder's trust in that source. Trust is `from_evidence` of the `.trust` row {for, against}, e.g. openlibrary {17, 1}, wikidata {22.5, 0.5}, bard {63.33, 1.33}, search {10.67, 0.67}. The holder's own claims pass undiscounted. A source with no trust row is refused, never given made-up trust (`_source`).
- Fusion (#14891 `belief`, opts fusion consensus):
  - Sources in one `.groups` entry copy each other ({openlibrary, wikidata, bookwyrm}), so they are fused together with `fuse`.
  - Then the groups and the remaining sources are combined with `consensus`.
  - No source gives a vacuous opinion.
- Bands (`band`), on E = b + a*u:
  - unknown when u = 1;
  - different when E < 0.3;
  - disputed when d >= 0.2 or E < 0.7;
  - same when E >= 0.9;
  - probably otherwise.
- Reference numbers (`test_opinions`):
  - One openlibrary stated-key claim: E 0.854, probably. Checked by hand: trust b 0.85, d 0.05, u 0.10; claim b 0.833, u 0.167; discounted b 0.708, u 0.292, E 0.854.
  - Adding bard: E 0.931, same; a repeated bard claim counts once.
  - Wikidata stated-key with bookwyrm shared-id in one copy group: E 0.85, probably.
  - Search author-title with title and author agreeing: probably. With the year differing too: d 0.23, disputed.
- Mongoose ids match same-as's (`ids` docstring), so nothing here may change `pair_id` or `assertion_id`.

## Design

New module `src/same_as/fusion.py`, exported from `same_as`:

- `RuleWeight(weight: float, against: float)`: the evidence one assertion by a rule gives for, and against per differing field.
- `Policy`, frozen and supplied by the holder:
  - `rules: Mapping[str, RuleWeight]`;
  - `trust: Mapping[str, tuple[float, float]]`, the evidence {for, against} that a source is reliable;
  - `groups: tuple[frozenset[str], ...] = ()`, sources that copy each other;
  - `own: str | None = None`, the holder's own source name, never discounted;
  - `base_rate: float = 0.5`.
- `Band(StrEnum)`: same, probably, disputed, different, unknown. `band(op: Opinion) -> Band` uses the thresholds above.
- `claim_opinion(assertion: SameAs, policy) -> Opinion`: one assertion's opinion, discounted by its source's trust (Mongoose `rule_opinion`).
- `pair_opinion(assertions, withdrawals, policy, *, at: str | None = None) -> Opinion`, for one pair:
  - The pair is the first assertion's. Mixed pairs raise ValueError.
  - A withdrawal naming the pair gives `Opinion.dogmatic_false(base_rate)`, so the band is different. That is what the package says a withdrawal is: "a judgement that two records do not name one thing".
  - The source is `evidence_source`. None, or a name in neither `trust` nor `own`, raises ValueError.
  - An unknown rule raises ValueError.
  - Each source's assertions are counted once per `sameas_id`.
  - `at` (ISO 8601) counts only assertions with `asserted_at <= at` and withdrawals with `withdrawn_at <= at`. An assertion with no `asserted_at` raises ValueError when `at` is given. econtop's replay needs this: only what was known then.
  - Fusion is `Opinion.fuse` inside each group, then `Opinion.consensus` across buckets. With no evidence the result is `Opinion.vacuous(base_rate)`.

## Decisions and why

- Graded opinions come from assertions plus a policy. Nothing new is stored: `SameAs` already holds rule, compared, evidence_source and asserted_at.
- A withdrawal stays absolute. econtop's committed `judgements/withdrawn-links.jsonl` relies on it, and the package defines it so.
- Not ported:
  - `notsame`, a graded person report that two records differ. No Python producer exists; econtop's reviewed withdrawals are absolute.
  - `split_refused`, `_path` and `_reach`. They act on chains of links, and the package README says assertions are followed one step only.
  - `place_opinion` and `place_kind`. They are Mongoose's place-matching rule, not fusion.
  - Trust stored as claims (`_source`). The holder passes trust as data.
- `sameas_id` stays pair + rule, for parity with Mongoose ids. Two sources' assertions by the same rule share an id. Fusion keys them by (evidence_source, sameas_id), as Mongoose keys by source and producer token. A charter store keyed by `sameas_id` can hold one of them; no Python producer stores several sources' assertions today.

- One source can assert the same pair by the same rule twice, with different field verdicts: the same `sameas_id`, different content. Found by the order property test, which failed when the last one read won.
  - Now the later `asserted_at` stands. A rule run again on records retrieved later judges anew.
  - Two different ones that time cannot order raise ValueError.
  - Mongoose counts the for row once and keeps the first against row by producer token, so it may differ on such pairs.

## Steps

1. Write `tests/test_fusion.py` first:
   - each Mongoose reference number above, built as `SameAs` values with the same weights and trust;
   - withdrawal gives different;
   - `at` cutoffs for assertions and withdrawals;
   - unknown source, unknown rule and mixed pairs raise;
   - a repeated assertion counts once;
   - Hypothesis properties: the result does not depend on assertion order, and a withdrawal always gives different.
2. Implement `src/same_as/fusion.py`, then export it in `__init__.py` and `__all__`.
3. README: a Fusion section with one runnable example, covered by `tests/test_readme.py`.
4. Version 0.2.0 in `pyproject.toml`.
5. Run `uv run --frozen pytest tests/test_fusion.py tests/test_readme.py` and `uv run --frozen pyright`. Commit.
6. On Q's order: push, open the PR, watch CI.
7. econtop follow-up, in its own branch:
   - set `evidence_source="econtop"` in `identity.link`;
   - repin same-as;
   - give the entity system its Policy (sources Wikidata, GLEIF, Companies House, own "econtop").

## Surprises

- Local `master` in `C:/Users/Q/code/same-as` is behind origin/master. The working checkout is on `quire-619d35c`.

## Next step

On Q's order to push:
- push `opinion-fusion` and open the PR against propstore/same-as master;
- watch CI;
- then the econtop follow-up.
