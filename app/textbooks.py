"""Locate textbook pages and render the original PDF page for vision QA.

Extracted text is used only to suggest a page. It is never sent as evidence to
the vision model; the model receives a PNG rendered from the source PDF.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import subprocess
import tempfile
import time
from functools import lru_cache
from pathlib import Path

from pypdf import PdfReader


ROOT = Path(__file__).resolve().parents[1]
SLUGS = {
    "grade7_up": ("七年级上册", "数学七年级上册·人教版.pdf"),
    "grade7_down": ("七年级下册", "数学七年级下册·人教版.pdf"),
    "grade8_up": ("八年级上册", "数学八年级上册·人教版.pdf"),
    "grade8_down": ("八年级下册", "数学八年级下册·人教版.pdf"),
    "grade9_up": ("九年级上册", "数学九年级上册·人教版.pdf"),
    "grade9_down": ("九年级下册", "数学九年级下册·人教版.pdf"),
}
PAGE_RE = re.compile(r"<!-- source: .*?; page: (\d+) -->")
QUERY_STOP = {"什么", "如何", "怎么", "请问", "解释", "一下", "根据", "教材", "题目", "问题", "数学", "知识", "例题"}


def textbook_dir() -> Path:
    return Path(os.getenv("TEXTBOOK_PDF_DIR", r"E:\大学\比赛\华为ICT"))


def textbook_path(slug: str) -> Path:
    if slug not in SLUGS:
        raise ValueError("未知教材册次")
    path = textbook_dir() / SLUGS[slug][1]
    if not path.is_file():
        raise FileNotFoundError(f"未找到原版教材 PDF：{path}")
    return path


@lru_cache(maxsize=12)
def _page_count(path: str, size: int, mtime_ns: int) -> int:
    return len(PdfReader(path).pages)


def page_count(slug: str) -> int:
    path = textbook_path(slug)
    stat = path.stat()
    return _page_count(str(path), stat.st_size, stat.st_mtime_ns)


def list_textbooks() -> list[dict]:
    result = []
    for slug, (title, _) in SLUGS.items():
        try:
            count = page_count(slug)
        except FileNotFoundError:
            count = 0
        result.append({"slug": slug, "title": title, "page_count": count})
    return result


@lru_cache(maxsize=12)
def _page_texts(slug: str, mtime_ns: int) -> tuple[tuple[int, str], ...]:
    source = ROOT / "kb_build" / "books" / slug / "full.md"
    if not source.is_file():
        return ()
    raw = source.read_text(encoding="utf-8")
    parts = PAGE_RE.split(raw)
    return tuple((int(parts[i]), parts[i + 1]) for i in range(1, len(parts) - 1, 2))


def _search_terms(query: str) -> set[str]:
    # Small Chinese character n-grams locate a likely page despite imperfect
    # extraction. They are not treated as trusted textbook content.
    terms = set()
    for phrase in re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z]{3,}|\d+(?:\.\d+)*", query):
        if phrase in QUERY_STOP:
            continue
        if re.fullmatch(r"[\u4e00-\u9fff]+", phrase):
            terms.update(phrase[i : i + n] for n in (2, 3, 4) for i in range(len(phrase) - n + 1))
        else:
            terms.add(phrase.lower())
    return {term for term in terms if term not in QUERY_STOP}


def search_pages(query: str, slug: str | None = None, limit: int = 5) -> list[dict]:
    terms = _search_terms(query)
    if not terms:
        return []
    candidates = []
    for book in ([slug] if slug else SLUGS):
        if book not in SLUGS:
            raise ValueError("未知教材册次")
        source = ROOT / "kb_build" / "books" / book / "full.md"
        pages = _page_texts(book, source.stat().st_mtime_ns if source.exists() else 0)
        for number, raw in pages:
            content = re.sub(r"\s+", "", raw).lower()
            matches = [term for term in terms if term.lower() in content]
            if len(matches) < 2:
                continue
            score = sum(len(term) - 1 for term in matches)
            candidates.append({"slug": book, "title": SLUGS[book][0], "page": number, "score": score})
    return sorted(candidates, key=lambda row: (-row["score"], row["slug"], row["page"]))[:limit]


def select_pages(query: str, slug: str | None = None, page: int | None = None) -> list[dict]:
    if page is not None:
        if slug is None:
            raise ValueError("指定 PDF 页码时，还需要选择教材册次")
        count = page_count(slug)
        if not 1 <= page <= count:
            raise ValueError(f"PDF 页码应在 1–{count} 之间")
        return [{"slug": slug, "title": SLUGS[slug][0], "page": page}]
    matches = search_pages(query, slug, limit=2)
    # Never silently claim that a weak text match has found the source page.
    if not matches or matches[0]["score"] < 8 or (len(matches) > 1 and matches[0]["score"] < matches[1]["score"] * 1.25):
        raise ValueError("无法可靠定位教材页面。请选择册次并填写 PDF 页码（从文件第一页开始计数）。")
    return [matches[0]]


def render_page(slug: str, page: int) -> Path:
    count = page_count(slug)
    if not 1 <= page <= count:
        raise ValueError(f"PDF 页码应在 1–{count} 之间")
    source = textbook_path(slug)
    stat = source.stat()
    fingerprint = hashlib.sha256(f"{source}:{stat.st_size}:{stat.st_mtime_ns}".encode()).hexdigest()[:16]
    destination = Path(tempfile.gettempdir()) / "lightai-textbook-pages" / fingerprint / f"{page}.png"
    if destination.is_file():
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    prefix = destination.with_suffix("")
    completed = subprocess.run(
        [os.getenv("PDFTOPPM_BIN", "pdftoppm"), "-f", str(page), "-l", str(page), "-singlefile", "-scale-to", "1600", "-png", str(source), str(prefix)],
        capture_output=True, text=True, timeout=90,
    )
    if completed.returncode or not destination.is_file():
        raise RuntimeError(f"教材页面渲染失败：{completed.stderr.strip()[:300]}")
    if destination.stat().st_size > 5 * 1024 * 1024:
        destination.unlink(missing_ok=True)
        raise ValueError("页面图片超过 AgentArts 的 5 MB 限制，请降低渲染尺寸")
    return destination


def signed_page_url(slug: str, page: int, *, now: int | None = None) -> str:
    base = os.getenv("VISION_PUBLIC_BASE_URL", "").strip().rstrip("/")
    secret = os.getenv("VISION_IMAGE_URL_SECRET", "").strip()
    if not base.startswith("https://") or not secret:
        raise RuntimeError("视觉调用需要 HTTPS 公网地址 VISION_PUBLIC_BASE_URL 和 VISION_IMAGE_URL_SECRET")
    expiry = (now or int(time.time())) + 600
    message = f"{slug}:{page}:{expiry}".encode()
    signature = hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()
    return f"{base}/api/textbooks/{slug}/pages/{page}.png?expires={expiry}&sig={signature}"


def valid_page_signature(slug: str, page: int, expires: str, sig: str, *, now: int | None = None) -> bool:
    secret = os.getenv("VISION_IMAGE_URL_SECRET", "").strip()
    if not secret or not expires.isdigit() or not sig or int(expires) < (now or int(time.time())):
        return False
    if int(expires) > (now or int(time.time())) + 3600:
        return False
    expected = hmac.new(secret.encode(), f"{slug}:{page}:{expires}".encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, expected)
