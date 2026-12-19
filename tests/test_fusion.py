"""One pair's trust-weighted identity opinion and its band.

The reference numbers are Mongoose's $same_as test_opinions (#11933, read in the
2026-12-17 dump), built here with the same rule weights and source trust.
"""

from __future__ import annotations

import random

import pytest
from doxa import Opinion
from hypothesis import given
from hypothesis import strategies as st

from same_as import (
    Band,
    Compared,
    FieldVerdict,
    Policy,
    RuleWeight,
    SameAs,
    band,
    claim_opinion,
    pair_opinion,
    same_as,
    withdraw,
)

POLICY = Policy(
    rules={
        "stated-key": RuleWeight(10, 2),
        "shared-id": RuleWeight(8, 2),
        "author-title": RuleWeight(3, 2),
    },
    trust={
        "openlibrary": (17, 1),
        "bard": (63.33, 1.33),
        "wikidata": (22.5, 0.5),
        "bookwyrm": (10.67, 0.67),
        "search": (10.67, 0.67),
    },
    groups=(frozenset({"openlibrary", "wikidata", "bookwyrm"}),),
    own="econtop",
)

BARD, ISBN = "bard:DB44126", "isbn:9780441013593"
WORK, WIKIDATA = "ol:OL893415W", "wikidata:Q190192"


def claim(a: str, b: str, rule: str, source: str, *, at: str = "2026-12-01T00:00:00+00:00", **verdicts: FieldVerdict) -> SameAs:
    compared = tuple(Compared(field, verdict) for field, verdict in verdicts.items())
    return same_as(a, b, rule=rule, compared=compared, evidence_source=source, asserted_at=at)


def test_one_catalogue_stating_the_key_is_probably_the_same() -> None:
    op = pair_opinion([claim(BARD, ISBN, "stated-key", "openlibrary")], [], POLICY)
    assert round(op.expectation(), 3) == 0.854
    assert band(op) is Band.PROBABLY


def test_two_independent_catalogues_are_the_same_and_a_repeat_counts_once() -> None:
    ol = claim(BARD, ISBN, "stated-key", "openlibrary")
    bard = claim(BARD, ISBN, "stated-key", "bard")
    op = pair_opinion([ol, bard, bard], [], POLICY)
    assert round(op.expectation(), 3) == 0.931
    assert band(op) is Band.SAME
    assert op == pair_opinion([ol, bard], [], POLICY)


def test_sources_that_copy_each_other_count_as_one() -> None:
    op = pair_opinion(
        [claim(WORK, WIKIDATA, "stated-key", "wikidata"), claim(WORK, WIKIDATA, "shared-id", "bookwyrm")], [], POLICY,
    )
    assert round(op.expectation(), 2) == 0.85
    assert band(op) is Band.PROBABLY


def test_a_differing_field_counts_against() -> None:
    agree = claim(WORK, "ol:OL1W", "author-title", "search", title=FieldVerdict.AGREE, author=FieldVerdict.AGREE)
    assert band(pair_opinion([agree], [], POLICY)) is Band.PROBABLY
    differ = claim(
        WORK, "ol:OL2W", "author-title", "search",
        title=FieldVerdict.AGREE, author=FieldVerdict.AGREE, year=FieldVerdict.DIFFER,
    )
    op = pair_opinion([differ], [], POLICY)
    assert round(op.d, 2) == 0.23
    assert band(op) is Band.DISPUTED


def test_claim_opinion_is_one_assertion_discounted_by_its_source() -> None:
    one = claim(BARD, ISBN, "stated-key", "openlibrary")
    assert claim_opinion(one, POLICY) == pair_opinion([one], [], POLICY)


def test_the_holders_own_assertions_are_not_discounted() -> None:
    own = claim(BARD, ISBN, "stated-key", "econtop")
    assert claim_opinion(own, POLICY) == Opinion.from_evidence(10, 0, 0.5)


def test_nobody_saying_anything_is_unknown() -> None:
    op = pair_opinion([], [], POLICY)
    assert op == Opinion.vacuous(0.5)
    assert band(op) is Band.UNKNOWN


def test_a_withdrawal_makes_the_pair_different() -> None:
    no = withdraw(ISBN, BARD, withdrawn_by="a reviewer", withdrawn_at="2026-12-02T00:00:00+00:00", reason="the sequel")
    op = pair_opinion([claim(BARD, ISBN, "stated-key", "openlibrary")], [no], POLICY)
    assert band(op) is Band.DIFFERENT


def test_at_counts_only_what_was_known_then() -> None:
    early = claim(BARD, ISBN, "stated-key", "openlibrary", at="2026-12-01T00:00:00+00:00")
    late = claim(BARD, ISBN, "stated-key", "bard", at="2026-12-05T00:00:00+00:00")
    no = withdraw(BARD, ISBN, withdrawn_by="a reviewer", withdrawn_at="2026-12-10T00:00:00+00:00", reason="the sequel")
    at_start = pair_opinion([early, late], [no], POLICY, at="2026-12-01T00:00:00+00:00")
    assert at_start == pair_opinion([early], [], POLICY)
    assert band(pair_opinion([early, late], [no], POLICY, at="2026-12-06T00:00:00+00:00")) is Band.SAME
    assert band(pair_opinion([early, late], [no], POLICY, at="2026-12-10T00:00:00+00:00")) is Band.DIFFERENT
    assert band(pair_opinion([early], [], POLICY, at="2026-11-30T00:00:00+00:00")) is Band.UNKNOWN


def test_a_rule_run_again_later_replaces_its_earlier_assertion() -> None:
    first = claim(WORK, "ol:OL2W", "author-title", "search", at="2026-12-01T00:00:00+00:00", year=FieldVerdict.AGREE)
    again = claim(WORK, "ol:OL2W", "author-title", "search", at="2026-12-03T00:00:00+00:00", year=FieldVerdict.DIFFER)
    assert pair_opinion([first, again], [], POLICY) == pair_opinion([again], [], POLICY)
    assert pair_opinion([again, first], [], POLICY) == pair_opinion([again], [], POLICY)


def test_two_different_assertions_at_one_time_cannot_be_ordered() -> None:
    one = claim(WORK, "ol:OL2W", "author-title", "search", year=FieldVerdict.AGREE)
    other = claim(WORK, "ol:OL2W", "author-title", "search", year=FieldVerdict.DIFFER)
    with pytest.raises(ValueError, match="cannot be ordered"):
        pair_opinion([one, other], [], POLICY)


def test_at_needs_every_assertion_dated() -> None:
    undated = same_as(BARD, ISBN, rule="stated-key", evidence_source="openlibrary")
    with pytest.raises(ValueError, match="asserted_at"):
        pair_opinion([undated], [], POLICY, at="2026-12-01T00:00:00+00:00")


def test_an_unknown_source_gets_no_made_up_trust() -> None:
    with pytest.raises(ValueError, match="nobody"):
        pair_opinion([claim(BARD, ISBN, "stated-key", "nobody")], [], POLICY)
    with pytest.raises(ValueError, match="evidence_source"):
        pair_opinion([same_as(BARD, ISBN, rule="stated-key")], [], POLICY)


def test_an_unknown_rule_is_refused() -> None:
    with pytest.raises(ValueError, match="guess"):
        pair_opinion([claim(BARD, ISBN, "guess", "openlibrary")], [], POLICY)


def test_one_pair_at_a_time() -> None:
    with pytest.raises(ValueError, match="one pair"):
        pair_opinion([claim(BARD, ISBN, "stated-key", "openlibrary"), claim(WORK, WIKIDATA, "stated-key", "wikidata")], [], POLICY)


def test_a_source_belongs_to_one_group() -> None:
    with pytest.raises(ValueError, match="openlibrary"):
        Policy(rules={}, trust={"openlibrary": (1, 0)}, groups=(frozenset({"openlibrary"}), frozenset({"openlibrary"})))


@pytest.mark.parametrize(
    ("op", "expected"),
    [
        (Opinion.vacuous(0.5), Band.UNKNOWN),
        (Opinion(0.95, 0.0, 0.05, 0.5), Band.SAME),
        (Opinion(0.8, 0.0, 0.2, 0.5), Band.SAME),
        (Opinion(0.75, 0.0, 0.25, 0.5), Band.PROBABLY),
        (Opinion(0.7, 0.2, 0.1, 0.5), Band.DISPUTED),
        (Opinion(0.4, 0.1, 0.5, 0.5), Band.DISPUTED),
        (Opinion(0.1, 0.8, 0.1, 0.5), Band.DIFFERENT),
    ],
)
def test_band_thresholds(op: Opinion, expected: Band) -> None:
    assert band(op) is expected


SOURCES = ("openlibrary", "bard", "wikidata", "bookwyrm", "search", "econtop")


def generated(rule: str, source: str, verdict: FieldVerdict) -> SameAs:
    return claim(BARD, ISBN, rule, source, year=verdict)


claims = st.lists(
    st.builds(
        generated,
        st.sampled_from(("stated-key", "shared-id", "author-title")),
        st.sampled_from(SOURCES),
        st.sampled_from(tuple(FieldVerdict)),
    ),
    max_size=8,
    unique_by=lambda made: (made.evidence_source, made.rule),  # one assertion per source and rule: repeats are tested above
)


@pytest.mark.property
@given(claims, st.randoms())
def test_the_order_of_the_assertions_does_not_matter(made: list[SameAs], rnd: random.Random) -> None:
    shuffled = list(made)
    rnd.shuffle(shuffled)
    assert pair_opinion(made, [], POLICY) == pair_opinion(shuffled, [], POLICY)


@pytest.mark.property
@given(claims.filter(bool))
def test_a_withdrawal_always_makes_the_pair_different(made: list[SameAs]) -> None:
    no = withdraw(BARD, ISBN, withdrawn_by="a reviewer", withdrawn_at="2026-12-02T00:00:00+00:00", reason="different")
    assert band(pair_opinion(made, [no], POLICY)) is Band.DIFFERENT
