import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {runInNewContext} from 'node:vm';
const html=readFileSync(new URL('../customer-preview.html',import.meta.url),'utf8');
const code=html.slice(html.indexOf("if($('trialForm'))"),html.indexOf("if($('refreshOwnerCapacity'))"));
function fixture(){
  const fields={}, requests=[], lines=[];
  const $=id=>fields[id]??={replaceChildren(){lines.length=0},append(el){lines.push(el.textContent)},click(){}};
  const context={$, TextEncoder,document:{createElement:()=>({})},fetch:async(path,opts)=>{
    assert.equal(path,'/chat');
    const req=JSON.parse(opts.body);
    requests.push(req);
    return {ok:true,json:async()=>req.mode==='device'?{guidance:'test'}:{reply:'live'}};
  }};
  runInNewContext(code,context);
  $('trialMode').value='device';
  const send=()=>{ $('trialInput').value='hello';return $('trialForm').onsubmit({preventDefault(){}}) };
  return {context,$,requests,lines,send};
}
test('unsupported browser never retries on the live model or loses the draft',async()=>{
  const {$,requests,send}=fixture();
  await send();
  assert.deepEqual(requests.map(r=>r.mode),['device']);
  assert.equal($('trialInput').value,'hello');
  assert.match($('trialStatus').textContent,/No live attempt/);
});
test('device preview requires explicit download and keeps history separate',async()=>{
  const {context,$,requests,lines,send}=fixture();
  let ready=false,closed=0;
  context.LanguageModel={availability:async()=>ready?'available':'downloadable',
    create:async()=>{ready=true;return {prompt:async()=>'draft',destroy(){closed++}}}};
  await send();
  assert.equal(ready,false);
  await $('trialSetup').onclick();
  await send();await send();
  assert.equal(closed,3);
  assert.equal(requests.at(-1).messages.length,3);
  assert.equal(lines.at(-1),'Device preview · draft');
  $('trialMode').value='live';$('trialMode').onchange();
  await send();
  assert.equal(requests.at(-1).messages.length,1);
  assert.equal(lines.at(-1),'Live Kishin · live');
});
