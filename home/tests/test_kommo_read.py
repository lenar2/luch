from dataclasses import replace
from io import BytesIO
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from home.app import core_mcp, kommo_read as crm, unified_inbox as inbox


A, B = "account-a", "account-b"
HOME, TELEGRAM = "home", "telegram"
KOMMO, AMO = "fixture-one.kommo.com", "fixture-two.amocrm.ru"
TOKEN_A, TOKEN_B = "synthetic-kommo-token-a", "synthetic-kommo-token-b"
NOW = 1_800_000_000
ACCOUNT, LEAD, CONTACT = 81, 901, 104
ACCOUNT_PATH = "/api/v4/account"
LEAD_PATH = f"/api/v4/leads/{LEAD}"
CONTACT_PATH = f"/api/v4/contacts/{CONTACT}"
HIDDEN = "fixture-provider-hidden-field"


class HTTPResult(BytesIO):
    status = 200
    headers = {"Content-Type": "application/hal+json"}


class KommoReadTest(unittest.TestCase):
    def setUp(self):
        self.bindings = {
            (A, HOME): crm.Binding(A, HOME, "kommo-a", 1, KOMMO, ACCOUNT, True, NOW + 60, TOKEN_A),
            (B, HOME): crm.Binding(B, HOME, "kommo-b", 1, AMO, ACCOUNT + 1, True, NOW + 60, TOKEN_B),
        }
        self.bindings[A, TELEGRAM] = replace(self.bindings[A, HOME], client=TELEGRAM)
        self.calls = []
        self.resolved = []
        socket = self.enterContext(patch("socket.socket", side_effect=AssertionError("network forbidden")))
        self.addCleanup(socket.assert_not_called)

    def resolve(self, subject, client, operation):
        self.resolved.append((subject, client, operation))
        return self.bindings.get((subject, client))

    def provider(self, host, path, query, token):
        self.calls.append((host, path, query, token))
        tenant, account = {TOKEN_A: (KOMMO, ACCOUNT), TOKEN_B: (AMO, ACCOUNT + 1)}[token]
        if path == ACCOUNT_PATH and query == {}:
            return {"id": account, "subdomain": tenant.split(".", 1)[0], "name": HIDDEN}
        self.assertEqual(host, tenant)
        if path == LEAD_PATH and query == {"with": "contacts"}:
            return {"id": LEAD, "account_id": account, "name": "Запрос", "pipeline_id": 240,
                    "status_id": 42, "responsible_user_id": 103, "updated_at": NOW,
                    "_embedded": {"contacts": [{"id": CONTACT, "is_main": True}]},
                    "_links": {"self": {"href": HIDDEN}}, "custom_fields_values": HIDDEN}
        if path == CONTACT_PATH and query == {"with": "leads"}:
            return {"id": CONTACT, "account_id": account, "name": "Клиент", "responsible_user_id": 103,
                    "updated_at": NOW, "_embedded": {"leads": [{"id": LEAD}]},
                    "custom_fields_values": [{"field_code": "PHONE", "values": [{"value": HIDDEN}]}]}
        raise AssertionError("unexpected CRM route or query")

    def reference(self, subject=A, client=HOME):
        binding = self.bindings[subject, client]
        return {"provider": "kommo", "id": str(LEAD), "connection": inbox._connection_ref(
            binding, "kommo", [binding.tenant_host, str(binding.account_id)])}

    def call(self, operation, args, *, subject=A, client=HOME, get=None, resolve=None, now=lambda: NOW):
        return crm.execute(subject, client, operation, args, resolve=resolve or self.resolve,
                           get=get or self.provider, now=now)

    def modified(self, path, **changes):
        def get(host, requested_path, query, token):
            result = self.provider(host, requested_path, query, token)
            return {**result, **changes} if requested_path == path else result
        return get

    def test_selected_lead_metadata_is_tenant_scoped_and_uses_core_reference(self):
        result = self.call(crm.READ_LEAD, {"lead_id": str(LEAD)})
        self.assertEqual(result, {"provider": "kommo", "lead_ref": self.reference(), "lead": {
            "id": str(LEAD), "name": "Запрос", "pipeline_id": "240", "status_id": "42",
            "responsible_user_id": "103", "updated_at": NOW}, "linked_contacts": [
            {"id": str(CONTACT), "is_main": True}], "contacts_truncated": False})
        self.assertEqual(self.calls, [(KOMMO, ACCOUNT_PATH, {}, TOKEN_A),
                                      (KOMMO, LEAD_PATH, {"with": "contacts"}, TOKEN_A)])
        self.assertEqual(self.resolved, [(A, HOME, crm.READ_LEAD)] * 5)

    def test_linked_contact_metadata_for_amocrm_rechecks_both_relationships(self):
        reference = self.reference(B)
        result = self.call(crm.READ_CONTACT, {"lead": reference, "contact_id": str(CONTACT)}, subject=B)
        self.assertEqual(result, {"provider": "kommo", "lead_ref": reference, "contact": {
            "id": str(CONTACT), "name": "Клиент", "responsible_user_id": "103", "updated_at": NOW}})
        self.assertEqual(self.calls, [(AMO, ACCOUNT_PATH, {}, TOKEN_B),
                                      (AMO, LEAD_PATH, {"with": "contacts"}, TOKEN_B),
                                      (AMO, CONTACT_PATH, {"with": "leads"}, TOKEN_B)])
        self.assertEqual(self.resolved, [(B, HOME, crm.READ_CONTACT)] * 7)

    def test_missing_forward_or_reverse_link_discards_contact(self):
        args = {"lead": self.reference(), "contact_id": str(CONTACT)}
        for path, key, count in ((LEAD_PATH, "contacts", 2), (CONTACT_PATH, "leads", 3)):
            self.calls.clear()
            with self.subTest(path=path), self.assertRaisesRegex(crm.ProviderError, "^kommo_contact_not_linked$"):
                self.call(crm.READ_CONTACT, args, get=self.modified(path, _embedded={key: []}))
            self.assertEqual(len(self.calls), count)

    def test_denies_foreign_or_missing_provider_record_even_if_links_match(self):
        for path in (LEAD_PATH, CONTACT_PATH):
            for fields, error in (({"account_id": ACCOUNT + 1}, "kommo_account_mismatch"),
                                  ({"id": 5}, "kommo_record_unavailable"),
                                  ({"is_deleted": True}, "kommo_record_unavailable")):
                with self.subTest(path=path, fields=fields), self.assertRaisesRegex(crm.ProviderError, f"^{error}$"):
                    self.call(crm.READ_CONTACT, {"lead": self.reference(), "contact_id": str(CONTACT)},
                              get=self.modified(path, **fields))

    def test_lead_contacts_must_be_well_formed_and_unique(self):
        for contacts in (None, {}, ["contact"], [{"id": CONTACT}, {"id": str(CONTACT)}]):
            with self.subTest(contacts=contacts), self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_relationships$"):
                self.call(crm.READ_LEAD, {"lead_id": LEAD}, get=self.modified(LEAD_PATH, _embedded={"contacts": contacts}))

    def test_actual_oauth_account_and_subdomain_are_proved_before_entity_get(self):
        original = self.bindings[A, HOME]
        self.bindings[A, HOME] = replace(original, token=TOKEN_B)
        with self.assertRaisesRegex(crm.ProviderError, "^kommo_account_mismatch$"):
            self.call(crm.READ_LEAD, {"lead_id": LEAD})
        self.assertEqual(self.calls, [(KOMMO, ACCOUNT_PATH, {}, TOKEN_B)])
        self.calls.clear()
        self.bindings[A, HOME] = original
        with self.assertRaisesRegex(crm.ProviderError, "^kommo_tenant_mismatch$"):
            self.call(crm.READ_LEAD, {"lead_id": LEAD}, get=self.modified(ACCOUNT_PATH, subdomain="other"))
        self.assertEqual(self.calls, [(KOMMO, ACCOUNT_PATH, {}, TOKEN_A)])

    def test_resolver_host_must_be_exact_crm_tenant_before_bearer_is_used(self):
        original = self.bindings[A, HOME]
        for host in ("kommo.com", "one.two.kommo.com", KOMMO + ".example.test", KOMMO + ":443",
                     "user@" + KOMMO, "https://" + KOMMO, KOMMO + "/path", KOMMO + "?q=1", KOMMO + "."):
            with self.subTest(host=host), self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_tenant$"):
                self.call(crm.READ_LEAD, {"lead_id": LEAD}, resolve=lambda *_: replace(original, tenant_host=host))
        self.assertEqual(self.calls, [])

    def test_cross_subject_client_or_new_connection_cannot_use_old_lead_ref(self):
        args = {"lead": self.reference(), "contact_id": CONTACT}
        for selection in ({"subject": B}, {"client": TELEGRAM}):
            with self.subTest(selection=selection), self.assertRaisesRegex(crm.ProviderError, "^kommo_stale_lead_ref$"):
                self.call(crm.READ_CONTACT, args, **selection)
        original = self.bindings[A, HOME]
        for change in ({"generation": 2}, {"tenant_host": AMO}, {"account_id": ACCOUNT + 1}):
            self.bindings[A, HOME] = replace(original, **change)
            with self.subTest(change=change), self.assertRaisesRegex(crm.ProviderError, "^kommo_stale_lead_ref$"):
                self.call(crm.READ_CONTACT, args)
        self.assertEqual(self.calls, [])

    def test_current_subject_client_core_operation_and_oauth_permission_are_required(self):
        original = self.bindings[A, HOME]
        for binding in (None, replace(original, subject=B), replace(original, client=TELEGRAM),
                        replace(original, oauth_account_data=False), replace(original, generation=0),
                        replace(original, token="fake\r\nAuthorization: bypass")):
            with self.subTest(binding=binding), self.assertRaisesRegex(crm.ProviderError, "^kommo_not_authorized$"):
                self.call(crm.READ_LEAD, {"lead_id": LEAD}, resolve=lambda *_: binding)

        def lead_only(subject, client, operation):
            return self.resolve(subject, client, operation) if operation == crm.READ_LEAD else None

        with self.assertRaisesRegex(crm.ProviderError, "^kommo_not_authorized$"):
            self.call(crm.READ_CONTACT, {"lead": self.reference(), "contact_id": CONTACT}, resolve=lead_only)
        self.assertEqual(self.calls, [])

    def test_revoke_after_any_provider_get_discards_output_in_both_operations(self):
        original = self.bindings[A, HOME]
        for op, args, steps in ((crm.READ_LEAD, {"lead_id": LEAD}, 2),
                                (crm.READ_CONTACT, {"lead": self.reference(), "contact_id": CONTACT}, 3)):
            for stop in range(1, steps + 1):
                self.calls.clear()
                self.bindings[A, HOME] = original

                def revoke(*parameters):
                    result = self.provider(*parameters)
                    if len(self.calls) == stop:
                        del self.bindings[A, HOME]
                    return result

                with self.subTest(op=op, stop=stop), self.assertRaisesRegex(crm.ProviderError, "^kommo_not_authorized$"):
                    self.call(op, args, get=revoke)
                self.assertEqual(len(self.calls), stop)

    def test_rebound_generation_after_get_stops_before_follow_up(self):
        original = self.bindings[A, HOME]

        def rebind(*parameters):
            result = self.provider(*parameters)
            self.bindings[A, HOME] = replace(original, generation=2)
            return result

        with self.assertRaisesRegex(crm.ProviderError, "^kommo_authority_changed$"):
            self.call(crm.READ_LEAD, {"lead_id": LEAD}, get=rebind)
        self.assertEqual(len(self.calls), 1)

    def test_expired_before_request_and_while_contact_get_is_in_flight(self):
        with self.assertRaisesRegex(crm.ProviderError, "^kommo_binding_expired$"):
            self.call(crm.READ_LEAD, {"lead_id": LEAD}, now=lambda: NOW + 60)
        self.assertEqual(self.calls, [])
        with self.assertRaisesRegex(crm.ProviderError, "^kommo_binding_expired$"):
            self.call(crm.READ_CONTACT, {"lead": self.reference(), "contact_id": CONTACT},
                      now=lambda: NOW + 60 if len(self.calls) == 3 else NOW)
        self.assertEqual(len(self.calls), 3)

    def test_only_selected_ids_and_two_read_operations_are_accepted(self):
        for value in (True, None, 1.5, 0, -1, "01", "../42", "42?with=foo", "９", crm.MAX_ID + 1, str(crm.MAX_ID + 1)):
            with self.subTest(value=value), self.assertRaisesRegex(crm.ProviderError, "^kommo_invalid_id$"):
                self.call(crm.READ_LEAD, {"lead_id": value})
        for operation, args in (("kommo_create_lead", {"lead_id": LEAD}),
                                (crm.READ_LEAD, {"lead_id": LEAD, "url": "https://other.invalid"}),
                                (crm.READ_CONTACT, {"lead": self.reference(), "contact_id": "9/../../wrong"}),
                                (crm.READ_CONTACT, {"lead": {**self.reference(), "token": TOKEN_B}, "contact_id": CONTACT})):
            with self.subTest(operation=operation, args=args), self.assertRaises(crm.ProviderError):
                self.call(operation, args)
        self.assertEqual(self.resolved, [])
        self.assertEqual(self.calls, [])

    def test_output_limits_and_64_bit_ids_preserve_exact_strings(self):
        contacts = [{"id": i, "is_main": i == 1} for i in range(1, crm.MAX_CONTACT_REFS + 2)]

        def get(host, path, query, token):
            if path == ACCOUNT_PATH:
                return self.provider(host, path, query, token)
            self.assertEqual(path, f"/api/v4/leads/{crm.MAX_ID}")
            return {"id": crm.MAX_ID, "account_id": ACCOUNT, "name": "文" * 600,
                    "_embedded": {"contacts": contacts}, "custom_fields_values": HIDDEN}

        result = self.call(crm.READ_LEAD, {"lead_id": str(crm.MAX_ID)}, get=get)
        self.assertEqual(result["lead_ref"]["id"], str(crm.MAX_ID))
        self.assertEqual(result["lead"]["id"], str(crm.MAX_ID))
        self.assertEqual(result["lead"]["name"], "文" * 512)
        self.assertEqual(len(result["linked_contacts"]), crm.MAX_CONTACT_REFS)
        self.assertEqual(result["linked_contacts"][0], {"id": "1", "is_main": True})
        self.assertEqual(result["linked_contacts"][-1], {"id": str(crm.MAX_CONTACT_REFS), "is_main": False})
        self.assertTrue(result["contacts_truncated"])
        self.assertNotIn(HIDDEN, json.dumps(result))

    def test_transport_uses_fixed_https_get_and_bounded_body(self):
        def open_get(request, timeout):
            url = urlsplit(request.full_url)
            self.assertEqual((url.scheme, url.netloc, url.fragment, timeout), ("https", KOMMO, "", 10))
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.get_header("Authorization"), "Bearer " + TOKEN_A)
            self.assertIsNone(request.data)
            query = {key: values[0] for key, values in parse_qs(url.query).items()}
            return HTTPResult(json.dumps(self.provider(url.netloc, url.path, query, TOKEN_A)).encode())

        with patch.object(crm._OPENER, "open", side_effect=open_get) as opened:
            self.call(crm.READ_CONTACT, {"lead": self.reference(), "contact_id": CONTACT}, get=crm._get)
        self.assertEqual([call.args[0].full_url for call in opened.call_args_list], [
            f"https://{KOMMO}{ACCOUNT_PATH}", f"https://{KOMMO}{LEAD_PATH}?with=contacts",
            f"https://{KOMMO}{CONTACT_PATH}?with=leads"])
        self.assertTrue(any(isinstance(handler, core_mcp.NoRedirect) for handler in crm._OPENER.handlers))
        with patch.object(crm._OPENER, "open", return_value=HTTPResult(b" " * (crm.MAX_BODY + 1))):
            with self.assertRaisesRegex(crm.ProviderError, "^kommo_response_too_large$"):
                self.call(crm.READ_LEAD, {"lead_id": LEAD}, get=crm._get)

    def test_http_errors_and_no_content_are_explicit_and_never_retried(self):
        for status, code in ((302, "kommo_http_302"), (401, "kommo_provider_auth_required"),
                             (403, "kommo_provider_access_denied"), (404, "kommo_not_found"), (429, "kommo_throttled")):
            body = HTTPResult(HIDDEN.encode())
            error = HTTPError("https://invalid.test", status, HIDDEN, {"Location": "https://invalid.test"}, body)
            with self.subTest(status=status), patch.object(crm._OPENER, "open", side_effect=error) as opened:
                with self.assertRaisesRegex(crm.ProviderError, f"^{code}$"):
                    self.call(crm.READ_LEAD, {"lead_id": LEAD}, get=crm._get)
                opened.assert_called_once()
                self.assertTrue(body.closed)
        no_content = HTTPResult(b"")
        no_content.status = 204
        with patch.object(crm._OPENER, "open", return_value=no_content) as opened:
            with self.assertRaisesRegex(crm.ProviderError, "^kommo_not_found$"):
                self.call(crm.READ_LEAD, {"lead_id": LEAD}, get=crm._get)
            opened.assert_called_once()

    def test_core_client_contract_preserves_independent_clients_and_revocation(self):
        endpoint = core_mcp.ENDPOINTS["public"]
        home, telegram = (core_mcp.MCP(endpoint, bearer) for bearer in ("fixture-home", "fixture-tg"))

        def core_open(request, timeout):
            self.assertEqual(request.full_url, endpoint)
            client = {"Bearer fixture-home": HOME, "Bearer fixture-tg": TELEGRAM}[request.get_header("Authorization")]
            rpc = json.loads(request.data)
            if rpc["method"] == "tools/list":
                granted = (A, client) in self.bindings
                result = {"tools": [{"name": name, **descriptor, "_meta": {"luch/enabled": granted,
                    "luch/availability": "AVAILABLE" if granted else "UNAVAILABLE"}}
                    for name, descriptor in crm.DESCRIPTORS.items()]}
            else:
                self.assertEqual(rpc["method"], "tools/call")
                params = rpc["params"]
                try:
                    result = {"structuredContent": self.call(params["name"], params["arguments"], client=client)}
                except crm.ProviderError:
                    result = {"isError": True}
            return HTTPResult(json.dumps({"jsonrpc": "2.0", "id": rpc["id"], "result": result}).encode())

        with patch.object(core_mcp.OPENER, "open", side_effect=core_open):
            self.assertEqual(core_mcp.public_account_tools(home), sorted(crm.OPERATIONS))
            self.assertEqual(core_mcp.public_account_tools(telegram), sorted(crm.OPERATIONS))
            home_ref, tg_ref = [client.call(crm.READ_LEAD, {"lead_id": str(LEAD)})["lead_ref"]
                                for client in (home, telegram)]
            self.assertNotEqual(home_ref["connection"], tg_ref["connection"])
            self.assertEqual(home.call(crm.READ_CONTACT, {"lead": home_ref, "contact_id": str(CONTACT)})["contact"],
                             telegram.call(crm.READ_CONTACT, {"lead": tg_ref, "contact_id": str(CONTACT)})["contact"])
            del self.bindings[A, TELEGRAM]
            self.assertEqual(core_mcp.public_account_tools(telegram), [])
            self.assertEqual(core_mcp.public_account_tools(home), sorted(crm.OPERATIONS))
            with self.assertRaisesRegex(core_mcp.LinkError, "^core_tool_error$"):
                telegram.call(crm.READ_CONTACT, {"lead": tg_ref, "contact_id": str(CONTACT)})
        self.assertEqual(len(self.calls), 10)


if __name__ == "__main__":
    unittest.main(verbosity=2)
