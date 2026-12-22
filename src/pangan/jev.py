"""Optional: ask the decision model (Jev) every test question. Needs a paid key; nothing else in the project does.

Resumable: answers are appended to data/jev_answers.jsonl with a fingerprint of the request, and a request whose
facts have changed since is asked again.

Usage: JEV_API_KEY=... python -m pangan.jev [limit]
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from .config import DATA, FIRST_TEST_ORIGIN
from .state import request_key

URL = "https://api.typesafe.ai/v1/systemone"
MODEL = "jev-1.16.0"
OUT = DATA / "jev_answers.jsonl"


def ask(request: dict, key: str, retries: int = 6) -> dict:
    body = json.dumps({"model": MODEL, "state": request["state"], "questions": request["questions"]}).encode()
    headers = {"Authorization": "Bearer " + key, "Content-Type": "application/json"}
    for attempt in range(retries):
        started = time.time()
        try:
            with urllib.request.urlopen(urllib.request.Request(URL, data=body, headers=headers), timeout=90) as response:
                answer = json.load(response)
            return {"food": request["food"], "origin": request["origin"], "model": MODEL, "model_reported": answer.get("model"),
                    "request_sha256": request_key(request, MODEL), "answers": answer.get("answers"),
                    "usage": answer.get("usage"), "seconds": round(time.time() - started, 2)}
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == retries - 1:
                return {"food": request["food"], "origin": request["origin"], "error": f"HTTP {error.code}",
                        "detail": error.read().decode("utf-8", "replace")[:300]}
            time.sleep(float(error.headers.get("retry-after") or 2 ** attempt))
        except Exception as error:
            if attempt == retries - 1:
                return {"food": request["food"], "origin": request["origin"], "error": type(error).__name__}
            time.sleep(2 ** attempt)
    return {}


def run(limit: int | None = None) -> None:
    key = os.environ["JEV_API_KEY"]
    done = set()
    if OUT.exists():
        for line in OUT.open(encoding="utf-8"):
            row = json.loads(line)
            if row.get("answers"):
                done.add(row.get("request_sha256"))
    todo = []
    for line in (DATA / "requests.jsonl").open(encoding="utf-8"):
        request = json.loads(line)
        if request["origin"] >= FIRST_TEST_ORIGIN and request_key(request, MODEL) not in done:
            todo.append(request)
    todo = todo[:limit] if limit is not None else todo
    print("to ask:", len(todo), "| already answered:", len(done), flush=True)
    with ThreadPoolExecutor(6) as pool, OUT.open("a", encoding="utf-8") as out:
        for n, row in enumerate(pool.map(lambda r: ask(r, key), todo), 1):
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            if n % 200 == 0:
                print(n, flush=True)
    print("done", flush=True)


if __name__ == "__main__":
    run(int(sys.argv[1]) if len(sys.argv) > 1 else None)
