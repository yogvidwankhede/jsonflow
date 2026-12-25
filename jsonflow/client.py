"""One greedy chat completion against an SGLang server."""
import json
import urllib.error
import urllib.request

def client(url, max_tokens):
    def generate(prompt, schema):
        body = {"model": "default", "temperature": 0, "max_tokens": max_tokens,
                "messages": [{"role": "user", "content": prompt}],
                "chat_template_kwargs": {"enable_thinking": False}}
        if schema:
            body["response_format"] = {"type": "json_schema",
                                       "json_schema": {"name": "step", "schema": schema, "strict": True}}
        request = urllib.request.Request(url + "/v1/chat/completions", json.dumps(body).encode(),
                                         {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=600) as response:
                reply = json.load(response)
        except urllib.error.HTTPError as e:
            if e.code != 500:  # anything else is a mistake in the request, not a result
                raise
            return {"text": "", "finish_reason": None, "tokens": 0, "error": e.code}
        choice = reply["choices"][0]
        return {"text": choice["message"]["content"] or "", "finish_reason": choice["finish_reason"],
                "tokens": reply["usage"]["completion_tokens"], "error": None}
    return generate
