# Batch Proof · 批量回执核对与展签校对

[核对 JSONL 回执](https://shizhen-yi.github.io/shizhen-yi/batch-proof/receipts.html?lang=zh) · [试做展签校对](https://shizhen-yi.github.io/shizhen-yi/batch-proof/?lang=zh) · [离线版](https://github.com/shizhen-yi/batch-proof/releases/latest) · [English](README.md)

**4 条请求，1 条报错，到底缺几条回执？** [先只看错误文件](https://shizhen-yi.github.io/shizhen-yi/batch-proof/receipts.html?case=errors&lang=zh)，点「加上示例结果文件」。两条乱序结果各自找到了请求，只有第 4 条仍缺回执，要另查任务状态。不用注册或填写密钥。

要核对自己的文件，从[发布页](https://github.com/shizhen-yi/batch-proof/releases/latest)下载并打开 `Batch-Receipts.html`，选同一批次的 `input_file_id`、`output_file_id`、`error_file_id` 对应的原请求、结果和错误文件。先看前四条请求的回执行号。完整索引不含编号或正文。

**编号都对，为什么把退款认成了发票？** [试试这两条请求](https://shizhen-yi.github.io/shizhen-yi/batch-proof/receipts.html?case=prepared&lang=zh)。生成编号后，两行请求被调换了。点“换回示例原文件”，退款回执仍然先到，行号表却能正确指回发票。无需上传文件或填写密钥。

只有错误文件时，选好请求和错误文件，结果文件留空，点“只核对错误回执”。[查看示例文件](examples/receipts/TRY.md#中文)。

浏览器版支持 OpenAI Batch 格式的 UTF-8 JSONL，合计最多 8 MiB，每份最多 2 万行，嵌套不超过 96 层。行号表不含编号或正文，遇到冲突就停止导出。回执匹配后仍需检查答案。大批次使用下方的 Python 脚本。

**两份文件的编号全对，为什么还要换文件？** 如果把 `{"custom_id":"r1","result":{"type":"expired"}}` 放进请求文件，网页会标出行号，命令行会返回 `receipt_in_requests`。换回提交时的请求清单再核对。[查看拦截规则](docs/receipts.md#中文)

两批任务都用了同一个编号时，拿错回执也可能显示匹配。提交新任务前，可用 [`--prepare` 生成一份独立编号的请求文件](docs/receipts.md#中文)。文件含原始提示词，务必妥善保管。已提交的批次请保留原编号。

[5 万条编号全部匹配，为什么只答对了 90%？](docs/run-mixup.md#中文) 用 Python 在本地复现四种文件组合，看看哪一次连新编号也没能拦住旧答案。

## 三条请求，三条回执，为什么还少一条？

请求是 `a、b、c`，结果文件里有 `c、a`，错误文件里又有 `a`。只数行数会漏掉 `b`，每个编号只留最后一条会掩盖 `a` 的冲突。

在仓库根目录用 Python 3.9 或更新版本运行下面的示例。脚本读取本地 [OpenAI Batch](https://developers.openai.com/api/docs/guides/batch) 格式的 JSONL 文件，无需安装依赖、联网或填写密钥。

```sh
python3 tools/reconcile.py examples/receipts/requests.jsonl examples/receipts/output.jsonl examples/receipts/errors.jsonl
```

预期退出码为 **1**。报告中 `cross_file_duplicate` 和 `missing` 各一条。只有 `c` 收到唯一可用的回执。终端只给出类型、行号和数量，不显示编号、提示词和回答。

[用四条请求试一次错批检查](examples/receipts/TRY.md#中文)。所有命令行输出文件都需要支持硬链接的私有目录和新文件名。

试试完整但乱序的结果。下面的命令按请求顺序把原始结果行写入新文件。

```sh
python3 tools/reconcile.py examples/receipts/requests.jsonl examples/receipts/complete.jsonl --ordered ordered.jsonl
```

换成自己的数据时，按请求、输出、错误的顺序传入文件。如果有错误文件，请一起提供。[文件格式、导出和限制](docs/receipts.md#中文)。回执对得上，答案仍有可能引用错行。

### 第 2 行明确失败，第 4 行还没找到回执

摘要最多显示 24 个问题。需要逐行核对时，加上 `--index`。索引只保留状态、文件类别和行号，不复制请求编号、路径、提示词或回复。

```sh
python3 tools/reconcile.py examples/receipts/partial/requests.jsonl examples/receipts/partial/output.jsonl examples/receipts/partial/errors.jsonl --index lines.jsonl
```

退出码为 1，`lines.jsonl` 里有四行。请求 1 和 3 对应结果文件的第 2 行和第 1 行。请求 2 对应错误文件第 1 行。请求 4 暂时没有对应回执。先确认两份文件是否齐全，再决定要不要重试。

### 更换编号前，先核对重试草稿

两条请求的编号都在，展签附件却被漏掉了。[试着核对两份虚构草稿](examples/receipts/TRY.md#中文)。`--compare-draft` 按你选定的原始请求做本地比对，指出改动前后的行号，不打印正文。是否重试由你判断。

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
