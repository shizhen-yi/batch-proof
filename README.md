# Batch Proof

[Check batch receipts](https://shizhen-yi.github.io/shizhen-yi/batch-proof/receipts.html) · [Try a source-row check](https://shizhen-yi.github.io/shizhen-yi/batch-proof/) · [Offline editions](https://github.com/shizhen-yi/batch-proof/releases/latest) · [中文](README.zh-CN.md)

**Four requests. One error. How many receipts are missing?** [Try the error file first](https://shizhen-yi.github.io/shizhen-yi/batch-proof/receipts.html?case=errors). Select **Add sample output** and watch two requests find their receipts out of order. Request 4 still needs a job status check. No account or API key needed.

For your own job, download `Batch-Receipts.html` from [Releases](https://github.com/shizhen-yi/batch-proof/releases/latest) and use the files referenced by `input_file_id`, `output_file_id` and `error_file_id` from the same batch. It previews the first four request lines and their matching receipt locations. The saved JSONL index excludes IDs and content.

**Every ID matches. Why is a refund showing up as an invoice?** [Try the two-row example](https://shizhen-yi.github.io/shizhen-yi/batch-proof/receipts.html?case=prepared). The request lines were flipped after `--prepare`. Choose **Use the original example file**. The refund receipt still comes first, but the index now points to the right invoice. No upload or API key needed.

If you only have the error file, choose Requests and Errors, leave Output blank, then select **Check errors only**. [Inspect the example files](examples/receipts/TRY.md#when-you-only-have-the-error-file).

The browser reads OpenAI Batch style UTF-8 JSONL up to 8 MiB total, 20,000 lines per file and 96 nesting levels. The index leaves out IDs and content. Conflicts block export. Check answer quality separately. Use the Python script below for larger batches.

**All the IDs match. Why change the file?** A row like `{"custom_id":"r1","result":{"type":"expired"}}` in Requests is a receipt. The browser points to its line and the CLI returns `receipt_in_requests`. Select the original requests for that job and check again. [See which rows are flagged](docs/receipts.md#check-files-with-python).

Two jobs that reuse IDs can look aligned even when you open the wrong results. Before a new submission, [prepare a fresh request file](docs/receipts.md#before-you-submit-a-new-job) with run-specific IDs. Keep it private. It contains the prompts. Leave submitted jobs unchanged.

[All 50,000 IDs matched. Why did the score drop to 90%?](docs/run-mixup.md) Reproduce a wrong-file join offline with Python. The four synthetic cases include one that still slips through with fresh IDs.

## Three requests, three receipts. Which one is missing?

Your requests were `a, b, c`. The output contains `c, a`. The error file also contains `a`. If you keep the last result for each ID, you lose a conflict. If you count lines, you miss the gap.

Run this from the repository root with Python 3.9+ and no extra packages. It reads local [OpenAI Batch](https://developers.openai.com/api/docs/guides/batch) style JSONL files. No API key or network needed.

```sh
python3 tools/reconcile.py examples/receipts/requests.jsonl examples/receipts/output.jsonl examples/receipts/errors.jsonl
```

Expect exit **1**, one `cross_file_duplicate` and one `missing`. Only `c` has an unambiguous response. The report points to the lines in each file and leaves out IDs, prompts and answers.

[Try mixing receipts from two runs](examples/receipts/TRY.md). Every CLI file output needs a private directory with hard link support and a new filename.

Try a complete batch returned out of order. This creates a new file with the original response lines in request order.

```sh
python3 tools/reconcile.py examples/receipts/requests.jsonl examples/receipts/complete.jsonl --ordered ordered.jsonl
```

Use your own files in the same order. Include the error file if your batch has one. [Read the file format, review export and limits](docs/receipts.md). A receipt can match its ID and still contain a wrong answer.

### Request 2 failed. What happened to request 4?

The summary lists up to 24 issues. For a row per request, use `--index`. The file contains line numbers, source labels and status codes. It leaves out paths, IDs, prompts and replies.

```sh
python3 tools/reconcile.py examples/receipts/partial/requests.jsonl examples/receipts/partial/output.jsonl examples/receipts/partial/errors.jsonl --index lines.jsonl
```

Expect exit 1 and four rows in `lines.jsonl`. Requests 1 and 3 map to output lines 2 and 1. Request 2 points to error line 1. Request 4 has no matching receipt. Check whether both files are complete before you consider a retry.

### Check a retry draft before changing IDs

The same two IDs can hide a missing attachment. [Compare two fictional drafts](examples/receipts/TRY.md#did-the-retry-keep-the-attachment) against the original rows you chose. The local `--compare-draft` check points to the changed lines without printing their contents. You decide which requests belong in the retry.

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

Open `index.html` directly in a current desktop browser or download `Batch-Proof.html` from the [release](https://github.com/shizhen-yi/batch-proof/releases/latest). The viewer runs without a server, an account or a network connection.

With Node.js 22 and Python 3.9+ you can check the included data and build the single-file edition.

```sh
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
