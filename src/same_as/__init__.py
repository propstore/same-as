"""Graded, defeasible identity assertions between records, and their withdrawals.

An ``owl:sameAs`` edge says two identifiers denote the same thing. Taken as hard
truth it is notoriously over-asserted: the linked-data literature documents how
naive ``sameAs`` closure conflates distinct entities (Halpin et al. 2010; Beek et
al. 2018; Raad et al. 2018; De Melo 2013). Here every identity edge is a
**defeasible claim with provenance**, never a source truth:

- :class:`SameAs` names two records by their artifact ids, how strong the asserted
  identity is (:class:`SameAsRelation`), the rule that made it, and for each field
  the rule compared only whether the two records agree, differ, or one is silent
  (:class:`Compared`). It copies no value out of either record and merges nothing.
  Who asserted it and when, and which records were read at what time, travel as a
  :class:`provenance_record.Provenance`. An optional Jøsang opinion carries a
  calibrated strength.
- :class:`SameAsWithdrawal` is a judgement that two records do *not* name one
  thing. It withdraws every assertion between them, under every rule, and deletes
  nothing: :func:`in_force` gives the assertions no withdrawal names, so an
  assertion a rule makes again stays withdrawn.

Both are quire charter classes: the class is the document, and its git-stored
form, SQL projection and contract all fall out of the field annotations.
:func:`same_as` and :func:`withdraw` build them with the two ends in one fixed
order, so an assertion between two records has one spelling and a deterministic id.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from enum import StrEnum
from typing import Annotated

import msgspec
from doxa import Opinion
from provenance_record import Provenance
from quire.charter_class import CharterDoc, charter, charter_field

_DOGMATIC_TOL = 1e-9


class SameAsRelation(StrEnum):
    """Graded identity vocabulary, strongest to weakest.

    ``sim:sameIndividual`` asserts the two records denote the same individual;
    ``sim:claimsIdentical`` that they make the identical claim; ``sim:almostSameAs``
    a near-identity that explicitly stops short of full ``owl:sameAs`` (Beek et al.
    2018's ``almostSameAs`` link, motivated by the unreliability of asserted
    ``owl:sameAs`` at web scale).
    """

    SAME_INDIVIDUAL = "sim:sameIndividual"
    CLAIMS_IDENTICAL = "sim:claimsIdentical"
    ALMOST_SAME_AS = "sim:almostSameAs"


class FieldVerdict(StrEnum):
    """What a rule found when it compared one field of the two records."""

    AGREE = "agree"
    DIFFER = "differ"
    MISSING = "missing"  # one record or both state nothing for the field


class Compared(msgspec.Struct, frozen=True, forbid_unknown_fields=True):
    """One field a rule compared, and only whether the two records agree on it: no value from either record."""

    field: str
    verdict: FieldVerdict


@charter(
    key="same_as_assertion",
    name="same_as_assertion",
    contract_version="2026.12.03",
    placement="same_as_assertion",
    identity_field="sameas_id",
    semantic="propstore.same_as_assertion",
)
class SameAs(CharterDoc):
    """A defeasible graded-identity assertion between two records.

    The class *is* the document. ``sameas_id`` is the edge identity. ``rule`` names
    the rule that made the assertion and ``compared`` the fields it compared, by
    verdict only. ``asserted_by`` and ``asserted_at`` say who made the judgement and
    when (an ISO 8601 time). ``provenance`` carries what the judgement read: one
    witness per record, with the time it was retrieved. ``evidence_source`` names
    where an imported edge came from. The four ``opinion_*`` columns are nullable:
    an absent calibrated strength is honest absence, not a fabricated default.
    """

    sameas_id: Annotated[str, charter_field(primary_key=True)]
    left_artifact_id: str
    right_artifact_id: str
    relation: SameAsRelation = SameAsRelation.ALMOST_SAME_AS
    rule: str | None = None
    compared: Annotated[tuple[Compared, ...], charter_field(json=True)] = ()
    evidence_source: str | None = None
    asserted_by: str | None = None
    asserted_at: str | None = None
    provenance: Annotated[Provenance | None, charter_field(json=True)] = None
    confidence: float | None = None
    opinion_belief: float | None = None
    opinion_disbelief: float | None = None
    opinion_uncertainty: float | None = None
    opinion_base_rate: float | None = None

    def opinion(self) -> Opinion | None:
        """Rebuild the calibrated identity strength as ``doxa.Opinion``, or ``None``.

        Returns ``None`` unless all four Jøsang components are present: a partial
        opinion is treated as no opinion, never completed with a fabricated mass.
        """

        b = self.opinion_belief
        d = self.opinion_disbelief
        u = self.opinion_uncertainty
        a = self.opinion_base_rate
        if b is None or d is None or u is None or a is None:
            return None
        return Opinion(b, d, u, a, allow_dogmatic=u < _DOGMATIC_TOL)

    @property
    def pair_id(self) -> str:
        """The id of the unordered pair of records: the same for every rule and either order."""

        return pair_id(self.left_artifact_id, self.right_artifact_id)

    def other(self, end: str) -> str:
        """The end that is not ``end``."""

        if end == self.left_artifact_id:
            return self.right_artifact_id
        if end == self.right_artifact_id:
            return self.left_artifact_id
        raise ValueError(f"{end!r} is not an end of this assertion")


@charter(
    key="same_as_withdrawal",
    name="same_as_withdrawal",
    contract_version="2026.12.03",
    placement="same_as_withdrawal",
    identity_field="withdrawal_id",
    semantic="propstore.same_as_withdrawal",
)
class SameAsWithdrawal(CharterDoc):
    """A judgement that two records do not name one thing.

    It withdraws every :class:`SameAs` between the two records, under every rule.
    ``withdrawn_at`` is an ISO 8601 time; ``reason`` says why in words.
    """

    withdrawal_id: Annotated[str, charter_field(primary_key=True)]
    left_artifact_id: str
    right_artifact_id: str
    withdrawn_by: str
    withdrawn_at: str
    reason: str

    @property
    def pair_id(self) -> str:
        return pair_id(self.left_artifact_id, self.right_artifact_id)


def ordered(a: str, b: str) -> tuple[str, str]:
    """The two ends in their one fixed order. Two different records are required."""

    if a == b:
        raise ValueError("an identity assertion joins two different records")
    return (a, b) if a < b else (b, a)


def _digest(*parts: str) -> str:
    text = json.dumps(list(parts), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def pair_id(a: str, b: str) -> str:
    """A hash of the unordered pair of record ids."""

    return _digest(*ordered(a, b))


def assertion_id(a: str, b: str, rule: str | None) -> str:
    """A hash of the unordered pair and the rule's name: the same on every run."""

    return _digest(*ordered(a, b), rule or "")


def same_as(
    a: str,
    b: str,
    *,
    relation: SameAsRelation = SameAsRelation.ALMOST_SAME_AS,
    rule: str | None = None,
    compared: Iterable[Compared] = (),
    evidence_source: str | None = None,
    asserted_by: str | None = None,
    asserted_at: str | None = None,
    provenance: Provenance | None = None,
    confidence: float | None = None,
) -> SameAs:
    """An assertion between two records, with its ends in their fixed order and its id derived from them and the rule."""

    left, right = ordered(a, b)
    return SameAs(
        sameas_id=assertion_id(left, right, rule),
        left_artifact_id=left,
        right_artifact_id=right,
        relation=relation,
        rule=rule,
        compared=tuple(compared),
        evidence_source=evidence_source,
        asserted_by=asserted_by,
        asserted_at=asserted_at,
        provenance=provenance,
        confidence=confidence,
    )


def withdraw(a: str, b: str, *, withdrawn_by: str, withdrawn_at: str, reason: str) -> SameAsWithdrawal:
    """A withdrawal of every assertion between two records, with its ends in their fixed order."""

    left, right = ordered(a, b)
    return SameAsWithdrawal(
        withdrawal_id=_digest(left, right, withdrawn_by, withdrawn_at),
        left_artifact_id=left,
        right_artifact_id=right,
        withdrawn_by=withdrawn_by,
        withdrawn_at=withdrawn_at,
        reason=reason,
    )


def in_force(assertions: Iterable[SameAs], withdrawals: Iterable[SameAsWithdrawal]) -> list[SameAs]:
    """The assertions no withdrawal names, in their given order."""

    withdrawn = {item.pair_id for item in withdrawals}
    return [item for item in assertions if item.pair_id not in withdrawn]


# fusion reads the classes above, so it is imported after them.
from same_as.fusion import Band, Policy, RuleWeight, band, claim_opinion, pair_opinion  # noqa: E402

__all__ = [
    "Band",
    "Compared",
    "FieldVerdict",
    "Policy",
    "RuleWeight",
    "SameAs",
    "SameAsRelation",
    "SameAsWithdrawal",
    "assertion_id",
    "band",
    "claim_opinion",
    "in_force",
    "ordered",
    "pair_id",
    "pair_opinion",
    "same_as",
    "withdraw",
]
