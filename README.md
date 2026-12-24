# Batch Proof

[中文](README.zh-CN.md) · [10-second demo](#why-did-chat-return-two-scores) · [Check your own files](#your-files) · [Try two eval logs](https://shizhen-yi.github.io/shizhen-yi/batch-proof/space/) · [Python CLI](#python-cli) · [Check a source row](https://shizhen-yi.github.io/shizhen-yi/batch-proof/)

Match OpenAI Batch API results and errors to the original JSONL requests by `custom_id`, even when results arrive out of order. Batch Proof runs locally. Check answer quality separately.

## Four requests, one error. What happened to the other three?

**[Try the four fictional requests →](https://shizhen-yi.github.io/shizhen-yi/batch-proof/receipts.html?case=errors)** No account or API key needed.

Only request 2 appears in the error file. Open **Which request would you check next?** and pick a row. Select **Add sample output** and pick again. Did your choice change? [Share a row number and why](https://huggingface.co/spaces/zackshizhenyi/batch-proof/discussions/1) on Hugging Face. Replies are public. Stick to the sample.

**[Which file would you check first?](https://shizhen-yi.github.io/shizhen-yi/batch-proof/receipts.html?case=unexpected)** Requests 2 and 4 have no receipt, yet the error file contains an ID you never sent. Switch error files to see which request is still missing. [Get just the exceptions in SQLite](docs/datasette-exceptions.md).

**Wrong file, same score.** One simulated answer file scored 73/285 on both the English and French Global-MMLU dev sets. [Try the swap in your browser](https://zackshizhenyi-batch-proof.static.hf.space/?case=global-mmlu). Pick **Always B**, then **Use separate IDs for each job**. [Reproduce with the original IDs](docs/global-mmlu.md).

## Why did chat return two scores?

**[Watch the 10-second replay and try the swap](https://shizhen-yi.github.io/shizhen-yi/batch-proof/chat-or-scores.html)**. The sample files are ready in your browser. Keep `results.jsonl` and switch from `chat.jsonl` to `score.jsonl`. Watch the export button and the row numbers. [MP4 only](https://shizhen-yi.github.io/shizhen-yi/batch-proof/chat-or-scores.mp4)

[![Export blocked. Two chat requests were paired with two scores. Watch the 10-second file check.](docs/chat-or-scores.png)](https://shizhen-yi.github.io/shizhen-yi/batch-proof/chat-or-scores.html)

[Try the same output with two request files](examples/receipts/TRY.md#two-ids-match-but-both-replies-are-scores). [See which operation types are checked](docs/receipts.md#when-chat-requests-meet-scores).

## Your files

Download [`Batch-Receipts.html`](https://github.com/shizhen-yi/batch-proof/releases/latest) and open it offline. You can also [open the checker in your browser](https://shizhen-yi.github.io/shizhen-yi/batch-proof/receipts.html).

1. Start with the original requests (`input_file_id`). Add the output (`output_file_id`), errors (`error_file_id`) or both from that same job.
2. Only have the error file and requests? Leave Output blank and select **Check errors only**. Otherwise select **Check receipts**.
3. Preview the first four request lines. Save the full index for line numbers and statuses without IDs or content. Conflicts block export.

A missing receipt means the selected files have no match. Check the job status and file completeness before retrying. The browser accepts UTF-8 JSONL up to 8 MiB total, 20,000 lines per file and 96 nesting levels. For larger batches, use Python. [Inspect the sample files](examples/receipts/TRY.md#when-you-only-have-the-error-file).

[Two HTTP 200 responses both say “Paris”. Which needs a second look?](https://shizhen-yi.github.io/shizhen-yi/batch-proof/receipts.html?case=finish) Check the `finish_reason` on the saved response before scoring it.

## Python CLI

Use Python 3.9+ in the repository root or the extracted [`Batch-Receipts-CLI.zip`](https://github.com/shizhen-yi/batch-proof/releases/latest) folder containing `tools` and `examples`. No extra packages, network or API key needed.

The next two commands intentionally exit **1** (`review`). First check just the error file. The summary reports one error and three missing receipts.

```sh
python3 tools/reconcile.py examples/receipts/partial/requests.jsonl --errors-only examples/receipts/partial/errors.jsonl
```

### Request 2 failed. What happened to request 4?

Now include the output file. The summary lists up to 24 issues. Use `--index` to write every row. Choose a new filename in a private directory that supports hard links.

```sh
python3 tools/reconcile.py examples/receipts/partial/requests.jsonl examples/receipts/partial/output.jsonl examples/receipts/partial/errors.jsonl --index four-lines.jsonl
```

Compare `four-lines.jsonl` with the browser preview. The index omits file paths, IDs, prompts and replies.

| Request line | Receipt | Status |
| --- | --- | --- |
| 1 | Output line 2 | `received` |
| 2 | Errors line 1 | `error` |
| 3 | Output line 1 | `received` |
| 4 | None | `missing` |

[View the nightly QA notebook](examples/nightly-qa.ipynb) · [Open in Colab](https://colab.research.google.com/github/shizhen-yi/batch-proof/blob/main/examples/nightly-qa.ipynb). Ten OpenAI Cookbook requests, nine output rows and one error, all receipts simulated. Which ticket has no receipt? No API key needed.

### Check a retry draft before changing IDs

The same two IDs can hide a missing attachment. [Compare two fictional drafts](examples/receipts/TRY.md#did-the-retry-keep-the-attachment) against the original rows you chose. The local `--compare-draft` check points to the changed lines without printing their contents. You decide which requests belong in the retry.

### All 285 prompt hashes matched. Did the inputs?

Removing one leading space changed all 1,140 choices. **[Run Python on two fictional logs](https://shizhen-yi.github.io/shizhen-yi/batch-proof/space/)**. Try the defaults, then uncheck only **Remove the space before B**. The rows are still reversed. What changed in the report? Copy the result and add an observation in the original discussion.

[Replay all 285 questions](docs/replay-delimiter.md) or use the [local checker](docs/arguments-compare.md) below. The small fixture has one change and exits **1**.

```sh
python3 tools/compare_arguments.py examples/arguments/expected.jsonl examples/arguments/candidate.jsonl
```

## When the IDs match but the files are wrong

**Every ID matches. Why is a refund showing up as an invoice?** [Try the two-row example](https://shizhen-yi.github.io/shizhen-yi/batch-proof/receipts.html?case=prepared). The request lines were flipped after `--prepare`. Choose **Use the original example file**. The refund receipt still comes first, but the index now points to the right invoice. No upload or API key needed.

**Check which file you selected.** A row like `{"custom_id":"r1","result":{"type":"expired"}}` in Requests is a receipt. The browser points to its line and the CLI returns `receipt_in_requests`. Select the original requests for that job and check again. [See which rows are flagged](docs/receipts.md#check-files-with-python).

Two jobs that reuse IDs can look aligned even when you open the wrong results. Before a new submission, [prepare a fresh request file](docs/receipts.md#before-you-submit-a-new-job) with run-specific IDs. Keep it private. It contains the prompts. Leave submitted jobs unchanged.

[All 50,000 IDs matched. Why did the score drop to 90%?](docs/run-mixup.md) Reproduce a wrong-file join offline with Python. The four synthetic cases include one that still slips through with fresh IDs.

## Three requests, three receipts. Which one is missing?

**Use the [full repository](https://github.com/shizhen-yi/batch-proof) for the next two commands.** Their three-request fixtures are outside the CLI ZIP. Run from the repository root.

Your requests were `a, b, c`. The output contains `c, a`. The error file also contains `a`. If you keep the last result for each ID, you lose a conflict. If you count lines, you miss the gap.

```sh
python3 tools/reconcile.py examples/receipts/requests.jsonl examples/receipts/output.jsonl examples/receipts/errors.jsonl
```

Expect exit **1**, one `cross_file_duplicate` and one `missing`. Only `c` has an unambiguous response. The report points to the lines in each file and leaves out IDs, prompts and answers.

Try a complete batch returned out of order. This creates a new file with the original response lines in request order.

```sh
python3 tools/reconcile.py examples/receipts/requests.jsonl examples/receipts/complete.jsonl --ordered ordered.jsonl
```

For your own files, pass requests first, then output, then the error file if your batch has one. [Read the file format, review export and limits](docs/receipts.md). A receipt can match its ID and still contain a wrong answer.

[OpenAI Batch file format](https://developers.openai.com/api/docs/guides/batch) · [Try mixing receipts from two runs](examples/receipts/TRY.md)

## Check the answer against a source row

**The draft says 1886 for the field clock.** That value is real, but belongs to the signal lamp in the next row. First see why the source is wrong, then preview a correction that changes 1886 to 1884 while deliberately leaving the source ID wrong.

![The field clock and signal lamp are two different source rows](docs/source-trace-en.png)

**[Try the source trace in your browser →](https://shizhen-yi.github.io/shizhen-yi/batch-proof/#trace)** Choose **Show year-only correction** to see `SOURCE_MISMATCH` without changing your data. Then use **Retry E3**. The export stays locked until the text and source point to the same row.

## Try a one-row recovery

1. Open the fictional exhibition. Three of four rows match. Export is locked because E3 cites E4.
2. Select **Retry E3**. Only the clock changes. Preview the JSON before exporting the ordered file, then inspect the packet and source references.
3. Select **Replay from start**, apply batch 1 and save a checkpoint. Reload the page, restore it, then apply batch 2 to reproduce the failure.

## Why this check exists

Counting responses catches omissions. It misses content borrowed from the wrong row. Here, each row must match **both** the expected source ID and the expected text. Change the source ID in the correction packet while keeping the right year and the row still fails.

This is a deterministic simulation with prewritten packets. It does not run a model. Exact comparison is appropriate for copied facts, not for open-ended text. A mistaken manifest can still produce a fully matched result. The reviewer owns that decision.

## Your own case

Expand the JSON editor and create a new manifest. Each packet must use its batch and revision. A correction needs a new packet ID. **Restore checkpoint** checks the file against the manifest already loaded. The engine replays the submissions and checks the history for consistency. This does not authenticate the file or its author. Use only small, non-sensitive examples. Checkpoints contain submitted data, including rejected attempts.

### Lost the original manifest after a reload?

Use **Open with saved manifest…** to replay the checkpoint against its own manifest. Check the number of matching rows and attempts, then choose **Keep current** or **Replace session**. Replacement also clears unsaved JSON edits. Canceling or loading a damaged history keeps your current work. If you still have the original manifest, load it and use **Restore checkpoint** for an independent comparison.

A file can be internally consistent even if the author changed the manifest and the history together. Check the original source before delivery.

### Try a rejected packet

In the sample, open the JSON editor. In the **packet** box change `packetId` to `TEST-1` and `revision` to `R1`. Apply it twice. The loaded manifest is `R2`, so the viewer explains the mismatch both times and keeps the rows unchanged. The rejected attempt remains in the checkpoint.

For a real mismatch, save your progress before switching manifests. Find the source with the matching revision. If the contents change, give the correction a new `packetId`.

Read the [engine contract](docs/engine.md) for the input format and replay rules.

## Run it locally

For the exhibition example, open `index.html` directly in a current desktop browser or download `Batch-Proof.html` from the [release](https://github.com/shizhen-yi/batch-proof/releases/latest). The viewer runs without a server, an account or a network connection.

With Node.js 22 and Python 3.9+ you can check the included data and build the single-file edition.

```sh
python3 -I -B -m unittest discover -s tests -p 'test_*.py'
node --test tests/*.test.cjs
python3 tools/standalone.py ../Batch-Proof.html
```

For optional browser checks, install Playwright locally.

```sh
npm install --no-save --package-lock=false playwright-core
npx playwright-core install chromium webkit
node tests/browser.cjs
node tests/browser.cjs ../Batch-Proof.html
node tests/messages.cjs
node tests/messages.cjs ../Batch-Proof.html
```

[Share a trial](https://shizhen-yi.github.io/shizhen-yi/feedback/?project=P07&lang=en). Which step surprised you? Use fictional examples only.

## License

The original code in Batch Proof is available under the [MIT License](LICENSE). Third-party materials and datasets retain their original terms.
