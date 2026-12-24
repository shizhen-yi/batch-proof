"""Offline tests for stable-ID argument comparison."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CLI = Path(__file__).resolve().parents[1] / "tools" / "compare_arguments.py"


def encode(rows):
    return b"".join(json.dumps(row, ensure_ascii=False).encode() + b"\n" for row in rows)


def row(key, args, digest="hash"):
    return {"doc": {"sample_id": key}, "prompt_hash": digest, "arguments": args}


class CompareArgumentsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def run_case(self, expected, candidate, *extra):
        (self.root / "expected.jsonl").write_bytes(expected)
        (self.root / "candidate.jsonl").write_bytes(candidate)
        proc = subprocess.run(
            [sys.executable, "-I", "-B", str(CLI), "expected.jsonl", "candidate.jsonl", *extra],
            cwd=self.root, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(proc.stderr, "")
        return proc.returncode, json.loads(proc.stdout)

    def test_same_id_and_hash_still_catches_leading_space(self):
        code, report = self.run_case(
            encode([row("a", ["A", " B"])]),
            encode([row("a", ["A", "B"])]),
        )
        self.assertEqual(code, 1)
        self.assertEqual(report["status"], "review")
        self.assertEqual(report["counts"], {"arguments_mismatch": 1})
        self.assertTrue(report["issues"][0]["prompt_hash_equal"])
        self.assertEqual(report["hash_equal_arguments_mismatch"], 1)
        self.assertNotIn(" B", json.dumps(report))

    def test_reordered_rows_align_and_equal_arguments_pass(self):
        code, report = self.run_case(
            encode([row("a", [1, 2]), row("b", [3, {"x": True}])]),
            encode([row("b", [3, {"x": True}]), row("a", [1, 2])]),
        )
        self.assertEqual((code, report["status"], report["matched"]), (0, "aligned", 2))

    def test_missing_unexpected_and_duplicates_are_conflict(self):
        code, report = self.run_case(
            encode([row("a", ["x"]), row("a", ["x"]), row("b", ["x"])]),
            encode([row("a", ["x"]), row("extra", ["x"])]),
        )
        self.assertEqual(code, 1)
        self.assertEqual(report["status"], "conflict")
        self.assertEqual(report["counts"], {"duplicate_id": 1, "missing_id": 1,
                                             "unexpected_id": 1})

    def test_invalid_json_and_missing_fields_are_input_errors(self):
        code, report = self.run_case(b'{"doc": {"sample_id": "a"}, "prompt_hash": "h", "arguments": ["x"]}\n',
                                     b"not json\n")
        self.assertEqual((code, report), (2, {"error": "invalid_json", "source": "candidate",
                                              "line": 1}))

        code, report = self.run_case(b'{"doc": {"sample_id": "a"}, "prompt_hash": "h", "arguments": ["x"]}\n',
                                     b'{"doc": {}, "arguments": []}\n')
        self.assertEqual((code, report), (2, {"error": "missing_field", "source": "candidate",
                                              "line": 1}))

    def test_custom_paths_and_no_hash(self):
        expected = b'{"id":"x","parts":["one"]}\n'
        candidate = b'{"id":"x","parts":["one"]}\n'
        code, report = self.run_case(expected, candidate, "--id-path", "id",
                                     "--arguments-path", "parts", "--no-hash")
        self.assertEqual((code, report["status"]), (0, "aligned"))

    def test_no_record_payload_is_printed(self):
        code, report = self.run_case(
            encode([row("private-id", ["private prompt continuation"])]),
            encode([row("private-id", ["different private continuation"])]),
        )
        self.assertEqual(code, 1)
        output = json.dumps(report)
        self.assertNotIn("private-id", output)
        self.assertNotIn("private prompt", output)
        self.assertNotIn("different private", output)

    def test_lm_eval_sanitized_arguments_match_equivalent_list(self):
        sanitized = {"gen_args_0": {"arg_0": "ctx", "arg_1": " A"},
                     "gen_args_1": {"arg_0": "tail"}}
        code, report = self.run_case(
            encode([row("a", [["ctx", " A"], ["tail"]])]),
            encode([row("a", sanitized)]),
        )
        self.assertEqual((code, report["status"]), (0, "aligned"))

    def test_sanitized_indices_use_numeric_order_through_ten(self):
        values = [[str(i)] for i in range(11)]
        sanitized = {f"gen_args_{i}": {"arg_0": str(i)} for i in range(11)}
        code, report = self.run_case(encode([row("a", values)]), encode([row("a", sanitized)]))
        self.assertEqual((code, report["status"]), (0, "aligned"))

    def test_sanitized_arguments_require_contiguous_nonempty_indices(self):
        bad = {"gen_args_1": {"arg_0": "x"}}
        code, report = self.run_case(encode([row("a", ["x"])]), encode([row("a", bad)]))
        self.assertEqual((code, report), (2, {"error": "invalid_arguments", "source": "candidate", "line": 1}))

        bad = {"gen_args_0": {}}
        code, report = self.run_case(encode([row("a", ["x"])]), encode([row("a", bad)]))
        self.assertEqual(report["error"], "invalid_arguments")

    def test_noncanonical_index_is_a_sanitized_error(self):
        for name in ("gen_args_00", "gen_args_²", "gen_args_０"):
            bad = {name: {"arg_0": "private"}}
            code, report = self.run_case(encode([row("a", ["x"])]), encode([row("a", bad)]))
            self.assertEqual((code, report), (2, {"error": "invalid_arguments",
                                                  "source": "candidate", "line": 1}))

    def test_preview_limit_does_not_hide_the_mismatch_count(self):
        a = [row(str(n), [["context", " A"]]) for n in range(30)]
        b = [row(str(n), [["context", "A"]]) for n in reversed(range(30))]
        code, report = self.run_case(encode(a), encode(b))
        self.assertEqual(code, 1)
        self.assertEqual(report["hash_equal_arguments_mismatch"], 30)
        self.assertEqual(len(report["issues"]), 24)
        self.assertEqual(report["issues_omitted"], 6)
        self.assertEqual(report["issues"][0]["line"], 30)

    def test_empty_files_nonfinite_and_bool_number_are_not_aligned(self):
        code, report = self.run_case(b"", encode([row("a", [1])]))
        self.assertEqual((code, report), (2, {"error": "empty_file", "source": "expected"}))

        code, report = self.run_case(encode([row("a", [True])]), encode([row("a", [1])]))
        self.assertEqual((code, report["status"]), (1, "review"))

        code, report = self.run_case(encode([row("a", [1])]), encode([row("a", [1.0])]))
        self.assertEqual((code, report["status"]), (0, "aligned"))

        code, report = self.run_case(encode([row("a", [1])]), b'{"doc":{"sample_id":"a"},"arguments":[1e999],"prompt_hash":"h"}\n')
        self.assertEqual((code, report), (2, {"error": "invalid_json", "source": "candidate", "line": 1}))

    def test_invalid_hash_never_reports_equal_and_no_hash_omits_claim(self):
        expected = row("a", ["x"], {"bad": True})
        candidate = row("a", ["y"], ["bad"])
        code, report = self.run_case(encode([expected]), encode([candidate]))
        self.assertEqual(code, 1)
        self.assertFalse(report["issues"][0]["prompt_hash_equal"])
        self.assertEqual(report["hash_equal_arguments_mismatch"], 0)

        code, report = self.run_case(encode([{"id": "a", "parts": ["x"]}]),
                                     encode([{"id": "a", "parts": ["y"]}]),
                                     "--id-path", "id", "--arguments-path", "parts", "--no-hash")
        self.assertNotIn("prompt_hash_equal", report["issues"][0])
        self.assertEqual(report["hash_equal_arguments_mismatch"], 0)


if __name__ == "__main__":
    unittest.main()
