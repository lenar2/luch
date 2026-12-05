from dataclasses import replace
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlsplit

from home.app import kommo_read as crm, unified_inbox as inbox
from .test_kommo_lead_list import lead, page as lead_page
from .test_kommo_read import (A, ACCOUNT, AMO, B, CONTACT, HOME, HTTPResult, KOMMO, LEAD, LEAD_PATH,
                              NOW, TELEGRAM, TOKEN_A, TOKEN_B)


PIPELINE, STATUS = 240, 142
PIPELINE_PATH = f"{crm.PIPELINES_PATH}/{PIPELINE}"
HIDDEN = "fixture-provider-hidden-field"


def stage(account_id=ACCOUNT, pipeline_id=PIPELINE, **changes):
    return {"id": STATUS, "account_id": account_id, "pipeline_id": pipeline_id,
            "name": "Сделка выиграна", "color": "#008800", "descriptions": [HIDDEN], **changes}


class KommoLeadStatusTest(unittest.TestCase):
    def setUp(self):
        self.bindings = {
            (A, HOME): crm.Binding(A, HOME, "kommo-a", 1, KOMMO, ACCOUNT, True, NOW + 60, TOKEN_A),
            (B, HOME): crm.Binding(B, HOME, "kommo-b", 1, AMO, ACCOUNT + 1, True, NOW + 60, TOKEN_B),
        }
        self.bindings[A, TELEGRAM] = replace(self.bindings[A, HOME], client=TELEGRAM)
        self.account_fields = {}
        self.lead_fields = {}
        self.pipeline_fields = {}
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
        tenant, account_id, pipeline_id = {TOKEN_A: (KOMMO, ACCOUNT, PIPELINE),
                                          TOKEN_B: (AMO, ACCOUNT + 1, PIPELINE + 1)}[token]
        self.assertEqual(host, tenant)
        if path == crm.ACCOUNT_PATH:
            self.assertEqual(query, {})
            return {"id": account_id, "subdomain": tenant.split(".", 1)[0], **self.account_fields}
        entity = {**lead(account_id, pipeline_id=pipeline_id, status_id=STATUS), **self.lead_fields}
        if path == crm.LEADS_PATH:
            return lead_page([entity], number=query["page"])
        if path == LEAD_PATH:
            self.assertIn(query, ({}, {"with": "contacts"}))
            return {**entity, "_embedded": {"contacts": [{"id": CONTACT, "name": HIDDEN}]}}
        self.assertEqual(path, f"{crm.PIPELINES_PATH}/{pipeline_id}")
        self.assertEqual(query, {})
        return {"id": pipeline_id, "account_id": str(account_id) if token == TOKEN_A else account_id,
                "name": "Сервис" if token == TOKEN_A else "Поддержка", "is_archive": token == TOKEN_B,
                "_embedded": {"statuses": [stage(account_id, pipeline_id, id=41, name="Квалификация"),
                                          stage(account_id, pipeline_id, name="Сделка выиграна" if token == TOKEN_A else "Закрыто")]},
                "_links": {"self": {"href": "https://foreign.example.test/"}}, **self.pipeline_fields}

    def call(self, operation, args, *, subject=A, client=HOME, get=None, resolve=None, now=lambda: NOW):
        return crm.execute(subject, client, operation, args, resolve=resolve or self.resolve,
                           get=get or self.provider, now=now)

    def read_status(self, args=None, **options):
        if args is None:
            args = {"lead": self.reference(options.get("subject", A), options.get("client", HOME))}
        return self.call(crm.READ_LEAD_STATUS, args, **options)

    def test_existing_lead_ref_reads_only_its_pipeline_and_stage_labels(self):
        reference = self.call(crm.LIST_LEADS, {})["leads"][0]["lead_ref"]
        self.assertEqual(reference, self.reference())
        self.assertEqual(self.call(crm.READ_LEAD, {"lead_id": reference["id"]})["lead_ref"], reference)
        self.calls.clear()
        self.resolved.clear()
        result = self.read_status({"lead": reference})
        self.assertEqual(result, {"provider": "kommo", "lead_ref": reference,
                                  "pipeline": {"id": str(PIPELINE), "name": "Сервис"},
                                  "status": {"id": str(STATUS), "name": "Сделка выиграна"}})
        self.assertEqual(self.calls, [(KOMMO, crm.ACCOUNT_PATH, {}, TOKEN_A), (KOMMO, LEAD_PATH, {}, TOKEN_A),
                                      (KOMMO, PIPELINE_PATH, {}, TOKEN_A)])
        self.assertEqual(self.resolved, [(A, HOME, crm.READ_LEAD_STATUS)] * 7)

    def test_shared_system_status_id_uses_selected_pipeline_on_exact_amocrm_host(self):
        def open_get(request, timeout):
            url = urlsplit(request.full_url)
            self.assertEqual((url.scheme, url.netloc, url.query, url.fragment, timeout), ("https", AMO, "", "", 10))
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.get_header("Authorization"), "Bearer " + TOKEN_B)
            self.assertIsNone(request.data)
            return HTTPResult(json.dumps(self.provider(url.netloc, url.path, {}, TOKEN_B)).encode())

        with patch.object(crm._OPENER, "open", side_effect=open_get) as opened:
            result = self.read_status(subject=B, get=crm._get)
        self.assertEqual(opened.call_count, 3)
        self.assertEqual(result["pipeline"], {"id": str(PIPELINE + 1), "name": "Поддержка"})
        self.assertEqual(result["status"], {"id": str(STATUS), "name": "Закрыто"})

    def test_arguments_accept_only_verified_lead_reference(self):
        ref = self.reference()
        for args in ({}, {"lead": ref, "pipeline_id": PIPELINE}, {"lead": ref, "status_id": STATUS},
                     {"lead": ref, "url": "https://foreign.example.test/"}, {"lead_id": str(LEAD)}):
            with self.subTest(args=args), self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_arguments$"):
                self.read_status(args)
        with self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_id$"):
            self.read_status({"lead": {**ref, "id": "../other"}})
        with self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_lead_ref$"):
            self.read_status({"lead": {**ref, "entity": "contact"}})
        self.assertEqual(self.resolved, [])
        self.assertEqual(self.calls, [])

    def test_wrong_subject_client_and_generation_cannot_reuse_lead_ref(self):
        args = {"lead": self.reference()}
        for options in ({"subject": B}, {"client": TELEGRAM}):
            with self.subTest(options=options), self.assertRaisesRegex(crm.ProviderError, "^kommo_stale_lead_ref$"):
                self.read_status(args, **options)
        self.bindings[A, HOME] = replace(self.bindings[A, HOME], generation=2)
        with self.assertRaisesRegex(crm.ProviderError, "^kommo_stale_lead_ref$"):
            self.read_status(args)
        self.assertEqual(self.calls, [])

    def test_account_and_tenant_are_verified_before_lead_and_pipeline(self):
        for fields, code in (({"id": ACCOUNT + 1}, "kommo_account_mismatch"),
                             ({"subdomain": "wrong"}, "kommo_tenant_mismatch")):
            self.account_fields = fields
            self.calls.clear()
            with self.subTest(fields=fields), self.assertRaisesRegex(crm.ProviderError, f"^{code}$"):
                self.read_status()
            self.assertEqual(self.calls, [(KOMMO, crm.ACCOUNT_PATH, {}, TOKEN_A)])

    def test_unavailable_lead_or_invalid_stage_ids_never_read_pipeline(self):
        for fields, code in (({"id": LEAD + 1}, "kommo_record_unavailable"),
                             ({"account_id": ACCOUNT + 1}, "kommo_account_mismatch"),
                             ({"is_deleted": True}, "kommo_record_unavailable"),
                             ({"pipeline_id": "../other"}, "kommo_lead_status_unavailable"),
                             ({"status_id": True}, "kommo_lead_status_unavailable")):
            self.lead_fields = fields
            self.calls.clear()
            with self.subTest(fields=fields), self.assertRaisesRegex(crm.ProviderError, f"^{code}$"):
                self.read_status()
            self.assertEqual([path for _, path, _, _ in self.calls], [crm.ACCOUNT_PATH, LEAD_PATH])

    def test_wrong_pipeline_record_or_account_is_denied(self):
        for fields, code in (({"id": PIPELINE + 1}, "kommo_record_unavailable"),
                             ({"account_id": ACCOUNT + 1}, "kommo_account_mismatch"),
                             ({"account_id": None}, "kommo_account_mismatch")):
            self.pipeline_fields = fields
            with self.subTest(fields=fields), self.assertRaisesRegex(crm.ProviderError, f"^{code}$"):
                self.read_status()

    def test_current_status_must_belong_to_verified_pipeline_and_account(self):
        for rows, code in (([stage(id=STATUS + 1)], "kommo_lead_status_unavailable"),
                           ([stage(pipeline_id=PIPELINE + 1)], "kommo_status_pipeline_mismatch"),
                           ([stage(account_id=ACCOUNT + 1)], "kommo_account_mismatch"),
                           ([stage(), stage(id=41, account_id=ACCOUNT + 1)], "kommo_account_mismatch"),
                           ([stage(is_deleted=True)], "kommo_record_unavailable")):
            self.pipeline_fields = {"_embedded": {"statuses": rows}}
            with self.subTest(rows=rows), self.assertRaisesRegex(crm.ProviderError, f"^{code}$"):
                self.read_status()

    def test_duplicate_invalid_or_excessive_stages_are_errors(self):
        overflow = [stage(id=index) for index in range(1, crm.MAX_PIPELINE_STATUSES + 2)]
        for embedded in ({}, {"statuses": {}}, {"statuses": [stage(), stage(id=str(STATUS))]},
                         {"statuses": [stage(), None]}, {"statuses": overflow}):
            self.pipeline_fields = {"_embedded": embedded}
            with self.subTest(embedded=embedded), self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_pipeline_statuses$"):
                self.read_status()

    def test_pipeline_and_stage_labels_are_bounded_and_required(self):
        rows = [stage(id=index) for index in range(1, crm.MAX_PIPELINE_STATUSES)]
        rows.append(stage(name="Э" * (crm.MAX_TEXT + 1)))
        self.pipeline_fields = {"name": "В" * (crm.MAX_TEXT + 1), "_embedded": {"statuses": rows}}
        result = self.read_status()
        self.assertEqual(result["pipeline"]["name"], "В" * crm.MAX_TEXT)
        self.assertEqual(result["status"]["name"], "Э" * crm.MAX_TEXT)
        for fields in ({"name": " "}, {"_embedded": {"statuses": [stage(name=None)]}}):
            self.pipeline_fields = fields
            with self.subTest(fields=fields), self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_status_label$"):
                self.read_status()

    def test_lead_read_grant_is_not_status_grant_and_status_grant_is_rechecked_at_each_get(self):
        def lead_only(subject, client, operation):
            return self.resolve(subject, client, operation) if operation == crm.READ_LEAD else None

        with self.assertRaisesRegex(crm.ProviderError, "^kommo_not_authorized$"):
            self.read_status(resolve=lead_only)
        self.assertEqual(self.calls, [])
        for stop in (2, 3, 4, 5, 6, 7):
            self.calls.clear()
            self.resolved.clear()

            def revoke(subject, client, operation):
                binding = self.resolve(subject, client, operation)
                return None if len(self.resolved) == stop else binding

            with self.subTest(stop=stop), self.assertRaisesRegex(crm.ProviderError, "^kommo_not_authorized$"):
                self.read_status(resolve=revoke)
            self.assertEqual(len(self.calls), (stop - 1) // 2)

    def test_expiry_during_pipeline_lookup_discards_its_labels(self):
        with self.assertRaisesRegex(crm.ProviderError, "^kommo_binding_expired$"):
            self.read_status(now=lambda: NOW + 60 if len(self.calls) == 3 else NOW)
        self.assertEqual(len(self.calls), 3)

    def test_missing_pipeline_and_byte_limit_are_explicit_errors(self):
        account = {"id": ACCOUNT, "subdomain": KOMMO.split(".")[0]}
        missing = HTTPError("https://fixture.invalid", 404, HIDDEN, {}, HTTPResult(HIDDEN.encode()))
        large = HTTPResult(b" " * (crm.MAX_BODY + 1))
        for reply, code in ((missing, "kommo_not_found"), (large, "kommo_response_too_large")):
            responses = [HTTPResult(json.dumps(account).encode()),
                         HTTPResult(json.dumps(lead(status_id=STATUS)).encode()), reply]
            with self.subTest(code=code), patch.object(crm._OPENER, "open", side_effect=responses) as opened:
                with self.assertRaisesRegex(crm.ProviderError, f"^{code}$"):
                    self.read_status(get=crm._get)
                self.assertEqual(opened.call_count, 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
