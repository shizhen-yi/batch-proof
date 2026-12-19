"use strict";
const $ = (id) => document.getElementById(id);
let zh = new URLSearchParams(location.search).get("lang") === "zh";
const t = (en, cn) => (zh ? cn : en);
const sample = {
  batch: "EX-07",
  revision: "R2",
  rows: [
    { id: "E1", label: "Brass compass", expected: "1832" },
    { id: "E2", label: "Pocket sundial", expected: "1856" },
    { id: "E3", label: "Field clock", expected: "1884" },
    { id: "E4", label: "Signal lamp", expected: "1886" },
  ],
};
const packet = (num, refs) => ({
  batch: sample.batch,
  revision: sample.revision,
  packetId: "PK-0" + num,
  rows: refs.map(([n, src]) => ({ id: "E" + n, sourceId: "E" + src, actual: sample.rows[src - 1].expected })),
});
const first = packet(1, [
    [1, 1],
    [2, 2],
  ]),
  second = packet(2, [
    [3, 4],
    [4, 4],
  ]),
  retry = packet(3, [[3, 3]]);
const format = (obj) => JSON.stringify(obj, null, 2);
let state = BatchProof.create(sample);
const demo = () => format(state.manifest) === format(sample);
function setCase(manifest) {
  state = BatchProof.create(manifest);
  $("manifest").value = format(state.manifest);
  const x = state.manifest.rows[0];
  $("packet").value = format(
    demo()
      ? retry
      : {
          batch: manifest.batch,
          revision: manifest.revision,
          packetId: "P1",
          rows: [{ id: x.id, sourceId: x.id, actual: x.expected }],
        },
  );
}
function element(tag, cls, text) {
  const node = document.createElement(tag);
  node.className = cls;
  if (text != null) node.textContent = text;
  return node;
}
// Keep every rejected attempt in the checkpoint. Only applied packets advance the example.
function appliedCount() {
  return state.operations.filter(op => op.status === "accepted").length;
}
function applyExample(example) {
  const ids = new Set(state.operations.map(op => op.packetId));
  let packetId = example.packetId;
  for (let n = 2; ids.has(packetId); n++) packetId = example.packetId + "-" + n;
  process({ ...example, packetId }, example === retry);
}
function process(p, recheck = false) {
  state = BatchProof.apply(state, p);
  const op = state.operations.at(-1);
  // Replay preserves the original outcome, even when that outcome was a rejection.
  const original = op.status === "idempotent"
    ? state.operations.find(item => item.packetId === op.packetId)
    : op;
  if (original.status === "rejected") {
    const codes = [...new Set(original.issues.map(issue => issue.code))];
    const message = codes.map(explain).join(" ");
    const prefix = op.status === "idempotent"
      ? t("Still rejected. ", "仍未接收。")
      : t("Packet rejected. ", "结果包未接收。");
    const hint = op.packetId && !codes.includes("PACKET_ID_CONFLICT")
      ? t(" Send corrections with a new packetId.", " 更正后请使用新的 packetId。")
      : "";
    render(prefix + message + hint);
    return;
  }
  if (op.status === "idempotent") {
    render(t("Already applied. Rows unchanged.", "已接收过这个结果包，记录未变。"));
    return;
  }
  const codes = [...new Set(op.issues.map(issue => issue.code))];
  if (codes.length) {
    render(codes.map(explain).join(" "));
  } else if (recheck) {
    render(BatchProof.report(state).ready
      ? t("E3 now matches. Export the four labels above.", "E3 已匹配，可在上方导出四条展签。")
      : t("E3 now matches. Check the remaining rows before exporting.", "E3 已匹配，请核对其余行再导出。"));
  } else {
    render(t("Packet applied.", "结果包已接收。"));
  }
}
function render(note = "") {
  const r = BatchProof.report(state),
    fixed = demo(),
    n = appliedCount();
  document.documentElement.lang = zh ? "zh-CN" : "en";
  document.title = t("Batch Proof · Exhibition records", "Batch Proof · 展签校对");
  const words = {
    lang: t("中文", "English"),
    edition: t("EXHIBITION RECORDS   /   07", "展览档案   /   07"),
    tag: fixed
      ? t("Sample catalogue · 4 objects", "虚构目录 · 四件展品")
      : state.manifest.batch +
        "   /   " +
        state.manifest.revision +
        "   ·   " +
        (fixed ? t("TIMEKEEPERS", "计时器具展") : t("CUSTOM", "自定义")),
    heading: fixed
      ? t("Which year belongs on the clock?", "这只钟的展签上，该印哪一年？")
      : t("Check the source for every row.", "逐行核对来源。"),
    lead: fixed
      ? t(
          "1886 appears twice. Check the clock against its own record before you print the labels.",
          "两张展签都写着 1886 年。付印前，先对照钟表自己的那条记录。",
        )
      : t(
          "Load each packet below. Both the source ID and the text must match the manifest.",
          "在下方加载每批结果，同时核对来源编号和原文。",
        ),
    count: r.done + " / " + r.total + t(" verified", " 条已核验"),
    lock: r.ready ? t("Ready for export", "可以交付") : t("Export locked", "暂不可交付"),
    deliver: t("Export JSON ↓", "导出 JSON ↓"),
    begin: t("Replay from start", "从头回放示例"),
    next: n === 0 ? t("Apply batch 1 →", "输入第一批 →") : t("Apply batch 2 →", "输入第二批 →"),
    save: t("Save checkpoint", "保存检查点"),
    restore: t("Restore checkpoint", "恢复检查点"),
    openCopy: t("Open with saved manifest…", "从内嵌底稿打开…"),
    recoverTitle: t("Replace this session?", "替换当前进度？"),
    recoverWarning: t(
      "The file passed a replay with its own manifest. Verify its source before use. Replacing this session clears unsaved edits in both JSON fields.",
      "操作历史能按文件内的底稿重放。底稿来源未经核实。替换后，两个 JSON 输入框中未保存的修改也将清除。",
    ),
    keepCurrent: t("Keep current", "保留当前进度"),
    replaceSession: t("Replace session", "替换进度"),
    notice: note,
    sim:
      t("LOCAL SIMULATION   /   ", "本地模拟   /   ") +
      n +
      t(" packet attempts · No model call", " 次批次处理 · 未调用模型"),
    more: t("Inspect JSON or try your own manifest", "查看 JSON 或载入自己的底稿"),
    labelM: t("Manifest · creating a case clears current progress", "底稿 · 新建会清空当前进度"),
    labelP: t("Packet · one or more rows", "批次 · 可提交一行或多行"),
    apply: t("Apply packet", "应用批次"),
    create: t("Start new case", "创建新案例"),
    method: t(
      "Exact matches only. The checker cannot tell if the original catalogue is wrong. Restore checks the loaded manifest. If you lost it, open with the saved manifest and verify its source. Checkpoints include all submitted packets. Keep private records off public issue trackers.",
      "仅核对来源和原文是否匹配，底稿本身仍须人工确认。“恢复检查点”会对照当前底稿。如果原文件丢失，可从内嵌底稿打开，请先确认文件来源。检查点包含全部输入批次，请勿将私人记录上传至公开讨论区。",
    ),
    traceKicker: t("TRACE THE SOURCE LABEL", "追溯原始展签"),
    traceTitle: t("The date came from the lamp.", "这个年份来自信号灯。"),
    traceLead: t(
      "E3 should read 1884. The failed packet returned 1886 and pointed to E4. Compare the two independent source labels before accepting the retry.",
      "E3 应为 1884。失败批次返回 1886，并指向 E4。接受重核前，先对照两张独立原始展签。",
    ),
    traceE3Text: t("Manifest source · the field clock record", "底稿来源 · 野外钟记录"),
    traceE4Text: t("Manifest source · the signal lamp record", "底稿来源 · 信号灯记录"),
    traceE3Btn: t("Trace E3 → E4", "追溯 E3 → E4"),
    traceCompareBtn: t("Compare independently", "独立对照"),
  };
  for (const [id, word] of Object.entries(words)) $(id).textContent = word;
  if (!$('tracePresetBtn')) {
    const b = element('button', '', '');
    b.id = 'tracePresetBtn';
    $('traceActions').append(b);
    const pre = document.createElement('pre');
    pre.id = 'tracePresetData'; pre.hidden = true;
    $('trace').insertBefore(pre, $('traceResult'));
    b.onclick = () => {
      const preset = { batch: sample.batch, revision: sample.revision, packetId: 'PK-YEAR-ONLY', rows: [{ id: 'E3', sourceId: 'E4', actual: '1884' }] };
      const checked = BatchProof.report(BatchProof.apply(BatchProof.create(sample), preset));
      pre.hidden = false; pre.textContent = format(preset);
      $('traceResult').textContent = t('Preview only: the real checker reports ' + checked.issues[0].code + '. 1886 → 1884 changes the year, but E3 still points to E4. Your current packet and edits were left untouched.', '仅预览：真实核对结果为 ' + checked.issues[0].code + '。1886 → 1884 只改了年份，E3 仍指向 E4。当前批次和编辑内容均未改动。');
    };
  }
  $('tracePresetBtn').textContent = t('Show year-only correction', '显示只改年份的预设');
  $("deliver").disabled = !r.ready;
  $("lock").classList.toggle("ready", r.ready);
  $("next").hidden = !(
    fixed &&
    (n === 0 || (n === 1 && state.rows[0].status === "ok" && state.rows[2].status === "pending"))
  );
  $("columns").replaceChildren(
    ...(zh
      ? ["编号", "展品 / 字段", "底稿", "返回值", "核对"]
      : ["ID", "Object / Field", "Source", "Received", "Proof"]
    ).map((v) => element("span", "", v)),
  );
  $("rows").replaceChildren();
  state.rows.forEach((x, i) => {
    const row = element("article", "line " + x.status);
    const title = fixed && zh ? ["黄铜罗盘", "袖珍日晷", "野外钟", "信号灯"][i] : x.label;
    const expected = element("div", "value", x.expected),
      actual = element("div", "value actual", x.actual ?? "—");
    expected.prepend(element("span", "mobile", t("Source", "底稿")));
    actual.prepend(element("span", "mobile", t("Received", "返回值")));
    if (x.sourceId && x.sourceId !== x.id)
      actual.append(element("small", "", t("↳ from ", "↳ 来自 ") + x.sourceId));
    const status = element(
      "div",
      "status",
      x.status === "ok"
        ? t("✓ Match", "✓ 一致")
        : x.status === "blocked"
          ? t("Hold", "待核对")
          : t("Pending", "未返回"),
    );
    if (
      x.status === "blocked" &&
      fixed &&
      x.id === "E3"
    ) {
      const btn = element("button", "stamp", t("Retry E3", "重核 E3"));
      btn.id = "retry";
      btn.onclick = () => attempt(() => applyExample(retry));
      status.replaceChildren(btn);
    }
    row.append(element("div", "id", x.id), element("div", "title", title), expected, actual, status);
    $("rows").append(row);
  });
  traceRender(fixed, r.ready);
  $("exportPreview").hidden = !r.ready;
  $("exportPreview").open = false;
  $("exportHint").textContent = t("Preview the JSON before exporting", "查看即将导出的 JSON");
  $("exportData").textContent = r.ready ? format(BatchProof.deliver(state)) : "";
}
function download(obj, name) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([format(obj)], { type: "application/json" }));
  a.download = "batch-proof-" + name + ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 3000);
}
const errorCopy = {
  BATCH_MISMATCH: [
    "Wrong batch. Save your progress, then load the matching manifest.",
    "批次不符。请先保存进度，再载入对应批次的底稿。",
  ],
  REVISION_MISMATCH: [
    "Wrong version. Use a packet and manifest from the same revision.",
    "版本不一致。请找出同一版本的结果包和底稿。",
  ],
  PACKET_ID_CONFLICT: [
    "This packetId already refers to different content. Check the original or send the correction with a new packetId.",
    "这个 packetId 已用于另一份内容。请核对原件，更正时使用新的 packetId。",
  ],
  INVALID_PACKET: [
    "Check batch, revision, packetId and rows. Supply at least one result row.",
    "请检查 batch、revision 和 packetId，并在 rows 中提供至少一条结果。",
  ],
  INVALID_PACKET_ROW: [
    "Check each result row. The id, sourceId and actual fields must all contain text.",
    "请检查每条结果。id、sourceId 和 actual 都要填写非空文本。",
  ],
  DUPLICATE_PACKET_ID: [
    "Include each row ID once. Resolve any conflicting values first.",
    "行编号重复。请先核对是否有冲突，每个编号只保留一条结果。",
  ],
  UNKNOWN_ROW: [
    "A row is missing from this manifest. Check the row ID and the matching manifest.",
    "底稿中没有这个行编号。请核对行编号和对应底稿。",
  ],
  SOURCE_MISMATCH: [
    "A row cites a different source. Recheck its own record and resubmit with a new packetId.",
    "有行引用了其他来源。请按该行自己的原始记录核对，再用新的 packetId 提交。",
  ],
  TEXT_MISMATCH: [
    "A value differs from the source. Compare the exact text and retry with a new packetId.",
    "返回值与原文不符。请逐字核对，再用新的 packetId 提交。",
  ],
  INVALID_MANIFEST: [
    "Check batch and revision. Include at least one row in the manifest.",
    "请检查底稿中的 batch 和 revision，至少提供一行。",
  ],
  INVALID_MANIFEST_ROW: [
    "Each manifest row needs nonempty text for id, label and expected.",
    "底稿每行的 id、label 和 expected 都要填写非空文本。",
  ],
  DUPLICATE_MANIFEST_ID: [
    "Two manifest rows share an ID. Verify the original records and give each one its own ID.",
    "底稿行编号重复。请核对原始记录，确保每行编号唯一。",
  ],
  INVALID_JSON: [
    "Could not read JSON. Check double quotes, commas and closing brackets.",
    "无法读取 JSON。请检查双引号、逗号和成对的括号。",
  ],
  INVALID_CHECKPOINT: [
    "Choose a Batch Proof checkpoint saved with this tool. A delivery file cannot restore progress.",
    "请选择本工具保存的检查点。交付文件无法恢复进度。",
  ],
  CHECKPOINT_TAMPERED: [
    "The history did not replay consistently. Try an unedited checkpoint from the same manifest.",
    "历史重放结果不一致。请使用同一底稿下未经编辑的检查点。",
  ],
  MANIFEST_MISMATCH: [
    "Save your progress. Load the original manifest first, or open with the saved manifest after checking its source.",
    "请先保存当前进度，载入原底稿后再恢复。也可以确认文件来源后从内嵌底稿打开。",
  ],
  LIMIT_EXCEEDED: [
    "The input or history exceeds a limit. Save your current work and split the batch into smaller groups.",
    "输入或历史记录超过限制。请先保存当前进度，再拆成较小的批次。",
  ],
  FILE_TOO_LARGE: [
    "This file is too large to open. Use a smaller input.",
    "文件太大，无法打开。请换用更小的文件。",
  ],
  NOT_READY: [
    "Resolve every pending or held row before exporting.",
    "请先处理所有未返回和待核对的行，再导出。",
  ],
};
function explain(code) {
  const copy = errorCopy[code] || [
    "Could not apply this input. Check the format and try again.",
    "未能应用输入。请检查格式后重试。",
  ];
  return t(...copy) + " [" + code + "]";
}
function message(e) {
  const code = e instanceof SyntaxError ? "INVALID_JSON" : e?.code;
  $("notice").textContent = explain(Object.hasOwn(errorCopy, code) ? code : "INPUT_ERROR");
}
function attempt(fn) {
  try {
    fn();
  } catch (e) {
    message(e);
  }
}
function parse(s) {
  if (s.length > 5000000) throw Error(t("File too large", "文件过大"));
  return JSON.parse(s);
}
$("lang").onclick = () => {
  zh = !zh;
  render();
};
$("begin").onclick = () => {
  setCase(sample);
  render(t("Ready for batch 1.", "请载入第一批。"));
};
$("next").onclick = () => attempt(() => applyExample(appliedCount() ? second : first));
$("save").onclick = () => download(BatchProof.checkpoint(state), "checkpoint");
$("deliver").onclick = () => attempt(() => download(BatchProof.deliver(state), "delivery"));
$("restore").onclick = () => $("file").click();
$("openCopy").onclick = () => $("copyFile").click();
let latestRead = 0;
let pendingCopy = null;
const recovery = $("recovery");
function discardCopy() {
  pendingCopy = null;
  if (recovery.open) recovery.close();
}
$("keepCurrent").onclick = discardCopy;
recovery.oncancel = () => { pendingCopy = null; };
$("replaceSession").onclick = () => {
  const candidate = pendingCopy;
  discardCopy();
  if (!candidate || !candidate.current()) return;
  state = candidate.replayed;
  $("manifest").value = format(state.manifest);
  $("packet").value = demo() ? format(retry) : "";
  render(t("Opened with the saved manifest. Check the original source before delivery.",
    "已从内嵌底稿打开。交付前请核对原始来源。"));
};

async function readCheckpoint(input, useSaved) {
  const f = input.files[0];
  input.value = "";
  if (!f) return;
  discardCopy();
  const request = ++latestRead;
  const before = state;
  const original = $("manifest").value;
  const packet = $("packet").value;
  const current = () => request === latestRead && state === before &&
    original === $("manifest").value && packet === $("packet").value;
  try {
    if (f.size > 5000000) throw Object.assign(new Error("file too large"), { code: "FILE_TOO_LARGE" });
    const text = await f.text();
    if (!current()) return;
    const cp = parse(text);
    const replayed = BatchProof.restore(useSaved ? cp?.manifest : state.manifest, cp);
    if (!useSaved) {
      state = replayed;
      render(t("Checkpoint replayed.", "已重放检查点。"));
      return;
    }
    const { done, total } = BatchProof.report(replayed);
    const attempts = replayed.operations.length;
    $("recoverMeta").textContent = t(
      "Saved file · " + done + " / " + total + " matched · " + attempts + (attempts === 1 ? " attempt" : " attempts"),
      "文件进度 · " + done + " / " + total + " 条匹配 · 提交 " + attempts + " 次",
    );
    pendingCopy = { current, replayed };
    recovery.showModal();
  } catch (err) {
    if (current()) {
      discardCopy();
      message(err);
    }
  }
}
$("file").onchange = e => readCheckpoint(e.target, false);
$("copyFile").onchange = e => readCheckpoint(e.target, true);
$("apply").onclick = () => {
  attempt(() => process(parse($("packet").value)));
  const notice = $("notice");
  if (notice.getBoundingClientRect().top < 0) notice.scrollIntoView({ block: "nearest" });
};
$("create").onclick = () =>
  attempt(() => {
    setCase(parse($("manifest").value));
    render();
  });
setCase(sample);
state = BatchProof.apply(BatchProof.apply(state, first), second);
function traceRender(fixed, ready) {
  const e3 = state.rows.find((row) => row.id === "E3");
  const mismatch = fixed && e3?.sourceId === "E4" && e3.actual === "1886";
  const traced =
    fixed &&
    state.submissions.some(
      ({ packet }, i) =>
        state.operations[i]?.status === "accepted" &&
        packet.rows.some((x) => x.id === "E3" && x.sourceId === "E4" && x.actual === "1886"),
    );
  const show = mismatch || (traced && ready);
  $("trace").hidden = !show;
  const mobile = $("mobilePrimary");
  mobile.hidden = !fixed || (!ready && !$("retry"));
  mobile.textContent = ready ? t("Export JSON ↓", "导出 JSON ↓") : t("Retry E3", "重核 E3");
  mobile.onclick = () => {
    if (ready) return $("deliver").click();
    $("retry")?.click();
    $("count").scrollIntoView({ block: "center" });
  };
  if (!show) return;
  $("trace").classList.toggle("trace-done", ready);
  $("trace").classList.remove("trace-active");
  $("traceE3").querySelector("span").textContent = t("E3 · FIELD CLOCK", "E3 · 野外钟");
  $("traceE4").querySelector("span").textContent = t("E4 · SIGNAL LAMP", "E4 · 信号灯");
  $("traceStamp").textContent = ready ? t("4 / 4 VERIFIED", "全部核验通过") : t("CHECK SOURCE", "核对来源");
  $("traceResult").textContent = ready
    ? t(
        "E3 now matches its own source, 1884. All four records can be exported.",
        "E3 已与 1884 年的原始记录一致，可以导出全部四条。",
      )
    : t("Trace the two records to see where the date came from.", "对照两条记录，找到年份的来源。");
  $("traceActions").hidden = ready;
  $("traceFeedback").hidden = !ready;
  $("traceFeedback").textContent = t("Which clue helped you spot it? ↗", "哪条线索帮你发现了错行？ ↗");
  $("traceFeedback").href =
    "https://shizhen-yi.github.io/shizhen-yi/feedback/?project=P07" + t("&lang=en", "");
  if (ready) {
    $("traceTitle").textContent = t(
      "The clock now matches its own record.",
      "野外钟的年份已与原始记录一致。",
    );
    $("traceLead").textContent = t(
      "The clock and the lamp now have separate dates.",
      "野外钟和信号灯已分别对应各自的年份。",
    );
  }
}
$("traceE3Btn").onclick = () => {
  $("trace").classList.add("trace-active");
  $("traceResult").textContent = t(
    "The clock received 1886 from E4. Retry E3 using the clock’s own entry.",
    "野外钟借用了 E4 的 1886 年。用 E3 自己的底稿重试。",
  );
};
$("traceCompareBtn").onclick = () => {
  $("trace").classList.remove("trace-active");
  $("traceResult").textContent = t(
    "Independent comparison: E3 = 1884, E4 = 1886. Both dates exist in the catalogue. Only one belongs to the clock.",
    "独立对照，E3 为 1884，E4 为 1886。两年都出现在目录里，只有前者属于野外钟。",
  );
};
render();
