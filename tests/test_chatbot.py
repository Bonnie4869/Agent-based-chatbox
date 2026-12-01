"""Synthetic fixtures only; no real university facts are asserted."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from api.agent_service import AgentService, FALLBACK
from api.knowledge_base import KnowledgeBase

def record(identifier, category, question, answer):
    return {"id": identifier, "category": category, "subcategory": "test_topic",
            "question": question, "alternative_questions": [], "answer": answer,
            "source_title": "Synthetic test source", "source_url": "https://example.edu/test"}

class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "faq.json"
        self.kb = KnowledgeBase(self.path)
        self.entries = [
            record("tuition", "tuition_scholarships", "How much does tuition cost?", "Synthetic tuition answer."),
            record("housing", "accommodation", "How much does accommodation cost?", "Synthetic accommodation answer."),
            record("apply", "admissions", "How can I apply?", "Synthetic application answer."),
        ]
        self.save(self.entries)
        self.service = AgentService(self.kb)
        self.env = patch.dict(os.environ, {"BNBU_GENERATE_ANSWERS": "false"})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def save(self, data):
        self.path.write_text(json.dumps(data), encoding="utf-8")

    def test_exact_match_and_source(self):
        result = self.service.process_user_input("How much does tuition cost?")
        self.assertTrue(result["matched"])
        self.assertEqual(result["sources"][0]["id"], "tuition")
        self.assertEqual(result["answer_mode"], "faq")

    def test_alias(self):
        result = self.service.process_user_input("How much does a dormitory cost?")
        self.assertEqual(result["sources"][0]["id"], "housing")

    def test_cross_category(self):
        result = self.service.process_user_input("What are tuition and accommodation costs?")
        self.assertEqual({x["id"] for x in result["sources"]}, {"tuition", "housing"})

    def test_unrelated_and_empty(self):
        for question in ("What is the weather in London?", "Tell me about BNBU", ""):
            self.assertEqual(self.service.process_user_input(question)["response"], FALLBACK)
        self.save([])
        self.assertFalse(self.service.process_user_input("How can I apply?")["matched"])

    def test_reload_and_alternative_question(self):
        self.entries[0]["alternative_questions"] = ["What is the study price?"]
        self.save(self.entries)
        result = self.service.process_user_input("What is the study price?")
        self.assertEqual(result["sources"][0]["id"], "tuition")

    def test_partial_answer_is_marked(self):
        result = self.service.process_user_input("How much does tuition cost and insurance?")
        self.assertTrue(result["matched"])
        self.assertIn("may not cover every part", result["response"])

    def test_bad_records(self):
        cases = [{"not": "an array"}, [dict(self.entries[0], category="stocks")],
                 [self.entries[0], self.entries[0]], [dict(self.entries[0], source_url="javascript:alert(1)")],
                 [dict(self.entries[0], source_url="https://example.invalid/template")],
                 [dict(self.entries[0], answer="")], [dict(self.entries[0], alternative_questions="bad")]]
        for case in cases:
            with self.subTest(case=case):
                self.save(case)
                with self.assertRaises(ValueError):
                    self.kb.load()

    def test_hierarchy(self):
        overview = self.kb.overview(self.kb.load())
        self.assertEqual(overview["entry_count"], 3)
        self.assertEqual(len(overview["categories"]), 5)
        self.assertEqual(overview["categories"][0]["subcategories"][0]["count"], 1)

    def test_model_failure_returns_faq(self):
        with patch.dict(os.environ, {"BNBU_GENERATE_ANSWERS": "true"}):
            with patch.object(self.service, "_generate", side_effect=TimeoutError):
                result = self.service.process_user_input("How can I apply?")
        self.assertEqual(result["answer_mode"], "faq")
        self.assertEqual(result["response"], "Synthetic application answer.")

    def test_no_model_call_without_match(self):
        with patch.dict(os.environ, {"BNBU_GENERATE_ANSWERS": "true"}):
            with patch.object(self.service, "_generate") as generate:
                self.service.process_user_input("Who won the world cup?")
                generate.assert_not_called()

    def test_api(self):
        from fastapi.testclient import TestClient
        from api.main import app
        with patch("api.main.service", self.service):
            with TestClient(app) as client:
                self.assertEqual(client.get("/api/health").json()["entry_count"], 3)
                self.assertEqual(client.get("/api/knowledge-base").json()["entry_count"], 3)
                response = client.post("/api/chat", json={"message": "How can I apply?"})
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.json()["matched"])
                for message in ("", "   ", "x" * 2001):
                    self.assertEqual(client.post("/api/chat", json={"message": message}).status_code, 422)
                self.assertEqual(client.post("/api/chat", json={}).status_code, 422)
                self.save([])
                self.assertFalse(client.get("/api/health").json()["knowledge_base_ready"])
                self.assertEqual(client.post("/api/chat", json={"message": "How can I apply?"}).json()["sources"], [])
                self.path.write_text("{broken", encoding="utf-8")
                self.assertEqual(client.get("/api/health").status_code, 503)
                self.assertEqual(client.post("/api/chat", json={"message": "How can I apply?"}).status_code, 503)

if __name__ == "__main__":
    unittest.main()

