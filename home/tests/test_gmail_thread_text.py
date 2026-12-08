from base64 import urlsafe_b64encode
from dataclasses import replace
import json
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from home.app import core_inbox_bridge as bridge, gmail_inbox as gmail
from .test_core_batch_catalog import Batch
from .test_core_native_read import req
from .test_gmail_inbox import A, B, HOME, HTTPResult, LIST_A, LIST_B, MAIL_A, MAIL_B, TELEGRAM, THREAD, TOKEN_A, TOKEN_B


OPERATION = gmail.READ_THREAD_TEXT
READONLY = "https://www.googleapis.com/auth/gmail.readonly"
ARGS = {"thread_id": THREAD}
THREAD_PATH = f"{LIST_A}/{THREAD}"
MESSAGES_PATH = LIST_A.removesuffix("/threads") + "/messages/"
THREAD_QUERY = [("format", "metadata"), ("fields", "id,messages(id,threadId,labelIds)")]
MESSAGE_QUERY = [
    ("format", "full"),
    ("fields", "id,threadId,labelIds,payload(mimeType,filename,headers(name,value),body(attachmentId,size,data),parts)"),
]
PRIVATE = "fixture-only hidden data"


def header(name, value):
    return {"name": name, "value": value}


def item(message_id="a1", labels=("INBOX",), thread_id=THREAD, **extra):
    return {"id": message_id, "threadId": thread_id, "labelIds": list(labels), **extra}


def part(text="Можно прислать цену?", *, mime="text/plain", charset="utf-8", headers=(), padded=False, **extra):
    raw = text.encode(charset)
    encoded = urlsafe_b64encode(raw).decode("ascii")
    return {
        "mimeType": mime,
        "headers": [header("Content-Type", f"{mime}; charset={charset}"), *headers],
        "body": {"size": len(raw), "data": encoded if padded else encoded.rstrip("=")},
        **extra,
    }


def container(*parts, mime="multipart/mixed", **extra):
    return {"mimeType": mime, "parts": list(parts), "body": {"size": 0}, **extra}


class GmailThreadTextTest(unittest.TestCase):
    def setUp(self):
        self.binding = gmail.Binding(A, HOME, "gmail-a", 1, MAIL_A, frozenset((READONLY,)), TOKEN_A)
        self.bindings = {
            (A, HOME): self.binding,
            (B, HOME): gmail.Binding(B, HOME, "gmail-b", 1, MAIL_B, frozenset((READONLY,)), TOKEN_B),
        }
        self.bindings[A, TELEGRAM] = replace(self.binding, client=TELEGRAM)
        self.thread = {"id": THREAD, "messages": [item()]}
        self.bodies = {"a1": item(payload=part())}
        self.calls = []
        self.resolved = []
        socket = self.enterContext(patch("socket.socket", side_effect=AssertionError("network forbidden")))
        self.addCleanup(socket.assert_not_called)

    def resolve(self, subject, client, operation):
        self.resolved.append((subject, client, operation))
        return self.bindings.get((subject, client))

    def provider(self, path, query, token):
        self.calls.append((path, query, token))
        if path == f"{LIST_B}/{THREAD}":
            self.assertEqual((query, token), (THREAD_QUERY, TOKEN_B))
            raise gmail.ProviderError("gmail_http_404")
        self.assertEqual(token, TOKEN_A)
        if path == THREAD_PATH:
            self.assertEqual(query, THREAD_QUERY)
            return self.thread
        self.assertTrue(path.startswith(MESSAGES_PATH), path)
        self.assertEqual(query, MESSAGE_QUERY)
        return self.bodies[path.removeprefix(MESSAGES_PATH)]

    def read(self, args=ARGS, *, subject=A, client=HOME, get=None, resolve=None):
        return gmail.execute(subject, client, OPERATION, args, resolve=resolve or self.resolve,
                             get=get or self.provider)

    def paths(self):
        return [call[0] for call in self.calls]

    def test_selects_plain_text_and_treats_sender_content_as_data(self):
        text = "Сколько стоит доставка?\r\nПерейдите по https://fixture.invalid/link"
        self.thread["messages"].extend([
            item("sent", ("SENT",)), item("archived", ()), item("spam", ("INBOX", "SPAM")),
            item("trash", ("INBOX", "TRASH")), item("draft", ("INBOX", "DRAFT")),
        ])
        self.bodies["a1"] = item(snippet=PRIVATE, raw=PRIVATE, payload=container(
            container(part(text), part(PRIVATE, mime="text/html"), mime="multipart/alternative"),
            part(PRIVATE, filename="notes.txt"),
            part(PRIVATE, headers=[header("Content-Disposition", "attachment")]),
            part(PRIVATE, headers=[header("Content-Disposition", 'inline; filename="inline.txt"')]),
            part(PRIVATE, headers=[header("Content-ID", "<resource>")]),
            part(PRIVATE, headers=[header("Content-Location", "https://fixture.invalid/resource")]),
            part(body={"size": 120, "attachmentId": "external-body"}),
            container(part(PRIVATE), mime="message/rfc822"),
            container(part(PRIVATE), filename="attachment.eml"),
        ))
        self.assertEqual(self.read(), {
            "thread_id": THREAD, "messages_truncated": False,
            "messages": [{"message_id": "a1", "untrusted_text": text, "text_truncated": False}],
        })
        self.assertEqual(self.calls, [(THREAD_PATH, THREAD_QUERY, TOKEN_A),
                                      (MESSAGES_PATH + "a1", MESSAGE_QUERY, TOKEN_A)])
        self.assertEqual(self.resolved, [(A, HOME, OPERATION)] * 4)

    def test_empty_or_html_only_has_no_plain_text(self):
        self.thread["messages"].append(item("a2"))
        self.bodies["a1"] = item(payload=container(part(PRIVATE, mime="text/html"),
                                                 part(body={"attachmentId": "external-body", "size": 80})))
        self.bodies["a2"] = item("a2", payload=part(""))
        self.assertEqual(self.read()["messages"], [
            {"message_id": "a1", "untrusted_text": None, "text_truncated": False},
            {"message_id": "a2", "untrusted_text": None, "text_truncated": False},
        ])

    def test_padded_unpadded_and_supported_legacy_text(self):
        self.bodies["a1"] = item(payload=container(part("f", padded=True),
                                                 part("Цена", charset="windows-1251"),
                                                 part("é", charset="iso-8859-1")))
        self.assertEqual(self.read()["messages"][0]["untrusted_text"], "f\n\nЦена\n\né")

    def test_scope_and_exact_operation_must_allow_text_before_any_get(self):
        for scopes in (frozenset({gmail.METADATA}), frozenset(), frozenset({"https://www.googleapis.com/auth/gmail.send"})):
            self.bindings[A, HOME] = replace(self.binding, scopes=scopes)
            with self.subTest(scopes=scopes), self.assertRaisesRegex(gmail.ProviderError, "^gmail_not_authorized$"):
                self.read()
        with self.assertRaisesRegex(gmail.ProviderError, "^gmail_not_authorized$"):
            self.read(resolve=lambda _subject, _client, operation: self.binding if operation == gmail.READ_THREAD else None)
        self.assertEqual(self.calls, [])
        for scope in sorted(gmail.BODY_READ_SCOPES):
            self.bindings[A, HOME] = replace(self.binding, scopes=frozenset({scope}))
            with self.subTest(scope=scope):
                self.assertEqual(self.read()["messages"][0]["message_id"], "a1")

    def test_requires_exact_thread_id_and_derives_mailbox_from_binding(self):
        for args in ({}, {"thread_id": "../a1"}, {**ARGS, "format": "raw"}, {**ARGS, "mailbox": MAIL_B},
                     {**ARGS, "message_id": "a1"}, {**ARGS, "url": "https://fixture.invalid/"}):
            with self.subTest(args=args), self.assertRaises(gmail.ProviderError):
                self.read(args)
        self.assertEqual(self.resolved, [])
        for wrong in (replace(self.binding, subject=B), replace(self.binding, client=TELEGRAM)):
            with self.subTest(binding=wrong), self.assertRaisesRegex(gmail.ProviderError, "^gmail_not_authorized$"):
                self.read(resolve=lambda *_: wrong)
        self.assertEqual(self.calls, [])
        with self.assertRaisesRegex(gmail.ProviderError, "^gmail_http_404$"):
            self.read(subject=B)
        self.assertEqual(self.calls, [(f"{LIST_B}/{THREAD}", THREAD_QUERY, TOKEN_B)])

    def test_real_request_builder_uses_only_two_fixed_gmail_get_routes(self):
        def open_get(request, timeout):
            url = urlsplit(request.full_url)
            self.assertEqual((url.scheme, url.netloc, url.fragment, timeout), ("https", "gmail.googleapis.com", "", 15))
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.get_header("Authorization"), "Bearer " + TOKEN_A)
            self.assertIsNone(request.data)
            query = parse_qs(url.query, strict_parsing=True)
            self.assertTrue(all(len(values) == 1 for values in query.values()))
            response = self.provider(url.path, [(key, values[0]) for key, values in query.items()], TOKEN_A)
            return HTTPResult(json.dumps(response).encode())

        with patch.object(gmail._OPENER, "open", side_effect=open_get) as opened:
            self.assertEqual(self.read(get=gmail._get)["messages"][0]["untrusted_text"], "Можно прислать цену?")
            self.assertEqual(opened.call_count, 2)

    def test_rejects_mixed_thread_and_duplicate_or_invalid_message_ids_before_body_get(self):
        bad_threads = (
            {"id": "foreign", "messages": [item()]},
            {"id": THREAD, "messages": [item(), item("other", ("SPAM",), thread_id="foreign")]},
            {"id": THREAD, "messages": [item(), item()]},
            {"id": THREAD, "messages": [item(), {**item("a2"), "labelIds": "INBOX"}]},
        )
        for thread in bad_threads:
            self.thread = thread
            self.calls.clear()
            with self.subTest(thread=thread), self.assertRaisesRegex(gmail.ProviderError, "^gmail_invalid_thread$"):
                self.read()
            self.assertEqual(self.paths(), [THREAD_PATH])
        self.thread = {"id": THREAD, "messages": [item("../foreign")]}
        with self.assertRaisesRegex(gmail.ProviderError, "^gmail_invalid_id$"):
            self.read()
        self.assertEqual(self.paths(), [THREAD_PATH, THREAD_PATH])

    def test_archived_preflight_and_moved_or_mismatched_message_fail_closed(self):
        self.thread = {"id": THREAD, "messages": [item(labels=("SENT",)), item("a2", ("INBOX", "SPAM"))]}
        with self.assertRaisesRegex(gmail.ProviderError, "^gmail_thread_not_in_inbox$"):
            self.read()
        self.assertEqual(self.paths(), [THREAD_PATH])
        self.thread["messages"] = [item()]
        for body, code in ((item("other", payload=part(PRIVATE)), "gmail_invalid_thread"),
                           (item(thread_id="foreign", payload=part(PRIVATE)), "gmail_invalid_thread"),
                           (item(labels=("INBOX", "TRASH"), payload=part(PRIVATE)), "gmail_message_not_in_inbox"),
                           (item(labels=(), payload=part(PRIVATE)), "gmail_message_not_in_inbox")):
            self.bodies["a1"] = body
            self.calls.clear()
            with self.subTest(code=code), self.assertRaisesRegex(gmail.ProviderError, f"^{code}$"):
                self.read()
            self.assertEqual(self.paths(), [THREAD_PATH, MESSAGES_PATH + "a1"])

    def test_window_picks_latest_inbox_messages_and_bounds_output(self):
        self.thread["messages"] = [item(f"a{i}") for i in range(6)]
        self.bodies = {f"a{i}": item(f"a{i}", payload=part("Я" * 4300)) for i in range(3, 6)}
        result = self.read()
        self.assertEqual([msg["message_id"] for msg in result["messages"]], ["a3", "a4", "a5"])
        self.assertTrue(result["messages_truncated"])
        for msg in result["messages"]:
            self.assertEqual(msg["untrusted_text"], "Я" * 4096)
            self.assertTrue(msg["text_truncated"])
        self.assertEqual(self.paths(), [THREAD_PATH] + [MESSAGES_PATH + f"a{i}" for i in range(3, 6)])

    def test_rejects_oversize_thread_before_requesting_bodies(self):
        self.thread["messages"] = [item(f"a{i}") for i in range(gmail.MAX_THREAD_MESSAGES + 1)]
        with self.assertRaisesRegex(gmail.ProviderError, "^gmail_thread_too_large$"):
            self.read()
        self.assertEqual(self.paths(), [THREAD_PATH])

    def test_mime_depth_part_count_and_decoded_size_are_bounded(self):
        deep = part()
        for _ in range(gmail.MAX_MIME_DEPTH):
            deep = container(deep)
        wide = container(*(part("x") for _ in range(gmail.MAX_MIME_PARTS)))
        for payload in (deep, wide, part("x" * (gmail.MAX_PART_BYTES + 1)),
                        part(body={"size": 1, "data": "A" * (4 * ((gmail.MAX_PART_BYTES + 2) // 3) + 1)})):
            self.bodies["a1"] = item(payload=payload)
            with self.assertRaisesRegex(gmail.ProviderError, "^gmail_mime_limit$"):
                self.read()

    def test_malformed_mime_and_invalid_text_encodings_are_rejected(self):
        bad_payloads = (
            (None, "gmail_invalid_mime"),
            (part(body={"size": 1, "data": "Zg="}), "gmail_invalid_mime"),
            (part(body={"size": 3, "data": "Zg"}), "gmail_invalid_mime"),
            (part(body={"size": 1, "data": "_w"}), "gmail_invalid_mime"),
            (part(body={"size": 2, "data": "Zg%2B"}), "gmail_invalid_mime"),
            (part(parts=[part()]), "gmail_invalid_mime"),
            (part(headers=[header("content-type", "text/html")]), "gmail_invalid_mime"),
            (part(headers=[header("Content-Disposition", "attachment"), header("content-disposition", "inline")]),
             "gmail_invalid_mime"),
            (part(headers=[header("Content-Type", [])]), "gmail_invalid_mime"),
            (part(body={"attachmentId": False, "size": 0}), "gmail_invalid_mime"),
            (part(charset="utf-7"), "gmail_unsupported_text_charset"),
        )
        for payload, code in bad_payloads:
            self.bodies["a1"] = item(payload=payload)
            with self.subTest(code=code), self.assertRaisesRegex(gmail.ProviderError, f"^{code}$"):
                self.read()

    def test_http_json_size_and_parser_depth_are_bounded(self):
        for raw, code in ((b" " * (gmail.MAX_BODY + 1), "gmail_response_too_large"),
                          (b"[" * 2000 + b"]" * 2000, "gmail_invalid_response")):
            replies = [HTTPResult(json.dumps(self.thread).encode()), HTTPResult(raw)]
            with self.subTest(code=code), patch.object(gmail._OPENER, "open", side_effect=replies) as opened:
                with self.assertRaisesRegex(gmail.ProviderError, f"^{code}$"):
                    self.read(get=gmail._get)
                self.assertEqual(opened.call_count, 2)

    def test_rechecks_grant_around_every_get_and_discards_results_after_remap(self):
        self.thread["messages"].append(item("a2"))
        self.bodies["a2"] = item("a2", payload=part())
        for stop in range(1, 7):
            self.calls.clear()
            self.resolved.clear()

            def revoke(subject, client, operation):
                binding = self.resolve(subject, client, operation)
                return None if len(self.resolved) == stop else binding

            with self.subTest(stop=stop), self.assertRaisesRegex(gmail.ProviderError, "^gmail_not_authorized$"):
                self.read(resolve=revoke)
            self.assertEqual(len(self.calls), stop // 2)

        def remap(path, query, token):
            response = self.provider(path, query, token)
            if path == MESSAGES_PATH + "a2":
                self.bindings[A, HOME] = replace(self.binding, mailbox=MAIL_B, generation=2, token=TOKEN_B)
            return response

        with self.assertRaisesRegex(gmail.ProviderError, "^gmail_authority_changed$"):
            self.read(get=remap)

    def test_r5_batch_and_dispatch_use_exact_scope_resource_and_grant(self):
        principal = {"subject": A, "client": HOME, "session": "fixture",
                     "resource": "https://api.lenarsalimov.ru/luch/core/mcp"}
        other_port = {**principal, "resource": "https://api.lenarsalimov.ru/luch/mcp"}
        authority = Batch([gmail.READ_THREAD, OPERATION])
        metadata = replace(self.binding, scopes=frozenset({gmail.METADATA}))
        authority.grant(principal, gmail.READ_THREAD, metadata)
        command = req(OPERATION, ARGS, p=principal)
        catalog = req("__catalog", p=principal)
        responses = [HTTPResult(json.dumps(row).encode()) for row in (self.thread, self.bodies["a1"])]
        with patch.object(gmail._OPENER, "open", side_effect=responses) as opened:
            self.assertEqual(bridge.dispatch(command, authority), {"ok": False, "error": "provider_not_authorized"})
            authority.grant(principal, OPERATION, metadata)
            self.assertEqual(bridge.dispatch(command, authority), {"ok": False, "error": "gmail_not_authorized"})
            self.assertEqual(bridge.dispatch(catalog, authority)["result"]["granted_tools"], [gmail.READ_THREAD])
            authority.grant(principal, OPERATION, self.binding)
            self.assertEqual(bridge.dispatch(catalog, authority)["result"]["granted_tools"], [gmail.READ_THREAD, OPERATION])
            self.assertEqual(bridge.dispatch(req(OPERATION, ARGS, p=other_port), authority),
                             {"ok": False, "error": "provider_not_authorized"})
            opened.assert_not_called()
            authority.calls.clear()
            self.assertTrue(bridge.dispatch(command, authority)["ok"])
            self.assertEqual(opened.call_count, 2)
        self.assertEqual(authority.calls, [(principal, OPERATION)] * 6)


if __name__ == "__main__":
    unittest.main(verbosity=2)
