import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from context_translate import LocalChat
from terminology import named_terms, protect_terms, recognition_terms, restore_terms


class ContextTranslationTests(unittest.TestCase):
    def test_context_and_technical_spelling(self):
        requests = []
        responses = iter(("amd 借助 rocm 运行它。", "这套软件运行它。"))

        class API(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_json({"data": [{"id": "local-model"}]})

            def do_POST(self):
                requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                self.send_json({"choices": [{"message": {"content": next(responses)}}]})

            def send_json(self, payload):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(payload).encode("utf-8"))

            def log_message(self, *_args):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), API) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                client = LocalChat(f"http://127.0.0.1:{server.server_port}/v1")
                source = "AMD runs it with ROCm."
                previous = ("This is a language model.", "We want to run it on the GPU.")
                self.assertEqual(client.translate(source, previous), "AMD 借助 ROCm 运行它。")
                self.assertEqual(requests[0]["model"], "local-model")
                self.assertEqual(json.loads(requests[0]["messages"][1]["content"]), {
                    "previous_english": list(previous), "current_english": source, "keep_terms": ["AMD", "ROCm"],
                })
                with self.assertRaises(ValueError):
                    client.translate(source, previous)
            finally:
                server.shutdown()
                thread.join()

    def test_recognition_alias_and_offline_protection(self):
        sentence = recognition_terms("A M D Risen uses rock'em with PyTorch.")
        self.assertEqual(sentence, "AMD Ryzen uses ROCm with PyTorch.")
        _, replacements = protect_terms(sentence)
        masked = "[9,1001] [9 1002] 使用【91003】与[91004]。"
        self.assertEqual(named_terms(restore_terms(masked, replacements)),
                         ("AMD", "Ryzen", "ROCm", "PyTorch"))

    def test_does_not_allow_a_remote_host(self):
        with self.assertRaises(ValueError):
            LocalChat("http://example.com/v1")
