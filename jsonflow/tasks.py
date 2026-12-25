"""Support-ticket triage items with computed answers, and the schema of each pipeline step."""
import random

PRODUCTS = ["router", "laptop", "printer", "camera"]
PROBLEMS = ["will not turn on", "arrived damaged", "keeps disconnecting", "shows an error message"]

EXTRACT = {
    "type": "object",
    "properties": {
        "product": {"type": "string", "enum": PRODUCTS},
        "units": {"type": "integer", "minimum": 1, "maximum": 20},
        "unit_price": {"type": "integer", "minimum": 1, "maximum": 2000},
        "days_since_delivery": {"type": "integer", "minimum": 0, "maximum": 365},
    },
    "required": ["product", "units", "unit_price", "days_since_delivery"],
    "additionalProperties": False,
}
DECIDE = {
    "type": "object",
    "properties": {
        "refund_total": {"type": "integer", "minimum": 0, "maximum": 100000},
        "eligible": {"type": "boolean"},
    },
    "required": ["refund_total", "eligible"],
    "additionalProperties": False,
}


def generate(n=120, seed=11):
    r = random.Random(seed)
    items = []
    for i in range(n):
        product, units = r.choice(PRODUCTS), r.randint(1, 6)
        price, days = r.randrange(20, 400, 5), r.randint(1, 60)
        text = (f"Hi, I bought {units} of your {product} units at ${price} each. They were delivered "
                f"{days} days ago and one {r.choice(PROBLEMS)}. I want my money back for the whole order.")
        items.append({
            "id": i,
            "ticket": text,
            "facts": {"product": product, "units": units, "unit_price": price, "days_since_delivery": days},
            "decision": {"refund_total": units * price if days <= 30 else 0, "eligible": days <= 30},
        })
    return items
