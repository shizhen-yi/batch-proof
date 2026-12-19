'use strict';
// Run with the same browser environment as tests/browser.cjs.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const pw = require('playwright-core');

const target = process.argv[2] || path.join(__dirname, '..', 'index.html');
const source = target.startsWith('https://') ? target : pathToFileURL(path.resolve(target)).href;
const online = source.startsWith('https://');

async function run(browser, kind, lang, width) {
  const url = new URL(source);
  url.searchParams.set('lang', lang);
  const page = await browser.newPage({ viewport: {width, height: 880}, offline: !online, acceptDownloads: true });
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('request', request => {
    if (/^https?:/.test(request.url()) && (!online || request.method() !== 'GET' ||
        !request.url().startsWith(new URL('.', url).href))) errors.push(request.url());
  });
  page.setDefaultTimeout(online ? 18000 : 4500);
  await page.goto(url.href);
  const click = id => page.locator('#' + id).click();
  const status = () => page.locator('#notice').textContent();
  const count = () => page.locator('#count').textContent();
  const send = async value => {
    await page.fill('#packet', typeof value === 'string' ? value : JSON.stringify(value));
    await click('apply');
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    return status();
  };
  const packet = {
    batch: 'WRONG-BATCH', revision: 'R2', packetId: 'PK-03',
    rows: [{id: 'E3', sourceId: 'E3', actual: '1884'}],
  };
  const zh = lang === 'zh';
  const before = await count();
  assert.match(before, /^3 \/ 4/);
  await click('more');
  const mismatch = await send(packet);
  assert.match(mismatch, /BATCH_MISMATCH/);
  assert.doesNotMatch(mismatch, /WRONG-BATCH/);
  assert.match(mismatch, zh ? /保存进度.*底稿/ : /Save your progress.*matching manifest/);
  const repeat = await send(packet);
  assert.match(repeat, /BATCH_MISMATCH/);
  assert.match(repeat, zh ? /仍未接收/ : /Still rejected/);
  const changed = await send({...packet, batch: 'EX-07'});
  assert.match(changed, /PACKET_ID_CONFLICT/);
  assert.match(changed, zh ? /新的 packetId/ : /new packetId/);
  const invalid = await send('{"batch":');
  assert.match(invalid, /INVALID_JSON/);
  assert.doesNotMatch(invalid, /SyntaxError|Unexpected token/);
  assert.equal(await count(), before);

  // The rejected attempt used the demo retry's ID. A real retry must still work.
  await click('retry');
  assert.match(await count(), /^4 \/ 4/);
  const [file] = await Promise.all([page.waitForEvent('download'), click('save')]);
  const checkpoint = await file.path();
  const saved = JSON.parse(fs.readFileSync(checkpoint, 'utf8'));
  assert.equal(saved.operations[2].status, 'rejected');
  assert.equal(saved.operations.at(-1).status, 'accepted');
  assert.notEqual(saved.operations.at(-1).packetId, packet.packetId);
  await click('begin');
  await send({...packet, packetId: 'PK-01'});
  assert(await page.locator('#next').isVisible());
  await click('next');
  assert.match(await count(), /^2 \/ 4/);
  await send({...packet, packetId: 'PK-02'});
  await click('next');
  assert.match(await count(), /^3 \/ 4/);
  await page.setInputFiles('#file', checkpoint);
  await page.waitForFunction(() => document.querySelector('#count').textContent.startsWith('4 /'));
  assert.equal(await page.isDisabled('#deliver'), false);
  assert.deepEqual(errors, []);
  await page.close();
  console.log(kind, lang, width, 'PASS rejected replay, preserved steps, retry, checkpoint');
}

(async () => {
  for (const kind of ['chromium', 'webkit']) {
    const browser = await pw[kind].launch({ executablePath: process.env['PW_' + kind.toUpperCase()] });
    try {
      for (const lang of ['en', 'zh']) for (const width of [320, 1200]) await run(browser, kind, lang, width);
    } finally {
      await browser.close();
    }
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
