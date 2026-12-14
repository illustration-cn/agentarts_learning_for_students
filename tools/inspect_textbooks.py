from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from textbook_pipeline import discover_books, write_manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="盘点七至九年级人教版数学教材 PDF。")
    parser.add_argument("source", type=Path, help="包含六册 PDF 的目录")
    parser.add_argument("--output", type=Path, default=Path("kb_build/source_manifest.json"))
    args = parser.parse_args()

    books = discover_books(args.source)
    write_manifest(books, args.output)
    print(json.dumps([asdict(book) for book in books], ensure_ascii=False, indent=2))
    missing = sorted(set(slug for slug in ("grade7_up", "grade7_down", "grade8_up", "grade8_down", "grade9_up", "grade9_down")) - {b.slug for b in books})
    if missing:
        print(f"缺少册次: {', '.join(missing)}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

