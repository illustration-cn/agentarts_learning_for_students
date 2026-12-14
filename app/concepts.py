"""Retrieve passages from the same open corpus exported for AgentArts."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "kb_build" / "open_math_kb"
FALLBACK = ROOT / "kb_build" / "agentarts" / "初中数学概念公式_去题版.md"
STOP = {"什么", "如何", "怎么", "请问", "解释", "一下", "数学", "教材", "知识", "问题"}


@lru_cache(maxsize=1)
def load_concepts() -> tuple[dict[str, str], ...]:
    items = []
    for path in sorted(CORPUS.glob("*.md")):
        content = path.read_text(encoding="utf-8")
        for article in re.split(r"\n---\n", content):
            title_match = re.search(r"^# (.+)$", article, re.M)
            url_match = re.search(r"^URL: (https://\S+)", article, re.M)
            if not title_match or not url_match:
                continue
            title, url = title_match.group(1), url_match.group(1)
            paragraphs = [p.strip() for p in re.split(r"\n\s*\n", article) if p.strip()]
            for paragraph in paragraphs[1:]:
                if len(paragraph) < 30 or paragraph.startswith("URL:"):
                    continue
                items.append({"section": title, "excerpt": paragraph, "filename": path.name, "url": url})
    if items:
        return tuple(items)
    if not FALLBACK.exists():
        return ()
    section = ""
    for line in FALLBACK.read_text(encoding="utf-8").splitlines():
        if line.startswith("## ") or line.startswith("### "):
            section = line.lstrip("# ")
        elif line.startswith("- "):
            items.append({"section": section, "excerpt": line[2:].strip(), "filename": FALLBACK.name, "url": ""})
    return tuple(items)


def _terms(text: str) -> set[str]:
    normalized = re.sub(r"\s+", "", text.lower())
    chinese = re.findall(r"[\u4e00-\u9fff]+", normalized)
    terms = set(re.findall(r"[a-z]+|\d+", normalized))
    for run in chinese:
        terms.update(run[i : i + 2] for i in range(len(run) - 1))
        if len(run) == 1:
            terms.add(run)
    return terms - STOP


def search_concepts(query: str, top_k: int = 4) -> list[dict[str, str]]:
    core = re.sub(r"^(?:什么是|什么叫|请解释|请问|如何|怎么)", "", query.strip())
    core = re.sub(r"(?:是什么|怎么化简|如何化简|有什么性质|的定义|的概念|是什么)[？?]?$", "", core).strip("？? ")
    q = _terms(core)
    if not q:
        return []
    scored = []
    for item in load_concepts():
        text = item["excerpt"]
        overlap = q & _terms(item["section"] + " " + text)
        if not overlap:
            continue
        title = re.sub(r"^\[[^]]+\]\s*", "", item["section"])
        score = len(overlap) / max(1, len(q))
        score += 3 * len(q & _terms(title)) / max(1, len(q))
        if core == title:
            score += 8
        elif core and core in title:
            score += 3
        if query.strip() in text:
            score += 2
        if query.strip() in item["section"]:
            score += 2
        scored.append((score, item))
    scored.sort(key=lambda row: row[0], reverse=True)
    selected, seen = [], set()
    for _, item in scored:
        if item["url"] in seen:
            continue
        seen.add(item["url"])
        selected.append(item)
        if len(selected) >= top_k:
            break
    return selected
