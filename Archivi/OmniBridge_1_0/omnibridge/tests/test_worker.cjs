/* Synthetic Chrome/HTTP contract tests. These do not launch Chrome or ChatGPT. */
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {webcrypto} = require('node:crypto');

const ID = 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa';
const TOKEN = 'only-a-test-token-xxxxxxxxxxxxxxxxxxxxxxxx';
const SCOPE = 'https://chatgpt.com/c/12345678-1234-4234-8234-123456789abc';
const JOB = '98765432-1234-4234-8234-123456789abc';
const extension = path.join(__dirname, '..', 'extension');
const command = () => ({protocol:'omnibridge/1', request_id:JOB, language:'python',
  code:"print('fixture')", timeout_seconds:30});

function harness(options = {}) {
  const stored = options.stored || {};
  const calls = options.calls || [];
  const jobs = options.jobs || new Map();
  let handler, onAlarm, onUpdated, onRemoved, context;
  let losePost = Boolean(options.losePost);
  const clone = value => vm.runInContext('JSON.parse', context)(JSON.stringify(value));
  const chrome = {
    runtime:{id:ID, getURL:p=>'chrome-extension://'+ID+'/'+p,
      onMessage:{addListener:f=>{handler=f;}}},
    storage:{session:{setAccessLevel:async value=>{
      assert.equal(value.accessLevel, 'TRUSTED_CONTEXTS');
    }, get:async keys=>clone(Object.fromEntries(keys.filter(k=>k in stored).map(k=>[k,stored[k]]))),
    set:async value=>Object.assign(stored, JSON.parse(JSON.stringify(value)))}},
    tabs:{query:async()=>clone([{id:7,url:SCOPE}]), sendMessage:async(_id,message)=>{
      if(options.stallStopped && message.type==='SESSION_STOPPED') return new Promise(()=>{});
      return clone({ready:true});
    },
      onRemoved:{addListener:f=>{onRemoved=f;}}, onUpdated:{addListener:f=>{onUpdated=f;}}},
    alarms:{create:async()=>{},clear:async()=>true,onAlarm:{addListener:f=>{onAlarm=f;}}}
  };
  const fetch = async (url, init) => {
    assert.ok(url.startsWith('http://127.0.0.1:8000/'));
    assert.equal(init.headers.Authorization, 'Bearer '+TOKEN);
    assert.equal(init.credentials, 'omit');
    calls.push({url,method:init.method,body:init.body});
    let status = 200, value;
    if (url.endsWith('/health')) value = {status:'active',server_id:'fixture-server',
      workspace:'/fixture',languages:['python'],limits:{}};
    else if (url.endsWith('/jobs') && init.method === 'POST') {
      const req = JSON.parse(init.body);
      value = {job_id:req.request_id,request_id:req.request_id,status:'running',result:null};
      jobs.set(req.request_id, value);
      if (losePost) { losePost=false; throw new TypeError('simulated response loss'); }
      status = 202;
    } else {
      const match = url.match(/\/jobs\/([^/]+)(\/cancel)?$/);
      value = match && jobs.get(match[1]);
      if (match && match[2]) {
        assert.equal(init.method,'POST');
        assert.equal(init.body,'{}');
        assert.equal(init.headers['Content-Type'],'application/json');
      }
      if (!value) {status=404;value={detail:'missing'};}
    }
    return {ok:status<400,status,text:async()=>JSON.stringify(value)};
  };
  context = vm.createContext({chrome,fetch,crypto:webcrypto,TextEncoder,URL,
    AbortController,setTimeout,clearTimeout,console});
  context.importScripts = filename => vm.runInContext(fs.readFileSync(path.join(extension,filename),'utf8'),context);
  vm.runInContext(fs.readFileSync(path.join(extension,'service_worker.js'),'utf8'),context);
  const popup = {id:ID,url:'chrome-extension://'+ID+'/popup.html'};
  const content = {id:ID,url:SCOPE,frameId:0,tab:{id:7}};
  const message = (data,sender=popup) => new Promise((resolve,reject)=>{
    const accepted=handler(clone(data),clone(sender),result=>resolve(JSON.parse(JSON.stringify(result))));
    if (!accepted) reject(new Error('message rejected before dispatch'));
  });
  const connectAndArm = async () => {
    assert.equal((await message({type:'VERIFY_TOKEN',token:TOKEN})).ok,true);
    const result=await message({type:'ARM',maxSteps:2,minutes:10,autoSend:false});
    assert.equal(result.ok,true,JSON.stringify(result));
    return result.data.session.id;
  };
  const complete = () => jobs.set(JOB,{job_id:JOB,request_id:JOB,status:'completed',result:{
    success:true,stdout:'fixture\n',stderr:'',returncode:0,error:null,
    timed_out:false,cancelled:false,output_truncated:false,duration_ms:1}});
  return {stored,calls,jobs,message,connectAndArm,complete,content,popup,
    alarm:()=>onAlarm({name:'omnibridge_expiry'}),
    navigate:()=>onUpdated(7,{status:'loading'}),close:()=>onRemoved(7)};
}

test('token remains in trusted storage; content and popup state never disclose it', async()=>{
  const h=harness(); const sid=await h.connectAndArm();
  const state=await h.message({type:'SESSION_STATE',sessionId:sid},h.content);
  assert.equal(state.ok,true);
  assert.ok(!JSON.stringify(state).includes(TOKEN));
  assert.equal(h.stored.omnibridge_config.token,TOKEN);
  assert.ok(!JSON.stringify(await h.message({type:'GET_STATUS'})).includes(TOKEN));
});

test('wrong tab, frame, origin and forged popup messages cannot submit a job', async()=>{
  const h=harness();const sid=await h.connectAndArm();
  for(const sender of [
    {...h.content,tab:{id:8}}, {...h.content,frameId:1},
    {...h.content,url:'https://example.invalid/c/12345678-1234-4234-8234-123456789abc'},
    {...h.popup,url:'chrome-extension://'+ID+'/other.html'}
  ]) {
    const result=await h.message({type:'SUBMIT',sessionId:sid,command:command()},sender);
    assert.equal(result.ok,false);
  }
  assert.equal((await h.message({type:'VERIFY_TOKEN',token:TOKEN,sessionId:sid},h.content)).ok,false);
  assert.equal(h.calls.filter(c=>c.method==='POST').length,0);
});

test('duplicate content messages and worker restart do not send a second POST', async()=>{
  const h=harness();const sid=await h.connectAndArm();
  const request={type:'SUBMIT',sessionId:sid,command:command()};
  assert.equal((await h.message(request,h.content)).ok,true);
  assert.equal((await h.message(request,h.content)).ok,true);
  const restarted=harness({stored:h.stored,calls:h.calls,jobs:h.jobs});
  assert.equal((await restarted.message(request,restarted.content)).ok,true);
  assert.equal(h.calls.filter(c=>c.method==='POST' && c.url.endsWith('/jobs')).length,1);
});

test('lost POST response recovers with GET using the original ID', async()=>{
  const h=harness({losePost:true});const sid=await h.connectAndArm();
  const response=await h.message({type:'SUBMIT',sessionId:sid,command:command()},h.content);
  assert.equal(response.ok,true);
  assert.equal(response.data.session.pending.requestId,JOB);
  assert.equal(h.calls.filter(c=>c.url.endsWith('/jobs')&&c.method==='POST').length,1);
  assert.ok(h.calls.some(c=>c.url.endsWith('/jobs/'+JOB)&&c.method==='GET'));
});

test('changed code with the same UUID pauses and requests cancellation', async()=>{
  const h=harness();const sid=await h.connectAndArm();
  await h.message({type:'SUBMIT',sessionId:sid,command:command()},h.content);
  const result=await h.message({type:'SUBMIT',sessionId:sid,command:{...command(),code:'print(2)'}},h.content);
  assert.equal(result.ok,false);
  assert.equal(h.stored.omnibridge_session.status,'paused');
  assert.ok(h.calls.some(c=>c.url.endsWith('/cancel')&&c.method==='POST'));
});

test('result is claimed once; default draft mode cannot auto-send', async()=>{
  const h=harness();const sid=await h.connectAndArm();
  await h.message({type:'SUBMIT',sessionId:sid,command:command()},h.content);
  h.complete();
  const polled=await h.message({type:'POLL_JOB',sessionId:sid},h.content);
  assert.equal(polled.data.session.delivery.stage,'ready');
  const claim={type:'CLAIM_DELIVERY',sessionId:sid,requestId:JOB};
  assert.equal((await h.message(claim,h.content)).ok,true);
  assert.equal((await h.message(claim,h.content)).ok,false);
  assert.equal((await h.message({type:'MAY_SEND',sessionId:sid,requestId:JOB},h.content)).ok,false);
  assert.ok(polled.data.session.lastResult.text.startsWith('OMNIBRIDGE_TOOL_RESULT'));
});

test('stopping the session requests cancellation and prevents further submissions', async()=>{
  const h=harness();const sid=await h.connectAndArm();
  await h.message({type:'SUBMIT',sessionId:sid,command:command()},h.content);
  const result=await h.message({type:'STOP'});
  assert.equal(result.ok,true);
  assert.equal(result.data.session.status,'stopped');
  assert.equal((await h.message({type:'SUBMIT',sessionId:sid,command:command()},h.content)).ok,false);
});

test('an unresponsive page cannot delay the cancellation request or block the worker queue forever', async()=>{
  const h=harness({stallStopped:true});const sid=await h.connectAndArm();
  await h.message({type:'SUBMIT',sessionId:sid,command:command()},h.content);
  const stopped=h.message({type:'STOP'});
  await new Promise(resolve=>setTimeout(resolve,30));
  assert.ok(h.calls.some(c=>c.url.endsWith('/cancel')), 'Cancellation must precede page acknowledgement.');
  assert.equal((await stopped).data.session.status,'stopped');
  assert.equal((await h.message({type:'GET_STATUS'})).ok,true);
});
