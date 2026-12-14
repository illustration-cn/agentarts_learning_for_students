import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from textbook_pipeline import (
    infer_book_identity,
    quality_metrics,
    repair_embedded_latin_glyphs,
    safe_filename,
    split_chapters,
)
from build_agentarts_pack import remove_diagram_labels, sanitize_for_upload


class TextbookPipelineTests(unittest.TestCase):
    def test_infer_book_identity(self):
        self.assertEqual(
            infer_book_identity("义务教育教科书·数学七年级上册·人教版.pdf"),
            (7, "上", "grade7_up"),
        )
        self.assertEqual(
            infer_book_identity("数学九年级下册·人教版.pdf"),
            (9, "下", "grade9_down"),
        )
        self.assertIsNone(infer_book_identity("九年级必刷题.pdf"))

    def test_split_chapters(self):
        text = "封面\n\n第一章 有理数\n内容A\n\n第二章 整式\n内容B"
        result = split_chapters(text, "七上")
        self.assertEqual([item[0] for item in result], ["七上-前置页", "第一章有理数", "第二章整式"])

    def test_quality_metrics(self):
        result = quality_metrics("文字 $x^2+1$ �")
        self.assertEqual(result["formula_blocks"], 1)
        self.assertEqual(result["suspicious_chars"], 1)

    def test_repairs_embedded_math_variable_glyphs(self):
        source = "直线犃犅,犆犇相交于点犗；木条犪,犫；函数狔=2狓+1；角犿°"
        self.assertEqual(
            repair_embedded_latin_glyphs(source),
            "直线AB,CD相交于点O；木条a,b；函数y=2x+1；角m°",
        )

    def test_safe_filename(self):
        self.assertEqual(safe_filename('第一章: 数/式', 1), "01_第一章_ 数_式.md")

    def test_remove_diagram_labels(self):
        source = "这两根木条垂直.\n           b                 A\n图7.1 4    图7.1 5\n方程 x+2=0.\n情形,接下来研究相交.                  E\n"
        cleaned, removed = remove_diagram_labels(source)
        self.assertNotIn("b                 A", cleaned)
        self.assertNotIn("图7.1 4", cleaned)
        self.assertIn("方程 x+2=0.", cleaned)
        self.assertIn("情形,接下来研究相交.", cleaned)
        self.assertGreaterEqual(len(removed), 2)

    def test_agentarts_sanitizer_removes_page_noise_and_promotes_real_sections(self):
        source = """<!-- source: 教材.pdf; page: 20 -->
<a id="page-20"></a>
20 第一章 有理数
%+
1.1 正数和负数
7 1 2 两条直线垂直
1.2 2,在一条直线上任取一点
正文
第二章 有理数的运算 25
"""
        cleaned = sanitize_for_upload(source)
        self.assertNotIn("source:", cleaned)
        self.assertNotIn("20 第一章", cleaned)
        self.assertNotIn("%+", cleaned)
        self.assertNotIn("第二章 有理数的运算 25", cleaned)
        self.assertIn("### 1.1 正数和负数", cleaned)
        self.assertIn("### 7.1.2 两条直线垂直", cleaned)
        self.assertNotIn("### 1.2 2,", cleaned)


if __name__ == "__main__":
    unittest.main()

