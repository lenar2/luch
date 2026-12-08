"""Synthetic F234 composition at the existing Inbox case-owner boundary."""

import unittest
from dataclasses import replace
from unittest.mock import patch

from home.app import avito_inbox, core_inbox_control as control, unified_inbox as inbox


class CaseOwnerFixture:
    """Stand-in for the actual case owner and its revision comparison."""

    def __init__(self, case):
        self.state = control.ControlState(case, revision=8)
        self.writes = 0

    def apply(self, reference, grant, request):
        confirmed = None if grant is None else replace(grant, confirmed_request=request)
        plan = control.plan_control(reference, confirmed, self.state, request)
        if plan.replacement is not None:
            assert self.state.revision == request.expected_revision
            self.state = plan.replacement
            self.writes += 1
        return plan.status, control.read_control(reference, grant, self.state)


def reference(account, client, generation=1):
    binding = avito_inbox.Binding(
        account, client, "fixture-connection", generation, "123",
        frozenset({avito_inbox.READ_SCOPE}), "fixture-token",
    )
    return {
        "provider": "avito", "id": "thread-7",
        "connection": inbox._connection_ref(binding, "avito", binding.avito_user_id),
        "parent_cursor": None, "parent_limit": None,
    }


def grant(case, ref, actor, *, manage=False, assignment=None):
    scope = (ref["provider"], ref["id"], ref["connection"])
    return control.ThreadBinding(case, scope, actor, manage, assignment)


def request(case, actor, revision, action, assignment=None):
    operation = control.control_operation_id(case, actor, revision, action, assignment)
    return control.ControlRequest(operation, revision, action, assignment)


class InboxControlTest(unittest.TestCase):
    def setUp(self):
        socket = self.enterContext(patch("socket.socket", side_effect=AssertionError("network forbidden")))
        self.addCleanup(socket.assert_not_called)
        self.case = control.CaseKey("account-a", "existing-case-thread")
        self.store = CaseOwnerFixture(self.case)
        self.home = reference("account-a", "home")
        self.telegram = reference("account-a", "telegram")
        self.assignment = control.Assignment("authorized-member", "existing-handoff-draft")
        self.manager = grant(self.case, self.home, "manager", manage=True, assignment=self.assignment)
        self.member = grant(self.case, self.telegram, "authorized-member", manage=True)
        self.handoff = request(self.case, self.manager.actor_ref, 8, "handoff", self.assignment)
        self.return_request = request(self.case, self.member.actor_ref, 9, "return")

    def test_explicit_handoff_and_return_share_state_across_surfaces(self):
        self.assertNotEqual(self.home["connection"], self.telegram["connection"])
        status, current = self.store.apply(self.home, self.manager, self.handoff)
        self.assertEqual(status, "transition_ready")
        self.assertEqual(current.current, {
            "conversation_ref": "existing-case-thread", "revision": 9, "mode": "human",
            "assignee_ref": "authorized-member", "context_ref": "existing-handoff-draft",
        })
        other_surface = control.read_control(self.telegram, self.member, self.store.state)
        self.assertEqual(other_surface, current)
        status, returned = self.store.apply(self.telegram, self.member, self.return_request)
        self.assertEqual(status, "transition_ready")
        self.assertEqual(returned.current["mode"], "automation")
        self.assertEqual(returned.current["revision"], 10)
        self.assertIsNone(returned.current["assignee_ref"])
        self.assertIsNone(returned.current["context_ref"])
        self.assertEqual(self.store.writes, 2)

    def test_automatic_reply_is_held_even_if_it_started_before_handoff(self):
        self.assertEqual(control.check_autonomous_reply(self.home, self.manager, self.store.state, 8),
                         "use_existing_policy")
        self.store.apply(self.home, self.manager, self.handoff)
        for revision in (8, 9):
            self.assertEqual(control.check_autonomous_reply(self.telegram, self.member, self.store.state, revision),
                             "human_control")
        self.store.apply(self.telegram, self.member, self.return_request)
        self.assertEqual(control.check_autonomous_reply(self.home, self.manager, self.store.state, 8),
                         "revision_conflict")
        self.assertEqual(control.check_autonomous_reply(self.home, self.manager, self.store.state, 10),
                         "use_existing_policy")

    def test_duplicate_and_old_operations_do_not_reassign(self):
        first = self.store.apply(self.home, self.manager, self.handoff)[1]
        duplicate = self.store.apply(self.home, self.manager, self.handoff)
        self.assertEqual(duplicate, ("already_applied", first))
        self.assertEqual(self.store.writes, 1)
        conflicting = replace(self.handoff, action="return", assignment=None)
        self.assertEqual(self.store.apply(self.home, self.manager, conflicting)[0], "operation_conflict")
        returned = self.store.apply(self.telegram, self.member, self.return_request)[1]
        self.assertEqual(self.store.apply(self.telegram, self.member, self.return_request),
                         ("already_applied", returned))
        self.assertEqual(self.store.apply(self.home, self.manager, self.handoff),
                         ("revision_conflict", returned))
        self.assertEqual(self.store.writes, 2)

    def test_old_id_cannot_be_reconfirmed_at_a_later_revision(self):
        self.store.apply(self.home, self.manager, self.handoff)
        self.store.apply(self.telegram, self.member, self.return_request)
        rebased = replace(self.handoff, expected_revision=10)
        status, current = self.store.apply(self.home, self.manager, rebased)
        self.assertEqual(status, "operation_conflict")
        self.assertEqual(current.current["mode"], "automation")
        self.assertEqual(current.current["revision"], 10)
        self.assertEqual(self.store.writes, 2)

        fresh = request(self.case, self.manager.actor_ref, 10, "handoff", self.assignment)
        self.assertNotEqual(fresh.operation_id, self.handoff.operation_id)
        self.assertEqual(self.store.apply(self.home, self.manager, fresh)[0], "transition_ready")
        self.assertEqual(self.store.writes, 3)

    def test_operation_id_is_pinned_to_account_actor_request_and_revision(self):
        # Every changed tuple is internally authorized for its own case and
        # action. The old ID itself must deny it, even with no previous write.
        foreign_ref = reference("account-b", "home")
        foreign_case = control.CaseKey("account-b", self.case.conversation_ref)
        foreign = grant(foreign_case, foreign_ref, self.manager.actor_ref,
                        manage=True, assignment=self.assignment)
        new_target = replace(self.assignment, context_ref="different-authorized-draft")
        cases = [
            (foreign_ref, foreign, self.handoff),
            (self.home, replace(self.manager, actor_ref="other-manager"), self.handoff),
            (self.home, replace(self.manager, permitted_assignment=new_target),
             replace(self.handoff, assignment=new_target)),
            (self.home, self.manager, replace(self.handoff, action="return", assignment=None)),
            (self.home, self.manager, replace(self.handoff, expected_revision=9)),
        ]
        for selected, binding, incoming in cases:
            with self.subTest(case=binding.case, actor=binding.actor_ref, incoming=incoming):
                store = CaseOwnerFixture(binding.case)
                store.state = replace(store.state, revision=incoming.expected_revision)
                status, _ = store.apply(selected, binding, incoming)
                self.assertEqual(status, "operation_conflict")
                self.assertEqual(store.writes, 0)

    def test_same_verified_actor_can_retry_from_the_other_surface(self):
        first = self.store.apply(self.home, self.manager, self.handoff)[1]
        telegram_manager = grant(self.case, self.telegram, self.manager.actor_ref,
                                 manage=True, assignment=self.assignment)
        self.assertEqual(self.store.apply(self.telegram, telegram_manager, self.handoff),
                         ("already_applied", first))
        self.assertEqual(self.store.writes, 1)

    def test_competing_changes_require_current_case_revision(self):
        competing_assignment = control.Assignment("another-authorized-member", "existing-handoff-draft")
        manager = replace(self.manager, permitted_assignment=competing_assignment)
        other = request(self.case, manager.actor_ref, 8, "handoff", competing_assignment)
        self.store.apply(self.home, self.manager, self.handoff)
        status, current = self.store.apply(self.home, manager, other)
        self.assertEqual(status, "revision_conflict")
        self.assertEqual(current.current["assignee_ref"], self.assignment.member_ref)
        self.assertEqual(self.store.writes, 1)

    def test_foreign_account_and_stale_surface_reference_are_rejected(self):
        foreign_ref = reference("account-b", "home")
        foreign_case = control.CaseKey("account-b", self.case.conversation_ref)
        foreign = grant(foreign_case, foreign_ref, "other-manager", manage=True, assignment=self.assignment)
        for ref, binding in ((foreign_ref, foreign), (self.telegram, self.manager),
                             (reference("account-a", "home", generation=2), self.manager)):
            status, current = self.store.apply(ref, binding, self.handoff)
            self.assertEqual(status, "forbidden")
            self.assertEqual(current, ("forbidden", None))
        self.assertEqual(self.store.writes, 0)

    def test_unverified_recipient_context_and_revoked_grants_fail_closed(self):
        self.assertEqual(self.store.apply(self.home, replace(self.manager, can_manage=False), self.handoff)[0],
                         "forbidden")
        for value in (control.Assignment("unverified-member", self.assignment.context_ref),
                      control.Assignment(self.assignment.member_ref, "another-case-draft")):
            request = replace(self.handoff, assignment=value)
            self.assertEqual(self.store.apply(self.home, self.manager, request)[0], "forbidden")
        self.assertEqual(self.store.writes, 0)
        self.store.apply(self.home, self.manager, self.handoff)
        self.assertEqual(control.read_control(self.telegram, None, self.store.state),
                         ("not_configured", None))
        self.assertEqual(control.check_autonomous_reply(self.telegram, None, self.store.state, 9),
                         "not_configured")
        self.assertEqual(self.store.apply(self.home, replace(self.manager, permitted_assignment=None),
                                          self.handoff)[0], "forbidden")
        self.assertEqual(self.store.writes, 1)

    def test_planning_requires_the_exact_explicit_action(self):
        for binding in (self.manager, replace(self.manager, confirmed_request=self.return_request)):
            self.assertEqual(control.plan_control(self.home, binding, self.store.state, self.handoff),
                             ("forbidden", None))
        self.assertEqual(self.store.writes, 0)

    def test_no_authoritative_state_or_binding_returns_not_configured(self):
        for binding, state in ((self.manager, None), (None, self.store.state)):
            self.assertEqual(control.plan_control(self.home, binding, state, self.handoff),
                             ("not_configured", None))
            self.assertEqual(control.check_autonomous_reply(self.home, binding, state, 8), "not_configured")
            self.assertEqual(control.read_control(self.home, binding, state), ("not_configured", None))


if __name__ == "__main__":
    unittest.main()
