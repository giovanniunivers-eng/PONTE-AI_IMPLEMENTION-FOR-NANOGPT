# Ponte Manuel

Apri **Avvia il ponte.exe** per il pannello. **Mostra stato del ponte.exe** mostra il risultato del controllo delle chat. **Ferma il ponte.exe** ferma anche la sorveglianza personale. In **Servizi** puoi scegliere se avviare il ponte al prossimo accesso a Windows. Chiudere il pannello con **0** lascia il servizio operativo.

## Scegliere una chat

1. Apri la conversazione nel Chrome del ponte, quello con la porta locale 9222.
2. Nella cartella **Servizi** fai doppio clic su **Collega ChatGPT**, **Collega Gemini** o **Collega OpenRouter**. Con più schede dello stesso servizio scegli il numero dal titolo. Con una sola scheda il ponte la seleziona direttamente. Se il sito è chiuso il ponte ne apre la pagina iniziale.
3. Nella stessa scheda puoi aprire una conversazione diversa. Il controllore rileva il cambiamento al controllo successivo, circa ogni minuto. Se passi a un'altra scheda, premi ancora **Collega** per sceglierla. **Scollega** rimuove il servizio dal ponte. Puoi tenere la pagina aperta.

**Collega Hugging Face** seleziona il pannello degli endpoint. Puoi gestire i servizi dal pannello. I due endpoint privati per embedding utilizzano il controllore dedicato installato in Interpreter-Tools. Qwen per la conversazione usa il profilo API di **Mostra stato del ponte**. Il pannello **5** apre le impostazioni, **6** cambia profilo. Il runtime rilegge modello e provider a ogni richiesta. Le tariffe dipendono dal servizio selezionato.

## Solleciti

Con il ciclo abilitato, il ponte manda a Gemini **PROCEDIAMO FINO ALLA FINE** circa ogni 60 secondi quando la chat è disponibile. Dopo un invio confermato senza risposta il primo sollecito scatta a 60 secondi e i successivi a intervalli di 50 secondi. La generazione in corso e una bozza aperta fanno attendere il ponte. La risposta conclude la serie dei 50 secondi. **Ferma solleciti Gemini** e **Attiva solleciti Gemini** controllano il ciclo. Un cambio di conversazione annulla i solleciti della richiesta precedente. Una consegna incerta si controlla nella chat prima di riarmare il ciclo. I tempi effettivi includono il tempo che Chrome impiega a confermare gli invii.

Gemini coordina. Venice e ChatGPT rispondono su richiesta. In una chat collegata scrivi **PONTE SCHEMA** per richiamare i comandi, **PONTE RIPARA** per richiedere una verifica dei collegamenti, **PONTE STATO** per leggere il profilo o **PONTE AI** seguito dalla domanda per interrogare Qwen o l'altro modello selezionato. Per inoltrare una domanda usa **PONTE VENICE**, **PONTE CHATGPT** o **PONTE GEMINI** seguito dal testo. Il ponte gestisce un incarico alla volta per conversazione. Aspetta la presa in carico prima di dare il comando successivo nella stessa chat.

## Riparare o chiedere assistenza

- **Ripara il ponte.exe** verifica l'archivio, recupera i file mancanti o modificati e ricollega i servizi. Il supervisore PowerShell controlla il processo ogni 12 secondi e usa la copia locale di Python se quella di Windows supera il tempo di attesa o fallisce la prova delle librerie. Dopo 240 secondi senza aggiornamenti può riavviare il controllore identificato da percorso e PID.
- **Ripristina la versione verificata.exe** ripristina i componenti consegnati e salva i file sostituiti in Documenti, sotto **Interpreter-Tools / Copie prima del ripristino**. Conserva configurazioni valide, lavori, conversazioni, preferenze e registro dei turni. Se il ponte era fermo per tua scelta, resta fermo. In **Ripristino** trovi anche gli ingressi PowerShell e CMD. **Verifica la copia.cmd** esegue il controllo dei file.
- **Assistenza / Prepara rapporto tecnico** scrive **Rapporto per assistenza.txt** nella cartella principale. Il rapporto contiene stato dei canali e comandi disponibili. **Chiedi assistenza a Copilot** o **Chiedi assistenza a ChatGPT** prepara il rapporto negli appunti e apre l'assistente. Incollalo quando vuoi condividerlo. Per ChatGPT il ponte usa l'app desktop ChatGPT se disponibile o la conversazione scelta in Chrome. Per Copilot usa l'app registrata in Windows o la sua pagina web.
- I quattro pulsanti **Attiva** in **Applicazioni** aprono il collegamento originale e registrano l'applicazione nel rapporto del ponte. **Disattiva** toglie la registrazione. La chiusura delle finestre già aperte si gestisce nell'app stessa. Questi collegamenti aprono strumenti esterni. Le chat con lettura e invio integrati sono Gemini, OpenRouter e ChatGPT.

## PowerShell e CMD

Puoi consegnare le istruzioni alla conversazione corrente con i tre pulsanti **Assistenza / Invia schema**. Qwen riceve lo schema insieme a ogni domanda API. Dopo aver attivato un'applicazione puoi scrivere **PONTE APP github**, **PONTE APP github-copilot**, **PONTE APP abacus** o **PONTE APP aiwith** in una chat collegata per aprire il relativo strumento sul PC. **Disattiva** revoca questo comando per quella applicazione.

Esegui questi comandi dalla cartella Ponte Manuel sul Desktop.

```powershell
& '.\Avvia il ponte.exe' stato
& '.\Avvia il ponte.exe' collega chatgpt
& '.\Avvia il ponte.exe' scollega venice
& '.\Avvia il ponte.exe' invia venice 'C:\Lavoro\domanda.txt'
& '.\Avvia il ponte.exe' chiedi 'C:\Lavoro\domanda.txt'
& '.\Avvia il ponte.exe' profili
& '.\Avvia il ponte.exe' profilo hf
& '.\Ripristino\Ripristina.ps1' -Verifica
& '.\Ripristino\Ripristina.ps1' -Ripara
```

In CMD usa per esempio `"Avvia il ponte.exe" stato`. Per gli script locali il comando `esegui` accetta un percorso .py o .ps1 con eventuali argomenti. Il comando `stato` restituisce 0 quando tutti i canali di chat abilitati risultano leggibili e il profilo è configurato, 2 se serve una verifica. Nel JSON figurano l'ora dell'ultimo controllo e l'esito di ogni canale.

## Sorgenti e copia di ripristino

Il codice modificabile si trova in **Documenti / Interpreter-Tools / PontePersonale**. Il launcher, i relay, la libreria browser e Python di riserva appartengono a questa installazione. Il ponte usa Chrome e Node.js installati sul PC. Il profilo HF esistente legge il file di configurazione modello sotto .openinterpreter. Il runtime personale avvia PowerShell, Python e i relay Node. I messaggi tecnici restano consultabili nel pannello e nel registro locale. L'esecutore storico si avvia separatamente su comando dell'operatore.

La cartella **Ripristino** contiene l'archivio della versione consegnata, l'indice dei file al suo interno e l'impronta SHA-256. Conservare l'intera cartella mantiene utilizzabili anche i comandi CMD e PowerShell quando il pannello principale è danneggiato.
