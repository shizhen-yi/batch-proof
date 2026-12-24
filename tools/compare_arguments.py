#!/usr/bin/env python3
"""Compare ordered evaluation arguments by a stable sample ID.

The checker reads two local JSONL files and never prints prompts, arguments,
hashes, or other record payloads.  It is intended for offline evaluation
artifacts, where equal IDs and prompt hashes can still hide a changed
continuation or argument list.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Iterator


class Invalid(Exception):
    def __init__(self, code: str, source: str, line: int | None = None):
        self.info = {"error": code, "source": source}
        if line is not None:
            self.info["line"] = line


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _constant(_value: str) -> None:
    raise ValueError("non-standard JSON constant")


def _path(row: dict[str, Any], path: str, source: str, line: int) -> Any:
    value: Any = row
    for part in path.split("."):
        if not part or not isinstance(value, dict) or part not in value:
            raise Invalid("missing_field", source, line)
        value = value[part]
    return value


def records(path: Path, source: str, id_path: str, args_path: str,
            hash_path: str | None) -> Iterator[tuple[str, int, Any, Any, bool]]:
    try:
        stream = path.open("rb")
    except OSError:
        raise Invalid("read_failed", source) from None
    with stream:
        for line, raw in enumerate(stream, 1):
            try:
                row = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs,
                                 parse_constant=_constant)
            except (UnicodeDecodeError, ValueError, RecursionError):
                raise Invalid("invalid_json", source, line) from None
            if not isinstance(row, dict):
                raise Invalid("invalid_record", source, line)
            key = _path(row, id_path, source, line)
            if not isinstance(key, str) or not key.strip():
                raise Invalid("invalid_id", source, line)
            arguments = _path(row, args_path, source, line)
            if not isinstance(arguments, list):
                raise Invalid("invalid_arguments", source, line)
            digest = _path(row, hash_path, source, line) if hash_path else None
            yield key, line, arguments, digest, bool(hash_path)


def compare(expected_path: Path, candidate_path: Path, *, id_path: str,
            args_path: str, hash_path: str | None) -> tuple[dict[str, Any], int]:
    counts: Counter[str] = Counter()
    issues: list[dict[str, Any]] = []

    def issue(reason: str, source: str, line: int, first: dict[str, Any] | None = None,
              **extra: Any) -> None:
        counts[reason] += 1
        if len(issues) < 24:
            item: dict[str, Any] = {"reason": reason, "source": source, "line": line}
            if first is not None:
                item["first"] = first
            item.update(extra)
            issues.append(item)

    expected: dict[str, tuple[int, Any, Any]] = {}
    expected_rows = 0
    for key, line, arguments, digest, _ in records(expected_path, "expected", id_path,
                                                    args_path, hash_path):
        expected_rows = line
        if key in expected:
            issue("duplicate_id", "expected", line,
                  {"source": "expected", "line": expected[key][0]})
        else:
            expected[key] = (line, arguments, digest)

    candidate: dict[str, tuple[int, Any, Any]] = {}
    candidate_rows = 0
    for key, line, arguments, digest, _ in records(candidate_path, "candidate", id_path,
                                                    args_path, hash_path):
        candidate_rows = line
        if key in candidate:
            issue("duplicate_id", "candidate", line,
                  {"source": "candidate", "line": candidate[key][0]})
            continue
        candidate[key] = (line, arguments, digest)

    matched = 0
    for key, (line, arguments, digest) in expected.items():
        if key not in candidate:
            issue("missing_id", "expected", line)
            continue
        candidate_line, candidate_arguments, candidate_digest = candidate.pop(key)
        matched += 1
        if arguments != candidate_arguments:
            same_hash = bool(hash_path and digest == candidate_digest)
            issue("arguments_mismatch", "candidate", candidate_line,
                  {"source": "expected", "line": line},
                  prompt_hash_equal=same_hash)
    for line, _, _ in candidate.values():
        issue("unexpected_id", "candidate", line)

    status = "aligned" if not counts else ("conflict" if any(
        reason in {"duplicate_id", "unexpected_id", "missing_id"}
        for reason in counts) else "review")
    report = {
        "scope": "arguments",
        "status": status,
        "expected_rows": expected_rows,
        "candidate_rows": candidate_rows,
        "matched": matched,
        "counts": dict(counts),
        "issues": issues,
        "issues_omitted": sum(counts.values()) - len(issues),
    }
    return report, 0 if status == "aligned" else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("expected", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--id-path", default="doc.sample_id",
                        help="dot path to the stable sample ID (default: doc.sample_id)")
    parser.add_argument("--arguments-path", default="arguments",
                        help="dot path to the ordered argument list (default: arguments)")
    parser.add_argument("--hash-path", default="prompt_hash",
                        help="dot path used only to report equal hashes (default: prompt_hash)")
    parser.add_argument("--no-hash", action="store_true",
                        help="do not read a prompt hash field")
    args = parser.parse_args(argv)
    try:
        report, code = compare(args.expected, args.candidate, id_path=args.id_path,
                               args_path=args.arguments_path,
                               hash_path=None if args.no_hash else args.hash_path)
    except Invalid as exc:
        print(json.dumps(exc.info, ensure_ascii=False, separators=(",", ":")))
        return 2
    print(json.dumps(report, ensure_ascii=False, separators=(",", ":")))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
