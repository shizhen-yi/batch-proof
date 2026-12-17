# BatchProof engine / 批次对账核心

This is the release contract for the small, browser-safe Batch Proof product. The UI is deliberately a simulation: it reads local textareas and files only, and makes no network requests.

纯 JavaScript、无网络、无依赖的不可变状态机。它用于核验 AI 生成的批次文本是否逐条忠实于原始 manifest。

## Contract / 接口

- `create(manifest) -> state`: manifest 形如 `{batch, revision, rows:[{id,label,expected}]}`；ID 必须唯一。
- `apply(state, packet) -> newState`: packet 形如 `{batch,revision,packetId,rows:[{id,sourceId,actual}]}`。不会修改旧 state。
- `report(state) -> {ready,done,total,rows,issues}`：行状态为 `pending`、`ok` 或 `blocked`。`rows` 保留 `sourceId` 与 `packetId` provenance；`ready` 只在非空 manifest 的每行均为 `ok` 时为真。
- `checkpoint(state) -> object`: 只含 JSON 数据（manifest、提交序列、操作记录）。
- `restore(manifest, checkpointObject) -> state`: 重新提交并严格比较操作历史；不信任 checkpoint 的 `ready` 或行结果。
- `deliver(state) -> object`: ready 为 false 时抛出 `NOT_READY`，否则返回可交付 JSON。

`deliver` 返回的每行同样包含 `sourceId` 与 `packetId`，因此交付结果不会丢失来源链路。

## Rules / 规则

批次或 revision 不一致、未知行、重复行、无效结构会拒绝该 packet；拒绝不会覆盖已有正确结果。每行都必须 `sourceId === id` 且 `actual === expected`，所以混入另一展品内容只阻断该行，不影响其它正确行。新的 packet 可以修正既有行。相同 packetId 和相同内容是 `idempotent`；相同 packetId 的不同内容是 `rejected`（`PACKET_ID_CONFLICT`），绝不覆盖。

空 manifest、空 packet、空 ID、非字符串字段和超长字段都会被拒绝；未知字段不会进入核对结果，检查点会保留原始批次。核心限制 manifest/packet 最多 500 行、单个 packet 序列化后最多 1,048,576 个 UTF-16 代码单元、操作历史最多 5,000 次，防止无界重放。

所有 apply 尝试都写入操作记录，便于 checkpoint 之后复核。Node 使用 `require('./engine.js')`，浏览器使用 `globalThis.BatchProof`。

## Replay is a consistency check

`restore` does not treat a saved `ready` flag, row result, or status as authoritative. It creates a fresh state from the supplied manifest, re-applies every saved submission in order, and compares the resulting deterministic operation history with the saved history. A mismatch raises `CHECKPOINT_TAMPERED`. This is an integrity/consistency check for this simulated workflow, not a cryptographic signature or proof against a hostile storage system.

The standalone builder (`python3 tools/standalone.py batch-proof-standalone.html`) inlines the three local assets into one offline HTML file. It performs no downloads.

## Status codes / 状态码

`INVALID_MANIFEST`, `INVALID_MANIFEST_ROW`, `DUPLICATE_MANIFEST_ID`, `INVALID_PACKET`, `INVALID_PACKET_ROW`, `BATCH_MISMATCH`, `REVISION_MISMATCH`, `UNKNOWN_ROW`, `DUPLICATE_PACKET_ID`, `PACKET_ID_CONFLICT`, `SOURCE_MISMATCH`, `TEXT_MISMATCH`, `LIMIT_EXCEEDED`, `NOT_READY`, `CHECKPOINT_TAMPERED`, `MANIFEST_MISMATCH`。
