# Architettura

POINT è una soluzione .NET 10 per Windows. Le richieste PowerShell usano lo stesso `CommandCoordinator` in-process: un comando viene validato, salvato in SQLite come `PendingApproval`, e può essere eseguito solo dopo l'approvazione dalla UI. La creazione di documenti nella scheda *Progetto* non invoca PowerShell.

```mermaid
flowchart LR
    Browser[Chat browser: Playwright] --> Queue
    Api[Hugging Face / OpenRouter API] --> Queue
    Desktop[Client MCP desktop] --> Mcp[MCP HTTP su loopback]
    Mcp --> Queue[CommandCoordinator]
    Queue --> Policy[Policy locale]
    Queue --> Approval[Approvazioni WPF]
    Approval --> PS[Windows PowerShell senza elevazione]
    Queue --> Audit[SQLite: registro]
    Project[Incarico progetto] --> Provider[OpenRouter / endpoint HF]
    Provider --> Document[Nuovo documento Markdown]
```

## Progetti

- `PonteAI.Core`: policy, coda delle approvazioni, esecuzione PowerShell e registro SQLite.
- `PonteAI.Mcp`: server MCP HTTP con bearer token, associato esclusivamente a `127.0.0.1:8765`; gli strumenti espongono invio, stato e lista delle richieste in attesa.
- `PonteAI.Browser`: Playwright via CDP sulla porta 9223, profilo Chrome dedicato, selezione esplicita scheda/conversazione e lettura manuale dell'ultimo messaggio completo.
- `PonteAI.Api`: chiamate OpenAI-compatible a Hugging Face Router e OpenRouter; function call e blocchi `ponte-ps` vengono accodati, non eseguiti.
- `PonteAI.Agents`: generazione dello snippet MCP per i client desktop.
- `PonteAI.Cli`: interfaccia PowerShell senza GUI per il medesimo `ProjectTaskRunner` e per un invio testuale a una conversazione ChatGPT individuata dal suo URL esatto; `POINT.cmd` usa lo SDK locale e richiede una build precedente. Copilot e Codex sono rilevati nel PATH ma non avviati finché non è garantito l'isolamento richiesto.
- `PonteAI.App`: interfaccia WPF in italiano per panoramica, chat API, approvazioni, canali browser e registro.
- `PonteAI.Tests`, `PonteAI.UiTests` e `PonteAI.Cli.TestHost`: test automatici, smoke test UI FlaUI e trasporto HTTP locale fittizio per la CLI.

## Protocollo delle chat

La scheda *Progetto* è un flusso separato dalla chat con strumenti: invia soltanto modello e incarico a OpenRouter o a un endpoint Hugging Face dedicato compatibile con Chat Completions, senza includere file o percorso locale. La risposta completa diventa un nuovo Markdown nella cartella selezionata; eventuali richieste di strumenti sono rifiutate. Non viene eseguito codice contenuto nel documento.

Per i canali API/MCP, una chat può proporre un comando in un blocco:

```ponte-ps
Get-ChildItem
```

Il codice deve essere approvato nella pagina *Approvazioni*. L'output restituito è quello del processo PowerShell; la richiesta e l'esito vengono registrati in `audit.db` dentro `%LOCALAPPDATA%\PonteAI`.

Nel canale browser non vengono accettati blocchi o script liberi. L'unico protocollo in ingresso è una singola riga `PONTEAI: DATA_ORA`, `PONTEAI: CARTELLA_CORRENTE` o `PONTEAI: VERSIONE_POWERSHELL`, anche quando il testo arriva da un blocco `pre/code` renderizzato. La UI presenta lo script fisso, permette approvazione o rifiuto e registra la decisione. Un testo di risposta è scritto e confermato separatamente dall'utente; l'output locale non è inserito nella risposta.

Ogni azione browser richiede l'origine HTTPS esatta e la stessa URL/conversazione selezionata. Il pulsante di lettura non resta in ascolto e rifiuta messaggi già elaborati; non viene effettuato polling autonomo.

Il comando CLI `chat` esegue un singolo invio esplicito, rifiuta URL duplicati e attende per un tempo limitato una nuova risposta completa nella stessa conversazione. Non attiva la lettura delle proposte PowerShell e non esegue il testo restituito.

## Estensioni

Il profilo Chrome si avvia solo dopo il pulsante dell'utente; usa una cartella separata sotto `%LOCALAPPDATA%\PonteAI\ChromeProfile`. Non riutilizza il profilo del browser personale e non si collega alla porta 9222 usata da altri profili. I client desktop compatibili con MCP possono collegarsi all'endpoint locale mostrato nell'app.
