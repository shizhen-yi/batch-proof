# Batch Proof · 批量回执核对与展签校对

[English](README.md) · [10 秒实录](#聊天请求为什么收到了两个分数) · [核对自己的文件](#核对自己的文件) · [试跑两条评测日志](https://shizhen-yi.github.io/shizhen-yi/batch-proof/space/?lang=zh) · [Python 命令行](#python-命令行) · [试做展签校对](https://shizhen-yi.github.io/shizhen-yi/batch-proof/?lang=zh)

OpenAI Batch API 的结果顺序乱了？Batch Proof 在本地按 `custom_id` 把结果和错误逐条对应到原始 JSONL 请求。答案质量需要另行判断。

## 四条请求，一条报错。其余三条呢？

**[打开四条虚构请求 →](https://shizhen-yi.github.io/shizhen-yi/batch-proof/receipts.html?case=errors&lang=zh)** 无需注册或填写 API 密钥。

错误文件里只有第 2 条。展开「你会先查哪条请求？」选一个行号，点「加上示例结果文件」后再选一次。你的选择变了吗？[在 Hugging Face 留下行号和理由](https://huggingface.co/spaces/zackshizhenyi/batch-proof/discussions/1)。回复公开可见，请只谈示例。

**[拿错了错误文件，先查哪一行？](https://shizhen-yi.github.io/shizhen-yi/batch-proof/receipts.html?case=unexpected&lang=zh)** 第 2、4 条都缺回执，错误文件里却多了一个从未提交的编号。点「换回正确的错误文件」，看看还缺哪条。[用 SQLite 只看异常行](docs/datasette-exceptions.md)。

**拿错文件，分数怎么没变？** 用同一份模拟答案核对 Global-MMLU 英法开发集，285 道题里，两边都答对了 73 道。[在线试试](https://zackshizhenyi-batch-proof.static.hf.space/?case=global-mmlu&lang=zh)，先选「全部选 B」，再勾选「每批请求单独编号」。[用原题号复现](docs/global-mmlu.md#中文)。

## 聊天请求为什么收到了两个分数？

**[看 10 秒实录，动手换一次请求文件](https://shizhen-yi.github.io/shizhen-yi/batch-proof/chat-or-scores.html?lang=zh)**。网页已备好虚构样例。保留 `results.jsonl`，把 `chat.jsonl` 换成 `score.jsonl`，看导出按钮和行号怎么变。[只看英文视频（MP4）](https://shizhen-yi.github.io/shizhen-yi/batch-proof/chat-or-scores.mp4)

[![批量核对器拦住了两条回执。请求是聊天，结果却是分数。点击观看 10 秒英文实录。](docs/chat-or-scores.png)](https://shizhen-yi.github.io/shizhen-yi/batch-proof/chat-or-scores.html?lang=zh)

[用同一份结果试试两份请求](examples/receipts/TRY.md#两个编号都对为什么拿到了分数)。[查看能识别的类型](docs/receipts.md#聊天请求配上了评分结果)。

## 核对自己的文件

从[发布页](https://github.com/shizhen-yi/batch-proof/releases/latest)下载 `Batch-Receipts.html`，离线打开。也可以[直接打开网页版](https://shizhen-yi.github.io/shizhen-yi/batch-proof/receipts.html?lang=zh)。

1. 选择同一批次的原始请求文件（`input_file_id`），再加上能取得的结果文件（`output_file_id`）和错误文件（`error_file_id`）。
2. 只有原始请求和错误文件时，结果文件留空，点「只核对错误回执」。有结果文件时，点「核对回执」。
3. 先看前四条请求的回执行号，再保存完整索引。索引包含行号和状态，不含编号或正文。遇到冲突会停止导出。

缺回执只说明在所选文件里没找到匹配项。决定是否重试前，先查任务状态和文件是否齐全。浏览器支持 UTF-8 JSONL，合计最多 8 MiB，每份最多 2 万行，嵌套不超过 96 层。大批次请用 Python。[查看示例文件](examples/receipts/TRY.md#中文)

[两条回执都是 HTTP 200，答案也都是 Paris。哪一条需要复核？](https://shizhen-yi.github.io/shizhen-yi/batch-proof/receipts.html?case=finish&lang=zh) 评分前，看看原始回执里的 `finish_reason`。

## Python 命令行

使用 Python 3.9 或更新版本，在仓库根目录运行。也可以解压 [`Batch-Receipts-CLI.zip`](https://github.com/shizhen-yi/batch-proof/releases/latest)，进入包含 `tools` 和 `examples` 的目录。无需安装依赖、联网或填写密钥。

下面两条命令的预期退出码都是 **1**（`review`，需要复核）。先只看错误文件，摘要会显示一条错误、三条缺回执。

```sh
python3 tools/reconcile.py examples/receipts/partial/requests.jsonl --errors-only examples/receipts/partial/errors.jsonl
```

### 第 2 行明确失败，第 4 行还没找到回执

再加上结果文件。摘要最多列出 24 个问题，`--index` 会把每条请求的对应关系都写入文件。请在支持硬链接的私有目录里使用新文件名。

```sh
python3 tools/reconcile.py examples/receipts/partial/requests.jsonl examples/receipts/partial/output.jsonl examples/receipts/partial/errors.jsonl --index four-lines.jsonl
```

打开 `four-lines.jsonl`，与浏览器里的行号对照。索引省略了路径、编号、提示词和回复。

| 请求行号 | 对应回执 | 状态 |
| --- | --- | --- |
| 1 | 结果文件第 2 行 | `received` |
| 2 | 错误文件第 1 行 | `error` |
| 3 | 结果文件第 1 行 | `received` |
| 4 | 未找到 | `missing` |

[查看夜间质检 Notebook](examples/nightly-qa.ipynb) · [在 Colab 运行](https://colab.research.google.com/github/shizhen-yi/batch-proof/blob/main/examples/nightly-qa.ipynb)。OpenAI Cookbook 的 10 条请求，配上 9 行模拟输出和 1 行错误，哪一条没有回执？无需 API 密钥。

### 更换编号前，先核对重试草稿

两条请求的编号都在，展签附件却被漏掉了。[试着核对两份虚构草稿](examples/receipts/TRY.md#中文)。`--compare-draft` 按你选定的原始请求做本地比对，指出改动前后的行号，不打印正文。是否重试由你判断。

### 285 个提示词哈希都一样，输入也一样吗？

只删掉选项前的一个空格，1,140 个选项全变了。**[用两条虚构日志试跑 Python](https://shizhen-yi.github.io/shizhen-yi/batch-proof/space/?lang=zh)**。先按默认设置运行，再只取消「删掉 B 前的空格」。两行仍然倒着排，结果有什么变化？复制结果，加一句你的观察，就能回到原帖讨论。

[复现全部 285 题](docs/replay-delimiter.md#中文)，或用下方命令[在本地比较](docs/arguments-compare.md#中文)。小样例里有一处变化，预期退出码为 **1**。

```sh
python3 tools/compare_arguments.py examples/arguments/expected.jsonl examples/arguments/candidate.jsonl
```

## 编号对上了，文件却拿错了

**编号都对，为什么把退款认成了发票？** [试试这两条请求](https://shizhen-yi.github.io/shizhen-yi/batch-proof/receipts.html?case=prepared&lang=zh)。生成编号后，两行请求被调换了。点“换回示例原文件”，退款回执仍然先到，行号表却能正确指回发票。无需上传文件或填写密钥。

**检查文件类型。** 如果把 `{"custom_id":"r1","result":{"type":"expired"}}` 放进请求文件，网页会标出行号，命令行会返回 `receipt_in_requests`。换回提交时的请求清单再核对。[查看拦截规则](docs/receipts.md#中文)

两批任务都用了同一个编号时，拿错回执也可能显示匹配。提交新任务前，可用 [`--prepare` 生成一份独立编号的请求文件](docs/receipts.md#中文)。文件含原始提示词，务必妥善保管。已提交的批次请保留原编号。

[5 万条编号全部匹配，为什么只答对了 90%？](docs/run-mixup.md#中文) 用 Python 在本地复现四种文件组合，看看哪一次连新编号也没能拦住旧答案。

## 三条请求，三条回执，为什么还少一条？

**后面两条命令要在[完整仓库](https://github.com/shizhen-yi/batch-proof)的根目录运行。** CLI 压缩包里没有这组三条请求的示例。

请求是 `a、b、c`，结果文件里有 `c、a`，错误文件里又有 `a`。只数行数会漏掉 `b`，每个编号只留最后一条会掩盖 `a` 的冲突。

```sh
python3 tools/reconcile.py examples/receipts/requests.jsonl examples/receipts/output.jsonl examples/receipts/errors.jsonl
```

预期退出码为 **1**。报告中 `cross_file_duplicate` 和 `missing` 各一条。只有 `c` 收到唯一可用的回执。终端只给出类型、行号和数量，不显示编号、提示词和回答。

试试完整但乱序的结果。下面的命令按请求顺序把原始结果行写入新文件。

```sh
python3 tools/reconcile.py examples/receipts/requests.jsonl examples/receipts/complete.jsonl --ordered ordered.jsonl
```

换成自己的数据时，按请求、输出、错误的顺序传入文件。如果有错误文件，请一起提供。[文件格式、导出和限制](docs/receipts.md#中文)。回执对得上，答案仍有可能引用错行。

[OpenAI Batch 文件格式](https://developers.openai.com/api/docs/guides/batch) · [用四条请求试一次错批检查](examples/receipts/TRY.md#中文)

## 用浏览器核对答案和来源

**草稿把野外钟写成了 1886 年。** 这个年份确实在底稿里，却属于下一行的信号灯。先看清来源为什么错，再预览只把 1886 改成 1884、故意保留错误来源编号的修正。四条都收到了，第三条仍然不能交付。

![野外钟与信号灯对应不同来源行](docs/source-trace-zh.png)

**[在浏览器里追溯来源 →](https://shizhen-yi.github.io/shizhen-yi/batch-proof/?lang=zh#trace)** 点“显示只改年份的预设”看 `SOURCE_MISMATCH`，当前数据不变。再点“重核 E3”。只有文字和来源同时对应同一行，导出才会解锁。

## 试一次中断恢复

1. 点“重核 E3”，只修正第三条。先预览 JSON，再导出，核对年份、来源和批次。
2. 点“从头回放示例”，输入第一批后保存检查点。刷新页面，恢复检查点，再输入第二批。
3. 打开下方 JSON 编辑区。把结果包的 `packetId` 改成 `TEST-1`，把 `revision` 改成 `R1`，连续应用两次。示例底稿是 `R2`，两次都会提示版本不符，校对进度保持原样。检查点里会留下拒收记录。

实际遇到版本不符，请先保存进度，再寻找相应版本的底稿。更正结果包内容后，请使用新的 `packetId`。

## 适用范围

这是虚构展览的本地模拟，使用预先写好的批次，不调用模型。它适合逐字核对的事实字段。底稿写错时，全部匹配也可能得出错误结论。

可以输入自己的底稿和批次。“恢复检查点”会将文件和当前底稿对照。重放只能检查操作历史是否一致，不能验证文件作者。检查点含提交过的内容，请勿上传私人资料。[接口与规则](docs/engine.md)

[反馈试用过程](https://shizhen-yi.github.io/shizhen-yi/feedback/?project=P07) · [构建与验证](README.md#run-it-locally)

### 刷新后找不到原底稿怎么办？

选“从内嵌底稿打开…”。工具会先用检查点内的底稿重放历史。看清匹配条数、提交次数后，选择保留当前进度或替换进度。替换会清除输入框里未保存的修改。取消或重放失败都会保留当前进度。如果手里有原底稿，请先载入，再用“恢复检查点”做独立比对。

如果有人同时改过底稿和历史，文件内部仍可能一致。交付前请核对原始来源。

## 许可协议

Batch Proof 的自有代码采用 [MIT 许可证](LICENSE)。第三方材料和数据集仍适用各自的原有条款。
