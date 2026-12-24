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
        self.assertNotIn(" B", json.dumps(report))

    def test_reordered_rows_align_and_equal_arguments_pass(self):
        code, report = self.run_case(
            encode([row("a", [1, 2]), row("b", [3, {"x": True}])]),
            encode([row("b", [3, {"x": True}]), row("a", [1, 2])]),
        )
        self.assertEqual((code, report["status"], report["matched"]), (0, "aligned", 2))

    def test_missing_unexpected_and_duplicates_are_conflict(self):
        code, report = self.run_case(
            encode([row("a", []), row("a", []), row("b", [])]),
            encode([row("a", []), row("extra", [])]),
        )
        self.assertEqual(code, 1)
        self.assertEqual(report["status"], "conflict")
        self.assertEqual(report["counts"], {"duplicate_id": 1, "missing_id": 1,
                                             "unexpected_id": 1})

    def test_invalid_json_and_missing_fields_are_input_errors(self):
        code, report = self.run_case(b'{"doc": {"sample_id": "a"}, "prompt_hash": "h", "arguments": []}\n',
                                     b"not json\n")
        self.assertEqual((code, report), (2, {"error": "invalid_json", "source": "candidate",
                                              "line": 1}))

        code, report = self.run_case(b'{"doc": {"sample_id": "a"}, "prompt_hash": "h", "arguments": []}\n',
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


if __name__ == "__main__":
    unittest.main()
