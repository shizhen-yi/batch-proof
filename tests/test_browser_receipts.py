"""Check the embedded receipt reader against reconcile.py --index with synthetic files."""
from __future__ import annotations

import base64
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


HERE = Path(__file__).resolve()
ROOT = HERE.parents[1]
CLI_MODULE = ROOT / "tools" / "reconcile.py"
RECEIPTS_HTML = ROOT / "receipts.html"


def row(key, *, body=None, status=200, error_marker=False):
    if error_marker:
        return {"custom_id": key, "error": {"message": "private error"}}
    if body is None:
        body = {"text": "private answer"}
    return {"custom_id": key, "response": {"status_code": status, "body": body}}


def request(key):
    return {"custom_id": key, "body": {"prompt": "private prompt"}}


def jsonl(rows, *, ensure_ascii=True):
    return b"".join(
        (json.dumps(item, ensure_ascii=ensure_ascii, separators=(",", ":")) + "\n").encode("utf-8")
        for item in rows
    )


def case(name, requests, output=b"", errors=None):
    if not isinstance(requests, bytes):
        requests = jsonl(requests)
    if output is not None and not isinstance(output, bytes):
        output = jsonl(output)
    if errors is not None and not isinstance(errors, bytes):
        errors = jsonl(errors)
    return {"name": name, "requests": requests, "output": output,
            "errors": errors}


def cases():
    out = []
    out.append(case("reordered_normal", [request("a"), request("b")],
                    [row("b"), row("a")], []))
    first, second = ("bp_" + "a" * 32 + "_" + str(n) for n in (1, 2))
    foreign = "bp_" + "b" * 32 + "_2"
    for name, keys in [
        ("prepared_intact", [first, second]),
        ("prepared_mix", [first, foreign]),
        ("prepared_swap", [second, first]),
        ("prepared_then_raw", [first, "raw"]),
        ("raw_then_prepared", ["raw", second]),
        ("prepared_duplicate", [first, first]),
        ("similar_not_reserved", [first + "\n", "bp_example_2"]),
        ("prepared_large_suffix", [first, "bp_" + "a" * 32 + "_" + "9" * 5000]),
    ]:
        out.append(case(name, [request(k) for k in keys], [row(k) for k in reversed(keys)]))
        out.append(case(name + "_errors_only", [request(k) for k in keys], None, [row(keys[0], error_marker=True)]))
    out.append(case("unicode_and_spaces", [request(" 中文-Δ ")],
                    [row(" 中文-Δ ")], []))
    out.append(case("output_only", [request("a"), request("b")],
                    [row("a")], []))
    out.append(case("error_receipt", [request("a"), request("b")],
                    [row("a")], [row("b", error_marker=True)]))
    out.append(case("mixed_files", [request("a"), request("b"), request("c")],
                    [row("c"), row("a")], [row("b", error_marker=True)]))
    out.append(case("duplicate_request", [request("a"), request("a")], [row("a")], []))
    out.append(case("duplicate_output", [request("a")], [row("a"), row("a")], []))
    out.append(case("cross_file_duplicate", [request("a")], [row("a")], [row("a", error_marker=True)]))
    out.append(case("unexpected_output", [request("a")], [row("z")], []))
    # A late stray receipt should remain visible after the preview fills.
    repeats = [request("a")] * 31
    out.append(case("late_stray", repeats, [row("a"), row("x")],
                    [row("y", error_marker=True)]))
    out.append(case("many_strays", repeats, [row(str(i)) for i in range(27)],
                    [row("z", error_marker=True)]))
    out.append(case("late_errors_only", repeats, None, [row("y", error_marker=True)]))
    out.append(case("unexpected_error", [request("a")], [], [row("z", error_marker=True)]))
    out.append(case("missing_requests", [request(str(i)) for i in range(28)]))
    out.append(case("bom", b'\xef\xbb\xbf{"custom_id":"a"}\n'))
    out.append(case("blank_line", b'{"custom_id":"a"}\n\n'))
    out.append(case("escaped_duplicate", b'{"custom_id":"a","data":{"b":1,"\\u0062":2}}\n'))
    out.append(case("prototype_keys", [{"custom_id":"constructor","__proto__":1}], [row("constructor")]))
    out.append(case("unicode_blank", [request("\x85\u001f")]))
    out.append(case("bom_as_id", [request("\ufeff")], [row("\ufeff")]))
    out.append(case("oversized_float", b'{"custom_id":"ok","x":1e999}\n'))
    out.append(case("status_float", [request("a")], [row("a", status=200.0)]))
    out.append(case("status_boolean", [request("a")], [row("a", status=True)]))
    out.append(case("blank_error", [request("a")], [{"custom_id":"a","error":{}}]))
    out.append(case("later_choice", [request("a")], [row("a", body={"choices":[{}, {"finish_reason":"length"}]})]))
    out.append(case("invalid_request_utf8", b"\xff\n", [row("a")], []))
    out.append(case("invalid_output_utf8", [request("a")], b"\xff\n", []))
    out.append(case("blank_request", b"\n", [row("a")], []))
    out.append(case("array_record", b"[]\n", [row("a")], []))
    out.append(case("numeric_id", b'{"custom_id":12}\n', [row("12")], []))
    out.append(case("boolean_status", [request("a")], [row("a", status=True)], []))
    out.append(case("duplicate_json_key", b'{"custom_id":"a","custom_id":"b"}\n', [row("a")], []))
    out.append(case("nan_constant", b'{"custom_id":"a","n":NaN}\n', [row("a")], []))
    out.append(case("surrogate_id", b'{"custom_id":"\\ud800"}\n', [row("a")], []))
    out.append(case("receipt_in_manifest", [request("a"), row("b")], [row("a")], []))
    for status in ("succeeded", "errored", "canceled", "expired"):
        records = [request("a"), {"custom_id": "b", "result": {"type": status}}]
        out.append(case("result_in_requests_" + status, records, [row("b"), row("a")]))
        out.append(case("result_in_errors_only_" + status, records, None, [row("b", error_marker=True)]))
    out.append(case("escaped_result_type",
                    b'{"custom_id":"a","res\\u0075lt":{"type":"exp\\u0069red"}}\n', [row("a")]))
    out.append(case("nested_result", [{"custom_id": "a", "body": {"result": {"type": "expired"}}}],
                    [row("a")]))
    for i, value in enumerate([None, "succeeded", {"type": ["expired"]}, {"type": "custom"}]):
        out.append(case("non_receipt_result_" + str(i), [{"custom_id": "a", "result": value}], [row("a")]))
    out.append(case("invalid_response_shape", [request("a")],
                    [{"custom_id": "a", "response": {"body": {}}}], []))
    out.append(case("http_failure", [request("a")], [row("a", status=500)], []))
    out.append(case("body_error", [request("a")], [row("a", body={"error": {"message": "private"}})], []))
    out.append(case("incomplete_status", [request("a")], [row("a", body={"status": "in_progress"})], []))
    out.append(case("refusal_body", [request("a")], [row("a", body={"refusal": "private"})], []))
    out.append(case("empty_choices", [request("a")], [row("a", body={"choices": []})], []))
    out.append(case("invalid_choice", [request("a")], [row("a", body={"choices": [3]})], []))
    for name, choices in [
        ("null_finish", [{"finish_reason": None}]),
        ("later_null", [{"finish_reason": "stop"}, {"finish_reason": None}]),
        ("null_before_limit", [{"finish_reason": None}, {"finish_reason": "length"}]),
        ("null_refusal", [{"finish_reason": None, "message": {"refusal": "private"}}]),
        ("tool_finish", [{"finish_reason": "tool_calls"}]),
        ("omitted_finish", [{"message": {"content": "private answer"}}]),
    ]:
        out.append(case(name, [request("a")], [row("a", body={"choices": choices})], []))
    out.append(case("length_choice", [request("a")], [row("a", body={"choices": [{"finish_reason": "length"}]})], []))
    out.append(case("content_filter_choice", [request("a")], [row("a", body={"choices": [{"finish_reason": "content_filter"}]})], []))
    out.append(case("message_refusal", [request("a")], [row("a", body={"choices": [{"message": {"refusal": "private"}}]})], []))
    out.append(case("empty_output", [request("a")], [row("a", body={"output": []})], []))
    out.append(case("invalid_output_item", [request("a")], [row("a", body={"output": [3]})], []))
    out.append(case("output_item_incomplete", [request("a")], [row("a", body={"output": [{"status": "in_progress"}]})], []))
    out.append(case("output_part_refusal", [request("a")], [row("a", body={"output": [{"content": [{"type": "refusal"}]}]})], []))
    out.append(case("unexpected_success_in_errors", [request("a")], [], [row("a")]))
    out.append(case("deep_utf8_bytes", jsonl([request("深"), request("é")], ensure_ascii=False),
                    jsonl([row("é"), row("深")], ensure_ascii=False), []))
    # A scoring job and a chat job may reuse every ID.
    score = row("a", body={"object": "list", "data": [{"object": "score"}]})
    vector = row("a", body={"object": "list", "data": [{"object": "embedding"}]})
    for path, reply in [
        ("/v1/chat/completions", score), ("/score", score), ("/v1/score", vector),
        ("/v1/embeddings", vector), ("/v1/completions", row("a", body={"object": "response"})),
        ("/v1/responses", row("a", body={"object": "text_completion"})),
        ("/v1/responses", row("a", body={"object": "list", "data": [
            {"object": "score"}, {"object": "embedding"}]})),
        ("/custom", score),
    ]:
        out.append(case(f"operation_{len(out)}", [dict(request("a"), url=path)], [reply]))
    req = [request("a"), request("b")]
    err = row("b", error_marker=True)
    out.extend([
        case("errors_only_partial", req, None, [err]),
        case("errors_only_reordered", req, None, [err, row("a", status=429)]),
        case("errors_only_success", req, None, [row("a")]),
        case("errors_only_foreign", req, None, [row("c", error_marker=True)]),
        case("errors_only_duplicate", req, None, [err, err]),
        case("errors_only_empty", req, None, []),
        case("errors_only_invalid", req, None, b"invalid"),
    ])
    return out


def load_reconciler():
    spec = importlib.util.spec_from_file_location("batch_reconcile", CLI_MODULE)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"missing reconciler: {CLI_MODULE}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def python_result(module, item):
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        req = d / "requests.jsonl"
        out = d / "output.jsonl"
        err = d / "errors.jsonl"
        index = d / "index.jsonl"
        req.write_bytes(item["requests"])
        if item["output"] is not None:
            out.write_bytes(item["output"])
        else:
            out = None
        if item["errors"] is not None:
            err.write_bytes(item["errors"])
        args = type("Args", (), {"requests": req, "output": out,
                                 "errors": err if item["errors"] is not None else None,
                                 "ordered": None, "review": None, "index": index})()
        try:
            report, code = module.reconcile(args)
        except module.Invalid as exc:
            report, code = exc.info, 2
        indexed = []
        if index.exists():
            indexed = [json.loads(line) for line in index.read_bytes().splitlines()]
        return report, indexed, code


NODE_RUNNER = r'''
const fs = require('fs');
const vm = require('vm');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const html = fs.readFileSync(input.html, 'utf8');
const match = html.match(/<script\s+id=["']receipt-core["'][^>]*>([\s\S]*?)<\/script>/i);
if (!match) throw new Error('receipt-core script not found');
const sandbox = { console, TextEncoder, TextDecoder, Uint8Array, ArrayBuffer };
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(match[1], sandbox, { filename: input.html + '#receipt-core' });
const api = sandbox.BatchReceipts || sandbox.globalThis.BatchReceipts;
if (!api || typeof api.reconcile !== 'function') throw new Error('BatchReceipts.reconcile missing');
const bytes = (x) => Uint8Array.from(Buffer.from(x, 'base64'));
const results = input.files.map(files => {
  const args = { requests: bytes(files.requests) };
  if (files.output !== null) args.output = bytes(files.output);
  if (files.errors !== null) args.errors = bytes(files.errors);
  return api.reconcile(args);
});
process.stdout.write(JSON.stringify(results));
'''


class BrowserReceipts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = load_reconciler()
        cls.all_cases = cases()

    def test_case_matrix_has_meaningful_coverage(self):
        self.assertGreaterEqual(len(self.all_cases), 25)
        names = {x["name"] for x in self.all_cases}
        for required in ("reordered_normal", "unicode_and_spaces", "duplicate_request",
                         "cross_file_duplicate", "invalid_request_utf8", "numeric_id",
                         "unexpected_success_in_errors", "deep_utf8_bytes", "errors_only_partial",
                         "errors_only_reordered", "errors_only_success", "errors_only_empty"):
            self.assertIn(required, names)

    def test_strays_keep_file_order_and_block_export(self):
        by_name = {item["name"]: item for item in self.all_cases}
        for name, first, omitted in [
            ("late_stray", [("output", 2), ("errors", 1)], 8),
            ("many_strays", [("output", n) for n in range(1, 25)], 34),
            ("late_errors_only", [("errors", 1)], 7),
        ]:
            with self.subTest(name=name):
                report, index, code = python_result(self.module, by_name[name])
                self.assertEqual(code, 1)
                self.assertFalse(index)
                self.assertEqual(report["status"], "conflict")
                self.assertEqual(len(report["issues"]), 24)
                self.assertEqual(report["issues_omitted"], omitted)
                self.assertEqual(report["issues"][:len(first)], [
                    {"reason": "unexpected", "source": src, "line": line}
                    for src, line in first
                ])

    def test_python_index_contract_and_secrecy(self):
        for item in self.all_cases:
            report, indexed, code = python_result(self.module, item)
            self.assertIn(code, (0, 1, 2), item["name"])
            blob = json.dumps({"report": report, "index": indexed}, ensure_ascii=False)
            self.assertNotIn("private", blob, item["name"])
            if code == 2 or report.get("status") == "conflict":
                self.assertEqual(indexed, [], item["name"])
            else:
                self.assertEqual(len(indexed), report.get("request_ids"), item["name"])

    def test_browser_core_matches_python_index(self):
        if shutil.which("node") is None:
            self.skipTest("node is unavailable; browser VM contract not run")
        self.assertTrue(RECEIPTS_HTML.is_file())
        files = [
            {k: base64.b64encode(item[k]).decode("ascii") if item[k] is not None else None
             for k in ("requests", "output", "errors")}
            for item in self.all_cases
        ]
        payload = {"html": str(RECEIPTS_HTML), "files": files}
        proc = subprocess.run(["node", "-e", NODE_RUNNER], input=json.dumps(payload),
                              text=True, capture_output=True, timeout=10)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        results = json.loads(proc.stdout)
        self.assertEqual(len(results), len(self.all_cases))
        self.assertNotIn("private", proc.stdout)
        for item, got in zip(self.all_cases, results):
            expected_report, expected_index, expected_code = python_result(self.module, item)
            self.assertEqual(got.get("report"), expected_report, item["name"])
            self.assertEqual(got.get("index"), expected_index, item["name"])
            self.assertEqual(got.get("code"), expected_code, item["name"])


if __name__ == "__main__":
    unittest.main()
