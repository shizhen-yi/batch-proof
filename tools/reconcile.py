#!/usr/bin/env python3
"""Reconcile local OpenAI-style Batch JSONL by custom_id. No network or provider SDK."""
import argparse
import json
import os
import re
import tempfile
import uuid
from collections import Counter, namedtuple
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


def number_token(text):
    # JSON arrays decode as lists, so a tuple can only represent a number.
    # Keep its spelling. Floating point rounding and True == 1 can hide edits.
    return (text,)


def records(path, source, *, compare=False):
    """Parse strictly. Retain original bytes for lossless optional exports."""
    options = dict(parse_int=number_token, parse_float=number_token) if compare else {}
    try:
        with path.open("rb") as stream:
            for line, raw in enumerate(stream, 1):
                try:
                    row = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_keys,
                                     parse_constant=reject_constant, **options)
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
                if (source == "requests" or compare) and looks_like_receipt(row):
                    raise Invalid("receipt_in_requests", source, line)
                if compare and (not isinstance(row.get("body"), dict) or not row["body"]):
                    raise Invalid("invalid_request_body", source, line)
                yield key, line, row, raw
    except OSError:
        raise Invalid("read_failed", source) from None


def compare_draft(approved, draft):
    """Compare two explicit selections before re-keying. Never infer which rows to retry."""
    original, seen = {}, {}
    counts, issues = Counter(), []

    def note(reason, source, line, first=None):
        counts[reason] += 1
        if len(issues) < 24:
            issue = dict(reason=reason, source=source, line=line)
            if first:
                issue["first"] = first
            issues.append(issue)

    approved_rows = draft_rows = 0
    for key, approved_rows, row, _ in records(approved, "approved", compare=True):
        if key in original:
            note("duplicate_id", "approved", approved_rows,
                 dict(source="approved", line=original[key][0]))
        else:
            original[key] = (approved_rows, row)
    if not approved_rows:
        raise Invalid("empty_requests", "approved")

    for key, draft_rows, row, _ in records(draft, "draft", compare=True):
        if key in seen:
            note("duplicate_id", "draft", draft_rows, dict(source="draft", line=seen[key]))
            continue
        seen[key] = draft_rows
        if key not in original:
            note("unexpected_id", "draft", draft_rows)
            continue
        line, expected = original.pop(key)
        try:
            changed = row != expected
        except RecursionError:
            raise Invalid("comparison_too_deep", "draft", draft_rows) from None
        if changed:
            note("request_changed", "draft", draft_rows, dict(source="approved", line=line))
    if not draft_rows:
        raise Invalid("empty_requests", "draft")
    for line, _ in original.values():
        note("missing_from_draft", "approved", line)
    return {"scope": "draft_only", "status": "different" if counts else "unchanged",
            "approved_rows": approved_rows, "draft_rows": draft_rows, "written": 0,
            "issues": issues, "counts": dict(counts),
            "issues_omitted": sum(counts.values()) - len(issues)}, int(bool(counts))


# Compare explicit operation tags only. Do not infer a job from the model,
# an ID prefix, or field names inside a prompt or generated content.
_Request = namedtuple("_Request", "line raw expected")
_OPERATIONS = {
    "/v1/chat/completions": "chat.completion",
    "/v1/completions": "text_completion",
    "/v1/responses": "response",
    "/v1/embeddings": "embedding",
    "/v1/score": "score",
    "/score": "score",
}


def output_operation(body):
    tag = body.get("object")
    if tag in ("chat.completion", "text_completion", "response"):
        return tag
    data = body.get("data")
    if tag != "list" or not isinstance(data, list) or not data or not isinstance(data[0], dict):
        return None
    kind = data[0].get("object")
    if kind in ("embedding", "score") and all(
            isinstance(item, dict) and item.get("object") == kind for item in data):
        return kind
    return None


def receipt(row, source, line, expected):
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
    if expected:
        actual = output_operation(body)
        if actual and actual != expected:
            return "operation_mismatch"
    if body.get("status", "completed") != "completed" or body.get("incomplete_details"):
        return "incomplete"
    if body.get("refusal"):
        return "refusal"
    # A null finish on a saved choice merits review. Prefer any more
    # specific diagnostic, even one from a later choice.
    null_finish = False
    if "choices" in body:
        choices = body["choices"]
        if not isinstance(choices, list) or not choices:
            return "empty_choices"
        for choice in choices:
            if not isinstance(choice, dict):
                return "invalid_choice"
            reason = choice.get("finish_reason")
            if "finish_reason" in choice and reason is None:
                null_finish = True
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
    return "null_finish_reason" if null_finish else "received"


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
    for key, req in requests.items():
        source, number, status, _ = results.get(key, (None, None, "missing", None))
        row = {"request_line": req.line, "receipt_source": source,
               "receipt_line": number, "status": status}
        yield json.dumps(row, separators=(",", ":")).encode("ascii")


def reconcile(args):
    requests, results = {}, {}
    ambiguous = set()
    counts = Counter()
    unexpected_notes = []
    other_notes = []

    # Keep the diagnostics bounded, but make provenance failures visible even
    # when the first 24 notes are ordinary duplicates or missing rows. Only
    # unexpected IDs are promoted; every other diagnostic keeps encounter
    # order. The report never includes IDs or payloads, only source/line
    # pointers.

    def note(kind, source, line, first=None):
        counts[kind] += 1
        entry = dict(reason=kind, source=source, line=line)
        if first:
            entry["first"] = dict(source=first[0], line=first[1])
        bucket = unexpected_notes if kind == "unexpected" else other_notes
        if len(bucket) < 24:
            bucket.append(entry)

    # A prepared request line is also a pointer into the untouched source.
    # Only receipts can be shuffled freely. Ordinary IDs have no such contract.
    prepared_run = None
    for key, line, row, raw in records(args.requests, "requests"):
        if key in requests:
            note("duplicate_request", "requests", line, ("requests", requests[key].line))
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
        url = row.get("url")
        expected = _OPERATIONS.get(url) if isinstance(url, str) else None
        requests[key] = _Request(line, raw if args.review else None, expected)
    if not requests:
        raise Invalid("empty_requests", "requests")

    for source, path in [("output", args.output), ("errors", args.errors)]:
        if path is None:
            continue
        for key, line, row, raw in records(path, source):
            request = requests.get(key)
            reason = receipt(row, source, line, request.expected if request else None)
            if request is None:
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
    for key, (line, raw, _) in requests.items():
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

    conflicts = bool(ambiguous or counts["unexpected"] or counts["unexpected_success_in_errors"]
                     or counts["operation_mismatch"])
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

    notes = (unexpected_notes + other_notes)[:24]
    report = {"scope": "receipts_only",
              "status": "aligned" if clean else "conflict" if conflicts else "review",
              "request_ids": len(requests), "receipt_ids": len(results),
              "matched": matched, "ambiguous_ids": len(ambiguous),
              "review_rows": len(review), "written": written, "counts": dict(counts),
              "issues": notes,
              "issues_omitted": sum(counts.values()) - len(notes)}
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
    group.add_argument("--compare-draft", type=Path, action="append", metavar="DRAFT",
                       help="Compare manually selected requests with an unsent retry draft "
                            "by exact ID, before changing IDs. Reads two files, writes nothing.")
    group.add_argument("--ordered", type=Path, help="Write aligned responses in request order")
    group.add_argument("--review", type=Path, help="Write original requests needing manual review")
    group.add_argument("--index", type=Path,
                       help="Map request lines to receipt lines and status without IDs or content")
    group.add_argument("--prepare", type=Path, metavar="NEW_FILE",
                       help="Write a new file with run-specific IDs before submission. "
                            "Includes original prompts. Never use on an existing job.")
    args = parser.parse_args()
    if args.compare_draft:
        if len(args.compare_draft) != 1 or args.errors_only or args.output or args.errors:
            parser.error("--compare-draft takes only the selected requests and one draft")
    elif args.errors_only:
        if (len(args.errors_only) != 1 or args.output or args.errors or
                args.prepare or args.review or args.ordered):
            parser.error("--errors-only expects one error file and supports only --index")
        args.errors = args.errors_only[0]
    elif args.prepare and args.output:
        parser.error("--prepare takes only the original unsent requests and a new destination")
    elif not args.prepare and not args.output:
        parser.error("provide output, --errors-only FILE, --compare-draft DRAFT or --prepare")
    try:
        if args.compare_draft:
            report, code = compare_draft(args.requests, args.compare_draft[0])
        elif args.prepare:
            report, code = prepare(args.requests, args.prepare)
        else:
            report, code = reconcile(args)
    except Invalid as exc:
        report, code = exc.info, 2
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
