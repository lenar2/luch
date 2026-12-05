from dataclasses import replace
import json
from time import time
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from home.app import core_inbox_bridge as bridge, kommo_read as crm, unified_inbox as inbox
from .test_core_batch_catalog import Batch
from .test_core_native_read import req
from .test_kommo_contact_list import HIDDEN, contact, page as contact_page
from .test_kommo_lead_list import lead
from .test_kommo_lead_notes import FILTERS as NOTE_FILTERS, NOTES_PATH, note, note_page
from .test_kommo_read import (A, ACCOUNT, AMO, B, CONTACT, CONTACT_PATH, HOME, HTTPResult, KOMMO,
                              LEAD, LEAD_PATH, NOW, TELEGRAM, TOKEN_A, TOKEN_B)


OPERATION = crm.LIST_CONTACT_LEADS
FOREIGN_URL = "https://foreign.example.test/api/v4/leads/5"


class KommoContactLeadsTest(unittest.TestCase):
    def setUp(self):
        self.bindings = {
            (A, HOME): crm.Binding(A, HOME, "kommo-a", 1, KOMMO, ACCOUNT, True, NOW + 60, TOKEN_A),
            (B, HOME): crm.Binding(B, HOME, "kommo-b", 1, AMO, ACCOUNT + 1, True, NOW + 60, TOKEN_B),
        }
        self.bindings[A, TELEGRAM] = replace(self.bindings[A, HOME], client=TELEGRAM)
        self.account_fields = {}
        self.contact_fields = {}
        self.lead_fields = {}
        self.links = [{"id": LEAD, "_links": {"self": {"href": FOREIGN_URL}}}]
        self.calls = []
        self.resolved = []
        socket = self.enterContext(patch("socket.socket", side_effect=AssertionError("network forbidden")))
        self.addCleanup(socket.assert_not_called)

    def resolve(self, subject, client, operation):
        self.resolved.append((subject, client, operation))
        return self.bindings.get((subject, client))

    def reference(self, entity_id, subject=A, client=HOME):
        binding = self.bindings[subject, client]
        connection = inbox._connection_ref(binding, "kommo", [binding.tenant_host, str(binding.account_id)])
        return {"provider": "kommo", "id": str(entity_id), "connection": connection}

    def contact_ref(self, subject=A, client=HOME):
        return {**self.reference(CONTACT, subject, client), "entity": "contact"}

    def provider(self, host, path, query, token):
        self.calls.append((host, path, query, token))
        tenant, account = {TOKEN_A: (KOMMO, ACCOUNT), TOKEN_B: (AMO, ACCOUNT + 1)}[token]
        self.assertEqual(host, tenant)
        if path == crm.ACCOUNT_PATH:
            self.assertEqual(query, {})
            return {"id": account, "subdomain": tenant.split(".", 1)[0], **self.account_fields}
        if path == crm.CONTACTS_PATH:
            self.assertEqual(query, {"order[id]": "asc", "page": 1, "limit": crm.DEFAULT_LIMIT,
                                     "query": "Покупатель"})
            return contact_page([contact(account)])
        if path == CONTACT_PATH:
            self.assertEqual(query, {"with": "leads"})
            return {**contact(account, _embedded={"leads": self.links}), **self.contact_fields}
        if path == NOTES_PATH:
            self.assertEqual(query, {**NOTE_FILTERS, "page": 1, "limit": crm.MAX_LEAD_NOTES})
            return note_page([note(account)])
        self.assertTrue(path.startswith(crm.LEADS_PATH + "/"))
        self.assertIn(query, ({}, {"with": "contacts"}))
        lead_id = int(path.rsplit("/", 1)[1])
        self.assertGreaterEqual(lead_id, LEAD)
        links = {"contacts": [{"id": CONTACT, "is_main": False}, {"id": CONTACT + 1, "is_main": True}]}
        return {**lead(account, id=lead_id, _embedded=links), **self.lead_fields.get(lead_id, {})}

    def call(self, operation, args, *, subject=A, client=HOME, get=None, resolve=None, now=lambda: NOW):
        return crm.execute(subject, client, operation, args, resolve=resolve or self.resolve,
                           get=get or self.provider, now=now)

    def list_deals(self, args=None, **options):
        return self.call(OPERATION, {"contact": self.contact_ref()} if args is None else args, **options)

    def paths(self):
        return [call[1] for call in self.calls]

    def test_selected_contact_yields_only_verified_deal_metadata(self):
        result = self.list_deals()
        self.assertEqual(result, {
            "provider": "kommo", "contact_ref": self.contact_ref(), "leads_truncated": False, "leads": [{
                "id": str(LEAD), "lead_ref": self.reference(LEAD), "name": "Запрос",
                "pipeline_id": "240", "status_id": "42", "responsible_user_id": "103", "updated_at": NOW,
            }],
        })
        self.assertEqual(self.calls, [(KOMMO, crm.ACCOUNT_PATH, {}, TOKEN_A),
                                      (KOMMO, CONTACT_PATH, {"with": "leads"}, TOKEN_A),
                                      (KOMMO, LEAD_PATH, {"with": "contacts"}, TOKEN_A)])
        self.assertEqual(self.resolved, [(A, HOME, OPERATION)] * 7)
        self.assertNotIn(HIDDEN, json.dumps(result))
        self.assertNotIn(FOREIGN_URL, json.dumps(result))

    def test_a23_customer_search_to_a27_deal_then_a26_notes_and_a19_contact(self):
        match = self.call(crm.LIST_CONTACTS, {"query": "Покупатель"})["contacts"][0]
        selected = self.list_deals({"contact": match["contact_ref"]})["leads"][0]["lead_ref"]
        notes = self.call(crm.LIST_LEAD_NOTES, {"lead": selected})
        self.assertEqual(notes["lead_ref"], selected)
        self.assertEqual(notes["notes"][0]["id"], str(note()["id"]))
        old_direction = self.call(crm.READ_CONTACT, {"lead": selected, "contact": match["contact_ref"]})
        self.assertEqual(old_direction["contact"]["id"], str(CONTACT))

    def test_amocrm_uses_only_exact_tenant_and_checked_numeric_paths(self):
        def open_get(request, timeout):
            url = urlsplit(request.full_url)
            self.assertEqual((url.scheme, url.netloc, url.fragment, timeout), ("https", AMO, "", 10))
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.get_header("Authorization"), "Bearer " + TOKEN_B)
            self.assertIsNone(request.data)
            query = {key: items[0] for key, items in parse_qs(url.query, strict_parsing=True).items()}
            return HTTPResult(json.dumps(self.provider(url.netloc, url.path, query, TOKEN_B)).encode())

        with patch.object(crm._OPENER, "open", side_effect=open_get) as opened:
            result = self.list_deals({"contact": self.contact_ref(B)}, subject=B, get=crm._get)
            self.assertEqual(result["leads"][0]["lead_ref"], self.reference(LEAD, B))
            self.assertEqual(self.paths(), [crm.ACCOUNT_PATH, CONTACT_PATH, LEAD_PATH])
            self.assertEqual(opened.call_count, 3)

    def test_empty_links_are_a_verified_empty_result(self):
        self.links.clear()
        self.assertEqual(self.list_deals(), {"provider": "kommo", "contact_ref": self.contact_ref(),
                                             "leads": [], "leads_truncated": False})
        self.assertEqual(self.paths(), [crm.ACCOUNT_PATH, CONTACT_PATH])

    def test_caps_fanout_and_name_with_an_explicit_truncation_signal(self):
        self.links = [{"id": LEAD + i} for i in range(100)]
        self.lead_fields[LEAD] = {"name": "Д" * 550}
        for limit in (None, 2):
            args = {"contact": self.contact_ref()}
            if limit is not None:
                args["limit"] = limit
            with self.subTest(limit=limit):
                self.calls.clear()
                count = limit or 5
                result = self.list_deals(args)
                self.assertEqual(len(result["leads"]), count)
                self.assertEqual(result["leads"][0]["name"], "Д" * 512)
                self.assertEqual(self.paths(), [crm.ACCOUNT_PATH, CONTACT_PATH] +
                                 [f"{crm.LEADS_PATH}/{LEAD + i}" for i in range(count)])
                self.assertTrue(result["leads_truncated"])

    def test_requires_typed_reference_and_rejects_unbounded_or_ambiguous_inputs(self):
        ref = self.contact_ref()
        for args in ({}, {"contact_id": CONTACT}, {"contact": ref, "page": 1}, {"contact": ref, "url": FOREIGN_URL}):
            with self.subTest(args=args), self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_arguments$"):
                self.list_deals(args)
        for value in (0, 6, True, "2", None):
            with self.subTest(limit=value), self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_contact_lead_limit$"):
                self.list_deals({"contact": ref, "limit": value})
        for value in (str(CONTACT), self.reference(LEAD), {**ref, "entity": "company"}, {**ref, "provider": "other"}):
            with self.subTest(contact=value), self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_contact_ref$"):
                self.list_deals({"contact": value})
        with self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_id$"):
            self.list_deals({"contact": {**ref, "id": "../leads/901"}})
        self.assertEqual(self.calls, [])
        self.assertEqual(self.resolved, [])

    def test_rejects_the_same_contact_id_from_another_client_subject_tenant_or_generation(self):
        args = {"contact": self.contact_ref()}
        for options in ({"subject": B}, {"client": TELEGRAM}):
            with self.subTest(options=options), self.assertRaisesRegex(crm.ProviderError, "^kommo_stale_contact_ref$"):
                self.list_deals(args, **options)
        original = self.bindings[A, HOME]
        for fields in ({"generation": 2}, {"tenant_host": AMO}, {"account_id": ACCOUNT + 1}):
            self.bindings[A, HOME] = replace(original, **fields)
            with self.subTest(fields=fields), self.assertRaisesRegex(crm.ProviderError, "^kommo_stale_contact_ref$"):
                self.list_deals(args)
        self.assertEqual(self.calls, [])

    def test_oauth_account_and_exact_contact_must_be_proved_before_any_deals(self):
        for fields, code in (({"id": ACCOUNT + 1}, "kommo_account_mismatch"),
                             ({"subdomain": "other"}, "kommo_tenant_mismatch")):
            self.account_fields = fields
            self.calls.clear()
            with self.subTest(fields=fields), self.assertRaisesRegex(crm.ProviderError, f"^{code}$"):
                self.list_deals()
            self.assertEqual(self.paths(), [crm.ACCOUNT_PATH])
        self.account_fields = {}
        for fields, code in (({"account_id": ACCOUNT + 1}, "kommo_account_mismatch"),
                             ({"id": CONTACT + 1}, "kommo_record_unavailable"),
                             ({"is_deleted": True}, "kommo_record_unavailable")):
            self.contact_fields = fields
            self.calls.clear()
            with self.subTest(fields=fields), self.assertRaisesRegex(crm.ProviderError, f"^{code}$"):
                self.list_deals()
            self.assertEqual(self.paths(), [crm.ACCOUNT_PATH, CONTACT_PATH])

    def test_rejects_malformed_and_duplicate_forward_references_before_fanout(self):
        for rows in (None, [{"id": LEAD}, {"id": str(LEAD)}], [{"id": LEAD}, {"id": FOREIGN_URL}]):
            self.links = rows
            self.calls.clear()
            with self.subTest(rows=rows), self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_relationships$"):
                self.list_deals()
            self.assertEqual(self.paths(), [crm.ACCOUNT_PATH, CONTACT_PATH])

    def test_foreign_wrong_or_unlinked_deal_discards_the_entire_result(self):
        self.links = [{"id": LEAD}, {"id": LEAD + 1}]
        invalid = (
            ({"account_id": ACCOUNT + 1}, "kommo_account_mismatch"),
            ({"id": LEAD}, "kommo_record_unavailable"),
            ({"is_deleted": True}, "kommo_record_unavailable"),
            ({"_embedded": {"contacts": [{"id": CONTACT + 1}]}}, "kommo_contact_not_linked"),
            ({"_embedded": {}}, "kommo_contact_not_linked"),
            ({"_embedded": {"contacts": [{"id": CONTACT}, {"id": str(CONTACT)}]}}, "kommo_invalid_relationships"),
        )
        for fields, code in invalid:
            self.lead_fields[LEAD + 1] = fields
            with self.subTest(fields=fields), self.assertRaisesRegex(crm.ProviderError, f"^{code}$"):
                self.list_deals()

    def test_grant_revocation_before_or_after_any_get_and_remap_discard_results(self):
        self.links = [{"id": LEAD}, {"id": LEAD + 1}]
        for stop in range(1, 10):
            self.calls.clear()
            self.resolved.clear()

            def revoke(subject, client, operation):
                binding = self.resolve(subject, client, operation)
                return None if len(self.resolved) == stop else binding

            with self.subTest(stop=stop), self.assertRaisesRegex(crm.ProviderError, "^kommo_not_authorized$"):
                self.list_deals(resolve=revoke)
            self.assertEqual(len(self.calls), (stop - 1) // 2)
        self.calls.clear()

        def remap_after_last_get(subject, client, operation):
            binding = self.resolve(subject, client, operation)
            return replace(binding, generation=binding.generation + 1) if len(self.calls) == 4 else binding

        with self.assertRaisesRegex(crm.ProviderError, "^kommo_authority_changed$"):
            self.list_deals(resolve=remap_after_last_get)
        self.assertEqual(len(self.calls), 4)

    def test_contact_response_is_bounded_before_following_links(self):
        account = HTTPResult(json.dumps({"id": ACCOUNT, "subdomain": KOMMO.split(".")[0]}).encode())
        with patch.object(crm._OPENER, "open", side_effect=[account, HTTPResult(b" " * (crm.MAX_BODY + 1))]) as opened:
            with self.assertRaisesRegex(crm.ProviderError, "^kommo_response_too_large$"):
                self.list_deals(get=crm._get)
            self.assertEqual(opened.call_count, 2)

    def test_r5_batch_and_dispatch_require_exact_operation_resource_and_client(self):
        principal = {"subject": A, "client": TELEGRAM, "session": "fixture",
                     "resource": "https://api.lenarsalimov.ru/luch/mcp"}
        other_port = {**principal, "resource": "https://api.lenarsalimov.ru/luch/core/mcp"}
        binding = replace(self.bindings[A, TELEGRAM], expires_at=int(time()) + 600)
        authority = Batch([OPERATION])
        authority.grant(principal, crm.LIST_CONTACTS, binding)
        args = {"contact": self.contact_ref(client=TELEGRAM)}
        command = req(OPERATION, args, p=principal)
        catalog = req("__catalog", p=principal)
        account = {"id": ACCOUNT, "subdomain": KOMMO.split(".")[0]}
        records = [account, contact(), lead(_embedded={"contacts": [{"id": CONTACT}]})]
        replies = [HTTPResult(json.dumps(record).encode()) for record in records]
        with patch.object(crm._OPENER, "open", side_effect=replies) as opened:
            self.assertEqual(bridge.dispatch(command, authority), {"ok": False, "error": "provider_not_authorized"})
            self.assertEqual(bridge.dispatch(catalog, authority)["result"]["granted_tools"], [])
            authority.grant(principal, OPERATION, replace(binding, client=HOME))
            self.assertEqual(bridge.dispatch(catalog, authority)["result"]["granted_tools"], [])
            authority.grant(principal, OPERATION, binding)
            self.assertEqual(bridge.dispatch(catalog, authority)["result"]["granted_tools"], [OPERATION])
            self.assertEqual(bridge.dispatch(req(OPERATION, args, p=other_port), authority),
                             {"ok": False, "error": "provider_not_authorized"})
            opened.assert_not_called()
            authority.calls.clear()
            result = bridge.dispatch(command, authority)
            self.assertTrue(result["ok"])
            self.assertEqual(result["result"]["leads"][0]["lead_ref"], self.reference(LEAD, client=TELEGRAM))
            self.assertEqual(opened.call_count, 3)
        self.assertEqual(authority.calls, [(principal, OPERATION)] * 9)


if __name__ == "__main__":
    unittest.main(verbosity=2)
