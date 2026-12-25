"""Reply parsing and scoring, with a validator for the JSON Schema subset the tasks use."""
import json


def last_json(text):
    """The last top-level JSON object in the text, or None. Replies that reason first end with it."""
    decoder, found, start = json.JSONDecoder(), None, text.find("{")
    while start != -1:
        try:
            found, end = decoder.raw_decode(text, start)
        except ValueError:
            end = start + 1
        start = text.find("{", end)
    return found


def errors(value, schema):
    kind = schema["type"]
    if kind == "object":
        if not isinstance(value, dict):
            return ["not an object"]
        out = [f"missing {k}" for k in schema.get("required", []) if k not in value]
        if schema.get("additionalProperties") is False:
            out += [f"unexpected {k}" for k in value if k not in schema["properties"]]
        for key, sub in schema["properties"].items():
            if key in value:
                out += [f"{key}: {e}" for e in errors(value[key], sub)]
        return out
    types = {"string": str, "integer": int, "boolean": bool}
    if not isinstance(value, types[kind]) or (kind == "integer" and isinstance(value, bool)):
        return [f"not a {kind}"]
    if "enum" in schema and value not in schema["enum"]:
        return ["not an allowed value"]
    if "minimum" in schema and value < schema["minimum"]:
        return ["below minimum"]
    if "maximum" in schema and value > schema["maximum"]:
        return ["above maximum"]
    return []


def lenient_correct(text, gold):
    """Every gold key holds the gold value with the gold type; other keys are ignored."""
    value = last_json(text)
    return isinstance(value, dict) and all(
        k in value and type(value[k]) is type(v) and value[k] == v for k, v in gold.items())


def strict_correct(text, gold, schema):
    """The reply's object, without its reasoning, is schema-valid and equal to the gold answer."""
    value = last_json(text)
    if not isinstance(value, dict):
        return False
    value = {k: v for k, v in value.items() if k != "reasoning"}
    return not errors(value, schema) and value == gold
