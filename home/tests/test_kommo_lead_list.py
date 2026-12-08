from dataclasses import replace
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from home.app import kommo_read as crm, unified_inbox as inbox
from .test_kommo_lead_tasks import task
from .test_kommo_read import (A, ACCOUNT, AMO, B, CONTACT, CONTACT_PATH, HOME, HTTPResult, KOMMO,
                              LEAD, LEAD_PATH, NOW, TELEGRAM, TOKEN_A, TOKEN_B)


HIDDEN = "fixture-provider-hidden-field"


def lead(account_id=ACCOUNT, **changes):
    return {"id": LEAD, "account_id": account_id, "name": "Запрос", "pipeline_id": 240, "status_id": 42,
            "responsible_user_id": 103, "updated_at": NOW, "price": 600, "custom_fields_values": HIDDEN,
            "_links": {"self": {"href": HIDDEN}}, **changes}


def page(rows, *, number=1, next_href=None):
    links = {} if next_href is None else {"next": {"href": next_href}}
    return {"_page": number, "_links": links, "_embedded": {"leads": rows}}


class KommoLeadListTest(unittest.TestCase):
    def setUp(self):
        self.bindings = {
            (A, HOME): crm.Binding(A, HOME, "kommo-a", 1, KOMMO, ACCOUNT, True, NOW + 60, TOKEN_A),
            (B, HOME): crm.Binding(B, HOME, "kommo-b", 1, AMO, ACCOUNT + 1, True, NOW + 60, TOKEN_B),
        }
        self.bindings[A, TELEGRAM] = replace(self.bindings[A, HOME], client=TELEGRAM)
        self.pages = {}
        self.account_fields = {}
        self.calls = []
        self.resolved = []
        socket = self.enterContext(patch("socket.socket", side_effect=AssertionError("network forbidden")))
        self.addCleanup(socket.assert_not_called)

    def resolve(self, subject, client, operation):
        self.resolved.append((subject, client, operation))
        return self.bindings.get((subject, client))

    def reference(self, subject=A, client=HOME, lead_id=LEAD):
        binding = self.bindings[subject, client]
        connection = inbox._connection_ref(binding, "kommo", [binding.tenant_host, str(binding.account_id)])
        return {"provider": "kommo", "id": str(lead_id), "connection": connection}

    def provider(self, host, path, query, token):
        self.calls.append((host, path, query, token))
        tenant, account_id = {TOKEN_A: (KOMMO, ACCOUNT), TOKEN_B: (AMO, ACCOUNT + 1)}[token]
        self.assertEqual(host, tenant)
        if path == crm.ACCOUNT_PATH:
            self.assertEqual(query, {})
            return {"id": account_id, "subdomain": tenant.split(".", 1)[0], **self.account_fields}
        if path == crm.LEADS_PATH:
            number = query["page"]
            return self.pages.get(number, page([lead(account_id)], number=number))
        if path == LEAD_PATH:
            self.assertIn(query, ({}, {"with": "contacts"}))
            return lead(account_id, _embedded={"contacts": [{"id": CONTACT, "is_main": True}]})
        if path == CONTACT_PATH:
            self.assertEqual(query, {"with": "leads"})
            return {"id": CONTACT, "account_id": account_id, "name": "Покупатель", "_embedded": {"leads": [{"id": LEAD}]}}
        self.assertEqual(path, crm.TASKS_PATH)
        self.assertEqual(query["filter[entity_id][]"], str(LEAD))
        return {"_embedded": {"tasks": [task(account_id)]}}

    def call(self, operation, args, *, subject=A, client=HOME, get=None, resolve=None, now=lambda: NOW):
        return crm.execute(subject, client, operation, args, resolve=resolve or self.resolve,
                           get=get or self.provider, now=now)

    def list_leads(self, args=None, **options):
        return self.call(crm.LIST_LEADS, {} if args is None else args, **options)

    def test_default_list_proves_actual_account_and_projects_metadata_only(self):
        result = self.list_leads()
        self.assertEqual(result, {"provider": "kommo", "page": 1, "limit": 20, "has_more": False, "next_page": None,
                                  "leads": [{"id": str(LEAD), "name": "Запрос", "pipeline_id": "240", "status_id": "42",
                                             "responsible_user_id": "103", "updated_at": NOW, "lead_ref": self.reference()}]})
        self.assertEqual(self.calls, [(KOMMO, crm.ACCOUNT_PATH, {}, TOKEN_A),
                                      (KOMMO, crm.LEADS_PATH, {"order[id]": "asc", "page": 1, "limit": 20}, TOKEN_A)])
        self.assertEqual(self.resolved, [(A, HOME, crm.LIST_LEADS)] * 5)

    def test_list_reference_works_for_a19_and_a20_under_the_same_binding(self):
        listed = self.list_leads()["leads"][0]
        selected = self.call(crm.READ_LEAD, {"lead_id": listed["id"]})
        reference = listed["lead_ref"]
        self.assertEqual(reference, selected["lead_ref"])
        contact_id = selected["linked_contacts"][0]["id"]
        contact = self.call(crm.READ_CONTACT, {"lead": reference, "contact_id": contact_id})
        self.assertEqual(contact["contact"]["id"], str(CONTACT))
        tasks = self.call(crm.LIST_LEAD_TASKS, {"lead": reference, "limit": 1})
        self.assertEqual(tasks["tasks"][0]["id"], "8001")
        self.assertEqual(tasks["lead_ref"], reference)

    def test_overlapping_ids_in_two_accounts_and_clients_have_separate_references(self):
        a = self.list_leads()["leads"][0]["lead_ref"]
        b = self.list_leads(subject=B)["leads"][0]["lead_ref"]
        telegram = self.list_leads(client=TELEGRAM)["leads"][0]["lead_ref"]
        self.assertEqual(a["id"], b["id"])
        self.assertEqual({a["connection"], b["connection"], telegram["connection"]},
                         {self.reference()["connection"], self.reference(B)["connection"],
                          self.reference(client=TELEGRAM)["connection"]})
        self.assertEqual(len({a["connection"], b["connection"], telegram["connection"]}), 3)
        self.calls.clear()
        for selection in ({"subject": B}, {"client": TELEGRAM}):
            with self.subTest(selection=selection), self.assertRaisesRegex(crm.ProviderError, "^kommo_stale_lead_ref$"):
                self.call(crm.LIST_LEAD_TASKS, {"lead": a}, **selection)
        self.bindings[A, HOME] = replace(self.bindings[A, HOME], generation=2)
        with self.assertRaisesRegex(crm.ProviderError, "^kommo_stale_lead_ref$"):
            self.call(crm.READ_CONTACT, {"lead": a, "contact_id": str(CONTACT)})
        self.assertEqual(self.calls, [])

    def test_unicode_query_is_one_parameter_and_next_page_rebuilds_exact_https_get(self):
        query = "Договор &page=900#проверка?"
        foreign = "https://foreign.example.test/api/v4/leads?page=900&token=foreign"
        self.pages[1] = page([lead(ACCOUNT + 1)], next_href=foreign)
        self.pages[2] = page([lead(ACCOUNT + 1, id=LEAD + 1)], number=2)

        def open_get(request, timeout):
            url = urlsplit(request.full_url)
            self.assertEqual((url.scheme, url.netloc, url.fragment, timeout), ("https", AMO, "", 10))
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.get_header("Authorization"), "Bearer " + TOKEN_B)
            self.assertIsNone(request.data)
            params = parse_qs(url.query, strict_parsing=True)
            if url.path == crm.LEADS_PATH:
                self.assertEqual(params, {"order[id]": ["asc"], "query": [query], "limit": ["1"], "page": params["page"]})
                self.assertEqual(len(params["page"]), 1)
            values = {key: int(items[0]) if key in ("page", "limit") else items[0] for key, items in params.items()}
            return HTTPResult(json.dumps(self.provider(url.netloc, url.path, values, TOKEN_B)).encode())

        with patch.object(crm._OPENER, "open", side_effect=open_get) as opened:
            first = self.list_leads({"query": f" {query} ", "limit": 1}, subject=B, get=crm._get)
            second = self.list_leads({"query": query, "limit": 1, "page": first["next_page"]}, subject=B, get=crm._get)
        self.assertEqual(opened.call_count, 4)
        self.assertTrue(first["has_more"])
        self.assertEqual(first["next_page"], 2)
        self.assertEqual(second["leads"][0]["id"], str(LEAD + 1))
        self.assertFalse(second["has_more"])
        self.assertIsNone(second["next_page"])
        self.assertNotIn(foreign, json.dumps(first))
        self.assertNotIn("query", first)

    def test_wrong_reported_account_or_tenant_stops_before_list(self):
        for fields, code in (({"id": ACCOUNT + 1}, "kommo_account_mismatch"),
                             ({"subdomain": "wrong"}, "kommo_tenant_mismatch")):
            self.account_fields = fields
            self.calls.clear()
            with self.subTest(fields=fields), self.assertRaisesRegex(crm.ProviderError, f"^{code}$"):
                self.list_leads()
            self.assertEqual(self.calls, [(KOMMO, crm.ACCOUNT_PATH, {}, TOKEN_A)])
        self.calls.clear()
        self.bindings[A, HOME] = replace(self.bindings[A, HOME], tenant_host=KOMMO + ".example.test")
        with self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_tenant$"):
            self.list_leads()
        self.assertEqual(self.calls, [])

    def test_missing_invalid_or_foreign_account_on_any_row_discards_whole_page(self):
        for wrong in (None, True, "not-an-account", ACCOUNT + 1):
            self.pages[1] = page([lead(), lead(wrong, id=LEAD + 1)])
            with self.subTest(wrong=wrong), self.assertRaisesRegex(crm.ProviderError, "^kommo_account_mismatch$"):
                self.list_leads()
        no_account = lead(id=LEAD + 1)
        del no_account["account_id"]
        self.pages[1] = page([lead(), no_account])
        with self.assertRaisesRegex(crm.ProviderError, "^kommo_account_mismatch$"):
            self.list_leads()

    def test_deleted_lead_is_not_projected(self):
        self.pages[1] = page([lead(is_deleted=True)])
        with self.assertRaisesRegex(crm.ProviderError, "^kommo_record_unavailable$"):
            self.list_leads()

    def test_shape_bounds_duplicate_ids_and_wrong_page_are_errors(self):
        for response, limit in ((page([lead(), lead(id=LEAD + 1)]), 1), (page([lead()], number=2), 20),
                                (page([lead(), lead(id=str(LEAD))]), 20), ({"_embedded": {}}, 20),
                                (page([lead(id="../1")]), 20), (page([None]), 20),
                                ({**page([lead()]), "_links": {"next": {}}}, 20)):
            self.pages[1] = response
            with self.subTest(response=response), self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_lead_page$"):
                self.list_leads({"limit": limit})

    def test_bounds_arguments_and_search_before_resolving(self):
        for value in ("", "   ", "text\r\n", "\ud800", "x" * (crm.MAX_LEAD_QUERY + 1), 42, False, None):
            with self.subTest(value=value), self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_lead_query$"):
                self.list_leads({"query": value})
        for args in ({"page": 0}, {"page": True}, {"page": crm.MAX_PAGE + 1}, {"page": "1"},
                     {"limit": 0}, {"limit": crm.MAX_LIMIT + 1}, {"limit": False}, {"limit": 1.0}):
            with self.subTest(args=args), self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_pagination$"):
                self.list_leads(args)
        for args in ({"url": "https://foreign.test/"}, {"cursor": "bad"}, {"account_id": ACCOUNT + 1}, {"token": TOKEN_B}):
            with self.subTest(args=args), self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_arguments$"):
                self.list_leads(args)
        self.assertEqual(self.resolved, [])
        self.assertEqual(self.calls, [])

    def test_maximum_page_text_and_identifier_preserve_exact_limits(self):
        self.pages[crm.MAX_PAGE] = page([lead(id=crm.MAX_ID, name="Ж" * (crm.MAX_TEXT + 1))], number=crm.MAX_PAGE,
                                       next_href="https://foreign.example.test/")
        search = "Ж" * crm.MAX_LEAD_QUERY
        data = self.list_leads({"page": crm.MAX_PAGE, "limit": crm.MAX_LIMIT, "query": search})
        self.assertTrue(data["has_more"])
        self.assertIsNone(data["next_page"])
        self.assertEqual(data["leads"][0]["id"], str(crm.MAX_ID))
        self.assertEqual(data["leads"][0]["lead_ref"], self.reference(lead_id=crm.MAX_ID))
        self.assertEqual(data["leads"][0]["name"], "Ж" * crm.MAX_TEXT)
        self.assertEqual(self.calls[-1][2]["query"], search)
        self.assertNotIn(HIDDEN, json.dumps(data))

    def test_direct_read_grant_cannot_authorize_the_list_operation(self):
        def lead_only(subject, client, op):
            return self.resolve(subject, client, op) if op == crm.READ_LEAD else None

        with self.assertRaisesRegex(crm.ProviderError, "^kommo_not_authorized$"):
            self.list_leads(resolve=lead_only)
        self.assertEqual(self.calls, [])

    def test_read_grant_is_rechecked_before_and_after_each_get(self):
        for stop in (2, 3, 4, 5):
            self.calls.clear()
            self.resolved.clear()

            def revoke(subject, client, op):
                binding = self.resolve(subject, client, op)
                return None if len(self.resolved) == stop else binding

            with self.subTest(stop=stop), self.assertRaisesRegex(crm.ProviderError, "^kommo_not_authorized$"):
                self.list_leads(resolve=revoke)
            self.assertEqual(len(self.calls), (stop - 1) // 2)

    def test_expired_or_replaced_binding_after_list_discards_output(self):
        with self.assertRaisesRegex(crm.ProviderError, "^kommo_binding_expired$"):
            self.list_leads(now=lambda: NOW + 60 if len(self.calls) == 2 else NOW)
        self.calls.clear()

        def rebind(*parameters):
            result = self.provider(*parameters)
            if len(self.calls) == 2:
                self.bindings[A, HOME] = replace(self.bindings[A, HOME], generation=2)
            return result

        with self.assertRaisesRegex(crm.ProviderError, "^kommo_authority_changed$"):
            self.list_leads(get=rebind)
        self.assertEqual(len(self.calls), 2)

    def test_list_empty_and_provider_errors_stay_distinct(self):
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
                    result = self.list_leads(get=crm._get)
                    self.assertEqual(result["leads"], [])
                    self.assertIsNone(result["next_page"])
                    self.assertFalse(result["has_more"])
                else:
                    with self.assertRaisesRegex(crm.ProviderError, f"^{code}$"):
                        self.list_leads(get=crm._get)
                self.assertEqual(opened.call_count, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
