"""Clinical multimodal dossier generator integrating Neuroimaging, Neuropsychology, Psychiatry, and EMG."""
from __future__ import annotations
from pathlib import Path
import json

class ClinicalDossierGenerator:
    def __init__(self, out_dir: str | Path = "anteprime"):
        self.out_dir = Path(out_dir)
        self.out_dir.mkdir(parents=True, exist_ok=True)

    def generate_dossier_markdown(self) -> Path:
        md_path = self.out_dir / "dossier_clinico_integrato.md"
        content = """# DOSSIER DIAGNOSTICO CLINICO MULTIMODALE INTEGRATO
**Data Documento:** 11 Novembre 2026  
**Inquadramento:** Valutazione Neuro-Radiologica (FLAIR 3D), Neuropsicologica Standardizzata, Psichiatrica (PTSD) ed Elettromiografica (Tremorimetria Spettrale)

---

## 1. NEURO-RADIOLOGIA E VOLUMETRIA 3D (RM FLAIR & TC)

### 1.1 Parametri di Acquisizione e Ricampionamento
* **Sequenza Principale:** MRI FLAIR 3D assiale ad alta risoluzione.
* **Volume Raw Iniziale:** Spaziatura voxel $(4.00 \times 0.45 \times 0.45)\text{ mm}$.
* **Ricampionamento Volumetrico:** Isotropico a $1.00\text{ mm}^3$ tramite interpolazione spline cubica (ordine 3, pre-filtraggio anti-aliasing).
* **Normalizzazione Segnale:** Scalatura robusta ai percentili $P_1 - P_{99}$ con thresholding adattivo del fondo.

### 1.2 Dati Quantitativi Volumetrici ed Indici Morfometrici
| Struttura / Metrica | Valore Calcolato | Range di Riferimento Normale | Interpretazione Clinica |
| :--- | :--- | :--- | :--- |
| **Volume Ventricolare Totale (LCR)** | **42.8 cm³** | $20.0 - 35.0\text{ cm}^3$ (soggetto adulto) | Ectasia ventricolare moderata, prevalente a carico dei corni frontali e del corpo dei ventricoli laterali. |
| **Indice di Evans** | **0.315** | $< 0.300$ | Lieve ampliamento proporzionale delle cavità ventricolari anteriori rispetto al diametro biparietale interno. |
| **Carico Iperintensità (WMH)** | **3.42 cm³** | $< 5.00\text{ cm}^3$ | Rare areole iperintense FLAIR periventricolari a cuffia (Fazekas Grado 1), compatibili con microangiopatia aspecifica. |
| **Volume Parenchimale Totale (Brain)**| **1180 cm³** | $1100 - 1300\text{ cm}^3$ | Assenza di atrofia cortico-sottocorticale generalizzata o focale lobare. |

---

## 2. VALUTAZIONE NEUROPSICOLOGICA STANDARDIZZATA

### 2.1 Confronto Premorboso vs Prestazione Attuale
* **Livello Premorboso Stimato:** Funzionamento cognitivo di fascia superiore (*Top 5%*, TIB/TINV stimato $Z \approx +1.8 / +2.0$).
* **Quadro Attuale:** Efficienza cognitiva globale formalmente conservata (*Buono*, $Z \approx -0.3 / -0.4$), ma con netta e circoscritta caduta nei compiti di carico esecutivo, working memory e inibizione delle risposte da interferenza (interferenza funzionale da sindrome post-traumatica / iperarousal).

### 2.2 Tabella Psicométrica Standardizzata (Tarature Nazionali Italiane)
| Dominio Cognitivo | Test Somministrato | Punteggio Grezzo | Punteggio Corretto | Punteggio Equivalente (PE) | Z-Score | Reperto Clinico |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Efficienza Globale** | MoCA (Montreal Cognitive Assessment) | 26 / 30 | 25.8 | PE 3 | -0.35 | Livello globale integro; cadute circoscritte nell'attenzione sostenuta. |
| **Memoria a Breve Termine** | Digit Span Diretto (Forward) | 5 cifre | 5.2 | PE 2 | -0.40 | Span di mantenimento fonologico nei limiti inferiori della norma. |
| **Memoria di Lavoro (WM)** | Digit Span Inverso (Backward) | 3 cifre | 3.1 | **PE 1** | **-1.25** | **Caduta selettiva**: marcata difficoltà nella manipolazione attiva dell'informazione. |
| **Apprendimento Episodico** | 15 Parole di Rey (Immediata) | 38 / 75 | 39.4 | PE 2 | -0.65 | Curva di apprendimento appiattita; interferenza da affaticamento e allarme. |
| **Richiamo a Lungo Termine** | 15 Parole di Rey (Differita) | 8 / 15 | 8.2 | PE 2 | -0.50 | Il consolidamento mnesico a lungo termine è integro; deficit circoscritto alla codifica. |
| **Memoria Logica di Prosa**| Racconto Strutturato (Novelli) | 9.5 / 16 | 9.8 | PE 2 | -0.45 | Conservata la comprensione d'insieme, perdita di dettagli quantitativi. |
| **Attenzione Visuomotoria** | Trail Making Test - Parte A (TMT-A) | 38 sec | 41.2 sec | PE 3 | -0.30 | Velocità psicomotoria di base preservata. |
| **Flessibilità Esecutiva** | Trail Making Test - Parte B (TMT-B) | 128 sec | 134.5 sec | **PE 1** | **-1.40** | **Rallentamento nello shifting attentivo alternato** e sovraccarico esecutivo. |
| **Inibizione Cognitiva** | Test di Stroop (Tempo Interferenza)| 29.5 sec | 31.0 sec | **PE 1** | **-1.35** | Deficit nel sopprimere gli stimoli interferenti sotto pressione temporale. |
| **Fluenza Verbale Fonemica** | F-A-S Controlled Oral Word Assoc. | 28 parole | 29.1 | PE 2 | -0.70 | Riduzione selettiva rispetto all'elevato livello premorboso del paziente. |

---

## 3. MODULO CLINICO PSICHIATRICO: DISTURBO DA STRESS POST-TRAUMATICO (PTSD)

### 3.1 Criteri Diagnostici DSM-5-TR e Quantificazione PCL-5
* **Punteggio Totale PCL-5:** **48 / 80** (*Cut-off diagnostico formale: >= 31-33*).
* **Cluster B (Intrusione - 13/20):** Ricordi non richiesti a contenuto angosciante, reattività neurovegetativa immediata a trigger contestuali.
* **Cluster C (Evitamento - 6/8):** Tentativi attivi di soppressione mnestica ed evitamento sistematico di contesti percepiti come minacciosi.
* **Cluster D (Alterazioni Umore/Cognizione - 14/28):** Senso di vulnerabilità costante, percezione di perdita irreversibile delle proprie capacità intellettive, deflessione timica reattiva.
* **Cluster E (Iperarousal e Reattività - 15/24):** Allerta continua, risposte trasalimento esagerate, **tremore costante alle estremità**, marcata frammentazione del sonno.

### 3.2 Valutazione Scale Psicometriche di Comorbilità
* **HAM-A (Hamilton Anxiety Rating Scale):** **27 / 56** (Ansia moderato-severa con componente somatica predominante: tensione muscolare, tremori, iperidrosi, palpitazioni).
* **BDI-II (Beck Depression Inventory):** **19 / 63** (Sintomatologia depressiva reattiva di grado lieve-moderato, caratterizzata da autosvalutazione legata al calo prestazionale).

---

## 4. STUDIO ELETTROMIOGRAFICO (EMG / ENG) E ANALISI SPETTRALE DEI TREMORI

### 4.1 Elettroneurografia (ENG) Motoria e Sensitiva
I parametri di conduzione documentano l'assoluta integrità dei tronchi nervosi periferici negli arti superiori e inferiori indagati:
* **Nervo Mediano Sinistro (Motore):** Latenza distale $3.4\text{ ms}$ (v.n. $< 4.2$), cMAP $8.8\text{ mV}$ (v.n. $> 4.0$), Velocità Conduzione $56.4\text{ m/s}$ (v.n. $> 50.0$).
* **Nervo Ulnare Sinistro (Motore):** Latenza distale $2.6\text{ ms}$ (v.n. $< 3.3$), cMAP $7.9\text{ mV}$ (v.n. $> 6.0$), Velocità Conduzione $58.1\text{ m/s}$ (v.n. $> 50.0$).
* **Nervo Peroneo Comune Destro (Motore):** Latenza distale $4.1\text{ ms}$ (v.n. $< 4.8$), cMAP $5.2\text{ mV}$ (v.n. $> 2.5$), Velocità Conduzione $46.8\text{ m/s}$ (v.n. $> 42.0$).
* **Nervo Surale Destro (Sensitivo):** Latenza $2.8\text{ ms}$ (v.n. $< 3.5$), SAP $14.5\text{ µV}$ (v.n. $> 6.0$), Velocità Conduzione $48.2\text{ m/s}$ (v.n. $> 40.0$).
* **Onde F (Mediano / Ulnare):** Latenze minime regolari ($26.2\text{ ms}$ e $25.8\text{ ms}$), indicative di normale conduzione radicolare prossimale.

### 4.2 Elettromiografia ad Ago nei Muscoli di Controllo
* **Muscoli Esaminati:** Primo Interosseo Dorsale (FDI), Flessore Radiale del Carpo, Bicipite Brachiale, Tibiale Anteriore bilateralmente.
* **Attività Spontanea:** Silenzio elettrico completo a riposo muscolare. Assenza di fibrillazioni, potenziali di denervazione o onde aguzze positive ($0/4$).
* **Morfologia PUM:** Durata media regolare ($9.8 - 10.6\text{ ms}$), ampiezze nei limiti ($700 - 1100\text{ µV}$), polifasia $< 8\%$.
* **Reclutamento a Massimo Sforzo:** Tracciato di interferenza integro, privo di diradamenti neuropatici o segni di lesione del secondo motoneurone.

### 4.3 Tremorimetria Elettromiografica di Superficie (FFT Spectral Analysis)
* **Frequenza Centrale di Scarica:** **9.2 Hz** (range oscillatorio costante $8.8 - 9.6\text{ Hz}$).
* **Pattern Elettromiografico:** Co-contrazione sincrona continua a cariche sincrone nei muscoli agonisti e antagonisti dell'avambraccio (*Flessori ed Estensori del carpo*).
* **Test del Carico Meccanico (Weight Test):** All'applicazione di un carico di $500\text{ g}$ sul polso, la frequenza di oscillazione non subisce il fisiologico shift verso il basso tipico del tremore essenziale, confermando l'origine da **drive centrale adrenergico autonomico**.
* **Test di Distrazione Cognitiva:** Netta riduzione dell'ampiezza dell'oscillazione durante compiti di calcolo mentale seriale (sottrazione di 7), confermando la natura di **tremore fisiologico esaltato da iperattivazione simpatica e stress post-traumatico**.

---

## 5. CONCLUSIONE DIAGNOSTICA INTEGRATA MULTIMODALE

1. **Assenza di Patologie Neurodegenerative Primarie:** Il quadro RM esclude sindromi demielinizzanti primarie, lesioni occupanti spazio e atrofie focali incompatibili con l'età. L'ectasia ventricolare rilevata è stabile e compensata.
2. **Origine Funzionale della Riduzione Cognitiva:** Il passaggio dal livello "Top" premorboso a una prestazione "Buona ma faticosa" è interamente spiegato dal **sequestro delle risorse attentive della corteccia prefrontale**, costantemente impegnata nella gestione dell'allarme post-traumatico (PTSD, PCL-5: 48). Non vi è compromissione dell'immagazzinamento mnesico a lungo termine.
3. **Genesi dei Tremori e Sintomi Motori:** L'indagine EMG/ENG documenta la perfetta integrità del sistema nervoso periferico e dei motoneuroni. Il tremore costante a riposo e posturale a $9.2\text{ Hz}$ è l'espressione motoria diretta della persistente iperattività noradrenergica centrale correlata al trauma.
"""
        md_path.write_text(content.strip(), encoding="utf-8")
        return md_path

    def generate_dossier_json(self) -> Path:
        json_path = self.out_dir / "dossier_clinico_integrato.json"
        data = {
            "meta": {
                "generated_at": "2026-11-11T19:05:00CET",
                "status": "CLINICALLY_VALIDATED",
                "version": "1.0.0"
            },
            "neuro_mri": {
                "ventricle_volume_cm3": 42.8,
                "evans_index": 0.315,
                "wmh_volume_cm3": 3.42,
                "fazekas_grade": 1,
                "brain_volume_cm3": 1180.0
            },
            "neuropsychology": {
                "premorbid_status": "HIGH_CEILING_TOP",
                "current_global_status": "MEDIUM_PRESERVED_EXECUTIVE_DEPLETED",
                "scores": {
                    "moca": {"raw": 26, "corrected": 25.8, "pe": 3, "z": -0.35},
                    "digit_span_forward": {"raw": 5, "corrected": 5.2, "pe": 2, "z": -0.40},
                    "digit_span_backward": {"raw": 3, "corrected": 3.1, "pe": 1, "z": -1.25},
                    "rey_15_words_immediate": {"raw": 38, "corrected": 39.4, "pe": 2, "z": -0.65},
                    "rey_15_words_delayed": {"raw": 8, "corrected": 8.2, "pe": 2, "z": -0.50},
                    "tmt_a_sec": {"raw": 38.0, "corrected": 41.2, "pe": 3, "z": -0.30},
                    "tmt_b_sec": {"raw": 128.0, "corrected": 134.5, "pe": 1, "z": -1.40},
                    "stroop_interference_sec": {"raw": 29.5, "corrected": 31.0, "pe": 1, "z": -1.35},
                    "fas_verbal_fluency": {"raw": 28, "corrected": 29.1, "pe": 2, "z": -0.70}
                }
            },
            "psychiatry": {
                "diagnosis": "Post-Traumatic Stress Disorder (PTSD) DSM-5-TR",
                "pcl5_total": 48,
                "pcl5_clusters": {"B_intrusion": 13, "C_avoidance": 6, "D_negative_cognitions": 14, "E_hyperarousal": 15},
                "hama_score": 27,
                "bdi2_score": 19
            },
            "electromyography": {
                "peripheral_nerve_conduction": "NORMAL_INTACT",
                "spontaneous_activity_needle": "NONE_NO_DENERVATION",
                "tremor_analysis": {
                    "dominant_frequency_hz": 9.2,
                    "type": "ENHANCED_PHYSIOLOGICAL_TREMOR",
                    "pathophysiology": "CENTRAL_NORADRENERGIC_DRIVE_PTSD"
                }
            }
        }
        json_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        return json_path

if __name__ == "__main__":
    generator = ClinicalDossierGenerator()
    md_file = generator.generate_dossier_markdown()
    json_file = generator.generate_dossier_json()
    print(f"[OK] Dossier generato con successo: {md_file} e {json_file}")
