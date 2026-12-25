"""Two-step triage: extract facts, then decide. `generate(prompt, schema)` returns text."""
import json

from .validate import errors, extract_json

EXTRACT_PROMPT = """Read the ticket and reply with JSON only, with the keys product, units, unit_price, days_since_delivery.

Ticket: {ticket}"""
DECIDE_PROMPT = """Policy: an order is eligible for a refund only if it was delivered 30 days ago or less.
If eligible, refund_total is units times unit_price, otherwise 0.
Facts: {facts}
Reply with JSON only, with the keys refund_total and eligible."""


def step(generate, prompt, schema):
    value = extract_json(generate(prompt, schema))
    valid = value is not None and not errors(value, schema)
    return value, valid


def run(generate, item, extract_schema, decide_schema):
    facts, facts_valid = step(generate, EXTRACT_PROMPT.format(ticket=item["ticket"]), extract_schema)
    result = {"id": item["id"], "extract_valid": facts_valid,
              "extract_correct": facts_valid and facts == item["facts"],
              "decide_valid": False, "decide_correct": False}
    if facts_valid:
        decision, valid = step(generate, DECIDE_PROMPT.format(facts=json.dumps(facts)), decide_schema)
        result["decide_valid"] = valid
        result["decide_correct"] = valid and decision == item["decision"]
    return result
