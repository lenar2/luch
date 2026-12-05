from dataclasses import replace
import json
from time import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from home.app import core_inbox_bridge as bridge, kommo_read as crm, unified_inbox as inbox
from .test_core_batch_catalog import Batch
from .test_core_native_read import Authority, req
from .test_kommo_lead_list import lead, page as lead_page
from .test_kommo_lead_tasks import page as task_page, task
from .test_kommo_open_sales_tasks import FILTERS as TASK_FILTERS, WINDOW
from .test_kommo_read import A, ACCOUNT, AMO, B, HOME, HTTPResult, KOMMO, LEAD, LEAD_PATH, NOW, TELEGRAM, TOKEN_A, TOKEN_B


OPERATION = crm.LIST_LEAD_NOTES
NOTES_PATH = f"{LEAD_PATH}/notes"
FILTERS = {"filter[note_type][]": "common", "order[updated_at]": "desc"}
NOTE_ID = 9901
HIDDEN = "fixture-hidden-contact-field"


def note(account_id=ACCOUNT, **changes):
    return {
        "id": NOTE_ID, "entity_id": LEAD, "account_id": account_id, "created_by": 103,
        "created_at": NOW - 60, "updated_at": NOW, "note_type": "common",
        "params": {"text": "Клиент подтвердил сроки.", "phone": HIDDEN}, "_links": {"self": {"href": HIDDEN}},
        **changes,
    }


def note_page(rows, *, number=1, next_href=None):
    links = {"next": {"href": next_href}} if next_href else {}
    return {"_page": number, "_links": links, "_embedded": {"notes": rows}}


class KommoLeadNotesTest(unittest.TestCase):
    def setUp(self):
        self.bindings = {
            (A, HOME): crm.Binding(A, HOME, "kommo-a", 1, KOMMO, ACCOUNT, True, NOW + 60, TOKEN_A),
            (B, HOME): crm.Binding(B, HOME, "kommo-b", 1, AMO, ACCOUNT + 1, True, NOW + 60, TOKEN_B),
        }
        self.bindings[A, TELEGRAM] = replace(self.bindings[A, HOME], client=TELEGRAM)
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

    def reference(self, subject=A, client=HOME):
        binding = self.bindings[subject, client]
        connection = inbox._connection_ref(binding, "kommo", [binding.tenant_host, str(binding.account_id)])
        return {"provider": "kommo", "id": str(LEAD), "connection": connection}

    def provider(self, host, path, query, token):
        self.calls.append((host, path, query, token))
        tenant, account_id = {TOKEN_A: (KOMMO, ACCOUNT), TOKEN_B: (AMO, ACCOUNT + 1)}[token]
        self.assertEqual(host, tenant)
        if path == crm.ACCOUNT_PATH:
            self.assertEqual(query, {})
            return {"id": account_id, "subdomain": tenant.split(".", 1)[0], **self.account_fields}
        if path == LEAD_PATH:
            self.assertEqual(query, {})
            return {**lead(account_id), **self.lead_fields}
        if path == NOTES_PATH:
            number = query["page"]
            self.assertEqual(query, {**FILTERS, "page": number, "limit": query["limit"]})
            return self.pages.get(number, note_page([note(account_id)], number=number))
        if path == crm.LEADS_PATH:
            self.assertEqual(query, {"order[id]": "asc", "page": 1, "limit": crm.DEFAULT_LIMIT})
            return lead_page([lead(account_id)])
        if path == crm.TASKS_PATH:
            self.assertEqual(query, {**TASK_FILTERS, "page": 1, "limit": crm.MAX_OPEN_TASKS})
            return task_page([task(account_id, complete_till=NOW)])
        raise AssertionError(f"unexpected request {path}")

    def call(self, operation, args, *, subject=A, client=HOME, get=None, resolve=None, now=lambda: NOW):
        return crm.execute(subject, client, operation, args, resolve=resolve or self.resolve,
                           get=get or self.provider, now=now)

    def list_notes(self, args=None, **options):
        return self.call(OPERATION, {"lead": self.reference()} if args is None else args, **options)

    def test_selected_lead_scan_checks_binding_around_each_get_and_projects_only_note_fields(self):
        result = self.list_notes()
        self.assertEqual(result, {
            "provider": "kommo", "lead_ref": self.reference(), "page": 1, "limit": 10, "scanned": 1,
            "has_more": False, "next_page": None, "notes": [{
                "id": str(NOTE_ID), "created_at": NOW - 60, "updated_at": NOW,
                "text": "Клиент подтвердил сроки.", "text_truncated": False,
            }],
        })
        self.assertEqual(self.calls, [(KOMMO, crm.ACCOUNT_PATH, {}, TOKEN_A), (KOMMO, LEAD_PATH, {}, TOKEN_A),
                                      (KOMMO, NOTES_PATH, {**FILTERS, "page": 1, "limit": 10}, TOKEN_A)])
        self.assertEqual(self.resolved, [(A, HOME, OPERATION)] * 7)
        self.assertNotIn(HIDDEN, json.dumps(result))

    def test_discovered_lead_references_compose_with_a22_and_a25(self):
        discovered = self.call(crm.LIST_LEADS, {})["leads"][0]["lead_ref"]
        scheduled = self.call(crm.LIST_OPEN_SALES_TASKS, WINDOW)["tasks"][0]["lead_ref"]
        self.assertEqual(discovered, self.reference())
        self.assertEqual(scheduled, discovered)
        self.assertEqual(self.list_notes({"lead": scheduled})["lead_ref"], discovered)

    def test_common_notes_without_crm_user_or_nonblank_text_do_not_surface(self):
        without_author = note(id=9904, params={"text": HIDDEN})
        del without_author["created_by"]
        self.pages[1] = note_page([
            note(),
            note(id=9902, created_by=0, params={"text": HIDDEN}),
            note(id=9903, params={"text": " \n\t "}),
            without_author,
        ])
        result = self.list_notes()
        self.assertEqual(result["scanned"], 4)
        self.assertEqual([row["id"] for row in result["notes"]], [str(NOTE_ID)])
        self.assertNotIn(HIDDEN, json.dumps(result))

    def test_amocrm_http_request_rebuilds_next_page_on_verified_tenant(self):
        foreign = "https://foreign.example.test/api/v4/contacts/901/notes?page=90"
        self.pages[1] = note_page([note(ACCOUNT + 1, created_by=0)], next_href=foreign)

        def open_get(request, timeout):
            url = urlsplit(request.full_url)
            self.assertEqual((url.scheme, url.netloc, url.fragment, timeout), ("https", AMO, "", 10))
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.get_header("Authorization"), "Bearer " + TOKEN_B)
            self.assertIsNone(request.data)
            params = parse_qs(url.query, strict_parsing=True)
            self.assertTrue(all(len(items) == 1 for items in params.values()))
            query = {key: int(items[0]) if key in ("page", "limit") else items[0] for key, items in params.items()}
            return HTTPResult(json.dumps(self.provider(url.netloc, url.path, query, TOKEN_B)).encode())

        args = {"lead": self.reference(B), "limit": 1}
        with patch.object(crm._OPENER, "open", side_effect=open_get) as opened:
            first = self.list_notes(args, subject=B, get=crm._get)
            self.assertEqual((first["notes"], first["scanned"], first["next_page"]), ([], 1, 2))
            self.assertTrue(first["has_more"])
            second = self.list_notes({**args, "page": first["next_page"]}, subject=B, get=crm._get)
            self.assertEqual(second["notes"][0]["id"], str(NOTE_ID))
            self.assertIsNone(second["next_page"])
            self.assertEqual(opened.call_count, 6)
        self.assertNotIn(foreign, json.dumps(first))

    def test_reference_rejects_another_subject_client_tenant_or_generation_before_get(self):
        args = {"lead": self.reference()}
        for caller in ({"subject": B}, {"client": TELEGRAM}):
            with self.subTest(caller=caller), self.assertRaisesRegex(crm.ProviderError, "^kommo_stale_lead_ref$"):
                self.list_notes(args, **caller)
        original = self.bindings[A, HOME]
        for changes in ({"tenant_host": AMO}, {"generation": 2}, {"account_id": ACCOUNT + 1}):
            self.bindings[A, HOME] = replace(original, **changes)
            with self.subTest(changes=changes), self.assertRaisesRegex(crm.ProviderError, "^kommo_stale_lead_ref$"):
                self.list_notes(args)
        self.assertEqual(self.calls, [])

    def test_oauth_account_and_selected_lead_must_be_verified_before_reading_any_notes(self):
        for fields, code in (({"id": ACCOUNT + 1}, "kommo_account_mismatch"),
                             ({"subdomain": "other"}, "kommo_tenant_mismatch")):
            self.account_fields = fields
            self.calls.clear()
            with self.subTest(fields=fields), self.assertRaisesRegex(crm.ProviderError, f"^{code}$"):
                self.list_notes()
            self.assertEqual([call[1] for call in self.calls], [crm.ACCOUNT_PATH])
        self.account_fields = {}
        for fields, code in (({"account_id": ACCOUNT + 1}, "kommo_account_mismatch"),
                             ({"id": LEAD + 1}, "kommo_record_unavailable"),
                             ({"is_deleted": True}, "kommo_record_unavailable")):
            self.lead_fields = fields
            self.calls.clear()
            with self.subTest(fields=fields), self.assertRaisesRegex(crm.ProviderError, f"^{code}$"):
                self.list_notes()
            self.assertEqual([call[1] for call in self.calls], [crm.ACCOUNT_PATH, LEAD_PATH])

    def test_rejects_mixed_account_lead_and_note_type_even_if_a_row_would_be_omitted(self):
        invalid_rows = (
            (note(ACCOUNT + 1, id=9902, created_by=0), "kommo_account_mismatch"),
            (note(id=9902, entity_id=LEAD + 1), "kommo_note_outside_lead"),
            (note(id=9902, entity_type="contacts"), "kommo_note_outside_lead"),
            (note(id=9902, note_type="service_message"), "kommo_note_filter_mismatch"),
        )
        for row, code in invalid_rows:
            self.pages[1] = note_page([note(), row])
            with self.subTest(code=code), self.assertRaisesRegex(crm.ProviderError, f"^{code}$"):
                self.list_notes()

    def test_rejects_wrong_page_duplicate_ids_and_malformed_text_or_timestamps(self):
        invalid_pages = (
            note_page([note(), note(id=str(NOTE_ID))]),
            note_page([note()], number=2),
            {"_embedded": {}},
            note_page([note(params={"text": [HIDDEN]})]),
            note_page([note(updated_at=False)]),
            note_page([note()] * 11),
        )
        for response in invalid_pages:
            self.pages[1] = response
            with self.subTest(response=response), self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_lead_note_page$"):
                self.list_notes()

    def test_last_page_and_text_length_cap_output(self):
        self.pages[10] = note_page([
            note(id=NOTE_ID + i, params={"text": "Ж" * 513, "extra": HIDDEN}) for i in range(10)
        ], number=10, next_href="https://foreign.example.test/")
        result = self.list_notes({"lead": self.reference(), "page": 10, "limit": 10})
        self.assertEqual(len(result["notes"]), 10)
        self.assertTrue(all(row["text"] == "Ж" * 512 and row["text_truncated"] for row in result["notes"]))
        self.assertTrue(result["has_more"])
        self.assertIsNone(result["next_page"])
        self.assertNotIn(HIDDEN, json.dumps(result))
        self.assertEqual(len(self.calls), 3)

    def test_invalid_page_size_lead_and_caller_filters_are_rejected_before_authorization(self):
        for field in ("page", "limit"):
            for value in (0, 11, False, "1"):
                with self.subTest(field=field, value=value), self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_pagination$"):
                    self.list_notes({"lead": self.reference(), field: value})
        for args in ({}, {"lead": self.reference(), "url": "https://foreign.example.test"},
                     {"lead": self.reference(), "filter[note_type][]": "call_in"}, {"lead": self.reference(), "tenant": AMO}):
            with self.subTest(args=args), self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_arguments$"):
                self.list_notes(args)
        with self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_id$"):
            self.list_notes({"lead": {**self.reference(), "id": "../contacts"}})
        self.assertEqual(self.resolved, [])
        self.assertEqual(self.calls, [])

    def test_missing_revoked_or_changed_grant_discards_results(self):
        with self.assertRaisesRegex(crm.ProviderError, "^kommo_not_authorized$"):
            self.list_notes(resolve=lambda *_: None)
        self.assertEqual(self.calls, [])
        for stop in range(2, 8):
            self.calls.clear()
            self.resolved.clear()

            def revoke(subject, client, operation):
                binding = self.resolve(subject, client, operation)
                return None if len(self.resolved) == stop else binding

            with self.subTest(stop=stop), self.assertRaisesRegex(crm.ProviderError, "^kommo_not_authorized$"):
                self.list_notes(resolve=revoke)
            self.assertEqual(len(self.calls), (stop - 1) // 2)

        self.calls.clear()

        def remap_after_provider_read(subject, client, operation):
            binding = self.resolve(subject, client, operation)
            return replace(binding, generation=binding.generation + 1) if len(self.calls) == 3 else binding

        with self.assertRaisesRegex(crm.ProviderError, "^kommo_authority_changed$"):
            self.list_notes(resolve=remap_after_provider_read)
        self.assertEqual(len(self.calls), 3)
        self.calls.clear()
        with self.assertRaisesRegex(crm.ProviderError, "^kommo_binding_expired$"):
            self.list_notes(now=lambda: NOW + 60 if len(self.calls) == 3 else NOW)
        self.assertEqual(len(self.calls), 3)

    def test_http_empty_page_not_found_and_response_limit_stay_distinct(self):
        account = {"id": ACCOUNT, "subdomain": KOMMO.split(".")[0]}
        no_content = HTTPResult(b"")
        no_content.status = 204
        missing = HTTPError("https://fixture.invalid", 404, HIDDEN, {}, HTTPResult(HIDDEN.encode()))
        large = HTTPResult(b" " * (crm.MAX_BODY + 1))
        for response, code in ((no_content, None), (missing, "kommo_not_found"), (large, "kommo_response_too_large")):
            replies = [HTTPResult(json.dumps(value).encode()) for value in (account, lead())] + [response]
            with self.subTest(code=code), patch.object(crm._OPENER, "open", side_effect=replies) as opened:
                if code is None:
                    empty = self.list_notes(get=crm._get)
                    self.assertEqual((empty["notes"], empty["scanned"], empty["has_more"]), ([], 0, False))
                else:
                    with self.assertRaisesRegex(crm.ProviderError, f"^{code}$"):
                        self.list_notes(get=crm._get)
                self.assertEqual(opened.call_count, 3)

    def test_core_bridge_uses_the_same_resource_and_explicit_notes_grant(self):
        authority = Authority()
        principal = {"subject": A, "client": HOME, "session": "fixture",
                     "resource": "https://api.lenarsalimov.ru/luch/core/mcp"}
        binding = replace(self.bindings[A, HOME], expires_at=int(time()) + 600)
        authority.grant(principal, crm.LIST_LEAD_TASKS, binding)
        args = {"lead": self.reference()}
        account = {"id": ACCOUNT, "subdomain": KOMMO.split(".")[0]}
        replies = [HTTPResult(json.dumps(value).encode()) for value in (account, lead(), note_page([note()]))]
        with patch.object(crm._OPENER, "open", side_effect=replies) as opened:
            self.assertEqual(bridge.dispatch(req(OPERATION, args, p=principal), authority),
                             {"ok": False, "error": "provider_not_authorized"})
            authority.grant(principal, OPERATION, binding)
            missing = {key: value for key, value in principal.items() if key != "resource"}
            foreign = {**principal, "resource": "https://foreign.example.test/mcp"}
            other_port = {**principal, "resource": "https://api.lenarsalimov.ru/luch/mcp"}
            for bad in (missing, foreign):
                self.assertEqual(bridge.dispatch(req(OPERATION, args, p=bad), authority),
                                 {"ok": False, "error": "provider_invalid_principal"})
            self.assertEqual(bridge.dispatch(req(OPERATION, args, p=other_port), authority),
                             {"ok": False, "error": "provider_not_authorized"})
            opened.assert_not_called()
            authority.calls.clear()
            result = bridge.dispatch(req(OPERATION, args, p=principal), authority)
            self.assertTrue(result["ok"])
            self.assertEqual(result["result"]["lead_ref"], self.reference())
            self.assertEqual(opened.call_count, 3)
        self.assertEqual(authority.calls, [(principal, OPERATION)] * 9)

    def test_r5_batch_catalog_requires_the_exact_candidate_and_telegram_binding(self):
        principal = {"subject": A, "client": TELEGRAM, "session": "fixture",
                     "resource": "https://api.lenarsalimov.ru/luch/mcp"}
        binding = replace(self.bindings[A, TELEGRAM], expires_at=int(time()) + 600)
        authority = Batch([])
        authority.grant(principal, OPERATION, binding)
        catalog = req("__catalog", p=principal)
        self.assertEqual(bridge.dispatch(catalog, authority)["result"]["granted_tools"], [])
        self.assertEqual(authority.calls, [])
        authority.rows = [OPERATION]
        authority.grant(principal, OPERATION, replace(binding, client=HOME))
        self.assertEqual(bridge.dispatch(catalog, authority)["result"]["granted_tools"], [])
        authority.grant(principal, OPERATION, binding)
        self.assertEqual(bridge.dispatch(catalog, authority)["result"]["granted_tools"], [OPERATION])
        self.assertEqual(authority.batches, [principal] * 3)
        self.assertEqual(authority.calls, [(principal, OPERATION)] * 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
