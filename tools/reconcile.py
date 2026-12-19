#!/usr/bin/env python3
"""Reconcile local OpenAI-style Batch JSONL by custom_id. No network or provider SDK."""
import argparse
import json
import os
from collections import Counter
from pathlib import Path
import sys


class Invalid(Exception):
    def __init__(self, code, source, line=None):
        self.info = {"error": code, "source": source, "line": line}


def unique_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError()
        obj[key] = value
    return obj


def reject_constant(_value):
    raise ValueError()


def records(path, source):
    """Parse strictly. Retain original bytes for lossless optional exports."""
    try:
        with path.open("rb") as stream:
            for line, raw in enumerate(stream, 1):
                try:
                    row = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_keys,
                                     parse_constant=reject_constant)
                except (ValueError, RecursionError):
                    raise Invalid("invalid_json", source, line) from None
                if not isinstance(row, dict):
                    raise Invalid("invalid_record", source, line)
                key = row.get("custom_id")
                if not isinstance(key, str) or not key.strip():
                    raise Invalid("invalid_id", source, line)
                try:
                    key.encode("utf-8")
                except UnicodeError:
                    raise Invalid("invalid_id", source, line) from None
                yield key, line, row, raw
    except OSError:
        raise Invalid("read_failed", source) from None


def receipt(row, source, line):
    """Classify explicit transport and completion signals, never infer quality."""
    response = row.get("response")
    if row.get("error") is not None:
        return "error"
    if not isinstance(response, dict) or type(response.get("status_code")) is not int:
        raise Invalid("invalid_response", source, line)
    if not 200 <= response["status_code"] < 300:
        return "http_failure"
    if source == "errors":
        return "unexpected_success_in_errors"
    body = response.get("body")
    if not isinstance(body, dict) or not body:
        return "empty_body"
    if body.get("error") is not None:
        return "error"
    if body.get("status", "completed") != "completed" or body.get("incomplete_details"):
        return "incomplete"
    if body.get("refusal"):
        return "refusal"
    if "choices" in body:
        choices = body["choices"]
        if not isinstance(choices, list) or not choices:
            return "empty_choices"
        for choice in choices:
            if not isinstance(choice, dict):
                return "invalid_choice"
            reason = choice.get("finish_reason")
            if reason in ("length", "content_filter"):
                return reason
            msg = choice.get("message")
            if isinstance(msg, dict) and msg.get("refusal"):
                return "refusal"
    if "output" in body:
        outputs = body["output"]
        if not isinstance(outputs, list) or not outputs:
            return "empty_output"
        for item in outputs:
            if not isinstance(item, dict):
                return "invalid_output"
            if item.get("status", "completed") != "completed":
                return "incomplete"
            parts = item.get("content", [])
            if isinstance(parts, list) and any(isinstance(part, dict) and
                    (part.get("type") == "refusal" or part.get("refusal")) for part in parts):
                return "refusal"
    return "received"


def new_file(path, rows):
    """Create a private file exclusively. Never replace an existing path."""
    try:
        with open(path, "xb", opener=lambda p, flags: os.open(p, flags, 0o600)) as out:
            for raw in rows:
                out.write(raw)
                if not raw.endswith(b"\n"):
                    out.write(b"\n")
    except FileExistsError:
        raise Invalid("destination_exists", "destination") from None
    except OSError:
        raise Invalid("write_failed_check_for_partial_file", "destination") from None


def index_rows(requests, results):
    """One line reference per request, without request IDs or payloads."""
    for key, (line, _) in requests.items():
        source, number, status, _ = results.get(key, (None, None, "missing", None))
        row = {"request_line": line, "receipt_source": source,
               "receipt_line": number, "status": status}
        yield json.dumps(row, separators=(",", ":")).encode("ascii")


def reconcile(args):
    requests, results = {}, {}
    ambiguous = set()
    counts = Counter()
    notes = []

    def note(kind, source, line, first=None):
        counts[kind] += 1
        if len(notes) < 24:
            entry = dict(reason=kind, source=source, line=line)
            if first:
                entry["first"] = dict(source=first[0], line=first[1])
            notes.append(entry)

    for key, line, row, raw in records(args.requests, "requests"):
        # Output and error files also have custom_id. Reusing one as the
        # request manifest could otherwise make a partial batch look complete.
        if "response" in row or "error" in row:
            raise Invalid("receipt_in_requests", "requests", line)
        if key in requests:
            note("duplicate_request", "requests", line, ("requests", requests[key][0]))
            ambiguous.add(key)
        else:
            requests[key] = (line, raw if args.review else None)
    if not requests:
        raise Invalid("empty_requests", "requests")

    for source, path in [("output", args.output), ("errors", args.errors)]:
        if path is None:
            continue
        for key, line, row, raw in records(path, source):
            reason = receipt(row, source, line)
            if key not in requests:
                note("unexpected", source, line)
            if key in results:
                first = results[key]
                note("duplicate_receipt" if first[0] == source else "cross_file_duplicate",
                     source, line, first)
                ambiguous.add(key)
            else:
                results[key] = (source, line, reason, raw if args.ordered else None)

    matched = 0
    review = []
    for key, (line, raw) in requests.items():
        if key in ambiguous:
            continue
        if key not in results:
            note("missing", "requests", line)
        else:
            source, number, reason, _ = results[key]
            if reason == "received":
                matched += 1
                continue
            note(reason, source, number, ("requests", line))
        review.append(raw)

    conflicts = bool(ambiguous or counts["unexpected"] or counts["unexpected_success_in_errors"])
    clean = not conflicts and not review
    written = 0
    if args.ordered and clean:
        new_file(args.ordered, (results[key][3] for key in requests))
        written = matched
    if args.review and review and not conflicts:
        new_file(args.review, review)
        written = len(review)

    if args.index and not conflicts:
        new_file(args.index, index_rows(requests, results))
        written = len(requests)

    report = {"scope": "receipts_only",
              "status": "aligned" if clean else "conflict" if conflicts else "review",
              "request_ids": len(requests), "receipt_ids": len(results),
              "matched": matched, "ambiguous_ids": len(ambiguous),
              "review_rows": len(review), "written": written, "counts": dict(counts),
              "issues": notes, "issues_omitted": sum(counts.values()) - len(notes)}
    return report, int(not clean)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("requests", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("errors", nargs="?", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--ordered", type=Path, help="Write aligned responses in request order")
    group.add_argument("--review", type=Path, help="Write original requests needing manual review")
    group.add_argument("--index", type=Path,
                       help="Map request lines to receipt lines and status without IDs or content")
    args = parser.parse_args()
    try:
        report, code = reconcile(args)
    except Invalid as exc:
        report, code = exc.info, 2
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
