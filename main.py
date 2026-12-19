import os
import secrets
from contextlib import asynccontextmanager
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Path
from openai import OpenAIError
from pydantic import BaseModel, ConfigDict, Field

import database
from workflow import workflow

load_dotenv()


@asynccontextmanager
async def lifespan(app):
    database.setup()
    yield


app = FastAPI(title="FlowAgent", lifespan=lifespan)


class Request(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=500)


@app.post("/runs")
def submit(body: Request):
    try:
        return workflow.invoke({"message": body.message})["result"]
    except ValueError as error:
        raise HTTPException(422, "Use one clear request, e.g. Create report or Delete 1.") from error
    except OpenAIError as error:
        raise HTTPException(502, "Check the OpenAI key, model and API availability.") from error


@app.get("/tasks")
def tasks():
    with database.connect() as db:
        return db.execute("SELECT * FROM tasks ORDER BY id").fetchall()


@app.get("/runs")
def history():
    with database.connect() as db:
        return db.execute("SELECT * FROM runs ORDER BY id DESC").fetchall()


@app.post("/runs/{run_id}/{decision}")
def review(
    decision: Literal["approve", "reject"],
    run_id: int = Path(gt=0, le=2147483647),
    x_reviewer_key: str = Header(default=""),
):
    key = os.getenv("REVIEWER_KEY")
    if not key or not secrets.compare_digest(key.encode(), x_reviewer_key.encode()):
        raise HTTPException(403, "Reviewer key required.")
    result = database.decide(run_id, decision == "approve")
    if not result:
        raise HTTPException(409, "No pending deletion for this run.")
    return result
