# Sicurezza

- **Approvazione sempre richiesta**: MCP, chat API e browser inseriscono i comandi nella stessa coda. Nessuna sorgente AI può chiamare direttamente l'esecutore.
- **Modifica e rifiuto**: l'utente può modificare lo script in attesa, approvarlo o rifiutarlo. L'approvazione mostra lo script e chiede una seconda conferma.
- **Policy locale**: sono bloccate alcune operazioni ad alto rischio, tra cui `Remove-Item`, formattazione dischi, arresto/riavvio, `Invoke-Expression` e cambio della Execution Policy. Non è un sandbox PowerShell: l'utente deve verificare ogni script prima di approvarlo.
- **No elevazione**: i processi vengono avviati con il token dell'utente corrente, senza `RunAs`.
- **MCP locale**: binding solo su loopback e bearer token casuale per la sessione, o token `PONTEAI_MCP_TOKEN` fornito dall'utente. Il token è mostrato nell'app per configurare il client; non è scritto nel repository o nel registro.
- **Segreti API**: `HF_TOKEN` e `OPENROUTER_API_KEY` vengono letti dall'ambiente e non serializzati. La UI mostra solo se sono presenti.
- **Progetto**: il clic invia al provider il testo inserito e il modello scelto, ma non legge o invia automaticamente file e percorsi locali. L'output è salvato come nuovo Markdown con nome generato, senza sovrascrivere file o eseguire istruzioni. Le risposte incomplete o con tool call sono rifiutate; il documento può comunque contenere codice non attendibile. Non inserire nell'incarico dati da non condividere. Usare solo endpoint HF di generazione compatibili, non gli endpoint embedding gestiti separatamente.
- **CLI Progetto**: avvia lo stesso flusso senza GUI; gli argomenti possono essere visibili nella riga di comando locale e non devono contenere segreti. Copilot e Codex non vengono avviati perché non è verificata una modalità che escluda sia strumenti sia accesso ai file utente.
- **Browser**: profilo Chrome isolato e porta CDP dedicata 9223. L'utente effettua il login manualmente; non vengono riutilizzati profili personali. Ogni azione verifica l'origine HTTPS esatta e che URL/conversazione siano ancora quelle selezionate. La lettura è manuale e deduplicata; non ci sono osservatori o cicli autonomi.
- **Proposte browser ristrette**: la chat non può fornire parametri o script da eseguire. Sono ammessi solo tre codici associati a script fissi di sola lettura; modifica della richiesta bloccata. La risposta di ritorno è testo manuale fino a 280 caratteri, mostrato e confermato separatamente; viene rifiutato il contenuto che corrisponde a comuni formati di credenziali. Non è possibile garantire automaticamente che ogni testo sia privo di dati personali: l'utente deve comunque controllare la preview.
- **Prompt injection**: il contenuto web è non attendibile. Un blocco di codice o una function call non è autorizzazione. Solo una persona può approvare l'esecuzione.
- **Rete**: non viene creato un tunnel pubblico. Non esporre l'endpoint MCP su interfacce di rete diverse da loopback.
- **Registro**: database locale SQLite sotto `%LOCALAPPDATA%\PonteAI`; contiene script e output e va trattato come dato sensibile del PC.

Il test automatico non apre chat autentiche, non invia prompt a servizi esterni e non consuma credito.
