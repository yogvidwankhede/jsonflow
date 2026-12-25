"""A validator for the JSON Schema subset the pipeline uses, and tolerant JSON extraction."""
import json


def extract_json(text):
    """First JSON object in the text, or None. Models often wrap it in prose or code fences."""
    decoder = json.JSONDecoder()
    for start, char in enumerate(text):
        if char == "{":
            try:
                value, _ = decoder.raw_decode(text[start:])
                return value
            except ValueError:
                continue
    return None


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
