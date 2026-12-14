"""SQLite-backed learning state and domain service."""

from __future__ import annotations
import json, sqlite3, uuid
from contextlib import closing
from pathlib import Path
from typing import Any
from app.algorithms.adaptive import select_next_question
from app.algorithms.bkt import DEFAULT_PARAMETERS, mastery_status, update_mastery

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DB_PATH = ROOT / "learning_demo.db"

def _read(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))

CHAPTER21_KNOWLEDGE = _read("knowledge_points.json")
for point in CHAPTER21_KNOWLEDGE:
    point.setdefault("grade", 9)
    point.setdefault("domain", "方程与不等式")
SCREENING_KNOWLEDGE = _read("junior_screening_knowledge_points.json")
KNOWLEDGE = SCREENING_KNOWLEDGE + CHAPTER21_KNOWLEDGE
RELATIONS = _read("junior_screening_relations.json") + _read("relations.json")
CHAPTER21_QUESTIONS = _read("questions.json")
for question in CHAPTER21_QUESTIONS:
    question.setdefault("grade", 9)
    question.setdefault("domain", "方程与不等式")
    question.setdefault("screening", False)
QUESTIONS = _read("junior_screening_questions.json") + CHAPTER21_QUESTIONS
CURRICULUM = _read("curriculum.json")
KP_BY_ID = {x["id"]: x for x in KNOWLEDGE}
QUESTION_BY_ID = {x["id"]: x for x in QUESTIONS}

def connect():
    db = sqlite3.connect(DB_PATH, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db

def init_db():
    with closing(connect()) as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS sessions (
          id TEXT PRIMARY KEY, student_id TEXT NOT NULL, status TEXT NOT NULL,
          max_questions INTEGER NOT NULL, scope TEXT NOT NULL DEFAULT 'junior_all',
          created_at TEXT DEFAULT CURRENT_TIMESTAMP,
          completed_at TEXT
        );
        CREATE TABLE IF NOT EXISTS mastery (
          student_id TEXT NOT NULL, kp_id TEXT NOT NULL, probability REAL NOT NULL,
          attempts INTEGER NOT NULL DEFAULT 0, updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(student_id, kp_id)
        );
        CREATE TABLE IF NOT EXISTS attempts (
          id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL,
          question_id TEXT NOT NULL, answer TEXT NOT NULL, correct INTEGER NOT NULL,
          audit_json TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(session_id, question_id), FOREIGN KEY(session_id) REFERENCES sessions(id)
        );
        """)
        columns = {row[1] for row in db.execute("PRAGMA table_info(sessions)")}
        if "scope" not in columns:
            db.execute("ALTER TABLE sessions ADD COLUMN scope TEXT NOT NULL DEFAULT 'chapter21'")

def public_question(q):
    if not q: return None
    return {k:v for k,v in q.items() if k not in {"answer","explanation"}}

def mastery_map(db, student_id):
    rows = db.execute("SELECT kp_id, probability FROM mastery WHERE student_id=?", (student_id,)).fetchall()
    return {row["kp_id"]: float(row["probability"]) for row in rows}

def attempted_ids(db, session_id):
    return {row[0] for row in db.execute("SELECT question_id FROM attempts WHERE session_id=?", (session_id,))}

def graph_for_student(student_id="demo-student"):
    with closing(connect()) as db:
        probs = mastery_map(db, student_id)
        attempts = {r["kp_id"]:r["n"] for r in db.execute("""
          SELECT json_each.value AS kp_id, COUNT(*) AS n
          FROM attempts, json_each((SELECT json_extract(value,'$.knowledge_point_ids') FROM json_each('[]') LIMIT 1)) GROUP BY kp_id
        """).fetchall()} if False else {}
        rows = db.execute("SELECT kp_id, attempts FROM mastery WHERE student_id=?", (student_id,)).fetchall()
        attempts = {r["kp_id"]:int(r["attempts"]) for r in rows}
    nodes=[]
    for kp in KNOWLEDGE:
        p=probs.get(kp["id"], DEFAULT_PARAMETERS.initial)
        n=attempts.get(kp["id"],0)
        nodes.append({**kp,"probability":p,"attempts":n,"status":mastery_status(p,n)})
    return {"nodes":nodes,"edges":RELATIONS}

def questions_for_scope(scope):
    if scope == "chapter21":
        return CHAPTER21_QUESTIONS
    if scope in {"grade7", "grade8", "grade9"}:
        grade = int(scope[-1])
        return [q for q in QUESTIONS if q.get("screening") and q.get("grade") == grade]
    return [q for q in QUESTIONS if q.get("screening")]


def start_session(student_id="demo-student", max_questions=18, scope="junior_all"):
    scope = scope if scope in {"junior_all", "grade7", "grade8", "grade9", "chapter21"} else "junior_all"
    pool = questions_for_scope(scope)
    max_questions=max(5,min(int(max_questions),len(pool),24)); sid=uuid.uuid4().hex
    with closing(connect()) as db:
        db.execute("INSERT INTO sessions(id,student_id,status,max_questions,scope) VALUES(?,?,?,?,?)",(sid,student_id,"active",max_questions,scope))
        mastery=mastery_map(db,student_id)
        next_q=select_next_question(pool,mastery,set(),KP_BY_ID)
    return {"session_id":sid,"student_id":student_id,"scope":scope,"max_questions":max_questions,"question":public_question(next_q)}

def submit_answer(session_id, question_id, answer):
    with closing(connect()) as db:
        session=db.execute("SELECT * FROM sessions WHERE id=?",(session_id,)).fetchone()
        if not session: raise ValueError("session not found")
        if session["status"]!="active": raise ValueError("session is already completed")
        q=QUESTION_BY_ID.get(question_id)
        if not q: raise ValueError("question not found")
        correct=str(answer).strip().upper()==str(q["answer"]).strip().upper()
        before=mastery_map(db,session["student_id"]); audits=[]
        for kp_id in q["knowledge_point_ids"]:
            row=db.execute("SELECT probability,attempts FROM mastery WHERE student_id=? AND kp_id=?",(session["student_id"],kp_id)).fetchone()
            prior=float(row["probability"]) if row else DEFAULT_PARAMETERS.initial
            count=int(row["attempts"]) if row else 0
            after,audit=update_mastery(prior,correct); audit["kp_id"]=kp_id; audits.append(audit)
            db.execute("""INSERT INTO mastery(student_id,kp_id,probability,attempts) VALUES(?,?,?,?)
              ON CONFLICT(student_id,kp_id) DO UPDATE SET probability=excluded.probability,attempts=excluded.attempts,updated_at=CURRENT_TIMESTAMP""",
              (session["student_id"],kp_id,after,count+1))
        db.execute("INSERT INTO attempts(session_id,question_id,answer,correct,audit_json) VALUES(?,?,?,?,?)",(session_id,question_id,str(answer),int(correct),json.dumps(audits,ensure_ascii=False)))
        done_count=db.execute("SELECT COUNT(*) FROM attempts WHERE session_id=?",(session_id,)).fetchone()[0]
        attempted=attempted_ids(db,session_id); mastery=mastery_map(db,session["student_id"])
        pool=questions_for_scope(session["scope"])
        completed=done_count>=session["max_questions"]
        next_q=None if completed else select_next_question(pool,mastery,attempted,KP_BY_ID)
        if not next_q: completed=True
        if completed: db.execute("UPDATE sessions SET status='completed',completed_at=CURRENT_TIMESTAMP WHERE id=?",(session_id,))
    return {"correct":correct,"expected_answer":q["answer"],"explanation":q["explanation"],"updates":audits,
      "progress":{"answered":done_count,"total":session["max_questions"]},"completed":completed,"question":public_question(next_q)}

def session_report(session_id):
    with closing(connect()) as db:
        session=db.execute("SELECT * FROM sessions WHERE id=?",(session_id,)).fetchone()
        if not session: raise ValueError("session not found")
        stats=db.execute("SELECT COUNT(*) n,COALESCE(SUM(correct),0) c FROM attempts WHERE session_id=?",(session_id,)).fetchone()
        question_ids=[row[0] for row in db.execute("SELECT question_id FROM attempts WHERE session_id=?",(session_id,)).fetchall()]
    graph=graph_for_student(session["student_id"])
    current_kp_ids={kp_id for question_id in question_ids for kp_id in QUESTION_BY_ID[question_id]["knowledge_point_ids"]}
    assessed=[n for n in graph["nodes"] if n["id"] in current_kp_ids]
    assessed.sort(key=lambda n:n["probability"])
    return {"session":dict(session),"answered":stats["n"],"correct":stats["c"],"accuracy":(stats["c"]/stats["n"] if stats["n"] else 0),
      "weak_points":[{"id":n["id"],"name":n["name"],"probability":n["probability"],"status":n["status"]} for n in assessed[:5]],"graph":graph}
