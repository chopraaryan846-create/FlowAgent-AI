# FlowAgent

FlowAgent turns a request into one task change. For example, a team member can add a supplier follow-up, mark it complete and request its removal. A reviewer must approve the removal. PostgreSQL keeps the request history even after the task is deleted.

## Run locally

Install Docker with Docker Compose. Open a terminal inside this folder and run

```sh
cp .env.example .env
```

Set `REVIEWER_KEY` in `.env` to a private random string. Leave `OPENAI_API_KEY` blank for demo mode. Start the app with

```sh
docker compose up --build -d
```

Open [the interactive API](http://localhost:8000/docs). Expand an endpoint, click **Try it out**, enter the values and click **Execute**.

## Try the approval workflow

1. Use `POST /runs` with the following request body.

   ```json
   {"message": "Create follow up with supplier"}
   ```

2. Check `GET /tasks` for the new task ID. The following examples assume it is 1.
3. Submit `{"message":"Complete 1"}` to the same POST endpoint. Check that the task now has `completed` set to true.
4. Submit `{"message":"Delete 1"}`. The response shows a pending run. Copy its **id** for review. This is usually 3 on an empty database. The **task_id** still refers to task 1.
5. Inspect the request, operation and title in `GET /runs`. Use `POST /runs/{run_id}/{decision}` with the pending run ID, decision `approve` or `reject`, and your reviewer key in the `x-reviewer-key` header.
6. Check both lists again. Approval removes the task. Rejection leaves it in place. Each run accepts only one decision.

Demo mode understands `Create <title>`, `Complete <id>` and `Delete <id>`. For natural language, add an OpenAI API key to your local .env and run `docker compose up -d` again. Try “Please add a task to review the vendor quotation.” Requests in this mode go to OpenAI and may incur API charges. Change OPENAI_MODEL if needed.

## How it works

| File | Responsibility |
| --- | --- |
| main.py | FastAPI endpoints, input checks and reviewer key |
| workflow.py | LangGraph passes the request through interpret and run_tool |
| planner.py | OpenAI function calling or demo parsing, followed by Pydantic validation |
| database.py | PostgreSQL tables, task changes, run history and review transactions |
| test_flow.py | Integration tests using temporary database schemas |

The model can propose one operation. Python controls the permitted changes. For deletion the graph finishes after storing a pending run. A separate review request locks that row and records the decision in the same transaction as the deletion. Pending runs survive restarts.

Run statuses are `done`, `pending`, `rejected` and `missing` (task unavailable). Invalid input and model errors return HTTP errors before a run is stored.

## Tests and shutdown

```sh
docker compose exec api python -m unittest -v
docker compose down
```

Tests simulate OpenAI calls and use real PostgreSQL. The named Docker volume keeps your tasks between restarts. If startup fails, check `docker compose logs` and confirm port 8000 is available.

This is a local portfolio demo. Anyone with API access can read, create and complete tasks. Only review requires a shared key. Use sample data. Before hosting publicly, add user accounts, role checks, private database credentials and HTTPS.

## Upload to GitHub

Create an empty repository named FlowAgent on GitHub. From inside this extracted folder, replace YOUR_USERNAME below and run

```sh
git init -b main
git add .
git status
git commit -m "Add task workflows and deletion review"
git remote add origin https://github.com/YOUR_USERNAME/FlowAgent.git
git push -u origin main
```

Check that .env is absent from the staged files before committing. Include .env.example and the hidden .github folder. GitHub Actions runs the tests on pushes and pull requests.
