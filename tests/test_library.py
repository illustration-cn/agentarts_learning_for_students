import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import store
from app.concepts import load_concepts, search_concepts
from app.library import assign_textbooks, get_assignment, init_library_db


class LibraryTests(unittest.TestCase):
    def test_student_assignment_is_separate_and_requires_edition_confirmation(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(store, "DB_PATH", Path(temp) / "demo.db"):
            init_library_db()
            with self.assertRaisesRegex(ValueError, "确认版本"):
                assign_textbooks("alice", "江苏", 8, "人教版", False)
            with patch("app.library.list_textbooks", return_value=[
                {"slug": "grade8_up", "title": "八年级上册", "page_count": 182},
                {"slug": "grade8_down", "title": "八年级下册", "page_count": 206},
            ]):
                result = assign_textbooks("alice", "江苏", 8, "人教版", True)
                self.assertEqual(
                    [book["slug"] for book in result["textbooks"]],
                    ["grade8_up", "grade8_down", "grade7_up", "grade7_down", "grade9_up", "grade9_down"],
                )
                self.assertEqual([book["current_grade"] for book in result["textbooks"]], [True, True, False, False, False, False])
                self.assertTrue(all(book["online_url"].startswith("https://jc.pep.com.cn/") for book in result["textbooks"]))
                self.assertTrue(all(book["online_source"] == "人民教育出版社" for book in result["textbooks"]))
                self.assertEqual(result["textbooks"][2]["page_count"], 0)
                self.assertEqual(get_assignment("bob")["textbooks"], [])
                for grade in (7, 9):
                    updated = assign_textbooks("alice", "江苏", grade, "人教版", True)
                    self.assertEqual([book["slug"] for book in updated["textbooks"][:2]], [f"grade{grade}_up", f"grade{grade}_down"])
                    self.assertEqual(len(updated["textbooks"]), 6)

    def test_online_books_remain_available_without_local_pdfs(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(store, "DB_PATH", Path(temp) / "demo.db"):
            init_library_db()
            with patch("app.library.list_textbooks", return_value=[]):
                result = assign_textbooks("remote-student", "北京", 7, "人教版", True)
            self.assertEqual(len(result["textbooks"]), 6)
            self.assertTrue(all(book["page_count"] == 0 for book in result["textbooks"]))
            self.assertTrue(all(book["online_url"].startswith("https://jc.pep.com.cn/") for book in result["textbooks"]))

    def test_open_kb_retrieval_has_source_url(self):
        load_concepts.cache_clear()
        matches = search_concepts("什么是一元二次方程")
        self.assertTrue(matches)
        self.assertIn("一元二次方程", matches[0]["section"])
        self.assertTrue(matches[0]["url"].startswith("https://libremath.cn/"))


if __name__ == "__main__":
    unittest.main()
