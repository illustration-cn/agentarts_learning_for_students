"""Rule-based adaptive item selection for the demo."""

from __future__ import annotations
from typing import Any

def select_next_question(questions: list[dict[str, Any]], mastery: dict[str, float], attempted_ids: set[str], knowledge_points: dict[str, dict[str, Any]]):
    candidates = [q for q in questions if q["id"] not in attempted_ids]
    if not candidates: return None
    def score(q):
        kp_ids = q["knowledge_point_ids"]
        probs = [mastery.get(kp, 0.25) for kp in kp_ids]
        avg = sum(probs) / len(probs)
        uncertainty = 1.0 - abs(avg - 0.5) * 2.0
        target = 0.25 + 0.65 * avg
        match = 1.0 - abs(float(q["difficulty"]) - target)
        importance = sum(float(knowledge_points[k].get("importance", 1.0)) for k in kp_ids) / len(kp_ids)
        total = 0.58 * uncertainty + 0.30 * match + 0.12 * importance
        reason = f"优先诊断不确定知识点；当前平均掌握度 {avg:.0%}，题目难度 {q['difficulty']:.0%}。"
        return total, reason
    ranked = [(score(q), q) for q in candidates]
    ranked.sort(key=lambda item: (-item[0][0], item[1]["id"]))
    selected = dict(ranked[0][1]); selected["selection_reason"] = ranked[0][0][1]
    return selected
