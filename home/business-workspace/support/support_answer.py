"""F232 deterministic support drafts from authorized, structured policy records."""
from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal, NotRequired, TypedDict


F_ID = "F232"
VERSION = "luch.support.answer.v1"
TOKEN = re.compile(r"[A-Za-z0-9._:-]{1,128}")
DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
MAX_RECORDS = 64
MAX_FACTS = 12
MAX_SCOPE_FIELDS = 8
ESCALATION_TEXT = {
    "resolve_policy_conflict": (
        "Уточните у владельца политики, какое правило действует.",
        "Ask the policy owner which rule applies.",
    ),
    "confirm_applicability": (
        "Уточните недостающие условия применимости.",
        "Confirm the missing details that determine which rule applies.",
    ),
    "verify_policy": (
        "Проверьте действующую редакцию и формулировку для клиента.",
        "Check the current policy and wording approved for customers.",
    ),
}


class KnowledgeRecord(TypedDict):
    fact_id: str
    source_id: str
    applies_to: dict[str, str]
    valid_from: NotRequired[str | None]
    valid_through: NotRequired[str | None]
    reply_text: NotRequired[str | None]


class Request(TypedDict):
    mode: Literal["supplied", "existing_retrieval"]
    locale: Literal["ru", "en"]
    as_of: str
    fact_ids: list[str]
    case_scope: dict[str, str]
    records: NotRequired[list[KnowledgeRecord]]


class Citation(TypedDict):
    source_id: str
    applies_to: dict[str, str]
    valid_from: str
    valid_through: str | None


class Alternative(TypedDict):
    reply_text: str
    source_ids: list[str]
    citations: list[Citation]


class SupportedFact(Alternative):
    fact_id: str


class Conflict(TypedDict):
    fact_id: str
    alternatives: list[Alternative]


class UnknownFact(TypedDict):
    fact_id: str
    reasons: list[str]
    source_ids: list[str]
    missing_scope_fields: list[str]


class EscalationSuggestion(TypedDict):
    fact_id: str
    action: Literal["resolve_policy_conflict", "confirm_applicability", "verify_policy"]
    source_ids: list[str]
    suggestion: str


class Answer(TypedDict):
    schema_version: str
    status: Literal["draft_ready", "needs_review", "not_configured"]
    source_mode: Literal["supplied", "existing_retrieval"]
    as_of: str
    draft: str | None
    facts: list[SupportedFact]
    conflicts: list[Conflict]
    unknowns: list[UnknownFact]
    escalation_suggestions: list[EscalationSuggestion]
    availability_message: NotRequired[str]


@dataclass(frozen=True)
class _Policy:
    fact_id: str
    source_id: str
    applies_to: dict[str, str]
    valid_from: date | None
    valid_through: date | None
    has_valid_through: bool
    reply_text: str | None


def _shape(value: object, required: tuple[str, ...], optional: tuple[str, ...] = ()) -> dict:
    keys = set(required)
    if not isinstance(value, dict) or not keys <= value.keys() <= keys.union(optional):
        raise ValueError("invalid support evidence shape")
    return value


def _id(value: object) -> str:
    if not isinstance(value, str) or not TOKEN.fullmatch(value):
        raise ValueError("invalid support evidence identifier")
    return value


def _scope(value: object) -> dict[str, str]:
    if not isinstance(value, dict) or len(value) > MAX_SCOPE_FIELDS:
        raise ValueError("invalid policy applicability")
    return {_id(key): _id(term) for key, term in value.items()}


def _day(value: object) -> date:
    if not isinstance(value, str) or not DAY.fullmatch(value):
        raise ValueError("expected an ISO calendar date")
    return date.fromisoformat(value)


def _optional_day(value: object) -> date | None:
    return None if value is None else _day(value)


def _reply_text(value: object) -> str | None:
    if value is None:
        return None
    if (not isinstance(value, str) or not 1 <= len(value) <= 1200 or not value.strip()
            or any((ord(char) < 32 and char not in "\t\r\n") or 0xD800 <= ord(char) <= 0xDFFF
                   for char in value)):
        raise ValueError("invalid customer-facing excerpt")
    return value


def _policies(rows: Sequence[KnowledgeRecord]) -> list[_Policy]:
    if not isinstance(rows, Sequence) or isinstance(rows, (str, bytes, bytearray)) or len(rows) > MAX_RECORDS:
        raise ValueError("invalid policy record count")
    result = []
    for value in rows:
        row = _shape(value, ("fact_id", "source_id", "applies_to"),
                     ("valid_from", "valid_through", "reply_text"))
        start, end = _optional_day(row.get("valid_from")), _optional_day(row.get("valid_through"))
        if start is not None and end is not None and end < start:
            raise ValueError("invalid policy validity interval")
        result.append(_Policy(_id(row["fact_id"]), _id(row["source_id"]), _scope(row["applies_to"]),
                              start, end, "valid_through" in row, _reply_text(row.get("reply_text"))))
    return result


def _source_ids(rows: Sequence[_Policy]) -> list[str]:
    return list(dict.fromkeys(row.source_id for row in rows))


def _evidence(row: _Policy, as_of: date, context: dict[str, str]) -> tuple[bool, list[str], list[str]]:
    if any(key in context and context[key] != value for key, value in row.applies_to.items()):
        return False, ["out_of_scope"], []
    if row.valid_from is not None and row.valid_from > as_of:
        return False, ["not_yet_effective"], []
    if row.valid_through is not None and row.valid_through < as_of:
        return False, ["expired"], []

    missing = sorted(row.applies_to.keys() - context.keys())
    reasons = []
    if missing:
        reasons.append("missing_applicability")
    if row.valid_from is None or not row.has_valid_through:
        reasons.append("unknown_validity")
    if row.reply_text is None:
        reasons.append("customer_excerpt_unavailable")
    return bool(reasons), reasons, missing


def _alternative(text: str, rows: list[_Policy]) -> Alternative:
    citations = []
    for row in rows:
        assert row.valid_from is not None
        citation = Citation(source_id=row.source_id, applies_to=dict(row.applies_to),
                            valid_from=row.valid_from.isoformat(),
                            valid_through=row.valid_through.isoformat() if row.valid_through else None)
        if citation not in citations:
            citations.append(citation)
    return Alternative(reply_text=text, source_ids=_source_ids(rows), citations=citations)


def _answer_fact(fact_id: str, rows: list[_Policy], as_of: date, context: dict[str, str],
                 answer: Answer, russian: bool) -> None:
    matches: dict[str, list[_Policy]] = {}
    pending = []
    excluded = []
    unresolved_rows = []
    dated_exclusions = []
    missing_fields = set()
    for row in rows:
        uncertain, reasons, missing = _evidence(row, as_of, context)
        if uncertain:
            pending.extend(reasons)
            unresolved_rows.append(row)
            missing_fields.update(missing)
        elif reasons:
            excluded.extend(reasons)
            if reasons != ["out_of_scope"]:
                dated_exclusions.append(row)
        else:
            assert row.reply_text is not None
            matches.setdefault(row.reply_text, []).append(row)
    variants = [_alternative(text, policy) for text, policy in matches.items()]
    if len(variants) == 1 and not pending:
        answer["facts"].append(SupportedFact(fact_id=fact_id, **variants[0]))
        return

    if len(variants) > 1:
        answer["conflicts"].append(Conflict(fact_id=fact_id, alternatives=variants))
    review_rows = unresolved_rows or dated_exclusions
    if pending or not variants:
        reasons = pending or excluded or ["no_evidence"]
        answer["unknowns"].append(UnknownFact(
            fact_id=fact_id, reasons=list(dict.fromkeys(reasons)),
            source_ids=_source_ids(review_rows), missing_scope_fields=sorted(missing_fields)))
    action = "verify_policy"
    escalation_rows = review_rows
    if len(variants) > 1:
        action = "resolve_policy_conflict"
        escalation_rows = [row for policies in matches.values() for row in policies]
    elif missing_fields:
        action = "confirm_applicability"
    answer["escalation_suggestions"].append(EscalationSuggestion(
        fact_id=fact_id, action=action, source_ids=_source_ids(escalation_rows),
        suggestion=ESCALATION_TEXT[action][0 if russian else 1]))


def prepare_support_answer(request: Request, *,
                           authorized_records: Sequence[KnowledgeRecord] | None = None) -> Answer:
    """Prepare an editable support draft. An existing account-bound caller may supply retrieved rows."""
    _shape(request, ("mode", "locale", "as_of", "fact_ids", "case_scope"), ("records",))
    mode, locale = request["mode"], request["locale"]
    if mode not in ("supplied", "existing_retrieval") or locale not in ("ru", "en"):
        raise ValueError("invalid support answer mode or locale")
    as_of = _day(request["as_of"])
    context = _scope(request["case_scope"])
    requested = request["fact_ids"]
    if not isinstance(requested, list) or not 1 <= len(requested) <= MAX_FACTS:
        raise ValueError("invalid fact list")
    fact_ids = list(dict.fromkeys(_id(x) for x in requested))

    russian = locale == "ru"
    answer = Answer(schema_version=VERSION, status="needs_review", source_mode=mode,
                    as_of=as_of.isoformat(), draft=None, facts=[], conflicts=[], unknowns=[],
                    escalation_suggestions=[])
    if mode == "supplied":
        if "records" not in request:
            raise ValueError("supplied mode requires policy records")
        records = request["records"]
    else:
        if "records" in request:
            raise ValueError("choose one policy record source")
        if authorized_records is None:
            answer["status"] = "not_configured"
            answer["availability_message"] = (
                "База знаний недоступна в этом подключении."
                if russian else "The knowledge base is unavailable in this connection."
            )
            return answer
        records = authorized_records

    by_fact: dict[str, list[_Policy]] = {fact_id: [] for fact_id in fact_ids}
    for row in _policies(records):
        if row.fact_id in by_fact:
            by_fact[row.fact_id].append(row)
    for fact_id, rows in by_fact.items():
        _answer_fact(fact_id, rows, as_of, context, answer, russian)

    clauses = list(dict.fromkeys(fact["reply_text"] for fact in answer["facts"]))
    if answer["unknowns"] or answer["conflicts"]:
        clauses.append("Отдельные условия требуют уточнения."
                       if russian else "Some details still need confirmation.")
    else:
        answer["status"] = "draft_ready"
    answer["draft"] = "\n\n".join(["Здравствуйте!" if russian else "Hello!", *clauses])
    return answer
