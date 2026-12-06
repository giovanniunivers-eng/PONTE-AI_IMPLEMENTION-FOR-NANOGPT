from docx import Document
from docx.shared import Inches, Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_BREAK
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_ROW_HEIGHT_RULE
from pathlib import Path
import re

OUT = Path('/mnt/data/FEM_PPIM_Publication_v1_0/final/FEM_PPIM_Study_Protocol_Anonymous_v1_0.docx')
FIG = Path('/mnt/data/FEM_PPIM_Publication_v1_0/figures')

BLUE = '17365D'
MIDBLUE = '2F5597'
LIGHTBLUE = 'EAF2F8'
GREEN = '2E7D5A'
LIGHTGREEN = 'EAF5EF'
ORANGE = 'C56A1A'
LIGHTORANGE = 'FDF1E5'
RED = 'A94442'
LIGHTRED = 'FBEAEA'
GRAY = '5F6B7A'
LIGHTGRAY = 'F2F4F7'
DARK = '1F2933'
WHITE = 'FFFFFF'


def set_cell_shading(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = tcPr.find(qn('w:shd'))
    if shd is None:
        shd = OxmlElement('w:shd')
        tcPr.append(shd)
    shd.set(qn('w:fill'), fill)


def set_cell_margins(cell, top=80, start=90, bottom=80, end=90):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcMar = tcPr.first_child_found_in('w:tcMar')
    if tcMar is None:
        tcMar = OxmlElement('w:tcMar')
        tcPr.append(tcMar)
    for m, v in [('top', top), ('start', start), ('bottom', bottom), ('end', end)]:
        node = tcMar.find(qn('w:' + m))
        if node is None:
            node = OxmlElement('w:' + m)
            tcMar.append(node)
        node.set(qn('w:w'), str(v))
        node.set(qn('w:type'), 'dxa')


def set_repeat_table_header(row):
    trPr = row._tr.get_or_add_trPr()
    tblHeader = OxmlElement('w:tblHeader')
    tblHeader.set(qn('w:val'), 'true')
    trPr.append(tblHeader)


def keep_with_next(paragraph):
    pPr = paragraph._p.get_or_add_pPr()
    el = OxmlElement('w:keepNext')
    pPr.append(el)


def set_paragraph_border(paragraph, color='D9E2F3', size='8', space='4', val='single'):
    p = paragraph._p
    pPr = p.get_or_add_pPr()
    pBdr = pPr.find(qn('w:pBdr'))
    if pBdr is None:
        pBdr = OxmlElement('w:pBdr')
        pPr.append(pBdr)
    bottom = pBdr.find(qn('w:bottom'))
    if bottom is None:
        bottom = OxmlElement('w:bottom')
        pBdr.append(bottom)
    bottom.set(qn('w:val'), val)
    bottom.set(qn('w:sz'), size)
    bottom.set(qn('w:space'), space)
    bottom.set(qn('w:color'), color)


def add_run_text(p, text, bold=False, italic=False, color=None, size=None, font=None):
    r = p.add_run(text)
    r.bold = bold
    r.italic = italic
    if color:
        r.font.color.rgb = RGBColor.from_string(color)
    if size:
        r.font.size = Pt(size)
    if font:
        r.font.name = font
        r._element.rPr.rFonts.set(qn('w:eastAsia'), font)
    return r


def add_citation_paragraph(doc, text, style=None):
    p = doc.add_paragraph(style=style)
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.line_spacing = 1.08
    # parse simple **bold** segments
    parts = re.split(r'(\*\*.*?\*\*)', text)
    for part in parts:
        if part.startswith('**') and part.endswith('**'):
            add_run_text(p, part[2:-2], bold=True)
        else:
            add_run_text(p, part)
    return p


def add_heading(doc, text, level=1, page_break=False):
    if page_break:
        doc.add_page_break()
    p = doc.add_paragraph(style=f'Heading {level}')
    add_run_text(p, text, bold=True)
    keep_with_next(p)
    return p


def add_caption(doc, text):
    p = doc.add_paragraph()
    p.style = doc.styles['Caption']
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_run_text(p, text, italic=True, color=GRAY, size=8.5)
    return p


def add_figure(doc, filename, caption, width_cm=16.0):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run()
    r.add_picture(str(FIG / filename), width=Cm(width_cm))
    add_caption(doc, caption)


def add_table(doc, headers, rows, widths=None, font_size=8.6, header_fill=BLUE):
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = 'Table Grid'
    table.autofit = False
    hdr = table.rows[0]
    set_repeat_table_header(hdr)
    for i, h in enumerate(headers):
        c = hdr.cells[i]
        set_cell_shading(c, header_fill)
        set_cell_margins(c)
        c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        add_run_text(p, h, bold=True, color=WHITE, size=font_size, font='Liberation Sans')
    for ridx, row in enumerate(rows):
        cells = table.add_row().cells
        if ridx % 2 == 1:
            for c in cells:
                set_cell_shading(c, 'F8FAFC')
        for i, val in enumerate(row):
            c = cells[i]
            set_cell_margins(c)
            c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP
            p = c.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            add_run_text(p, str(val), size=font_size)
    if widths:
        for row in table.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(1)
    return table


def add_callout(doc, title, text, fill=LIGHTBLUE, border=BLUE):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    tbl.columns[0].width = Cm(16.1)
    c = tbl.cell(0,0)
    set_cell_shading(c, fill)
    set_cell_margins(c, top=130, start=160, bottom=130, end=160)
    p = c.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    add_run_text(p, title + '\n', bold=True, color=border, size=10)
    add_run_text(p, text, size=9.2)
    doc.add_paragraph().paragraph_format.space_after = Pt(1)
    return tbl


def add_equation(doc, eq, label=None):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(3)
    add_run_text(p, eq, italic=True, size=10.5, font='Liberation Serif')
    if label:
        add_run_text(p, f'   ({label})', color=GRAY, size=9)
    return p


def add_bullet(doc, text, level=0):
    style = 'List Bullet' if level == 0 else 'List Bullet 2'
    p = doc.add_paragraph(style=style)
    p.paragraph_format.space_after = Pt(2)
    add_run_text(p, text)
    return p


def add_number(doc, text):
    p = doc.add_paragraph(style='List Number')
    p.paragraph_format.space_after = Pt(2)
    add_run_text(p, text)
    return p


def add_ref(doc, n, text):
    p = doc.add_paragraph(style='References')
    p.paragraph_format.left_indent = Cm(0.65)
    p.paragraph_format.first_line_indent = Cm(-0.65)
    p.paragraph_format.space_after = Pt(2.2)
    add_run_text(p, f'{n}. ', bold=True, size=8.4)
    add_run_text(p, text, size=8.4)
    return p


doc = Document()
sec = doc.sections[0]
sec.page_width = Cm(21.0)
sec.page_height = Cm(29.7)
sec.top_margin = Cm(2.0)
sec.bottom_margin = Cm(1.8)
sec.left_margin = Cm(2.1)
sec.right_margin = Cm(2.1)
sec.header_distance = Cm(0.8)
sec.footer_distance = Cm(0.8)

# Normal style
styles = doc.styles
normal = styles['Normal']
normal.font.name = 'Liberation Serif'
normal._element.rPr.rFonts.set(qn('w:eastAsia'), 'Liberation Serif')
normal.font.size = Pt(10)
normal.font.color.rgb = RGBColor.from_string(DARK)
normal.paragraph_format.line_spacing = 1.08
normal.paragraph_format.space_after = Pt(5)
normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

for lvl, size in [(1,16),(2,13),(3,11)]:
    st = styles[f'Heading {lvl}']
    st.font.name = 'Liberation Sans'
    st._element.rPr.rFonts.set(qn('w:eastAsia'), 'Liberation Sans')
    st.font.color.rgb = RGBColor.from_string(BLUE if lvl==1 else MIDBLUE)
    st.font.size = Pt(size)
    st.font.bold = True
    st.paragraph_format.space_before = Pt(10 if lvl==1 else 7)
    st.paragraph_format.space_after = Pt(5)

cap = styles['Caption']
cap.font.name = 'Liberation Sans'
cap._element.rPr.rFonts.set(qn('w:eastAsia'), 'Liberation Sans')
cap.font.size = Pt(8.5)
cap.font.italic = True
cap.font.color.rgb = RGBColor.from_string(GRAY)

# custom references style
if 'References' not in styles:
    st = styles.add_style('References', WD_STYLE_TYPE.PARAGRAPH)
else:
    st = styles['References']
st.font.name = 'Liberation Serif'
st._element.rPr.rFonts.set(qn('w:eastAsia'), 'Liberation Serif')
st.font.size = Pt(8.4)
st.paragraph_format.line_spacing = 1.0

# Header/footer
header = sec.header.paragraphs[0]
header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
add_run_text(header, 'FEM-PPIM multimodal study protocol | Anonymous draft v1.0', color=GRAY, size=8, font='Liberation Sans')
set_paragraph_border(header, color='D9E2F3', size='6', space='2')
footer = sec.footer.paragraphs[0]
footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
add_run_text(footer, 'Protocol paper - research draft - not a clinical diagnosis or medico-legal opinion  |  ', color=GRAY, size=7.5, font='Liberation Sans')
# page field
r = footer.add_run()
fldChar1 = OxmlElement('w:fldChar'); fldChar1.set(qn('w:fldCharType'), 'begin')
instrText = OxmlElement('w:instrText'); instrText.set(qn('xml:space'), 'preserve'); instrText.text = ' PAGE '
fldChar2 = OxmlElement('w:fldChar'); fldChar2.set(qn('w:fldCharType'), 'end')
r._r.append(fldChar1); r._r.append(instrText); r._r.append(fldChar2)

# Cover
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(55)
add_run_text(p, 'STUDY PROTOCOL / METHODS PAPER', bold=True, color=ORANGE, size=11, font='Liberation Sans')

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(22)
add_run_text(p, 'Dalla ricostruzione biomeccanica alla verifica neuroradiologica falsificabile', bold=True, color=BLUE, size=22, font='Liberation Sans')

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
add_run_text(p, 'Protocollo computazionale multimodale per lo studio di un impatto cranio-facciale a breve distanza con pallone', bold=True, color=DARK, size=15, font='Liberation Sans')

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(16)
add_run_text(p, 'From biomechanical reconstruction to falsifiable neuroradiological validation:\na multimodal computational protocol for a short-range craniofacial soccer-ball impact', italic=True, color=GRAY, size=12, font='Liberation Sans')

add_callout(doc, 'ANONYMOUS PROTOCOL DRAFT', 'Versione 1.0. Documento metodologico destinato allo sviluppo scientifico e alla successiva integrazione con dati FEM, RM/dMRI e neuropsicologici reali. Il presente manoscritto non contiene risultati FEM confermativi, non formula una diagnosi clinica e non attribuisce causalità medico-legale.', fill='F5F7FA', border=GRAY)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(30)
add_run_text(p, 'Parole chiave / Keywords', bold=True, size=9.5, color=BLUE, font='Liberation Sans')
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
add_run_text(p, 'traumatic brain injury; finite element analysis; soccer-ball impact; axonal strain; diffusion MRI; normative modelling; uncertainty quantification; tractometry; falsifiability; single-case longitudinal study', italic=True, color=GRAY, size=9)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(28)
add_run_text(p, 'Stato corrente della piattaforma software: v1.2 - 48/48 input validi, 34 test automatici superati; nessuna simulazione FEM reale ancora eseguita.', size=8.8, color=GRAY)

# Abstract IT
add_heading(doc, 'Abstract', 1, page_break=True)
abstract_it = (
    'Gli impatti cranio-facciali a breve distanza con pallone rappresentano un problema meccanicistico difficile da ricostruire retrospettivamente: la velocità reale del pallone, la geometria esatta del contatto, il grado di preparazione neuromuscolare del collo e la quota di energia trasferita al complesso testa-collo sono generalmente ignoti. Nello stesso tempo, la diagnostica clinica convenzionale può documentare conseguenze traumatiche, sintomi neurologici e reperti neuroradiologici senza poter ricostruire direttamente la distribuzione delle deformazioni intracraniche che li hanno preceduti. Questo protocollo propone una macchina computazionale falsificabile che separa rigorosamente dati documentati, intervalli derivati dalla letteratura e assunzioni di modello. Il workflow utilizza un disegno a 48 simulazioni agli elementi finiti (36 Core, 6 Anchor, 6 Validation sigillate), un modello surrogato POD/Gaussian Process, propagazione dell’incertezza mediante Monte Carlo e una Probabilistic Predicted Injury Map (PPIM) che rappresenta la ricorrenza di elevato strain tissutale/assonale nello spazio biomeccanicamente plausibile, non la probabilità clinica di lesione. La PPIM viene congelata prima dell’unblinding della futura diffusion MRI quantitativa. La verifica primaria è tract-wise e confronta il burden probabilistico di axonal strain previsto con deviazioni microstrutturali individuali ottenute mediante normative modelling. Un Clinical Holdout, costituito da reperti neuroradiologici già noti, viene aperto soltanto dopo l’analisi primaria; una baseline neuropsicologica pre-evento permette una successiva validazione struttura-funzione mediante reliable change. Il protocollo incorpora criteri di arresto, validazione del surrogate, quality control, sensitivity analysis e scenari espliciti di falsificazione. La sua finalità non è dimostrare retrospettivamente una causalità traumatica, ma produrre una previsione anatomica indipendente e verificare se la biologia osservata successivamente segue tale previsione. Il documento descrive razionale, vincoli empirici anonimizzati, architettura computazionale, protocollo RM/dMRI, piano statistico, punti di forza, limiti epistemici e stato attuale dell’implementazione software.'
)
add_citation_paragraph(doc, abstract_it)

add_heading(doc, 'Abstract (English)', 1)
abstract_en = (
    'Short-range craniofacial soccer-ball impacts are difficult to reconstruct retrospectively because the actual ball speed, exact contact geometry, neck pre-activation and fraction of momentum transferred to the head-neck system are usually unknown. Conventional clinical diagnostics can document traumatic consequences, neurological symptoms and imaging findings, but cannot directly reconstruct the intracranial deformation field that preceded them. This protocol describes a falsifiable computational framework that strictly separates documented case constraints, literature-derived parameter ranges and explicit modelling assumptions. The workflow combines a 48-run finite-element design (36 Core, 6 Anchor and 6 sealed Validation runs), POD/Gaussian-process surrogate modelling, Monte Carlo uncertainty propagation and a Probabilistic Predicted Injury Map (PPIM). The PPIM quantifies the recurrence of high tissue/axonal deformation within the biomechanically plausible parameter space; it is not a clinical probability of injury. The confirmatory PPIM is frozen before future quantitative diffusion MRI is unblinded. The primary tract-wise test compares predicted probabilistic axonal-strain burden with individualized microstructural deviation scores derived from normative modelling. Previously known MRI findings are held out and revealed only after the primary analysis, while a pre-injury neuropsychological baseline enables subsequent structure-function validation using reliable change. The protocol includes stop gates, surrogate validation, quality control, sensitivity analyses and explicit falsification scenarios. Its purpose is not to retrospectively prove traumatic causation, but to generate an independent anatomical prediction and test whether subsequent biological observations follow that prediction.'
)
add_citation_paragraph(doc, abstract_en)

# Contents
add_heading(doc, 'Indice del manoscritto', 1, page_break=True)
contents = [
'1. Introduzione e problema scientifico',
'2. Origine del quesito: vincoli empirici de-identificati',
'3. Perché la diagnostica ordinaria non risolve il meccanismo',
'4. Domanda scientifica, ipotesi e principio di falsificabilità',
'5. Tassonomia dell’evidenza: D / L / M',
'6. Sviluppo biomeccanico preliminare e dominio dei parametri',
'7. Architettura della macchina FEM-PPIM',
'8. Disegno computazionale a 48 simulazioni',
'9. Endpoint biomeccanici e intracranici',
'10. Surrogate modelling, validazione sigillata e Monte Carlo',
'11. Definizione della Probabilistic Predicted Injury Map',
'12. Protocollo RM 3T e diffusion MRI quantitativa',
'13. Normative modelling e deviazione individuale',
'14. Network Prediction Matrix e baseline neuropsicologica',
'15. Statistical Analysis Plan',
'16. Anti-circularità, blinding e Clinical Holdout',
'17. Che cosa la macchina può e non può stabilire',
'18. Punti di forza, limiti, vantaggi e svantaggi',
'19. Scenari interpretativi e criteri di falsificazione',
'20. Implementazione software e riproducibilità',
'21. Aspetti etici, anonimizzazione e pubblicabilità',
'22. Discussione',
'23. Conclusioni',
'Bibliografia',
'Appendici metodologiche'
]
for item in contents:
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(2)
    add_run_text(p, item, size=9.2, color=DARK)

# 1
add_heading(doc, '1. Introduzione e problema scientifico', 1, page_break=True)
add_citation_paragraph(doc, 'Il trauma cranio-encefalico è un fenomeno eterogeneo nel quale l’intensità clinica, la presenza o assenza di lesioni macroscopiche e il successivo profilo cognitivo non sono necessariamente spiegati da una singola variabile biomeccanica o da una singola metodica diagnostica. Le forze inerziali lineari e soprattutto rotazionali possono produrre deformazioni distribuite del parenchima e della sostanza bianca, mentre la loro espressione neuroradiologica dipende dalla sede, dalla severità, dalla fase temporale e dalla sensibilità della tecnica utilizzata [13-17,20-22].')
add_citation_paragraph(doc, 'Gli impatti con pallone da calcio costituiscono un modello particolarmente interessante perché il proiettile è deformabile, il tempo di contatto è breve, il trasferimento di quantità di moto è fortemente dipendente dalla geometria dell’urto e la risposta del capo varia con massa effettiva testa-collo, anticipazione del contatto e attivazione cervicale [2-10]. Le velocità massime dell’instep kick riportate in letteratura ricadono indicativamente nell’intervallo 18-35 m/s, con variazioni dovute a età, abilità, angolo di rincorsa e dominanza dell’arto [3,4].')
add_citation_paragraph(doc, 'Il problema affrontato in questo progetto non è però stabilire a posteriori «quanto forte» fosse un singolo colpo. Una misura diretta della velocità, dell’impulso o del moto del capo non è disponibile. La domanda diventa quindi un **inverse problem**: quali combinazioni di parametri fisicamente plausibili sono compatibili con i vincoli traumatici documentati, quali pattern di deformazione intracranica predicono e se tali pattern trovano successivamente un corrispettivo biologico misurabile con imaging quantitativo?')
add_callout(doc, 'Tesi metodologica centrale', 'La forza scientifica del progetto non deriva dalla capacità di spiegare retrospettivamente reperti già noti, ma dalla capacità di congelare una previsione biomeccanica prima dell’osservazione neuroradiologica futura e accettare come risultato legittimo anche la mancata concordanza.', fill=LIGHTGREEN, border=GREEN)

# 2
add_heading(doc, '2. Origine del quesito: vincoli empirici de-identificati', 1)
add_citation_paragraph(doc, 'Il protocollo nasce dall’analisi di un insieme di documenti clinici de-identificati relativi a un soggetto adulto con evento indice costituito da impatto cranio-facciale diretto con pallone. I documenti originali non sono inclusi nel pacchetto destinato allo sviluppo software e non sono destinati alla diffusione pubblica. Nel manoscritto vengono riportati esclusivamente i vincoli necessari alla formulazione scientifica, senza identificatori personali, strutture sanitarie, numeri di pratica o date calendariali.')
clinical_rows = [
('Evento indice', 'Impatto cranio-facciale diretto con pallone; successiva perdita di coscienza/compromissione della vigilanza e necessità di assistenza intensiva.', 'D'),
('Decorso neurologico', 'Rallentamento ideomotorio, lacune mnesiche, astenia, sonnolenza e aumento della latenza di risposta; successivo secondo episodio critico con alterazione prolungata della coscienza.', 'D'),
('Danno extracranico', 'Formazione frontale sottogaleale/subperiostea di circa 30 x 20 x 13 mm, fenomeni reattivi e fistola artero-venosa post-traumatica a basso flusso; deformità post-traumatica osteocartilaginea nasale e dislocazione settale.', 'D'),
('Risposta cervicale', 'Rettilineizzazione della lordosi per severa contrattura antalgica; nessuna frattura cervicale acuta documentata.', 'D'),
('RM encefalo', 'Due focalità aspecifiche della sostanza bianca profonda del centro semiovale sinistro; nel controllo successivo possibile micro-danno assonale focale/shear injury posto nel differenziale; micro-focolaio cortico-sottocorticale frontale destro ~1,3 mm.', 'D'),
('EEG standard', 'Registrazioni acute senza rallentamenti focali o grafoelementi epilettiformi evidenti.', 'D'),
('Baseline pre-evento', 'Valutazione neuropsicologica circa sei settimane prima: QIT 116, IAG 118, WMI 110, PSI 110; memoria, attenzione ed esecutivo conservati; fatigue e sonnolenza non patologiche.', 'D')
]
add_table(doc, ['Vincolo', 'Sintesi de-identificata', 'Classe'], clinical_rows, widths=[3.1,11.8,1.2], font_size=8.2)
add_caption(doc, 'Tabella 1. Vincoli empirici de-identificati usati per formulare il problema scientifico. D = documentato nelle fonti cliniche private.')
add_callout(doc, 'Nota di integrità documentale', 'Nei documenti clinici finora verificati non compare un’affermazione radiologica esplicita di “frattura delle ossa nasali” relativa all’evento indice. Il fatto documentato è una deformità post-traumatica osteocartilaginea del dorso nasale con dislocazione settale. I dati sperimentali sulla tolleranza/frattura nasale vengono quindi utilizzati esclusivamente come benchmark esterno di ordine di grandezza e non come vincolo duro del caso.', fill=LIGHTORANGE, border=ORANGE)

# 3
add_heading(doc, '3. Perché la diagnostica ordinaria non risolve il meccanismo', 1)
add_heading(doc, '3.1 RM convenzionale e microstruttura', 2)
add_citation_paragraph(doc, 'La RM convenzionale è fondamentale nella caratterizzazione anatomica del trauma, ma un esame negativo per emorragia macroscopica o restrizione diffusiva non equivale alla dimostrazione di assenza di perturbazione microstrutturale. La letteratura sulla diffusion MRI nel TBI descrive alterazioni di FA e MD in diversi fasci, con effetti aggregati particolarmente consistenti nel corpo calloso; allo stesso tempo, i risultati individuali sono eterogenei e sensibili a età, sesso, campo magnetico, preprocessing e strategia analitica [20-22].')
add_citation_paragraph(doc, 'Per questa ragione la dMRI non viene impiegata nel protocollo come un test binario “positivo/negativo”. L’obiettivo è produrre una **mappa individuale di deviazione microstrutturale** rispetto a un riferimento normativo appropriato e confrontarla con una previsione biomeccanica indipendente [23,24].')
add_heading(doc, '3.2 EEG ed episodi critici', 2)
add_citation_paragraph(doc, 'EEG routinari senza grafoelementi epilettiformi riducono il supporto elettrofisiologico a una spiegazione epilettica unitaria ma non escludono l’epilessia. La sensibilità dell’EEG intercritico è limitata e la valutazione di eventi parossistici può richiedere registrazioni prolungate video-EEG [35-37]. Nel presente protocollo l’asse epilettologico resta quindi distinto dalla domanda microstrutturale: un EEG negativo non prova un danno assonale, così come una PPIM positiva non esclude un meccanismo epilettico.')
add_heading(doc, '3.3 Perché serve un approccio di ricerca traslazionale', 2)
add_citation_paragraph(doc, 'La diagnostica clinica risponde tipicamente alla domanda “quale anomalia è visibile?”. Il progetto qui descritto formula una domanda diversa: “quale distribuzione di carico dovrebbe essere attesa, date le condizioni biomeccaniche plausibili, e il pattern biologico osservato successivamente è coerente con tale previsione?”. Questo spostamento dal reperto alla predizione richiede l’integrazione di biomeccanica computazionale, incertezza, neuroimaging quantitativo e valutazione longitudinale della funzione.')

# 4
add_heading(doc, '4. Domanda scientifica, ipotesi e principio di falsificabilità', 1, page_break=True)
add_citation_paragraph(doc, 'La domanda primaria è: **la distribuzione probabilistica della deformazione assonale prevista indipendentemente mediante ricostruzione biomeccanica presenta una concordanza spaziale e tract-wise superiore a quella attesa per caso con le deviazioni microstrutturali individuali rilevate mediante diffusion MRI quantitativa?**')
add_equation(doc, 'H1: B_AFS(t) ↑  ⇒  D_dMRI(t) ↑', '1')
add_equation(doc, 'H0: B_AFS(t) non è sistematicamente associato a D_dMRI(t)', '2')
add_citation_paragraph(doc, 'Dove B_AFS(t) rappresenta il burden probabilistico di axonal/fibre strain previsto per il fascio t e D_dMRI(t) la deviazione microstrutturale dello stesso fascio rispetto al riferimento normativo. L’ipotesi non richiede che ogni reperto già noto sia predetto, né che ogni regione predetta sia anomala alla RM. Richiede invece una relazione sistematica predefinita tra ranghi di burden e ranghi di deviazione.')
add_figure(doc, 'figure1_scientific_architecture.png', 'Figura 1. Architettura scientifica: la previsione biomeccanica viene costruita e congelata prima dell’unblinding dell’imaging quantitativo futuro. D = documentato; L = letteratura; M = assunzione di modello.', width_cm=16.2)

# 5
add_heading(doc, '5. Tassonomia dell’evidenza: D / L / M', 1)
rows = [
('D - Documented', 'Fatto presente nelle fonti cliniche private.', 'Vincolo del caso; non viene modificato per migliorare il fit.'),
('L - Literature-derived', 'Intervallo, relazione o metodo derivato dalla letteratura scientifica/standard tecnici.', 'Definisce priors, benchmark e procedure; non è una misura individuale.'),
('M - Model assumption', 'Scelta necessaria alla simulazione ma non direttamente osservata.', 'Viene esplicitata, fatta variare e sottoposta a sensitivity analysis.')
]
add_table(doc, ['Classe', 'Definizione', 'Regola d’uso'], rows, widths=[3.0,5.6,7.5], font_size=8.5)
add_citation_paragraph(doc, 'Questa tassonomia impedisce uno degli errori più pericolosi nelle ricostruzioni retrospettive: trasformare un parametro plausibile in un fatto dell’evento. Nel progetto, velocità reale del pallone, pressione, punto millimetrico di contatto, coefficiente di restituzione, attivazione cervicale e accelerazione reale del capo non sono considerati noti.')

# 6
add_heading(doc, '6. Sviluppo biomeccanico preliminare e dominio dei parametri', 1)
add_heading(doc, '6.1 Relazioni fisiche di primo ordine', 2)
add_equation(doc, 'p = m v', '3')
add_equation(doc, 'E_k = 1/2 m v²', '4')
add_equation(doc, 'J = ∫F dt = Δp', '5')
add_equation(doc, 'τ = r × F ;    α ≈ τ / I', '6')
add_citation_paragraph(doc, 'Queste relazioni non sostituiscono il modello agli elementi finiti: servono a controllare l’ordine di grandezza, a definire il dominio plausibile e a verificare che gli scenari simulati non richiedano parametri fisicamente assurdi. Per un pallone di massa centrale 0,43 kg, il raddoppio della velocità quadruplica l’energia cinetica.')
physics_rows = [
('15', '48,4', '6,45', '133'),
('18,5', '73,6', '7,96', '108'),
('20', '86,0', '8,60', '100'),
('25', '134,4', '10,75', '80'),
('30', '193,5', '12,90', '66,7')
]
add_table(doc, ['Velocità (m/s)', 'Energia (J)', 'Quantità di moto (kg·m/s)', 'Tempo su 2 m (ms)'], physics_rows, widths=[3.4,3.3,5.3,4.1], font_size=8.5)
add_caption(doc, 'Tabella 2. Calcoli esplorativi di primo ordine per massa 0,43 kg. Non rappresentano misure dell’evento reale.')
add_citation_paragraph(doc, 'La letteratura sull’instep kick riporta velocità massime di circa 18-35 m/s in funzione di età, abilità e tecnica [3,4]. In adolescenti, velocità della palla e parametri neuromuscolari aumentano con maturazione e sviluppo [6]. Il contatto piede-pallone nei calci massimali dura circa 9 ms e può generare forze di reazione sul piede nell’ordine dei kN [5]; tali valori **non** corrispondono alla forza ricevuta dal volto e vengono usati esclusivamente per descrivere la dinamica dell’accelerazione del pallone.')
add_heading(doc, '6.2 Benchmark facciale e risposta testa-collo', 2)
add_citation_paragraph(doc, 'Esperimenti cadaverici sulla tolleranza dell’osso nasale riportano un intervallo approssimativo di 450-850 N associato al 50% di rischio di frattura in condizioni sperimentali specifiche [12]. Questo benchmark non viene trasferito direttamente al caso, perché cambiano geometria, superficie di contatto, compliance del pallone e anatomia individuale; soprattutto, nei documenti sorgente non è stata verificata una formulazione esplicita di frattura nasale. Il suo ruolo è soltanto mostrare l’ordine di grandezza dei carichi nel distretto.')
add_citation_paragraph(doc, 'Studi controllati di heading hanno misurato accelerazioni lineari e angolari significative anche a velocità inferiori rispetto al dominio massimo dell’instep kick [7]. La massa testa-collo, la stiffness cervicale e l’anticipazione del contatto modificano la risposta cinematica [8-11]. La breve distanza di volo ipotizzata per l’evento impone pertanto di modellare scenari di preparazione cervicale differente anziché assumere un heading volontario perfettamente preparato.')

# 7
add_heading(doc, '7. Architettura della macchina FEM-PPIM', 1, page_break=True)
add_citation_paragraph(doc, 'L’architettura computazionale è deliberatamente a due stadi. **Stage A** risolve il problema di contatto ad alta dinamica pallone-volto-testa-collo e produce la cinematica 6-DOF del cranio. **Stage B** applica tali cinematiche a un modello intracranico ad alta fedeltà per stimare strain, strain-rate, pressione e deformazione orientata alle fibre. Questa separazione riduce la complessità di ciascun solver e consente di utilizzare modelli specializzati.')
add_citation_paragraph(doc, 'La piattaforma primaria prevista usa VIVA+ 50M-standing con LS-DYNA explicit per Stage A e FEBio per Stage B. VIVA+ è una famiglia open di human body models sviluppata per crash biomechanics [18]; FEBio è un framework open-source per finite element biomechanics con materiali iperelastici, viscoelastici e fiber-reinforced [19]. L’uso di un modello soggetto-specifico o morfologicamente adattato è rilevante perché la morfologia individuale può modificare in misura non trascurabile MPS95 e MPSR95 [16,17].')
add_figure(doc, 'figure3_anticircularity.png', 'Figura 2. Separazione operativa tra braccio predittivo e braccio osservazionale. La futura dMRI non entra nella costruzione della PPIM confermativa.', width_cm=16.0)

# 8
add_heading(doc, '8. Disegno computazionale a 48 simulazioni', 1)
add_citation_paragraph(doc, 'Il disegno iniziale comprende 48 FEM: 36 Core per coprire in modo space-filling il dominio plausibile, 6 Anchor per isolare effetti interpretabili e 6 Validation sigillate. Le 48 condizioni non sono considerate equiprobabili: servono a imparare la funzione di risposta del modello. La distribuzione probabilistica dell’evento viene introdotta successivamente nel Monte Carlo.')
run_rows = [
('Core', '36', 'Copertura space-filling del dominio di velocità, traiettoria, punto di contatto, pressione e stato cervicale.', 'Training surrogate'),
('Anchor', '6', 'Effetti principali interpretabili, soprattutto velocità e neck state.', 'Training + interpretabilità'),
('Validation', '6', 'Casi sigillati non utilizzabili nel fitting.', 'Test indipendente del surrogate')
]
add_table(doc, ['Classe', 'N', 'Scopo', 'Uso'], run_rows, widths=[2.5,1.3,8.2,4.8], font_size=8.5)
add_figure(doc, 'figure2_48run_gates.png', 'Figura 3. Disegno a 48 run e gate G0-G8. Un gate fallito blocca l’analisi confermativa a valle; nessuna PPIM reale può essere generata da campi FEM sintetici o da validazione fallita.', width_cm=16.1)
add_citation_paragraph(doc, 'Il Protocol Lock vieta di modificare le sei Validation dopo averne osservato il risultato. Se il surrogate fallisce, vengono aggiunte nuove simulazioni di training e viene emessa una nuova versione del protocollo computazionale; i casi Validation originali restano immutati.')

# 9
add_heading(doc, '9. Endpoint biomeccanici e intracranici', 1)
endpoint_rows = [
('Cinematica', 'PLA, PRA, PRV, Δv, Δω', 'Carico globale del cranio; non identifica da solo la distribuzione cerebrale.'),
('Tessuto', 'MPS95, MPSR95', 'Deformazione e strain-rate robusti rispetto al singolo picco estremo.'),
('Volume deformato', 'CSDM10/15/20/25', 'Percentuale/volume sopra più soglie; evita una soglia “magica”.'),
('Fibre', 'AFS95, AFSR95', 'Deformazione orientata lungo le fibre; endpoint primario di ponte verso dMRI.'),
('Pressione/stress', 'Pmax, Pmin, VMS95', 'Meccanismi pressori/contusivi complementari.'),
('Spaziale', 'hotspot top 1/5/10/20%, centroidi', 'Confronto anatomico e stabilità degli hotspot.')
]
add_table(doc, ['Dominio', 'Endpoint', 'Ruolo'], endpoint_rows, widths=[3.0,4.8,8.8], font_size=8.3)
add_citation_paragraph(doc, 'MPS e strain-rate sono metriche ampiamente utilizzate nei finite element head models; per la sostanza bianca, la deformazione orientata rispetto alle fibre è più direttamente pertinente al traumatic axonal injury rispetto a uno strain isotropo non orientato [13,14]. Non esiste tuttavia una soglia universale trasferibile tra modelli, mesh e proprietà costitutive: per questo il protocollo utilizza più soglie e verifica la stabilità della distribuzione spaziale invece di definire “lesione” da un singolo valore [13,15-17].')

# 10
add_heading(doc, '10. Surrogate modelling, validazione sigillata e Monte Carlo', 1)
add_citation_paragraph(doc, 'I campi tridimensionali ottenuti dai 42 run di training vengono compressi mediante PCA/Proper Orthogonal Decomposition. Le componenti che spiegano almeno il 95% della varianza spaziale costituiscono la base del surrogate. Un Gaussian Process Regression, selezionato all’interno del training set, impara la relazione tra parametri di ingresso e coefficienti della base. Metodi surrogate + Gaussian Process + Monte Carlo sono già stati utilizzati per propagare l’incertezza nei computational head models [15].')
add_equation(doc, 'Y_s(x) ≈ Ȳ(x) + Σ(k=1…K) a_s,k Φ_k(x)', '7')
add_citation_paragraph(doc, 'Prima dell’apertura dei sei FEM Validation, il surrogate deve congelarne le predizioni. La validazione valuta errore su endpoint scalari, correlazione spaziale, distanza tra centroidi e overlap degli hotspot. Una validazione non soddisfacente blocca la PPIM: il protocollo è progettato per impedire che il modello produca comunque una “mappa interessante”.')
add_citation_paragraph(doc, 'Dopo il gate di validazione, almeno 500.000 estrazioni Monte Carlo propagano i priors dei parametri attraverso il surrogate. Il calcolo viene eseguito in streaming per evitare la necessità di mantenere in memoria centinaia di migliaia di campi cerebrali completi.')

# 11
add_heading(doc, '11. Definizione della Probabilistic Predicted Injury Map', 1, page_break=True)
add_equation(doc, 'PPIM_F,T(x) = P[F(x) > T]', '8')
add_citation_paragraph(doc, 'Per ciascuna famiglia F (MPS, MPSR, AFS) e soglia T, la PPIM rappresenta la frazione di scenari plausibili nei quali il voxel/elemento x supera la soglia. **Non è una probabilità clinica di lesione.** È una misura della ricorrenza di carico elevato nello spazio parametrico definito dal protocollo.')
add_citation_paragraph(doc, 'Una Consensus PPIM viene costruita tramite ranking percentili e mediana dei ranghi tra famiglie preregistrate, evitando pesi arbitrari scelti dopo i risultati. Una Uncertainty Map separata quantifica la dipendenza della previsione da input e surrogate. Una regione con PPIM elevata ma incertezza elevata non viene trattata come equivalente a una regione con PPIM elevata e incertezza bassa.')
add_figure(doc, 'figure4_epistemic_boundary.png', 'Figura 4. Confine epistemico della macchina FEM-PPIM: ciò che può quantificare/testare e ciò che non può stabilire da sola.', width_cm=16.0)

# 12
add_heading(doc, '12. Protocollo RM 3T e diffusion MRI quantitativa', 1)
add_citation_paragraph(doc, 'L’imaging futuro deve essere progettato per testare la predizione, non per “cercare qualcosa”. Il Core protocol previsto comprende T1 3D, T2 3D, 3D-FLAIR, SWI/multi-echo GRE e diffusion MRI multi-shell. L’ACR considera la RM convenzionale appropriata nel trauma subacuto/cronico con deficit neurologici/cognitivi non spiegati, mentre la DTI non è un test clinico autonomo standard per attribuire causalità individuale; nel presente studio la dMRI è quindi una misura quantitativa di ricerca integrata in un framework preregistrato [22,39].')
mr_rows = [
('T1 3D', '0,8-1,0 mm isotropica', 'Anatomia, segmentazione, registrazione, morfometria'),
('T2 3D', '0,8-1,0 mm', 'Anatomia profonda/brainstem'),
('3D-FLAIR', '~1,0 mm', 'Follow-up lesioni WM e segmentazione'),
('SWI / multi-echo GRE', 'alta risoluzione', 'Microbleeds/emosiderina; QSM opzionale'),
('dMRI multi-shell', '1,5-1,8 mm', 'DTI, NODDI, MSMT-CSD/fixel, tractography'),
('Reverse-PE b0', 'geometria identica', 'Correzione susceptibility con topup')
]
add_table(doc, ['Modulo', 'Target', 'Funzione'], mr_rows, widths=[3.7,4.0,8.8], font_size=8.3)
add_citation_paragraph(doc, 'Lo schema dMRI preregistrato prevede b = 0/1000/2000/3000 s/mm² con target 30/60/60 direzioni non-zero, più b0 intercalati e reverse phase encoding. La combinazione consente DTI tradizionale, NODDI e multi-shell multi-tissue constrained spherical deconvolution (MSMT-CSD), particolarmente utile nelle regioni con crossing fibres [29,30]. Le distorsioni da suscettibilità e movimento vengono trattate con una pipeline che include topup/eddy e outlier replacement [31,32].')
add_citation_paragraph(doc, 'SWI e QSM vengono mantenute come modalità complementari: microbleeds e suscettibilità possono essere marker contestuali del trauma assonale, ma la loro assenza non esclude un microdanno non emorragico e la loro presenza non dimostra da sola il nesso causale [38].')

# 13
add_heading(doc, '13. Normative modelling e deviazione individuale', 1)
add_citation_paragraph(doc, 'Il confronto del singolo soggetto con valori medi estratti da articoli eterogenei è insufficiente. Il normative modelling fornisce invece deviazioni individuali rispetto alla distribuzione attesa, potenzialmente condizionata per età, sesso, sito e scanner [23]. Questa impostazione è particolarmente appropriata nel TBI, dove l’eterogeneità interindividuale è elevata e le medie di gruppo possono mascherare pattern personali.')
add_equation(doc, 'Z(x) = [X_subject(x) - μ_norm(x)] / σ_norm(x)', '9')
add_citation_paragraph(doc, 'Per la sostanza bianca il protocollo prevede anche una misura multivariata, ad esempio distanza di Mahalanobis lungo i tratti, coerente con il framework MaD-Tract sviluppato per la rilevazione personalizzata di anomalie nel TBI [24]. La priorità normativa è: stesso scanner/protocollo (Norm-A), protocollo altamente armonizzato (Norm-B), dataset esterno armonizzato (Norm-C).')

# 14
add_heading(doc, '14. Network Prediction Matrix e baseline neuropsicologica', 1)
add_citation_paragraph(doc, 'La disponibilità di una baseline pre-evento quantitativa è un elemento metodologico raro. Il protocollo non considera “normale” un follow-up soltanto perché rientra nei cut-off di popolazione: un soggetto con riserva cognitiva medio-alta può mostrare un cambiamento affidabile pur rimanendo nel range normativo. Il follow-up viene quindi interpretato con Reliable Change Index o regression-based change, tenendo conto di affidabilità test-retest ed effetto pratica [28].')
network_rows = [
('Corpo calloso', 'Processing speed, attenzione, integrazione interemisferica', 'PSI, TMT-A/B, d2-R'),
('SLF / fronto-parietale', 'Working memory, attenzione, shifting', 'WMI, TMT-B, WCST/Stroop'),
('Cingulum / fornix', 'Memoria episodica e consolidamento', 'RAVLT, Figura di Rey'),
('Radiazioni talamiche', 'Vigilanza, latenza di risposta, processing', 'ESS, prove di vigilanza, processing speed'),
('Fronto-sottocorticale', 'Esecutivo e rapidità', 'PSI, TMT, d2-R'),
('Uncinate', 'Memoria/fronto-temporale, regolazione emotiva', 'RAVLT, fluenze, profilo emotivo'),
('Brainstem-dAAN', 'Arousal / wakefulness', 'Misure di vigilanza; imaging/connectivity esplorativa')
]
add_table(doc, ['Rete/fascio', 'Dominio preregistrato', 'Misure principali'], network_rows, widths=[4.0,7.3,5.2], font_size=8.2)
add_citation_paragraph(doc, 'Le associazioni rete-funzione sono preregistrate sulla base della letteratura che collega corpo calloso a velocità/attenzione, SLF a funzioni esecutive, cingulum/fornix a memoria e sistemi talamo-brainstem alla regolazione dell’arousal [26-28]. La matrice serve soprattutto a impedire associazioni post-hoc indiscriminate.')

# 15
add_heading(doc, '15. Statistical Analysis Plan', 1, page_break=True)
add_citation_paragraph(doc, 'L’endpoint confermativo primario è tract-wise: viene confrontato il ranking del burden biomeccanico AFS con il ranking delle deviazioni dMRI individuali per gli stessi fasci. È prevista correlazione di Spearman accompagnata da permutation test preregistrato, preferibilmente con restrizioni anatomiche appropriate. Il p-value non viene interpretato isolatamente: vengono riportati effect size, stabilità alle sensitivity analyses e concordanza spaziale.')
add_equation(doc, 'ρ_primary = Spearman[B_AFS(t), D_dMRI(t)]', '10')
add_citation_paragraph(doc, 'Gli endpoint secondari includono PPIM-MPS↔dMRI, PPIM-MPSR↔dMRI, overlap top-10%, dose-response per decili PPIM e associazione con reliable cognitive change. La famiglia secondaria confirmatory viene corretta con Holm; analisi ad alta dimensionalità e nodali utilizzano FDR. L’analisi voxelwise deve usare null models che rispettino l’autocorrelazione spaziale, evitando di trattare migliaia di voxel adiacenti come osservazioni indipendenti.')
analysis_rows = [
('Primario', 'AFS burden tract-wise ↔ dMRI deviation tract-wise', 'Spearman + permutation test'),
('Secondario 1', 'PPIM-MPS ↔ dMRI', 'Holm-corrected'),
('Secondario 2', 'PPIM-MPSR ↔ dMRI', 'Holm-corrected'),
('Secondario 3', 'Hotspot overlap / dose-response', 'Dice/Jaccard + spatial nulls'),
('Funzionale', 'Burden concordante ↔ reliable change', 'RCI / regression-based change'),
('Esplorativo', 'Nodo-tract, NODDI, rs-fMRI, ASL', 'FDR / hypothesis-generating')
]
add_table(doc, ['Livello', 'Endpoint', 'Regola'], analysis_rows, widths=[3.0,8.5,5.0], font_size=8.3)

# 16
add_heading(doc, '16. Anti-circularità, blinding e Clinical Holdout', 1)
add_citation_paragraph(doc, 'La principale minaccia alla validità è la circolarità: modificare retrospettivamente velocità, punto di contatto, ROI o soglia finché la PPIM coincide con una lesione già osservata. Il Protocol Lock vieta tale comportamento. Il braccio biomeccanico produce e congela PPIM e uncertainty map; il braccio imaging produce indipendentemente la Microstructural Deviation Map; soltanto dopo il freeze delle due analisi si esegue il confronto.')
add_citation_paragraph(doc, 'I reperti RM già conosciuti costituiscono un **Clinical Holdout**: non devono guidare il fitting. Dopo l’endpoint primario, il holdout viene aperto e si misura il percentile PPIM delle regioni precedentemente note. Una concordanza spontanea acquista valore perché non è stata imposta al modello; una mancata concordanza costituisce informazione contraria alla teoria e non deve innescare tuning retrospettivo.')
add_figure(doc, 'figure3_anticircularity.png', 'Figura 5. Principio anti-circularity e sequenza di unblinding. La stessa architettura viene implementata anche nella state machine software P→D→C→H→F.', width_cm=15.8)

# 17
add_heading(doc, '17. Che cosa la macchina può e non può stabilire', 1)
can_rows = [
('Può testare / quantificare', 'Compatibilità biomeccanica di scenari; distribuzione spaziale di strain/AFS; sensibilità agli input; robustezza degli hotspot; concordanza blinded con dMRI; relazione tract-wise; posizione del Clinical Holdout rispetto alla previsione; convergenza struttura-funzione.'),
('Non può stabilire da sola', 'Velocità/forza realmente avvenuta; lesione assonale istologica; diagnosi clinica da PPIM; esclusione dell’epilessia; unicità dell’eziologia traumatica; causalità medico-legale; assenza di lesione da dMRI negativa.')
]
add_table(doc, ['Dominio epistemico', 'Contenuto'], can_rows, widths=[5.0,11.6], font_size=8.7, header_fill=GRAY)
add_citation_paragraph(doc, 'Una PPIM elevata significa che una regione entra frequentemente in un dominio di carico elevato nelle combinazioni plausibili definite dal protocollo. Una deviazione dMRI elevata significa che la microstruttura misurata differisce dal riferimento normativo. La loro concordanza rafforza una **ipotesi meccanicistica**, ma non costituisce automaticamente prova di causalità individuale. Questa distinzione è particolarmente importante perché DTI e tecniche avanzate presentano limiti di specificità e standardizzazione nel singolo paziente [20-24].')

# 18
add_heading(doc, '18. Punti di forza, limiti, vantaggi e svantaggi', 1, page_break=True)
strength_rows = [
('Predizione prima dell’osservazione', 'Riduce il rischio di adattare la teoria al risultato.', 'Richiede disciplina di freeze e gestione versioni.'),
('Propagazione dell’incertezza', 'Non sostituisce parametri ignoti con valori “comodi”.', 'La conclusione dipende comunque dalla qualità dei priors.'),
('Validation set sigillato', 'Testa realmente il surrogate fuori dal fitting.', 'Se fallisce, aumenta il costo computazionale.'),
('dMRI individualizzata', 'Supera il semplice confronto con medie di gruppo.', 'Richiede normative data adeguati e armonizzazione.'),
('Baseline neuropsicologica pre-evento', 'Consente confronto intraindividuale e reliable change.', 'Practice effects e disponibilità di norme test-retest restano rilevanti.'),
('Clinical Holdout', 'Fornisce validazione interna non usata nel fit.', 'Il numero di reperti holdout è piccolo e non indipendente dal caso.'),
('Pipeline riproducibile', 'BIDS, hash, gates, test automatici, provenance.', 'Dipende da asset/licenze esterne LS-DYNA/VIVA+/FEBio e qualità dell’implementazione.'),
('Falsificabilità esplicita', 'Un risultato negativo è interpretabile e valido.', 'Non falsifica ogni possibile conseguenza cerebrale, solo l’ipotesi specifica testata.')
]
add_table(doc, ['Elemento', 'Vantaggio', 'Limite/costo'], strength_rows, widths=[4.0,6.0,6.6], font_size=8.0)
add_heading(doc, '18.1 Limiti specifici della ricostruzione biomeccanica', 2)
add_citation_paragraph(doc, 'La dinamica reale non è stata video-registrata; la velocità, l’angolo, la pressione del pallone, il punto di contatto e la preparazione cervicale sono incerti. Il modello non può “recuperare” un singolo valore vero da questi dati. Può però stimare quali conclusioni restano stabili attraverso un dominio plausibile. Il problema è inoltre sensibile alla morfologia individuale del cranio/encefalo [16,17].')
add_heading(doc, '18.2 Limiti dell’imaging', 2)
add_citation_paragraph(doc, 'La dMRI è sensibile ma non specifica: crossing fibres, movimento, scanner, preprocessing e differenze normative possono modificare FA/MD e metriche avanzate [20-24,29-32]. Una dMRI negativa non prova l’assenza di un precedente disturbo funzionale o microstrutturale al di sotto della sensibilità della metodica. SWI/QSM identificano soprattutto componenti emorragiche o suscettibilità e non sono equivalenti a una misura diretta di integrità assonale [38].')
add_heading(doc, '18.3 Limiti del disegno single-case', 2)
add_citation_paragraph(doc, 'Il protocollo produce inferenza meccanicistica individuale, non una stima epidemiologica generalizzabile. La forza deriva dalla convergenza multimodale e dal confronto intraindividuale, non dalla numerosità campionaria. Qualunque successiva generalizzazione richiederà replica in altri casi e, idealmente, studi di coorte.')

# 19
add_heading(doc, '19. Scenari interpretativi e criteri di falsificazione', 1)
interpret_rows = [
('PPIM alta; dMRI anomala; reliable change coerente', 'Forte convergenza biomeccanico-strutturale-funzionale; non equivalenza automatica a causalità.'),
('PPIM alta; dMRI anomala; funzione invariata', 'Possibile alterazione strutturale senza dimostrata conseguenza funzionale.'),
('PPIM alta; dMRI normale; funzione alterata', 'Ipotesi microstrutturale persistente indebolita; considerare meccanismi non misurati/funzionali.'),
('PPIM alta; dMRI normale; funzione normale', 'Forte indebolimento dell’ipotesi di danno microstrutturale persistente.'),
('PPIM bassa; dMRI anomala', 'Pattern non spiegato dal meccanismo modellato o possibile reperto di altra origine.'),
('PPIM bassa; dMRI normale; funzione normale', 'Ipotesi strutturale specifica non supportata.')
]
add_table(doc, ['Configurazione', 'Interpretazione preregistrata'], interpret_rows, widths=[7.2,9.4], font_size=8.1, header_fill=GREEN)
add_citation_paragraph(doc, 'Il protocollo distingue tra falsificazione della **specifica ipotesi strutturale persistente** e negazione dell’evento traumatico. Una mancata concordanza non dimostra che non vi sia stato un disturbo cerebrale transitorio, neurochimico, autonomico, epilettico/non epilettico o non rilevabile con le metodiche utilizzate.')

# 20
add_heading(doc, '20. Implementazione software e riproducibilità', 1)
add_citation_paragraph(doc, 'Il progetto è accompagnato da un pacchetto software Codex-ready v1.2. Al momento della stesura, il controller ha superato 34 test automatici; i 48/48 input risultano formalmente validi e le sei Validation sono sigillate. Il gate G1 (input) è PASS. G0 è correttamente BLOCKED finché non vengono acquisiti e congelati gli asset FEM reali (release VIVA+, modello/calibrazione del pallone, mapping testa/volto, neck states, solver e modello encefalico FEBio). G2-G8 restano PENDING per disegno. **Nessun solve LS-DYNA/FEBio reale è stato eseguito e nessun campo FEM sintetico è trattato come risultato scientifico.**')
software_rows = [
('G0', 'Model lock', 'BLOCKED', 'Asset reali/solver non ancora congelati'),
('G1', '48-run inputs', 'PASS', '48/48 validi; Validation seal integro'),
('G2', 'Stage A', 'PENDING', 'Attende G0 e solver reale'),
('G3', 'Stage B', 'PENDING', 'Attende cinematiche reali Stage A'),
('G4', 'Endpoints', 'PENDING', 'Attende campi FEM reali'),
('G5', 'QC', 'PENDING', 'Template non equivale a QC superato'),
('G6', 'Surrogate freeze', 'PENDING', 'Attende 42 run reali QC-pass'),
('G7', 'Validation', 'PENDING', 'V01-V06 sigillati'),
('G8', 'PPIM lock', 'PENDING', 'Vietata se G7 fallisce')
]
add_table(doc, ['Gate', 'Funzione', 'Stato', 'Nota'], software_rows, widths=[1.5,4.0,2.6,8.5], font_size=8.0, header_fill=GRAY)
add_citation_paragraph(doc, 'La provenance viene gestita mediante versioni, hash SHA-256, manifest, naming deterministico e struttura BIDS per l’imaging [33,40]. La pipeline implementa esplicitamente il principio “prediction before observation” anche nello stato dell’interfaccia neuroradiologica P→D→C→H→F.')

# 21
add_heading(doc, '21. Aspetti etici, anonimizzazione e pubblicabilità', 1)
add_citation_paragraph(doc, 'Il presente documento è redatto come protocollo scientifico anonimo. Non contiene nome, codice fiscale, indirizzo, numeri di pratica, recapiti, strutture sanitarie o altre informazioni identificative dirette. Prima di una diffusione pubblica reale dovranno essere valutati, presso l’istituzione che ospiterà lo studio, i requisiti di consenso, approvazione etica/IRB e trattamento dei dati sanitari. Questo manoscritto non implica che tali autorizzazioni siano già state ottenute.')
add_citation_paragraph(doc, 'Il pacchetto software non contiene DICOM/RM del soggetto né referti clinici originali. Gli eventuali asset soggetto-specifici futuri dovranno essere pseudonimizzati, conservati in ambienti autorizzati e separati dal repository pubblico del codice. Anche la pubblicazione di figure anatomiche soggetto-specifiche richiederà valutazione del rischio di re-identificazione.')

# 22
add_heading(doc, '22. Discussione', 1, page_break=True)
add_citation_paragraph(doc, 'Il contributo principale di questo progetto non è una nuova soglia di trauma, né un algoritmo che converte automaticamente una collisione in una diagnosi. È un **disegno di inferenza** che tenta di collegare quattro domini normalmente analizzati separatamente: dinamica fisica, deformazione tissutale prevista, microstruttura osservata e funzione cognitiva. La validità del percorso dipende meno dall’ottenimento di un risultato positivo che dal mantenimento della separazione fra questi domini fino al momento prestabilito del confronto.')
add_citation_paragraph(doc, 'La letteratura attuale fornisce i singoli componenti del metodo. Gli studi sul calcio caratterizzano velocità, contatto e risposta testa-collo [2-11]; i finite element head models permettono di stimare strain e axonal strain [13-17]; la dMRI descrive alterazioni della sostanza bianca nel TBI ma presenta forte eterogeneità individuale [20-22]; il normative modelling e la tractometry multivariata offrono strumenti per superare la logica delle sole medie di gruppo [23,24]; la neuropsicologia longitudinale consente di distinguere il cambiamento affidabile dalla normale variabilità test-retest [28]. Il protocollo integra tali componenti in una sequenza preregistrata.')
add_citation_paragraph(doc, 'Un secondo elemento originale è il ruolo attribuito al risultato negativo. Se un surrogate validato produce hotspot robusti ma la dMRI tecnicamente adeguata non mostra una relazione tract-wise, il Clinical Holdout cade fuori dalle regioni previste e il follow-up neuropsicologico è sovrapponibile alla baseline, la versione specifica dell’ipotesi di persistente danno microstrutturale di rete deve essere ridimensionata. La macchina è quindi progettata per poter “perdere”.')
add_citation_paragraph(doc, 'Infine, la presenza di una baseline pre-evento offre un’opportunità rara ma non elimina i confondenti. Dolore, sonno, farmaci, stress, apprendimento da test ripetuti e variabili contestuali possono influenzare la performance. Per questo la validazione funzionale viene collocata dopo il confronto biomeccanico-imaging e viene valutata con reliable change, non con semplice differenza grezza.')

# 23
add_heading(doc, '23. Conclusioni', 1)
add_citation_paragraph(doc, 'Il protocollo FEM-PPIM propone una strategia per trasformare un evento traumatico non direttamente misurato in una **predizione anatomica probabilistica falsificabile**. La ricostruzione non cerca un unico valore retrospettivo di velocità o forza: propaga l’incertezza dei parametri, valida un surrogate fuori dal fitting, costruisce una PPIM congelata e la confronta in cieco operativo con una futura mappa dMRI individualizzata. Il Clinical Holdout e la baseline neuropsicologica vengono integrati soltanto in fasi successive.')
add_citation_paragraph(doc, 'La macchina può quantificare compatibilità, distribuzione del carico, robustezza e concordanza multimodale; non può da sola dimostrare causalità, ricostruire con certezza il valore reale dell’urto o sostituire il giudizio clinico. La sua utilità scientifica risiede proprio nel confine: **formulare una previsione sufficientemente precisa perché la diagnostica possa confermarla, limitarla o confutarla**.')
add_callout(doc, 'Stato del lavoro', 'Il presente manoscritto rappresenta la prima parte di una pubblicazione di protocollo. Le sezioni “Risultati FEM”, “PPIM reale”, “dMRI quantitativa”, “Clinical Holdout unblinding” e “Functional validation” saranno inserite soltanto dopo l’acquisizione dei dati reali e il superamento dei gate preregistrati.', fill=LIGHTBLUE, border=BLUE)

# References
add_heading(doc, 'Bibliografia', 1, page_break=True)
refs = [
'Maas AIR, Menon DK, Manley GT, et al. Traumatic brain injury: progress and challenges in prevention, clinical care, and research. Lancet Neurol. 2022;21:1004-1060. doi:10.1016/S1474-4422(22)00309-X.',
'Cao Y, Liu Y, Tang L, Jiang Z, Liu Z, Zhou L, Yang B. Quantitative assessment of brain injury and concussion induced by an unintentional soccer ball impact. Injury. 2024;55(8):111658. doi:10.1016/j.injury.2024.111658.',
'Lees A, Asai T, Andersen TB, Nunome H, Sterzing T. The biomechanics of kicking in soccer: a review. J Sports Sci. 2010;28(8):805-817. doi:10.1080/02640414.2010.481305.',
'Kellis E, Katis A. Biomechanical characteristics and determinants of instep soccer kick. J Sports Sci Med. 2007;6(2):154-165. PMID:24149324.',
'Shinkai H, Nunome H, Isokawa M, Ikegami Y. Ball impact dynamics of instep soccer kicking. Med Sci Sports Exerc. 2009;41(4):889-897. doi:10.1249/MSS.0b013e31818e8044.',
'Cerrah AO, Simsek D, Soylu AR, Nunome H, Ertan H. Developmental differences of kinematic and muscular activation patterns in instep soccer kick. Sports Biomech. 2024;23(1):28-43. doi:10.1080/14763141.2020.1815827.',
'Naunheim RS, Bayly PV, Standeven J, Neubauer JS, Lewis LM, Genin GM. Linear and angular head accelerations during heading of a soccer ball. Med Sci Sports Exerc. 2003;35(8):1406-1412. doi:10.1249/01.MSS.0000078933.84527.AE.',
'Queen RM, Weinhold PS, Kirkendall DT, Yu B. Theoretical study of the effect of ball properties on impact force in soccer heading. Med Sci Sports Exerc. 2003;35(12):2069-2076. doi:10.1249/01.MSS.0000099081.20125.A5.',
'Caccese JB, Kaminski TW. Minimizing Head Acceleration in Soccer: A Review of the Literature. Sports Med. 2016;46(11):1591-1604. doi:10.1007/s40279-016-0544-7.',
'Caccese JB, Buckley TA, Tierney RT, et al. Head and neck size and neck strength predict linear and rotational acceleration during purposeful soccer heading. Sports Biomech. 2018;17(4):462-476. doi:10.1080/14763141.2017.1360385.',
'Postula B, Hicks A, Toldi JP. Evaluation of Neck Strength and Concussion Risk: A Systematic Review. Curr Sports Med Rep. 2026;25(1):19-28. doi:10.1249/JSR.0000000000001313.',
'Cormier J, Manoogian S, Bisplinghoff J, et al. The tolerance of the nasal bone to blunt impact. Ann Adv Automot Med. 2010;54:3-14. PMID:21050587.',
'Giordano C, Kleiven S. Evaluation of Axonal Strain as a Predictor for Mild Traumatic Brain Injuries Using Finite Element Modeling. Stapp Car Crash J. 2014;58:29-61. doi:10.4271/2014-22-0002.',
'Zhou Z, Domel AG, Li X, et al. White Matter Tract-Oriented Deformation Is Dependent on Real-Time Axonal Fiber Orientation. J Neurotrauma. 2021;38(12):1730-1745. doi:10.1089/neu.2020.7412.',
'Upadhyay K, Giovanis DG, Alshareef A, et al. Data-driven Uncertainty Quantification in Computational Human Head Models. Comput Methods Appl Mech Eng. 2022;397:115108. doi:10.1016/j.cma.2022.115108.',
'Liu J, Jin JJ, Eckner JT, Ji S, Hu J. Influence of morphological variation on brain impact responses among youth and young adults. J Biomech. 2022;135:111036. doi:10.1016/j.jbiomech.2022.111036.',
'Zhang Y, Wang Y, Du X, et al. Quantifying Morphology-Related Deviations in Brain Strain Using an Automated Mesh Morphing Method. Ann Biomed Eng. 2026. doi:10.1007/s10439-026-04174-x.',
'John J, Klug C, Kranjec M, Svenning E, Iraeus J. Hello, world! VIVA+: A human body model lineup to evaluate sex-differences in crash protection. Front Bioeng Biotechnol. 2022;10:918904. doi:10.3389/fbioe.2022.918904.',
'Maas SA, Ellis BJ, Ateshian GA, Weiss JA. FEBio: finite elements for biomechanics. J Biomech Eng. 2012;134(1):011005. doi:10.1115/1.4005694.',
'Chen Y, Hoffmann J, Syeda WT, Mito R, Moffat BA. Diffusion MRI of white matter alterations in chronic traumatic brain injury: a systematic review and meta-analysis. Neuroimage Clin. 2026;51:104024. doi:10.1016/j.nicl.2026.104024.',
'Patil S, Karabacak M, Aydin S, et al. Diffusion Tensor Imaging in Acute, Chronic, and Remote Mild Traumatic Brain Injury: A Systematic Review of Cross-Sectional and Longitudinal Studies. J Neurotrauma. 2025;42(19-20):1671-1694. doi:10.1177/08977151251363258.',
'Grant M, Liu J, Wintermark M, Bagci U, Douglas D. Current State of Diffusion-Weighted Imaging and Diffusion Tensor Imaging for Traumatic Brain Injury Prognostication. Neuroimaging Clin N Am. 2023;33(2):279-297. doi:10.1016/j.nic.2023.01.004.',
'Mitchell JE, McDonald SJ, Sharp DJ, et al. The normative modelling framework for traumatic brain injury. Brain. 2025;148(11):3817-3832. doi:10.1093/brain/awaf296.',
'Guerrero-Gonzalez JM, Yeske B, Kirk GR, Bell MJ, Ferrazzano PA, Alexander AL. Mahalanobis distance tractometry (MaD-Tract) - a framework for personalized white matter anomaly detection applied to TBI. Neuroimage. 2022;260:119475. doi:10.1016/j.neuroimage.2022.119475.',
'Richter S, Winzeck S, Correia MM, et al.; CENTER-TBI MRI. Predicting recovery in patients with mild traumatic brain injury and a normal CT using serum biomarkers and diffusion tensor imaging. EClinicalMedicine. 2024;75:102751. doi:10.1016/j.eclinm.2024.102751.',
'Zhang J, Tian L, Zhang L, et al. Relationship between white matter integrity and post-traumatic cognitive deficits: a systematic review and meta-analysis. J Neurol Neurosurg Psychiatry. 2019;90(1):98-107. doi:10.1136/jnnp-2017-317691.',
'Verhulst MMLH, Glimmerveen AB, van Heugten CM, Helmich RCG, Hofmeijer J. MRI factors associated with cognitive functioning after acute onset brain injury: a systematic review and meta-analysis. Neuroimage Clin. 2023;38:103415. doi:10.1016/j.nicl.2023.103415.',
'Edlow BL, Olchanyi M, Freeman HJ, et al. Multimodal MRI reveals brainstem connections that sustain wakefulness in human consciousness. Sci Transl Med. 2024;16(745):eadj4303. doi:10.1126/scitranslmed.adj4303.',
'Stenberg J, Karr JE, Karlsen RH, Skandsen T, Silverberg ND, Iverson GL. Examining Test-Retest Reliability and Reliable Change for Cognition Endpoints for the CENTER-TBI Neuropsychological Test Battery. Front Neurol. 2020;11:541533. doi:10.3389/fneur.2020.541533.',
'Jeurissen B, Tournier JD, Dhollander T, Connelly A, Sijbers J. Multi-tissue constrained spherical deconvolution for improved analysis of multi-shell diffusion MRI data. Neuroimage. 2014;103:411-426. doi:10.1016/j.neuroimage.2014.07.061.',
'Tournier JD, Smith R, Raffelt D, et al. MRtrix3: A fast, flexible and open software framework for medical image processing and visualisation. Neuroimage. 2019;202:116137. doi:10.1016/j.neuroimage.2019.116137.',
'Andersson JLR, Sotiropoulos SN. An integrated approach to correction for off-resonance effects and subject movement in diffusion MR imaging. Neuroimage. 2016;125:1063-1078. doi:10.1016/j.neuroimage.2015.10.019.',
'Andersson JLR, Graham MS, Zsoldos E, Sotiropoulos SN. Incorporating outlier detection and replacement into a non-parametric framework for movement and distortion correction of diffusion MR images. Neuroimage. 2016;141:556-572. doi:10.1016/j.neuroimage.2016.06.058.',
'Gorgolewski KJ, Auer T, Calhoun VD, et al. The brain imaging data structure, a format for organizing and describing outputs of neuroimaging experiments. Sci Data. 2016;3:160044. doi:10.1038/sdata.2016.44.',
'Benbadis SR, Beniczky S, Bertram E, MacIver S, Moshe SL. The role of EEG in patients with suspected epilepsy. Epileptic Disord. 2020;22(2):143-155. doi:10.1684/epd.2020.1151.',
'Tatum WO, Mani J, Jin K, et al. Minimum standards for inpatient long-term video-EEG monitoring: A clinical practice guideline of the ILAE and IFCN. Epilepsia. 2022;63(2):290-315. doi:10.1111/epi.16977.',
'Peltola ME, Leitinger M, Halford JJ, et al. Routine and sleep EEG: Minimum recording standards of the IFCN and ILAE. Epilepsia. 2023;64(3):602-618. doi:10.1111/epi.17448.',
'Bognar D, Petnehazy Z, Laar P, et al. From microbleeds to axonal damage: current evidence and future directions. Front Radiol. 2026;6:1760936. doi:10.3389/fradi.2026.1760936.',
'American College of Radiology. ACR Appropriateness Criteria® Head Trauma. Variant 7: subacute or chronic head trauma with unexplained cognitive or neurologic deficit(s). Current online version, accessed 28 Oct 2026.',
'Brain Imaging Data Structure (BIDS). Specification v1.11.2. Released 29 Sep 2026. https://bids-specification.readthedocs.io/ (accessed 28 Oct 2026).',
'VIVA+ Human Body Models. Official documentation: 50M-standing model, LS-DYNA implementation, injury assessment and post-processing. https://vivaplus.readthedocs.io/ (accessed 28 Oct 2026).',
'FEBio Software Suite. Official documentation and FEBio 4.x releases. https://febio.org/ and https://github.com/febiosoftware/FEBio (accessed 28 Oct 2026).'
]
for i, ref in enumerate(refs, start=1):
    add_ref(doc, i, ref)

# Appendices
add_heading(doc, 'Appendice A. Parametri preregistrati del dominio computazionale', 1, page_break=True)
param_rows = [
('Massa pallone', '0,410-0,450 kg', 'L', 'Specifiche regolamentari / modello'),
('Velocità', '15-30 m/s; prior centrale Triangular(15,22,30)', 'L/M', 'Dominio conservativo basato su letteratura instep'),
('Angolo verticale', '5°-30°', 'M', 'Sensitivity envelope'),
('Deviazione laterale', '-10°...+10°', 'M', 'Sensitivity envelope'),
('Offset laterale contatto', '-20...+20 mm', 'M', 'Da sostituire/ridurre con geometria locked'),
('Offset verticale contatto', '-25...+25 mm', 'M', 'Da sostituire/ridurre con geometria locked'),
('Neck state', 'Low / Mid / High', 'M', 'Mapping su modello validato da congelare a G0'),
('Monte Carlo', '500.000 scenari iniziali', 'M', 'Aumentabile solo per convergenza numerica')
]
add_table(doc, ['Parametro', 'Intervallo', 'Classe', 'Nota'], param_rows, widths=[4.0,4.5,1.7,6.4], font_size=8.1)

add_heading(doc, 'Appendice B. Gate computazionali', 1)
gate_rows = [(f'G{i}', name, status) for i,(name,status) in enumerate([
('Model lock','BLOCKED'),('Inputs','PASS'),('Stage A','PENDING'),('Stage B','PENDING'),('Endpoints','PENDING'),('QC','PENDING'),('Surrogate freeze','PENDING'),('Validation','PENDING'),('PPIM lock','PENDING')])]
add_table(doc, ['Gate', 'Funzione', 'Stato al protocollo v1.2'], gate_rows, widths=[2.0,8.2,6.3], font_size=8.3)

add_heading(doc, 'Appendice C. Regole di interpretazione', 1)
for txt in [
'Un risultato positivo richiede convergenza preregistrata; non è sufficiente una singola anomalia dMRI.',
'Un risultato negativo di dMRI non prova assenza di precedente disfunzione cerebrale.',
'Un EEG routinario negativo non esclude l’epilessia e non conferma un meccanismo strutturale alternativo.',
'La PPIM non può essere retrofittata sui reperti del Clinical Holdout.',
'Qualunque analisi introdotta dopo l’unblinding viene marcata come esplorativa.',
'La causalità clinica/medico-legale richiede integrazione con l’intero contesto e non viene automatizzata dalla macchina.'
]:
    add_bullet(doc, txt)

# Final note
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(18)
add_run_text(p, 'END OF ANONYMOUS STUDY PROTOCOL v1.0', bold=True, color=BLUE, size=10, font='Liberation Sans')

# Core properties anonymization
cp = doc.core_properties
cp.title = 'FEM-PPIM Study Protocol - Anonymous v1.0'
cp.subject = 'Multimodal computational protocol for biomechanical reconstruction and falsifiable neuroradiological validation'
cp.author = 'Anonymous Research Protocol'
cp.last_modified_by = 'Anonymous Research Protocol'
cp.keywords = 'TBI; finite element analysis; PPIM; diffusion MRI; normative modelling; axonal strain'
cp.comments = 'Anonymous research draft. No confirmatory FEM results.'

OUT.parent.mkdir(parents=True, exist_ok=True)
doc.save(OUT)
print(OUT)
