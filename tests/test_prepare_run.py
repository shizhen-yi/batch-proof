"""Black-box tests for creating one private, unsent batch per run."""
from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest


HERE = Path(__file__).resolve()
APP = HERE.parents[1]
CLI = APP / "tools" / "reconcile.py"
ID_RE = re.compile(r"^bp_[0-9a-f]{32}_[1-9][0-9]*$")


def run_cli(*args: str, cwd: Path):
    proc = subprocess.run(
        [sys.executable, "-I", "-B", str(CLI), *args],
        cwd=cwd,
        text=True,
        capture_output=True,
        timeout=10,
    )
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:  # make implementation failures readable
        raise AssertionError(f"stdout is not JSON: {proc.stdout!r}; stderr={proc.stderr!r}") from exc
    return proc.returncode, payload, proc.stderr


def parse_jsonl(data: bytes):
    return [json.loads(line) for line in data.splitlines() if line]


class PrepareRunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name: str, data: bytes) -> Path:
        path = self.root / name
        path.write_bytes(data)
        return path

    def prepare(self, source: Path, target: Path):
        return run_cli(str(source), "--prepare", str(target), cwd=self.root)

    def test_run_mixup_uses_fictional_rows_and_checks_its_own_exports(self):
        script = APP / "examples" / "receipts" / "run_mixup.py"
        proc = subprocess.run(
            [sys.executable, "-I", "-B", str(script), "--rows", "27"],
            cwd=self.root, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.splitlines(), [
            "Reused IDs + old output: 27 matched, 2 wrong answers",
            "Fresh IDs + old output: conflict, no export",
            "Fresh IDs + new output: 27 matched, 0 wrong answers",
            "New IDs on old answers: 27 matched, 2 wrong answers",
        ])
        self.assertEqual(list(self.root.iterdir()), [])

    def test_prepare_rejects_a_result_in_a_later_row(self):
        for status in ("succeeded", "errored", "canceled", "expired"):
            with self.subTest(status=status):
                record = {"custom_id": "b", "result": {"type": status, "message": "private"}}
                raw = b'{"custom_id":"a"}\n' + json.dumps(record).encode()
                source = self.write("requests.jsonl", raw)
                target = self.root / "new.jsonl"
                code, report, stderr = self.prepare(source, target)
                self.assertEqual((code, stderr), (2, ""))
                self.assertEqual(report, {"error": "receipt_in_requests", "source": "requests", "line": 2})
                self.assertEqual(source.read_bytes(), raw)
                self.assertFalse(target.exists())

    def test_prepare_preserves_order_bytes_and_only_top_level_id(self):
        # Includes a >2**53 integer, Chinese text, escaped string content,
        # nested custom_id, indentation, and a final line without '\n'.
        original = (
            b'{"custom_id":"first","n":90071992547409931234567890,"zh":"\xe4\xb8\xad\xe6\x96\x87"}\n'
            b'{ "custom_id" : "second\\\"id", "nested": {"custom_id":"do-not-change"}, "x": [1,2,3] }\n'
            b'{"\\u0063ustom_id":"escaped-key","keep":"\\u4e2d\\u6587"}'
        )
        source = self.write("requests.jsonl", original)
        target = self.root / "prepared.jsonl"
        code, report, stderr = self.prepare(source, target)
        self.assertEqual((code, stderr), (0, ""))
        self.assertEqual(report, {"scope": "unsent_requests", "status": "prepared", "written": 3})
        prepared = target.read_bytes()
        self.assertEqual(prepared.endswith(b"\n"), original.endswith(b"\n"))
        old_lines = original.splitlines(keepends=True)
        new_lines = prepared.splitlines(keepends=True)
        self.assertEqual(len(new_lines), len(old_lines))
        old_rows = parse_jsonl(original)
        new_rows = parse_jsonl(prepared)
        self.assertEqual(len(new_rows), 3)
        generated = []
        for line_no, (old_line, new_line, old, new) in enumerate(
            zip(old_lines, new_lines, old_rows, new_rows), 1
        ):
            self.assertEqual(new_line.endswith(b"\n"), old_line.endswith(b"\n"))
            # Replace only the exact old token in the known fixture. All other
            # bytes, including the spelling of the escaped key, must survive.
            token = json.dumps(old["custom_id"]).encode()
            replacement = json.dumps(new["custom_id"]).encode()
            self.assertEqual(new_line, old_line.replace(token, replacement, 1))
            self.assertIsInstance(new["custom_id"], str)
            self.assertRegex(new["custom_id"], ID_RE)
            self.assertTrue(new["custom_id"].endswith(f"_{line_no}"))
            generated.append(new["custom_id"])
        self.assertEqual(len(set(generated)), 3)
        self.assertEqual(len({key.rsplit("_", 1)[0] for key in generated}), 1)
        self.assertEqual(source.read_bytes(), original)
        if sys.platform != "win32":
            self.assertEqual(target.stat().st_mode & 0o077, 0)
        self.assertEqual(new_rows[1]["nested"]["custom_id"], "do-not-change")
        self.assertEqual(new_rows[0]["n"], 90071992547409931234567890)

    def test_two_preparations_do_not_cross_align_but_each_aligns_with_its_own_receipts(self):
        source = self.write(
            "requests.jsonl",
            b'{"custom_id":"a","body":{"prompt":"one"}}\n{"custom_id":"b"}\n',
        )
        first, second = self.root / "first.jsonl", self.root / "second.jsonl"
        self.assertEqual(self.prepare(source, first)[0], 0)
        self.assertEqual(self.prepare(source, second)[0], 0)
        first_rows = parse_jsonl(first.read_bytes())
        second_rows = parse_jsonl(second.read_bytes())
        self.assertNotEqual(
            [r["custom_id"] for r in first_rows], [r["custom_id"] for r in second_rows]
        )

        for own, other in ((first, second), (second, first)):
            rows = reversed(parse_jsonl(own.read_bytes()))
            receipts = self.write("receipts.jsonl", b"".join(
                (json.dumps({"custom_id": row["custom_id"],
                             "response": {"status_code": 200, "body": {"ok": True}}}) + "\n").encode()
                for row in rows
            ))
            index = self.root / (own.name + ".index")
            code, report, _ = run_cli(str(own), str(receipts), "--index", str(index), cwd=self.root)
            self.assertEqual((code, report["status"]), (0, "aligned"))
            self.assertEqual([r["receipt_line"] for r in parse_jsonl(index.read_bytes())], [2, 1])
            bad = self.root / "bad.index"
            code, report, _ = run_cli(str(other), str(receipts), "--index", str(bad), cwd=self.root)
            self.assertEqual((code, report["status"]), (1, "conflict"))
            self.assertEqual(report["counts"], {"unexpected": 2, "missing": 2})
            self.assertFalse(bad.exists())

    def test_check_rejects_moved_or_spliced_prepared_requests_even_when_all_ids_match(self):
        source = self.write("raw", b'{"custom_id":"clock"}\n{"custom_id":"lamp"}\n')
        a, b = self.root / "a", self.root / "b"
        for target in (a, b):
            self.assertEqual(self.prepare(source, target)[0], 0)
        first, second = parse_jsonl(a.read_bytes())
        foreign = parse_jsonl(b.read_bytes())[1]
        plain = {"custom_id": "lamp"}

        def encode(rows):
            return b"".join(json.dumps(item).encode() + b"\n" for item in rows)

        for rows, reason, line in [
            ([second, first], "prepared_line_mismatch", 1),
            ([first, foreign], "mixed_prepared_runs", 2),
            ([first, plain], "mixed_prepared_runs", 2),
            ([plain, second], "mixed_prepared_runs", 2),
        ]:
            requests = self.write("requests", encode(rows))
            output = self.write("output", encode([
                {"custom_id": row["custom_id"], "response": {"status_code": 200, "body": {"ok": True}}}
                for row in reversed(rows)
            ]))
            errors = self.write("errors", encode([{"custom_id": rows[0]["custom_id"], "error": {}}]))
            for args in (["output", "--index"], ["output", "--ordered"],
                         ["errors", "--review"], ["--errors-only", "errors", "--index"]):
                with self.subTest(ids=reason, args=args, line=line):
                    dest = self.root / "export"
                    code, report, stderr = run_cli(str(requests), *args, str(dest), cwd=self.root)
                    self.assertEqual((code, stderr), (2, ""))
                    self.assertEqual(report, {"error": reason, "source": "requests", "line": line})
                    self.assertFalse(dest.exists())

    def test_check_only_reserves_the_exact_generated_id_format(self):
        ids = ["bp_archive_9", "bp_" + "a" * 32 + "_02", "bp_" + "a" * 32 + "_1\n"]
        requests = self.write("requests", b"".join(
            json.dumps({"custom_id": k}).encode() + b"\n" for k in ids))
        output = self.write("output", b"".join(
            json.dumps({"custom_id": k, "response": {"status_code": 200, "body": {"ok": True}}}).encode()
            + b"\n" for k in reversed(ids)))
        code, report, _ = run_cli(str(requests), str(output), cwd=self.root)
        self.assertEqual((code, report["matched"]), (0, 3))

    def test_nested_id_before_top_level_id_and_crlf(self):
        original = b' {"body":{"custom_id":"same"},"custom_id" : "same","n":3.00e+01} \r\n'
        source = self.write("requests.jsonl", original)
        out = self.root / "run.jsonl"
        self.assertEqual(self.prepare(source, out)[0], 0)
        key = json.loads(out.read_bytes())["custom_id"].encode()
        self.assertEqual(out.read_bytes(), original.replace(b' : "same"', b' : "' + key + b'"'))

    @unittest.skipUnless(sys.platform.startswith(("linux", "darwin")), "POSIX file size limit")
    def test_short_write_leaves_no_partial_job(self):
        source = self.write("in.jsonl", b'{"custom_id":"x","body":"' + b'a' * 18000 + b'"}\n')
        target = self.root / "out.jsonl"
        launcher = (
            "import resource,runpy,sys; "
            "resource.setrlimit(resource.RLIMIT_FSIZE,(256,256)); "
            "sys.argv=sys.argv[1:]; runpy.run_path(sys.argv[0],run_name='__main__')"
        )
        proc = subprocess.run(
            [sys.executable, "-I", "-B", "-c", launcher, str(CLI), str(source),
             "--prepare", str(target)], cwd=self.root, capture_output=True, timeout=10,
        )
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(json.loads(proc.stdout)["error"], "prepare_write_failed")
        self.assertEqual(proc.stderr, b"")
        self.assertEqual(list(self.root.iterdir()), [source])

    def test_rejects_bad_inputs_and_never_creates_or_overwrites_target(self):
        cases = {
            "duplicate.jsonl": b'{"custom_id":"same"}\n{"custom_id":"same"}\n',
            "receipt.jsonl": b'{"custom_id":"a","response":{"status_code":200}}\n',
            "prepared-id.jsonl": b'{"custom_id":"bp_0123456789abcdef0123456789abcdef_1"}\n',
            "invalid.jsonl": b'{"custom_id":"a"}\nnot-json\n',
            "empty.jsonl": b"",
        }
        for name, data in cases.items():
            source = self.write(name, data)
            target = self.root / (name + ".out")
            code, report, _ = self.prepare(source, target)
            self.assertEqual(code, 2, name)
            self.assertFalse(target.exists(), name)
            self.assertNotIn(str(source), json.dumps(report), name)
            self.assertNotIn("same", json.dumps(report), name)

        source = self.write("valid.jsonl", b'{"custom_id":"a","x":1}\n')
        target = self.write("existing.jsonl", b"sentinel\n")
        code, report, _ = self.prepare(source, target)
        self.assertEqual(code, 2)
        self.assertEqual(target.read_bytes(), b"sentinel\n")
        self.assertNotIn("sentinel", json.dumps(report))

    def test_prepare_rejects_conflicting_cli_modes(self):
        source = self.write("requests.jsonl", b'{"custom_id":"a"}\n')
        target = self.root / "prepared.jsonl"
        output = self.write("output.jsonl", b"")
        for extra in [(str(output),), (str(output), str(output)), ("--index", "lines"),
                      ("--ordered", "ordered"), ("--review", "review")]:
            proc = subprocess.run(
                [sys.executable, "-I", "-B", str(CLI), str(source), "--prepare", str(target), *extra],
                cwd=self.root, text=True, capture_output=True, timeout=10,
            )
            self.assertEqual(proc.returncode, 2, extra)
            self.assertFalse(target.exists(), extra)


if __name__ == "__main__":
    unittest.main()
