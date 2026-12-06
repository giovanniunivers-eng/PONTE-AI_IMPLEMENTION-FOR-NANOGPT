/* Offline fixtures for the experimental DOM adapter, not a live ChatGPT test. */
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {JSDOM} = require('jsdom');

const ID='aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa';
const SCOPE='https://chatgpt.com/c/12345678-1234-4234-8234-123456789abc';
const JOB='98765432-1234-4234-8234-123456789abc';
const extension=path.join(__dirname,'..','extension');
const payload=()=>({protocol:'omnibridge/1',request_id:JOB,language:'python',code:"print('fixture')",timeout_seconds:30});

async function fixture(autoSend=false) {
  const dom=new JSDOM('<main></main><textarea id="prompt-textarea"></textarea><button data-testid="send-button">Invia</button>',
    {url:SCOPE,runScripts:'outside-only',pretendToBeVisual:true});
  const w=dom.window;
  let tick, handler, now=100000, clicks=0;
  const calls=[];
  const state={session:{id:'fixture-session',scope:SCOPE,status:'active',autoSend,
    pending:null,delivery:null,lastResult:null}};
  const clone=value=>w.JSON.parse(JSON.stringify(value));
  Object.defineProperty(w.HTMLElement.prototype,'getClientRects',{value(){return [{width:1,height:1}];}});
  w.Date.now=()=>now;
  w.setInterval=callback=>{tick=callback;return 1;};
  w.clearInterval=()=>{tick=null;};
  function addTurn(number,value=payload(),complete=true,language='omnibridge') {
    const article=w.document.createElement('article');
    article.setAttribute('data-testid','conversation-turn-'+number);
    const body=w.document.createElement('div');
    body.setAttribute('data-message-author-role','assistant');
    const pre=w.document.createElement('pre');
    const code=w.document.createElement('code');
    code.className='language-'+language;
    code.textContent=typeof value==='string'?value:JSON.stringify(value);
    pre.append(code);body.append(pre);article.append(body);
    if(complete) {
      const button=w.document.createElement('button');
      button.setAttribute('data-testid','copy-turn-action-button');button.textContent='Copia';article.append(button);
    }
    w.document.querySelector('main').append(article);
    return article;
  }
  addTurn(1); // A valid old command must never execute when arming.
  w.chrome={runtime:{id:ID,onMessage:{addListener:f=>{handler=f;}},sendMessage:async msg=>{
    calls.push(JSON.parse(JSON.stringify(msg)));
    assert.equal(msg.sessionId,state.session.id);
    const s=state.session;
    if(msg.type==='SUBMIT') s.pending={requestId:msg.command.request_id};
    if(msg.type==='POLL_JOB') {
      const snapshot={job_id:JOB,request_id:JOB,status:'completed',result:{success:true,
        stdout:'fixture\n',stderr:'',returncode:0,error:null,timed_out:false,cancelled:false,
        output_truncated:false,duration_ms:1}};
      const text=w.OmniBridgeProtocol.formatResult(clone(snapshot));
      s.pending=null;s.lastResult={text};s.delivery={requestId:JOB,text,stage:'ready'};
    }
    if(msg.type==='CLAIM_DELIVERY') s.delivery.stage='claimed';
    if(msg.type==='DELIVERY_DRAFTED') {s.delivery.stage='drafted';s.status='awaiting_user';}
    if(msg.type==='DELIVERY_CONFIRMED') {s.delivery=null;s.status='active';}
    if(msg.type==='PAGE_PAUSE') {s.status='paused';s.reason=msg.reason;}
    if(msg.type==='FINISH') s.status='done';
    return clone({ok:true,data:msg.type==='MAY_SEND'?{allowed:autoSend}:state});
  }}};
  w.eval(fs.readFileSync(path.join(extension,'protocol.js'),'utf8'));
  w.eval(fs.readFileSync(path.join(extension,'agent_core.js'),'utf8'));
  const send=request=>new Promise(resolve=>handler(clone(request),clone({id:ID}),resolve));
  assert.equal((await send({type:'PREPARE_SESSION',session:state.session})).ready,true);
  assert.equal((await send({type:'ACTIVATE_SESSION',sessionId:state.session.id})).ready,true);
  w.document.querySelector('[data-testid="send-button"]').addEventListener('click',()=>{
    clicks++;
    const user=w.document.createElement('div');user.setAttribute('data-message-author-role','user');
    user.textContent=w.document.querySelector('textarea').value;
    w.document.querySelector('main').append(user);w.document.querySelector('textarea').value='';
  });
  return {w,state,calls,addTurn,send,close:()=>w.close(),get clicks(){return clicks;},
    async tick(advance=2000){now+=advance;if(tick) await tick();}};
}

test('old commands and streaming turns are ignored; a completed fresh command yields one draft',async()=>{
  const h=await fixture();
  try {
    await h.tick();await h.tick();
    assert.equal(h.calls.filter(m=>m.type==='SUBMIT').length,0);
    h.addTurn(2);
    const stop=h.w.document.createElement('button');stop.setAttribute('data-testid','stop-button');h.w.document.body.append(stop);
    await h.tick();await h.tick();
    assert.equal(h.calls.filter(m=>m.type==='SUBMIT').length,0);
    stop.remove();await h.tick();await h.tick();await h.tick();
    assert.equal(h.calls.filter(m=>m.type==='SUBMIT').length,1);
    assert.equal(h.state.session.status,'awaiting_user');
    assert.ok(h.w.document.querySelector('textarea').value.startsWith('OMNIBRIDGE_TOOL_RESULT'));
    await h.tick();assert.equal(h.clicks,0);
    assert.equal(h.calls.filter(m=>m.type==='SUBMIT').length,1);
  } finally {h.close();}
});

test('a quiet response without positive completion evidence never executes',async()=>{
  const h=await fixture();
  try {
    h.addTurn(2,payload(),false);
    await h.tick();await h.tick();await h.tick();
    assert.equal(h.calls.filter(m=>m.type==='SUBMIT').length,0);
  } finally {h.close();}
});

test('an existing user draft remains unchanged and the result is retained',async()=>{
  const h=await fixture();
  try {
    h.addTurn(2);await h.tick();await h.tick();
    h.w.document.querySelector('textarea').value='La mia bozza';
    await h.tick();
    assert.equal(h.state.session.status,'paused');
    assert.equal(h.w.document.querySelector('textarea').value,'La mia bozza');
    assert.ok(h.state.session.lastResult.text.includes('OMNIBRIDGE_TOOL_RESULT'));
    assert.equal(h.clicks,0);
  } finally {h.close();}
});

test('automatic mode clicks once, verifies the user echo and accepts explicit completion',async()=>{
  const h=await fixture(true);
  try {
    h.addTurn(2);await h.tick();await h.tick();await h.tick();
    assert.equal(h.clicks,1);
    assert.equal(h.calls.filter(m=>m.type==='DELIVERY_CONFIRMED').length,1);
    assert.equal(h.state.session.delivery,null);
    h.addTurn(3,{protocol:'omnibridge/1',action:'done',summary:'Prova conclusa.'});
    await h.tick();await h.tick();
    assert.equal(h.state.session.status,'done');
    assert.equal(h.calls.filter(m=>m.type==='SUBMIT').length,1);
  } finally {h.close();}
});

test('two new assistant turns stop the session without executing either',async()=>{
  const h=await fixture();
  try {
    h.addTurn(2);h.addTurn(3);await h.tick();
    assert.equal(h.state.session.status,'paused');
    assert.equal(h.calls.filter(m=>m.type==='SUBMIT').length,0);
  } finally {h.close();}
});
