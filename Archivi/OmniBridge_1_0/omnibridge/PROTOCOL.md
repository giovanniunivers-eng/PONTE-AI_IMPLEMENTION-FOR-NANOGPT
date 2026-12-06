# Protocollo OmniBridge 1

## Dal modello all'estensione

Un nuovo messaggio dell'assistente contiene un solo blocco `omnibridge` con JSON.
Un normale blocco `python` non attiva l'esecuzione. L'oggetto deve rispettare lo schema:

```json
{
  "protocol": "omnibridge/1",
  "request_id": "d62d6bd3-54e1-4d15-a087-46bf5d0c0af8",
  "language": "python",
  "code": "from pathlib import Path\nprint('OmniBridge collegato')\nprint(Path.cwd())",
  "timeout_seconds": 30
}
```

L'UUID dell'esempio è solo dimostrativo: ogni nuovo comando deve avere un ID nuovo.
Riutilizzare lo stesso ID è ammesso soltanto per riferirsi allo stesso identico lavoro,
mai per rappresentare una nuova operazione dopo un errore.

Per concludere:

```json
{"protocol":"omnibridge/1","action":"done","summary":"Verifica terminata: il bridge ha restituito il percorso di lavoro."}
```

`done` arresta il ciclo dell'estensione; non esegue un comando nel server.

## Dall'estensione al server

Tutti gli endpoint applicativi richiedono `Authorization: Bearer TOKEN`.
Il preflight CORS OPTIONS è l'unica eccezione e non esegue azioni applicative.
Il worker usa solo `http://127.0.0.1:8000`.

| Richiesta | Corpo | Risposta |
| --- | --- | --- |
| `GET /health` | Nessuno | Stato, ID dell'istanza server, directory iniziale, linguaggi e limiti. |
| `POST /jobs` | `request_id`, `language`, `code`, `timeout_seconds` | HTTP 202 e snapshot del job. |
| `GET /jobs/{request_id}` | Nessuno | Snapshot attuale. |
| `POST /jobs/{request_id}/cancel` | `{}` con Content-Type JSON | Snapshot e richiesta di annullamento. |

Il campo `protocol` viene verificato dall'estensione e rimosso prima dell'invio
al server, che rifiuta i campi non previsti. Gli UUID vengono normalizzati dal server.

```json
{
  "job_id": "d62d6bd3-54e1-4d15-a087-46bf5d0c0af8",
  "request_id": "d62d6bd3-54e1-4d15-a087-46bf5d0c0af8",
  "status": "completed",
  "result": {
    "success": true,
    "stdout": "OmniBridge collegato\n",
    "stderr": "",
    "returncode": 0,
    "error": null,
    "timed_out": false,
    "cancelled": false,
    "output_truncated": false,
    "duration_ms": 0
  }
}
```

L'esempio è illustrativo: `duration_ms` viene misurato dal server, non è una
prestazione promessa. Il risultato è `null` quando il lavoro è ancora in corso.

Gli stati terminali sono `completed`, `failed`, `cancelled`. `completed` significa
che il processo è terminato e il risultato è disponibile: anche un timeout o un
exit code diverso da zero può avere questo stato. Leggere sempre `result.success`,
`timed_out`, `cancelled`, `error` e `returncode`.

## Deduplicazione e guasti

- Un identico `request_id` con gli stessi parametri recupera lo snapshot esistente.
- Lo stesso ID con parametri differenti dà HTTP 409.
- La capacità è 256 lavori per avvio; gli ID precedenti non vengono eliminati
  automaticamente per fare spazio e rendere possibile una riesecuzione accidentale.
- Il registro è in memoria: un riavvio genera un nuovo token e `server_id`.
- Una risposta HTTP persa non dimostra che il lavoro non sia partito. Non generare
  un nuovo ID per ritentare alla cieca. Recuperare prima l'esito dell'ID originale.
- Dopo un riavvio, la deduplicazione precedente non è più disponibile. Verificare
  gli effetti sui file prima di riprendere operazioni non idempotenti.
- La fine del processo non è una transazione: un errore può lasciare modifiche parziali.

## Ritorno nella conversazione

Il messaggio si apre con `OMNIBRIDGE_TOOL_RESULT` e contiene uno snapshot strutturato
associato alla richiesta. È un messaggio inserito nel composer dell'utente, non un
vero tool message dell'API né un messaggio `system`.

Il testo di stdout/stderr rimane dato non affidabile. La serializzazione JSON
previene l'inserimento di HTML attivo nell'estensione, ma non elimina la possibilità
che il modello interpreti erroneamente istruzioni presenti nei dati.

In modalità bozza il messaggio viene preparato e l'utente lo invia. In modalità
automatica l'estensione usa il pulsante di invio riconosciuto e cerca conferma
dell'eco del messaggio. Se il composer è occupato, il DOM è cambiato o l'invio è
incerto, il ciclo si ferma senza ripetere il comando; il risultato resta nel popup.

## Confini di fiducia

Il token autorizza richieste HTTP. La sessione autorizza una conversazione a
richiedere esecuzioni per un intervallo e un numero di passi. La convalida JSON
autorizza una forma di messaggio. Nessuno di questi tre controlli dimostra che il
codice sia innocuo o che il contenuto della pagina sia autentico.

L'isolamento del codice richiederebbe un confine diverso, applicato dal sistema
operativo. Non è una proprietà del protocollo.
