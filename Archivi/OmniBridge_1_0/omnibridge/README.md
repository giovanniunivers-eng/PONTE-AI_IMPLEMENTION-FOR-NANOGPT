# OmniBridge — bridge locale e ciclo ChatGPT

Prototipo completo e ispezionabile: server Python, estensione Chrome Manifest V3,
protocollo di esecuzione e ritorno dei risultati. Il modello produce richieste;
il computer su cui gira il server esegue il codice.

**Il runner esegue con i privilegi dell'utente che lo avvia. Non è una sandbox.**
Il token protegge l'accesso al bridge; non limita i poteri del codice autorizzato.
La cartella di lavoro è una directory iniziale, non una barriera al filesystem.

## Avvio su Windows

Occorrono Python 3.12, Chrome e un terminale PowerShell normale, non elevato.
Il codice non richiede una chiave API OpenAI: questa variante usa la pagina
ChatGPT già aperta nel browser. L'adattatore DOM è sperimentale e va verificato
sulla propria versione dell'interfaccia.

1. Estrai l'archivio e apri PowerShell nella cartella `omnibridge`.
2. Crea l'ambiente Python e installa le dipendenze:

   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   New-Item -ItemType Directory -Force .\workspace
   ```

3. Apri `chrome://extensions`, attiva **Modalità sviluppatore**, scegli
   **Carica estensione non pacchettizzata** e seleziona la cartella `extension`.
   Copia l'ID dell'estensione mostrato da Chrome.
4. Avvia il server, sostituendo `ID_ESTENSIONE` con quell'ID:

   ```powershell
   .\.venv\Scripts\python.exe -m server.bridge_server --extension-id ID_ESTENSIONE --workspace .\workspace --allow-host-execution
   ```

   Il parametro `--allow-host-execution` rende esplicita l'esecuzione sul computer.
   Il server ascolta su `http://127.0.0.1:8000` e stampa un token nuovo a ogni avvio.
   Lascia aperto il terminale. Non incollare il token nella conversazione.
5. Apri una conversazione ChatGPT già creata, con `/c/…` nell'indirizzo.
   Dopo aver installato l'estensione, ricarica quella pagina prima di iniziare.
   Apri il popup OmniBridge, incolla il token e verifica il collegamento.
6. Invia nella conversazione il contenuto di `CHATGPT_PROMPT.txt` e aspetta
   che ChatGPT abbia concluso la risposta di preparazione. L'estensione deve
   essere ancora ferma. Solo dopo, attiva la sessione dal popup.
7. Chiedi: «Esegui una prova che stampi `OmniBridge collegato` e la directory
   di lavoro, senza modificare file». Verrà eseguito soltanto un nuovo blocco
   del protocollo `omnibridge/1`, non un generico esempio Python.

Il ritorno predefinito prepara una **bozza** nel composer. Per chiudere il ciclo
senza inviare a mano ogni risultato, seleziona **Invia risultati automaticamente**
prima di avviare la sessione. La sessione si applica a una sola conversazione,
con un numero massimo di passi e una durata stabiliti nel popup. Il pulsante
di arresto interrompe il ciclo e richiede la cancellazione del lavoro attivo.

Per consentire anche PowerShell o Bash, riavvia il server aggiungendo
`--enable-shell`; saranno disponibili solo gli interpreti effettivamente trovati.
Non occorre modificare la Execution Policy per avviare Python come sopra.

### Linux e macOS

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
mkdir -p workspace
.venv/bin/python -m server.bridge_server --extension-id ID_ESTENSIONE --workspace ./workspace --allow-host-execution
```

Il server deve girare sullo stesso computer del browser. `127.0.0.1` dal cloud
indicherebbe il computer cloud, non il PC dell'utente.

## Componenti

| File | Funzione |
| --- | --- |
| `server/bridge_server.py` | Autenticazione, controlli HTTP, lavori asincroni, esecuzione e cancellazione. |
| `server/windows_job.py` | Supervisione dei processi Windows tramite Job Object e avvio subordinato all'assegnazione. |
| `extension/manifest.json` | Permessi e registrazione dell'estensione MV3. |
| `extension/service_worker.js` | Custodia del token, stato della sessione e sole richieste HTTP autenticate. |
| `extension/agent_core.js` | Osservazione della risposta, riconoscimento del protocollo e inserimento del risultato. |
| `extension/protocol.js` | Validazione delle richieste e rappresentazione dei risultati. |
| `extension/popup.html`, `popup.js`, `popup.css` | Collegamento, attivazione e arresto della sessione. |
| `CHATGPT_PROMPT.txt` | Istruzioni del protocollo da fornire alla conversazione. |
| `PROTOCOL.md` | Contratto tra modello, estensione e server. |
| `TECHNICAL_REVIEW.md` | Analisi delle affermazioni del testo iniziale e fonti primarie. |
| `VALIDATION.md` | Verifiche svolte e limiti delle verifiche. |
| `tests/` | Test del server e dell'estensione. |

## Comportamento del prototipo

- Il token è conservato in memoria dal server e in `chrome.storage.session`
  nei contesti fidati dell'estensione. Non viene inoltrato al content script,
  scritto nella pagina o sincronizzato tramite `storage.sync`.
- Le richieste raggiungono solo un indirizzo locale prefissato. Il manifest
  concede il permesso per l'host loopback; il worker usa la porta 8000.
- Il server ammette un'Origin esplicita per l'estensione, oppure una richiesta
  autenticata senza Origin per i client locali. CORS non sostituisce il token.
- Una richiesta avvia un lavoro e torna subito. Il browser interroga il suo ID
  fino all'esito. Ogni richiesta HTTP dura pochi secondi, anche se il codice
  richiede più tempo.
- Gli ID sono deduplicati finché il server resta avviato. Riutilizzare un ID con
  codice differente produce un conflitto. Questa garanzia non sopravvive a un
  riavvio e non è una transazione sui file.
- È ammesso un solo lavoro alla volta. Il codice è limitato a 65.536 caratteri,
  il timeout a 120 secondi e l'output conservato a 65.536 byte complessivi.
- Gli esempi già visibili all'attivazione vengono ignorati. Si considerano
  soltanto le nuove risposte dell'assistente nella conversazione autorizzata.
- Una bozza dell'utente già presente non viene sovrascritta. In caso di
  interfaccia ambigua, il risultato resta recuperabile dal popup.
- I risultati sono dati esterni, identificati da `OMNIBRIDGE_TOOL_RESULT`.
  Non vengono presentati come un vero messaggio di sistema.

## Limiti da conoscere

**Accesso al computer.** Python può leggere e modificare qualunque file accessibile
all'account che avvia il bridge, contattare la rete e avviare programmi. Disabilitare
i linguaggi shell non impedisce a Python di fare le stesse operazioni. Anche `-I`
isola alcune impostazioni Python, non il sistema operativo. Per confinare codice
non affidabile occorre un runner separato con permessi del sistema operativo,
container adeguatamente configurato o macchina virtuale; questa versione non li
implementa.

**Origine delle istruzioni.** Un formato JSON valido non garantisce che il codice
sia corretto o immune da prompt injection. Il token autentica l'estensione, non
l'intenzione espressa dal modello. In modalità automatica, stdout e stderr tornano
alla conversazione cloud: il codice deve stampare soltanto i dati necessari al task.

**Interruzione.** Timeout e cancellazione cercano di terminare il gruppo/albero di
processi. Su Windows il bootstrap viene assegnato a un Job Object prima di poter
avviare il codice richiesto; su POSIX viene creato un gruppo di processi. Questi
meccanismi gestiscono i discendenti ordinari, ma processi creati tramite servizi,
WMI, WSL o al di fuori del gruppo possono sfuggire. Non confinano accesso ai file o
alla rete. L'arresto non annulla modifiche già compiute. Non viene garantito
che un job con exit code zero abbia raggiunto l'obiettivo semantico dell'utente.

**Interfaccia ChatGPT.** Il DOM non è un contratto API stabile. L'estensione verifica
che la generazione sia terminata, ma l'efficacia dipende dai selettori della versione
in uso. Navigazione, ricaricamento, sospensione della scheda, riavvio del server o del
browser possono fermare la sessione. Si preferisce arrestare un caso incerto a
duplicare l'invio o l'esecuzione. L'invio automatico non ha una garanzia di consegna
esattamente una volta attraverso guasti arbitrari.

**Stato Python.** Ogni lavoro crea un nuovo processo: variabili, import e cambi di
directory non persistono fra un comando e il successivo. I file persistono. Installa
gli eventuali pacchetti aggiuntivi nello stesso ambiente Python del server.

**Costi.** Il runner non invoca un secondo LLM. Rimangono uso del servizio cloud,
limiti del piano, consumi locali e manutenzione. Un'integrazione tramite API avrebbe
contabilità propria ed eventuali crediti del piano da verificare; non è implementata
in questo archivio.

## Risoluzione dei problemi

| Sintomo | Verifica utile |
| --- | --- |
| Collegamento assente | Server avviato sul PC del browser, porta 8000 disponibile, token aggiornato. |
| HTTP 401 | Token errato o server riavviato: incolla nel popup il nuovo token. |
| HTTP 403 | ID dell'estensione diverso da quello con cui è stato avviato il server. |
| HTTP 409 | ID riutilizzato con contenuto differente; accerta prima l'esito del comando precedente. |
| HTTP 429 | Un altro lavoro è già in esecuzione. |
| HTTP 503 dopo molti lavori | Registro di deduplicazione pieno: verifica i risultati e riavvia consapevolmente. |
| Nessun comando riconosciuto | Sessione attiva, nuova risposta conclusa, un unico blocco etichettato `omnibridge` contenente JSON col protocollo corretto. |
| Il risultato resta nel popup | Composer non vuoto, selettore cambiato, sessione interrotta o invio non confermato. |
| Il codice non trova un modulo | Installa il pacchetto nel venv usato dal bridge. |
| PowerShell rifiuta un file `.ps1` | La policy di esecuzione del sistema resta applicata; il bridge restituisce l'errore e non cambia la policy. Python resta disponibile. |

Il wrapper PowerShell imposta `$ErrorActionPreference = 'Stop'` per gli errori dei
cmdlet. Per programmi nativi richiamati da PowerShell, il codice deve controllare
anche `$LASTEXITCODE` e propagare un eventuale errore.

## Verifiche riproducibili

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_server.py" -v
node --test tests/test_protocol.cjs tests/test_worker.cjs
```

Node serve soltanto per i test JavaScript, non per usare l'estensione. Consulta
`VALIDATION.md` per le verifiche di integrazione aggiuntive e le piattaforme provate.
