# same-as

Graded, defeasible identity assertions between records, and their withdrawals.

An `owl:sameAs` edge says two identifiers denote the same thing. Taken as hard
truth it is notoriously over-asserted: naive `sameAs` closure conflates distinct
entities (Halpin et al. 2010; Beek et al. 2018; Raad et al. 2018; De Melo 2013).
This package treats every identity edge as a **claim with provenance**, never a
source truth. An assertion names the two records, how strong the claimed identity
is, the rule that made it and what the rule compared. It copies no value out of
either record and merges nothing: the records stay as stated.

```python
from provenance_record import Provenance, ProvenanceStatus, ProvenanceWitness
from same_as import Compared, FieldVerdict, SameAsRelation, in_force, same_as, withdraw

found = same_as(
    "officer:companies-house:abc",
    "officer:companies-house:xyz",
    relation=SameAsRelation.SAME_INDIVIDUAL,
    rule="R2",
    compared=(
        Compared("name", FieldVerdict.AGREE),
        Compared("birth month and year", FieldVerdict.AGREE),
        Compared("service address", FieldVerdict.MISSING),
    ),
    asserted_by="my-linker 1.0, rule R2",
    asserted_at="2026-12-03T17:00:00Z",
    provenance=Provenance(
        status=ProvenanceStatus.STATED,
        witnesses=(
            ProvenanceWitness(
                asserter="my-linker 1.0, rule R2",
                timestamp="2026-12-03T16:59:00Z",       # when this record was retrieved
                source_artifact_code="officer:companies-house:abc",
                method="R2",
            ),
        ),
    ),
)

# The same two records in either order, by the same rule, give the same assertion.
assert same_as("b", "a", rule="R2") == same_as("a", "b", rule="R2")
assert found.left_artifact_id == "officer:companies-house:abc"

no = withdraw(
    "officer:companies-house:xyz",
    "officer:companies-house:abc",
    withdrawn_by="a reviewer",
    withdrawn_at="2026-12-04T09:00:00Z",
    reason="different people with the same name and birth month",
)
assert in_force([found], [no]) == []
```

## Types

| Type | What it is |
| --- | --- |
| `SameAs` | One assertion: `left_artifact_id` and `right_artifact_id`, the `relation`, the `rule`, what was `compared`, `asserted_by` and `asserted_at`, the `provenance` of what was read, an optional `evidence_source`, `confidence` and Jøsang opinion. |
| `SameAsRelation` | How strong the identity claim is, strongest first: `sim:sameIndividual`, `sim:claimsIdentical`, `sim:almostSameAs`. |
| `Compared` / `FieldVerdict` | One field the rule compared and only whether the records `agree`, `differ`, or one is silent (`missing`), never the values. |
| `SameAsWithdrawal` | A judgement that two records do *not* name one thing. It withdraws every assertion between them under every rule. |

`SameAs` and `SameAsWithdrawal` are [quire](https://github.com/propstore/quire)
charter classes: the class is the document, and its git-stored form, SQL
projection and contract fall out of the field annotations. They are frozen
msgspec structs, so they also encode and decode with msgspec directly.

## Functions

- `same_as(a, b, ...)` builds an assertion with its ends in one fixed order and an
  id derived from the two ends and the rule (`assertion_id`). The same pair by the
  same rule always has the same id, so a rule run again finds the same assertion.
- `withdraw(a, b, ...)` builds a withdrawal with its ends in the same fixed order.
- `in_force(assertions, withdrawals)` gives the assertions no withdrawal names.
  Nothing is deleted, so an assertion a rule makes again stays withdrawn.
- `pair_id(a, b)` and `SameAs.pair_id` name the unordered pair, whatever the rule.
- `SameAs.other(end)` gives the far end of an assertion.
- `pair_opinion(assertions, withdrawals, policy, at=...)`, `claim_opinion(assertion, policy)`
  and `band(opinion)` weigh assertions into an identity opinion (see Fusion).
- `SameAs.opinion()` rebuilds the calibrated strength as a
  [doxa](https://github.com/propstore/doxa) `Opinion`, or `None` unless all four
  components are present. A partial opinion is no opinion.

Assertions are followed one step only: a chain of two judgements is weaker than
either, and this package does not close over chains.

## Fusion

`pair_opinion` weighs every assertion about one pair into one Jøsang opinion that
the two records name one thing, and `band` says what it amounts to: `same`,
`probably`, `disputed`, `different` or `unknown`. The holder's `Policy` gives each
rule its evidence (`weight` for, `against` for each compared field that differs),
its trust in each source an assertion's `evidence_source` names, the groups of
sources that copy each other, and its own source name.

```python
from same_as import Band, Policy, RuleWeight, band, pair_opinion, same_as, withdraw

policy = Policy(
    rules={"stated-key": RuleWeight(10, 2)},
    trust={"openlibrary": (17, 1), "bard": (63.33, 1.33)},
)
one = same_as("bard:DB44126", "isbn:9780441013593", rule="stated-key",
              evidence_source="openlibrary", asserted_at="2026-12-01T00:00:00+00:00")
two = same_as("bard:DB44126", "isbn:9780441013593", rule="stated-key",
              evidence_source="bard", asserted_at="2026-12-05T00:00:00+00:00")

assert band(pair_opinion([one], [], policy)) is Band.PROBABLY      # E 0.854
assert band(pair_opinion([one, two], [], policy)) is Band.SAME     # E 0.931
# Only what was asserted by then counts.
assert band(pair_opinion([one, two], [], policy, at="2026-12-02T00:00:00+00:00")) is Band.PROBABLY

no = withdraw("bard:DB44126", "isbn:9780441013593", withdrawn_by="a reviewer",
              withdrawn_at="2026-12-06T00:00:00+00:00", reason="the sequel")
assert band(pair_opinion([one, two], [no], policy)) is Band.DIFFERENT
```

- Each source's evidence becomes an opinion discounted by the holder's trust in
  that source; the holder's own assertions are not discounted, and a source with
  no trust set is refused, never given a made-up trust.
- Sources in one group are fused together first, so copied evidence counts once;
  independent sources and groups are then combined by consensus, so two agreeing
  sources are stronger than either.
- A withdrawal makes the pair dogmatically different. With `at`, only assertions
  and withdrawals made by then count.
- A source's assertions count once each by id; of two by the same rule that
  differ, the later `asserted_at` stands.

The arithmetic is that of Mongoose's `$same_as`, whose pair and assertion ids are
this package's.

## Development

```
uv sync
uv run --frozen pytest
uv run --frozen pyright
```

The tests include Hypothesis property tests (`-m property`).

## License

MIT
