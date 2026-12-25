"""Four support-ticket decisions with computed gold answers."""
import random
from dataclasses import dataclass
from typing import Callable

PRODUCTS = ["router", "laptop", "printer", "camera"]
PROBLEMS = ["will not turn on", "arrived damaged", "keeps disconnecting", "shows an error message"]
PLANS = ["free", "pro", "enterprise"]


def obj(**properties):
    return {"type": "object", "properties": properties, "required": list(properties),
            "additionalProperties": False}


def integer(low, high):
    return {"type": "integer", "minimum": low, "maximum": high}


def choice(values):
    return {"type": "string", "enum": values}


BOOL = {"type": "boolean"}


@dataclass(frozen=True)
class Task:
    name: str
    arithmetic: bool
    policy: str
    facts_schema: dict
    answer_schema: dict
    draw: Callable  # random.Random -> (ticket, facts, answer)

    def generate(self, n, seed):
        r = random.Random(f"{self.name}-{seed}")
        items = []
        for i in range(n):
            ticket, facts, answer = self.draw(r)
            items.append({"id": i, "ticket": ticket, "facts": facts, "answer": answer})
        return items


def refund_answer(units, unit_price, days_since_delivery, **_):
    eligible = days_since_delivery <= 30
    return {"refund_total": units * unit_price if eligible else 0, "eligible": eligible}


def draw_refund(r):
    facts = {"product": r.choice(PRODUCTS), "units": r.randint(1, 6),
             "unit_price": r.randrange(20, 400, 5), "days_since_delivery": r.randint(1, 60)}
    ticket = (f"Hi, I bought {facts['units']} of your {facts['product']} units at ${facts['unit_price']} each. "
              f"They were delivered {facts['days_since_delivery']} days ago and one {r.choice(PROBLEMS)}. "
              "I want my money back for the whole order.")
    return ticket, facts, refund_answer(**facts)


def credit_answer(promised_days, actual_days, per_day, cap):
    late = max(0, actual_days - promised_days)
    return {"credit": min(cap, late * per_day), "eligible": late > 0}


def draw_credit(r):
    promised = r.randint(2, 7)
    facts = {"promised_days": promised, "actual_days": promised + r.randint(-1, 9),
             "per_day": r.choice([5, 10, 15, 20]), "cap": r.choice([30, 50, 80])}
    ticket = (f"My order was promised in {promised} days but took {facts['actual_days']} days. "
              f"My plan pays ${facts['per_day']} for each late day, up to ${facts['cap']}. What do I get?")
    return ticket, facts, credit_answer(**facts)


def warranty_answer(months_owned, warranty_months, accidental, price):
    covered = months_owned <= warranty_months and not accidental
    route = ("repair" if price >= 200 else "replace") if covered else "paid_service"
    return {"route": route, "covered": covered}


def draw_warranty(r):
    facts = {"months_owned": r.randint(1, 30), "warranty_months": r.choice([12, 24]),
             "accidental": r.random() < 0.3, "price": r.randrange(40, 400, 10)}
    cause = "I dropped it and it broke" if facts["accidental"] else "it stopped working during normal use"
    ticket = (f"I paid ${facts['price']} for a {r.choice(PRODUCTS)} {facts['months_owned']} months ago. "
              f"It has a {facts['warranty_months']} month warranty, and {cause}.")
    return ticket, facts, warranty_answer(**facts)


def priority_answer(plan, users_affected, data_loss):
    if data_loss or (plan == "enterprise" and users_affected >= 10):
        priority = "urgent"
    elif users_affected >= 10 or plan == "enterprise":
        priority = "high"
    else:
        priority = "normal"
    return {"priority": priority, "escalate": priority == "urgent" and plan != "free"}


def draw_priority(r):
    facts = {"plan": r.choice(PLANS), "users_affected": r.choice([1, 3, 5, 10, 25, 50]),
             "data_loss": r.random() < 0.25}
    loss = "Some data was lost." if facts["data_loss"] else "No data was lost."
    ticket = (f"We are on the {facts['plan']} plan. The service is failing for "
              f"{facts['users_affected']} of our users. {loss}")
    return ticket, facts, priority_answer(**facts)


TASKS = {t.name: t for t in (
    Task("refund", True,
         "An order is eligible for a refund only if it was delivered 30 days ago or less. "
         "If eligible, refund_total is units times unit_price, otherwise 0.",
         obj(product=choice(PRODUCTS), units=integer(1, 20), unit_price=integer(1, 2000),
             days_since_delivery=integer(0, 365)),
         obj(refund_total=integer(0, 100000), eligible=BOOL), draw_refund),
    Task("credit", True,
         "A late order is one where actual_days is more than promised_days. The customer is eligible "
         "for a credit only if the order is late. credit is the number of late days times per_day, "
         "but never more than cap, and 0 if the order is not late.",
         obj(promised_days=integer(0, 60), actual_days=integer(0, 60), per_day=integer(0, 100),
             cap=integer(0, 1000)),
         obj(credit=integer(0, 100000), eligible=BOOL), draw_credit),
    Task("warranty", False,
         "A claim is covered only if months_owned is not more than warranty_months and the damage was "
         "not accidental. If covered, route is repair when price is 200 or more and replace when price "
         "is under 200. If not covered, route is paid_service.",
         obj(months_owned=integer(0, 120), warranty_months=integer(0, 120), accidental=BOOL,
             price=integer(1, 10000)),
         obj(route=choice(["repair", "replace", "paid_service"]), covered=BOOL), draw_warranty),
    Task("priority", False,
         "priority is urgent if data was lost, or if the plan is enterprise and 10 or more users are "
         "affected. Otherwise it is high if 10 or more users are affected or the plan is enterprise. "
         "Otherwise it is normal. escalate is true only if priority is urgent and the plan is not free.",
         obj(plan=choice(PLANS), users_affected=integer(0, 100000), data_loss=BOOL),
         obj(priority=choice(["normal", "high", "urgent"]), escalate=BOOL), draw_priority),
)}
