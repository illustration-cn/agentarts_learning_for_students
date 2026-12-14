"""OCR worker for scanned student PDFs and images.

This runs in the dedicated PaddleOCR environment so the lightweight web server
does not need to import or keep document models in memory.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
from pathlib import Path
from typing import Any


def markdown_text(payload: Any) -> str:
    if isinstance(payload, str):
        return payload
    if isinstance(payload, dict):
        for key in ("markdown_texts", "markdown_text", "text", "content"):
            value = payload.get(key)
            if isinstance(value, str):
                return value
        parts = [markdown_text(value) for value in payload.values()]
        return "\n\n".join(part for part in parts if part)
    if isinstance(payload, (list, tuple)):
        parts = [markdown_text(value) for value in payload]
        return "\n\n".join(part for part in parts if part)
    return ""


def clean(text: str) -> str:
    text = text.replace("\ufffd", "")
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    return re.sub(r"\n{4,}", "\n\n\n", text).strip()


def recognize_image(pipeline: Any, image: Any) -> str:
    import numpy as np

    predictor = getattr(pipeline, "predict_iter", pipeline.predict)
    parts = []
    # PaddleX masks formula regions in-place, hence the writable copy.
    for result in predictor(input=np.array(image.convert("RGB"), copy=True)):
        parts.append(markdown_text(getattr(result, "markdown", "")))
    return clean("\n\n".join(part for part in parts if part))


def inputs(source: Path, render_scale: float, max_pages: int):
    from PIL import Image

    if source.suffix.lower() == ".pdf":
        import pypdfium2 as pdfium

        document = pdfium.PdfDocument(source)
        if len(document) > max_pages:
            raise ValueError(f"扫描版PDF最多支持 {max_pages} 页，当前为 {len(document)} 页")
        for number in range(1, len(document) + 1):
            page = document[number - 1]
            yield number, page.render(scale=render_scale).to_pil()
    else:
        with Image.open(source) as image:
            yield 1, image.copy()


def main() -> int:
    parser = argparse.ArgumentParser(description="识别学生上传的扫描 PDF 或图片。")
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--device", default=os.getenv("PADDLE_DEVICE", "cpu"))
    parser.add_argument("--render-scale", type=float, default=1.8)
    parser.add_argument(
        "--max-pages", type=int, default=int(os.getenv("MATERIAL_OCR_MAX_PAGES", "80"))
    )
    args = parser.parse_args()

    if os.name == "nt":
        mimetypes.MimeTypes.read_windows_registry = lambda self, strict=True: None

    from paddleocr import PPStructureV3

    pipeline = PPStructureV3(
        device=args.device,
        layout_detection_model_name=os.getenv("MATERIAL_LAYOUT_MODEL", "PP-DocLayout-S"),
        text_detection_model_name=os.getenv("MATERIAL_TEXT_DET_MODEL", "PP-OCRv5_mobile_det"),
        text_recognition_model_name=os.getenv("MATERIAL_TEXT_REC_MODEL", "PP-OCRv5_mobile_rec"),
        formula_recognition_model_name=os.getenv(
            "MATERIAL_FORMULA_MODEL", "PP-FormulaNet_plus-S"
        ),
        enable_mkldnn=True,
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        use_formula_recognition=True,
        use_table_recognition=False,
        use_seal_recognition=False,
    )

    pages = []
    for number, image in inputs(args.source, args.render_scale, args.max_pages):
        text = recognize_image(pipeline, image)
        pages.append(f"## 第 {number} 页\n\n{text}")
        print(f"已识别第 {number} 页", flush=True)

    combined = clean("\n\n".join(pages))
    visible = re.sub(r"\s+|<[^>]+>", "", combined)
    payload = {
        "method": "paddleocr_layout_formula",
        "page_count": len(pages),
        "text": combined,
        "quality": {
            "visible_chars": len(visible),
            "formula_blocks": len(re.findall(r"\$[^$]+\$|\\frac|\\sqrt|\\begin", combined)),
            "suspicious_chars": len(re.findall(r"[�□■]", combined)),
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
