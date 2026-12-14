import base64
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app.store as store
from app import materials


class MaterialTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        store.DB_PATH=Path(self.tmp.name)/"materials.db"
        store.init_db(); materials.init_materials_db()

    def tearDown(self):
        self.tmp.cleanup()

    def test_upload_and_retrieve_private_material(self):
        content="因式分解笔记：平方差公式为 a²-b²=(a-b)(a+b)。解题时先观察公因式。"
        item=materials.add_material("student-a","note.md",base64.b64encode(content.encode()).decode())
        self.assertEqual(len(materials.list_materials("student-a")),1)
        self.assertEqual(materials.list_materials("student-b"),[])
        hits=materials.search_materials("student-a","平方差公式怎么用")
        self.assertTrue(hits)
        self.assertEqual(hits[0]["filename"],"note.md")
        self.assertTrue(materials.delete_material("student-a",item["id"]))

    def test_plain_text_records_extraction_metadata(self):
        content = "一次函数笔记：当 k 大于零时，函数值随自变量增大而增大。"
        item = materials.add_material(
            "student-a", "note.txt", base64.b64encode(content.encode()).decode()
        )
        self.assertEqual(item["extraction_method"], "native_text")
        saved = materials.list_materials("student-a")[0]
        self.assertEqual(saved["page_count"], 1)
        self.assertEqual(saved["extraction_method"], "native_text")

    def test_image_uses_isolated_ocr_worker_result(self):
        result = materials.ExtractionResult(
            "## 第 1 页\n\n勾股定理：直角三角形两直角边平方和等于斜边平方。",
            "paddleocr_layout_formula",
            1,
            {"visible_chars": 30},
        )
        with patch.object(materials, "_ocr_extract", return_value=result) as mocked:
            item = materials.add_material(
                "student-a", "photo.png", base64.b64encode(b"fake-image").decode()
            )
        mocked.assert_called_once()
        self.assertEqual(item["extraction_method"], "paddleocr_layout_formula")
        self.assertTrue(materials.search_materials("student-a", "勾股定理"))


if __name__=="__main__": unittest.main()
