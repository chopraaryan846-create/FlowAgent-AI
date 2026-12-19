import os
import re
from typing import Literal

from openai import OpenAI
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    operation: Literal["create", "complete", "delete"]
    title: str | None = Field(min_length=1, max_length=200)
    task_id: int | None = Field(gt=0, le=2147483647, strict=True)

    @model_validator(mode="after")
    def check_fields(self):
        if self.operation == "create":
            if not self.title or self.task_id is not None:
                raise ValueError("Creating a task requires only a title.")
        elif self.task_id is None or self.title is not None:
            raise ValueError("Provide only the task number.")
        return self


def demo_action(message):
    match = re.fullmatch(r"create (.+)", message, re.I)
    if match:
        return Action(operation="create", title=match[1], task_id=None)

    match = re.fullmatch(r"(complete|delete) (?:task )?#?(\d+)", message, re.I)
    if match:
        return Action(operation=match[1].lower(), task_id=int(match[2]), title=None)
    raise ValueError("Try 'Create weekly report', 'Complete 1' or 'Delete 1'.")


def plan(message):
    if not os.getenv("OPENAI_API_KEY"):
        return demo_action(message)

    response = OpenAI(timeout=20, max_retries=1).chat.completions.create(
        model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        messages=[
            {"role": "system", "content": (
                "Handle one explicit task request. For create, use a short title "
                "and null task_id. For complete or delete, use the numeric ID "
                "in the request and null title. Never guess IDs. For unrelated, "
                "ambiguous or multiple requests, do not call a tool."
            )},
            {"role": "user", "content": message},
        ],
        tools=[{"type": "function", "function": {
            "name": "manage_task",
            "description": "Propose one change to the task list.",
            "parameters": Action.model_json_schema(),
            "strict": True,
        }}],
        parallel_tool_calls=False,
    )
    calls = response.choices[0].message.tool_calls
    if not calls or len(calls) != 1 or calls[0].function.name != "manage_task":
        raise ValueError("Please specify one task and a number for existing tasks.")
    return Action.model_validate_json(calls[0].function.arguments)
