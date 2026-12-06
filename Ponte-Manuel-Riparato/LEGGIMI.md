# Ponte Manuel

Apri **Avvia Ponte Manuel.cmd**. Windows richiede l'elevazione tramite UAC all'avvio della sessione; PowerShell resta visibile. Il titolo indica **Amministratore** solo se Windows ha concesso il token elevato. Il worker eredita i permessi effettivi del processo Ponte. Il pannello mostra gli indirizzi delle conversazioni configurate e permette di correggerli.

1. Usa **Apri Chrome del ponte**. Il Ponte identifica e riusa la sessione Chrome gia' aperta tramite PID, profilo, porta e identita' CDP; conserva la cartella del profilo dov'e' e non copia cookie o password. Se la sessione non e' identificabile, si ferma senza creare un profilo sostitutivo. L'identita' viene registrata in `chrome-session.json` sotto `%LOCALAPPDATA%`.
2. Parti da **https://gemini.google.com/** nella sessione Chrome del ponte. Lascia aperta la conversazione da usare e premi **Collega Gemini**. Se ci sono piu' schede Gemini, incolla l'indirizzo esatto della chat.
3. Scrivi l'incarico e premi **Avvia**. Con il solo Gemini selezionato, il Ponte avvia il ciclo operativo: Gemini propone un passaggio PowerShell, il Ponte lo esegue nella stessa sessione PowerShell per l'intero Workflow e invia a Gemini output e codice di uscita. Il ciclo continua senza tetto di azioni o durata degli script fino al marker **[[PONTE_COMPLETATO]]** e mostra il risultato finale. Variabili, funzioni e directory restano disponibili tra le azioni. Le azioni Gemini usano JSON in un blocco di codice; risposte con formato errato vengono richieste di nuovo senza eseguirle. **Invia a Gemini** resta un invio singolo senza esecuzione. Se selezioni ChatGPT o Venice, il Ponte li usa per rivedere il risultato e rimanda la revisione a Gemini. **Diagnostica** verifica lo stato delle schede. **Pausa**, **Riprendi** e **Arresta** agiscono sul Workflow senza conferme per ogni comando.

Puoi incollare il blocco **[[PONTE_AVVIO]]...[[/PONTE_AVVIO]]** nel campo **Incarico** e premere **Avvia**. Il Ponte legge l'obiettivo e controlla che il workspace indicato esista. Non incollare quel blocco nella console PowerShell. Il worker PowerShell resta in background, mentre la finestra del Ponte mostra l'azione in corso. Script, log completi, esiti e checkpoint restano in .ponte-runs/<id-incarico>_<id-esecuzione>/ dentro il workspace. L'estratto inviato a Gemini può essere abbreviato; il file originale non viene troncato.

Se Gemini ha già risposto, premi **Leggi ultima risposta**. Il ponte riporta la risposta della scheda selezionata nel riquadro del risultato. Se premi **Invia a Gemini** con lo stesso testo già presente nell’ultimo turno della chat, il ponte recupera quella risposta.

Se il clic di prova sul pulsante va in timeout prima dell’invio, la bozza resta nel compositore di Gemini. Puoi premere **Invia a Gemini** ancora una volta: il ponte riutilizza la bozza solo se coincide con l’incarico e non contiene allegati. Una bozza diversa resta intatta. Se il messaggio è già comparso nella chat, usa **Leggi ultima risposta**.

Dopo che Gemini ha ricevuto un messaggio, il ponte continua a controllare la stessa conversazione fino alla risposta completa. Durante l’attesa non invia altri messaggi. Il pannello mostra un aggiornamento ogni 30 secondi; **Arresta** interrompe l’attesa. **Leggi ultima risposta** riprende la lettura del turno già presente, anche se Gemini sta ancora generando.

Per una prova documentata, lascia vuoti i riferimenti Hugging Face e scrivi `Rispondi soltanto con PONTE-OK-2611`. Premi una volta **Invia a Gemini**. Il riquadro del risultato deve mostrare `PONTE-OK-2611`. Il file **Rapporto prove Gemini.txt** registra le fasi del tentativo, l'esito e il confronto con il testo atteso. Se il tentativo si interrompe, controlla la conversazione prima di un eventuale altro invio.

**Verifica locale.cmd** esegue le prove con risposte simulate. Per aprire una console interattiva usa **Apri PowerShell**.

## Riferimenti Hugging Face

Per un normale incarico di codice, lascia vuota la sezione **Riferimenti Hugging Face**. Il ponte usa le chat selezionate. Se scegli un documento `.txt` o `.md`, cerca i passaggi più pertinenti con il tuo endpoint Qwen3 Embedding `qwen3-embedding-0-6b-gguf-yll`. Con un PNG facoltativo, EmbeddingGemma 2 confronta l’immagine con i passaggi del documento e li ordina per somiglianza. Le chat ricevono gli estratti selezionati.

Il wrapper locale gestisce l’attivazione esclusiva e la pausa. L’interfaccia indica il modello usato e la conferma della pausa prima dell’invio alle chat. **Verifica locale.cmd** collauda l’alternanza con endpoint simulati.

Questa copia vive in una cartella distinta. I sorgenti di origine e lo ZIP di ripristino precedente sono disponibili separatamente.

## Sessione Chrome e permessi

Il Ponte conserva la sessione Chrome selezionata in `chrome-session.json` sotto `%LOCALAPPDATA%\PonteManuelRiparato`. Il file registra il percorso reale del profilo, PID, porta e identita' CDP, non cookie o password. Non spostare o copiare a caldo la cartella del profilo. Il programma non la elimina durante aggiornamenti o pulizie del progetto.

Il worker eredita i permessi effettivi del processo Ponte. Se il titolo del pannello indica **Amministratore**, anche PowerShell opera con quel token elevato; non viene dichiarata un'elevazione se Windows non l'ha concessa. In caso di arresto durante uno script, il log registra l'azione come incerta e il Ponte non la riesegue automaticamente: controlla gli effetti nel log prima di ripartire.
