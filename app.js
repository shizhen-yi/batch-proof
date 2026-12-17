'use strict';
const $ = id => document.getElementById(id);
let zh = new URLSearchParams(location.search).get('lang') === 'zh';
const t = (en,cn) => zh ? cn : en;
const sample = {batch:'EX-07',revision:'R2',rows:[
  {id:'E1',label:'Brass compass',expected:'1832'}, {id:'E2',label:'Pocket sundial',expected:'1856'},
  {id:'E3',label:'Field clock',expected:'1884'}, {id:'E4',label:'Signal lamp',expected:'1886'}
]};
const packet = (num,refs) => ({batch:sample.batch,revision:sample.revision,packetId:'PK-0'+num,
  rows:refs.map(([n,src])=>({id:'E'+n,sourceId:'E'+src,actual:sample.rows[src-1].expected}))});
const first=packet(1,[[1,1],[2,2]]), second=packet(2,[[3,4],[4,4]]), retry=packet(3,[[3,3]]);
const format = obj=>JSON.stringify(obj,null,2);
let state=BatchProof.create(sample);
const demo = () => format(state.manifest)===format(sample);
function setCase(manifest){
  state=BatchProof.create(manifest);
  $('manifest').value=format(state.manifest);
  const x=state.manifest.rows[0];
  $('packet').value=format(demo()?retry:{batch:manifest.batch,revision:manifest.revision,packetId:'P1',rows:[{id:x.id,sourceId:x.id,actual:x.expected}]});
}
function element(tag,cls,text){
  const node=document.createElement(tag);
  node.className=cls;
  if(text!=null) node.textContent=text;
  return node;
}
function process(p){
  state=BatchProof.apply(state,p);
  const op=state.operations.at(-1);
  const reason=op.issues.map(i=>i.code).join(', ');
  render(op.status==='rejected'?t('Packet rejected · ','批次已拒绝 · ')+reason:
    op.status==='idempotent'?t('Already applied. Rows unchanged.','此批次已处理，记录未变。'):
    p===retry?t('Only E3 was rechecked. Export the four labels above.','只重核了 E3。现在可在上方导出四条展签。'):
    t('Processed ','已处理 ')+op.packetId+(reason?' · '+reason:''));
}
function render(note=''){
  const r=BatchProof.report(state), fixed=demo(), n=state.operations.length;
  document.documentElement.lang=zh?'zh-CN':'en';
  document.title=t('Batch Proof · Exhibition records','Batch Proof · 展签校对');
  const words={
    lang:t('中文','English'),edition:t('EXHIBITION RECORDS   /   07','展览档案   /   07'),
    tag:state.manifest.batch+'   /   '+state.manifest.revision+'   ·   '+(fixed?t('TIMEKEEPERS','计时器具展'):t('CUSTOM','自定义')),
    heading:fixed?t('Which year belongs on the clock?','这只钟的展签上，该印哪一年？'):t('Check the source for every row.','逐行核对来源。'),
    lead:fixed?t('Two batches of AI drafts, four fictional exhibits. The clock and lamp were made two years apart. Compare the dates and trace the copied line before printing.','两批模拟 AI 稿件，四件虚构展品。野外钟和信号灯的制造年份相差两年。印刷前，核对年份，查出哪条展签抄错了来源。'):t('Load each packet below. Both the source ID and the text must match the manifest.','在下方加载每批结果，同时核对来源编号和原文。'),
    count:r.done+' / '+r.total+t(' verified',' 条已核验'), lock:r.ready?t('Ready for export','可以交付'):t('Export locked','暂不可交付'),
    deliver:t('Export JSON ↓','导出 JSON ↓'),begin:t('Replay from start','从头回放示例'),next:n===0?t('Apply batch 1 →','输入第一批 →'):t('Apply batch 2 →','输入第二批 →'),
    save:t('Save checkpoint','保存检查点'),restore:t('Restore checkpoint','恢复检查点'),notice:note,
    sim:t('LOCAL SIMULATION   /   ','本地模拟   /   ')+n+t(' packet attempts · No model call',' 次批次处理 · 未调用模型'),
    more:t('Inspect JSON or try your own manifest','查看 JSON 或载入自己的底稿'),
    labelM:t('Manifest · creating a case clears current progress','底稿 · 新建会清空当前进度'),labelP:t('Packet · one or more rows','批次 · 可提交一行或多行'),
    apply:t('Apply packet','应用批次'),create:t('Start new case','创建新案例'),
    method:t('Exact matches only. The checker cannot tell if the original catalogue is wrong. To restore your own work, first load the same manifest. Checkpoints include all submitted packets. Keep private records off public issue trackers.','仅核对来源和原文是否匹配，底稿本身仍须人工确认。自定义案例请先载入同一底稿再恢复。检查点包含全部输入批次，请勿将私人记录上传至公开讨论区。')
  };
  for(const [id,word] of Object.entries(words))$(id).textContent=word;
  $('deliver').disabled=!r.ready;
  $('next').hidden=!(fixed&&(n===0||(n===1&&state.rows[0].status==='ok'&&state.rows[2].status==='pending')));
  $('columns').replaceChildren(...(zh?['编号','展品 / 字段','底稿','返回值','核对']:['ID','Object / Field','Source','Received','Proof']).map(v=>element('span','',v)));
  $('rows').replaceChildren();
  state.rows.forEach((x,i)=>{
    const row=element('article','line '+x.status);
    const title=fixed&&zh?['黄铜罗盘','袖珍日晷','野外钟','信号灯'][i]:x.label;
    const expected=element('div','value',x.expected), actual=element('div','value actual',x.actual??'—');
    expected.prepend(element('span','mobile',t('Source','底稿')));
    actual.prepend(element('span','mobile',t('Received','返回值')));
    if(x.sourceId && x.sourceId!==x.id)actual.append(element('small','',t('↳ from ','↳ 来自 ')+x.sourceId));
    const status=element('div','status',x.status==='ok'?t('✓ Match','✓ 一致'):x.status==='blocked'?t('Hold','待核对'):t('Pending','未返回'));
    if(x.status==='blocked'&&fixed&&x.id==='E3'&&!state.operations.some(op=>op.packetId===retry.packetId)){
      const btn=element('button','stamp',t('Retry E3','重核 E3'));
      btn.id='retry';btn.onclick=()=>attempt(()=>process(retry));status.replaceChildren(btn);
    }
    row.append(element('div','id',x.id),element('div','title',title),expected,actual,status);
    $('rows').append(row);
  });
}
function download(obj,name){
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([format(obj)],{type:'application/json'}));
  a.download='batch-proof-'+name+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000);
}
function message(e){$('notice').textContent=t('Could not apply · ','未应用 · ')+(e.code||e.message)}
function attempt(fn){try{fn()}catch(e){message(e)}}
function parse(s){if(s.length>5000000)throw Error(t('File too large','文件过大'));return JSON.parse(s)}
$('lang').onclick=()=>{zh=!zh;render()};
$('begin').onclick=()=>{setCase(sample);render(t('Ready for batch 1.','请载入第一批。'))};
$('next').onclick=()=>attempt(()=>process(state.operations.length?second:first));
$('save').onclick=()=>download(BatchProof.checkpoint(state),'checkpoint');
$('deliver').onclick=()=>attempt(()=>download(BatchProof.deliver(state),'delivery'));
$('restore').onclick=()=>$('file').click();
$('file').onchange=async e=>{
  const f=e.target.files[0];e.target.value='';if(!f)return;
  try{
    if(f.size>5000000)throw Error(t('File too large','文件过大'));
    const cp=parse(await f.text());
    state=BatchProof.restore(state.manifest,cp);
    render(t('Checkpoint replayed.','已重放检查点。'));
  }catch(err){message(err)}
};
$('apply').onclick=()=>attempt(()=>process(parse($('packet').value)));
$('create').onclick=()=>attempt(()=>{setCase(parse($('manifest').value));render()});
setCase(sample);
state=BatchProof.apply(BatchProof.apply(state,first),second);
render();
