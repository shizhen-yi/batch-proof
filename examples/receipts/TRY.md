# Four requests, three receipts

[中文](#中文) · [All options](https://github.com/shizhen-yi/batch-proof/blob/main/docs/receipts.md)

Use Python 3.9+ in the folder containing `tools` and `examples`. No extra packages or API key. These tiny files are synthetic and omit service parameters. Keep them offline. For file outputs, use a private folder with hard link support and new filenames.

## Find the gap

```sh
python3 tools/reconcile.py examples/receipts/partial/requests.jsonl examples/receipts/partial/output.jsonl examples/receipts/partial/errors.jsonl --index lines.jsonl
```

Expect exit code **1** (`review`) and `written` equal to **4**. Open `lines.jsonl`.

| Request line | Receipt | Status |
| --- | --- | --- |
| 1 | output line 2 | `received` |
| 2 | errors line 1 | `error` |
| 3 | output line 1 | `received` |
| 4 | none | `missing` |

Line 2 failed. Line 4 has no receipt in these files. Check the provider’s final job status before considering a retry.

## What happens if you mix jobs?

Two jobs can both call the first request `alpha`. If the files get mixed up, an ID match alone can look convincing. Give each new, **unsent** run its own IDs.

```sh
python3 tools/reconcile.py examples/receipts/partial/requests.jsonl --prepare fresh.jsonl
```

Expect exit **0**, `prepared` and four rows. This creates a private copy including the original prompts. It sends nothing. Now deliberately pair the fresh copy with the *old* receipts.

```sh
python3 tools/reconcile.py fresh.jsonl examples/receipts/partial/output.jsonl examples/receipts/partial/errors.jsonl --index wrong-job.jsonl
```

Expect exit **1**, `conflict`, zero matches and no new file. In a real submission, keep the exact file you submitted and use it again for reconciliation. Never regenerate IDs for a submitted job. Verify the file references and the answers yourself.

If a file operation fails (exit **2**), stop and check the error. Existing files stay in place. Use fresh output names for another run.

## What if every ID matches but the requests have moved?

[Try the invoice and refund](https://shizhen-yi.github.io/shizhen-yi/batch-proof/receipts.html?case=prepared) or open **Try swapped request lines** in the offline HTML. Both receipts match by ID. Looking up the refund at line 1 in the untouched source would lead to invoice #104. Choose **Use the original example file** and save the index. Request 1 now maps to output 2 and request 2 to output 1.

For a CLI check, swap the first two complete rows in a copy of `fresh.jsonl` and use that copy as the request file with a new index destination. Expect `prepared_line_mismatch` on line 1, exit 2 and no index. Combining two runs can produce `mixed_prepared_runs`. Keep the exact request file for each submitted job. The receipts may be out of order.

## Can a receipt pass as a request?

A receipt can carry the same ID as a request. Try a copy of `requests.jsonl`. Replace its second line with `{"custom_id":"beta","result":{"type":"expired"}}`. In the first command, use your copy and choose a new destination. Expect `receipt_in_requests` at line 2, exit 2 and no export. Use the original file to continue.

## When you only have the error file

Use the same requests as in step one. Leave out the output file on purpose.

```sh
python3 tools/reconcile.py examples/receipts/partial/requests.jsonl --errors-only examples/receipts/partial/errors.jsonl --index errors-only.jsonl
```

Expect exit **1** and `review`. Request 2 points to error line 1. Requests 1, 3 and 4 have no receipt **in this file**. Compare the new index with `lines.jsonl`. The output file accounts for 1 and 3. Retrying all three could repeat work.

## What if all 27 IDs match the wrong batch?

Run this separately from the repository root or the extracted CLI folder. Keep the `tools` and `examples` folders together. The experiment creates its own temporary files and needs no network connection, API key or model.

```sh
python3 examples/receipts/run_mixup.py --rows 27
```

Only questions 10 and 20 change between the two fictional runs. The old answers still match all 27 IDs, but a separate arithmetic check finds **2 wrong answers**. Fresh IDs stop the file swap before export. Relabeling the old answers with current IDs defeats that check. Keep the original file references for each job.

Omit `--rows 27` for 50,000 questions and 5,000 wrong answers. The script exits 0 when all four expected outcomes hold.

## Two IDs match but both replies are scores

You asked for two chat replies. Both IDs come back with HTTP 200. Open `examples/receipts/operation/results.jsonl`. What would you put in the chat column?

Run these from the same shell in the folder containing `tools` and `examples`. The first command deliberately exits **1**. The results contain scores, so both rows report `operation_mismatch` and export stops.

```sh
sample=examples/receipts/operation
python3 tools/reconcile.py "$sample/chat.jsonl" "$sample/results.jsonl"
```

Keep the same results. Switch to the score requests that produced them in this fictional example.

```sh
python3 tools/reconcile.py "$sample/score.jsonl" "$sample/results.jsonl"
```

Expect **0**, `aligned` and `matched` equal to 2. The scores are in reverse order. A type match alone cannot tell you which scoring job they came from. The browser checker accepts the same file pairs. Keep the example local. It contains simulated data and model names.

## Did the retry keep the attachment?

In this fictional example, a retry script copied the question about a museum label but dropped the file. Both IDs survived. The draft also reverses the rows. Compare it **before** assigning new IDs.

```sh
python3 tools/reconcile.py examples/receipts/draft/approved.jsonl --compare-draft examples/receipts/draft/dropped.jsonl
```

Expect exit **1** and one `request_changed`. The report points to line 1 of the draft and line 2 of the approved file. Look inside `body.input[0].content`. The draft kept the text and lost the `input_file` part.

```sh
python3 tools/reconcile.py examples/receipts/draft/approved.jsonl --compare-draft examples/receipts/draft/intact.jsonl
```

Expect exit **0** and `unchanged`. The rows and object keys moved but the selected requests are intact.

For your own job, save only the original rows you independently chose as `approved.jsonl`. The `--review` file includes missing receipts too. Check job status, file completeness and whether a retry makes sense before selecting rows. Use `python3 tools/reconcile.py approved.jsonl --compare-draft draft.jsonl` with the original IDs on both sides. Keep both files private. This check sends nothing and writes no files.

## 中文

进入同时包含 `tools` 和 `examples` 的目录，使用 Python 3.9 或更新版本。无需联网、密钥或其他依赖。样例缺少实际服务参数，仅用于本地练习。输出文件请放在支持硬链接的私有目录，并使用新文件名。

### 两个编号都对，为什么拿到了分数？

你要的是两条聊天回复。两条结果都返回 HTTP 200。打开 `examples/receipts/operation/results.jsonl` 看看，哪条可以放进聊天记录？

在包含 `tools` 和 `examples` 的目录里，用同一个终端依次执行。第一条命令预期退出码为 **1**，两条都显示 `operation_mismatch`，停止导出。

```sh
sample=examples/receipts/operation
python3 tools/reconcile.py "$sample/chat.jsonl" "$sample/results.jsonl"
```

保留同一份结果，改用这组虚构分数对应的评分请求。

```sh
python3 tools/reconcile.py "$sample/score.jsonl" "$sample/results.jsonl"
```

这次退出码为 **0**，状态为 `aligned`，`matched` 是 2。结果顺序颠倒不影响核对。类型相同仍不能证明分数来自哪一批。也可以在网页上分别选择这两组文件。数据和模型名都是模拟的，仅用于本地演示。

### 重试时附件还在吗？

假设两条请求都保留了编号，重试脚本却只复制了问题，漏掉了要识别的展签文件。先用这组虚构数据试一次。

```sh
python3 tools/reconcile.py examples/receipts/draft/approved.jsonl --compare-draft examples/receipts/draft/dropped.jsonl
```

预期退出码为 **1**，报告一处 `request_changed`。原稿第 2 行对应草稿第 1 行。检查 `body.input[0].content`，会发现草稿保留了文字，却漏掉了 `input_file`。

```sh
python3 tools/reconcile.py examples/receipts/draft/approved.jsonl --compare-draft examples/receipts/draft/intact.jsonl
```

预期退出码为 **0**，状态为 `unchanged`。行序和对象键序变化不影响结果。

处理自己的文件时，先核实任务状态和文件是否齐全。`--review` 里也有没找到回执的请求。请自行判断该重试哪些行，只将选定的原始请求保存为 `approved.jsonl`。在更换编号前运行 `python3 tools/reconcile.py approved.jsonl --compare-draft draft.jsonl`，两边都保留原编号。两份文件都要保密。检查只读本地文件，不发送请求，不创建文件。

### 四条请求与三条回执

下面的步骤对应英文部分最前面的四条命令。附件检查和最后的错批实验都能单独运行。

1. 第一个命令生成 `lines.jsonl`。退出码 **1**，状态为 `review`，共四行。请求 1 和 3 分别在结果文件第 2、1 行。请求 2 失败，错误在错误文件第 1 行。请求 4 缺少回执，是否需要重试还得先查任务最终状态。
2. 第二个命令给尚未提交的新任务分配独立编号，生成 `fresh.jsonl`。退出码 **0**，状态为 `prepared`。副本含原始提示词，不要分享。命令只在本地写文件。
3. 第三个命令故意把新编号与旧回执放在一起。退出码 **1**，状态为 `conflict`，匹配数为 0，不会创建 `wrong-job.jsonl`。
4. 第四个命令只提供请求和错误文件。退出码 **1**，状态为 `review`。在 `errors-only.jsonl` 中，只有请求 2 能确认出错。请求 1、3、4 暂时没有回执。对照第一步的 `lines.jsonl`，请求 1 和 3 其实已经收到结果。直接重试可能重复执行。

[点这里对调发票和退款](https://shizhen-yi.github.io/shizhen-yi/batch-proof/receipts.html?case=prepared&lang=zh)。点“换回示例原文件”，再保存行号表。请求 1 对应结果 2，请求 2 对应结果 1。也可以复制 `fresh.jsonl`，对调副本的前两行，用副本作为请求文件，换个新文件名导出行号表。应在第 1 行提示 `prepared_line_mismatch`，退出码为 2，不生成行号表。混用两个批次时会提示 `mixed_prepared_runs`。

还可以试一次误放回执。复制 `requests.jsonl`，把副本第二行换成 `{"custom_id":"beta","result":{"type":"expired"}}`。用副本重跑第一条命令，目标文件换一个新名字。应在第 2 行看到 `receipt_in_requests`，退出码为 2，不导出文件。

两个批次若都从 `alpha` 开始编号，拿错文件也可能匹配。真实任务请保留提交时的那份文件，核对时原样使用。已经提交的任务不要重新编号。请另行核对任务对应的文件和回答内容。

若退出码为 **2**，请先检查错误。程序不会覆盖已有文件，重试时请换新文件名。

### 27 条编号都匹配，为什么答案还是错了？

在仓库根目录或解压后的命令行工具目录运行下面的命令。请将 `tools` 和 `examples` 保留在一起。实验只用临时文件和虚构数据，无需联网、密钥或模型。

```sh
python3 examples/receipts/run_mixup.py --rows 27
```

两批只改了第 10、20 题。把旧答案配到新题上，27 个编号全匹配，另做算术核对时会发现 **2 条错误**。分批生成新编号能拦住这次错配。给旧答案重贴新编号仍可能通过，所以要保留每次任务对应的文件记录。

去掉 `--rows 27` 会跑 50,000 条，预期出现 5,000 条错误。四种情形都与预期相符时，脚本退出码为 0。
