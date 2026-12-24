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

Real `lm-eval` 0.4.13 sample logs sanitize the list before writing JSONL. For
example, `[["ctx", " A"], ["tail"]]` is saved in the following form.

```json
{"gen_args_0":{"arg_0":"ctx","arg_1":" A"},"gen_args_1":{"arg_0":"tail"}}
```

The checker accepts this form and compares it as the equivalent ordered list.
The `gen_args_N` and `arg_N` indexes must be contiguous from zero. Empty
objects and empty argument lists are rejected as invalid input. Non-finite
numbers such as `1e999` are also rejected. `bool` and numeric values are
compared as different JSON types.

Exit code 0 means every unique ID matched and every argument list was equal.
Exit code 1 means the files need review or contain missing, extra, duplicate,
or changed rows. Exit code 2 means an input file or record is invalid. The JSON
report includes only line numbers, counts, reasons, and whether the prompt hash
was equal. It never includes IDs, prompts, hashes, or argument values. The
`hash_equal_arguments_mismatch` field gives the total number of changed
argument lists whose two prompt hashes were nonblank strings and equal. With
`--no-hash`, the per-issue hash field is omitted for each mismatch.

The included fixture deliberately changes a leading space in one argument while
keeping its prompt hash equal. Run it from the repository root.

```sh
python3 -I -B tools/compare_arguments.py \
  examples/arguments/expected.jsonl examples/arguments/candidate.jsonl
```

The result is `review` with one `arguments_mismatch`. For a real evaluation,
keep the two files local and decide whether the candidate artifact belongs to
the same run before grading it. This check compares recorded arguments. It does
not authenticate who produced the file or judge answer quality.

The default ID must be a nonblank string. `matched` counts shared IDs, including
rows with different arguments. For each ID the first row is used for comparison.
Duplicate IDs always produce a conflict. Reports show up to 24 issues.

[Run the full 285-question comparison](replay-delimiter.md).

## 中文

按 `doc.sample_id` 对齐两份评测日志，保留参数顺序和每一个空格。上面的小样例有一处变化，预期退出码是 1。报告中 `matched` 只表示能按题号配对的数量。`hash_equal_arguments_mismatch` 表示提示词哈希相同、完整参数却不同的题数。没有哈希字段时可加 `--no-hash`，此时不检查哈希。请勿对外分享含有原始题目和回答的日志。
