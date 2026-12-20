#!/usr/bin/env python3
"""Reconcile local OpenAI-style Batch JSONL by custom_id. No network or provider SDK."""
import argparse
import json
import os
import re
import tempfile
import uuid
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


def looks_like_receipt(row):
    # A result envelope can share every custom_id with an unrelated job.
    # Only inspect the outer record. A prompt or metadata may say "result".
    result = row.get("result")
    return "response" in row or "error" in row or (
        isinstance(result, dict)
        and result.get("type") in ("succeeded", "errored", "canceled", "expired")
    )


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
                if source == "requests" and looks_like_receipt(row):
                    raise Invalid("receipt_in_requests", source, line)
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


# The rest of the request must survive byte for byte. Re-serializing a
# decoded row would change whitespace, escaping and some numeric values.
_DECODER = json.JSONDecoder()
_PREPARED_ID = re.compile(r"bp_([a-f0-9]{32})_([1-9][0-9]*)")


def replace_id(raw, new_id):
    """Locate just the top-level string token in an already validated row."""
    text = raw.decode("utf-8")

    def skip(pos):
        while pos < len(text) and text[pos] in " \t\r\n":
            pos += 1
        return pos

    pos = skip(0) + 1  # opening brace
    while pos < len(text):
        key, end = _DECODER.raw_decode(text, skip(pos))
        start = skip(skip(end) + 1)  # colon
        _, end = _DECODER.raw_decode(text, start)
        if key == "custom_id":
            return (text[:start] + json.dumps(new_id) + text[end:]).encode("utf-8")
        pos = skip(end) + 1  # comma before the next key
    raise AssertionError("Validated request is missing custom_id")


def prepare(requests, destination):
    """Make a fresh private file for one future job. Never submit it."""
    run_id = uuid.uuid4().hex
    seen = set()
    rows = []
    for key, line, row, raw in records(requests, "requests"):
        if _PREPARED_ID.fullmatch(key):
            raise Invalid("already_prepared", "requests", line)
        if key in seen:
            raise Invalid("duplicate_request", "requests", line)
        seen.add(key)
        rows.append(replace_id(raw, f"bp_{run_id}_{line}"))
    if not rows:
        raise Invalid("empty_requests", "requests")
    publish_new(destination, rows, error="prepare_write_failed")
    return {"scope": "unsent_requests", "status": "prepared", "written": len(rows)}, 0


def publish_new(path, rows, *, error):
    """Publish a fully written file without exposing a partial destination."""
    try:
        # Avoid a potentially large write. The final link still arbitrates races.
        if os.path.lexists(path):
            raise Invalid("destination_exists", "destination")
        # Stage privately in the target directory. A hard link publishes the
        # closed file in one step and never replaces a competing destination.
        with tempfile.TemporaryDirectory(dir=path.parent, prefix=".batch-proof-") as work:
            staged = Path(work) / "rows"
            with open(staged, "xb", opener=lambda p, flags: os.open(p, flags, 0o600)) as out:
                out.writelines(rows)
                out.flush()
                os.fsync(out.fileno())
            os.link(staged, path)
    except FileExistsError:
        raise Invalid("destination_exists", "destination") from None
    except OSError:
        raise Invalid(error, "destination") from None


def new_file(path, rows):
    # Exported JSONL needs a newline per row. Prepared jobs preserve the
    # original file ending instead, so keep this outside publish_new().
    lines = (raw if raw.endswith(b"\n") else raw + b"\n" for raw in rows)
    publish_new(path, lines, error="export_write_failed")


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

    # A prepared request line is also a pointer into the untouched source.
    # Only receipts can be shuffled freely. Ordinary IDs have no such contract.
    prepared_run = None
    for key, line, row, raw in records(args.requests, "requests"):
        if key in requests:
            note("duplicate_request", "requests", line, ("requests", requests[key][0]))
            ambiguous.add(key)
            continue
        prepared = _PREPARED_ID.fullmatch(key)
        run = prepared.group(1) if prepared else None
        if line == 1:
            prepared_run = run
        elif run != prepared_run:
            raise Invalid("mixed_prepared_runs", "requests", line)
        if prepared and prepared.group(2) != str(line):
            raise Invalid("prepared_line_mismatch", "requests", line)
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

    errors_only = args.output is None and args.errors is not None
    if errors_only and not results:
        raise Invalid("empty_errors", "errors")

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
    if errors_only:
        report["errors_only"] = True
    return report, int(not clean)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="All file outputs need a private directory with hard link support. "
               "An interrupted run can leave a .batch-proof- temporary directory.",
    )
    parser.add_argument("requests", type=Path)
    parser.add_argument("output", nargs="?", type=Path)
    parser.add_argument("errors", nargs="?", type=Path)
    parser.add_argument("--errors-only", type=Path, action="append", metavar="FILE",
                        help="Check requests against just the error file. Missing lines may "
                             "have output elsewhere. Use alone or with --index.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--ordered", type=Path, help="Write aligned responses in request order")
    group.add_argument("--review", type=Path, help="Write original requests needing manual review")
    group.add_argument("--index", type=Path,
                       help="Map request lines to receipt lines and status without IDs or content")
    group.add_argument("--prepare", type=Path, metavar="NEW_FILE",
                       help="Write a new file with run-specific IDs before submission. "
                            "Includes original prompts. Never use on an existing job.")
    args = parser.parse_args()
    if args.errors_only:
        if (len(args.errors_only) != 1 or args.output or args.errors or
                args.prepare or args.review or args.ordered):
            parser.error("--errors-only expects one error file and supports only --index")
        args.errors = args.errors_only[0]
    elif args.prepare and args.output:
        parser.error("--prepare takes only the original unsent requests and a new destination")
    elif not args.prepare and not args.output:
        parser.error("provide output, --errors-only FILE or --prepare for unsent requests")
    try:
        if args.prepare:
            report, code = prepare(args.requests, args.prepare)
        else:
            report, code = reconcile(args)
    except Invalid as exc:
        report, code = exc.info, 2
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
