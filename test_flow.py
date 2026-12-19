import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from psycopg.conninfo import make_conninfo

import database
from main import app


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        # Keep the demo tasks untouched, even if a test fails.
        schema = "test_" + uuid4().hex
        with database.connect() as db:
            db.execute(f"CREATE SCHEMA {schema}")
        self.addCleanup(self.drop_schema, schema)

        url = make_conninfo(os.environ["DATABASE_URL"], options=f"-c search_path={schema}")
        self.enterContext(patch.dict(os.environ, DATABASE_URL=url,
                                    OPENAI_API_KEY="", REVIEWER_KEY="test"))
        self.client = self.enterContext(TestClient(app))
        self.headers = {"X-Reviewer-Key": "test"}

    def drop_schema(self, schema):
        with database.connect() as db:
            db.execute(f"DROP SCHEMA {schema} CASCADE")

    def submit(self, message):
        return self.client.post("/runs", json={"message": message})

    def test_complete(self):
        self.submit("Create invoice")
        self.submit("Complete task 1")
        self.assertTrue(self.client.get("/tasks").json()[0]["completed"])
        self.assertEqual(len(self.client.get("/runs").json()), 2)

    def test_approval(self):
        self.submit("Create invoice")
        run = self.submit("Delete 1").json()
        self.assertEqual(run["status"], "pending")
        url = f"/runs/{run['id']}/approve"
        self.assertEqual(self.client.post(url).status_code, 403)
        self.assertEqual(len(self.client.get("/tasks").json()), 1)
        self.assertEqual(self.client.post(url, headers=self.headers).json()["status"], "done")
        self.assertEqual(self.client.get("/tasks").json(), [])
        self.assertEqual(self.client.post(url, headers=self.headers).status_code, 409)

    def test_rejection(self):
        self.submit("Create invoice")
        self.submit("Delete 1")
        response = self.client.post("/runs/2/reject", headers=self.headers)
        self.assertEqual(response.json()["status"], "rejected")
        self.assertEqual(len(self.client.get("/tasks").json()), 1)

    def test_invalid_request(self):
        self.assertEqual(self.submit("  ").status_code, 422)
        self.assertEqual(self.submit("Delete everything").status_code, 422)
        self.assertEqual(self.submit("Complete 99").json()["status"], "missing")

    @patch("planner.OpenAI")
    def test_model_proposal(self, client):
        os.environ["OPENAI_API_KEY"] = "mock"
        function = SimpleNamespace(name="manage_task", arguments=(
            '{"operation":"create","title":"Check inventory","task_id":null}'
        ))
        message = SimpleNamespace(tool_calls=[SimpleNamespace(function=function)])
        client.return_value.chat.completions.create.return_value.choices = [
            SimpleNamespace(message=message)
        ]
        self.assertEqual(self.submit("Remind me to check inventory").json()["title"],
                         "Check inventory")
        function.arguments = '{"operation":"delete","title":null,"task_id":1}'
        self.assertEqual(self.submit("Remove task one").json()["status"], "pending")
        self.assertEqual(len(self.client.get("/tasks").json()), 1)
