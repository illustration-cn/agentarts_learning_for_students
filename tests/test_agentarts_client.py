import json
import unittest

from app.agentarts.client import AgentArtsError, parse_agentarts_response


class AgentArtsResponseTests(unittest.TestCase):
    def test_extracts_final_workflow_output(self):
        events = [
            {"event": "workflow_started", "data": {}},
            {
                "event": "message",
                "data": {
                    "node_type": "LLM",
                    "text": "",
                    "reasoning_content": "不应暴露",
                },
            },
            {
                "event": "workflow_finished",
                "data": {
                    "status": {"code": 1, "desc": "succeeded"},
                    "outputs": {"responseContent": "一元二次方程的回答"},
                    "execution_id": "execution-1",
                },
            },
        ]
        raw = "\n\n".join(
            "data: " + json.dumps(event, ensure_ascii=False) for event in events
        )

        result = parse_agentarts_response(raw)

        self.assertEqual(result["message"], "一元二次方程的回答")
        self.assertEqual(result["execution_id"], "execution-1")

    def test_falls_back_to_end_summary(self):
        event = {
            "event": "message",
            "data": {"node_type": "End", "text": "", "summary": "最终回答"},
        }
        result = parse_agentarts_response(
            "data: " + json.dumps(event, ensure_ascii=False)
        )
        self.assertEqual(result["message"], "最终回答")

    def test_reports_frozen_model_instead_of_generic_failed(self):
        events = [
            {"event": "error", "data": {
                "node_name": "意图识别", "error_code": "AgentArts.101096",
                "error_reason": "ModelArts.81006: The resource is frozen"}},
            {"event": "workflow_finished", "data": {
                "status": {"code": 2, "desc": "failed"},
                "error_code": 101096,
            }},
        ]
        raw = "\n\n".join("data: " + json.dumps(e, ensure_ascii=False) for e in events)
        with self.assertRaisesRegex(AgentArtsError, "ModelArts.81006"):
            parse_agentarts_response(raw)

    def test_rejects_response_without_answer(self):
        with self.assertRaises(AgentArtsError):
            parse_agentarts_response('data: {"event":"end","data":{}}')


if __name__ == "__main__":
    unittest.main()
