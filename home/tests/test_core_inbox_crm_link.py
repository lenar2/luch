"""Offline composition tests on the existing Inbox and Kommo dispatch."""
from functools import partial
import unittest
from unittest.mock import patch

from home.app import avito_inbox as avito, core_inbox_bridge as bridge
from home.app import core_inbox_crm_link as link, kommo_read as kommo
from home.app import unified_inbox as inbox


PUBLIC = "https://api.lenarsalimov.ru/luch/mcp"
PROTECTED = "https://api.lenarsalimov.ru/luch/core/mcp"
HOME = dict(subject="account-a", client="home", session="home-session", resource=PROTECTED)
TELEGRAM = dict(subject="account-a", client="telegram", session="tg-session", resource=PUBLIC)
OTHER = dict(subject="account-b", client="home", session="other-session", resource=PROTECTED)
HOST = "fixture.kommo.com"
CRM_ACCOUNT = "82"
CONTACT = "104"
LEADS = ("901", "902", "903", "904", "905", "906")
THREAD = "fixture-thread"


class FixtureAuthority:
    def __init__(self):
        self.bindings = {}
        self.denied = set()
        for principal in (HOME, TELEGRAM, OTHER):
            p = self.key(principal)
            subject, client = p[:2]
            av = avito.Binding(subject, client, "avito-fixture", 1, "123",
                                frozenset({avito.READ_SCOPE}), "fixture-avito")
            crm = kommo.Binding(subject, client, "crm-fixture", 1, HOST, CRM_ACCOUNT,
                                True, 4_102_444_800, "fixture-kommo")
            self.bindings[p] = av, crm

    @staticmethod
    def key(principal):
        return tuple(principal[k] for k in ("subject", "client", "session", "resource"))

    def authorize(self, principal, operation):
        key = self.key(principal)
        return (key in self.bindings and (key, operation) not in self.denied
                and operation in {inbox.HISTORY, kommo.LIST_CONTACT_LEADS, kommo.READ_CONTACT})

    def resolve(self, principal, operation):
        fixtures = self.bindings[self.key(principal)]
        return fixtures[0] if operation == avito.READ_CHAT else fixtures[1]

    def dispatch_once(self, *args):
        raise AssertionError("preview attempted a write")


class InboxCrmLinkTest(unittest.TestCase):
    def setUp(self):
        self.authority = FixtureAuthority()
        self.calls = []
        self.leads = LEADS
        self.reciprocal = True
        self.account = CRM_ACCOUNT
        self.revoke_inbox_in_crm = False
        self.enterContext(patch("socket.socket", side_effect=AssertionError("network forbidden")))
        self.enterContext(patch.object(bridge, "dispatch", partial(
            bridge.dispatch, avito_get=self.avito_get)))
        self.enterContext(patch.object(kommo, "execute", partial(
            kommo.execute, get=self.kommo_get)))

    def refs(self, principal, lead_id=LEADS[-1]):
        av, crm = self.authority.bindings[self.authority.key(principal)]
        thread = dict(provider="avito", id=THREAD, parent_cursor=None, parent_limit=None,
                      connection=inbox._connection_ref(av, "avito", av.avito_user_id))
        connection = inbox._connection_ref(crm, kommo.PROVIDER, [HOST, CRM_ACCOUNT])
        lead = dict(provider=kommo.PROVIDER, id=lead_id, connection=connection)
        contact = {**lead, "id": CONTACT, "entity": "contact"}
        return thread, contact, lead

    def avito_get(self, path, query, token):
        self.assertEqual(token, "fixture-avito")
        self.calls.append(path)
        if path == f"/messenger/v2/accounts/123/chats/{THREAD}":
            return {"id": THREAD}
        if path == f"/messenger/v3/accounts/123/chats/{THREAD}/messages/":
            self.assertEqual(query, {"limit": 1, "offset": 0})
            return [{"id": "message-1", "content": {"text": "never return my message"}}]
        self.fail(f"unexpected Inbox read {path}")

    def kommo_get(self, host, path, query, token):
        self.assertEqual((host, token), (HOST, "fixture-kommo"))
        self.calls.append(path)
        if self.revoke_inbox_in_crm:
            self.authority.denied.add((self.authority.key(HOME), inbox.HISTORY))
        if path == kommo.ACCOUNT_PATH:
            return {"id": CRM_ACCOUNT, "subdomain": "fixture"}
        if path == f"{kommo.CONTACTS_PATH}/{CONTACT}":
            self.assertEqual(query, {"with": "leads"})
            return {"id": CONTACT, "account_id": self.account,
                    "_embedded": {"leads": [{"id": lead} for lead in self.leads]}}
        lead = path.rsplit("/", 1)[-1]
        if path == f"{kommo.LEADS_PATH}/{lead}" and lead in LEADS:
            self.assertEqual(query, {"with": "contacts"})
            contacts = [{"id": CONTACT}] if self.reciprocal else [{"id": "1"}]
            return {"id": lead, "account_id": CRM_ACCOUNT, "_embedded": {"contacts": contacts}}
        self.fail(f"unexpected Kommo read {path}")

    def test_explicit_choice_readback_on_both_core_resources(self):
        for principal in (HOME, TELEGRAM):
            with self.subTest(resource=principal["resource"]):
                thread, contact, lead = self.refs(principal)
                self.calls.clear()
                result = link.preview(principal, thread, contact, lead, self.authority)
                self.assertEqual(result, {"status": "ready_for_confirmation", "thread": thread,
                                          "contact_ref": contact, "lead_ref": lead})
                self.assertEqual(self.calls, [
                    f"/messenger/v2/accounts/123/chats/{THREAD}",
                    f"/messenger/v3/accounts/123/chats/{THREAD}/messages/",
                    kommo.ACCOUNT_PATH, f"{kommo.LEADS_PATH}/{lead['id']}",
                    f"{kommo.CONTACTS_PATH}/{CONTACT}",
                ])

    def test_multiple_candidates_are_bounded_and_need_explicit_choice(self):
        thread, contact, _ = self.refs(HOME)
        result = link.preview(HOME, thread, contact, None, self.authority)
        self.assertEqual(result["status"], "selection_required")
        self.assertEqual([x["id"] for x in result["lead_refs"]], list(LEADS[:kommo.MAX_CONTACT_LEADS]))
        self.assertTrue(result["leads_truncated"])
        self.assertNotIn("lead_ref", result)

    def test_wrong_account_or_client_does_not_read(self):
        for principal in (OTHER, TELEGRAM):
            self.assertEqual(link.preview(principal, *self.refs(HOME), self.authority),
                             {"status": "unavailable", "reason": "inbox_stale_thread"})
        self.assertEqual(self.calls, [])

    def test_wrong_crm_reference_does_not_read(self):
        thread, _, _ = self.refs(HOME)
        _, contact, lead = self.refs(OTHER)
        self.assertEqual(link.preview(HOME, thread, contact, lead, self.authority),
                         {"status": "unavailable", "reason": "kommo_stale_contact_ref"})
        self.assertEqual(self.calls, [])

    def test_unavailable_grant_is_not_configured_without_provider_io(self):
        self.authority.denied.add((self.authority.key(HOME), kommo.READ_CONTACT))
        for authority in (None, self.authority):
            self.assertEqual(link.preview(HOME, *self.refs(HOME), authority),
                             {"status": "not_configured"})
        self.assertEqual(self.calls, [])

    def test_inbox_revocation_during_second_read_withholds_link(self):
        self.revoke_inbox_in_crm = True
        self.assertEqual(link.preview(HOME, *self.refs(HOME), self.authority),
                         {"status": "not_configured"})
        self.assertIn(kommo.ACCOUNT_PATH, self.calls)

    def test_exact_choice_requires_reciprocal_relationship(self):
        self.reciprocal = False
        self.assertEqual(link.preview(HOME, *self.refs(HOME), self.authority),
                         {"status": "relationship_not_found"})

    def test_mixed_crm_provider_accounts_never_produce_a_link(self):
        self.account = "99"
        self.assertEqual(link.preview(HOME, *self.refs(HOME), self.authority),
                         {"status": "unavailable", "reason": "kommo_account_mismatch"})
