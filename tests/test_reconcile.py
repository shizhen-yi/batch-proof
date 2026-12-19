"""CLI tests use synthetic local data only."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / "tools" / "reconcile.py"


def ok(key, body=None, code=200):
    return {"custom_id": key, "response": {
        "status_code": code, "body": {"text": "private answer"} if body is None else body}}


def fail(key):
    return {"custom_id": key, "error": {"message": "private reason"}}


def req(key):
    return {"custom_id": key, "body": {"prompt": "private text"}}


def encode(rows):
    return b"".join((json.dumps(r)+"\n").encode() for r in rows)


class Reconcile(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.cwd = Path(folder.name)
        self.dest = self.cwd / "export"

    def run_case(self, code, requests, output, errors=None, option=None):
        args = [sys.executable, "-I", "-B", str(CLI)]
        for name, rows in (("request", requests), ("output", output), ("errors", errors)):
            if rows is not None:
                (self.cwd / name).write_bytes(rows if isinstance(rows, bytes) else encode(rows))
                args.append(name)
        if option:
            args.extend([option, self.dest.name])
        proc = subprocess.run(args, cwd=self.cwd, capture_output=True, timeout=10)
        self.assertEqual(proc.stderr, b"")
        self.assertNotIn(b"private", proc.stdout)
        self.assertEqual(proc.returncode, code, proc.stdout)
        return json.loads(proc.stdout)

    def test_reordered_and_lossless(self):
        a, b = req("private-A"), req("private-B")
        raw = encode([ok("private-B"), ok("private-A", {"n": 98765432109876543210987654})])
        raw = raw.replace(b": ", b":   ").replace(b"\n", b"\r\n").rstrip()
        report = self.run_case(0, [a, b], raw, [], "--ordered")
        self.assertEqual(report["written"], 2)
        first, second = raw.splitlines(keepends=True)
        self.assertEqual(self.dest.read_bytes(), second+b"\n"+first)
        if os.name == "posix":
            self.assertEqual(self.dest.stat().st_mode & 0o077, 0)

    def test_equal_counts_one_missing_one_cross_file_duplicate(self):
        r = self.run_case(1, [req("a"), req("b"), req("c")], [ok("c"), ok("a")],
                          [fail("a")], "--review")
        self.assertEqual(r["matched"], 1)
        self.assertEqual(r["ambiguous_ids"], 1)
        self.assertEqual(r["counts"], {"cross_file_duplicate": 1, "missing": 1})
        self.assertFalse(self.dest.exists())
        self.assertEqual(r["issues"][0]["first"], {"source": "output", "line": 2})

    def test_conflicts_never_pick_a_winner(self):
        for inputs, results, reason in [
            ([req("a"), req("a")], [ok("a")], "duplicate_request"),
            ([req("a")], [ok("a"), ok("a")], "duplicate_receipt"),
            ([req("a")], [ok("a"), fail("a")], "duplicate_receipt"),
            ([req("a")], [fail("a"), ok("a")], "duplicate_receipt"),
            ([req("a")], [ok("A")], "unexpected"),
        ]:
            for option in ["--ordered", "--review"]:
                r = self.run_case(1, inputs, results, None, option)
                self.assertEqual(r["matched"], 0)
                self.assertEqual(r["counts"][reason], 1)
                self.assertFalse(self.dest.exists())

    def test_only_missing_and_error_requests_in_input_order(self):
        requests = [req(key) for key in "abcd"]
        r = self.run_case(1, requests, [ok("c"), ok("d", code=0)], [fail("b")], "--review")
        self.assertEqual(r["written"], 3)
        self.assertEqual(self.dest.read_bytes(), encode([requests[i] for i in (0, 1, 3)]))

    def test_check_all_choices_and_response_parts(self):
        bodies = [
            {"choices": [{"finish_reason": "stop"}, {"finish_reason": "length"}]},
            {"choices": [{"finish_reason": "content_filter"}]},
            {"choices": [{"message": {"refusal": "private text"}}]},
            {"status": "incomplete"},
            {"output": [{"content": [{"type": "refusal"}]}]},
            {"error": {"message": "private reason"}},
            {"choices": []}, {},
        ]
        requests = [req(str(i)) for i in range(len(bodies))]
        rows = [ok(str(i), body) for i, body in enumerate(bodies)]
        r = self.run_case(1, requests, rows, None, "--ordered")
        self.assertEqual(r["review_rows"], len(rows))
        self.assertEqual(r["counts"]["refusal"], 2)
        self.assertFalse(self.dest.exists())

    def test_corrupt_inputs_cannot_trigger_exports(self):
        for raw in (b"", b"[]\n", b"\n", b"\xff", b'{"custom_id":"a","custom_id":"b"}',
                    b'{"custom_id":"x","n":NaN}', b'{"custom_id":"\\ud800"}',
                    b'{"custom_id":"  "}', b'{"custom_id":12}'):
            self.run_case(2, raw, [ok("a")], None, "--ordered")
        self.run_case(2, [req("a")], [ok("a", code=True)], None, "--ordered")
        self.run_case(2, [req("a")], b'{"custom_id":"a"}\n', None, "--review")
        self.assertFalse(self.dest.exists())

    def test_existing_export_survives(self):
        self.dest.write_bytes(b"untouched")
        self.run_case(2, [req("a")], [ok("a")], None, "--ordered")
        self.run_case(2, [req("a")], [], None, "--review")
        self.assertEqual(self.dest.read_bytes(), b"untouched")

    def test_no_repeat_work_on_a_clean_batch(self):
        self.run_case(0, [req("a")], [ok("a")], [], "--review")
        self.assertFalse(self.dest.exists())

    def test_truncated_diagnostics_keep_full_counts(self):
        r = self.run_case(1, [req(str(i)) for i in range(100)], [])
        self.assertEqual(len(r["issues"]), 24)
        self.assertEqual(r["issues_omitted"], 76)
        self.assertEqual(r["counts"]["missing"], 100)


if __name__ == "__main__":
    unittest.main()
