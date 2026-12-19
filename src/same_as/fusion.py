"""One pair's identity opinion, from every assertion and withdrawal about it, weighted by trust in each source.

An assertion is evidence that two records name one thing: its rule's weight counts for, and each field the
rule compared and found to differ counts the rule's against weight. A source's evidence becomes a Jøsang opinion,
discounted by the holder's trust in that source (the holder's own assertions are not discounted). Sources that
copy each other are fused as one group first, so copied evidence does not count twice; independent sources and
groups are then combined by consensus, so two sources agreeing are stronger than either. A withdrawal is a
judgement that the two records do not name one thing, so a withdrawn pair is dogmatically different.

This is the arithmetic of Mongoose's ``$same_as`` (``opinion``, ``band``, ``rule_opinion``) and
``$claims:belief`` with consensus fusion, whose ids already match this package's.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from doxa import Opinion

from same_as import FieldVerdict, SameAs, SameAsWithdrawal


@dataclass(frozen=True, slots=True)
class RuleWeight:
    """The evidence one assertion by a rule gives: ``weight`` for, and ``against`` for each field found to differ."""

    weight: float
    against: float


@dataclass(frozen=True, slots=True)
class Policy:
    """What the holder weighs assertions by.

    ``rules`` weighs each rule by name. ``trust`` gives, for each source an assertion's ``evidence_source`` may
    name, the holder's evidence ``(for, against)`` that the source is reliable. ``groups`` names sources that
    copy each other; a source belongs to one group at most. ``own`` is the holder's own source name, whose
    assertions are not discounted.
    """

    rules: Mapping[str, RuleWeight]
    trust: Mapping[str, tuple[float, float]]
    groups: tuple[frozenset[str], ...] = ()
    own: str | None = None
    base_rate: float = 0.5
    _group_of: Mapping[str, int] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        group_of: dict[str, int] = {}
        for index, group in enumerate(self.groups):
            for source in group:
                if source in group_of:
                    raise ValueError(f"source {source!r} is in two groups")
                group_of[source] = index
        object.__setattr__(self, "_group_of", group_of)

    def bucket(self, source: str) -> str:
        """The name the source's opinion is fused under: its group's, or its own."""

        index = self._group_of.get(source)
        return f"source {source}" if index is None else f"group {index}"


class Band(StrEnum):
    """What a pair's identity opinion says, by its expectation E = b + a*u and its disbelief."""

    SAME = "same"  # E 0.9 or more
    PROBABLY = "probably"  # E 0.7 to 0.9
    DISPUTED = "disputed"  # E 0.3 to 0.7, or disbelief 0.2 or more
    DIFFERENT = "different"  # E under 0.3
    UNKNOWN = "unknown"  # nobody has said anything (u 1)


def band(op: Opinion) -> Band:
    """The band an identity opinion falls in."""

    if op.u >= 1.0:
        return Band.UNKNOWN
    e = op.expectation()
    if e < 0.3:
        return Band.DIFFERENT
    if op.d >= 0.2 or e < 0.7:
        return Band.DISPUTED
    return Band.SAME if e >= 0.9 else Band.PROBABLY


def _source(assertion: SameAs, policy: Policy) -> str:
    source = assertion.evidence_source
    if source is None:
        raise ValueError(f"assertion {assertion.sameas_id} names no evidence_source, so no trust applies to it")
    if source != policy.own and source not in policy.trust:
        raise ValueError(f"no trust is set for source {source!r}; an unknown source gets no made-up trust")
    return source


def _evidence(assertion: SameAs, policy: Policy) -> tuple[float, float]:
    rule = assertion.rule
    if rule is None or rule not in policy.rules:
        raise ValueError(f"assertion {assertion.sameas_id} was made by rule {rule!r}, which the policy does not weigh")
    weight = policy.rules[rule]
    differs = sum(1 for item in assertion.compared if item.verdict is FieldVerdict.DIFFER)
    return weight.weight, weight.against * differs


def _discounted(source: str, r: float, s: float, policy: Policy) -> Opinion:
    op = Opinion.from_evidence(r, s, policy.base_rate)
    if source == policy.own:
        return op
    t_for, t_against = policy.trust[source]
    return Opinion.from_evidence(t_for, t_against, policy.base_rate).discount(op)


def claim_opinion(assertion: SameAs, policy: Policy) -> Opinion:
    """The opinion one assertion carries, discounted by the holder's trust in its source."""

    source = _source(assertion, policy)
    return _discounted(source, *_evidence(assertion, policy), policy)


def _known(stamp: str | None, at: datetime, what: str) -> bool:
    if stamp is None:
        raise ValueError(f"{what} has no time, so it cannot be placed before or after {at.isoformat()}")
    return datetime.fromisoformat(stamp) <= at


def _later(item: SameAs, held: SameAs) -> bool:
    """Whether ``item`` replaces ``held``, an assertion by the same source with the same id (same pair and rule).

    A rule run again on records retrieved later judges anew, so the later assertion stands. Two different
    assertions at the same time (or both undated) cannot be ordered, which is an error, not a choice."""

    if item == held:
        return False
    if item.asserted_at is not None and held.asserted_at is not None:
        mine, theirs = datetime.fromisoformat(item.asserted_at), datetime.fromisoformat(held.asserted_at)
        if mine != theirs:
            return mine > theirs
    raise ValueError(
        f"source {item.evidence_source!r} made two different assertions {item.sameas_id} that cannot be ordered by asserted_at"
    )


def pair_opinion(
    assertions: Iterable[SameAs],
    withdrawals: Iterable[SameAsWithdrawal],
    policy: Policy,
    *,
    at: str | None = None,
) -> Opinion:
    """The fused opinion that one pair of records names one thing.

    ``assertions`` are about one pair; withdrawals naming another pair are ignored. With ``at`` (ISO 8601), only
    assertions asserted and withdrawals made by then count, and every assertion must carry ``asserted_at``.
    Each source's assertions count once each by ``sameas_id``; of two that differ, the later ``asserted_at``
    stands. No evidence gives a vacuous opinion.
    """

    cutoff = datetime.fromisoformat(at) if at is not None else None
    made = list(assertions)
    pairs = {item.pair_id for item in made}
    if len(pairs) > 1:
        raise ValueError("pair_opinion weighs one pair at a time")
    if cutoff is not None:
        made = [item for item in made if _known(item.asserted_at, cutoff, f"asserted_at of {item.sameas_id}")]
    if not made:
        return Opinion.vacuous(policy.base_rate)
    pair = made[0].pair_id
    for item in withdrawals:
        if item.pair_id == pair and (cutoff is None or _known(item.withdrawn_at, cutoff, f"withdrawal {item.withdrawal_id}")):
            return Opinion.dogmatic_false(policy.base_rate)

    by_source: dict[str, dict[str, SameAs]] = {}
    for item in made:
        held = by_source.setdefault(_source(item, policy), {})
        earlier = held.get(item.sameas_id)
        if earlier is None or _later(item, earlier):
            held[item.sameas_id] = item
    buckets: dict[str, list[Opinion]] = {}
    for source in sorted(by_source):
        r = s = 0.0
        for key in sorted(by_source[source]):
            for_, against = _evidence(by_source[source][key], policy)
            r += for_
            s += against
        op = _discounted(source, r, s, policy)
        if op.u < 1.0:
            buckets.setdefault(policy.bucket(source), []).append(op)
    if not buckets:
        return Opinion.vacuous(policy.base_rate)
    fused = [ops[0] if len(ops) == 1 else Opinion.fuse(*ops) for _, ops in sorted(buckets.items())]
    return Opinion.consensus(*fused)


__all__ = ["Band", "Policy", "RuleWeight", "band", "claim_opinion", "pair_opinion"]
