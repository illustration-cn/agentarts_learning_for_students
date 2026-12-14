import json
import os
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from app import store
from app.library import init_library_db
from app.materials import init_materials_db
from app.server import Handler, active_qa_mode


class HttpLibraryFlowTests(unittest.TestCase):
    def test_unconfigured_vision_mode_falls_back_to_direct_questions(self):
        with patch.dict(os.environ, {"TEXTBOOK_QA_MODE": "vision"}, clear=True):
            self.assertEqual(active_qa_mode(), "concepts")

    def test_assign_and_ask_without_pdf_page(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(store, "DB_PATH", Path(temp) / "demo.db"), patch.dict(os.environ, {"TEXTBOOK_QA_MODE": "concepts", "AGENTARTS_MODE": "mock"}):
            store.init_db()
            init_materials_db()
            init_library_db()
            catalog = [
                {"slug": "grade8_up", "title": "八年级上册", "page_count": 182},
                {"slug": "grade8_down", "title": "八年级下册", "page_count": 206},
            ]
            with patch("app.library.list_textbooks", return_value=catalog):
                server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                base = f"http://127.0.0.1:{server.server_port}"
                try:
                    self.assertEqual(self._get(base + "/api/bootstrap")["agentarts"]["qa_mode"], "concepts")
                    assignment = self._post(base + "/api/textbook-assignment", {
                        "student_id": "demo", "region": "江苏", "grade": 8,
                        "edition": "人教版", "confirmed": True,
                    })
                    self.assertEqual(len(assignment["textbooks"]), 6)
                    self.assertEqual([book["slug"] for book in assignment["textbooks"][:2]], ["grade8_up", "grade8_down"])
                    self.assertTrue(all(book["online_url"] for book in assignment["textbooks"]))
                    for path in ("/render.js", "/vendor/marked.umd.js", "/vendor/purify.min.js", "/vendor/katex.min.js", "/vendor/katex.min.css"):
                        with urllib.request.urlopen(base + path, timeout=10) as response:
                            self.assertEqual(response.status, 200)
                            self.assertTrue(response.read())
                    pdf = Path(temp) / "book.pdf"
                    pdf.write_bytes(b"%PDF-1.4\nlocal textbook test")
                    with patch("app.server.textbook_path", return_value=pdf):
                        url = base + "/api/textbook-assignment/books/grade8_up.pdf?student_id=demo"
                        with urllib.request.urlopen(url, timeout=10) as response:
                            self.assertEqual(response.headers["Content-Type"], "application/pdf")
                            self.assertTrue(response.read().startswith(b"%PDF"))
                    answer = self._post(base + "/api/agent/chat", {
                        "student_id": "demo", "query": "什么是勾股定理",
                    })
                    self.assertTrue(answer["concept_sources"])
                    self.assertEqual(answer["mode"], "mock")
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=2)

    @staticmethod
    def _get(url):
        return json.load(urllib.request.urlopen(url, timeout=10))

    @staticmethod
    def _post(url, payload):
        request = urllib.request.Request(
            url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        return json.load(urllib.request.urlopen(request, timeout=10))


if __name__ == "__main__":
    unittest.main()
