"""The arms of the decision step. To add one, write a builder and register it in ARMS.

A builder takes (task, head, reasoning) and returns (prompt, schema or None). `head` states the
policy and the facts; `reasoning` is the reply of the arm named in `needs`, if any.
"""
import json
from dataclasses import dataclass
from typing import Callable, Optional


def keys(schema):
    return ", ".join(schema["properties"])


def reorder(schema, names, extra=None):
    properties = {**(extra or {}), **schema["properties"]}
    return {**schema, "properties": {k: properties[k] for k in names}, "required": list(names)}


def answer_prompt(task, head):
    return head + f"Reply with JSON only, with the keys {keys(task.answer_schema)}."


def field_prompt(task, head):
    return head + (f"Reply with JSON only, with the keys reasoning, {keys(task.answer_schema)}. "
                   "Work it out step by step in reasoning before giving the other keys.")


def free(task, head, reasoning):
    return answer_prompt(task, head), None


def schema(task, head, reasoning):
    return answer_prompt(task, head), task.answer_schema


def schema_flipped(task, head, reasoning):
    names = list(task.answer_schema["properties"])
    return answer_prompt(task, head), reorder(task.answer_schema, names[::-1])


def free_field(task, head, reasoning):
    return field_prompt(task, head), None


def schema_field(task, head, reasoning):
    names = ["reasoning", *task.answer_schema["properties"]]
    return field_prompt(task, head), reorder(task.answer_schema, names, {"reasoning": {"type": "string"}})


def free_cot(task, head, reasoning):
    return head + ("Think step by step, then end your reply with a JSON object with the keys "
                   f"{keys(task.answer_schema)}."), None


def reason_then_format(task, head, reasoning):
    return head + (f"Working: {reasoning}\nReply with JSON only, with the keys {keys(task.answer_schema)}, "
                   "giving the conclusion of the working."), task.answer_schema


@dataclass(frozen=True)
class Arm:
    build: Callable
    needs: Optional[str] = None


ARMS = {"free": Arm(free), "schema": Arm(schema), "schema_flipped": Arm(schema_flipped),
        "free_field": Arm(free_field), "schema_field": Arm(schema_field), "free_cot": Arm(free_cot),
        "reason_then_format": Arm(reason_then_format, needs="free_cot")}


def extract_request(task, ticket, constrained):
    prompt = (f"Read the ticket and reply with JSON only, with the keys {keys(task.facts_schema)}."
              f"\n\nTicket: {ticket}")
    return prompt, task.facts_schema if constrained else None


def request(arm, task, facts, reasoning=None):
    """(prompt, schema or None) for one decision call."""
    head = f"Policy: {task.policy}\nFacts: {json.dumps(facts)}\n"
    return ARMS[arm].build(task, head, reasoning)
