from dataclasses import replace
import json
from time import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from home.app import core_inbox_bridge as bridge, kommo_read as crm, unified_inbox as inbox
from .test_core_native_read import Authority, req
from .test_kommo_lead_list import lead
from .test_kommo_lead_tasks import page, task
from .test_kommo_read import (A, ACCOUNT, AMO, B, HOME, HTTPResult, KOMMO, LEAD, LEAD_PATH, NOW, TOKEN_A, TOKEN_B)


START, END = NOW - 200, NOW + 200
WINDOW = {"due_from": START, "due_to": END}
FILTERS = {"filter[is_completed]": 0, "filter[entity_type]": "leads", "order[complete_till]": "asc"}
HIDDEN = "fixture-provider-hidden-field"


class KommoOpenSalesTasksTest(unittest.TestCase):
    def setUp(self):
        self.bindings = {
            (A, HOME): crm.Binding(A, HOME, "kommo-a", 1, KOMMO, ACCOUNT, True, NOW + 60, TOKEN_A),
            (B, HOME): crm.Binding(B, HOME, "kommo-b", 1, AMO, ACCOUNT + 1, True, NOW + 60, TOKEN_B),
        }
        self.pages = {}
        self.account_fields = {}
        self.lead_fields = {}
        self.calls = []
        self.resolved = []
        socket = self.enterContext(patch("socket.socket", side_effect=AssertionError("network forbidden")))
        self.addCleanup(socket.assert_not_called)

    def resolve(self, subject, client, operation):
        self.resolved.append((subject, client, operation))
        return self.bindings.get((subject, client))

    def reference(self, entity_id, subject=A):
        binding = self.bindings[subject, HOME]
        connection = inbox._connection_ref(binding, "kommo", [binding.tenant_host, str(binding.account_id)])
        return {"provider": "kommo", "id": str(entity_id), "connection": connection}

    def provider(self, host, path, query, token):
        self.calls.append((host, path, query, token))
        tenant, account_id = {TOKEN_A: (KOMMO, ACCOUNT), TOKEN_B: (AMO, ACCOUNT + 1)}[token]
        self.assertEqual(host, tenant)
        if path == crm.ACCOUNT_PATH:
            self.assertEqual(query, {})
            return {"id": account_id, "subdomain": tenant.split(".", 1)[0], **self.account_fields}
        if path == crm.TASKS_PATH:
            number = query["page"]
            if "filter[entity_id][]" in query:
                self.assertEqual(query["filter[entity_id][]"], str(LEAD))
                return page([task(account_id)], number=number)
            self.assertEqual(query, {**FILTERS, "page": number, "limit": query["limit"]})
            return self.pages.get(number, page([task(account_id)], number=number))
        self.assertTrue(path.startswith(crm.LEADS_PATH + "/"))
        self.assertEqual(query, {})
        lead_id = int(path.rsplit("/", 1)[1])
        self.assertIn(lead_id, range(LEAD, LEAD + crm.MAX_OPEN_TASKS))
        return {**lead(account_id, id=lead_id), **self.lead_fields.get(lead_id, {})}

    def call(self, operation, args, *, subject=A, get=None, resolve=None, now=lambda: NOW):
        return crm.execute(subject, HOME, operation, args, resolve=resolve or self.resolve,
                           get=get or self.provider, now=now)

    def list_tasks(self, args=None, **options):
        return self.call(crm.LIST_OPEN_SALES_TASKS, WINDOW if args is None else args, **options)

    def test_deadline_window_scans_account_page_and_proves_each_selected_lead_once(self):
        self.pages[1] = page([
            task(id=8000, entity_id=LEAD + 50, complete_till=START - 1, text=HIDDEN),
            task(id=8001, complete_till=START, text="Созвониться"),
            task(id=8002, complete_till=NOW, text="Проверить предложение"),
            task(id=8003, entity_id=LEAD + 1, complete_till=END - 1, text="Подготовить встречу"),
            task(id=8004, entity_id=LEAD + 60, complete_till=END, text=HIDDEN),
        ])
        result = self.list_tasks()
        expected = [
            {"task_ref": {**self.reference(task_id), "entity": "task"}, "lead_ref": self.reference(lead_id),
             "complete_till": due, "due_state": state, "text": text, "text_truncated": False}
            for task_id, lead_id, due, state, text in (
                (8001, LEAD, START, "overdue", "Созвониться"),
                (8002, LEAD, NOW, "upcoming", "Проверить предложение"),
                (8003, LEAD + 1, END - 1, "upcoming", "Подготовить встречу"),
            )
        ]
        self.assertEqual(result, {"provider": "kommo", **WINDOW, "as_of": NOW, "scanned": 5, "page": 1,
                                  "limit": 5, "has_more": False, "next_page": None, "tasks": expected})
        self.assertEqual(self.calls, [(KOMMO, crm.ACCOUNT_PATH, {}, TOKEN_A),
                                      (KOMMO, crm.TASKS_PATH, {**FILTERS, "page": 1, "limit": 5}, TOKEN_A),
                                      (KOMMO, LEAD_PATH, {}, TOKEN_A),
                                      (KOMMO, f"{crm.LEADS_PATH}/{LEAD + 1}", {}, TOKEN_A)])
        self.assertEqual(self.resolved, [(A, HOME, crm.LIST_OPEN_SALES_TASKS)] * 9)
        self.assertNotIn(HIDDEN, json.dumps(result))

    def test_empty_window_page_can_continue_but_foreign_hal_url_is_never_used(self):
        foreign = "https://foreign.example.test/api/v4/tasks?page=900"
        self.pages[1] = page([task(ACCOUNT + 1, complete_till=START - 1)], next_href=foreign)
        self.pages[2] = page([task(ACCOUNT + 1)], number=2)

        def open_get(request, timeout):
            url = urlsplit(request.full_url)
            self.assertEqual((url.scheme, url.netloc, url.fragment, timeout), ("https", AMO, "", 10))
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.get_header("Authorization"), "Bearer " + TOKEN_B)
            self.assertIsNone(request.data)
            params = parse_qs(url.query, strict_parsing=True)
            if url.path == crm.TASKS_PATH:
                self.assertEqual(params, {"order[complete_till]": ["asc"], "filter[is_completed]": ["0"],
                                          "filter[entity_type]": ["leads"], "limit": ["1"], "page": params["page"]})
                self.assertEqual(len(params["page"]), 1)
            numeric = {"page", "limit", "filter[is_completed]"}
            values = {key: int(items[0]) if key in numeric else items[0] for key, items in params.items()}
            return HTTPResult(json.dumps(self.provider(url.netloc, url.path, values, TOKEN_B)).encode())

        with patch.object(crm._OPENER, "open", side_effect=open_get) as opened:
            first = self.list_tasks({**WINDOW, "limit": 1}, subject=B, get=crm._get)
            self.assertEqual(opened.call_count, 2)
            second = self.list_tasks({**WINDOW, "limit": 1, "page": first["next_page"]}, subject=B, get=crm._get)
        self.assertEqual(opened.call_count, 5)
        self.assertEqual((first["tasks"], first["scanned"], first["next_page"]), ([], 1, 2))
        self.assertTrue(first["has_more"])
        self.assertEqual(second["tasks"][0]["lead_ref"], self.reference(LEAD, subject=B))
        self.assertIsNone(second["next_page"])
        self.assertNotIn(foreign, json.dumps(first))

    def test_reuses_lead_ref_in_existing_selected_lead_task_read(self):
        selected = self.list_tasks()["tasks"][0]
        detail = self.call(crm.LIST_LEAD_TASKS, {"lead": selected["lead_ref"]})
        self.assertEqual(detail["lead_ref"], selected["lead_ref"])
        self.assertEqual(detail["tasks"][0]["id"], selected["task_ref"]["id"])

    def test_wrong_reported_account_or_tenant_stops_before_reading_tasks(self):
        for fields, code in (({"id": ACCOUNT + 1}, "kommo_account_mismatch"),
                             ({"subdomain": "wrong"}, "kommo_tenant_mismatch")):
            self.account_fields = fields
            self.calls.clear()
            with self.subTest(fields=fields), self.assertRaisesRegex(crm.ProviderError, f"^{code}$"):
                self.list_tasks()
            self.assertEqual(self.calls, [(KOMMO, crm.ACCOUNT_PATH, {}, TOKEN_A)])

    def test_mixed_account_and_violated_filters_are_rejected_before_lead_lookup(self):
        for bad, code in ((task(ACCOUNT + 1, id=8002, complete_till=END), "kommo_account_mismatch"),
                          (task(id=8002, entity_type="contacts"), "kommo_open_sales_filter_mismatch"),
                          (task(id=8002, is_completed=True), "kommo_open_sales_filter_mismatch"),
                          (task(id=8002, is_completed=0), "kommo_open_sales_filter_mismatch")):
            self.pages[1] = page([task(), bad])
            self.calls.clear()
            with self.subTest(bad=bad), self.assertRaisesRegex(crm.ProviderError, f"^{code}$"):
                self.list_tasks()
            self.assertEqual([path for _, path, _, _ in self.calls], [crm.ACCOUNT_PATH, crm.TASKS_PATH])

    def test_lead_id_and_account_are_confirmed_for_each_returned_reference(self):
        self.pages[1] = page([task(), task(id=8002, entity_id=LEAD + 1)])
        for fields, code in (({"id": LEAD}, "kommo_record_unavailable"),
                             ({"account_id": ACCOUNT + 1}, "kommo_account_mismatch"),
                             ({"is_deleted": True}, "kommo_record_unavailable")):
            self.lead_fields = {LEAD + 1: fields}
            self.calls.clear()
            with self.subTest(fields=fields), self.assertRaisesRegex(crm.ProviderError, f"^{code}$"):
                self.list_tasks()
            self.assertEqual([path for _, path, _, _ in self.calls],
                             [crm.ACCOUNT_PATH, crm.TASKS_PATH, LEAD_PATH, f"{crm.LEADS_PATH}/{LEAD + 1}"])

    def test_invalid_page_ids_deadlines_and_shape_are_errors(self):
        for response, limit in ((page([task(), task(id=8002)]), 1), (page([task()], number=2), 5),
                                (page([task(), task(id="8001")]), 5), ({"_embedded": {}}, 5),
                                (page([task(entity_id="../1")]), 5), (page([task(complete_till=True)]), 5),
                                (page([task(complete_till=str(NOW))]), 5), (page([task(complete_till=-1)]), 5)):
            self.pages[1] = response
            with self.subTest(response=response), self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_open_task_page$"):
                self.list_tasks({**WINDOW, "limit": limit})

    def test_bad_windows_pagination_and_provider_filters_are_denied_before_resolving(self):
        for args in ({}, {"due_from": START}, {"due_to": END}, {**WINDOW, "due_from": END},
                     {**WINDOW, "due_from": False}, {**WINDOW, "due_to": str(END)},
                     {**WINDOW, "due_from": -1}, {**WINDOW, "due_to": START + crm.MAX_TASK_WINDOW_SECONDS + 1},
                     {**WINDOW, "due_to": crm.MAX_DUE_TIMESTAMP + 1}):
            with self.subTest(args=args), self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_task_window$"):
                self.list_tasks(args)
        for pagination in ({"page": 0}, {"page": True}, {"page": crm.MAX_PAGE + 1}, {"limit": 0},
                           {"limit": crm.MAX_OPEN_TASKS + 1}, {"limit": False}, {"limit": "1"}):
            with self.subTest(pagination=pagination), self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_pagination$"):
                self.list_tasks({**WINDOW, **pagination})
        for field in ("url", "sort", "lead", "resource", "filter[is_completed]", "as_of"):
            with self.subTest(field=field), self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_arguments$"):
                self.list_tasks({**WINDOW, field: "external"})
        self.assertEqual(self.resolved, [])
        self.assertEqual(self.calls, [])

    def test_maximum_window_and_page_bound_total_gets_and_output(self):
        self.pages[crm.MAX_PAGE] = page([
            task(id=8000 + i, entity_id=LEAD + i, text="Ж" * (crm.MAX_TEXT + 1))
            for i in range(crm.MAX_OPEN_TASKS)
        ], number=crm.MAX_PAGE, next_href="https://foreign.example.test/")
        result = self.list_tasks({"page": crm.MAX_PAGE, "limit": crm.MAX_OPEN_TASKS, "due_from": START,
                                  "due_to": START + crm.MAX_TASK_WINDOW_SECONDS})
        self.assertEqual(len(self.calls), 2 + crm.MAX_OPEN_TASKS)
        self.assertEqual(len(result["tasks"]), crm.MAX_OPEN_TASKS)
        for row in result["tasks"]:
            self.assertEqual(row["text"], "Ж" * crm.MAX_TEXT)
            self.assertTrue(row["text_truncated"])
        self.assertTrue(result["has_more"])
        self.assertIsNone(result["next_page"])

    def test_per_lead_grant_is_not_discovery_grant_and_every_get_rechecks(self):
        def per_lead_only(subject, client, operation):
            return self.resolve(subject, client, operation) if operation == crm.LIST_LEAD_TASKS else None

        with self.assertRaisesRegex(crm.ProviderError, "^kommo_not_authorized$"):
            self.list_tasks(resolve=per_lead_only)
        self.assertEqual(self.calls, [])
        self.pages[1] = page([task(), task(id=8002, entity_id=LEAD + 1)])
        for stop in range(2, 10):
            self.calls.clear()
            self.resolved.clear()

            def revoke(subject, client, operation):
                binding = self.resolve(subject, client, operation)
                return None if len(self.resolved) == stop else binding

            with self.subTest(stop=stop), self.assertRaisesRegex(crm.ProviderError, "^kommo_not_authorized$"):
                self.list_tasks(resolve=revoke)
            self.assertEqual(len(self.calls), (stop - 1) // 2)

    def test_expiry_during_lead_verification_discards_task_page(self):
        with self.assertRaisesRegex(crm.ProviderError, "^kommo_binding_expired$"):
            self.list_tasks(now=lambda: NOW + 60 if len(self.calls) == 3 else NOW)
        self.assertEqual(len(self.calls), 3)

    def test_http_no_content_and_errors_have_distinct_meanings(self):
        account = {"id": ACCOUNT, "subdomain": KOMMO.split(".")[0]}
        no_content = HTTPResult(b"")
        no_content.status = 204
        missing = HTTPError("https://fixture.invalid", 404, HIDDEN, {}, HTTPResult(HIDDEN.encode()))
        large = HTTPResult(b" " * (crm.MAX_BODY + 1))
        for reply, code in ((no_content, None), (missing, "kommo_not_found"), (large, "kommo_response_too_large")):
            responses = [HTTPResult(json.dumps(account).encode()), reply]
            with self.subTest(code=code), patch.object(crm._OPENER, "open", side_effect=responses) as opened:
                if code is None:
                    result = self.list_tasks(get=crm._get)
                    self.assertEqual((result["tasks"], result["scanned"], result["has_more"]), ([], 0, False))
                else:
                    with self.assertRaisesRegex(crm.ProviderError, f"^{code}$"):
                        self.list_tasks(get=crm._get)
                self.assertEqual(opened.call_count, 2)

    def test_core_bridge_keeps_exact_grant_resource_on_each_get(self):
        authority = Authority()
        principal = {"subject": A, "client": HOME, "session": "fixture", "resource": "https://api.lenarsalimov.ru/luch/core/mcp"}
        binding = replace(self.bindings[A, HOME], expires_at=int(time()) + 600)
        authority.grant(principal, crm.LIST_OPEN_SALES_TASKS, binding)
        account = {"id": ACCOUNT, "subdomain": KOMMO.split(".")[0]}
        responses = [HTTPResult(json.dumps(value).encode()) for value in (account, page([task()]), lead())]
        with patch.object(crm._OPENER, "open", side_effect=responses) as opened:
            missing = {key: value for key, value in principal.items() if key != "resource"}
            foreign = {**principal, "resource": "https://foreign.example.test/mcp"}
            other_port = {**principal, "resource": "https://api.lenarsalimov.ru/luch/mcp"}
            for bad in (missing, foreign):
                self.assertEqual(bridge.dispatch(req(crm.LIST_OPEN_SALES_TASKS, WINDOW, p=bad), authority),
                                 {"ok": False, "error": "provider_invalid_principal"})
            self.assertEqual(bridge.dispatch(req(crm.LIST_OPEN_SALES_TASKS, WINDOW, p=other_port), authority),
                             {"ok": False, "error": "provider_not_authorized"})
            opened.assert_not_called()
            result = bridge.dispatch(req(crm.LIST_OPEN_SALES_TASKS, WINDOW, p=principal), authority)
            self.assertTrue(result["ok"])
            self.assertEqual(result["result"]["tasks"][0]["lead_ref"], self.reference(LEAD))
            self.assertEqual(opened.call_count, 3)
        self.assertEqual(authority.calls, [(principal, crm.LIST_OPEN_SALES_TASKS)] * 9)


if __name__ == "__main__":
    unittest.main(verbosity=2)
