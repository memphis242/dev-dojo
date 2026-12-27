import io
import json
import os
import re
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from serve import CollectionHandler, DOJOS, DojoService, ROOT


class MemoryRequest:
    def __init__(self, data):
        self.stream = io.BytesIO(data)
        self.output = bytearray()

    def makefile(self, mode, *args):
        return self.stream

    def sendall(self, data):
        self.output.extend(data)


def request(path, body=None, site="same-origin"):
    method = "GET" if body is None else "POST"
    data = b"" if body is None else json.dumps(body).encode()
    headers = (f"{method} {path} HTTP/1.0\r\nHost: dojo.test\r\n"
               f"Sec-Fetch-Site: {site}\r\nContent-Type: application/json\r\n"
               f"Content-Length: {len(data)}\r\n\r\n")
    sock = MemoryRequest(headers.encode() + data)
    slug = path.split("/")[1]
    services = {slug: DojoService(ROOT / slug)} if slug in DOJOS - {"rust"} else {}
    CollectionHandler(sock, ("127.0.0.1", 1234), SimpleNamespace(services=services))
    header, payload = bytes(sock.output).split(b"\r\n\r\n", 1)
    return int(header.split()[1]), payload


class CollectionTests(unittest.TestCase):
    def test_directory_and_independent_routes(self):
        status, page = request("/")
        self.assertEqual(200, status)
        self.assertEqual(DOJOS, set(re.findall(r'href="/([a-z-]+)/"', page.decode())))
        for slug in DOJOS:
            with self.subTest(slug=slug):
                self.assertEqual(308, request(f"/{slug}")[0])
                for asset in ("", "app.js", "styles.css", "trainer.js"):
                    self.assertEqual(200, request(f"/{slug}/{asset}")[0])
                endpoint = "state" if slug == "rust" else "bootstrap"
                status, data = request(f"/{slug}/api/{endpoint}")
                self.assertEqual(200, status)
                record = json.loads(data)
                if slug != "rust":
                    self.assertEqual(slug, record["state"]["dojo_id"])
                else:
                    self.assertIn("current_lesson_id", record)
        for path in ("/unknown/", "/rust/%2e%2e/data/state.json", "/networking/../data/state.json"):
            self.assertEqual(404, request(path)[0])

    @patch.dict(os.environ, {"OPENAI_API_KEY": "test-secret"})
    @patch("dojo_platform.trainer.HTTPSConnection")
    def test_trainer_is_scoped_and_handles_provider_errors(self, connection):
        provider = connection.return_value
        response = provider.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({
            "status": "completed", "output": [{"type": "reasoning"}, {
                "type": "message", "content": [{"type": "output_text", "text": "hint"}],
            }],
        }).encode()
        body = {"question": "why?", "context": "lesson"}
        self.assertEqual(403, request("/rust/api/trainer", body, "cross-site")[0])
        self.assertEqual(400, request("/rust/api/trainer", {})[0])
        connection.assert_not_called()
        status, result = request("/rust/api/trainer", body)
        self.assertEqual(200, status)
        self.assertEqual({"feedback": "hint"}, json.loads(result))
        payload = json.loads(provider.request.call_args.args[2])
        self.assertEqual("rust", json.loads(payload["input"])["dojo"])
        self.assertFalse(payload["store"])
        response.status = 401
        status, result = request("/databases/api/trainer", body)
        self.assertEqual(502, status)
        self.assertNotIn(b"test-secret", result)
        self.assertIn(b"401", result)

    @patch.dict(os.environ, {"OPENAI_API_KEY": ""})
    def test_no_key_needed_to_study(self):
        self.assertEqual(200, request("/networking/")[0])
        status, result = request("/networking/api/trainer", {"question": "why?", "context": "IP"})
        self.assertEqual(502, status)
        self.assertIn(b"OPENAI_API_KEY", result)
