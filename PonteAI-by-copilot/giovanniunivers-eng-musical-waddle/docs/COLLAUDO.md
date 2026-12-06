# Collaudo

## Automatico

1. Verificare che `tools\Setup-Sdk.ps1` riporti SDK `10.0.404` e che `.tools\dotnet\dotnet.exe --version` restituisca la stessa versione.
2. Eseguire `tools\Build.ps1`; controllare `.restore.log`, `.restore.exitcode` e i lockfile NuGet generati.
3. Eseguire il test FlaUI in una sessione Windows con desktop interattivo: verifica la finestra principale e la risposta `200` dell'endpoint `/health` avviato dall'app.
4. Verificare che il processo app esponga `http://127.0.0.1:8765/health` e che `/mcp` senza bearer token risponda `401`.
5. `BrowserChatWorkflowTests` usa una scheda finta e HTML locale in memoria: copre il blocco `pre/code`, approvazione e rifiuto, script predefiniti non modificabili, risposta esplicita senza output locale, duplicati, origine HTTPS e cambio conversazione.
6. `ChatGptSelectorDiagnosticsTests` usa Chrome senza profilo personale e una pagina fittizia intercettata localmente: verifica entrambi i layout ChatGPT, la lettura del solo assistente, il blocco dei turni incompleti o ambigui, approvazione e rifiuto, esecuzione PowerShell predefinita con registro, risposta esplicita, cambio conversazione e diagnostica priva di testo. Nessuna richiesta viene inoltrata al sito reale.
7. `ProjectTaskWindowTests` usa la finestra effettiva di POINT con un server HTTP locale simulato per OpenRouter e Hugging Face: verifica il documento creato, il file preesistente non modificato, la richiesta priva di strumenti e l'errore HTTP 401 senza creare file. `ProjectTaskRunnerTests` copre anche endpoint non validi, risposte incomplete e richieste di strumenti. Nessun provider reale viene contattato.
8. `ProjectCliTests` avvia PowerShell non interattivo con `PonteAI.Cli.TestHost`, che usa lo stesso handler della CLI di produzione e un server HTTP loopback fittizio per entrambi i provider; controlla il Markdown e il rifiuto di opzioni errate e agenti. L'host di prova non è la CLI di produzione e non contatta servizi reali.
9. `BrowserCliTests` esercita il comando `chat` con Chrome senza profilo personale, pagina ChatGPT fittizia intercettata e nessun accesso alla rete; verifica incarico, risposta e rifiuto di schede duplicate. Anche l'host CLI di prova consente un'invocazione PowerShell con la stessa pagina fittizia e lo stesso handler della CLI di produzione.
10. `GeminiCliTests` usa Chrome con pagina Gemini fittizia e richieste esterne bloccate. Alcuni scenari:

    | Prova | Comportamento verificato |
    |---|---|
    | Invio testuale | Legge solo la nuova risposta legata al testo inviato. |
    | Risposta identica alla precedente | Distingue i turni anche quando il testo della risposta è uguale. |
    | Risposta in streaming | Ignora il testo parziale e attende segnali di completamento. |
    | Secondo pulsante nascosto | Usa solo il pulsante visibile. |
    | Bozza già presente | Rifiuta l'invio senza cancellare la bozza. |
    | Due compositori visibili | Rifiuta la destinazione ambigua. |
    | Due pulsanti visibili | Non sceglie arbitrariamente e non invia. |
    | Chat già in generazione | Non aggiunge un nuovo incarico. |
    | Turno estraneo dopo l'invio | Scarta la risposta e non ritenta. |
    | Conversazione cambiata dopo l'invio | Blocca la lettura e non ritenta. |
    | Campo di scrittura in ritardo nella nuova chat | Attende fino a 15 secondi; non invia se trova più campi o se cambia la conversazione. |
    | Primo turno Gemini dopo la soglia dei 15 secondi | Aspetta entro il limite complessivo di 60 secondi, senza reinviare. |

Prova riproducibile da PowerShell con la pagina fittizia, testo accentato, virgolette e `&` (dopo la build):

```powershell
$OutputEncoding = [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
'Ripeti "È POINT" & basta' |
    .\.tools\dotnet\dotnet.exe .\tests\PonteAI.Cli.TestHost\bin\Debug\net10.0-windows\PonteAI.Cli.TestHost.dll chat --provider gemini --conversazione 'https://gemini.google.com/app/point-test' --incarico-stdin
```

Risposta attesa: `È POINT`. Il browser usa la fixture anche se l'URL ha l'origine ufficiale; la prova non verifica l'autenticazione né i selettori del sito reale.

## Manuale locale (senza AI reale)

1. Avviare PonteAI e verificare lo stato MCP; configurare un client di prova MCP locale.
2. Inviare `Get-Location` tramite `run_powershell`: deve apparire in *Approvazioni* senza essere eseguito.
3. Modificare lo script, salvare la modifica, rifiutarlo e controllare il registro.
4. Inviare una seconda richiesta, approvarla, verificare output, exit code e riga di audit.
5. Inviare `Remove-Item C:\temp` e verificare che la policy la blocchi prima dell'accodamento.
6. Collegare un client API finto o mock locale prima di provare un provider esterno.
7. Avviare il profilo Chrome PonteAI, collegare CDP sulla porta 9223 e verificare che le schede del profilo personale restino separate.
8. Nel profilo dedicato, aprire una conversazione, aggiornare le schede e selezionare quella esatta **prima** che arrivi il nuovo messaggio. Chiedere all'assistente di restituire una delle righe consentite (`PONTEAI: DATA_ORA`, `PONTEAI: CARTELLA_CORRENTE`, `PONTEAI: VERSIONE_POWERSHELL`); premere *Leggi proposta dalla chat*, verificare preview e provare sia rifiuto sia approvazione. Dopo la decisione, digitare manualmente una risposta breve, creare la preview e usare la conferma distinta. Verificare che il risultato PowerShell non venga inviato alla chat e che una conversazione cambiata venga bloccata. Messaggi già presenti quando si aggiorna la scheda non sono considerati nuove proposte.

## Collaudo reale

Solo dopo il collaudo locale, accedere manualmente nel profilo Chrome dedicato a Gemini, ChatGPT, Qwen, Hugging Face Chat e OpenRouter. Per ogni sito selezionare la scheda prima di chiedere una nuova risposta contenente una delle tre righe previste. Verificare anteprima, rifiuto e registro; approvare solo dopo aver letto lo script fisso. Non inviare script liberi come `Get-Date` alla chat: per il canale browser non sono accettati.

Stato del collaudo reale: il primo test CLI di ChatGPT è terminato in attesa, senza una risposta in PowerShell. La diagnostica successiva ha rilevato il compositore nuovo e confermato i marcatori di ruolo e completamento dei turni virtualizzati, senza esportare testo. Il correttivo CLI distingue la conferma del turno utente dal completamento della risposta, ma non è stato verificato con un nuovo invio reale. Per Gemini, il collaudo testuale da PowerShell è riportato sotto; non certifica l'approvazione PowerShell dalla GUI sul sito reale. Qwen, Hugging Face Chat e OpenRouter non sono stati collaudati con account reali.

Per diagnosticare ChatGPT, selezionare la conversazione e premere **Diagnostica ChatGPT**. Il controllo esamina solo la scheda selezionata e salva in `%LOCALAPPDATA%\PonteAI\diagnostica-chatgpt.json` conteggi e attributi strutturali ammessi, senza testo, HTML o identificativi dei messaggi. Non invia nulla alla chat. Se la conversazione cambia, il controllo viene annullato; un file precedente rimane invariato e non rappresenta il nuovo tentativo.

Le chiamate API reali a Hugging Face e OpenRouter possono generare costi o usare quote: impostare limiti nel provider e usarle solo su richiesta. I test automatizzati non devono inviare messaggi reali o attivare gli endpoint privati Hugging Face. Non utilizzare l'endpoint embedding, il ponte legacy o il profilo Chrome legacy per questi test.

Il flusso *Progetto* richiede un endpoint Hugging Face HTTPS sotto `endpoints.huggingface.cloud` con API `/v1/chat/completions` e modello dotato di chat template, oppure OpenRouter. Le risposte troncate e le richieste di strumenti non producono file. Compatibilità e costi dei provider reali restano da verificare separatamente. Riferimenti: [API TGI Hugging Face](https://huggingface.co/docs/text-generation-inference/reference/api_reference) e [API OpenRouter](https://openrouter.ai/docs/api/reference/overview).

Per client desktop, incollare il JSON generato nella pagina *Integrazioni MCP* e sostituire/registrare il server nel client secondo la sua configurazione MCP. Non inviare il token in chat o in repository condivisi.

La CLI di progetto non controlla i client desktop. `POINT.cmd agenti` controlla soltanto il PATH: gli incarichi Copilot e Codex restano bloccati senza avvio del processo, poiché non è stata verificata una modalità che impedisca sia strumenti sia accesso ai file dell'utente.

## Collaudo reale Gemini da PowerShell

Prova del 24 novembre 2026 con `POINT.cmd`, nel Chrome dedicato e con incarichi sintetici. Nessuna chiamata API, nessuna attivazione degli endpoint Hugging Face e nessun comando eseguito dalla risposta. Sono passati **10 tentativi consecutivi** dopo i tre problemi iniziali.

| Prova | Esito | Correttivo o comportamento verificato |
|---|---|---|
| 1 | Bloccata prima dell'invio | Riconoscere la home con il parametro `pli`, mantenendo origine, percorso e scheda univoci. |
| 2 | Invio avvenuto; lettura non riuscita | Leggere le sezioni Gemini del layout osservato e attendere lo stato `settled`. |
| 3 | Risposta scartata | Distinguere il cambio dell'ID provvisorio dallo spostamento a un altro turno, usando la posizione del turno nella conversazione verificata. |
| 4 | Esatta | Il cambio di ID durante lo streaming non interrompe la lettura del turno. |
| 5 | Esatta | `--nuova` funziona dalla home e vincola la lettura al nuovo URL. |
| 6 | Esatta | Una richiesta successiva ritorna dalla stessa conversazione. |
| 7 | Esatta | Una risposta testualmente uguale alla precedente non viene scartata. |
| 8 | Esatta | La pipeline conserva virgolette e `&` nell'incarico. |
| 9 | Esatta | La pipeline consegna un incarico su due righe. |
| 10 | Esatta | Un nuovo marcatore distingue la risposta da quelle precedenti. |
| 11 | Esatta | La risposta di due righe conserva l'a capo. |
| 12 | Esatta | `Get-Date` ritorna come testo, non come risultato di esecuzione. |
| 13 | Esatta | La richiesta successiva ritorna un nuovo marcatore, non il testo precedente. |

Nel ricollaudo, il primo tentativo si è fermato prima dell'invio perché il campo di scrittura non era riconosciuto; nella stessa scheda, a caricamento concluso, il campo era visibile e univoco. Nel tentativo seguente il primo turno non è stato confermato entro 15 secondi. Dopo aver esteso l'attesa del primo turno nelle sole nuove chat Gemini al limite complessivo di 60 secondi e aggiunto l'attesa del campo di scrittura, il launcher ha restituito il marcatore esatto `POINT-A0663033` in 13,3 secondi, con codice di uscita `0`. Nessun reinvio automatico.
