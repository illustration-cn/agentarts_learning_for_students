"""Extract usable page-aware Markdown from textbooks with a native text layer."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

from textbook_pipeline import (
    discover_books,
    page_header,
    quality_metrics,
    repair_embedded_latin_glyphs,
    write_manifest,
)


CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
PRIVATE_USE_RE = re.compile(r"[\ue000-\uf8ff]")
COPYRIGHT_RE = re.compile(r"(?m)^\s*仅供个人学习使用[，,]未经授权不得另做他用\s*$")
FULLWIDTH = str.maketrans(
    {**{chr(code): chr(code - 0xFEE0) for code in range(0xFF01, 0xFF5F)}, "\u3000": " "}
)


def clean_page(text: str) -> str:
    text = text.translate(FULLWIDTH).replace("\ufffd", "")
    text = repair_embedded_latin_glyphs(text)
    text = CONTROL_RE.sub("", text)
    # Custom embedded-font glyphs cannot be decoded reliably by Poppler. A
    # separating space is safer than silently joining two mathematical tokens.
    text = PRIVATE_USE_RE.sub(" ", text)
    text = COPYRIGHT_RE.sub("", text)
    text = re.sub(r"[ \t]+$", "", text, flags=re.M)
    text = re.sub(r"\n{4,}", "\n\n\n", text)
    return text.strip()


def extract_pdf(source: Path, destination: Path, pdftotext: str) -> dict[str, object]:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="textbook-") as tmp:
        raw_path = Path(tmp) / "raw.txt"
        completed = subprocess.run(
            [pdftotext, "-layout", "-enc", "UTF-8", str(source), str(raw_path)],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if completed.returncode != 0 and not raw_path.exists():
            raise RuntimeError(completed.stderr.strip() or f"pdftotext failed: {source}")
        raw = raw_path.read_text(encoding="utf-8", errors="replace")

    pages = raw.split("\f")
    if pages and not pages[-1].strip():
        pages.pop()
    blocks = [page_header(source.name, number) + clean_page(page) for number, page in enumerate(pages, 1)]
    markdown = "".join(blocks).strip() + "\n"
    destination.write_text(markdown, encoding="utf-8")
    return {
        "source_name": source.name,
        "extracted_pages": len(pages),
        "pdftotext_warnings": len([line for line in completed.stderr.splitlines() if line.strip()]),
        **quality_metrics(markdown),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="提取具有文本层的教材并生成逐页 Markdown。")
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, default=Path("kb_build"))
    parser.add_argument("--pdftotext", default="pdftotext")
    args = parser.parse_args()

    books = discover_books(args.source)
    write_manifest(books, args.output / "source_manifest.json")
    reports = []
    for book in books:
        if not book.has_text_layer:
            print(f"[{book.slug}] 无有效文本层，留给 OCR 流程处理。")
            continue
        destination = args.output / "books" / book.slug / "full.md"
        report = {"slug": book.slug, **extract_pdf(Path(book.source_path), destination, args.pdftotext)}
        report_path = destination.parent / "quality.json"
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        reports.append(report)
        print(f"[{book.slug}] 已提取 {report['extracted_pages']} 页。")
    (args.output / "text_layer_report.json").write_text(
        json.dumps(reports, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
