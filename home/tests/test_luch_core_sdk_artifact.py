"""One SDK call, then the existing Home verifier. No requests leave this process."""
import base64
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import unittest

HOME = Path(__file__).resolve().parents[1]
JOB = "12345678-1234-4234-8234-123456789abc"
SUBJECT = "test-a"


def module(name, source):
    spec = importlib.util.spec_from_file_location(name, HOME / source)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


sdk = module("sdk", "frontend/luch_core_sdk.py")
home = module("native_file_result", "app/native_file_result.py")


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()


def digest(data, encoding):
    return dict(sha256=hashlib.sha256(data).hexdigest(), bytes=len(data), encoding=encoding)


def result(data, envelope="structured"):
    artifact = digest(data, "base64-content")
    source = encode(dict(ok=True, provider="luch.files.v0.1", operation="read", result=dict(
        path="/fixture/Март.txt", encoding="base64", truncated=False, size=len(data),
        data=base64.b64encode(data).decode("ascii"), sha256=artifact["sha256"])))
    receipt = dict(schema="luch.core.native-result-bytes.v1", jobId=JOB, executionSubject=SUBJECT,
                   deviceId="fixture", artifact=artifact, result=digest(source, "utf8"))
    value = dict(ok=True, job=dict(id=JOB, deviceId="fixture", tool="files_read", state="DONE", error="",
                 resultProjection=home.ARTIFACT_VIEW, resultByteBinding="VERIFIED", resultByteReceipt=receipt,
                 result=dict(isError=False, content=[dict(type="text", text=source.decode())])))
    outer = {}
    if envelope in ("structured", "both"):
        outer["structuredContent"] = value
    if envelope in ("text", "both"):
        outer["content"] = [dict(type="text", text=encode(value).decode())]
    return encode(dict(jsonrpc="2.0", id=1, result=outer))


def client(body, *, sse=False):
    if sse:
        body = b"data: " + body + b"\r\n\r\n"
    calls = []
    response = io.BytesIO(body)
    response.status = 200
    response.headers = {"Content-Type": "text/event-stream" if sse else "application/json"}

    class Local:
        def open(self, request, timeout):
            calls.append(json.loads(request.data))
            return response

    c = sdk.LuchCore("https://example.invalid", "synthetic")
    c._opener = Local()
    return c, calls


class ArtifactBudget(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = b"abcd" * (home.NATIVE_FILE_MAX_BYTES // 4)
        cls.params = home.artifact_status_args(JOB, [{
            "name": "job_status", "inputSchema": {"properties": {"view": {"enum": [home.ARTIFACT_VIEW]}}}
        }])

    def test_exact_maximum_same_original(self):
        for kind in ("structured", "text"):
            for sse in (False, True):
                with self.subTest(envelope=kind, sse=sse):
                    c, calls = client(result(self.data, kind), sse=sse)
                    answer = c.call("job_status", **self.params)
                    f = home.verify_native_file(answer, JOB, SUBJECT, self.params["view"])
                    self.assertEqual(f.data, self.data)
                    self.assertEqual(f.preferred_name, "Март.txt")
                    self.assertEqual(f.sha256, hashlib.sha256(self.data).hexdigest())
                    with self.assertRaises(home.NativeFileError):
                        home.verify_native_file(answer, JOB, "test-b", self.params["view"])
                    self.assertEqual([x["params"] for x in calls], [dict(name="job_status", arguments=self.params)])

    def test_no_other_operation_inherits_the_exception(self):
        huge = result(self.data)
        for tool, args in (("job_status", dict(jobId=JOB)), ("job_list", self.params),
                           ("job_status", dict(jobId=JOB, view="summary-v1")),
                           ("job_status", dict(jobId=JOB, view=home.ARTIFACT_VIEW + " "))):
            with self.subTest(tool=tool, args=args):
                c, calls = client(huge)
                with self.assertRaises(sdk.LuchMcpError) as fail:
                    c.call(tool, **args)
                self.assertEqual(fail.exception.code, "MCP_RESPONSE_TOO_LARGE")
                self.assertFalse(fail.exception.retryable)
                self.assertEqual(len(calls), 1)

    def test_read_budget_is_not_the_verified_file_limit(self):
        c, calls = client(result(self.data + b"X"))
        answer = c.call("job_status", **self.params)
        with self.assertRaises(home.NativeFileError):
            home.verify_native_file(answer, JOB, SUBJECT, home.ARTIFACT_VIEW)
        self.assertEqual(len(calls), 1)

    def test_duplicate_outer_payload_is_still_bounded(self):
        c, calls = client(result(self.data, "both"), sse=True)
        with self.assertRaises(sdk.LuchMcpError) as fail:
            c.call("job_status", **self.params)
        self.assertEqual(fail.exception.code, "MCP_RESPONSE_TOO_LARGE")
        self.assertTrue(fail.exception.outcome_unknown)
        self.assertFalse(fail.exception.retryable)
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
