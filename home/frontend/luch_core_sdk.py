"""LUCH Developer SDK: narrow MCP Streamable HTTP client.

No automatic retry of tools/call: a lost response may hide a completed effect.
"""
import http.client
import itertools
import json
import socket
import threading
import urllib.error
import urllib.parse
import urllib.request

MAX_REPLY_BYTES = 1024 * 1024


class LuchMcpError(Exception):
    def __init__(self, code, *, http_status=None, retryable=False, outcome_unknown=False):
        self.code = code
        self.http_status = http_status
        self.retryable = retryable
        self.outcome_unknown = outcome_unknown
        super().__init__(code)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class LuchCore:
    def __init__(self, endpoint, bearer, *, timeout=12, require_https=False):
        parsed = urllib.parse.urlsplit(str(endpoint))
        if (parsed.scheme not in ("http", "https") or not parsed.hostname
                or parsed.username or parsed.password or parsed.fragment
                or any(ord(c) < 32 for c in endpoint)):
            raise ValueError("INVALID_MCP_ENDPOINT")
        if require_https and parsed.scheme != "https":
            raise ValueError("HTTPS_REQUIRED")
        if not isinstance(bearer, str) or not bearer or any(ord(c) < 33 for c in bearer):
            raise ValueError("INVALID_BEARER")
        if not 0 < timeout <= 120:
            raise ValueError("INVALID_TIMEOUT")
        self.endpoint = endpoint
        self.bearer = bearer
        self.timeout = timeout
        self._ids = itertools.count(1)
        self._lock = threading.Lock()
        self._opener = urllib.request.build_opener(_NoRedirect)

    @staticmethod
    def _decode_response(data, content_type, request_id):
        try:
            decoded = data.decode("utf-8")
            if "text/event-stream" in content_type.lower():
                records = []
                parts = []
                lines = decoded.replace("\r\n", "\n").replace("\r", "\n").split("\n")
                # The final split item is not a terminated line. EOF cannot dispatch an event.
                for line in lines[:-1]:
                    if line.startswith("data:"):
                        parts.append(line[5:].lstrip(" "))
                    elif line == "" and parts:
                        payload = "\n".join(parts)
                        parts = []
                        if payload != "[DONE]":
                            records.append(json.loads(payload))
                candidates = records
            else:
                candidates = [json.loads(decoded)]
            matched = [entry for entry in candidates
                       if isinstance(entry, dict) and not isinstance(entry.get("id"), bool)
                       and entry.get("id") == request_id]
            if len(matched) == 0:
                raise LuchMcpError("MCP_RESPONSE_ID_MISMATCH")
            if len(matched) != 1:
                raise LuchMcpError("MCP_RESPONSE_DUPLICATE_ID")
            reply = matched[0]
            if reply.get("jsonrpc") != "2.0":
                raise LuchMcpError("MCP_PROTOCOL_ERROR")
            if ("result" in reply) == ("error" in reply):
                raise LuchMcpError("MCP_RESPONSE_SHAPE_INVALID")
            return reply
        except LuchMcpError:
            raise
        except (UnicodeDecodeError, ValueError, TypeError, KeyError):
            raise LuchMcpError("MCP_INVALID_RESPONSE") from None

    def request(self, method, params=None):
        with self._lock:
            request_id = next(self._ids)
        call_may_have_effect = method == "tools/call"
        payload = {"jsonrpc": "2.0", "id": request_id,
                   "method": method, "params": params if params is not None else {}}
        http_req = urllib.request.Request(
            self.endpoint, data=json.dumps(payload, separators=(",", ":")).encode("utf-8"),
            headers={"Authorization": "Bearer " + self.bearer,
                     "Content-Type": "application/json",
                     "Accept": "application/json,text/event-stream"},
            method="POST")
        args = params.get("arguments") if isinstance(params, dict) else None
        artifact_read = (method == "tools/call" and isinstance(params, dict)
                         and params.get("name") == "job_status" and isinstance(args, dict)
                         and args.get("view") == "artifact-bytes-v1")
        reply_limit = 4 * MAX_REPLY_BYTES if artifact_read else MAX_REPLY_BYTES
        try:
            with self._opener.open(http_req, timeout=self.timeout) as response:
                status = response.status
                content_type = response.headers.get("Content-Type", "application/json")
                body = response.read(reply_limit + 1)
        except urllib.error.HTTPError as exc:
            code = exc.code
            uncertain = call_may_have_effect and (
                200 <= code < 300 or 300 <= code < 400 or
                code in (408, 425, 429, 500, 502, 503, 504))
            raise LuchMcpError(
                "HTTP_" + str(code), http_status=code,
                retryable=(not call_may_have_effect and code in (429, 500, 502, 503, 504)),
                outcome_unknown=uncertain) from None
        except (urllib.error.URLError, TimeoutError, socket.timeout,
                http.client.HTTPException, OSError):
            raise LuchMcpError(
                "TRANSPORT_UNAVAILABLE",
                retryable=not call_may_have_effect,
                outcome_unknown=call_may_have_effect) from None
        if status != 200:
            uncertain = call_may_have_effect and (
                200 <= status < 300 or 300 <= status < 400 or
                status in (408, 425, 429, 500, 502, 503, 504))
            raise LuchMcpError("HTTP_" + str(status), http_status=status,
                               retryable=False, outcome_unknown=uncertain)
        if len(body) > reply_limit:
            raise LuchMcpError("MCP_RESPONSE_TOO_LARGE",
                               outcome_unknown=call_may_have_effect)
        try:
            reply = self._decode_response(body, content_type, request_id)
        except LuchMcpError as exc:
            if call_may_have_effect:
                exc.outcome_unknown = True
            raise
        if "error" in reply:
            err = reply.get("error")
            code = err.get("code") if isinstance(err, dict) else None
            raise LuchMcpError(
                "MCP_REMOTE_ERROR" + (":" + str(code) if code is not None else ""),
                outcome_unknown=call_may_have_effect)
        result = reply.get("result")
        if not isinstance(result, dict):
            raise LuchMcpError("MCP_RESULT_INVALID",
                               outcome_unknown=call_may_have_effect)
        if result.get("isError") is True:
            raise LuchMcpError("MCP_TOOL_REPORTED_ERROR",
                               outcome_unknown=call_may_have_effect)
        return result

    def tools(self):
        value = self.request("tools/list").get("tools")
        if not isinstance(value, list) or any(
                not isinstance(tool, dict) or not isinstance(tool.get("name"), str)
                for tool in value):
            raise LuchMcpError("MCP_TOOLS_INVALID")
        return [tool["name"] for tool in value]

    def call(self, tool, **arguments):
        if not isinstance(tool, str) or not tool:
            raise ValueError("INVALID_TOOL_NAME")
        result = self.request("tools/call", {"name": tool, "arguments": arguments})
        structured = result.get("structuredContent")
        if structured is not None:
            if isinstance(structured, dict):
                return structured
            raise LuchMcpError("MCP_STRUCTURED_CONTENT_INVALID", outcome_unknown=True)
        content = result.get("content", [])
        if not isinstance(content, list):
            raise LuchMcpError("MCP_CONTENT_INVALID", outcome_unknown=True)
        for node in content:
            if isinstance(node, dict) and node.get("type") == "text":
                try:
                    return json.loads(node["text"])
                except (KeyError, TypeError, ValueError):
                    continue
        raise LuchMcpError("MCP_NO_JSON_RESULT", outcome_unknown=True)
