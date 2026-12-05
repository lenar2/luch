from dataclasses import replace
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from home.app import kommo_read as crm, unified_inbox as inbox
from .test_kommo_read import A, AMO, B, CONTACT, HOME, HTTPResult, KOMMO, LEAD, LEAD_PATH, NOW, TELEGRAM, TOKEN_A, TOKEN_B


ACCOUNT_A, ACCOUNT_B = 81, 82
HIDDEN = "fixture-provider-hidden-field"


def task(account_id=ACCOUNT_A, **changes):
    return {"id": 8001, "account_id": account_id, "entity_id": LEAD, "entity_type": "leads", "is_completed": False,
            "complete_till": NOW + 100, "updated_at": NOW, "task_type_id": 1, "responsible_user_id": 103,
            "text": "Подготовить расчёт", "result": {"text": HIDDEN}, "_links": {"self": {"href": HIDDEN}}, **changes}


def page(rows, *, number=1, next_href=None):
    links = {} if next_href is None else {"next": {"href": next_href}}
    return {"_page": number, "_links": links, "_embedded": {"tasks": rows}}


class KommoLeadTasksTest(unittest.TestCase):
    def setUp(self):
        self.bindings = {
            (A, HOME): crm.Binding(A, HOME, "kommo-a", 1, KOMMO, ACCOUNT_A, True, NOW + 60, TOKEN_A),
            (B, HOME): crm.Binding(B, HOME, "kommo-b", 1, AMO, ACCOUNT_B, True, NOW + 60, TOKEN_B),
        }
        self.bindings[A, TELEGRAM] = replace(self.bindings[A, HOME], client=TELEGRAM)
        self.account_fields = {}
        self.lead_fields = {}
        self.pages = {}
        self.resolved = []
        self.calls = []
        socket = self.enterContext(patch("socket.socket", side_effect=AssertionError("network forbidden")))
        self.addCleanup(socket.assert_not_called)

    def resolve(self, subject, client, operation):
        self.resolved.append((subject, client, operation))
        return self.bindings.get((subject, client))

    def reference(self, subject=A, client=HOME):
        binding = self.bindings[subject, client]
        connection = inbox._connection_ref(binding, "kommo", [binding.tenant_host, str(binding.account_id)])
        return {"provider": "kommo", "id": str(LEAD), "connection": connection}

    def provider(self, host, path, query, token):
        self.calls.append((host, path, query, token))
        tenant, account_id = {TOKEN_A: (KOMMO, ACCOUNT_A), TOKEN_B: (AMO, ACCOUNT_B)}[token]
        self.assertEqual(host, tenant)
        if path == crm.ACCOUNT_PATH:
            self.assertEqual(query, {})
            return {"id": account_id, "subdomain": tenant.split(".", 1)[0], **self.account_fields}
        if path == LEAD_PATH:
            if query == {"with": "contacts"}:
                return {"id": LEAD, "account_id": account_id, "name": "Расчёт",
                        "_embedded": {"contacts": [{"id": CONTACT, "is_main": True}]}}
            self.assertEqual(query, {})
            return {"id": LEAD, "account_id": account_id, **self.lead_fields}
        self.assertEqual(path, crm.TASKS_PATH)
        self.assertEqual(query, {"filter[entity_type]": "leads", "filter[entity_id][]": str(LEAD),
                                 "order[id]": "asc", "page": query["page"], "limit": query["limit"]})
        return self.pages.get(query["page"], page([task(account_id)], number=query["page"]))

    def list_tasks(self, args=None, *, subject=A, client=HOME, get=None, resolve=None, now=lambda: NOW):
        arguments = {"lead": self.reference(subject, client)} if args is None else args
        return crm.execute(subject, client, crm.LIST_LEAD_TASKS, arguments, resolve=resolve or self.resolve,
                           get=get or self.provider, now=now)

    def test_existing_a19_lead_ref_reads_only_its_tasks_with_original_grant(self):
        lead = crm.execute(A, HOME, crm.READ_LEAD, {"lead_id": str(LEAD)},
                           resolve=self.resolve, get=self.provider, now=lambda: NOW)
        reference = lead["lead_ref"]
        self.assertEqual(reference, self.reference())
        self.assertEqual(lead["linked_contacts"], [{"id": str(CONTACT), "is_main": True}])
        self.calls.clear()
        self.resolved.clear()

        result = self.list_tasks({"lead": reference})

        self.assertEqual(result, {"provider": "kommo", "lead_ref": reference, "page": 1, "limit": 20,
                                 "next_page": None, "has_more": False, "tasks": [{
                                     "id": "8001", "task_type_id": "1", "responsible_user_id": "103",
                                     "is_completed": False, "complete_till": NOW + 100, "updated_at": NOW,
                                     "text": "Подготовить расчёт", "text_truncated": False}]})
        self.assertEqual(self.calls, [(KOMMO, crm.ACCOUNT_PATH, {}, TOKEN_A), (KOMMO, LEAD_PATH, {}, TOKEN_A),
                                      (KOMMO, crm.TASKS_PATH, {"filter[entity_type]": "leads", "filter[entity_id][]": str(LEAD),
                                                               "order[id]": "asc", "page": 1, "limit": 20}, TOKEN_A)])
        self.assertEqual(self.resolved, [(A, HOME, crm.LIST_LEAD_TASKS)] * 7)

    def test_wrong_provider_account_or_tenant_stops_before_lead_or_tasks(self):
        for fields, code in (({"id": ACCOUNT_B}, "kommo_account_mismatch"),
                             ({"subdomain": "other-tenant"}, "kommo_tenant_mismatch")):
            self.account_fields = fields
            self.calls.clear()
            with self.subTest(fields=fields), self.assertRaisesRegex(crm.ProviderError, f"^{code}$"):
                self.list_tasks()
            self.assertEqual(self.calls, [(KOMMO, crm.ACCOUNT_PATH, {}, TOKEN_A)])
        self.calls.clear()
        self.bindings[A, HOME] = replace(self.bindings[A, HOME], tenant_host=KOMMO + ".example.test")
        with self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_tenant$"):
            self.list_tasks()
        self.assertEqual(self.calls, [])

    def test_subject_client_and_relinked_connector_cannot_pass_a19_ref(self):
        args = {"lead": self.reference()}
        for selection in ({"subject": B}, {"client": TELEGRAM}):
            with self.subTest(selection=selection), self.assertRaisesRegex(crm.ProviderError, "^kommo_stale_lead_ref$"):
                self.list_tasks(args, **selection)
        original = self.bindings[A, HOME]
        for change in ({"generation": 2}, {"tenant_host": AMO}, {"account_id": ACCOUNT_B}):
            self.bindings[A, HOME] = replace(original, **change)
            with self.subTest(change=change), self.assertRaisesRegex(crm.ProviderError, "^kommo_stale_lead_ref$"):
                self.list_tasks(args)
        self.assertEqual(self.calls, [])

    def test_wrong_inaccessible_or_deleted_selected_lead_stops_before_tasks(self):
        for fields, code in (({"account_id": ACCOUNT_B}, "kommo_account_mismatch"),
                             ({"id": LEAD + 1}, "kommo_record_unavailable"),
                             ({"is_deleted": True}, "kommo_record_unavailable")):
            self.lead_fields = fields
            self.calls.clear()
            with self.subTest(fields=fields), self.assertRaisesRegex(crm.ProviderError, f"^{code}$"):
                self.list_tasks()
            self.assertEqual([call[1] for call in self.calls], [crm.ACCOUNT_PATH, LEAD_PATH])

    def test_page_with_other_account_other_lead_or_other_entity_type_fails_closed(self):
        for fields, code in (({"account_id": ACCOUNT_B}, "kommo_account_mismatch"),
                             ({"entity_id": LEAD + 1}, "kommo_task_outside_lead"),
                             ({"entity_type": "contacts"}, "kommo_task_outside_lead")):
            self.pages[1] = page([task(), task(id=8002, **fields)])
            with self.subTest(fields=fields), self.assertRaisesRegex(crm.ProviderError, f"^{code}$"):
                self.list_tasks()

    def test_lead_read_permission_does_not_authorize_task_operation(self):
        def lead_only(subject, client, op):
            return self.resolve(subject, client, op) if op == crm.READ_LEAD else None

        with self.assertRaisesRegex(crm.ProviderError, "^kommo_not_authorized$"):
            self.list_tasks(resolve=lead_only)
        self.assertEqual(self.calls, [])

    def test_rechecks_own_grant_before_and_after_each_get(self):
        original = self.bindings[A, HOME]
        for stop in (2, 3, 4, 5, 6, 7):
            self.calls.clear()
            self.resolved.clear()

            def revoke(subject, client, op):
                binding = self.resolve(subject, client, op)
                return None if len(self.resolved) == stop else binding

            with self.subTest(stop=stop), self.assertRaisesRegex(crm.ProviderError, "^kommo_not_authorized$"):
                self.list_tasks(resolve=revoke)
            self.assertEqual(len(self.calls), (stop - 1) // 2)
            self.assertEqual(self.bindings[A, HOME], original)

    def test_expiry_or_generation_change_after_read_discards_task_page(self):
        with self.assertRaisesRegex(crm.ProviderError, "^kommo_binding_expired$"):
            self.list_tasks(now=lambda: NOW + 60 if len(self.calls) == 3 else NOW)
        self.calls.clear()

        def rebind(*parameters):
            result = self.provider(*parameters)
            if len(self.calls) == 3:
                self.bindings[A, HOME] = replace(self.bindings[A, HOME], generation=2)
            return result

        with self.assertRaisesRegex(crm.ProviderError, "^kommo_authority_changed$"):
            self.list_tasks(get=rebind)
        self.assertEqual(len(self.calls), 3)

    def test_numeric_pages_use_fixed_filtered_https_get_even_if_hal_link_is_foreign(self):
        foreign = "https://different.example.test/api/v4/tasks?page=900&token=foreign"
        self.pages[1] = page([task(ACCOUNT_B)], next_href=foreign)
        self.pages[2] = page([task(ACCOUNT_B, id=8002, is_completed=True)], number=2)

        def open_get(request, timeout):
            parts = urlsplit(request.full_url)
            self.assertEqual((parts.scheme, parts.netloc, parts.fragment, timeout), ("https", AMO, "", 10))
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.get_header("Authorization"), "Bearer " + TOKEN_B)
            self.assertIsNone(request.data)
            query = {key: values[0] for key, values in parse_qs(parts.query).items()}
            for key in ("page", "limit"):
                if key in query:
                    query[key] = int(query[key])
            return HTTPResult(json.dumps(self.provider(parts.netloc, parts.path, query, TOKEN_B)).encode())

        with patch.object(crm._OPENER, "open", side_effect=open_get) as opened:
            first = self.list_tasks({"lead": self.reference(B), "limit": 1}, subject=B, get=crm._get)
            last = self.list_tasks({"lead": first["lead_ref"], "page": first["next_page"], "limit": first["limit"]},
                                   subject=B, get=crm._get)

        self.assertEqual(opened.call_count, 6)
        self.assertEqual([entry[2]["page"] for entry in self.calls if entry[1] == crm.TASKS_PATH], [1, 2])
        self.assertTrue(first["has_more"])
        self.assertEqual(first["next_page"], 2)
        self.assertEqual(last["tasks"][0]["id"], "8002")
        self.assertTrue(last["tasks"][0]["is_completed"])
        self.assertFalse(last["has_more"])
        self.assertIsNone(last["next_page"])
        self.assertNotIn(foreign, json.dumps(first))

    def test_rejects_bad_page_and_selection_inputs_before_resolving(self):
        reference = self.reference()
        for selection in ({"page": 0}, {"page": True}, {"page": crm.MAX_TASK_PAGE + 1}, {"page": "1"},
                          {"limit": 0}, {"limit": 1.0}, {"limit": crm.MAX_TASK_LIMIT + 1}, {"limit": False}):
            with self.subTest(selection=selection), self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_pagination$"):
                self.list_tasks({"lead": reference, **selection})
        for args, code in (({"page": 1}, "kommo_invalid_arguments"),
                           ({"lead": reference, "url": "https://bad.example.test/"}, "kommo_invalid_arguments"),
                           ({"lead": reference, "cursor": "bad"}, "kommo_invalid_arguments"),
                           ({"lead": {**reference, "id": "../other"}}, "kommo_invalid_id"),
                           ({"lead": {**reference, "provider": "other"}}, "kommo_invalid_lead_ref")):
            with self.subTest(args=args), self.assertRaisesRegex(crm.ProviderError, f"^{code}$"):
                self.list_tasks(args)
        self.assertEqual(self.resolved, [])
        self.assertEqual(self.calls, [])

    def test_malformed_wrong_number_duplicate_and_oversize_pages_are_errors(self):
        for data, limit in ((page([task(), task(id=8002)]), 1), (page([task()], number=2), 20),
                            (page([task(), task()]), 20), ({"_embedded": {}}, 20),
                            (page([task(is_completed="true")]), 20), (page([None]), 20),
                            ({**page([task()]), "_links": {"next": {}}}, 20)):
            self.pages[1] = data
            with self.subTest(data=data), self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_task_page$"):
                self.list_tasks({"lead": self.reference(), "limit": limit})

    def test_bounds_text_ids_and_last_allowed_page_without_claiming_exhaustion(self):
        self.pages[crm.MAX_TASK_PAGE] = page([task(id=crm.MAX_ID, text="文" * (crm.MAX_TEXT + 1))],
                                            number=crm.MAX_TASK_PAGE, next_href="https://foreign.example.test/")
        result = self.list_tasks({"lead": self.reference(), "page": crm.MAX_TASK_PAGE, "limit": crm.MAX_TASK_LIMIT})
        self.assertTrue(result["has_more"])
        self.assertIsNone(result["next_page"])
        self.assertEqual(result["tasks"][0]["id"], str(crm.MAX_ID))
        self.assertEqual(result["tasks"][0]["text"], "文" * crm.MAX_TEXT)
        self.assertTrue(result["tasks"][0]["text_truncated"])
        self.assertNotIn(HIDDEN, json.dumps(result))

    def test_only_list_no_content_is_empty_and_errors_remain_errors(self):
        account = {"id": ACCOUNT_A, "subdomain": KOMMO.split(".")[0]}
        lead = {"id": LEAD, "account_id": ACCOUNT_A}
        no_content = HTTPResult(b"")
        no_content.status = 204
        missing = HTTPError("https://fixture.invalid", 404, HIDDEN, {}, HTTPResult(HIDDEN.encode()))
        huge = HTTPResult(b" " * (crm.MAX_BODY + 1))

        for response, code in ((no_content, None), (missing, "kommo_not_found"), (huge, "kommo_response_too_large")):
            replies = [HTTPResult(json.dumps(entity).encode()) for entity in (account, lead)] + [response]
            with self.subTest(code=code), patch.object(crm._OPENER, "open", side_effect=replies) as opened:
                if code is None:
                    result = self.list_tasks(get=crm._get)
                    self.assertEqual(result["tasks"], [])
                    self.assertFalse(result["has_more"])
                    self.assertIsNone(result["next_page"])
                else:
                    with self.assertRaisesRegex(crm.ProviderError, f"^{code}$"):
                        self.list_tasks(get=crm._get)
                self.assertEqual(opened.call_count, 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
