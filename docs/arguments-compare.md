# Compare ordered evaluation arguments

When two evaluation artifacts reuse stable sample IDs, matching IDs and prompt
hashes do not prove that the full arguments are the same. This local checker
aligns two JSONL files by a stable ID and compares the ordered `arguments` list
exactly. It does not call a model, upload data, or print record contents.

```sh
python3 -I -B tools/compare_arguments.py expected.jsonl candidate.jsonl
```

The default paths are `doc.sample_id`, `arguments`, and `prompt_hash`. Use
`--id-path`, `--arguments-path`, or `--hash-path` for another JSON object shape.
Use `--no-hash` when no prompt hash exists. The hash is diagnostic only. A
matching hash with a different ordered list is still `arguments_mismatch`.

Exit code 0 means every unique ID matched and every argument list was equal.
Exit code 1 means the files need review or contain missing, extra, duplicate,
or changed rows. Exit code 2 means an input file or record is invalid. The JSON
report includes only line numbers, counts, reasons, and whether the prompt hash
was equal. It never includes IDs, prompts, hashes, or argument values.

The included fixture deliberately changes a leading space in one argument while
keeping its prompt hash equal. Run it from the repository root:

```sh
python3 -I -B tools/compare_arguments.py \
  examples/arguments/expected.jsonl examples/arguments/candidate.jsonl
```

The result is `review` with one `arguments_mismatch`. For a real evaluation,
keep the two files local and decide whether the candidate artifact belongs to
the same run before grading it. This check compares recorded arguments. It does
not authenticate who produced the file or judge answer quality.

The default ID shape mirrors `lm-eval`'s logged rows, where the stable ID is
`doc.sample_id` and the ordered list is `arguments`. A row that uses a different
schema should name the paths explicitly instead of guessing a field.
