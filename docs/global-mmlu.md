# The wrong language file still scored 73 out of 285

[Reproduce it](#reproduce-it) · [中文](#中文) · [Python source](check_locales.py)

Imagine grading French questions with the output of an English batch. How would you notice?

I tried that swap with the English and French development splits of [Cohere Labs’ Global-MMLU](https://huggingface.co/datasets/CohereLabs/Global-MMLU/tree/0e619dbeb34206cd48705a1a0ea7fb21cae09993). **The questions are real. The answers in the output file are simulated.** No model ran.

| Pairing | Matched by ID | Correct letters |
|---|---:|---:|
| English questions + English mock output | 285 | 73 |
| French questions + the very same English file | 285 | 73 |
| Separate run IDs, then swap files | 0 | Export blocked |

[Try the swap in your browser](https://zackshizhenyi-batch-proof.static.hf.space/?case=global-mmlu). Pick **Always B** and compare both scores. Then select **Use separate IDs for each job**. Which pairing still works? The demo uses real answer counts, stand-in IDs and 285 simulated receipts. The script below checks the original files.

## Why even the score agreed

Each split has 285 unique `sample_id` values. The two sets are identical. At every shared ID the question text differs, yet the reference answer letter agrees. Sharing identifiers is useful for comparing translations. The mistake here was treating a question ID as proof of which job ran.

I sorted the English requests by ID, assigned A, B, C, D in a loop and reversed the output file. Batch Proof put every receipt back in request order using `custom_id`. It also accepted the same file against the French requests.

Try changing the guesses. Pick **any** letter for each ID. As long as you reuse that prediction file and grade by exact letter match on these two splits, each prediction earns the same point or zero in both. The total cannot expose the swap.

## What catches the mistake?

- **Rebuilding an exact retry?** Compare the selected requests with the unsent draft before changing IDs. Treating the French file as a copy of the English one, [`--compare-draft`](receipts.md) found 285 changed requests. A deliberate translation should differ.
- **Submitting separate jobs?** If your workflow permits it, use [`--prepare`](receipts.md#before-you-submit-a-new-job) once per new job and retain a private mapping back to the dataset IDs. The matching run passed. Mixing runs produced 285 unexpected and 285 missing IDs, so the checker refused to export an ordered file.
- **Already submitted?** Keep the original files. Check the provider’s job record and file references. A receipt by itself cannot prove which prompt produced an answer. [Relabeling a stale answer can still defeat the check.](run-mixup.md)

## Reproduce it

From the repository root use a POSIX shell, `curl`, [uv](https://docs.astral.sh/uv/) and a filesystem supporting hard links. The commands download two small public files into a fresh directory. The example uses DuckDB to read Parquet and checks both file digests. The Batch Proof CLI needs only Python. No service account, API key or model calls.

```sh
(
  set -eu
  data=$(mktemp -d)
  echo "Public input files will stay in $data"
  base=https://huggingface.co/datasets/CohereLabs/Global-MMLU/resolve
  rev=0e619dbeb34206cd48705a1a0ea7fb21cae09993
  for lang in en fr
  do
    curl -fsSL "$base/$rev/$lang/dev-00000-of-00001.parquet" -o "$data/$lang.parquet"
  done
  uv run --no-project --isolated --python 3.13 --with duckdb==2.0.1 \
    python -I docs/check_locales.py "$data/en.parquet" "$data/fr.parquet"
)
```

The script uses local request fragments and simulated receipts in a temporary directory. It runs the [actual checker](../tools/reconcile.py) and verifies the pairings and the blocked export. To change the guesses, append `B` to the Python command above. Both totals should change to 69.

[Report a replay](https://github.com/shizhen-yi/batch-proof/issues/new?title=Global-MMLU%20file%20swap&body=I%20tried%20the%20public%20example%20with%20___.%20The%20two%20totals%20were%20___.%20The%20step%20I%20would%20change%20is%20___.) Which check would have caught the swap in your workflow? Share only the public example’s counts and what surprised you. Keep prompts, job IDs and files private.

## 中文

把英语批次的结果拿去给法语题评分，285 条全能对上，得分也完全一样。为什么？

[在线试试](https://zackshizhenyi-batch-proof.static.hf.space/?case=global-mmlu&lang=zh)。先选「全部选 B」，比较两边的分数。再勾选「每批请求单独编号」，哪一批还能对上？网页使用真实的答案汇总计数、替代编号和 285 条模拟回执。上面的脚本可以直接核对原始文件。

[Global-MMLU](https://huggingface.co/datasets/CohereLabs/Global-MMLU) 英法开发集里的 285 个题号一一对应。对照同一题号，285 道题的题干文字都不同，标准答案字母却全部相同。共享题号方便跨语言对照，但一个题号可以出现在多次任务中。

这里使用真实公开题目，**输出由脚本模拟，没有调用模型**。按题号排序，循环猜 A、B、C、D，再把回执倒序。按题号匹配，同一份结果给英法两份题各得 73 分。换成全部猜 B，两边各得 69 分。只要沿用同一份预测，逐题按字母给分，两边每一道题的得分都会相同。

- 若要原样重试，先比较选中的原请求和未提交的草稿，再改编号。把法语请求误当成英语重试稿时，`--compare-draft` 能找出 285 处变更。刻意翻译时，出现差异很正常。
- 若要分别提交，且业务允许换编号，先给每批单独运行 `--prepare`，私下保留与原题号的对应关系。本例拿错文件后匹配数为 0，工具拒绝导出。拿对文件的对照组仍匹配 285 条。
- 已提交的文件保持原样，先核对任务记录和文件来源。仅凭匹配的编号无法证明答案来自哪次请求。

[按上方命令复现](#reproduce-it)。反馈时只需写公开样例的两个分数和最难判断的一步，请勿上传自己的文件、编号或提示词。

*Source material from [Global-MMLU](https://huggingface.co/datasets/CohereLabs/Global-MMLU), Cohere Labs and contributors. This independent exercise used AI assistance for implementation, testing and writing.*
