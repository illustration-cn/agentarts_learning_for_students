"""Run PP-StructureV3 on scanned textbooks and create page-aware Markdown."""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
from pathlib import Path
from typing import Any

from textbook_pipeline import (
    discover_books,
    infer_book_identity,
    inspect_pdf,
    page_header,
    quality_metrics,
    write_manifest,
)


def markdown_text(markdown_payload: Any) -> str:
    if isinstance(markdown_payload, str):
        return markdown_payload
    if isinstance(markdown_payload, dict):
        for key in ("markdown_texts", "markdown_text", "text", "content"):
            value = markdown_payload.get(key)
            if isinstance(value, str):
                return value
        for value in markdown_payload.values():
            found = markdown_text(value)
            if found:
                return found
    if isinstance(markdown_payload, (list, tuple)):
        pieces = [markdown_text(item) for item in markdown_payload]
        return "\n\n".join(piece for piece in pieces if piece)
    return ""


def save_markdown_images(markdown_payload: Any, output_dir: Path) -> None:
    if not isinstance(markdown_payload, dict):
        return
    images = markdown_payload.get("markdown_images", {})
    if not isinstance(images, dict):
        return
    for relative_path, image in images.items():
        destination = output_dir / str(relative_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if hasattr(image, "save"):
            image.save(destination)


def result_page_index(result: Any, fallback: int) -> int:
    payload = getattr(result, "json", {})
    if callable(payload):
        payload = payload()
    if isinstance(payload, dict):
        payload = payload.get("res", payload)
        value = payload.get("page_index") if isinstance(payload, dict) else None
        if isinstance(value, int):
            return value + 1
    return fallback


def process_book(
    pipeline: Any,
    source: Path,
    slug: str,
    output_root: Path,
    force: bool,
    render_scale: float,
    start_page: int | None,
    end_page: int | None,
    selected_pages: set[int] | None,
) -> dict[str, Any]:
    book_dir = output_root / "books" / slug
    assets_dir = book_dir / "assets"
    pages_dir = book_dir / "pages"
    combined_path = book_dir / "full.md"
    report_path = book_dir / "quality.json"
    if combined_path.exists() and report_path.exists() and not force:
        return json.loads(report_path.read_text(encoding="utf-8"))

    book_dir.mkdir(parents=True, exist_ok=True)
    pages_dir.mkdir(parents=True, exist_ok=True)
    # Render and recognize one page at a time. Besides reducing peak memory,
    # this makes long textbook jobs genuinely resumable after interruption.
    import numpy as np
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(source)
    predictor = getattr(pipeline, "predict_iter", pipeline.predict)
    first = max(1, start_page or 1)
    last = min(len(document), end_page or len(document))
    page_numbers = sorted(selected_pages) if selected_pages else range(first, last + 1)
    for page_number in page_numbers:
        if page_number < 1 or page_number > len(document):
            continue
        page_path = pages_dir / f"page_{page_number:04d}.md"
        if page_path.exists() and not force:
            print(f"[{slug}] 跳过已完成第 {page_number} 页", flush=True)
            continue
        page = document[page_number - 1]
        image = page.render(scale=render_scale).to_pil().convert("RGB")
        # PaddleX masks formula regions in-place; PIL's array view is read-only.
        results = predictor(input=np.array(image, copy=True))
        page_parts: list[str] = []
        for result in results:
            payload = getattr(result, "markdown", "")
            page_parts.append(markdown_text(payload).strip())
            save_markdown_images(payload, assets_dir)
        page_text = page_header(source.name, page_number) + "\n\n".join(
            part for part in page_parts if part
        )
        page_path.write_text(page_text, encoding="utf-8")
        print(f"[{slug}] 已识别第 {page_number} 页", flush=True)

    pages: list[tuple[int, str]] = []
    for page_path in sorted(pages_dir.glob("page_*.md")):
        try:
            page_number = int(page_path.stem.split("_")[-1])
        except ValueError:
            continue
        if page_number <= len(document):
            pages.append((page_number, page_path.read_text(encoding="utf-8")))

    pages.sort(key=lambda item: item[0])
    combined = "".join(text for _, text in pages).strip() + "\n"
    combined_path.write_text(combined, encoding="utf-8")
    report = {
        "slug": slug,
        "source_name": source.name,
        "ocr_pages": len(pages),
        **quality_metrics(combined),
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="对扫描版数学教材进行版面和公式 OCR。")
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, default=Path("kb_build"))
    parser.add_argument("--book", action="append", help="只处理指定 slug，可多次传入")
    parser.add_argument("--device", default=os.getenv("PADDLE_DEVICE", "cpu"))
    parser.add_argument("--render-scale", type=float, default=1.8)
    parser.add_argument("--start-page", type=int)
    parser.add_argument("--end-page", type=int)
    parser.add_argument("--pages", help="逗号分隔的页码；用于选择性高精度复识别")
    parser.add_argument("--layout-model", default="PP-DocLayout-S")
    parser.add_argument("--text-det-model", default="PP-OCRv5_mobile_det")
    parser.add_argument("--text-rec-model", default="PP-OCRv5_mobile_rec")
    parser.add_argument("--formula-model", default="PP-FormulaNet_plus-S")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    selected_pages = (
        {int(value.strip()) for value in args.pages.split(",") if value.strip()}
        if args.pages
        else None
    )

    # The managed sandbox blocks Windows registry reads. Python's mimetypes
    # module consults the registry during PaddleX/OpenPyXL import even though OCR
    # does not need those entries, so keep the standard built-in MIME table.
    if os.name == "nt":
        mimetypes.MimeTypes.read_windows_registry = lambda self, strict=True: None

    try:
        from paddleocr import PPStructureV3
    except ImportError as exc:
        raise SystemExit("缺少 PaddleOCR。请按 docs/textbook-ocr.md 创建 OCR 环境。") from exc

    if args.book:
        wanted = set(args.book)
        books = []
        for path in args.source.glob("*.pdf"):
            identity = infer_book_identity(path.name)
            if identity and identity[2] in wanted:
                books.append(inspect_pdf(path))
        books.sort(key=lambda item: item.slug)
    else:
        books = discover_books(args.source)
    write_manifest(books, args.output / "source_manifest.json")
    selected = [book for book in books if not args.book or book.slug in set(args.book)]
    pipeline = PPStructureV3(
        device=args.device,
        layout_detection_model_name=args.layout_model,
        text_detection_model_name=args.text_det_model,
        text_recognition_model_name=args.text_rec_model,
        formula_recognition_model_name=args.formula_model,
        # PaddlePaddle is pinned to 3.2.2 because 3.3.x has a known oneDNN/PIR
        # conversion regression for document-layout models on CPU.
        enable_mkldnn=True,
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        use_formula_recognition=True,
        # Ordinary textbook tables are still read by layout + OCR. The dedicated
        # table reconstruction models add substantial download/inference cost and
        # are unnecessary for the AgentArts Markdown corpus.
        use_table_recognition=False,
        use_seal_recognition=False,
    )
    reports = []
    for book in selected:
        reports.append(
            process_book(
                pipeline,
                Path(book.source_path),
                book.slug,
                args.output,
                args.force,
                args.render_scale,
                args.start_page,
                args.end_page,
                selected_pages,
            )
        )
    (args.output / "ocr_report.json").write_text(
        json.dumps(reports, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(reports, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

