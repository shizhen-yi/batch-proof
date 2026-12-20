"""Replay a wrong-file join locally. See global-mmlu.md for the two public inputs."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import duckdb

CLI = Path(__file__).resolve().parents[1] / "tools" / "reconcile.py"
DIGESTS = {
    "en": "86e985fb70b49130d751c7c5b255767348a8590793dc794ff0f34f1b8bd2d16f",
    "fr": "bb3dd1fdd13509b0c8342af49470bbceca9cae2bb32f6e3f589de93aa4c2a82e",
}


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def load(path, lang):
    require(path.is_file() and sha256(path.read_bytes()).hexdigest() == DIGESTS[lang],
            f"Expected the pinned {lang}/dev parquet file. See global-mmlu.md.")
    rows = duckdb.execute("""
        SELECT sample_id, question, option_a, option_b, option_c, option_d, answer
        FROM read_parquet(?) ORDER BY sample_id
    """, [str(path)]).fetchall()
    by_id = {row[0]: row[1:] for row in rows}
    require(len(rows) == len(by_id) == 285, "Unexpected row count or duplicate IDs")
    return by_id


def save(path, rows):
    with path.open("x", encoding="utf-8") as out:
        for row in rows:
            print(json.dumps(row), file=out)


def read(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def run(expected, *args):
    p = subprocess.run([sys.executable, "-I", "-B", str(CLI), *args],
                       capture_output=True, text=True)
    require(p.returncode == expected, f"Unexpected CLI result ({p.returncode})")
    return json.loads(p.stdout)


def simulate(folder, en, fr, pattern):
    n = len(en)
    require(en.keys() == fr.keys(), "The two ID sets differ")
    changed = sum(en[k][0] != fr[k][0] for k in en)
    shared_keys = sum(en[k][-1] == fr[k][-1] for k in en)
    require(changed == shared_keys == n, "Unexpected prompts or reference letters")
    print(f"Shared IDs {n} | different question strings {changed} | same keys {shared_keys}")

    # Local request fragments only. Exclude the reference answer from every input.
    a, b = folder / "en", folder / "fr"
    for path, data in [(a, en), (b, fr)]:
        save(path, ({"custom_id": k, "body": {"input": "\n".join(row[:-1])}}
                    for k, row in data.items()))

    predictions = [pattern[i % len(pattern)] for i in range(n)]

    def replies(path, source):
        save(path, ({"custom_id": row["custom_id"], "response": {
            "status_code": 200, "body": {"output_text": guess}}}
            for row, guess in reversed(list(zip(read(source), predictions)))))

    stale = folder / "en-output"
    replies(stale, a)
    for requests, reference, label in [(a, en, "en"), (b, fr, "fr")]:
        aligned = folder / f"aligned-{label}"
        report = run(0, requests, stale, "--ordered", aligned)
        receipts = read(aligned)
        require(report["matched"] == len(receipts) == n and
                [r["custom_id"] for r in receipts] == list(reference), "Order mismatch")
        correct = sum(r["response"]["body"]["output_text"] == reference[r["custom_id"]][-1]
                      for r in receipts)
        require(correct == sum(row[-1] == guess for row, guess in
                               zip(reference.values(), predictions)), "Score mismatch")
        print(f"English mock output ({pattern}) + {label} | matched {n} | correct {correct}")

    diff = run(1, a, "--compare-draft", b)
    require(diff["counts"] == {"request_changed": n}, "Unexpected draft comparison")
    print(f"If fr were an exact retry draft for en | changed {n}")

    a2, b2 = folder / "en-new", folder / "fr-new"
    for source, target in [(a, a2), (b, b2)]:
        require(run(0, source, "--prepare", target)["written"] == n, "Preparation failed")
    fresh = folder / "en-new-output"
    replies(fresh, a2)
    require(run(0, a2, fresh)["matched"] == n, "Same-run control failed")
    blocked = folder / "wrong-run"
    mixed = run(1, b2, fresh, "--ordered", blocked)
    require(mixed["counts"] == {"missing": n, "unexpected": n}
            and mixed["matched"] == 0 and not blocked.exists(), "Expected blocked export")
    print(f"Separate run IDs | same run matched {n} | wrong run matched 0 | export blocked")


if __name__ == "__main__":
    require(len(sys.argv) in (3, 4), "Usage: check_locales.py EN.parquet FR.parquet [cycle|A|B|C|D]")
    guess = sys.argv[3] if len(sys.argv) == 4 else "cycle"
    require(guess in ("cycle", "A", "B", "C", "D"), "Choose cycle or one letter A–D")
    with TemporaryDirectory() as work:
        simulate(Path(work), load(Path(sys.argv[1]), "en"), load(Path(sys.argv[2]), "fr"),
                 "ABCD" if guess == "cycle" else guess)
