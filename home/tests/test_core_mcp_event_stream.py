"""One loopback-free Home MCP call per check, including a stream that stays open."""
from pathlib import Path
import importlib.util
import io
import json
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('client', Path(__file__).resolve().parents[1] / 'app/core_mcp.py')
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)
PAYLOAD = {'content': [{'type': 'text', 'text': 'Март · 🗓️'}]}
EVENT = json.dumps({'jsonrpc': '2.0', 'id': 1, 'result': PAYLOAD}, ensure_ascii=False).encode()
GOOD = b'data: ' + EVENT + b'\n\n'


class Stream(io.BytesIO):
    def __init__(self, value, media, step=32768, stay_open=False):
        super().__init__(value)
        self.headers = {'Content-Type': media}
        self.step = step
        self.stay_open = stay_open
        self.received = 0

    def read1(self, size):
        if self.stay_open and self.tell() == len(self.getbuffer()):
            raise AssertionError('waited for EOF after a complete event')
        data = super().read(min(size, self.step))
        self.received += len(data)
        return data


class Events(unittest.TestCase):
    def receive(self, body, media='text/event-stream', **options):
        s = Stream(body, media, **options)
        client = core.MCP(core.ENDPOINTS['public'], 'synthetic')
        with patch.object(core.OPENER, 'open', return_value=s) as http:
            try:
                return client.rpc('tools/call', {'name': 'job_status', 'arguments': {'view': 'artifact-bytes-v1'}})
            finally:
                self.assertEqual(http.call_count, 1)
                self.assertLessEqual(s.received, core.MCP_RESPONSE_LIMIT)

    def test_fragmented_utf8_and_line_endings(self):
        for sep in (b'\n', b'\r', b'\r\n'):
            value = b'\xef\xbb\xbf: ping' + sep + b'data: ' + EVENT + sep + sep
            for split in (1, 2, 5, 37, 301):
                with self.subTest(sep=sep, split=split):
                    self.assertEqual(self.receive(value, step=split, stay_open=True), PAYLOAD)

    def test_mixed_case_and_multiline_data(self):
        body = b'event: message\r\ndata: ' + EVENT.replace(b', "result":', b',\r\ndata: "result":') + b'\r\n\r\n'
        self.assertEqual(self.receive(body, ' Text/Event-Stream ; Charset=UTF-8', step=3), PAYLOAD)

    def test_exact_media_type(self):
        for media in ('text/event-stream-legacy', 'application/json; x=text/event-stream'):
            with self.assertRaises(core.LinkError):
                self.receive(GOOD, media)

    def test_incomplete_event_never_dispatches(self):
        for suffix in (b'', b'\n', b'\n ', b'\n \n', b'\r\n\t\r\n', b'\r\n:ping\r\n'):
            with self.assertRaises(core.LinkError):
                self.receive(b'data: ' + EVENT + suffix, step=1)

    def test_mismatched_response_and_notify_before_correct_message(self):
        bad = b'data: {"jsonrpc":"2.0","id":true,"result":{}}\n\n'
        notice = b'data: {"jsonrpc":"2.0","method":"notifications/progress"}\n\n'
        previous = GOOD.replace(b'"id": 1', b'"id": 2')
        self.assertEqual(self.receive(bad + notice + previous + GOOD, step=7, stay_open=True), PAYLOAD)

    def test_fragmented_crlf_is_not_two_empty_lines(self):
        # The next data line invalidates this event. Splitting CR/LF must not release its first line.
        with self.assertRaises(core.LinkError):
            self.receive(b'data: ' + EVENT + b'\r\ndata: bad\r\n\r\n', step=1)

    def test_exact_and_oversized_stream_budget(self):
        extra = core.MCP_RESPONSE_LIMIT - len(GOOD) - 2
        self.assertEqual(self.receive(b':' + b'x' * extra + b'\n' + GOOD), PAYLOAD)
        with self.assertRaisesRegex(core.LinkError, 'core_response_too_large'):
            self.receive(b':' + b'x' * (extra + 1) + b'\n' + GOOD)

    def test_json_stays_json(self):
        self.assertEqual(self.receive(EVENT, 'application/json'), PAYLOAD)

    def test_no_post_response_parse_or_retry(self):
        self.assertEqual(self.receive(GOOD + b'data: malformed\n\n'), PAYLOAD)
        with self.assertRaises(core.LinkError):
            self.receive(b'data: malformed\n\n' + GOOD)


if __name__ == '__main__':
    unittest.main()
