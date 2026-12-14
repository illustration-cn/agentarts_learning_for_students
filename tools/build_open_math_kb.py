"""Build an AgentArts text KB from LibreMath's CC BY 4.0 data export.

Run manually when updating the public KB. The application never calls the
upstream site during student chats.
"""

from __future__ import annotations

import argparse
import json
import re
import urllib.request
from collections import Counter
from pathlib import Path


BASE = "https://libremath.cn"
TYPES = {"def", "theorem", "formula", "model", "idea"}
BLOCK = re.compile(r"<!-- SLUG: ([^ ]+) -->\s*\n(.*?)(?=\n---\n\s*<!-- SLUG: |\Z)", re.S)
EXERCISE_HEADING = re.compile(r"^(?:典例精析|经典例题|练习|随堂练习|自测|常见问题|FAQ|正例|反例)(?:[:：].*)?$")


def download(name: str) -> bytes:
    request = urllib.request.Request(
        f"{BASE}/{name}", headers={"User-Agent": "Mozilla/5.0", "Accept": "*/*"}
    )
    with urllib.request.urlopen(request, timeout=90) as response:
        return response.read()


def select_entry(entry: dict) -> bool:
    if entry.get("grade") not in (7, 8, 9):
        return False
    kind = entry.get("type")
    if kind == "textbook":
        return str(entry.get("slug", "")).startswith("renjiao-")
    return kind in TYPES


def strip_exercises(body: str) -> str:
    """Keep concept explanations while omitting question/example sections."""
    output = []
    skip_level = None
    for line in body.splitlines():
        heading = re.match(r"^(#{2,6})\s+(.+)$", line)
        if heading:
            level = len(heading.group(1))
            if skip_level is not None and level <= skip_level:
                skip_level = None
            if EXERCISE_HEADING.fullmatch(heading.group(2).strip()):
                skip_level = level
                continue
        if skip_level is None:
            output.append(line)
    return "\n".join(output).strip()


def build(metadata: dict, full_text: str, output: Path) -> dict:
    blocks = {slug: body.strip() for slug, body in BLOCK.findall(full_text)}
    output.mkdir(parents=True, exist_ok=True)
    counts = Counter()
    missing = []
    for grade in (7, 8, 9):
        lines = [
            f"# 初中数学 {grade} 年级公开知识库",
            "",
            "来源：LibreMath（https://libremath.cn），内容按 CC BY 4.0 许可使用。",
            "每条内容保留原页面链接；本文件是公开教辅，不是人民教育出版社教材原文。",
            "",
        ]
        for entry in metadata.get("entries", []):
            if entry.get("grade") != grade or not select_entry(entry):
                continue
            slug = entry.get("slug")
            body = blocks.get(slug)
            if not body:
                missing.append(slug)
                continue
            body = strip_exercises(body)
            lines.extend([body, "", "---", ""])
            counts[f"grade{grade}"] += 1
            counts[entry.get("type", "unknown")] += 1
        if counts[f"grade{grade}"] == 0:
            raise ValueError(f"{grade} 年级没有可用条目，拒绝生成空文件")
        (output / f"初中数学_{grade}年级_LibreMath_CC-BY-4.0.md").write_text(
            "\n".join(lines), encoding="utf-8"
        )
    manifest = {
        "source": BASE,
        "license": "CC BY 4.0",
        "generated_at_upstream": metadata.get("generatedAt"),
        "source_content_version": metadata.get("contentVersion"),
        "counts": dict(counts),
        "missing_slugs": missing,
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("kb_build/open_math_kb"))
    args = parser.parse_args()
    metadata = json.loads(download("libremath.json"))
    full_text = download("llms-full.txt").decode("utf-8")
    print(json.dumps(build(metadata, full_text, args.output), ensure_ascii=False))


if __name__ == "__main__":
    main()
