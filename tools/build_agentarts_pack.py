from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from textbook_pipeline import (
    quality_metrics,
    repair_embedded_latin_glyphs,
    safe_filename,
    split_chapters,
)


BOOK_TITLES = {
    "grade7_up": "人教版初中数学七年级上册",
    "grade7_down": "人教版初中数学七年级下册",
    "grade8_up": "人教版初中数学八年级上册",
    "grade8_down": "人教版初中数学八年级下册",
    "grade9_up": "人教版初中数学九年级上册",
    "grade9_down": "人教版初中数学九年级下册",
}

# pdftotext -layout places labels from geometry figures on separate lines or
# after a wide gap in a paragraph. These labels have no meaning without the
# image and can corrupt retrieval. Keep equations and prose; only remove lines
# that consist entirely of short, isolated diagram labels.
DIAGRAM_LABELS_RE = re.compile(r"[A-Za-z0-9α-ωΑ-Ω]+")
FIGURE_CAPTION_RE = re.compile(r"^(?:图\s*\d+(?:[.．]\s*\d+|\s+\d+)*\s*)+$")


def is_diagram_labels(line: str) -> bool:
    stripped = line.strip()
    if FIGURE_CAPTION_RE.fullmatch(stripped):
        return True
    if not stripped or len(stripped) > 120 or re.search(r"[\u4e00-\u9fff=+*/<>∠⊥∥]", stripped):
        return False
    tokens = stripped.split()
    if len(tokens) == 1:
        # A lone number can be a page number, answer, or exercise item. A lone
        # letter is only discarded when it is indented like a figure label.
        return len(line) - len(line.lstrip()) >= 8 and bool(re.fullmatch(r"[A-Za-z]", tokens[0]))
    return 2 <= len(tokens) <= 12 and all(
        DIAGRAM_LABELS_RE.fullmatch(token) and len(token) <= 2 for token in tokens
    )


def remove_diagram_labels(markdown: str) -> tuple[str, list[str]]:
    """Conservatively discard isolated figure labels from layout extraction."""
    kept: list[str] = []
    removed: list[str] = []
    for line in markdown.splitlines():
        # A wide space separates body text from an adjacent drawing. Keep the
        # text, and discard the drawing labels only when unambiguous.
        parts = re.split(r" {6,}", line, maxsplit=1)
        if len(parts) == 2 and re.search(r"[\u4e00-\u9fff]", parts[0]) and is_diagram_labels(parts[1]):
            removed.append(parts[1].strip())
            line = parts[0].rstrip()
        if is_diagram_labels(line):
            removed.append(line.strip())
            continue
        kept.append(line)
    return "\n".join(kept), removed


def sanitize_for_upload(markdown: str) -> str:
    """Remove local image references that cannot accompany a single-file upload."""
    markdown = repair_embedded_latin_glyphs(markdown)
    markdown, _ = remove_diagram_labels(markdown)
    markdown = re.sub(
        r'<div[^>]*>\s*<img\s+[^>]*>\s*</div>',
        "\n\n[教材插图]\n\n",
        markdown,
        flags=re.I | re.S,
    )
    # Page metadata is useful during OCR auditing but becomes retrieval noise in
    # AgentArts and can be mistaken for a structural boundary.
    markdown = re.sub(r"<!--\s*source:.*?-->\s*", "", markdown, flags=re.S)
    markdown = re.sub(r'<a\s+id="page-\d+"></a>\s*', "", markdown, flags=re.I)

    # Remove printed running headers/footers such as “20 第一章 有理数” and
    # “第二章 有理数的运算 25”. Chapter openings have no printed page number
    # and therefore remain intact.
    chapter = r"第\s*[一二三四五六七八九十百零〇0-9]+\s*章"
    markdown = re.sub(rf"(?m)^\s*\d+\s+{chapter}[^\n]*$", "", markdown)
    markdown = re.sub(rf"(?m)^\s*{chapter}[^\n]*?\s+\d+\s*$", "", markdown)
    markdown = re.sub(r"(?m)^\s*[%＋+]{1,4}\s*$", "", markdown)

    # Promote real section openings (1.1, 21.2.1, …). Single-number exercise
    # items like “1. 计算” are intentionally not matched.
    markdown = re.sub(
        r"(?m)^\s*(\d{1,2})\s+(\d{1,2})\s+(\d{1,2})\s+"
        r"([\u4e00-\u9fff][\u4e00-\u9fff、（）()]{1,30})\s*$",
        r"### \1.\2.\3 \4",
        markdown,
    )
    markdown = re.sub(
        r"(?m)^\s*((?:\d+)\.(?:\d+)(?:\.(?:\d+))?)\s+"
        r"([\u4e00-\u9fff][\u4e00-\u9fff、（）()]{1,30})\s*$",
        r"### \1 \2",
        markdown,
    )
    markdown = re.sub(r"\n{3,}", "\n\n", markdown)
    return markdown


def without_repeated_title(content: str, title: str) -> str:
    lines = content.strip().splitlines()
    if lines and re.sub(r"\s+", "", lines[0]) == re.sub(r"\s+", "", title):
        lines = lines[1:]
    return "\n".join(lines).strip()


def main() -> int:
    parser = argparse.ArgumentParser(description="把 OCR Markdown 按章整理为 AgentArts 上传包。")
    parser.add_argument("--input", type=Path, default=Path("kb_build/books"))
    parser.add_argument("--output", type=Path, default=Path("kb_build/agentarts"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    manifest = []
    book_documents = []
    review_items = []
    by_book = args.output / "按册上传"
    by_book.mkdir(parents=True, exist_ok=True)
    for full_md in sorted(args.input.glob("*/full.md")):
        slug = full_md.parent.name
        markdown = sanitize_for_upload(full_md.read_text(encoding="utf-8"))
        _, removed_labels = remove_diagram_labels(repair_embedded_latin_glyphs(full_md.read_text(encoding="utf-8")))
        review_items.append({
            "book": slug,
            "removed_figure_label_lines": len(removed_labels),
            "samples": removed_labels[:20],
            "note": "含‘如图’的题目仍需人工对照原图，不能仅凭文字恢复图形。",
        })
        title = BOOK_TITLES.get(slug, slug)
        chapters = [
            (chapter_title, content)
            for chapter_title, content in split_chapters(markdown, slug)
            if not chapter_title.endswith("-前置页")
        ]
        book_path = by_book / f"{slug}_{title}.md"
        chapter_blocks = []
        for chapter_title, content in chapters:
            content = without_repeated_title(content, chapter_title)
            chapter_blocks.append(f"## {chapter_title}\n\n{content}")
        book_body = (
            f"# {title}\n\n> 资料类型：人民教育出版社初中数学教材\n\n"
            + "\n\n".join(chapter_blocks)
            + "\n"
        )
        book_path.write_text(book_body, encoding="utf-8")
        book_documents.append(
            {
                "book": slug,
                "title": title,
                "path": str(book_path.relative_to(args.output)).replace("\\", "/"),
                "bytes": book_path.stat().st_size,
                **quality_metrics(book_body),
            }
        )
        book_output = args.output / slug
        book_output.mkdir(parents=True, exist_ok=True)
        for index, (title, content) in enumerate(chapters, start=1):
            output = book_output / safe_filename(title, index)
            content = without_repeated_title(content, title)
            body = (
                f"# {BOOK_TITLES.get(slug, slug)}\n\n"
                f"## {title}\n\n{content}\n"
            )
            output.write_text(body, encoding="utf-8")
            manifest.append(
                {
                    "book": slug,
                    "chapter": title,
                    "path": str(output.relative_to(args.output)).replace("\\", "/"),
                    "bytes": output.stat().st_size,
                    **quality_metrics(body),
                }
            )
    upload_batches = [book_documents[index : index + 5] for index in range(0, len(book_documents), 5)]
    (args.output / "manifest.json").write_text(
        json.dumps(
            {
                "recommended_upload": "按册上传",
                "book_documents": book_documents,
                "chapter_documents": manifest,
                "upload_batches": [
                    [document["path"] for document in batch] for batch in upload_batches
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    (args.output / "图文复核清单.json").write_text(
        json.dumps(review_items, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        f"生成 {len(book_documents)} 个按册文档和 {len(manifest)} 个按章文档：{args.output.resolve()}"
    )
    return 0 if book_documents else 2


if __name__ == "__main__":
    raise SystemExit(main())

