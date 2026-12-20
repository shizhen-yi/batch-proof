# All 50,000 IDs matched. Why did the score drop to 90%?

[Run the experiment](#reproduce-it) · [中文](#中文) · [Inspect the Python](../examples/receipts/run_mixup.py)

An evaluation spreadsheet shows 5,000 new failures. Before rerunning anything, open row 10.

| | Request ID | Question | Correct answer |
|---|---|---|---|
| Yesterday | `item-10` | Double 10 | 20 |
| Today | `item-10` | Double 11 | 22 |

Yesterday's answer to `item-10` is still 20. A join on `custom_id` puts it neatly beside today's question. Sort the rows any way you like and the join still succeeds.

This is a **synthetic file mix-up**. A Python function doubles each number perfectly. No model runs. Every tenth question changes between two 50,000-row inputs, so the wrong output file costs exactly ten percentage points. The 90% comes from the fixture design.

What if the score never moves? [Try the English and French Global-MMLU splits with one simulated output file.](global-mmlu.md)

### Four runs through the same checker

The [OpenAI Batch guide](https://developers.openai.com/api/docs/guides/batch/) explains why you need to match outputs by ID when they arrive out of order. This experiment reverses every output file. Batch Proof restores request order with `--ordered`. A separate arithmetic check grades the resulting file against today's input.

| Inputs to the join | What Batch Proof reports | Wrong answers after the join |
|---|---|---:|
| Reused IDs, yesterday's output | 50,000 matched | 5,000 |
| Fresh IDs per run, yesterday's output | Conflict, no file written | No score |
| Fresh IDs per run, today's output | 50,000 matched | 0 |
| Yesterday's answers relabeled with today's IDs | 50,000 matched | 5,000 |

The last row tests the limit. Attach a valid new ID to an old answer and it passes the join. Matching tells you where a record fits. You still need to check where the bytes came from and whether the answer is good.

The same failure can happen in the other direction when a retry queue only remembers the latest run. Imagine that row 10 in run A fails after run B has taken over the queue. A retry by row number alone could send B’s question and attach the result to A’s ID. Test this with two outstanding jobs and a fake sender. Check the actual question sent on retry, even when the returned ID is correct.

### Reproduce it

[Download the repository ZIP](https://github.com/shizhen-yi/batch-proof/archive/refs/heads/main.zip) and unzip it, or use an existing checkout. From the repository root run the following with Python 3.9+ on a filesystem that supports hard links.

```sh
python3 examples/receipts/run_mixup.py
```

The script uses only the standard library. It creates a temporary directory, calls the real [CLI](../tools/reconcile.py) for each case, checks the exports and removes the temporary data on normal exit. No network or API key is needed. Run with `--rows 27` for a quick check. Only rows 10 and 20 change in that version. An unexpected result exits with a nonzero status.

### What to check in your own pipeline

1. **Already submitted?** Keep the submitted file unchanged. Check the job ID and its input, output and error file references before joining. A missing row alone says nothing about the job's final state.
2. **Planning another run?** If your workflow permits new IDs, [prepare each unsent file separately](receipts.md#before-you-submit-a-new-job). Save that exact file privately with the job reference. Preserve the original ID mapping for downstream scoring.
3. **Do your IDs have to stay fixed?** Keep jobs in separate directories and pair files using the provider's job record. Check the data before merging results into a common table.

[Share an observation](https://github.com/shizhen-yi/batch-proof/issues/new?title=Run%20mix-up%20experiment&body=I%20ran%20the%20fictional%20example%20with%20__%20rows.%20The%20case%20I%20checked%20was%20__.%20I%20expected%20__.%20I%20saw%20__.) Which of the four cases would your evaluation pipeline catch before grading? Use fictional examples only. Leave out real prompts, filenames, IDs and credentials.

## 中文

换错文件，得分也可能完全不变。[用 Global-MMLU 英法开发集和模拟回执复现](global-mmlu.md#中文)。

第 10 题昨天问“10 的两倍是多少”，今天换成了“11 的两倍是多少”。两次都叫 `item-10`。如果拿昨天的结果核对今天的题目，20 会被放到本应是 22 的位置。

运行 `python3 examples/receipts/run_mixup.py` 即可离线复现。两批各有 5 万条虚构请求，每十题改一题，答案用算术生成，输出全部倒序。程序先让命令行工具恢复原顺序，再单独核对答案。这里没有调用模型，90% 由换题比例决定。

| 文件组合 | 核对结果 | 答案不符 |
|---|---|---:|
| 两次沿用相同编号，拿错结果 | 全部匹配 | 5,000 条 |
| 提交前为每批单独生成编号，拿错结果 | 发现冲突，拒绝导出 | 无法评分 |
| 分批编号，拿对结果 | 全部匹配 | 0 条 |
| 把新编号贴到旧答案上 | 全部匹配 | 5,000 条 |

最后一组说明编号也有局限。比如两批任务先后提交，第一批的第 10 题晚些时候才报错。若重试队列只按行号取题，就可能把第二批的题目发出去，再把答案挂回第一批的编号上。复测时要检查重试实际发出的内容。

已经提交的任务要保留原文件，先核对任务和文件的对应关系。只有新任务才适合[预先生成独立编号](receipts.md#中文)。想先试小样，可以加 `--rows 27`，观察第 10 和 20 题。

*This experiment and write-up were developed with AI assistance. The runnable case includes its own checks.*
