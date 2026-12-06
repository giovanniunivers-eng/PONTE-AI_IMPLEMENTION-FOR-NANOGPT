# Verifica del pacchetto

Data: 5 novembre 2026. Ambiente di verifica: Linux, Python 3.12.14, Node 24.22.1.

## Risultati

| Gruppo | Eseguiti con esito positivo | Saltati | Metodo |
| --- | ---: | ---: | --- |
| Server | 16 | 1 | FastAPI TestClient e veri processi Python locali. |
| Protocollo | 10 | 0 | Node test runner. |
| Service worker | 8 | 0 | Worker reale in contesto VM, API Chrome e HTTP simulate. |
| Adattatore DOM | 5 | 0 | Codice reale su fixture HTML con jsdom; composer textarea e pulsante di invio simulati. |
| **Totale** | **39** | **1** | **Nessun test fallito.** |

Controllati anche sintassi Python e JavaScript, parsing del manifest e presenza
dei file a cui si riferisce l'estensione.

## Che cosa è stato effettivamente verificato

Il server rifiuta richieste senza token o con token errato, origini e Host non
autorizzati, corpo eccessivo, parametri sconosciuti, linguaggi disabilitati e timeout
fuori intervallo. Il preflight dell'estensione funziona senza concedere esecuzione
anonima. È stato controllato il limite anche con corpo inviato a blocchi.

Le esecuzioni reali hanno verificato directory iniziale, stdout, stderr ed exit code;
deduplicazione di un comando che incrementa un file; conflitto sul riuso dell'ID;
rifiuto di concorrenza; cancellazione dopo l'avvio; timeout con output parziale;
drain di output voluminoso; omissione di un segreto di prova dall'ambiente del figlio;
pulizia di discendenti POSIX e registro pieno senza perdita degli ID.

Un errore simulato nella terminazione del processo verifica che il job mantenga
un esito recuperabile e che il server interrompa l'ammissione di altre esecuzioni.

I test del worker controllano che il token non compaia nello stato pubblico,
che messaggi da un'altra scheda/frame/origine non eseguano codice, che la risposta
persa di un POST venga recuperata con GET e che un riavvio simulato del worker
non produca un secondo POST. Controllano inoltre conflitti, presa in carico unica
del risultato, modalità bozza, arresto e cancellazione anche quando la pagina
non risponde alla notifica.

Le fixture DOM verificano che i comandi preesistenti e le risposte ancora in
generazione siano ignorati; che una risposta soltanto stabile, senza evidenza di
completamento, non venga eseguita; che una bozza dell'utente non venga sovrascritta;
che l'invio automatico sia singolo e confermato dall'eco; e che più risposte nuove
ambigue provochino un arresto.

## Che cosa resta da verificare sul PC

- **Windows:** il test specifico dei Job Object è incluso ma non è stato eseguito
  su Linux. Le API native, i permessi effettivi e l'Execution Policy vanno verificati
  sul computer Windows. Il codice è stato confrontato con la documentazione Microsoft.
- **Chrome e ChatGPT reali:** non è stato aperto un browser autenticato dell'utente.
  I selettori, il completamento delle risposte e l'editor contenteditable effettivo
  richiedono una prova reale. Una fixture DOM non equivale alla convalida di React,
  ProseMirror o dell'interfaccia distribuita da ChatGPT.
- **Sospensioni reali del browser:** il riavvio del worker è simulato. Il browser
  può sospendere schede e timer; non viene garantito un ciclo ininterrotto.
- **Codice ostile:** non viene certificata una sandbox. Il runner conserva le
  autorizzazioni dell'account e non applica limiti a memoria, CPU, disco o rete
  del codice oltre ai controlli espressamente descritti.
- **Risultato del compito:** non sono stati spostati o rinominati i PDF dell'utente.
  Il test sui file usa soltanto directory temporanee create per la verifica.

## Riproduzione

Con Python installato e un ambiente virtuale attivo:

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -p 'test_server.py' -v
```

Con Node 24 o successivo, per tutti i test JavaScript:

```bash
npm install --ignore-scripts
npm test
```

Per i soli test di protocollo e worker non occorre installare jsdom:

```bash
node --test tests/test_protocol.cjs tests/test_worker.cjs
```

Versioni usate: FastAPI 0.162.0, Uvicorn 0.54.0, Starlette 1.10.0,
Pydantic 2.14.2, HTTPX 0.28.1, jsdom 30.1.3. Starlette ha emesso un avviso
di deprecazione sull'adattatore HTTPX del TestClient; i test sono passati.

## Limite della conclusione

Queste prove dimostrano il comportamento dei componenti nei casi elencati.
Non dimostrano assenza assoluta di vulnerabilità, compatibilità universale
con il DOM ChatGPT o affidabilità da prodotto enterprise.
