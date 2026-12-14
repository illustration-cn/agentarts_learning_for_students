"""Build a conservative, exercise-free math concept corpus from six textbooks.

This deliberately favors precision over coverage. Ambiguous formulas are sent
to a review report instead of being silently guessed or indexed.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from build_agentarts_pack import BOOK_TITLES, remove_diagram_labels
from textbook_pipeline import repair_embedded_latin_glyphs


PAGE_RE = re.compile(r"<!-- source: .*?; page: (\d+) -->")
CHAPTER_RE = re.compile(r"^第\s*[一二三四五六七八九十百零〇0-9]+\s*章\s*[^\d]{1,30}$")
SECTION_RE = re.compile(r"^\d{1,2}(?:[.． ]\d{1,2}){1,2}\s+.{2,35}$")
DEFINITION_RE = re.compile(
    r"叫[作做]|称为|称作|定义|一般地|通常把|我们把|我们称|也叫|称之为|"
    r"基本事实|性质是|判定方法|定理|运算法则|可以发现"
)
EXERCISE_RE = re.compile(r"^(?:例\s*\d*|问题\s*\d+|练习|习题|复习题|综合与实践|数学活动|思考|探究|解[:：]|分析[:：]|\d+[.．、]|[（(]\d+[）)])")
NOISE_RE = re.compile(r"[�□■槡犃-狕]|(?:仅供个人学习使用|未经授权不得另做他用)|如图|见图|图\s*\d")
MATH_RE = re.compile(r"[=<>≤≥√∠⊥∥±×÷^∑∫]|[A-Za-z][²³0-9]|\b[a-zA-Z]\s*[/+\-*]\s*[a-zA-Z0-9]")
LATEX_RE = re.compile(r"\$\$([\s\S]*?)\$\$|(?<!\$)\$([^$\n]+)\$(?!\$)")
SENTENCE_RE = re.compile(r"(?<=[。！？!?；;])")


def split_pages(markdown: str) -> list[tuple[int, str]]:
    pieces = PAGE_RE.split(markdown)
    return [(int(pieces[i]), pieces[i + 1]) for i in range(1, len(pieces) - 1, 2)]


def valid_latex(sentence: str) -> bool:
    if sentence.count("$") % 2:
        return False
    formulae = list(LATEX_RE.finditer(sentence))
    for match in formulae:
        formula = match.group(1) or match.group(2) or ""
        if not formula or re.search(r"[\u4e00-\u9fff�□■]|\\(?:quad|frac|sqrt)\s*$", formula):
            return False
        if formula.count("{") != formula.count("}"):
            return False
    prose = LATEX_RE.sub("", sentence)
    return not MATH_RE.search(prose)


def prepare_page(raw: str) -> tuple[str, list[str]]:
    text = repair_embedded_latin_glyphs(raw)
    text = re.sub(r'<a\s+id="page-\d+"></a>', "", text)
    text = re.sub(r"<[^>]+>", "", text)
    text, removed = remove_diagram_labels(text)
    return text, removed


def concept_candidates(page: str, chapter: str, section: str):
    paragraphs = re.split(r"\n\s*\n", page)
    for paragraph in paragraphs:
        lines = [line.strip() for line in paragraph.splitlines() if line.strip()]
        if not lines or EXERCISE_RE.match(lines[0]):
            continue
        # A layout line can carry a side note after a wide gap. Do not merge it
        # into a definition; omit uncertain columns altogether.
        lines = [re.split(r" {6,}", line, maxsplit=1)[0] for line in lines]
        joined = "".join(lines)
        for sentence in SENTENCE_RE.split(joined):
            sentence = sentence.strip(" ·/\\")
            if not sentence or not DEFINITION_RE.search(sentence):
                continue
            yield chapter, section, sentence


def reject_reason(sentence: str) -> str | None:
    if len(sentence) < 18 or len(sentence) > 320:
        return "length"
    if not re.search(r"[。！？.!?；;]$", sentence):
        return "incomplete"
    if "?" in sentence or "？" in sentence or EXERCISE_RE.match(sentence):
        return "question"
    if NOISE_RE.search(sentence):
        return "figure_or_glyph"
    if not valid_latex(sentence):
        return "formula_needs_review"
    chinese = len(re.findall(r"[\u4e00-\u9fff]", sentence))
    if chinese / max(1, len(sentence)) < 0.45:
        return "low_chinese_ratio"
    return None


def build(input_root: Path, output_root: Path) -> dict:
    output_root.mkdir(parents=True, exist_ok=True)
    review: list[dict] = []
    reports: list[dict] = []
    for source in sorted(input_root.glob("*/full.md")):
        slug = source.parent.name
        chapter = "未识别章节"
        section = "未识别小节"
        accepted: list[tuple[str, str, int, str]] = []
        counts = Counter()
        seen = set()
        for page_number, raw in split_pages(source.read_text(encoding="utf-8")):
            page, removed = prepare_page(raw)
            counts["diagram_lines_removed"] += len(removed)
            for line in page.splitlines():
                stripped = line.strip()
                if CHAPTER_RE.fullmatch(stripped):
                    chapter, section = stripped, "未识别小节"
                elif SECTION_RE.fullmatch(stripped):
                    section = stripped
            for current_chapter, current_section, sentence in concept_candidates(page, chapter, section):
                counts["candidate_sentences"] += 1
                reason = reject_reason(sentence)
                if reason:
                    counts[f"rejected_{reason}"] += 1
                    if reason in {"formula_needs_review", "figure_or_glyph"}:
                        review.append({"book": slug, "pdf_page": page_number, "reason": reason, "text": sentence[:400]})
                    continue
                compact = re.sub(r"\s+", "", sentence)
                if compact in seen:
                    continue
                seen.add(compact)
                accepted.append((current_chapter, current_section, page_number, sentence))
        title = BOOK_TITLES.get(slug, slug)
        body = [f"# {title}", "", "> 本文仅收录经过自动质量门槛的定义和概念阐释；不包含题目。来源页码是 PDF 页码。", ""]
        last_heading = None
        for current_chapter, current_section, page_number, sentence in accepted:
            heading = (current_chapter, current_section)
            if heading != last_heading:
                body.extend([f"## {current_chapter}", f"### {current_section}", ""])
                last_heading = heading
            body.append(f"- [PDF 第 {page_number} 页] {sentence}")
        output = output_root / f"{slug}_{title}_概念版.md"
        output.write_text("\n".join(body).strip() + "\n", encoding="utf-8")
        reports.append({"book": slug, "accepted": len(accepted), **counts, "output": str(output)})
    payload = {"warning": "自动筛选不等于人工审校；含糊公式已排除，上传前仍需抽查。", "books": reports, "needs_review": review}
    (output_root / "质量与复核.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("kb_build/books"))
    parser.add_argument("--output", type=Path, default=Path("kb_build/concepts"))
    args = parser.parse_args()
    report = build(args.input, args.output)
    print(json.dumps([{key: row[key] for key in ("book", "accepted", "candidate_sentences")} for row in report["books"]], ensure_ascii=False))


if __name__ == "__main__":
    main()
