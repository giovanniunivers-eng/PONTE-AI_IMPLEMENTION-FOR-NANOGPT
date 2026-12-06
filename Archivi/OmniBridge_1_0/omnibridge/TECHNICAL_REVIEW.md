# Revisione tecnica del progetto incollato

Verifica documentale: 5 novembre 2026. Le osservazioni sul frammento si riferiscono
al testo ricevuto; i collegamenti seguenti sono fonti primarie.

## Valutazione

Separare il modello cloud dall'esecutore locale è sensato: il computer non deve
ospitare un grande modello per eseguire codice già generato. Il frammento iniziale
contiene tuttavia un endpoint di esecuzione arbitraria autenticato, non una sandbox,
e non include il codice dell'estensione. Sotto `agent_core.js` compare solo
`67686970`. La descrizione del ciclo non ne costituisce l'implementazione.

## Correzioni alle affermazioni iniziali

### Il token protegge l'ingresso, non limita il codice

Un token casuale rende molto più difficile l'invocazione non autorizzata del bridge.
Non impedisce però a codice autenticato di leggere dati, accedere alla rete o
modificare file. Se il DOM induce l'estensione a inoltrare una richiesta dannosa,
il server vede un token valido. È per questo che il prototipo aggiunge sessione
esplicita, formato riconoscibile, limiti e deduplicazione, pur non qualificandoli
come sandbox.

Chrome considera i messaggi dei content script potenzialmente ostili e raccomanda
di limitarne gli effetti privilegiati: [messaging, sicurezza](https://developer.chrome.com/docs/extensions/develop/concepts/messaging#security-considerations).

### `subprocess` è un processo separato

La documentazione Python descrive creazione del processo, pipe, ambiente e directory
di lavoro; non offre isolamento dai file o dalla rete. Su Windows viene usato
CreateProcess, e Microsoft specifica che il figlio usa il contesto di sicurezza del
processo chiamante. I privilegi amministrativi esistono solo se li ha il bridge.

Fonti: [Python subprocess](https://docs.python.org/3/library/subprocess.html),
[Microsoft CreateProcess](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createprocessa).

Anche `shell=False` e l'opzione Python `-I` non rendono innocuo codice Python
arbitrario. Nel prototipo il codice viene passato tramite file temporanei per
evitare limiti e problemi di quoting della riga di comando.

### CORS wildcard non è necessario per Manifest V3

Le richieste del content script appartengono all'origine della pagina. Le richieste
del service worker possono raggiungere altri host grazie a `host_permissions`.
Il token può quindi restare nel worker e la pagina non deve chiamare direttamente
il server. FastAPI raccomanda origini esplicite e indica che l'uso delle credenziali
non va combinato con wildcard per origini, metodi e header.

Fonti: [Chrome richieste di rete](https://developer.chrome.com/docs/extensions/develop/concepts/network-requests),
[FastAPI CORS](https://fastapi.tiangolo.com/tutorial/cors/).

CORS è una regola del browser, non un sistema di autenticazione. Anche l'assenza
degli header CORS nella risposta non garantisce che una richiesta semplice non
sia stata inviata. Il server deve verificare l'autorizzazione prima di eseguire.
Nel prototipo vengono verificati anche Host, Origin presente, tipo e dimensione
del corpo. Le richieste CLI senza Origin restano possibili soltanto con token.

### Le versioni recenti del browser cambiano lo scenario localhost

L'affermazione «ogni banner può sempre chiamare localhost silenziosamente» è troppo
assoluta. Chrome documenta Local Network Access e il suo prompt da Chrome 142.
Versione, permessi e tipo di richiesta contano; questo non giustifica un endpoint
senza autenticazione e non richiede di disabilitare protezioni del browser.

Fonte: [Chrome Local Network Access](https://developer.chrome.com/blog/local-network-access).

### Open Interpreter non implica sempre un'altra chiamata al modello

Nell'annuncio ufficiale del 5 gennaio 2024, Open Interpreter descrive il modulo
Computer separato dal core e mostra `interpreter.computer.run(...)` per eseguire
codice direttamente. È una fonte storica, non la promessa di compatibilità con
qualunque versione attuale. Dimostra però che il ragionamento aggiuntivo non è
intrinseco a ogni possibile impiego di Open Interpreter. Dipende dall'interfaccia
usata.

Fonte: [Open Interpreter, Computer Update](https://changes.openinterpreter.com/log/the-new-computer-update).

`subprocess` è una scelta semplice per questo bridge. Non è però giustificato
promettere in generale né 5–10 secondi risparmiati né un'esecuzione di 40 ms:
avvio dell'interprete, import, disco, rete e lavoro richiesto influenzano la latenza.

### Una fetch di 120 secondi è inadatta al ciclo MV3

Chrome documenta la possibile terminazione del service worker dopo 30 secondi di
inattività e quando una risposta fetch tarda oltre 30 secondi. L'architettura del
prototipo usa pertanto `POST /jobs` rapido e interrogazioni brevi dell'ID del job.
Questa è una scelta progettuale derivata dai limiti documentati.

Fonti: [ciclo di vita worker](https://developer.chrome.com/docs/extensions/develop/concepts/service-workers/lifecycle),
[storage.session](https://developer.chrome.com/docs/extensions/reference/api/storage).

Lo stato non deve dipendere soltanto da variabili globali del worker. `storage.session`
lo conserva durante le normali sospensioni, ma viene cancellato al riavvio del
browser o al ricaricamento dell'estensione; questo prototipo richiede allora una
nuova attivazione.

### Un risultato è un dato, non un ruolo di sistema

La stringa `[SYSTEM LOG]` digitata nella chat non crea un messaggio `system`.
Può inoltre incoraggiare il modello ad attribuire autorità indebita all'output.
Il prototipo usa un'etichetta esplicita di risultato esterno con ID, exit code,
stdout, stderr, errori e troncatura.

Per un'integrazione tramite API, il tool calling offre un ciclo documentato:
il modello propone la chiamata, l'applicazione esegue e reinvia il risultato
associato al suo ID. Il DOM non offre lo stesso contratto applicativo.

Fonte: [OpenAI function calling](https://developers.openai.com/api/docs/guides/function-calling).

### «Costo zero» e «livello enterprise» non sono conclusioni dimostrate

Questo runner non usa un secondo LLM. Restano uso del modello cloud, limiti del
servizio, risorse locali e manutenzione. ChatGPT e API hanno fatturazioni distinte;
possono esistere crediti API per piani idonei, da attivare e verificare nel relativo
account. Non serve un'API key per la variante DOM inclusa.

Fonti: [fatturazione ChatGPT/API](https://help.openai.com/en/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform),
[crediti per piani idonei](https://help.openai.com/en/articles/20001626-api-credits-benefit-for-eligible-chatgpt-subscriptions).

Il livello di affidabilità va descritto con proprietà verificabili: gestione degli
errori, ripresa dopo guasti, confinamento, autorizzazioni, osservabilità e prove
sulle piattaforme di destinazione. Un token e un ciclo nel browser, da soli,
non dimostrano tali proprietà.

## Se il progetto deve diventare un prodotto

Le evoluzioni più utili sono un'interfaccia di tool calling documentata al posto
dei selettori DOM, operazioni ristrette quando il caso d'uso lo consente, un runner
con vero isolamento quando serve eseguire codice arbitrario, un registro durevole
delle richieste e controlli sull'esito dei compiti. Chrome Native Messaging è anche
un'alternativa al server HTTP locale, ma cambierebbe installazione e trasporto;
non è incluso nel pacchetto presente.
