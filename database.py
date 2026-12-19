import os

import psycopg
from psycopg.rows import dict_row


def connect():
    return psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row)


def setup():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id SERIAL PRIMARY KEY,
                title TEXT NOT NULL,
                completed BOOLEAN NOT NULL DEFAULT FALSE
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS runs (
                id SERIAL PRIMARY KEY,
                request TEXT NOT NULL,
                operation TEXT NOT NULL,
                task_id INTEGER,
                title TEXT,
                status TEXT NOT NULL,
                created_at TIMESTAMPTZ DEFAULT now(),
                decided_at TIMESTAMPTZ
            )
        """)


def save_run(db, request, operation, task_id, title, status):
    return db.execute("""
        INSERT INTO runs (request, operation, task_id, title, status)
        VALUES (%s, %s, %s, %s, %s) RETURNING *
    """, (request, operation, task_id, title, status)).fetchone()


def execute(request, action):
    with connect() as db:
        if action.operation == "create":
            task = db.execute(
                "INSERT INTO tasks (title) VALUES (%s) RETURNING *", (action.title,)
            ).fetchone()
        elif action.operation == "complete":
            task = db.execute(
                "UPDATE tasks SET completed = TRUE WHERE id = %s RETURNING *",
                (action.task_id,),
            ).fetchone()
        else:
            # A delete request only records a proposal.
            task = db.execute(
                "SELECT * FROM tasks WHERE id = %s", (action.task_id,)
            ).fetchone()

        if not task:
            return save_run(db, request, action.operation, action.task_id, None, "missing")

        status = "pending" if action.operation == "delete" else "done"
        return save_run(db, request, action.operation, task["id"], task["title"], status)


def decide(run_id, approve):
    with connect() as db:
        # Lock the proposal so two reviewers cannot process it twice.
        run = db.execute("""
            SELECT * FROM runs WHERE id = %s AND status = 'pending'
            AND operation = 'delete' FOR UPDATE
        """, (run_id,)).fetchone()
        if not run:
            return None

        status = "rejected"
        if approve:
            deleted = db.execute(
                "DELETE FROM tasks WHERE id = %s AND title = %s RETURNING id",
                (run["task_id"], run["title"]),
            ).fetchone()
            status = "done" if deleted else "missing"

        return db.execute("""
            UPDATE runs SET status = %s, decided_at = now() WHERE id = %s RETURNING *
        """, (status, run_id)).fetchone()
