'use strict';
// Same optional Playwright setup as tests/messages.cjs. No system clipboard writes.
const assert = require('node:assert/strict');
const { pathToFileURL } = require('node:url');
const path = require('node:path');

async function checkNote(browser, source, { zh = false, width = 390, space = false, capture } = {}) {
  const url = new URL(source);
  if (!space) url.searchParams.set('case', 'errors');
  if (zh) url.searchParams.set('lang', 'zh');
  const online = url.protocol === 'https:';
  const ctx = await browser.newContext({ offline: !online, viewport: { width, height: 844 } });
  const requests = [], faults = [];
  await ctx.route('**/*', route => {
    const req = route.request();
    if ((req.url() === url.href && req.method() === 'GET') || req.url().startsWith('data:')) return route.continue();
    requests.push(req.url());
    return route.abort();
  });
  await ctx.addInitScript(() => {
    window.notes = [];
    Object.defineProperty(navigator, 'clipboard', {
      configurable: true,
      value: { writeText(text) {
        if (window.copyBlocked) throw Error('copy unavailable');
        window.notes.push(text);
        if (window.copyPending) return new Promise(resolve => { window.completeCopy = resolve; });
        return Promise.resolve();
      } }
    });
  });
  const page = await ctx.newPage();
  page.setDefaultTimeout(online ? 20000 : 4800);
  page.on('pageerror', e => faults.push(e.message));
  const el = name => page.locator('#' + name);
  const click = name => el(name).click();
  const text = name => el(name).textContent();
  const fit = async () => {
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1 &&
      [...document.querySelectorAll('#rowNote button, #rowNote textarea, #noteDraft')].every(
        node => !node.clientWidth || node.scrollWidth <= node.clientWidth + 2)));
  };
  const lines = page.locator('#noteLines button');
  const line = n => lines.nth(n - 1);
  try {
    await page.goto(url.href);
    assert(await el('trialLink').isVisible());
    const thread = page.locator('#sampleThread a');
    assert(await thread.isHidden());
    await click('toggleOutput');
    assert(await thread.isVisible());
    assert.equal(await thread.getAttribute('href'), 'https://huggingface.co/spaces/zackshizhenyi/batch-proof/discussions/1');
    assert.equal(await thread.getAttribute('target'), '_blank');
    assert.equal(await thread.getAttribute('rel'), 'noopener noreferrer');
    assert((await text('threadHint')).includes(zh ? '公开' : 'publicly'));
    assert((await text('threadHint')).includes(zh ? '示例' : 'fictional'));
    await el('trialLink').press('Enter');
    assert(await thread.isHidden());
    await el('trialLink').press('Enter');
    assert(await thread.isVisible());
    await click('toggleOutput');
    assert(await thread.isHidden());
    await el('trialLink').press('Enter');
    assert(await el('noteReason').isVisible());
    assert.equal(await lines.count(), 4);
    assert.equal(await page.locator('#noteLines [aria-pressed="true"]').count(), 0);
    assert(await el('notePreview').isDisabled());
    await el('noteReason').fill('   ');
    assert(await el('notePreview').isDisabled());
    await line(2).press('Space');
    await line(3).click();
    assert.equal(await line(2).getAttribute('aria-pressed'), 'false');
    await line(3).click();
    assert(await el('notePreview').isDisabled());
    const header = zh ? 'Batch Proof · 四条示例请求' : 'Batch Proof · Four sample requests';
    const before = zh ? '只看错误文件 · 我会先查第 1 条请求。' : 'Errors only · I’d check request 1.';
    const after = zh ? '加上结果文件后 · 我会先查第 4 条请求。' : 'Errors + Output · I’d check request 4.';
    const observation = zh ? '第 4 条还要看任务状态吗？' : 'Should I check the job status for row 4?';
    await line(1).click();
    await el('noteReason').fill(observation);
    await click('notePreview');
    assert.equal(await text('noteDraft'), [header, before, observation].join('\n'));
    await click('toggleOutput');
    assert.equal(await el('noteReason').inputValue(), observation);
    assert(await el('noteReview').isHidden());
    assert.equal(await text('noteDraft'), '');
    assert.equal(await text('noteOther'), before);
    assert.equal(await page.locator('#noteLines [aria-pressed="true"]').count(), 0);
    await line(4).click();
    await click('toggleOutput');
    assert.equal(await line(1).getAttribute('aria-pressed'), 'true');
    assert.equal(await text('noteOther'), after);
    await line(1).click();
    await click('notePreview');
    assert.equal(await text('noteDraft'), [header, after, observation].join('\n'));
    await line(1).click();
    await click('toggleOutput');
    assert.equal(await line(4).getAttribute('aria-pressed'), 'true');
    await click('notePreview');
    assert(await el('noteReview').isVisible());
    assert(await thread.isHidden());
    await fit();
    const draft = await text('noteDraft');
    assert.equal(draft, [header, before, after, observation].join('\n'));
    if (capture) await capture(page);
    assert.deepEqual(await page.evaluate(() => window.notes), []);
    assert.deepEqual((await page.locator('#noteReview a').evaluateAll(links =>
      links.map(a => [a.href, a.target, a.rel]))), [
      ['https://github.com/shizhen-yi/batch-proof/issues/new', '_blank', 'noopener noreferrer'],
      ['https://huggingface.co/spaces/zackshizhenyi/batch-proof/discussions/1', '_blank', 'noopener noreferrer']
    ]);
    await click('noteCopy');
    assert.deepEqual(await page.evaluate(() => window.notes), [draft]);
    await click('lang');
    assert(await el('noteReview').isHidden());
    assert.equal(await text('noteDraft'), '');
    assert.equal(await el('noteReason').inputValue(), observation);
    await click('notePreview');
    assert((await text('noteDraft')).includes(zh ? 'request 4' : '第 4 条'));
    assert((await text('noteDraft')).includes(zh ? 'request 1' : '第 1 条'));
    await page.evaluate(() => { window.copyBlocked = true; });
    await click('noteCopy');
    assert((await text('noteNotice')).includes(zh ? 'manually' : '手动'));
    await click('noteDiscard');
    assert.equal(await el('noteReason').inputValue(), '');
    assert.equal(await text('noteNotice'), '');
    assert(await el('notePreview').isDisabled());
    await click('toggleOutput');
    assert.equal(await text('noteOther'), '');
    assert.equal(await page.locator('#noteLines [aria-pressed="true"]').count(), 0);
    assert(await el('notePreview').isDisabled());
    await el('noteReason').fill('<em>fiction</em> ' + 'a'.repeat(260));
    await click('notePreview');
    assert.equal(await page.locator('#noteDraft em').count(), 0);
    assert((await text('noteDraft')).includes('<em>fiction</em>'));
    await fit();
    await page.evaluate(() => { window.copyBlocked = false; window.copyPending = true; });
    await click('noteCopy');
    await el('noteReason').fill('changed');
    await page.evaluate(() => window.completeCopy());
    assert.equal(await text('noteNotice'), '');
    assert.equal(await text('noteDraft'), '');
    await click('notePreview');
    await click('noteCopy');
    await click('toggleOutput');
    await page.evaluate(() => window.completeCopy());
    assert.equal(await text('noteNotice'), '');
    assert.equal(await text('noteDraft'), '');
    await click('conflict');
    assert(await el('rowNote').isHidden());
    assert.equal(await el('noteReason').inputValue(), '');
    await click('partial');
    assert.equal(await el('rowNote').evaluate(n => n.open), false);
    if (!space) {
      await click('trialLink');
      await line(1).click();
      await el('noteReason').fill('private draft');
      await click('notePreview');
      if (width <= 820) {
        await click('useFiles');
        assert.equal(await page.evaluate(() => document.activeElement.id), 'sourceTitle');
        assert.equal(await el('noteReason').inputValue(), 'private draft');
      } else {
        assert(await el('useFiles').isHidden());
      }
      await el('requests').setInputFiles({
        name: 'local-only.jsonl', mimeType: 'application/x-ndjson',
        buffer: Buffer.from('{"custom_id":"example-id","body":{"input":"local"}}\n')
      });
      assert(await el('useFiles').isHidden());
      if (width <= 820) {
        // The example puts the result first. The next file must stay in view when that order flips.
        assert(await el('output').evaluate(node => {
          const box = node.getBoundingClientRect();
          return box.top >= 0 && box.bottom <= innerHeight;
        }));
      }
      assert(await el('rowNote').isHidden());
      assert(await thread.isHidden());
      assert.equal(await el('noteReason').inputValue(), '');
      assert.equal(await text('noteDraft'), '');
      await click('partial');
      await click('trialLink');
      assert(await el('notePreview').isDisabled());
      assert.equal(await page.locator('#noteLines [aria-pressed="true"]').count(), 0);
    }
    assert.equal(ctx.pages().length, 1);
    assert.deepEqual(faults, []);
    assert.deepEqual(requests, []);
  } finally {
    await ctx.close();
  }
}

module.exports = checkNote;
if (require.main === module) {
  const pw = require('playwright-core');
  const source = pathToFileURL(path.join(__dirname, '..', 'receipts.html')).href;
  (async () => {
    for (const kind of ['chromium', 'webkit', 'firefox']) {
      const b = await pw[kind].launch({ executablePath: process.env['PW_' + kind.toUpperCase()] });
      try {
        for (const width of [320, 1280]) for (const zh of [false, true]) {
          await checkNote(b, source, { width, zh });
          console.log('PASS', kind, width, zh ? 'zh' : 'en');
        }
      } finally { await b.close(); }
    }
  })().catch(e => { console.error(e); process.exitCode = 1; });
}
