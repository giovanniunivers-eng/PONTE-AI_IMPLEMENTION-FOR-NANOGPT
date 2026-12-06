# Rapporto incidente: perdita del risultato operativo richiesto

Data: 26 novembre 2026
Progetto: Ponte Manuel
Ambiente: conversazione Codex e cartella Ponte Manuel - Riparato

## Obiettivo dichiarato

Il prodotto richiesto è un flusso autonomo avviato dall’utente una sola volta: Ponte invia il lavoro a Gemini; riceve la risposta; passa istruzioni o codice a un runner PowerShell visibile; raccoglie esito e file prodotti; rimanda l’esito a Gemini; ripete il ciclo fino al completamento verificato. Il caso concreto fornito riguarda il completamento della pipeline Slicer indicata nel messaggio [[PONTE_AVVIO]].

## Fatti osservabili nella conversazione

- L’utente ha chiesto esplicitamente cosa dovesse fare Ponte dopo aver ricevuto la risposta di Gemini e ha precisato che doveva inoltrare il lavoro all’esecutore e poi tornare nel ciclo con Gemini.
- In precedenza l’assistente aveva considerato sufficiente il singolo scambio di messaggio, benché quello non eseguisse il lavoro né realizzasse il ciclo autonomo.
- L’utente ha mostrato un ParserError dopo aver incollato in PowerShell il testo [[PONTE_AVVIO]] con il payload JSON. Questo dimostra che quel testo non era un comando PowerShell eseguibile e che mancava il passaggio che avrebbe dovuto interpretarlo e inoltrarlo al runner.
- Nel corso di questa sessione l’assistente ha riconosciuto che il dispatcher e il ciclo completo non erano stati implementati. A questa data non c’è evidenza di un’esecuzione completa della pipeline Slicer tramite Ponte.

## Valutazione tecnica

Il risultato operativo richiesto non è stato consegnato. L’assistente ha perso di vista l’obiettivo di fine a fine, ha confuso il collaudo della comunicazione Gemini con il completamento del prodotto e non ha verificato la presenza di un esecutore collegato al messaggio ricevuto.

Questi sono difetti osservabili nel comportamento e nel flusso di lavoro di questa sessione. Da soli non provano un bug generale del software o della piattaforma: per determinarne la causa servirebbero log interni e telemetria non disponibili in questa sessione. Non va quindi presentata come accertata una causa interna specifica.

## Impatto

- Il ciclo autonomo e la pipeline richiesta restano da completare.
- Il singolo test Gemini non dimostra che il lavoro venga eseguito.
- Le precedenti dichiarazioni di completamento basate sul solo scambio chat non erano sufficienti a dimostrare il risultato richiesto.

## Azione correttiva necessaria

1. Ispezionare il codice effettivo di Ponte e individuare il punto in cui la risposta Gemini viene acquisita.
2. Implementare un dispatcher che riconosca il payload [[PONTE_AVVIO]], validi workspace e obiettivo e avvii la pipeline attraverso un processo PowerShell visibile.
3. Catturare output, codice di uscita e artefatti del runner; riportarli a Gemini come nuovo turno del medesimo ciclo.
4. Terminare solo quando criteri verificabili sul disco confermano tutti gli output richiesti; altrimenti segnalare l’errore senza dichiarare completamento.
5. Eseguire un collaudo end-to-end su un incarico piccolo e poi sul caso Slicer, distinguendo chiaramente test di trasporto, esecuzione e verifica degli artefatti.

## Limite della segnalazione

Questo file documenta i fatti nella cartella locale del progetto. Da questa sessione non è disponibile un canale per inoltrare direttamente un rapporto interno al team che gestisce Codex; il file non equivale a una segnalazione ricevuta da OpenAI.
