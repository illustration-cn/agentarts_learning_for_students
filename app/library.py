"""Per-student textbook selection; original PDFs stay in the local textbook store."""

from __future__ import annotations

from contextlib import closing

from app.store import connect
from app.textbooks import SLUGS, list_textbooks


# Official PEP catalog. Direct book.pep.com.cn links reject off-site referrers.
PEP_MATH_CATALOG_URL = "https://jc.pep.com.cn/?filed=%E5%88%9D%E4%B8%AD&subject=%E6%95%B0%E5%AD%A6"


REGIONS = (
    "北京", "天津", "河北", "山西", "内蒙古", "辽宁", "吉林", "黑龙江", "上海", "江苏",
    "浙江", "安徽", "福建", "江西", "山东", "河南", "湖北", "湖南", "广东", "广西",
    "海南", "重庆", "四川", "贵州", "云南", "西藏", "陕西", "甘肃", "青海", "宁夏", "新疆",
)


def init_library_db() -> None:
    with closing(connect()) as db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS textbook_assignments (
                student_id TEXT PRIMARY KEY,
                region TEXT NOT NULL,
                grade INTEGER NOT NULL,
                edition TEXT NOT NULL,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )"""
        )


def get_assignment(student_id: str) -> dict:
    with closing(connect()) as db:
        row = db.execute(
            "SELECT region,grade,edition FROM textbook_assignments WHERE student_id=?",
            (student_id,),
        ).fetchone()
    if not row:
        return {"region": "", "grade": None, "edition": "", "textbooks": []}
    catalog = {item["slug"]: item for item in list_textbooks()}
    books = []
    current_grade = row["grade"]
    ordered_grades = (current_grade, *(grade for grade in (7, 8, 9) if grade != current_grade))
    for grade in ordered_grades:
        for suffix in ("up", "down"):
            slug = f"grade{grade}_{suffix}"
            item = catalog.get(slug, {"slug": slug, "title": SLUGS[slug][0], "page_count": 0})
            books.append({
                **item, "edition": row["edition"], "kind": "textbook",
                "current_grade": grade == current_grade,
                "online_url": PEP_MATH_CATALOG_URL,
                "online_source": "人民教育出版社",
            })
    return {"region": row["region"], "grade": row["grade"], "edition": row["edition"], "textbooks": books}


def assign_textbooks(student_id: str, region: str, grade: int, edition: str, confirmed: bool) -> dict:
    if region not in REGIONS:
        raise ValueError("请选择省级地区")
    if grade not in (7, 8, 9):
        raise ValueError("请选择七、八或九年级")
    if edition != "人教版" or not confirmed:
        raise ValueError("目前本地只有人教版教材，请核对学校课本封面并确认版本")
    for suffix in ("up", "down"):
        slug = f"grade{grade}_{suffix}"
        if slug not in SLUGS:
            raise ValueError("缺少所选年级的教材册次")
    with closing(connect()) as db:
        db.execute(
            """INSERT INTO textbook_assignments(student_id,region,grade,edition)
               VALUES(?,?,?,?) ON CONFLICT(student_id) DO UPDATE SET
               region=excluded.region,grade=excluded.grade,edition=excluded.edition,
               updated_at=CURRENT_TIMESTAMP""",
            (student_id, region, grade, edition),
        )
    return get_assignment(student_id)
