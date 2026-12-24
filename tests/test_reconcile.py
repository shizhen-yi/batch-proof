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


def score(key):
    return ok(key, {"object": "list", "data": [{"object": "score", "score": 1.0}]})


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

    def error_only(self, rows, *extra):
        (self.cwd / "requests").write_bytes(encode([req("private-a"), req("private-b")]))
        (self.cwd / "errors").write_bytes(encode(rows))
        return subprocess.run(
            [sys.executable, "-I", "-B", str(CLI), "requests", "--errors-only", "errors", *extra],
            cwd=self.cwd, capture_output=True, timeout=10,
        )

    def test_errors_only_keeps_error_line_and_does_not_guess_the_rest(self):
        proc = self.error_only([fail("private-b")], "--index", self.dest.name)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertFalse(proc.stderr)
        report = json.loads(proc.stdout)
        self.assertIs(report["errors_only"], True)
        self.assertEqual(report["status"], "review")
        self.assertEqual(report["counts"], {"error": 1, "missing": 1})
        self.assertEqual(report["written"], 2)
        self.assertNotIn(b"private", proc.stdout + self.dest.read_bytes())
        index = [json.loads(line) for line in self.dest.read_bytes().splitlines()]
        self.assertEqual(index, [
            {"request_line": 1, "receipt_source": None, "receipt_line": None, "status": "missing"},
            {"request_line": 2, "receipt_source": "errors", "receipt_line": 1, "status": "error"},
        ])

    def test_errors_only_reorders_failures_but_never_reports_aligned(self):
        proc = self.error_only([ok("private-b", code=429), fail("private-a")],
                               "--index", self.dest.name)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual((report["status"], report["matched"]), ("review", 0))
        self.assertEqual(report["counts"], {"error": 1, "http_failure": 1})
        index = [json.loads(line) for line in self.dest.read_bytes().splitlines()]
        self.assertEqual([r["receipt_line"] for r in index], [2, 1])

    def test_errors_only_blocks_misplaced_success_foreign_and_duplicate_receipts(self):
        for rows, reason in [([ok("private-b")], "unexpected_success_in_errors"),
                             ([fail("private-c")], "unexpected"),
                             ([fail("private-b")] * 2, "duplicate_receipt")]:
            with self.subTest(reason=reason):
                proc = self.error_only(rows, "--index", self.dest.name)
                self.assertEqual(proc.returncode, 1, proc.stderr)
                report = json.loads(proc.stdout)
                self.assertEqual(report["status"], "conflict")
                self.assertIn(reason, report["counts"])
                self.assertFalse(self.dest.exists())

    def test_errors_only_empty_errors_cannot_produce_an_index(self):
        proc = self.error_only([], "--index", self.dest.name)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(json.loads(proc.stdout)["error"], "empty_errors")
        self.assertFalse(self.dest.exists())

    def test_errors_only_refuses_conflicting_inputs_and_raw_exports(self):
        for extra in [("output",), ("--errors-only", "other"),
                      ("--prepare", self.dest.name), ("--ordered", self.dest.name),
                      ("--review", self.dest.name)]:
            with self.subTest(extra=extra):
                proc = self.error_only([fail("private-a")], *extra)
                self.assertEqual(proc.returncode, 2)
                self.assertIn(b"--errors-only", proc.stderr)
                self.assertFalse(self.dest.exists())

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

    def test_saved_choices_with_an_explicit_null_finish_need_review(self):
        def choice(reason):
            return {"finish_reason": reason, "message": {"content": "private"}}

        cases = [
            ([choice("stop")], "received"),
            ([choice("tool_calls")], "received"),
            ([choice("function_call")], "received"),
            ([{"message": {"content": "private"}}], "received"),
            ([choice(None)], "null_finish_reason"),
            ([choice("stop"), choice(None)], "null_finish_reason"),
            ([choice(None), choice("length")], "length"),
            ([choice(None), choice("content_filter")], "content_filter"),
            ([{"finish_reason": None, "message": {"refusal": "private"}}], "refusal"),
        ]
        requests = [req(str(i)) for i in range(len(cases))]
        output = [ok(str(i), {"choices": choices, "usage": {}})
                  for i, (choices, _) in enumerate(cases)]
        r = self.run_case(1, requests, output[::-1], None, "--index")
        self.assertEqual(r["counts"]["null_finish_reason"], 2)
        self.assertEqual(r["review_rows"], 5)
        rows = [json.loads(line) for line in self.dest.read_bytes().splitlines()]
        self.assertEqual([row["status"] for row in rows], [status for _, status in cases])
        self.assertEqual([row["receipt_line"] for row in rows], list(range(len(rows), 0, -1)))
        self.assertNotIn(b"private", self.dest.read_bytes())

    def test_operation_mismatch_blocks_cross_endpoint_exports_without_payloads(self):
        requests = [dict(req("private-a"), url="/v1/chat/completions"),
                    dict(req("private-b"), url="/v1/score")]
        output = [score("private-b"),
                  score("private-a")]
        report = self.run_case(1, requests, output, [], "--index")
        self.assertEqual(report["status"], "conflict")
        self.assertEqual(report["matched"], 1)
        self.assertEqual(report["counts"], {"operation_mismatch": 1})
        self.assertEqual([x["line"] for x in report["issues"]], [2])
        self.assertEqual([x["source"] for x in report["issues"]], ["output"])
        self.assertEqual(report["issues"][0]["first"], {"source": "requests", "line": 1})
        self.assertFalse(self.dest.exists())
        self.assertNotIn(b"private", json.dumps(report).encode())
        for option in ("--ordered", "--review"):
            with self.subTest(option=option):
                repeated = self.run_case(1, requests, output, [], option)
                self.assertEqual(repeated["status"], "conflict")
                self.assertEqual(repeated["counts"], {"operation_mismatch": 1})
                self.assertFalse(self.dest.exists())

    def test_operation_matching_keeps_score_and_chat_receipts_aligned(self):
        requests = [dict(req("score-a"), url="/v1/score"),
                    dict(req("chat-a"), url="/v1/chat/completions")]
        output = [ok("chat-a", {"object": "chat.completion"}),
                  score("score-a")]
        report = self.run_case(0, requests, output, [], "--ordered")
        self.assertEqual((report["status"], report["matched"], report["written"]),
                         ("aligned", 2, 2))
        self.assertEqual([json.loads(x)["custom_id"] for x in self.dest.read_bytes().splitlines()],
                         ["score-a", "chat-a"])

    def test_operation_unknown_or_malformed_does_not_guess_a_mismatch(self):
        requests = [dict(req("private-a"), url="/v1/unknown"),
                    dict(req("private-b"), url="/v1/chat/completions")]
        output = [score("private-a"),
                  {"custom_id": "private-b", "response": {"status_code": 200,
                   "body": {"object": "mystery", "text": "private"}}}]
        report = self.run_case(0, requests, output, [], "--index")
        self.assertEqual(report["counts"], {})
        self.assertEqual(report["status"], "aligned")
        self.assertEqual(report["matched"], 2)

    def test_operation_tags_must_be_explicit_and_consistent(self):
        items = [{"object": "embedding"}, {"object": "score"}]
        mixed = {"object": "list", "data": items}
        requests = [dict(req(k), url="/v1/responses") for k in "abcdef"]
        outputs = [ok("a", mixed), ok("b", {"object": "list", "data": []}),
                   ok("c", {"object": "response"}), ok("d", {"object": "text_completion"}),
                   ok("e", {"object": "chat.completion"}, 400),
                   ok("f", {"object": "list", "data": items[:1]})]
        result = self.run_case(1, requests, outputs)
        self.assertEqual(result["matched"], 3)
        self.assertEqual(result["counts"], {"operation_mismatch": 2, "http_failure": 1})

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

    def test_truncated_diagnostics_prioritize_unexpected_ids(self):
        requests = [req(str(i)) for i in range(100)]
        output = []
        for i in range(24):
            output.extend([ok(str(i)), ok(str(i))])
        output.append(ok("unexpected-last"))
        report = self.run_case(1, requests, output, [], "--index")
        self.assertEqual(report["counts"], {"duplicate_receipt": 24, "unexpected": 1,
                                             "missing": 76})
        self.assertEqual(report["issues_omitted"], 77)
        self.assertEqual([issue["reason"] for issue in report["issues"][:2]],
                         ["unexpected", "duplicate_receipt"])
        self.assertEqual([issue["line"] for issue in report["issues"][:2]], [49, 2])
        self.assertEqual(len(report["issues"]), 24)


    def test_result_file_is_not_a_request_manifest(self):
        for record in (ok("a"), fail("a"), {"custom_id": "a", "error": None}):
            report = self.run_case(2, [req("b"), record], [ok("a"), ok("b")], [], "--index")
            self.assertEqual(report, {"error": "receipt_in_requests", "source": "requests", "line": 2})
            self.assertFalse(self.dest.exists())

    def test_other_batch_results_in_requests_block_export_even_if_every_id_matches(self):
        for status in ("succeeded", "errored", "canceled", "expired"):
            for option in ("--index", "--ordered", "--review"):
                with self.subTest(status=status, option=option):
                    record = {"custom_id": "b", "result": {"type": status, "message": "private"}}
                    report = self.run_case(2, [req("a"), record], [ok("b"), ok("a")], [], option)
                    self.assertEqual(report, {"error": "receipt_in_requests", "source": "requests", "line": 2})
                    self.assertFalse(self.dest.exists())

    def test_only_top_level_result_markers_count(self):
        rows = [
            {"custom_id": "a", "body": {"result": {"type": "expired"}}},
            {"custom_id": "b", "result": "private text"},
            {"custom_id": "c", "result": {"type": ["errored"]}},
            {"custom_id": "d", "result": {"type": "custom"}},
            {"custom_id": "e"},
        ]
        report = self.run_case(0, rows, [ok(k) for k in "abcde"])
        self.assertEqual(report["matched"], len(rows))

    def test_escaped_marker_in_errors_only_request_file(self):
        (self.cwd / "request").write_bytes(b'{"custom_id":"private","res\\u0075lt":{"type":"exp\\u0069red"}}\n')
        (self.cwd / "errors").write_bytes(encode([fail("private")]))
        proc = subprocess.run(
            [sys.executable, "-I", "-B", str(CLI), "request", "--errors-only", "errors",
             "--index", self.dest.name], cwd=self.cwd, capture_output=True, timeout=10,
        )
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(json.loads(proc.stdout),
                         {"error": "receipt_in_requests", "source": "requests", "line": 1})
        self.assertFalse(self.dest.exists())

    def test_index_separates_error_and_missing_without_payloads(self):
        keys = ["private-A", "private-B", "private-C", "private-D"]
        report = self.run_case(1, list(map(req, keys)), [ok(keys[2]), ok(keys[0])],
                               [fail(keys[1])], "--index")
        self.assertEqual((report["written"], report["matched"]), (4, 2))
        raw = self.dest.read_bytes()
        self.assertNotIn(b"private", raw)
        self.assertEqual([json.loads(row) for row in raw.splitlines()], [
            dict(request_line=1, receipt_source="output", receipt_line=2, status="received"),
            dict(request_line=2, receipt_source="errors", receipt_line=1, status="error"),
            dict(request_line=3, receipt_source="output", receipt_line=1, status="received"),
            dict(request_line=4, receipt_source=None, receipt_line=None, status="missing"),
        ])
        problem = self.run_case(2, [req("a")], [ok("a")], None, "--index")
        self.assertEqual(problem["error"], "destination_exists")
        self.assertEqual(self.dest.read_bytes(), raw)

    @unittest.skipUnless(sys.platform.startswith(("linux", "darwin")), "POSIX file size limit")
    def test_short_writes_leave_no_partial_exports(self):
        keys = [str(i) for i in range(100)]
        (self.cwd / "request").write_bytes(encode(map(req, keys)))
        run = ("import resource,runpy,sys; "
               "resource.setrlimit(resource.RLIMIT_FSIZE,(256,256)); "
               "sys.argv=sys.argv[1:]; runpy.run_path(sys.argv[0],run_name='__main__')")
        for option in ("--ordered", "--review", "--index"):
            with self.subTest(option=option):
                data = b"" if option == "--review" else encode(map(ok, keys))
                (self.cwd / "output").write_bytes(data)
                proc = subprocess.run(
                    [sys.executable, "-I", "-B", "-c", run, str(CLI),
                     "request", "output", option, self.dest.name],
                    cwd=self.cwd, capture_output=True, timeout=10,
                )
                self.assertEqual(proc.returncode, 2)
                self.assertEqual(proc.stderr, b"")
                self.assertEqual(json.loads(proc.stdout)["error"], "export_write_failed")
                self.assertNotIn(b"private", proc.stdout)
                self.assertEqual({p.name for p in self.cwd.iterdir()}, {"request", "output"})

    def test_export_does_not_replace_a_concurrent_writer(self):
        # Create a competitor after staging, immediately before the hard link.
        code = """
import os, runpy, sys
real_link = os.link
def compete(source, destination):
    with open(destination, "xb") as f:
        f.write(b"another writer")
    real_link(source, destination)
os.link = compete
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""
        (self.cwd / "request").write_bytes(encode([req("a")]))
        (self.cwd / "output").write_bytes(encode([ok("a")]))
        proc = subprocess.run(
            [sys.executable, "-I", "-B", "-c", code, str(CLI),
             "request", "output", "--index", self.dest.name],
            cwd=self.cwd, capture_output=True, timeout=10,
        )
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stderr, b"")
        self.assertEqual(json.loads(proc.stdout)["error"], "destination_exists")
        self.assertEqual(self.dest.read_bytes(), b"another writer")
        self.assertEqual({p.name for p in self.cwd.iterdir()}, {"request", "output", "export"})


    def test_index_has_no_summary_cap(self):
        requests = [req("private-" + str(i)) for i in range(50)]
        report = self.run_case(1, requests, [], [], "--index")
        self.assertEqual((len(report["issues"]), report["issues_omitted"]), (24, 26))
        self.assertEqual(len(self.dest.read_bytes().splitlines()), 50)

    def test_clean_index_and_conflict_lock(self):
        a = req("a")
        for requests, output, errors in [
            ([a, a], [ok("a")], []), ([a], [ok("b")], []),
            ([a], [ok("a"), ok("a")], []), ([a], [ok("a")], [fail("a")]),
            ([a], [], [ok("a")]),
        ]:
            report = self.run_case(1, requests, output, errors, "--index")
            self.assertEqual((report["status"], report["written"]), ("conflict", 0))
            self.assertFalse(self.dest.exists())
        report = self.run_case(0, [a], [ok("a")], [], "--index")
        self.assertEqual((report["written"], json.loads(self.dest.read_bytes())["status"]),
                         (1, "received"))


class DraftComparison(unittest.TestCase):
    def compare(self, reference, draft, expected, *extra):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = (Path(tmp, "private-" + name) for name in ("original", "draft"))
            for path, rows in [(a, reference), (b, draft)]:
                path.write_bytes(rows if isinstance(rows, bytes) else encode(rows))
            before = {p.name: p.read_bytes() for p in Path(tmp).iterdir()}
            proc = subprocess.run([sys.executable, "-I", "-B", str(CLI), a,
                                   "--compare-draft", b, *extra],
                                  cwd=tmp, capture_output=True, timeout=10)
            self.assertEqual(proc.returncode, expected, proc.stderr)
            self.assertEqual(before, {p.name: p.read_bytes() for p in Path(tmp).iterdir()})
            for marker in (b"private", tmp.encode(), b"file-fictional"):
                self.assertNotIn(marker, proc.stdout + proc.stderr)
            if extra:
                return
            self.assertFalse(proc.stderr)
            report = json.loads(proc.stdout)
            if expected < 2:
                self.assertEqual(report["scope"], "draft_only")
                self.assertEqual(report["written"], 0)
                self.assertEqual(report["status"], "different" if expected else "unchanged")
            return report

    def test_draft_attachment_and_line_references(self):
        folder = CLI.parents[1] / "examples" / "receipts" / "draft"
        original, dropped, intact = ((folder / (name + ".jsonl")).read_bytes()
                                     for name in ("approved", "dropped", "intact"))
        self.compare(original, intact, 0)
        report = self.compare(original, dropped, 1)
        self.assertEqual(report["counts"], {"request_changed": 1})
        self.assertEqual(report["issues"], [
            {"source": "draft", "line": 1, "reason": "request_changed",
             "first": {"source": "approved", "line": 2}}])

    def test_draft_values_and_number_spelling(self):
        a = b'{"custom_id":"private-a","body":{"data":[1,2],"x":1}}'
        b = b' {"body": {"x": 1,"data":[1, 2]}, "custom_id":"private-\\u0061"}\r\n'
        self.compare(a, b, 0)
        for value in (b'true', b'"1"', b'1.0', b'1e0', b'null', b'[1]'):
            self.compare(a, b.replace(b'"x": 1', b'"x": ' + value), 1)
        self.compare(a, b.replace(b'[1, 2]', b'[2, 1]'), 1)
        self.compare(a.replace(b'"x":1', b'"x":1e500'), b.replace(b'"x": 1', b'"x":2e500'), 1)

    def test_draft_identifier_sets_and_limits(self):
        a, b = req("private-a"), req("private-b")
        self.compare([a, b], [b, a], 0)
        for expected, draft in [([a, a], [a]), ([a], [a, a]), ([a, b], [a]), ([a], [a, b])]:
            self.compare(expected, draft, 1)
        report = self.compare([a], [req("private-A")], 1)
        self.assertEqual(report["counts"], {"missing_from_draft": 1, "unexpected_id": 1})
        many = [req("private-" + str(i)) for i in range(27)]
        edited = [dict(row, url="/changed") for row in many]
        report = self.compare(many, edited, 1)
        self.assertEqual((len(report["issues"]), report["issues_omitted"]), (24, 3))

    def test_draft_refuses_empty_invalid_and_receipt_files(self):
        good = [req("private-a")]
        for bad in ([], [ok("private-a")], [req(" ")], [{"custom_id": "private-a"}],
                    [{"custom_id": "private-a", "body": {}}], b"bad",
                    b'{"custom_id":"private-a","body":{"x":1,"x":2}}'):
            self.compare(good, bad, 2)
            self.compare(bad, good, 2)

    def test_draft_is_a_separate_read_only_mode(self):
        rows = [req("private-a")]
        for opt in ("--errors-only", "--review", "--compare-draft", "--index",
                    "--ordered", "--prepare"):
            self.compare(rows, rows, 2, opt, "unused")



if __name__ == "__main__":
    unittest.main()
