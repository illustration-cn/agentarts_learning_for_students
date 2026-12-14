import json, tempfile, unittest
from pathlib import Path
from app.algorithms.bkt import mastery_status, update_mastery
from app.algorithms.adaptive import select_next_question
import app.store as store

class BKTTests(unittest.TestCase):
    def test_correct_increases_mastery(self):
        after,audit=update_mastery(0.25,True)
        self.assertGreater(after,0.25); self.assertTrue(audit["correct"])
    def test_incorrect_reduces_mastery(self):
        after,_=update_mastery(0.70,False)
        self.assertLess(after,0.70)
    def test_unassessed_is_not_weak(self):
        self.assertEqual(mastery_status(0.25,0),"unassessed")
        self.assertEqual(mastery_status(0.25,1),"weak")

class DataTests(unittest.TestCase):
    def test_question_references_are_valid(self):
        ids=set(store.KP_BY_ID)
        for q in store.QUESTIONS:
            self.assertTrue(set(q["knowledge_point_ids"]) <= ids)
            self.assertIn(q["answer"],[x[0] for x in q["options"]])
        for relation in store.RELATIONS:
            self.assertIn(relation["source"],ids)
            self.assertIn(relation["target"],ids)
    def test_adaptive_returns_unattempted(self):
        q=select_next_question(store.QUESTIONS,{},{"q001"},store.KP_BY_ID)
        self.assertIsNotNone(q); self.assertNotEqual(q["id"],"q001")
    def test_whole_junior_scope_covers_all_grades(self):
        pool=store.questions_for_scope("junior_all")
        self.assertEqual({q["grade"] for q in pool},{7,8,9})
        self.assertGreaterEqual(len(pool),20)

class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); store.DB_PATH=Path(self.tmp.name)/"test.db"; store.init_db()
    def tearDown(self): self.tmp.cleanup()
    def test_session_answer_and_report(self):
        started=store.start_session("student-test",5); q=started["question"]
        result=store.submit_answer(started["session_id"],q["id"],"A")
        self.assertEqual(result["progress"]["answered"],1)
        report=store.session_report(started["session_id"])
        self.assertEqual(report["answered"],1); self.assertTrue(any(n["attempts"] for n in report["graph"]["nodes"]))

if __name__=="__main__": unittest.main()
