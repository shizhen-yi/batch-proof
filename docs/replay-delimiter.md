# One space changed all 1,140 choices

In the [original discussion](https://github.com/EleutherAI/lm-evaluation-harness/discussions/4931#discussioncomment-20589986), @apovalov suggested a counterexample. On Global-MMLU English dev, leave every question alone and change `target_delimiter` from `" "` to `""`. A choice like `" A"` becomes `"A"`. The context hashed by this version of the harness stays the same.

| Comparison against English dev | Equal prompt hashes | Equal ordered arguments |
| --- | ---: | ---: |
| Same rows in reverse order | 285 | 285 |
| Same questions, no space before each choice | 285 | 0 |

All 285 document and target hashes also matched. Each of the 1,140 continuations lost its leading space. These are checks on recorded inputs with a dummy model and zero shots. They say nothing about accuracy or whether two runs used the same model, tokenizer or settings.

## Reproduce it

For a quick offline test, use the [two small example files](arguments-compare.md). For the full check, run these commands from the repository root with `uv` and `curl`. The setup downloads the public English dev file and installs the harness in an isolated environment. The script verifies the file checksum, runs the harness offline, writes temporary JSONL with its sample logger and runs the same CLI on both pairs.

```sh
(
  set -eu
  data=$(mktemp -d)
  base=https://huggingface.co/datasets/CohereLabs/Global-MMLU/resolve
  rev=0e619dbeb34206cd48705a1a0ea7fb21cae09993
  curl -fsSL "$base/$rev/en/dev-00000-of-00001.parquet" -o "$data/en.parquet"
  HF_HUB_OFFLINE=1 HF_DATASETS_OFFLINE=1 HF_HOME="$data/hf" \
    uv run --no-project --isolated --python 3.13 --with lm-eval==0.4.13 \
    python -I -B docs/replay_delimiter.py "$data/en.parquet"
  echo "Public data and cache remain in $data"
)
```

The reversed file should be `aligned`. The changed file should report `review` with 285 `arguments_mismatch` entries. The script checks both outcomes. It expects the default string `doc.sample_id` values and the numbered argument objects written by this release.

## 中文

英文开发集共有 285 道题。只去掉每个选项前的一个空格，题干没有变，285 个提示词哈希也都相同。按题号核对日志里的完整参数后，发现 1,140 个选项都变了。仅把文件行序倒过来，285 道题则全部通过。上面的脚本会复现这两种情况，使用模拟模型，不比较模型成绩。也可以先用[两份小样例](arguments-compare.md)离线试跑。

[Related experiment with English and French files](https://github.com/shizhen-yi/batch-proof/blob/main/docs/global-mmlu.md)
