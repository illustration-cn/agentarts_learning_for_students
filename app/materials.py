"""Private per-student material storage and lightweight local retrieval."""

from __future__ import annotations

import base64
import io
import json
import logging
import os
import re
import sqlite3
import subprocess
import tempfile
import uuid
import zipfile
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
from html import unescape
from pathlib import Path
from xml.etree import ElementTree

from app.store import connect

ROOT = Path(__file__).resolve().parents[1]
MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_TEXT_CHARS = 350_000
SUPPORTED = {
    ".txt", ".md", ".csv", ".json", ".html", ".htm", ".docx", ".pdf",
    ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff",
}


@dataclass(frozen=True)
class ExtractionResult:
    text: str
    method: str
    page_count: int = 1
    quality: dict | None = None


def init_materials_db():
    with closing(connect()) as db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS student_materials (
              id TEXT PRIMARY KEY,
              student_id TEXT NOT NULL,
              filename TEXT NOT NULL,
              text_content TEXT NOT NULL,
              char_count INTEGER NOT NULL,
              extraction_method TEXT NOT NULL DEFAULT 'native_text',
              page_count INTEGER NOT NULL DEFAULT 1,
              quality_json TEXT NOT NULL DEFAULT '{}',
              created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )"""
        )
        columns = {row[1] for row in db.execute("PRAGMA table_info(student_materials)")}
        migrations = {
            "extraction_method": "TEXT NOT NULL DEFAULT 'native_text'",
            "page_count": "INTEGER NOT NULL DEFAULT 1",
            "quality_json": "TEXT NOT NULL DEFAULT '{}'",
        }
        for name, definition in migrations.items():
            if name not in columns:
                db.execute(f"ALTER TABLE student_materials ADD COLUMN {name} {definition}")


def _decode_text(data):
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            pass
    raise ValueError("无法识别文本编码，请转换为UTF-8后重试")


def _extract_docx(data):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            xml = archive.read("word/document.xml")
    except (zipfile.BadZipFile, KeyError) as exc:
        raise ValueError("DOCX文件损坏或格式不正确") from exc
    root = ElementTree.fromstring(xml)
    paragraphs = []
    for paragraph in root.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"):
        text = "".join(
            node.text or ""
            for node in paragraph.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t")
        )
        if text.strip():
            paragraphs.append(text.strip())
    return "\n".join(paragraphs)


def _clean_text(text):
    fullwidth = str.maketrans(
        {**{chr(code): chr(code - 0xFEE0) for code in range(0xFF01, 0xFF5F)}, "\u3000": " "}
    )
    text = text.translate(fullwidth).replace("\ufffd", "")
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    text = re.sub(r"[\t\u00a0]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _ocr_python():
    configured = os.getenv("MATERIAL_OCR_PYTHON")
    if configured:
        return Path(configured)
    executable = "python.exe" if os.name == "nt" else "python"
    return ROOT / ".ocr-env" / ("Scripts" if os.name == "nt" else "bin") / executable


def _ocr_extract(filename, data):
    python = _ocr_python()
    worker = ROOT / "tools" / "recognize_student_material.py"
    if not python.exists() or not worker.exists():
        raise ValueError(
            "该文件需要OCR，但OCR环境尚未安装；请按 docs/textbook-ocr.md 配置 .ocr-env"
        )
    suffix = Path(filename).suffix.lower()
    timeout = max(60, int(os.getenv("MATERIAL_OCR_TIMEOUT_SECONDS", "900")))
    with tempfile.TemporaryDirectory(prefix="lightai-material-") as temp:
        temp_dir = Path(temp)
        source = temp_dir / f"source{suffix}"
        result_path = temp_dir / "result.json"
        source.write_bytes(data)
        try:
            completed = subprocess.run(
                [str(python), str(worker), str(source), "--output", str(result_path)],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise ValueError(f"OCR识别超过 {timeout} 秒，请缩小文件或减少页数") from exc
        if completed.returncode != 0 or not result_path.exists():
            detail = (completed.stderr or completed.stdout).strip().splitlines()
            message = detail[-1] if detail else "OCR未返回结果"
            raise ValueError(f"OCR识别失败：{message[:240]}")
        payload = json.loads(result_path.read_text(encoding="utf-8"))
    return ExtractionResult(
        text=_clean_text(str(payload.get("text", ""))),
        method=str(payload.get("method", "ocr")),
        page_count=int(payload.get("page_count", 1)),
        quality=payload.get("quality") or {},
    )


def _extract_pdf(filename, data):
    # Some publisher PDFs contain malformed custom CFF mappings. They are still
    # readable; keep pypdf's font diagnostics out of the web-server console.
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ValueError("服务器未安装pypdf，暂时无法解析PDF") from exc
    try:
        reader = PdfReader(io.BytesIO(data))
        pages = []
        nonempty = 0
        for number, page in enumerate(reader.pages, 1):
            try:
                text = (page.extract_text() or "").strip()
            except Exception:
                text = ""
            nonempty += bool(text)
            pages.append(f"\n\n## 第 {number} 页\n\n{text}")
        extracted = _clean_text("".join(pages))
        page_count = len(reader.pages)
        enough_text = (
            nonempty >= max(1, page_count // 2)
            and len(extracted) >= max(80, page_count * 30)
        )
        if enough_text:
            return ExtractionResult(
                extracted,
                "pdf_text_layer",
                page_count,
                {"nonempty_pages": nonempty, "visible_chars": len(extracted)},
            )
        return _ocr_extract(filename, data)
    except Exception as exc:
        if isinstance(exc, ValueError):
            raise
        raise ValueError("PDF解析失败或文件已加密") from exc


def extract_material(filename, data):
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED:
        raise ValueError("支持 txt、md、csv、json、html、docx、pdf 和常见图片格式")
    if not data:
        raise ValueError("文件内容为空")
    if len(data) > MAX_FILE_BYTES:
        raise ValueError("单个文件不能超过20MB")
    if suffix == ".docx":
        result = ExtractionResult(_extract_docx(data), "docx_text")
    elif suffix == ".pdf":
        result = _extract_pdf(filename, data)
    elif suffix in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}:
        result = _ocr_extract(filename, data)
    else:
        text = _decode_text(data)
        if suffix in {".html", ".htm"}:
            text = unescape(re.sub(r"<[^>]+>", " ", text))
        result = ExtractionResult(text, "native_text")
    text = _clean_text(result.text)
    if len(text) < 20:
        raise ValueError("没有识别到足够文字，请上传更清晰的文件")
    return ExtractionResult(
        text[:MAX_TEXT_CHARS], result.method, result.page_count, result.quality or {}
    )


def extract_text(filename, data):
    """Compatibility wrapper used by existing callers and tests."""
    return extract_material(filename, data).text


def add_material(student_id, filename, encoded_content):
    try:
        data = base64.b64decode(encoded_content, validate=True)
    except Exception as exc:
        raise ValueError("文件传输内容无效") from exc
    safe_name = Path(filename).name[:180]
    extraction = extract_material(safe_name, data)
    text = extraction.text
    material_id = uuid.uuid4().hex
    with closing(connect()) as db:
        count = db.execute(
            "SELECT COUNT(*) FROM student_materials WHERE student_id=?", (student_id,)
        ).fetchone()[0]
        if count >= 12:
            raise ValueError("每名学生最多保存12份资料，请先删除不需要的资料")
        db.execute(
            """INSERT INTO student_materials(
              id,student_id,filename,text_content,char_count,
              extraction_method,page_count,quality_json
            ) VALUES(?,?,?,?,?,?,?,?)""",
            (
                material_id, student_id, safe_name, text, len(text),
                extraction.method, extraction.page_count,
                json.dumps(extraction.quality or {}, ensure_ascii=False),
            ),
        )
    return {
        "id": material_id,
        "filename": safe_name,
        "char_count": len(text),
        "extraction_method": extraction.method,
        "page_count": extraction.page_count,
    }


def list_materials(student_id):
    with closing(connect()) as db:
        rows = db.execute(
            """SELECT id,filename,char_count,extraction_method,page_count,created_at
               FROM student_materials WHERE student_id=? ORDER BY created_at DESC""",
            (student_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def delete_material(student_id, material_id):
    with closing(connect()) as db:
        cursor = db.execute(
            "DELETE FROM student_materials WHERE id=? AND student_id=?",
            (material_id, student_id),
        )
    return cursor.rowcount > 0


def _chunks(text, size=700, overlap=100):
    paragraphs = [item.strip() for item in re.split(r"\n+", text) if item.strip()]
    chunks, current = [], ""
    for paragraph in paragraphs:
        if current and len(current) + len(paragraph) + 1 > size:
            chunks.append(current)
            current = current[-overlap:] + "\n" + paragraph
        else:
            current = f"{current}\n{paragraph}".strip()
        while len(current) > size * 2:
            chunks.append(current[:size])
            current = current[size - overlap :]
    if current:
        chunks.append(current)
    return chunks


def _terms(text):
    lowered = text.lower()
    words = re.findall(r"[a-z0-9_]+", lowered)
    chinese = "".join(re.findall(r"[\u4e00-\u9fff]", lowered))
    bigrams = [chinese[index : index + 2] for index in range(max(0, len(chinese) - 1))]
    return Counter(words + bigrams)


def search_materials(student_id, query, top_k=3):
    query_terms = _terms(query)
    if not query_terms:
        return []
    with closing(connect()) as db:
        rows = db.execute(
            "SELECT id,filename,text_content FROM student_materials WHERE student_id=?",
            (student_id,),
        ).fetchall()
    ranked = []
    for row in rows:
        for index, chunk in enumerate(_chunks(row["text_content"])):
            terms = _terms(chunk)
            overlap = sum(min(count, terms.get(term, 0)) for term, count in query_terms.items())
            if overlap:
                normalization = max(1.0, len(terms) ** 0.5)
                ranked.append((overlap / normalization, row["filename"], index, chunk))
    ranked.sort(key=lambda item: (-item[0], item[1], item[2]))
    return [
        {"filename": filename, "excerpt": chunk, "score": round(score, 4)}
        for score, filename, _, chunk in ranked[:top_k]
    ]
