# GioGio
Progetto GioGio per sviluppare e integrare, in modo modulare, funzionalità per Open Interpreter e una workstation AI Windows.

## Metadati DICOM

Con Python 3.10 o successivo, installare le dipendenze con
`python -m pip install -r requirements.txt`, poi eseguire i test con
`python -m unittest discover tests`.

```python
import json
from neuro.dicom_inspector import inspect_directory

summary = inspect_directory(r"D:\DatiSintetici\Serie")
print(json.dumps(summary, indent=2))
```

Il modulo legge un file alla volta, senza decodificare i pixel, e non segue
collegamenti simbolici o punti di reparse Windows. Usare directory locali
stabili, non modificate contemporaneamente da processi non fidati.
Il risultato contiene serie distinte, metadati mancanti come `None` e valori
variabili come liste. `NumberOfSlices` conta i frame dichiarati (uno per file
single-frame), non le posizioni anatomiche uniche; non deduplica le copie.
I file non DICOM sono conteggiati separatamente; gli errori di lettura producono
`status: "partial"` e diagnostica per file. Gli errori di scansione sollevano
eccezioni. Non effettua interpretazioni cliniche.

**Riservatezza:** `PatientID`, descrizioni e nomi dei file possono identificare
pazienti. Il risultato non e anonimizzato: non pubblicarlo su GitHub o nei log
della CI e usare esclusivamente dati sintetici per i test.

## Volume CT e windowing

```python
from neuro.series_loader import load_series_volume, apply_window

series = load_series_volume(r"D:\DatiSintetici\Serie", "1.2.3.4")
volume = series["volume"]  # int16, [Z, Y, X], HU
spacing = series["spacing"]  # (dz, dy, dx), millimetri
brain = apply_window(volume, window_center=40, window_width=80)
bone = apply_window(volume, window_center=500, window_width=2000)
```

Il loader filtra per SeriesInstanceUID prima di decodificare i pixel, poi legge
una fetta per volta nel volume finale in memoria. Servono RAM sufficiente per il
volume e una directory stabile durante la lettura. Non e un visualizzatore ne
uno strumento diagnostico; non scrive file e non anonimizza i metadati.

Sono supportate serie CT grayscale single-frame con geometria coerente e
RescaleSlope/RescaleIntercept espliciti. Ordinamento crescente per
ImagePositionPatient[2]; se manca una posizione si usa InstanceNumber per
l'intera serie. dz deriva dalle distanze Z regolari, oppure da SliceThickness
nel fallback e per una sola fetta: nel fallback non e possibile verificare
spazialmente eventuali fette mancanti. PixelSpacing definisce (dy, dx).
Orientamento, se presente, deve essere assiale e coerente; serie oblique,
inclinate, multiframe, duplicate o irregolari richiedono un loader con
ricampionamento e vengono rifiutate. I valori HU frazionari sono arrotondati
all'intero piu vicino (parita in caso di mezzo); overflow int16 genera errore,
non saturazione. Per pixel compressi possono servire decoder pydicom aggiuntivi:
gli errori di decodifica sono propagati, senza restituire volumi incompleti.

Il windowing e un clipping simmetrico tra center-width/2 e center+width/2,
normalizzato a uint8 [0, 255], senza modificare il volume originale.
Non applica la formula DICOM VOI LUT LINEAR con correzione di mezzo pixel.
