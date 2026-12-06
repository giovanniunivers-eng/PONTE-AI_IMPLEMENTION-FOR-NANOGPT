'use strict';
// Trasporto della SOLA stanza OpenRouter scelta da Manuel, sul CDP locale esistente.
const {chromium}=require('./browser/node_modules/playwright-core');
const crypto=require('node:crypto'),readline=require('node:readline');
let browser,page,bound;
let progressText='',progressAt=0;
function incompleteProtocol(text){
  const value=text.trim();
  if(value.startsWith('<response'))return !value.endsWith('</response>');
  if(value.startsWith('[[PONTE_AVVIO]]'))return !value.endsWith('[[/PONTE_AVVIO]]');
  if(value.startsWith('[[PONTE]]'))return !value.endsWith('[[/PONTE]]');
  return false;
}
function roomId(value){
  const u=new URL(value),rooms=u.searchParams.getAll('room');
  if(u.protocol!=='https:'||u.hostname!=='openrouter.ai'||u.port||u.username||u.password||
     u.pathname!=='/chat'||rooms.length!==1||!/^orc-[A-Za-z0-9-]+$/.test(rooms[0]))
    throw Error('URL_CHAT_OPENROUTER_NON_VALIDA: serve la stanza con ?room=');
  return rooms[0];
}
function sameRoom(a,b){try{return roomId(a)===roomId(b);}catch{return false;}}
async function connect(url,id){
  roomId(url);
  if(page&&bound===url&&!page.isClosed()&&browser?.isConnected()){
    if(!sameRoom(page.url(),url))throw Error('CHAT_CAMBIATA: torna alla stanza OpenRouter del ponte');
    return page;
  }
  if(browser)await disconnect();
  browser=await chromium.connectOverCDP('http://127.0.0.1:9222',{timeout:30000});
  const matches=browser.contexts().flatMap(c=>c.pages()).filter(p=>sameRoom(p.url(),url));
  if(!matches.length)throw Error('CHAT_ASSENTE: aprire la stanza OpenRouter configurata nel Chrome del ponte');
  page=await require('./scheda.cjs').chosenPage(matches,id);bound=url;page.setDefaultTimeout(15000);return page;
}
const hash=t=>crypto.createHash('sha256').update(t).digest('hex');
function makeSnapshot(turns,busy){
  let users=0,count=0,last={text:'',count:0},response=null,text='';
  for(const turn of turns){
    if(turn.role==='user')last={text:turn.text,count:++users};
    else if(turn.role==='assistant'){count++;text=turn.text;response=last;}
  }
  const turnKey=t=>t?hash(String(t.count)+'\n'+t.text):null;
  return {key:count?hash(String(count)+'\n'+text):'empty',text,busy,count,
    user_text:last.text,user_key:turnKey(last),response_user_key:turnKey(response),
    user_is_bridge:/^(?:PONTE_|Manuel avvia un NUOVO|Manuel chiede ORA|PROTOCOLLO PONTE)/i.test(last.text)};
}
async function snapshot(p){
  const turns=await p.locator('[data-message-bubble]').evaluateAll(nodes=>nodes.map(node=>{
    const copy=node.cloneNode(true);
    copy.querySelectorAll('[data-message-chrome],button,svg').forEach(e=>e.remove());
    copy.querySelectorAll('br').forEach(e=>e.replaceWith('\n'));
    copy.querySelectorAll('p').forEach(e=>e.append('\n'));
    return {role:node.getAttribute('data-message-bubble'),text:(copy.textContent||'').trim()};
  }));
  // La pagina mantiene anche pulsanti Stop nascosti: .first() puo scegliere
  // quello sbagliato e scambiare una risposta in streaming per una completa.
  const busy=await p.locator('button[data-testid="send-button"][aria-label="Stop"]').isVisible().catch(()=>false);
  const result=makeSnapshot(turns,busy),now=Date.now();
  if(result.text!==progressText){progressText=result.text;progressAt=now;}
  // La UI puo continuare a mostrare il testo progressivamente anche quando
  // Stop scompare. Aspetta la chiusura del blocco o 50s senza alcun progresso.
  result.busy=busy||(incompleteProtocol(result.text)&&now-progressAt<50000);
  return result;
}
const norm=t=>t.replace(/\s+/g,' ').trim();
function wireText(text){
  // La chat renderizza Markdown anche per l'utente: una fence conserva JSON,
  // backtick, a-capo e istruzioni senza alterazioni durante la lettura DOM.
  const runs=text.match(/`+/g)||[];
  const fence='`'.repeat(Math.max(3,...runs.map(s=>s.length+1)));
  return fence+'text\n'+text+'\n'+fence;
}
async function send(p,r,read=snapshot,confirmationMs=15000){
  const before=await read(p);
  if(norm(before.user_text)===norm(r.text))return {baseline:r.baseline||before.key,sent:true,duplicate:true};
  if(before.busy)throw Error('OPENROUTER_STA_RISPONDENDO');
  const input=p.locator('textarea[placeholder="Ask anything…"]');
  if(!await input.isVisible())throw Error('EDITOR_NON_VISIBILE');
  const draft=(await input.inputValue()).trim();
  const wire=wireText(r.text);
  if(draft&&norm(draft)!==norm(wire)&&norm(draft)!==norm(r.text))throw Error('BOZZA_UTENTE_PRESENTE: il ponte non la sovrascrive');
  if(!draft)await input.fill(wire);
  let clickError;
  try{await p.getByRole('button',{name:'Send message',exact:true}).click({timeout:15000});}
  catch(e){clickError=e;}
  const deadline=Date.now()+confirmationMs;
  do{
    const after=await read(p);
    if(norm(after.user_text)===norm(r.text))return {baseline:r.baseline||before.key,sent:true};
    if(Date.now()>=deadline)break;
    await new Promise(resolve=>setTimeout(resolve,200));
  }while(true);
  throw Error('INVIO_NON_CONFERMATO: il messaggio non compare nella stanza OpenRouter'+(clickError?' ('+clickError.message+')':''));
}
async function handle(r){
  const p=await connect(r.url,r.scheda);
  if(r.op==='read')return snapshot(p);
  if(r.op==='send')return send(p,r);
  throw Error('OPERAZIONE_SCONOSCIUTA');
}
async function disconnect(){if(browser)await browser.close();browser=page=bound=null;}
if(require.main===module){
  const rl=readline.createInterface({input:process.stdin});let chain=Promise.resolve();
  rl.on('line',line=>{chain=chain.then(async()=>{
    try{console.log(JSON.stringify({ok:true,result:await handle(JSON.parse(line))}));}
    catch(e){console.log(JSON.stringify({ok:false,error:e.message}));}
  });});
  rl.on('close',()=>chain.finally(()=>process.exit(0)));
}
module.exports={roomId,sameRoom,makeSnapshot,snapshot,connect,handle,disconnect,send,wireText,incompleteProtocol};
