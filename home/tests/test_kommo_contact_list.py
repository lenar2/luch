from dataclasses import replace
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from home.app import kommo_read as crm, unified_inbox as inbox
from .test_kommo_lead_list import lead, page as lead_page
from .test_kommo_read import (A, ACCOUNT, AMO, B, CONTACT, CONTACT_PATH, HOME, HTTPResult, KOMMO,
                              LEAD, LEAD_PATH, NOW, TELEGRAM, TOKEN_A, TOKEN_B)


HIDDEN = "fixture-provider-hidden-field"


def contact(account_id=ACCOUNT, **changes):
    return {"id": CONTACT, "name": "Покупатель", "updated_at": NOW, "account_id": account_id,
            "first_name": HIDDEN, "last_name": HIDDEN, "responsible_user_id": 987,
            "phone": HIDDEN, "email": HIDDEN, "custom_fields_values": [{"value": HIDDEN}],
            "_links": {"self": {"href": HIDDEN}}, "_embedded": {"leads": [{"id": LEAD}]}, **changes}


def page(rows, *, number=1, next_href=None):
    links = {} if next_href is None else {"next": {"href": next_href}}
    return {"_page": number, "_links": links, "_embedded": {"contacts": rows}}


class KommoContactListTest(unittest.TestCase):
    def setUp(self):
        self.bindings = {
            (A, HOME): crm.Binding(A, HOME, "kommo-a", 1, KOMMO, ACCOUNT, True, NOW + 60, TOKEN_A),
            (B, HOME): crm.Binding(B, HOME, "kommo-b", 1, AMO, ACCOUNT + 1, True, NOW + 60, TOKEN_B),
        }
        self.bindings[A, TELEGRAM] = replace(self.bindings[A, HOME], client=TELEGRAM)
        self.pages = {}
        self.account_fields = {}
        self.forward = [{"id": CONTACT}]
        self.reverse = [{"id": LEAD}]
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

    def provider(self, host, path, query, token):
        self.calls.append((host, path, query, token))
        tenant, account_id = {TOKEN_A: (KOMMO, ACCOUNT), TOKEN_B: (AMO, ACCOUNT + 1)}[token]
        self.assertEqual(host, tenant)
        if path == crm.ACCOUNT_PATH:
            self.assertEqual(query, {})
            return {"id": account_id, "subdomain": tenant.split(".", 1)[0], **self.account_fields}
        if path == crm.CONTACTS_PATH:
            number = query["page"]
            return self.pages.get(number, page([contact(account_id)], number=number))
        if path == crm.LEADS_PATH:
            return lead_page([lead(account_id)], number=query["page"])
        if path == LEAD_PATH:
            self.assertEqual(query, {"with": "contacts"})
            return lead(account_id, _embedded={"contacts": self.forward})
        self.assertEqual(path, CONTACT_PATH)
        self.assertEqual(query, {"with": "leads"})
        return contact(account_id, _embedded={"leads": self.reverse})

    def call(self, operation, args, *, subject=A, client=HOME, get=None, resolve=None, now=lambda: NOW):
        return crm.execute(subject, client, operation, args, resolve=resolve or self.resolve,
                           get=get or self.provider, now=now)

    def list_contacts(self, args=None, **options):
        return self.call(crm.LIST_CONTACTS, {} if args is None else args, **options)

    def test_default_list_proves_binding_and_keeps_only_discovery_metadata(self):
        result = self.list_contacts()
        self.assertEqual(result, {"provider": "kommo", "page": 1, "limit": 20, "has_more": False, "next_page": None,
                                  "contacts": [{"id": str(CONTACT), "name": "Покупатель", "updated_at": NOW,
                                                "contact_ref": {**self.reference(CONTACT), "entity": "contact"}}]})
        self.assertEqual(self.calls, [(KOMMO, crm.ACCOUNT_PATH, {}, TOKEN_A),
                                      (KOMMO, crm.CONTACTS_PATH, {"order[id]": "asc", "page": 1, "limit": 20}, TOKEN_A)])
        self.assertEqual(self.resolved, [(A, HOME, crm.LIST_CONTACTS)] * 5)

    def test_a22_lead_and_a23_contact_refs_work_with_a19_relationship_read(self):
        selected_lead = self.call(crm.LIST_LEADS, {})["leads"][0]["lead_ref"]
        selected_contact = self.list_contacts()["contacts"][0]["contact_ref"]
        read = self.call(crm.READ_CONTACT, {"lead": selected_lead, "contact": selected_contact})
        legacy = self.call(crm.READ_CONTACT, {"lead": selected_lead, "contact_id": selected_contact["id"]})
        self.assertEqual(read, legacy)
        self.assertEqual(read["lead_ref"], selected_lead)
        self.assertEqual(read["contact"]["id"], str(CONTACT))
        self.assertNotIn(HIDDEN, json.dumps(read))

    def test_contact_ref_does_not_replace_forward_and_reverse_relationship_checks(self):
        ref = self.list_contacts()["contacts"][0]["contact_ref"]
        args = {"lead": self.reference(LEAD), "contact": ref}
        self.calls.clear()
        self.forward = []
        with self.assertRaisesRegex(crm.ProviderError, "^kommo_contact_not_linked$"):
            self.call(crm.READ_CONTACT, args)
        self.assertEqual([path for _, path, _, _ in self.calls], [crm.ACCOUNT_PATH, LEAD_PATH])
        self.forward = [{"id": CONTACT}]
        self.reverse = [{"id": LEAD + 1}]
        with self.assertRaisesRegex(crm.ProviderError, "^kommo_contact_not_linked$"):
            self.call(crm.READ_CONTACT, args)
        self.assertEqual(self.calls[-1][1], CONTACT_PATH)

    def test_other_account_client_and_generation_cannot_reuse_contact_ref(self):
        selected = self.list_contacts()["contacts"][0]["contact_ref"]
        same_id = self.list_contacts(subject=B)["contacts"][0]["contact_ref"]
        self.assertEqual(selected["id"], same_id["id"])
        self.assertNotEqual(selected["connection"], same_id["connection"])
        self.calls.clear()
        for subject, client in ((B, HOME), (A, TELEGRAM)):
            args = {"lead": self.reference(LEAD, subject, client), "contact": selected}
            with self.subTest(subject=subject, client=client), self.assertRaisesRegex(crm.ProviderError, "^kommo_stale_contact_ref$"):
                self.call(crm.READ_CONTACT, args, subject=subject, client=client)
        newer = replace(self.bindings[A, HOME], generation=2)
        self.bindings[A, HOME] = newer
        with self.assertRaisesRegex(crm.ProviderError, "^kommo_stale_contact_ref$"):
            self.call(crm.READ_CONTACT, {"lead": self.reference(LEAD), "contact": selected})
        self.assertEqual(self.calls, [])

    def test_contact_selector_is_typed_and_mutually_exclusive_with_legacy_id(self):
        raw = {**self.reference(CONTACT), "entity": "contact"}
        for ref, error in ((self.reference(CONTACT), "kommo_invalid_contact_ref"),
                           ({**raw, "entity": "lead"}, "kommo_invalid_contact_ref"),
                           ({**raw, "url": "https://bad.invalid"}, "kommo_invalid_contact_ref"),
                           ({**raw, "id": "../other"}, "kommo_invalid_id")):
            with self.subTest(ref=ref), self.assertRaisesRegex(crm.ProviderError, f"^{error}$"):
                self.call(crm.READ_CONTACT, {"lead": self.reference(LEAD), "contact": ref})
        with self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_arguments$"):
            self.call(crm.READ_CONTACT, {"lead": self.reference(LEAD), "contact": raw, "contact_id": str(CONTACT)})
        self.assertEqual(self.resolved, [])
        self.assertEqual(self.calls, [])

    def test_search_is_one_encoded_parameter_and_pages_stay_on_exact_https_origin(self):
        query = "Покупатель &page=900#?"
        foreign = "https://foreign.example.test/api/v4/contacts?page=900"
        self.pages[1] = page([contact(ACCOUNT + 1)], next_href=foreign)
        self.pages[2] = page([contact(ACCOUNT + 1, id=CONTACT + 1)], number=2)

        def open_get(request, timeout):
            url = urlsplit(request.full_url)
            self.assertEqual((url.scheme, url.netloc, url.fragment, timeout), ("https", AMO, "", 10))
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.get_header("Authorization"), "Bearer " + TOKEN_B)
            self.assertIsNone(request.data)
            params = parse_qs(url.query, strict_parsing=True)
            if url.path == crm.CONTACTS_PATH:
                self.assertEqual(params, {"order[id]": ["asc"], "query": [query], "limit": ["1"], "page": params["page"]})
                self.assertEqual(len(params["page"]), 1)
            values = {key: int(items[0]) if key in ("page", "limit") else items[0] for key, items in params.items()}
            return HTTPResult(json.dumps(self.provider(url.netloc, url.path, values, TOKEN_B)).encode())

        with patch.object(crm._OPENER, "open", side_effect=open_get) as opened:
            first = self.list_contacts({"query": f" {query} ", "limit": 1}, subject=B, get=crm._get)
            second = self.list_contacts({"query": query, "page": first["next_page"], "limit": 1}, subject=B, get=crm._get)
        self.assertEqual(opened.call_count, 4)
        self.assertEqual([query["page"] for _, path, query, _ in self.calls if path == crm.CONTACTS_PATH], [1, 2])
        self.assertTrue(first["has_more"])
        self.assertIsNone(second["next_page"])
        self.assertEqual(second["contacts"][0]["id"], str(CONTACT + 1))
        self.assertNotIn(foreign, json.dumps(first))
        self.assertNotIn("query", first)

    def test_mixed_foreign_or_unproven_row_account_discards_all_results(self):
        no_account = contact(id=CONTACT + 1)
        del no_account["account_id"]
        for bad in (contact(ACCOUNT + 1, id=CONTACT + 1), contact(True, id=CONTACT + 1), no_account):
            self.pages[1] = page([contact(), bad])
            with self.subTest(row=bad), self.assertRaisesRegex(crm.ProviderError, "^kommo_account_mismatch$"):
                self.list_contacts()

    def test_wrong_reported_account_or_tenant_stops_before_contact_list(self):
        for fields, code in (({"id": ACCOUNT + 1}, "kommo_account_mismatch"),
                             ({"subdomain": "wrong"}, "kommo_tenant_mismatch")):
            self.account_fields = fields
            self.calls.clear()
            with self.subTest(fields=fields), self.assertRaisesRegex(crm.ProviderError, f"^{code}$"):
                self.list_contacts()
            self.assertEqual(self.calls, [(KOMMO, crm.ACCOUNT_PATH, {}, TOKEN_A)])
        self.calls.clear()
        self.bindings[A, HOME] = replace(self.bindings[A, HOME], tenant_host=KOMMO + ".example.test")
        with self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_tenant$"):
            self.list_contacts()
        self.assertEqual(self.calls, [])

    def test_shape_bounds_duplicate_ids_and_wrong_page_are_errors(self):
        for response, limit in ((page([contact(), contact(id=CONTACT + 1)]), 1), (page([contact()], number=2), 20),
                                (page([contact(), contact(id=str(CONTACT))]), 20), ({"_embedded": {}}, 20),
                                (page([contact(id="../1")]), 20), ({**page([contact()]), "_links": {"next": {}}}, 20)):
            self.pages[1] = response
            with self.subTest(response=response), self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_contact_page$"):
                self.list_contacts({"limit": limit})
        self.pages[1] = page([contact(is_deleted=True)])
        with self.assertRaisesRegex(crm.ProviderError, "^kommo_record_unavailable$"):
            self.list_contacts()

    def test_rejects_bad_query_pages_and_provider_inputs_before_resolving(self):
        for value in ("", "  ", "line\n", "\ud800", "x" * (crm.MAX_QUERY + 1), 42, False, None):
            with self.subTest(value=value), self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_contact_query$"):
                self.list_contacts({"query": value})
        for args in ({"page": 0}, {"page": True}, {"page": crm.MAX_PAGE + 1}, {"page": "1"},
                     {"limit": 0}, {"limit": False}, {"limit": crm.MAX_LIMIT + 1}):
            with self.subTest(args=args), self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_pagination$"):
                self.list_contacts(args)
        for args in ({"url": "https://foreign.test/"}, {"cursor": "bad"}, {"with": "leads"}, {"token": TOKEN_B}):
            with self.subTest(args=args), self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_arguments$"):
                self.list_contacts(args)
        self.assertEqual(self.resolved, [])
        self.assertEqual(self.calls, [])

    def test_maximum_page_text_and_identifier_preserve_exact_limits(self):
        self.pages[crm.MAX_PAGE] = page([contact(id=crm.MAX_ID, name="Ж" * (crm.MAX_TEXT + 1))], number=crm.MAX_PAGE,
                                       next_href="https://foreign.example.test/")
        data = self.list_contacts({"page": crm.MAX_PAGE, "limit": crm.MAX_LIMIT, "query": "Ж" * crm.MAX_QUERY})
        self.assertTrue(data["has_more"])
        self.assertIsNone(data["next_page"])
        self.assertEqual(data["contacts"][0]["name"], "Ж" * crm.MAX_TEXT)
        self.assertEqual(data["contacts"][0]["contact_ref"], {**self.reference(crm.MAX_ID), "entity": "contact"})
        self.assertNotIn(HIDDEN, json.dumps(data))

    def test_grant_for_linked_contact_is_not_list_grant_and_is_rechecked_at_each_get(self):
        def related_only(subject, client, operation):
            return self.resolve(subject, client, operation) if operation == crm.READ_CONTACT else None

        with self.assertRaisesRegex(crm.ProviderError, "^kommo_not_authorized$"):
            self.list_contacts(resolve=related_only)
        self.assertEqual(self.calls, [])
        for stop in (2, 3, 4, 5):
            self.calls.clear()
            self.resolved.clear()

            def revoke(subject, client, operation):
                binding = self.resolve(subject, client, operation)
                return None if len(self.resolved) == stop else binding

            with self.subTest(stop=stop), self.assertRaisesRegex(crm.ProviderError, "^kommo_not_authorized$"):
                self.list_contacts(resolve=revoke)
            self.assertEqual(len(self.calls), (stop - 1) // 2)

    def test_expiry_during_contact_list_discards_the_response(self):
        with self.assertRaisesRegex(crm.ProviderError, "^kommo_binding_expired$"):
            self.list_contacts(now=lambda: NOW + 60 if len(self.calls) == 2 else NOW)
        self.assertEqual(len(self.calls), 2)

    def test_no_content_is_empty_but_provider_errors_and_body_limits_remain_errors(self):
        account = {"id": ACCOUNT, "subdomain": KOMMO.split(".")[0]}
        no_content = HTTPResult(b"")
        no_content.status = 204
        missing = HTTPError("https://fixture.invalid", 404, HIDDEN, {}, HTTPResult(HIDDEN.encode()))
        large = HTTPResult(b" " * (crm.MAX_BODY + 1))
        for reply, code in ((no_content, None), (HTTPResult(json.dumps(page([])).encode()), None),
                            (missing, "kommo_not_found"), (large, "kommo_response_too_large")):
            responses = [HTTPResult(json.dumps(account).encode()), reply]
            with self.subTest(code=code), patch.object(crm._OPENER, "open", side_effect=responses) as opened:
                if code is None:
                    result = self.list_contacts(get=crm._get)
                    self.assertEqual(result["contacts"], [])
                    self.assertIsNone(result["next_page"])
                else:
                    with self.assertRaisesRegex(crm.ProviderError, f"^{code}$"):
                        self.list_contacts(get=crm._get)
                self.assertEqual(opened.call_count, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
