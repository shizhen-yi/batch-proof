# Reconcile a batch on disk

[中文](#中文) · [Runnable example](../README.md) · [Script](../tools/reconcile.py) · [Tests](../tests/test_reconcile.py)

### Check a small batch in a browser

Open [receipts.html](../receipts.html) locally. The page works offline and uses the same line-index format as `--index`. Select files from one job and choose **Check receipts**. The examples clear the current selection. Up to 24 issues appear, including references back to the first occurrence of a duplicate. Save the full index when there is no conflict. Changing files or pressing **Reset** clears the previous index.

The browser accepts up to 8 MiB combined, 20,000 lines per file and 96 nesting levels. Use the CLI for larger jobs, ordered output or raw review rows. To compare browser and CLI behavior locally, run `python3 -I -B tests/test_browser_receipts.py` from the project root with Node.js 22 installed.

### Before you submit a new job

Use a private local directory that supports hard links. The CLI finishes writing a temporary copy before it creates the destination. Proceed only on exit code 0 with `status: prepared` and the expected `written` count. After an interrupted run, check the directory for private `.batch-proof-` leftovers.

Suppose one run describes a clock and another a lamp. Both use `item-1`. A successful lamp receipt will match the clock request if you mix their files. You can prevent this particular mix-up by giving each **unsent** run a fresh set of IDs.

```sh
python3 tools/reconcile.py requests.jsonl --prepare run-a.jsonl
```

This only creates a local copy. It replaces each top-level `custom_id` with `bp_<run>_<line>`. The run value is a fresh UUID in hex and the line number starts at 1. Other bytes and ordering stay intact. The file still contains your original prompts and input data. Keep it private. Choose a new destination. Duplicate IDs and IDs already in this generated format are rejected.

If you submit, use the **exact prepared file** and keep it alongside the provider's job ID and file references. When results arrive, supply that same file as the first argument to `--index`. Use `request_line` to look up the original ID in the unmodified source file. Prepare the next job from that original source again. The command holds the new rows in memory until validation finishes.

Never regenerate IDs for a submitted job. The checker cannot prove who produced a receipt or detect mislabeled files that share the same IDs. If your workflow requires the original IDs, skip this step and check the provider's job and file references.

### When every receipt matches but the request file changed

[Swap an invoice and a refund](https://shizhen-yi.github.io/shizhen-yi/batch-proof/receipts.html?case=prepared). If you sort a prepared request file, a receipt can still match by ID while `request_line` now points to a different item in the original file. Keep the submitted request lines in their original order. Receipts can come back in **any** order.

The browser and CLI reserve the exact ID shape `bp_<32 lowercase hex digits>_<positive decimal line without leading zeros>` for `--prepare`. Requests with ordinary IDs can still use any order. In a prepared file, the first occurrence of each ID must refer to the current line and all requests must use one run token. A repeated ID remains a conflict.

| CLI error (exit 2) | What to check |
| --- | --- |
| `prepared_line_mismatch` | A prepared line has moved. Check for a sort, a removed row or a review subset. |
| `mixed_prepared_runs` | Two runs were joined, or ordinary and prepared IDs were mixed. |

No index, review file or ordered results are written for either error. Use the exact submitted file for one job. A `--review` subset may retain nonconsecutive IDs and is for inspection. Never run `--prepare` again on a submitted job. An intact prefix with the last rows removed can still pass if its receipts also end there. The ID check cannot verify the original payload or the service that produced the files.

### Check files with Python

Use Python 3.9+ on local copies of a finished batch. The script never submits requests or calls a service.

```text
python3 tools/reconcile.py REQUESTS OUTPUT [ERRORS] [--ordered NEW_FILE | --review NEW_FILE | --index NEW_FILE]
```

Use the files from **one job**. Include its error file if it exists. An empty output file is accepted. If there is no output file, see below. Matching uses exact `custom_id` strings, including case and spaces. Reusing IDs across jobs can make unrelated responses look like a match.

The reader expects UTF-8 JSONL with one object per line. Every object needs a nonblank string `custom_id`. Only receipts may have top-level `response` or `error` keys. It does not validate API request bodies. Results follow the [OpenAI Batch guide](https://developers.openai.com/api/docs/guides/batch). Each has an explicit error or a response with an integer `status_code`. Other envelopes, including Anthropic Message Batches, need a separate reader. The [small fixtures](../examples/receipts/) omit service parameters and are for local tests only.

The browser, CLI and `--prepare` also reject request rows whose top-level `result.type` is `succeeded`, `errored`, `canceled` or `expired`. These markers occur in [Message Batch results](https://platform.claude.com/docs/en/build-with-claude/batch-processing). A custom extension with the same shape will also trigger `receipt_in_requests`. Text or a `result` inside the request body is unaffected. Use the original request file and check the job ID before retrying the check. No file is exported when this error occurs.

| Exit | Status | What happens |
| --- | --- | --- |
| 0 | `aligned` | Every request has one matching result with a 2xx response and a nonempty body object, without a recognized failure signal. `--ordered` or `--index` can write. |
| 1 | `review` | At least one result is missing or flagged. `--review` copies flagged requests in input order. `--index` covers every request. |
| 1 | `conflict` | Duplicate request, repeated receipt, unexpected ID, conflicting operation types or a success response in the errors file. No export runs. |
| 2 | Input or file error | Check the source and line in the error report. Fix malformed data, duplicate JSON keys or file access first. On a write error, check free space, permissions and hard link support. |

A successful receipt and a failed receipt for the same ID are **ambiguous**. Neither wins. Counts show occurrences, so categories may overlap. The browser and CLI show up to 24 locations, with unexpected IDs first. Line numbers start at 1. For a duplicate, `first` points to its earlier receipt or request. For a failed result it points to the request. Extra IDs may indicate a mixed job.

`receipts_only` means the script checks delivery and selected explicit failure signals. These include status 0, non-2xx responses, errors, incomplete status, length limits, filtering and refusals in common choices or output parts. It checks every choice. It does not validate all provider schemas or decide whether a model gave a correct or useful answer. An unfamiliar body can pass. The browser's [source-row check](engine.md) is a separate exercise.

### When chat requests meet scores

[Try two file pairs](../examples/receipts/TRY.md#two-ids-match-but-both-replies-are-scores). The [chat requests](https://github.com/vllm-project/vllm/blob/140918cf399d4e2d2b8df6dd403cf905ea954912/examples/features/openai_batch/README.md#L43-L44) and [score requests](https://github.com/vllm-project/vllm/blob/140918cf399d4e2d2b8df6dd403cf905ea954912/examples/features/openai_batch/README.md#L268-L269) in the vLLM run-batch guide reuse two IDs. We deliberately paired the chat requests with the [score results](https://github.com/vllm-project/vllm/blob/140918cf399d4e2d2b8df6dd403cf905ea954912/examples/features/openai_batch/README.md#L284-L285). Batch Proof 0.8.2 exported both rows. Now `operation_mismatch` blocks all exports. Check the job record and the file pair. Keep the original files intact.

The check compares the request `url` with `response.body.object` on a successful HTTP response without an explicit error. For `list` it requires a nonempty `data` array whose items all declare the same supported type.

| Exact request path | Expected result |
| --- | --- |
| `/v1/chat/completions` | `chat.completion` |
| `/v1/completions` | `text_completion` |
| `/v1/responses` | `response` |
| `/v1/embeddings` | `list` of `embedding` |
| `/score` or `/v1/score` | `list` of `score` |

Unknown paths, missing tags and mixed lists skip this check. Matching types cannot establish provenance. This is a local file experiment. The guide’s [illustrative chat output](https://github.com/vllm-project/vllm/blob/140918cf399d4e2d2b8df6dd403cf905ea954912/examples/features/openai_batch/README.md#L82-L83) lacks `response.status_code`, so it still yields `invalid_response`. Use your actual saved output. No live vLLM job was run.

### HTTP 200 with `finish_reason: null`

[Open two fictional replies](https://shizhen-yi.github.io/shizhen-yi/batch-proof/receipts.html?case=finish). Both say “Paris”. Output line 1 belongs to request 2. Its `finish_reason` is explicitly `null`. Output line 2 belongs to request 1 and says `stop`.

An [Azure Batch user](https://learn.microsoft.com/en-us/answers/questions/6055425/intermittent-incomplete-model-responses-for-batch) reported partial text with a 200 response and a null finish reason. In a saved [Chat Completion](https://github.com/openai/openai-python/blob/v3.74.1/src/openai/types/chat/chat_completion.py), a null finish reason warrants a check. A [streaming chunk](https://github.com/openai/openai-python/blob/v3.74.1/src/openai/types/chat/chat_completion_chunk.py) can legitimately have a null value. Use final Batch output here.

Batch Proof marks the request `null_finish_reason` for review, even if the text looks complete. Inspect the original line. This signal alone cannot establish truncation or justify a retry. A more specific finding such as `length` takes priority. An omitted field stays unclassified by this check. A tool call and empty usage statistics do not trigger this rule by themselves.

### Only an error file is available

In the browser, choose **Requests** and **Errors**, leave **Output** unselected and choose **Check errors only**. The index download is named `errors-only-receipt-index.jsonl`. Adding Output clears that result. Check again to see the full set.

```sh
python3 tools/reconcile.py requests.jsonl --errors-only errors.jsonl --index errors-only.jsonl
```

The CLI accepts one nonempty error file and an optional `--index`. It marks the report `"errors_only": true`. A valid partial check returns `review` (exit 1), even if every request has a recorded error. Missing means there is no matching entry in the error file. Check the output file and the final job status before retrying. The [four-request example](../examples/receipts/TRY.md#when-you-only-have-the-error-file) demonstrates the difference.

Duplicates, unknown IDs or misplaced successes block export. An empty error file by itself returns `empty_errors` (exit 2). This mode cannot write ordered output or a raw review file. For those exports, provide the output file as usual.

### Compare a retry draft

A [developer described losing an attachment during a retry](https://community.openai.com/t/1420589). Even a perfect ID match in a results file cannot show which file reference actually went into the retry. Compare the requests while you still have both copies.

`python3 tools/reconcile.py approved.jsonl --compare-draft draft.jsonl`

Run this on two private files before changing IDs. The first contains the exact original requests you selected. The second is the unsent draft produced by your retry process. Keep the same `custom_id` values in both. [Try an example that drops a file reference](../examples/receipts/TRY.md#did-the-retry-keep-the-attachment).

The checker compares the whole request, including nested attachment references, model, endpoint and any extra fields. It ignores line order, object key order, JSON whitespace outside strings and equivalent character escapes. It preserves array order, whitespace inside strings and number spelling. For example, `1`, `1.0` and `true` are distinct. Each row needs a nonblank string ID and a nonempty `body` object. A selection may retain nonconsecutive IDs from an older prepared file. This mode checks the selected content only.

| Exit | Interpretation |
| --- | --- |
| 0 | `unchanged` means both selections agree on every ID and request. |
| 1 | `different` flags changed requests, duplicate IDs, missing or extra rows. A renamed ID appears as missing and extra. |
| 2 | Stop. A file, record or invocation was invalid. |

The report lists counts and up to 24 line references. This mode holds the originals in memory and writes no files. It cannot see a mistake shared by both inputs, check an attachment’s availability, verify that the service accepts the request, or decide whether a retry is safe or billable. Inspect any intentional changes separately.

### Read the line index

For the [four-request example](../examples/receipts/partial), the two rows that need attention look like this.

```jsonl
{"request_line":2,"receipt_source":"errors","receipt_line":1,"status":"error"}
{"request_line":4,"receipt_source":null,"receipt_line":null,"status":"missing"}
```

`--index` uses one-based line numbers in input order. `receipt_source` is `output`, `errors` or null for a missing receipt. `status` is `received`, `missing` or the diagnostic code for a flagged receipt. An index records what was present in the supplied files. Missing does not tell you whether the job ran or was billed. For a later snapshot, rerun with a new destination. If an ID is duplicated or unexpected, resolve the conflict first.

For `--ordered`, `--review` and `--index`, choose a private local directory that supports hard links. Each export is written in a temporary directory, closed and linked to the requested name only when complete. On exit code 2, do not consume the destination. Write failures now report `export_write_failed` in place of `write_failed_check_for_partial_file`. An existing destination still returns `destination_exists`. After an interruption check for private `.batch-proof-` leftovers.

**Keep exports private.** The index can reveal batch size, failures and order. `--ordered` and `--review` contain raw data. The script keeps indexes in memory. The two raw export modes also hold the relevant original lines in memory. It preserves the original bytes, adding a final newline if needed. It creates a new file exclusively and will never overwrite a file. If no export is allowed, no destination is opened. Check `written` before using a file from a previous run.

Inspect each review row before deciding whether to resubmit anything. An omitted error file can look like missing results. A retry can cost money, repeat an action, or hit the same limit.

## 中文

两批任务分别问钟表和台灯，如果都用 `item-1`，台灯的回执也能匹配到钟表的请求。**仅在提交新任务前**，可用以下命令生成独立编号。

```sh
python3 tools/reconcile.py requests.jsonl --prepare run-a.jsonl
```

新文件只替换最外层 `custom_id`。每条编号由 `bp_`、本次生成的 UUID 和原行号组成。行序和其他字节不变，含原提示词和输入，请妥善保管。命令会先把新行保存在内存，确认无误才新建文件。拒绝重复编号、已经准备过的编号和已存在的目标文件。命令不提交任务。

请在支持硬链接的本地私有目录中操作。工具写完临时副本才生成目标文件。仅在退出码为 0、状态为 `prepared` 且 `written` 与预期行数一致时继续。若中途强制退出，检查目录中是否有含原文的 `.batch-proof-` 临时目录。

[试试将发票和退款对调](https://shizhen-yi.github.io/shizhen-yi/batch-proof/receipts.html?case=prepared&lang=zh)。网页和命令行保留 `bp_<32 位小写十六进制字符>_<不带前导零的正整数>` 这种编号格式。使用这种编号时，所有请求须来自同一次准备，编号中的原行号须与当前行一致。回执可以乱序。普通编号仍可按原来的方式使用。

如果准备好的请求被重排或中间少了一行，会提示 `prepared_line_mismatch`。把两批请求拼接或混入普通编号时，会提示 `mixed_prepared_runs`。这两种情况会指出请求行号，命令行退出码为 2，网页和命令行都不导出。请找回当时提交的完整请求文件。`--review` 生成的子集可能跳号，只供人工核对。若请求与回执一起缺少末尾几行，仍可能通过。仅凭编号也无法核实正文或服务商来源。

若决定提交，请使用并保存这一份 `run-a.jsonl`。核对时把它作为 `--index` 的请求文件，按 `request_line` 回到未改动的原始文件查旧编号。下一批仍从原件生成。已经提交的任务切勿改号。需要保留原编号的流程请跳过这一步，另核对服务商的批次和文件记录。独立编号只能减少误混，不能证明回执来源。

在本地打开 [receipts.html](../receipts.html)，切到中文，选择同一批任务的文件，点“核对回执”。最多显示 24 个问题。无冲突时可导出完整行号表，格式与 `--index` 相同。更换文件、打开示例或清空后，旧索引会失效。浏览器版合计限 8 MiB，每份文件限 2 万行，最多嵌套 96 层。更大的批次、按顺序整理的原始回执和复查请求请用命令行处理。

只有错误回执时，选择请求和错误文件，结果文件留空，点“只核对错误回执”。下载的索引名为 `errors-only-receipt-index.jsonl`。补上结果文件后旧索引会清空，请重新核对。

```sh
python3 tools/reconcile.py requests.jsonl --errors-only errors.jsonl --index errors-only.jsonl
```

命令行只传一份非空错误文件，可选 `--index`。报告中的 `"errors_only": true` 表明只查了错误回执。正常核对后仍为 `review`，退出码 1。缺少回执只说明错误文件里没有这条记录，重试前先查结果文件和任务最终状态。遇到重复、意外编号或放错位置的成功回执时禁止导出。错误文件为空则报 `empty_errors`，退出码 2。需要按顺序导出结果或复查原文时，请提供结果文件。

用 Python 3.9 或更高版本，在本地检查同一批任务的请求、结果和错误文件。脚本不联网，不重发任务。用法和参数顺序见页首。[运行示例](../README.zh-CN.md)

网页、命令行和 `--prepare` 都会检查请求行最外层的 `result.type`。如果值是 `succeeded`、`errored`、`canceled` 或 `expired`，工具会指出所在行并停止导出。自定义扩展用了相同结构也会触发 `receipt_in_requests`。请求正文里的同名字段和普通文字不受影响。换回本批次提交时的请求文件，核实任务编号后再检查。此检查不解析其他服务的结果。

文件采用 UTF-8 JSONL，每行一个对象。每条记录都要有非空字符串 `custom_id`。区分大小写和空格。请求文件中只要出现顶层 `response` 或 `error` 字段就会报错，以免误拿结果当请求。脚本不校验请求正文是否满足 API 要求。如果有错误文件，请一并传入。全部失败时可以传入空的结果文件。这里读取 OpenAI Batch 风格的回执。错误信息和结果至少需要提供一项，结果里的 `status_code` 必须是整数。样例省略了服务参数，仅用于本地测试。

| 退出码 | 状态 | 如何处理 |
| --- | --- | --- |
| 0 | `aligned` | 每条请求都有唯一对应的 2xx 结果，正文为非空对象，未发现已知失败信号。此时可用 `--ordered` 按请求顺序写出原始结果，或用 `--index` 导出行号。 |
| 1 | `review` | 有缺失或异常。`--review` 只写出需要复查的原始请求，保留原顺序。`--index` 覆盖所有请求。 |
| 1 | `conflict` | 请求编号重复、回执重复、出现多余编号、请求与回执类型冲突，或错误文件中有成功结果。暂停所有导出。 |
| 2 | 数据或文件错误 | 检查行号、重复 JSON 字段、文件权限和目标路径。写入失败时请检查磁盘空间和硬链接支持。 |

同一编号同时有成功和错误回执时，不选任何一条。统计按出现次数计算，类别可能重叠。浏览器和命令行最多显示 24 处定位信息，优先列出请求文件中没有的编号，行号从 1 开始。重复时 `first` 指向先前出现的位置，失败时指向对应请求。

`receipts_only` 只核对回执和部分明确的异常信号，包括状态码 0、非 2xx、未完成、截断、过滤和拒绝。每个候选回答都会检查。陌生的正文结构可能通过，内容是否正确仍需人工判断。如果把不同批次的同名编号放在一起，可能错配。浏览器里的展签来源核对是另一项独立练习。

### 聊天请求配上了评分结果

[试试两组文件](../examples/receipts/TRY.md#两个编号都对为什么拿到了分数)。vLLM 文档里的聊天请求和评分请求复用了两个编号。我们故意把聊天请求与评分回执放在一起，0.8.2 版会导出两行。新版报 `operation_mismatch` 并阻止所有导出。请核对任务记录和原文件，不要改写编号。

对于 HTTP 成功且没有明确错误的回执，工具比较请求 `url` 和 `response.body.object`。[上表](#when-chat-requests-meet-scores)列出能识别的路径和类型。列表必须非空，且每项明确标为同一类向量或分数。路径未知、缺少类型标记或列表混合时跳过这项检查。类型一致也不能证明来源。文档里展示的聊天结果缺少 `response.status_code`，仍会报 `invalid_response`。本例仅核对公开文件，没有运行 vLLM。

[试试两条 HTTP 200 回执](https://shizhen-yi.github.io/shizhen-yi/batch-proof/receipts.html?case=finish&lang=zh)。两条模拟答案都是 Paris。结果第 1 行对应请求 2，`finish_reason` 明确是 `null`，工具标记为 `null_finish_reason`，提示复核。结果第 2 行对应请求 1，结束原因是 `stop`。

[一位 Azure 用户](https://learn.microsoft.com/en-us/answers/questions/6055425/intermittent-incomplete-model-responses-for-batch)报告了 HTTP 200、结束原因为空值且正文中断的情况。这里只核对已保存的最终批次结果。流式片段可以正常出现空值。先查看原始行，不能仅凭空值断定截断或决定重试。遇到 `length` 等更具体的信号会优先显示。省略字段、工具调用或空用量统计本身都不会触发这条规则。

`--index` 按请求顺序逐行生成索引。`request_line` 和 `receipt_line` 都从 1 开始，`receipt_source` 指向结果文件 `output` 或错误文件 `errors`。未匹配时，来源和回执行号都为 null，状态为 `missing`。它无法证明任务是否执行或计费。收到新文件后请换一个目标文件重新核对。出现冲突时先查清编号。

`--ordered`、`--review` 和 `--index` 都需要支持硬链接的本地私有目录。工具在临时目录中完整写入并关闭文件，再为它创建目标文件名。退出码为 2 时请勿使用目标文件。写入失败现在返回 `export_write_failed`，替代原来的 `write_failed_check_for_partial_file`。目标已存在时仍返回 `destination_exists`。中断后请检查是否遗留含私有数据的 `.batch-proof-` 临时目录。

**请妥善保管文件。** 索引能透露批次大小、顺序和错误类型。`--ordered` 和 `--review` 含原文。默认报告隐藏编号及内容。脚本在内存中保存索引，导出原文时还会保留所需原始行。写出时只在行尾缺少换行时补齐。仅创建新文件，绝不覆盖。未触发导出时不会打开目标路径，请检查 `written` 字段，避免误用旧文件。复查清单不能直接用来自动重试。重发可能产生费用、重复执行或再次触发同一个限制。

### 比对重试草稿

[有开发者提到重试时漏掉了附件](https://community.openai.com/t/1420589)。即使回执编号都匹配，也无法据此判断重试时带上了哪份附件。保留原稿和草稿，发送前先做一次对照。

在更换编号前运行 `python3 tools/reconcile.py approved.jsonl --compare-draft draft.jsonl`。第一份文件只放人工选定的原始请求，第二份是重试流程生成、尚未发送的草稿，保留相同的 `custom_id`。两份都要保密。[试一次附件丢失的例子](../examples/receipts/TRY.md#中文)。

检查覆盖整条请求，包括嵌套的附件引用、模型、接口路径及其他字段。行序、对象键序、字符串外空白和等价字符转义可以不同。数组顺序、字符串内空白和数字写法须一致。`1`、`1.0` 和 `true` 有区别。每行都要有非空白字符串编号和非空 `body` 对象。选出的请求可保留原批次中不连续的编号。

退出码 **0** 表示两边一致。**1** 表示请求改变、编号重复、少行或多行。改名会产生一条缺失和一条多余。**2** 表示文件、记录或用法无效，应停止检查。报告显示计数和最多 24 处行号。原始请求在内存中比对，不写文件。

两份输入共同的错误无法检出。检查无法验证附件是否仍然可用、服务是否会接受请求、重试是否安全或是否会计费。请另行核实有意改动的字段。
