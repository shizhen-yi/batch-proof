#!/usr/bin/env python3
"""Offline experiment with fictional rows. No arguments refer to real data."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

CHECKER = Path(__file__).resolve().parents[2] / "tools" / "reconcile.py"


def rows(path):
    with path.open(encoding="utf-8") as source:
        for line in source:
            yield json.loads(line)


def write(path, records):
    with path.open("x", encoding="utf-8", newline="\n") as out:
        for row in records:
            out.write(json.dumps(row, separators=(",", ":")) + "\n")


def request(line, revised):
    # Synthetic request fragments. They omit the model and other API parameters.
    number = line + int(revised and line % 10 == 0)
    return {"custom_id": f"item-{line}", "body": {"input": f"Double {number}"}}


def number(row):
    return int(row["body"]["input"].split()[1])


def answers(questions):
    """A deterministic stand-in for a model, returning answers in reverse order."""
    for row in reversed(list(rows(questions))):
        yield {"custom_id": row["custom_id"], "response": {
            "status_code": 200, "body": {"output_text": str(2 * number(row))}}}


def run(*args):
    proc = subprocess.run([sys.executable, "-I", "-B", str(CHECKER), *args],
                          capture_output=True, text=True)
    if proc.returncode not in (0, 1):
        raise SystemExit(proc.stdout.strip() or proc.stderr.strip() or "CLI failed")
    return proc.returncode, json.loads(proc.stdout)


def check(condition, message):
    if not condition:
        raise SystemExit(message)


def grade(name, questions, replies, target, n, expected_differences):
    code, report = run(questions, replies, "--ordered", target)
    check(code == 0 and report["status"] == "aligned"
          and report["matched"] == report["written"] == n, str(report))
    seen = wrong = 0
    for q, r in zip(rows(questions), rows(target)):
        check(q["custom_id"] == r["custom_id"], "Unexpected order")
        wrong += int(r["response"]["body"]["output_text"]) != number(q) * 2
        seen += 1
    check(seen == n and wrong == expected_differences, "Unexpected grade")
    noun = "answer" if wrong == 1 else "answers"
    print(f"{name}: {report['matched']:,} matched, {wrong:,} wrong {noun}")


def experiment(work, n):
    old, new = work / "old.jsonl", work / "new.jsonl"
    write(old, (request(i, False) for i in range(1, n + 1)))
    write(new, (request(i, True) for i in range(1, n + 1)))
    stale = work / "old-output.jsonl"
    write(stale, answers(old))
    grade("Reused IDs + old output", new, stale, work / "joined.jsonl", n, n // 10)

    # Simulate a fresh submission for each run. Never retrofit IDs on past jobs.
    a, b = work / "a.jsonl", work / "b.jsonl"
    for questions, prepared in [(old, a), (new, b)]:
        code, report = run(questions, "--prepare", prepared)
        check(code == 0 and report["status"] == "prepared"
              and report["written"] == n, str(report))
    old_results, new_results = work / "a-output.jsonl", work / "b-output.jsonl"
    write(old_results, answers(a))
    write(new_results, answers(b))
    blocked = work / "blocked.jsonl"
    code, report = run(b, old_results, "--ordered", blocked)
    check(code == 1 and report["status"] == "conflict"
          and report["counts"] == {"unexpected": n, "missing": n}
          and report["matched"] == report["written"] == 0
          and not blocked.exists(), str(report))
    print(f"Fresh IDs + old output: {report['status']}, no export")
    grade("Fresh IDs + new output", b, new_results, work / "current.jsonl", n, 0)

    # Negative control. Give old answers the current IDs, leaving bodies alone.
    disguised = work / "relabeled.jsonl"
    write(disguised, (dict(previous, custom_id=current["custom_id"])
                       for previous, current in zip(rows(old_results), rows(new_results))))
    grade("New IDs on old answers", b, disguised, work / "relabeled-join.jsonl", n, n // 10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=50_000, help="10 to 50000 per run")
    args = parser.parse_args()
    if not 10 <= args.rows <= 50_000:
        parser.error("choose 10 to 50000 rows")
    with tempfile.TemporaryDirectory(prefix="batch-proof-demo-") as folder:
        experiment(Path(folder), args.rows)
