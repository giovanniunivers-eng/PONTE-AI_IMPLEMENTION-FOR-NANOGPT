# POINT

POINT (nome tecnico del progetto: PonteAI) è un hub per Windows che mette in comunicazione PowerShell, strumenti desktop, chat nel browser e modelli compatibili con le API OpenAI. Le richieste di comando passano da una coda condivisa: **nessun comando viene eseguito senza approvazione esplicita**.

## Avvio rapido

1. Al primo avvio, aprire PowerShell nella cartella del repository ed eseguire `.\tools\Setup-Sdk.ps1` per scaricare lo SDK .NET 10 in `.tools\dotnet`. Lo script verifica il file ZIP con SHA-512 usando i metadati ufficiali Microsoft; non installa software globalmente e non modifica il criterio di esecuzione.
2. Fare doppio clic su `Avvia-POINT.cmd`. Se serve, il launcher ripristina i pacchetti in modalità locked e compila l'app grafica. Agli avvii successivi apre direttamente POINT. Per ricompilare l'intera soluzione, inclusa la CLI, chiudere POINT ed eseguire `.\Avvia-POINT.cmd --build` da PowerShell.

In alternativa, eseguire `.\tools\Build.ps1` e poi `.\.tools\dotnet\dotnet.exe run --project .\src\PonteAI.App`.

Per eseguire uno script bloccato dai criteri locali, non cambiare i criteri di sistema: aprire il file e seguirne i passaggi in una sessione PowerShell autorizzata.

## Flusso automatico

Nella prima scheda di POINT, aprire Gemini nel profilo Chrome dedicato e accedere se richiesto. Per un nuovo incarico, lasciare una sola pagina iniziale Gemini aperta e mantenere selezionata **Nuova conversazione Gemini**. Per usare una chat già aperta, premere **Collega CDP** e selezionare la conversazione.

Scrivere l'incarico e premere **Avvia flusso**. Gemini prepara la bozza, il modello Hugging Face la verifica e Gemini consegna il risultato nella stessa conversazione. La finestra mostra il passaggio in corso e il risultato. **Annulla** interrompe il flusso e, se è in corso la ricerca su un endpoint gestito, attende che il wrapper completi la pausa.

### PowerShell visibile

**Apri PowerShell** apre una console interattiva del tuo account Windows. Puoi usarla mentre POINT è aperto. Per includere PowerShell nel lavoro, seleziona la verifica locale di 3D Slicer oppure scegli e autorizza un file `.ps1` per la sessione. POINT apre una console visibile, attende l'esito e poi passa a Gemini. **Esegui solo PowerShell** prova la procedura senza collegare i provider. La finestra di POINT mostra l'esito. L'output della console resta sul PC.

Il modello precompilato riprende il profilo conversazionale Qwen su Hugging Face Router. Per un endpoint dedicato di generazione, impostare URL HTTPS e modello compatibile con Chat Completions. POINT legge `HF_TOKEN` dall'ambiente. Con **Scegli file** si può aggiungere un documento di testo o Markdown: il wrapper locale cerca i passaggi pertinenti tramite l'endpoint Qwen3 Embedding gestito e li fornisce a Hugging Face per la verifica. Il flusso è disponibile dalla finestra grafica.

## Canali

- **Progetto**: nella scheda *Progetto* scegliere OpenRouter oppure un endpoint Hugging Face dedicato compatibile con Chat Completions, indicare il modello e una cartella locale esistente, scrivere l'incarico e premere *Avvia incarico*. POINT invia l'incarico al provider e salva un nuovo documento Markdown nella cartella scelta. Per OpenRouter serve `OPENROUTER_API_KEY`; per l'endpoint Hugging Face serve `HF_TOKEN`. Le chiavi sono lette dall'ambiente. L'uso può comportare costi.
- **AI desktop**: il server MCP locale espone `run_powershell`, `get_command_status` e `list_pending_approvals`. Copiare un esempio di configurazione da *Integrazioni* nell'app client. Il server ascolta solo su `127.0.0.1`; per l'autenticazione usa un token generato per la sessione, visibile nella schermata Integrazioni.
- **Chat browser**: nella pagina *Canali browser* avviare il profilo Chrome separato di PonteAI, accedere manualmente ai siti, collegare CDP e aggiornare/selezionare una scheda con la conversazione aperta. *Leggi proposta dalla chat* legge una sola volta l'ultimo messaggio completo; riconosce solo `PONTEAI: DATA_ORA`, `PONTEAI: CARTELLA_CORRENTE` o `PONTEAI: VERSIONE_POWERSHELL`. Ogni azione ha anteprima e approvazione locale. Un'eventuale risposta alla chat è sempre scritta dall'utente, mostrata in anteprima e inviata solo dopo una conferma distinta; l'output PowerShell non è mai inoltrato automaticamente.
- **Gemini dalla finestra**: nel profilo Chrome di POINT, aprire una sola pagina iniziale di Gemini e premere *Collega CDP*. Scrivere il messaggio e scegliere *Invia a nuova chat Gemini*. La risposta compare in POINT. Per continuare nella conversazione selezionata, usare *Invia alla chat selezionata*.
- **API**: il client compatibile OpenAI usa `HF_TOKEN` per Hugging Face Router e `OPENROUTER_API_KEY` per OpenRouter. Le chiavi sono lette solo dall'ambiente e non salvate nei file. Il modello HF predefinito è `Qwen/Qwen3-235B-A22B-Instruct-2507`.
- **PowerShell**: le richieste dei client MCP e API entrano nella coda di approvazione. Per le chat browser sono invece ammesse solo le tre operazioni predefinite indicate sopra, senza script liberi.

Le chat web non hanno un canale ufficiale per controllare questo PC. L'automazione browser è soggetta a modifiche dei siti e dei selettori. Il collegamento reale non è ancora completamente collaudato: su ChatGPT è stato individuato un nuovo selettore della risposta assistente, ma il ciclo completo non è verificato; gli altri siti restano da verificare. Per collegare un client desktop è preferibile il server MCP locale; un tunnel di rete non è incluso né necessario.

Il flusso *Progetto* non legge i file esistenti, non esegue shell o strumenti suggeriti dal modello e non sovrascrive file. Non inserire nell'incarico informazioni che non si desidera inviare al provider. Per Hugging Face usare solo un endpoint di generazione testuale con API Chat Completions: gli endpoint embedding privati gestiti separatamente non vanno inseriti qui. Il flusso è stato verificato con provider simulati, non con account o endpoint reali.

Per un endpoint Hugging Face basato su TGI, inserire ad esempio l'URL `https://<endpoint>.endpoints.huggingface.cloud` e il nome modello previsto dal server, spesso `tgi`. Il modello deve avere un template chat compatibile.

Il pulsante **Diagnostica ChatGPT** esamina solo la scheda selezionata e salva conteggi e indicatori strutturali, senza testo della chat, in `%LOCALAPPDATA%\PonteAI\diagnostica-chatgpt.json`.

## Progetto da PowerShell, senza GUI

Dalla cartella del repository, dopo aver preparato lo SDK locale e compilato con il launcher grafico oppure con `.\.tools\dotnet\dotnet.exe restore .\PonteAI.slnx --locked-mode` e `.\.tools\dotnet\dotnet.exe build .\PonteAI.slnx --no-restore`, eseguire ad esempio:

```powershell
.\POINT.cmd progetto --provider openrouter --modello openrouter/auto --cartella 'C:\Progetti\MioProgetto' --incarico 'Crea un documento di progetto'
```

Per un endpoint Hugging Face di generazione usare `--provider huggingface --endpoint 'https://<endpoint>.endpoints.huggingface.cloud'` e il modello previsto dal server. La cartella deve già esistere. Il comando produce il percorso del nuovo Markdown; usa le stesse variabili d'ambiente e precauzioni della scheda *Progetto*. Il testo passato come argomento può essere visibile nella riga di comando locale: non inserirvi segreti.

`.\POINT.cmd agenti` verifica la presenza di Copilot e Codex nel PATH senza avviarli. Gli incarichi con `--provider copilot` o `--provider codex` sono intenzionalmente bloccati: non è stata verificata per le CLI disponibili una modalità che garantisca sia l'assenza di strumenti sia l'assenza di accesso ai file dell'utente. Questo comando non controlla l'app desktop o questa chat. Il flusso CLI è stato verificato con trasporto HTTP locale simulato, non con provider reali.

## Gemini e ChatGPT da PowerShell

### Area di prova manuale

Fare doppio clic su `Prova-Gemini.cmd`. Lo script apre, se serve, il Chrome dedicato di POINT (porta 9223, profilo separato) su Gemini. Dopo l'accesso, premere Invio e scrivere le domande: ognuna viene inviata a Gemini e la risposta compare nella finestra PowerShell. Le domande successive restano nella stessa conversazione. `nuova` seleziona la pagina iniziale già aperta o ne crea una; `esci` o una riga vuota chiude la prova. Le risposte non vengono mai eseguite. La trascrizione viene salvata in `%LOCALAPPDATA%\PonteAI\Prove`.

Per Gemini, autenticarsi nel Chrome dedicato di POINT e aprire una conversazione di prova esistente in una sola scheda. Usare il suo URL completo mostrato nel browser:

```powershell
.\POINT.cmd chat --provider gemini --conversazione 'https://gemini.google.com/app/ID-DELLA-CONVERSAZIONE' --incarico 'Rispondi con una breve frase.'
```

Per partire da una chat vuota, aprire [`gemini.google.com/app`](https://gemini.google.com/app) in una sola scheda del Chrome dedicato e usare:

```powershell
'Rispondi soltanto: PROVA POINT' | .\POINT.cmd chat --provider gemini --nuova --incarico-stdin
```

POINT resta sulla stessa scheda, verifica che sia vuota e, dopo l'invio, si vincola all'URL della conversazione appena creata. Il percorso di PowerShell è stato verificato con Gemini reale, sia dalla pagina iniziale sia in una conversazione già aperta. Vedi [gli esiti del collaudo](docs/COLLAUDO.md#collaudo-reale-gemini-da-powershell).

Il comando restituisce solo il testo della nuova risposta. Per testi con virgolette o più righe, usare la pipeline PowerShell con `--incarico-stdin` al posto di `--incarico`: il testo non passa per la riga di comando di `cmd.exe`. Non inoltrare segreti, file o dati che non si vuole condividere col sito. Non servono chiavi API né Open Interpreter. Gli endpoint Hugging Face di embedding non partecipano alla chat.

Su Windows PowerShell 5.1, per usare la pipeline con caratteri accentati, impostare l'encoding UTF-8 nella sessione corrente: `$OutputEncoding = [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)`.

Nel Chrome dedicato avviato da POINT, autenticarsi e aprire una conversazione di prova esistente in una sola scheda. Copiare l'URL completo di quella conversazione e, dalla cartella del repository dopo la build, eseguire:

```powershell
.\POINT.cmd chat --conversazione 'https://chatgpt.com/c/ID-DELLA-CONVERSAZIONE' --incarico 'Rispondi con una breve frase.'
```

Per entrambi i siti, POINT riconosce l'invio solo se appare un nuovo turno utente con lo stesso incarico, e stampa la risposta completa associata. Nelle chat già aperte attende fino a circa 15 secondi per la conferma dell'invio e fino a 60 secondi complessivi per la risposta. Prima di inviare a Gemini, attende fino a 15 secondi per il caricamento del campo di scrittura o della conversazione. Con Gemini `--nuova`, dopo l'invio usa il limite complessivo di 60 secondi anche per riconoscere il primo turno. Non ritenta automaticamente. Rifiuta schede duplicate, bozze presenti, origine o conversazione cambiate e chat ancora in generazione. Non interpreta né esegue la risposta come script. I selettori dipendono dal sito: le prove offline non equivalgono a un collaudo reale.

## Requisiti e limitazioni

Windows x64, connessione Internet al primo ripristino NuGet e al download dello SDK. Il profilo Chrome di PonteAI richiede accesso manuale ai siti. Il collaudo con account reali, messaggi reali o servizi a pagamento è manuale e descritto in [docs/COLLAUDO.md](docs/COLLAUDO.md).

## Documentazione

- [Architettura](docs/ARCHITETTURA.md)
- [Registro dipendenze](docs/DIPENDENZE.md)
- [Sicurezza](docs/SICUREZZA.md)
- [Collaudo](docs/COLLAUDO.md)
