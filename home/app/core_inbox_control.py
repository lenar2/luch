"""F234 conversation control for the existing authenticated Inbox case owner.

The host resolves the selected Inbox reference and verifies the actor, recipient
and context using current authority. Both surfaces use the owner's stable case
key under the same account. Plans are written only by the existing case state
owner, with revision CAS and authority revalidation inside that boundary.

Operation IDs are scoped to one case, actor, expected revision and confirmed
intent. An exact retry retains its ID. A later revision needs a fresh explicit
confirmation and a new ID, even for the same assignment.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from hashlib import sha256
import json
from typing import Literal, NamedTuple, TypedDict

from . import unified_inbox as inbox


MAX_REVISION = 2**53 - 1
Access = Literal["ok", "not_configured", "forbidden", "invalid_thread", "state_unavailable"]
PlanStatus = Access | Literal[
    "invalid_request", "already_applied", "operation_conflict", "revision_conflict",
    "no_change", "transition_ready",
]
ReplyGate = Access | Literal["human_control", "revision_conflict", "use_existing_policy"]


@dataclass(frozen=True)
class CaseKey:
    account_ref: str
    conversation_ref: str


@dataclass(frozen=True)
class Assignment:
    member_ref: str
    context_ref: str


@dataclass(frozen=True)
class ThreadBinding:
    """Trusted input from the current host, including one exact eligible assignment."""

    case: CaseKey
    inbox_reference: tuple[str, str, str]  # Provider, thread ID, current scoped connection.
    actor_ref: str
    can_manage: bool
    permitted_assignment: Assignment | None = None
    confirmed_request: ControlRequest | None = None


@dataclass(frozen=True)
class ControlRequest:
    operation_id: str
    expected_revision: int
    action: Literal["handoff", "return"]
    assignment: Assignment | None = None


def control_operation_id(case: CaseKey, actor_ref: str, expected_revision: int,
                         action: Literal["handoff", "return"], assignment: Assignment | None = None) -> str:
    """Derive the key for an already verified intent. Persist it with the confirmation."""
    target = [assignment.member_ref, assignment.context_ref] if assignment else None
    data = ["luch.inbox.control.v1", case.account_ref, case.conversation_ref, actor_ref,
            expected_revision, action, target]
    digest = sha256(json.dumps(data, ensure_ascii=True, separators=(",", ":")).encode("ascii")).hexdigest()
    return f"f234-v1-{digest}"


@dataclass(frozen=True)
class ControlState:
    case: CaseKey
    revision: int
    assignment: Assignment | None = None
    last_request: ControlRequest | None = None
    last_actor: str | None = None


class ControlPlan(NamedTuple):
    status: PlanStatus
    replacement: ControlState | None = None


class ControlView(TypedDict):
    conversation_ref: str
    revision: int
    mode: Literal["human", "automation"]
    assignee_ref: str | None
    context_ref: str | None


class ControlReadback(NamedTuple):
    status: Access
    current: ControlView | None = None


def _identifier(value, limit=200):
    return bool(inbox._text(value, limit) and value == value.strip() and value.isprintable())


def _assignment(value):
    return (isinstance(value, Assignment) and _identifier(value.member_ref)
            and _identifier(value.context_ref, 512))


def _access(thread, binding: ThreadBinding | None, state: ControlState | None) -> Access:
    if binding is None or state is None:
        return "not_configured"
    try:
        provider, thread_id, connection, cursor, _ = inbox._thread(thread)
        if provider == "avito" and cursor is not None:
            return "invalid_thread"
        inbox._cursor(cursor, provider, connection)
    except inbox.InboxError:
        return "invalid_thread"
    if (binding.case != state.case or not _identifier(binding.actor_ref)
            or binding.inbox_reference != (provider, thread_id, connection)):
        return "forbidden"
    if (type(state.revision) is not int or not 0 <= state.revision <= MAX_REVISION
            or (state.assignment is not None and not _assignment(state.assignment))
            or (state.last_request is not None and not isinstance(state.last_request, ControlRequest))):
        return "state_unavailable"
    return "ok"


def read_control(thread, binding: ThreadBinding | None, state: ControlState | None) -> ControlReadback:
    """Read the current case state with the requesting surface's fresh grant."""
    access = _access(thread, binding, state)
    if access != "ok":
        return ControlReadback(access)
    assignment = state.assignment
    return ControlReadback("ok", {
        "conversation_ref": state.case.conversation_ref,
        "revision": state.revision,
        "mode": "human" if assignment else "automation",
        "assignee_ref": assignment.member_ref if assignment else None,
        "context_ref": assignment.context_ref if assignment else None,
    })


def plan_control(thread, binding: ThreadBinding | None, state: ControlState | None,
                 request: ControlRequest) -> ControlPlan:
    """Compute one revisioned change for a verified explicit human action."""
    access = _access(thread, binding, state)
    if access != "ok":
        return ControlPlan(access)
    if binding.can_manage is not True:
        return ControlPlan("forbidden")
    if (not isinstance(request, ControlRequest) or not _identifier(request.operation_id)
            or type(request.expected_revision) is not int
            or not 0 <= request.expected_revision < MAX_REVISION
            or request.action not in ("handoff", "return")):
        return ControlPlan("invalid_request")
    if request != binding.confirmed_request:
        return ControlPlan("forbidden")
    if request.action == "handoff":
        if not _assignment(request.assignment):
            return ControlPlan("invalid_request")
        if request.assignment != binding.permitted_assignment:
            return ControlPlan("forbidden")
    elif request.assignment is not None:
        return ControlPlan("invalid_request")

    expected_id = control_operation_id(state.case, binding.actor_ref, request.expected_revision,
                                       request.action, request.assignment)
    if request.operation_id != expected_id:
        return ControlPlan("operation_conflict")

    if state.last_request and request.operation_id == state.last_request.operation_id:
        if request == state.last_request and binding.actor_ref == state.last_actor:
            return ControlPlan("already_applied")
        return ControlPlan("operation_conflict")
    if request.expected_revision != state.revision:
        return ControlPlan("revision_conflict")
    if request.assignment == state.assignment:
        return ControlPlan("no_change")
    return ControlPlan("transition_ready", replace(
        state, revision=state.revision + 1, assignment=request.assignment,
        last_request=request, last_actor=binding.actor_ref,
    ))


def check_autonomous_reply(thread, binding: ThreadBinding | None, state: ControlState | None,
                           prepared_revision: int) -> ReplyGate:
    """Use at the existing serialized outgoing-effect boundary with fresh state."""
    access = _access(thread, binding, state)
    if access != "ok":
        return access
    if state.assignment is not None:
        return "human_control"
    if type(prepared_revision) is not int or prepared_revision != state.revision:
        return "revision_conflict"
    return "use_existing_policy"
