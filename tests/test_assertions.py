"""Building assertions and withdrawals, and which assertions are in force."""

from __future__ import annotations

import msgspec
import pytest
from hypothesis import given
from hypothesis import strategies as st
from provenance_record import Provenance, ProvenanceStatus, ProvenanceWitness

from same_as import (
    Compared,
    FieldVerdict,
    SameAs,
    SameAsRelation,
    SameAsWithdrawal,
    assertion_id,
    in_force,
    ordered,
    pair_id,
    same_as,
    withdraw,
)

ids = st.text(min_size=1, max_size=10)
pairs = st.tuples(ids, ids).filter(lambda pair: pair[0] != pair[1])
rules = st.none() | st.text(max_size=6)


@pytest.mark.property
@given(pairs, rules)
def test_an_assertion_has_one_spelling_whichever_end_comes_first(pair: tuple[str, str], rule: str | None) -> None:
    a, b = pair
    assert same_as(a, b, rule=rule) == same_as(b, a, rule=rule)
    made = same_as(a, b, rule=rule)
    assert made.left_artifact_id < made.right_artifact_id
    assert made.sameas_id == assertion_id(a, b, rule)


@pytest.mark.property
@given(pairs, rules, rules)
def test_the_pair_id_ignores_the_rule_and_the_order(pair: tuple[str, str], first: str | None, second: str | None) -> None:
    a, b = pair
    assert same_as(a, b, rule=first).pair_id == same_as(b, a, rule=second).pair_id == pair_id(a, b)


@pytest.mark.property
@given(pairs)
def test_other_gives_the_far_end(pair: tuple[str, str]) -> None:
    a, b = pair
    made = same_as(a, b)
    assert made.other(a) == b and made.other(b) == a


@pytest.mark.property
@given(st.lists(pairs, max_size=6), st.lists(pairs, max_size=4))
def test_in_force_is_exactly_the_assertions_no_withdrawal_names(
    asserted: list[tuple[str, str]], withdrawn: list[tuple[str, str]]
) -> None:
    assertions = [same_as(a, b, rule="r") for a, b in asserted]
    withdrawals = [withdraw(b, a, withdrawn_by="t", withdrawn_at="2026-12-03T00:00:00Z", reason="test") for a, b in withdrawn]
    named = {frozenset(pair) for pair in withdrawn}
    assert in_force(assertions, withdrawals) == [item for item in assertions if frozenset((item.left_artifact_id, item.right_artifact_id)) not in named]


@pytest.mark.property
@given(pairs, rules, st.lists(st.tuples(st.text(max_size=8), st.sampled_from(tuple(FieldVerdict))), max_size=5))
def test_an_assertion_round_trips_through_its_document_encoding(
    pair: tuple[str, str], rule: str | None, fields: list[tuple[str, FieldVerdict]]
) -> None:
    made = same_as(
        *pair,
        relation=SameAsRelation.SAME_INDIVIDUAL,
        rule=rule,
        compared=[Compared(name, verdict) for name, verdict in fields],
        asserted_by="tests",
        asserted_at="2026-12-03T00:00:00Z",
        provenance=Provenance(
            status=ProvenanceStatus.STATED,
            witnesses=(ProvenanceWitness(asserter="tests", timestamp="2026-12-02T00:00:00Z", source_artifact_code=pair[0], method="r"),),
        ),
    )
    assert msgspec.json.decode(msgspec.json.encode(made), type=SameAs) == made


def test_a_record_cannot_be_the_same_as_itself() -> None:
    with pytest.raises(ValueError, match="two different records"):
        same_as("a", "a")
    with pytest.raises(ValueError, match="two different records"):
        ordered("a", "a")


def test_other_refuses_a_record_that_is_not_an_end() -> None:
    with pytest.raises(ValueError, match="not an end"):
        same_as("a", "b").other("c")


def test_a_withdrawal_withdraws_the_pair_under_every_rule() -> None:
    by_name = same_as("officer:1", "officer:2", rule="R2")
    by_seat = same_as("officer:2", "officer:1", rule="R3")
    other = same_as("officer:1", "officer:3", rule="R2")
    withdrawal = withdraw("officer:2", "officer:1", withdrawn_by="a reviewer", withdrawn_at="2026-12-03T00:00:00Z", reason="different people")
    assert in_force([by_name, by_seat, other], [withdrawal]) == [other]
    assert isinstance(withdrawal, SameAsWithdrawal)
    assert (withdrawal.left_artifact_id, withdrawal.right_artifact_id) == ("officer:1", "officer:2")


def test_a_withdrawal_round_trips_through_its_document_encoding() -> None:
    withdrawal = withdraw("b", "a", withdrawn_by="a reviewer", withdrawn_at="2026-12-03T00:00:00Z", reason="different")
    assert msgspec.json.decode(msgspec.json.encode(withdrawal), type=SameAsWithdrawal) == withdrawal


def test_the_withdrawal_family_comes_off_its_charter() -> None:
    assert SameAsWithdrawal.__charter__.family.artifact_family.name == "same_as_withdrawal"
    columns = {field.name for field in SameAsWithdrawal.__charter__.to_schema_object().fields}
    assert {"withdrawal_id", "left_artifact_id", "right_artifact_id", "withdrawn_by", "withdrawn_at", "reason"} <= columns


def test_the_assertion_columns_include_the_rule_and_its_evidence() -> None:
    columns = {field.name for field in SameAs.__charter__.to_schema_object().fields}
    assert {"rule", "compared", "asserted_by", "asserted_at", "provenance", "confidence"} <= columns
