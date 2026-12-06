'use strict';
// Ponte principale storico: usa Chrome CDP sulla porta 9222, senza l'estensione Interpreter.
const {chromium}=require('./browser/node_modules/playwright-core');
const crypto=require('node:crypto'),readline=require('node:readline');
let browser,page,bound;
function chatId(s){let u=new URL(s),m=u.pathname.match(/^\/(?:u\/\d+\/)?app\/([a-zA-Z0-9]+)$/);if(u.protocol!=='https:'||u.hostname!=='gemini.google.com'||!m)throw Error('URL_CHAT_GEMINI_NON_VALIDA');return m[1];}
function validURL(s){chatId(s);return s;}
function sameChat(a,b){try{return chatId(a)===chatId(b);}catch{return false;}}
async function connect(url,id){
  validURL(url);
  if(page&&bound===url&&!page.isClosed()&&browser?.isConnected()){if(!sameChat(page.url(),url))throw Error('CHAT_CAMBIATA: usa ponte collega');return page;}
  browser=await chromium.connectOverCDP('http://127.0.0.1:9222',{timeout:30000});
  const pages=browser.contexts().flatMap(c=>c.pages()).filter(p=>sameChat(p.url(),url));
  if(!pages.length)throw Error('CHAT_ASSENTE: aprire la chat configurata nel Chrome del ponte. Se Google chiede accesso, autenticarsi.');
  // Una sola pagina viene collegata; eventuali duplicati restano intatti.
  page=await require('./scheda.cjs').chosenPage(pages,id);bound=url;page.setDefaultTimeout(15000);return page;
}
async function snapshot(p){
  const models=p.locator('model-response'),count=await models.count();
  let text='',key='empty';
  if(count){const content=models.last().locator('message-content').last();text=(await content.innerText().catch(()=>'' )).trim();key=await content.getAttribute('id').catch(()=>null)||String(count);}
  const busy=await p.getByRole('button',{name:/interrompi|stop generating|stop response/i}).isVisible().catch(()=>false);
  const turns=await p.locator('user-query, model-response').evaluateAll(nodes=>{
    let users=0,last={text:'',count:0},response=null;
    for(const node of nodes){
      if(node.tagName.toLowerCase()==='user-query'){
        const copy=(node.querySelector('.query-text')||node).cloneNode(true);
        copy.querySelectorAll('h5,.screen-reader-user-query-label').forEach(n=>n.remove());
        copy.querySelectorAll('br').forEach(n=>n.replaceWith('\n'));
        const lines=[...copy.querySelectorAll('.query-text-line')];
        last={text:(lines.length?lines.map(n=>n.textContent).join('\n'):copy.textContent||'').trim(),count:++users};
      }else response=last;
    }
    return {last,response};
  });
  const turnKey=t=>t?crypto.createHash('sha256').update(String(t.count)+'\n'+t.text).digest('hex'):null;
  const userText=turns.last.text;
  const editor=p.getByRole('textbox',{name:/inserisci un prompt per gemini|enter a prompt/i});
  const draft=await editor.count()===1 && Boolean((await editor.innerText()).trim());
  return {key,text,busy,count,draft,user_text:userText,user_key:turnKey(turns.last),response_user_key:turnKey(turns.response),user_is_bridge:/^(?:Hai detto\s*)?(?:PONTE_|Manuel avvia un NUOVO|Manuel chiede ORA|PROTOCOLLO PONTE|Ingegner Gemini, resto in attesa)/i.test(userText)};
}
async function handle(r){
  const p=await connect(r.url,r.scheda);
  if(r.op==='read')return snapshot(p);
  if(r.op!=='send')throw Error('OPERAZIONE_SCONOSCIUTA');
  return send(p,r);
}
async function send(p,r,read=snapshot,confirmationMs=15000){
  const before=await read(p);
  const norm=t=>t.replace(/^Hai detto\s*/i,'').replace(/\s+/g,' ').trim();
  if(r.periodic && (before.user_key!==r.previous_user || before.key!==r.baseline))throw Error('Turno Gemini cambiato');
  if(!r.periodic && norm(before.user_text)===norm(r.text))return {baseline:r.baseline||before.key,sent:true,duplicate:true};
  if(before.busy)throw Error('GEMINI_STA_RISPONDENDO');
  const input=p.getByRole('textbox',{name:/inserisci un prompt per gemini|enter a prompt/i});
  if(!await input.isVisible())throw Error('EDITOR_NON_VISIBILE');
  const draft=(await input.innerText()).trim();
  if(draft&&norm(draft)!==norm(r.text))throw Error('BOZZA_UTENTE_PRESENTE: il ponte non la sovrascrive');
  if(!draft){
    try{await input.fill(r.text,{force:true,timeout:30000});}
    catch(error){
      // Una pagina lenta puo segnalare timeout dopo aver compilato davvero.
      // In quel caso non riscrivere e non duplicare il testo gia inserito.
      if(norm(await input.innerText())!==norm(r.text))throw error;
    }
  }
  // Invio puo soltanto aggiungere un a-capo nel rich editor: usare il pulsante.
  let clickError;
  try{await p.getByRole('button',{name:/^(?:Invia messaggio|Send message)$/i}).click({timeout:15000});}
  catch(e){clickError=e;}
  const deadline=Date.now()+confirmationMs;
  do{
    const after=await read(p);
    if(norm(after.user_text)===norm(r.text) && (!r.periodic || after.user_key!==before.user_key))return {baseline:r.baseline||before.key,sent:true};
    if(Date.now()>=deadline)break;
    await new Promise(resolve=>setTimeout(resolve,200));
  }while(true);
  throw Error('INVIO_NON_CONFERMATO: il messaggio non compare nella chat'+(clickError?' ('+clickError.message+')':''));
}
if(require.main===module){
  const rl=readline.createInterface({input:process.stdin});let chain=Promise.resolve();
  rl.on('line',line=>{chain=chain.then(async()=>{try{console.log(JSON.stringify({ok:true,result:await handle(JSON.parse(line))}));}catch(e){console.log(JSON.stringify({ok:false,error:e.message}));}});});
  rl.on('close',()=>chain.finally(()=>process.exit(0)));
}
async function disconnect(){if(browser)await browser.close();browser=page=bound=null;}
module.exports={validURL,connect,handle,disconnect,send};
