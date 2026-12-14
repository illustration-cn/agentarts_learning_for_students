"""Utilities shared by the scanned-textbook OCR pipeline.

The module deliberately keeps inspection, validation, and packaging independent
from PaddleOCR so they can be tested in the application's normal environment.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

from pypdf import PdfReader


BOOK_PATTERNS = {
    (7, "上"): "grade7_up",
    (7, "下"): "grade7_down",
    (8, "上"): "grade8_up",
    (8, "下"): "grade8_down",
    (9, "上"): "grade9_up",
    (9, "下"): "grade9_down",
}
# A chapter opening line has no trailing printed page number. This deliberately
# excludes contents entries and running headers such as “第一章 有理数 3”.
CHAPTER_RE = re.compile(
    r"(?m)^\s{0,12}(第\s*[一二三四五六七八九十百零〇0-9]+\s*章\s*[^\d\n]{1,30}?)\s*$"
)
FORMULA_RE = re.compile(r"(?:\$[^$]+\$|\\\([^\n]+?\\\)|\\\[[\s\S]+?\\\]|\\(?:frac|sqrt|begin)\b)")
SUSPICIOUS_RE = re.compile(r"[�□■]|\\u[0-9a-fA-F]{4}")

# Some PEP viewer PDFs embed Times-style Latin fonts with an invalid ToUnicode
# table. Poppler consequently returns rare CJK ideographs even though the page
# visibly contains A-Z/a-z mathematical variables. The mapping is stable across
# the six books and follows the embedded font's glyph order.
EMBEDDED_LATIN_REPAIRS = str.maketrans(
    {
        # Uppercase A-Y (unused code points in the source encoding are skipped).
        "犃": "A", "犅": "B", "犆": "C", "犇": "D", "犈": "E", "犉": "F",
        "犌": "G", "犎": "H", "犐": "I", "犑": "J", "犓": "K", "犔": "L",
        "犕": "M", "犖": "N", "犗": "O", "犘": "P", "犙": "Q", "犚": "R",
        "犛": "S", "犜": "T", "犝": "U", "犞": "V", "犠": "W", "犡": "X",
        "犢": "Y",
        # Lowercase a-z.
        "犪": "a", "犫": "b", "犮": "c", "犱": "d", "犲": "e", "犳": "f",
        "犵": "g", "犹": "h", "犺": "i", "犻": "j", "犽": "k", "犾": "l",
        "犿": "m", "狀": "n", "狄": "o", "狆": "p", "狇": "q", "狉": "r",
        "狊": "s", "狋": "t", "狌": "u", "狏": "v", "狑": "w", "狓": "x",
        "狔": "y", "狕": "z",
    }
)


def repair_embedded_latin_glyphs(text: str) -> str:
    return text.translate(EMBEDDED_LATIN_REPAIRS)


@dataclass(frozen=True)
class BookSpec:
    slug: str
    grade: int
    volume: str
    source_path: str
    source_name: str
    pages: int
    bytes: int
    sha256: str
    sample_text_chars: int
    has_text_layer: bool


def _sha256(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def infer_book_identity(name: str) -> tuple[int, str, str] | None:
    """Return grade, volume, slug for a 人教版 junior-high textbook name."""
    # Both the long bibliographic filenames and the simplified names produced by
    # official viewers are accepted. Exercise books are excluded because they do
    # not contain the exact grade/volume textbook marker used below.
    is_textbook_name = name.startswith("数学") or "义务教育教科书" in name
    if not is_textbook_name or "数学" not in name or "人教版" not in name:
        return None
    for (grade, volume), slug in BOOK_PATTERNS.items():
        grade_cn = {7: "七", 8: "八", 9: "九"}[grade]
        if f"{grade_cn}年级{volume}册" in name:
            return grade, volume, slug
    return None


def inspect_pdf(path: Path, sample_pages: int = 12) -> BookSpec:
    identity = infer_book_identity(path.name)
    if identity is None:
        raise ValueError(f"不是目标教材文件: {path.name}")
    grade, volume, slug = identity
    reader = PdfReader(str(path))
    count = min(sample_pages, len(reader.pages))
    chars = 0
    successful_text_pages = 0
    for i in range(count):
        try:
            extracted = (reader.pages[i].extract_text() or "").strip()
        except Exception:
            # Some official-viewer PDFs contain malformed/custom CFF mappings.
            # They can still render correctly and are valid OCR inputs.
            continue
        chars += len(extracted)
        successful_text_pages += bool(extracted)
    return BookSpec(
        slug=slug,
        grade=grade,
        volume=volume,
        source_path=str(path.resolve()),
        source_name=path.name,
        pages=len(reader.pages),
        bytes=path.stat().st_size,
        sha256=_sha256(path),
        sample_text_chars=chars,
        has_text_layer=(
            successful_text_pages >= max(1, count // 2)
            and chars >= max(200, count * 30)
        ),
    )


def discover_books(source_dir: Path) -> list[BookSpec]:
    books = [inspect_pdf(path) for path in source_dir.glob("*.pdf") if infer_book_identity(path.name)]
    books.sort(key=lambda item: (item.grade, 0 if item.volume == "上" else 1))
    slugs = [item.slug for item in books]
    if len(slugs) != len(set(slugs)):
        raise ValueError("同一册教材出现多个候选 PDF，请移走重复文件后再运行。")
    return books


def write_manifest(books: Iterable[BookSpec], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"schema_version": 1, "books": [asdict(book) for book in books]}
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def page_header(source_name: str, page_number: int) -> str:
    return (
        f"\n\n<!-- source: {source_name}; page: {page_number} -->\n"
        f"<a id=\"page-{page_number}\"></a>\n"
    )


def quality_metrics(text: str) -> dict[str, int | float]:
    visible = re.sub(r"<!--.*?-->|<a\s+[^>]+></a>|\s+", "", text, flags=re.S)
    suspicious = len(SUSPICIOUS_RE.findall(text))
    return {
        "visible_chars": len(visible),
        "formula_blocks": len(FORMULA_RE.findall(text)),
        "suspicious_chars": suspicious,
        "suspicious_ratio": round(suspicious / max(1, len(visible)), 6),
    }


def split_chapters(markdown: str, fallback_title: str) -> list[tuple[str, str]]:
    candidates = list(CHAPTER_RE.finditer(markdown))
    matches = []
    seen_titles: set[str] = set()
    for match in candidates:
        title = re.sub(r"\s+", "", match.group(1)).strip()
        if title in seen_titles:
            continue
        seen_titles.add(title)
        matches.append(match)
    if not matches:
        return [(fallback_title, markdown.strip())]
    parts: list[tuple[str, str]] = []
    prefix = markdown[: matches[0].start()].strip()
    if prefix:
        parts.append((f"{fallback_title}-前置页", prefix))
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(markdown)
        title = re.sub(r"\s+", "", match.group(1)).strip()
        parts.append((title, markdown[match.start() : end].strip()))
    return parts


def safe_filename(title: str, index: int) -> str:
    cleaned = re.sub(r"[<>:\"/\\|?*\x00-\x1f]", "_", title).strip(" ._")
    return f"{index:02d}_{cleaned[:70] or '未命名章节'}.md"

