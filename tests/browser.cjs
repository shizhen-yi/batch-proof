'use strict';
const pw=require('playwright-core'), assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {pathToFileURL}=require('node:url');
async function run(kind){
 const b=await pw[kind].launch({executablePath:process.env['PW_'+kind.toUpperCase()]});
 try{
 for(const w of [1360,390]){
  const p=await b.newPage({viewport:{width:w,height:940},offline:true,acceptDownloads:true});
  p.setDefaultTimeout(4800);
  const errors=[];
  p.on('pageerror',e=>errors.push(e.message));
  p.on('request',r=>{if(/^https?:/.test(r.url()))errors.push(r.url())});
  const target=process.argv[2]||path.join(__dirname,'..','index.html');
  await p.goto(pathToFileURL(target).href+(w===390?'?lang=zh':''));
  const click=id=>p.click('#'+id),status=()=>p.textContent('#count');
  async function save(which){
   const [d]=await Promise.all([p.waitForEvent('download'),click(which)]);
   return await d.path();
  }
  assert.match(await status(),/^3 \/ 4/);assert(await p.isDisabled('#deliver'));
  assert.equal(await p.locator('.blocked small').count(),1);
  assert((await p.evaluate(()=>document.documentElement.scrollWidth-innerWidth))<=0);
  await click('retry');assert.match(await status(),/^4 \/ 4/);
  const out=JSON.parse(fs.readFileSync(await save('deliver'),'utf8'));
  assert.deepEqual(out.rows.map(x=>x.actual),['1832','1856','1884','1886']);
  await click('begin');await click('next');assert.match(await status(),/^2 \/ 4/);
  const file=await save('save');await click('next');assert.match(await status(),/^3 \/ 4/);
  await p.setInputFiles('#file',file);await p.waitForFunction(()=>document.querySelector('#count').textContent.startsWith('2 /'));
  await click('next');await click('lang');assert.match(await status(),/^3 \/ 4/);
  await click('more');
  const m={batch:'other',revision:'rev1',rows:[{id:'L',label:'<button>test</button>',expected:'X'}]};
  await p.fill('#manifest',JSON.stringify(m));await click('create');assert.match(await status(),/^0 \/ 1/);
  assert.equal(await p.locator('#rows button').count(),0);
  await click('apply');const custom=await save('save');
  await click('create');await p.setInputFiles('#file',custom);
  await p.waitForFunction(()=>document.querySelector('#count').textContent.startsWith('1 / 1'));
  await p.setInputFiles('#file',file);await p.waitForFunction(()=>document.querySelector('#notice').textContent.includes('MANIFEST_MISMATCH'));
  assert.match(await status(),/^1 \/ 1/);assert.deepEqual(errors,[]);
  await p.close();console.log(kind,w,'PASS review, export, replay, language, custom manifest, isolation');
 }
 }finally{await b.close()}
}
(async()=>{for(const kind of ['chromium','webkit'])await run(kind)})().catch(e=>{console.error(e);process.exitCode=1});
