# Batch Proof · 展签校对

[在线体验](https://shizhen-yi.github.io/shizhen-yi/batch-proof/?lang=zh) · [下载离线文件](https://github.com/shizhen-yi/batch-proof/releases/latest) · [English](README.md)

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

可以输入自己的底稿和批次。恢复自定义检查点前，请先加载同一底稿。重放只能检查操作历史是否一致，不能验证文件作者。检查点含提交过的内容，请勿上传私人资料。[接口与规则](docs/engine.md)

[反馈试用过程](https://shizhen-yi.github.io/shizhen-yi/feedback/?project=P07) · [构建与验证](README.md#run-it-locally)
