"""Free-form versus schema-constrained decoding on the same items against an SGLang server."""
import argparse
import json
import math
import re
import time
import urllib.error
import urllib.request

from . import pipeline, tasks


def client(url, model, constrained, failures):
    def generate(prompt, schema):
        body = {"model": model, "temperature": 0, "max_tokens": 200,
                "messages": [{"role": "user", "content": prompt}],
                "chat_template_kwargs": {"enable_thinking": False}}
        if constrained:
            body["response_format"] = {"type": "json_schema",
                                       "json_schema": {"name": "step", "schema": schema, "strict": True}}
        request = urllib.request.Request(url + "/v1/chat/completions", json.dumps(body).encode(),
                                         {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                return json.load(response)["choices"][0]["message"]["content"] or ""
        except urllib.error.HTTPError as e:
            failures.append(e.code)  # a server failure is a result: the step produced no output
            return ""
    return generate


def mcnemar_exact(lost, gained):
    n = lost + gained
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(math.comb(n, k) for k in range(min(lost, gained) + 1)) / 2**n)


def summarize(free, constrained):
    out = {"n": len(free)}
    for key in ("extract_valid", "extract_correct", "decide_valid", "decide_correct"):
        a = [r[key] for r in free]
        b = [r[key] for r in constrained]
        only_free = sum(x and not y for x, y in zip(a, b))
        only_constrained = sum(y and not x for x, y in zip(a, b))
        out[key] = {"free": sum(a) / len(a), "constrained": sum(b) / len(b),
                    "only_free": only_free, "only_constrained": only_constrained,
                    "mcnemar_p": mcnemar_exact(only_free, only_constrained)}
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--url", default="http://127.0.0.1:30000")
    p.add_argument("--model", required=True)
    p.add_argument("--n", type=int, default=120)
    a = p.parse_args()
    runs, seconds, failures = {}, {}, {}
    for name, constrained in (("free", False), ("constrained", True)):
        generate = client(a.url, a.model, constrained, failures.setdefault(name, []))
        start = time.monotonic()
        runs[name] = [pipeline.run(generate, item, tasks.EXTRACT, tasks.DECIDE) for item in tasks.generate(a.n)]
        seconds[name] = time.monotonic() - start
    summary = {"model": re.sub(r".*models--([^/]+)--([^/]+)/.*", r"\1/\2", a.model), "seconds": seconds,
               "server_errors": {k: len(v) for k, v in failures.items()}, **summarize(runs["free"], runs["constrained"])}
    with open("results/triage.json", "w") as f:
        json.dump({"summary": summary, "runs": runs}, f, indent=1)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
