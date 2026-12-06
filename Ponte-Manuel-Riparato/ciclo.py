"""Coordinate the selected conversations through the original local CDP relays."""
import argparse
from contextlib import contextmanager
from datetime import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
import uuid
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener

from ponte_chrome import ChromeSession, atomic_json
from ponte_connections import load_connections, save_connections
from ponte_powershell import PersistentPowerShell

ROOT = Path(__file__).resolve().parent
TOOLS = Path.home() / "Documents" / "Interpreter-Tools"
LEGACY = TOOLS / "PontePersonale"
RELAYS = {"gemini": "Gemini", "chatgpt": "ChatGPT", "venice": "Venice su OpenRouter"}
HOSTS = {"gemini": "gemini.google.com", "chatgpt": "chatgpt.com", "venice": "openrouter.ai"}
GEMINI_HOME = "https://gemini.google.com/"
CDP_PORTS = (9222, 9223)
GEMINI_STABLE_SECONDS = 4.0
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
REPORT_PATH = ROOT / "Rapporto prove Gemini.txt"
PROBE_REPLY = "PONTE-OK-2611"
PROBE_PROMPT = f"Rispondi soltanto con {PROBE_REPLY}"
PONTE_ACTION_OPEN = "[[PONTE_ESEGUI]]"
PONTE_ACTION_CLOSE = "[[/PONTE_ESEGUI]]"
PONTE_DONE = "[[PONTE_COMPLETATO]]"
attempt_report = None


class BridgeError(Exception):
    pass


class Stopped(BridgeError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class AttemptReport:
    def __init__(self, stream):
        self.stream = stream
        self.id = uuid.uuid4().hex[:8]
        self.failed = False
        self.verify_marker = False

    def write(self, message):
        try:
            stamp = datetime.now().astimezone().isoformat(timespec="seconds")
            print(f"{stamp} | {self.id} | {message}", file=self.stream, flush=True)
        except OSError:
            self.failed = True

    def event(self, kind, values):
        if kind == "result":
            if values.get("partial"):
                self.write("Risultato: testo visibile, Gemini segnala ancora elaborazione")
            elif values.get("stable"):
                self.write("Risultato: testo visibile stabile, senza conferma di fine da Gemini")
            else:
                self.write("Risultato: risposta completa restituita dal backend; pannello da verificare")
            if self.verify_marker:
                matched = str(values.get("text", "")).strip() == PROBE_REPLY
                self.write(f"Test {PROBE_REPLY}: {'corrisponde' if matched else 'non corrisponde'} al testo atteso")
        elif kind == "status":
            message = values.get("message", "")
            for label in RELAYS.values():
                if message.startswith(f"Invio a {label}."):
                    self.write(f"Tentativo di invio a {label}")
                elif message.startswith(f"Messaggio ricevuto da {label}."):
                    self.write(f"Consegna a {label} confermata nella conversazione")
                elif message == f"{label} pronto.":
                    self.write(f"Scheda {label} pronta")
            if message.startswith("L'incarico è già presente in Gemini"):
                self.write("Richiesta già presente: recupero in sola lettura")
            elif message.startswith("Leggo l'ultima risposta dalla scheda Gemini"):
                self.write("Recupero in sola lettura della risposta Gemini avviato")
            elif message.startswith("Gemini sta ancora elaborando") or message.startswith("Gemini sta ancora rispondendo"):
                self.write("Gemini ancora in elaborazione; nessun reinvio")
            elif message.startswith("Verifico lo stato della risposta visibile"):
                self.write("Verifica del testo Gemini già visibile")
        elif kind == "error":
            message = values.get("message", "").casefold()
            if "cambiato" in message or "turno diverso" in message:
                self.write("Errore: il turno o la conversazione risulta cambiato")
            elif "già stato inviato" in message or "risulta già inviato" in message:
                self.write("Errore dopo un invio confermato: risposta non verificata")
            elif "consegna" in message or "invio non confermato" in message or "prima di ripetere l'invio" in message:
                self.write("Errore durante l'invio: consegna non confermata")
            elif "bozza" in message:
                self.write("Errore: bozza rilevata nella scheda")
            elif "ancora rispondendo" in message or "non è ancora concluso" in message:
                self.write("Errore: turno precedente in elaborazione o non leggibile")
            elif "porta" in message or "raggiungibile" in message or "chrome del ponte" in message:
                self.write("Errore: collegamento locale con il browser")
            else:
                self.write("Errore: dettaglio tecnico in Stato e diagnostica della finestra")


def emit(kind, **values):
    if attempt_report is not None:
        attempt_report.event(kind, values)
    print(json.dumps({"type": kind, **values}, ensure_ascii=False), flush=True)


def read_json(path):
    try:
        with path.open(encoding="utf-8-sig") as stream:
            value = json.load(stream)
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def valid_url(channel, value):
    try:
        if not isinstance(value, str) or len(value) > 1_024 or any(c.isspace() for c in value):
            return False
        url = urlsplit(value)
        if url.scheme != "https" or url.netloc.lower() != HOSTS[channel] or url.fragment:
            return False
        if channel == "gemini":
            return url.path in ("", "/") or bool(re.fullmatch(r"/(?:u/\d+/)?app(?:/[A-Za-z0-9_-]+)?/?", url.path))
        if channel == "chatgpt":
            return bool(re.fullmatch(r"/(?:g/g-[\w-]+/)?c/[A-Za-z0-9-]+/?", url.path))
        rooms = parse_qs(url.query).get("room", [])
        return url.path == "/chat" and len(rooms) == 1 and bool(re.fullmatch(r"orc-[A-Za-z0-9-]+", rooms[0]))
    except (KeyError, ValueError):
        return False


def binding(channel):
    return read_json(LEGACY / "stato-locale" / f"scheda-{channel}.json")


def conversation_key(channel, value):
    if not valid_url(channel, value):
        return None
    url = urlsplit(value)
    if channel == "venice":
        return parse_qs(url.query)["room"][0]
    return url.path.rstrip("/")


def is_gemini_home(value):
    path = conversation_key("gemini", value)
    return path == "" or (path is not None and bool(re.fullmatch(r"/(?:u/\d+/)?app", path)))


def cdp_json(port, endpoint):
    opener = build_opener(ProxyHandler({}), NoRedirect())
    with opener.open(f"http://127.0.0.1:{port}{endpoint}", timeout=1.2) as response:
        return json.loads(response.read(1_048_576))


def open_tabs(ports=CDP_PORTS):
    tabs = []
    for port in ports:
        try:
            data = cdp_json(port, "/json/list")
        except (OSError, ValueError):
            continue
        if isinstance(data, list):
            tabs.extend((port, tab) for tab in data if isinstance(tab, dict) and tab.get("type") == "page"
                        and isinstance(tab.get("id"), str) and isinstance(tab.get("url"), str))
    return tabs


def find_connected_tab(channel, url, tabs):
    available = [(port, tab) for port, tab in tabs if valid_url(channel, tab["url"])]
    desired = conversation_key(channel, url)
    matches = [(port, tab) for port, tab in available
               if desired is not None and conversation_key(channel, tab["url"]) == desired]
    if channel == "gemini" and is_gemini_home(url):
        if len(available) == 1:
            return available[0]
        if len(available) > 1:
            raise BridgeError("Più schede Gemini sono aperte. Lasciane aperta una sola nel Chrome del ponte o incolla l'indirizzo della chat scelta.")
    if len(matches) > 1:
        saved = binding(channel)
        selected = [(port, tab) for port, tab in matches if saved.get("abilitato")
                    and saved.get("scheda") == tab["id"] and saved.get("url") == tab["url"]]
        if len(selected) == 1:
            return selected[0]
        raise BridgeError(f"Più conversazioni di {RELAYS[channel]} sono aperte. Indica quella esatta nel campo dell'indirizzo.")
    if not matches:
        if not tabs:
            raise BridgeError("Chrome del ponte non risponde sulle porte locali 9222 o 9223. Usa Apri Chrome del ponte.")
        if channel == "gemini" and available:
            raise BridgeError("L'indirizzo Gemini non corrisponde a una chat aperta. Premi Collega Gemini per aggiornare il collegamento.")
        raise BridgeError(f"Apri la conversazione di {RELAYS[channel]} nel Chrome del ponte e verifica l'indirizzo.")
    return matches[0]


def settings():
    legacy_config = read_json(LEGACY / "impostazioni.json")
    channels = read_json(TOOLS / "ponte-locale.json").get("channels", {})
    if not isinstance(channels, dict):
        channels = {}
    fallback = {"chatgpt": legacy_config.get("chatgpt", "")}
    for channel, old_name in (("gemini", "gemini"), ("venice", "openrouter")):
        item = channels.get(old_name, {})
        if isinstance(item, dict):
            fallback[channel] = item.get("url", "")
    urls = {}
    for channel in RELAYS:
        saved = binding(channel)
        value = saved.get("url") if saved.get("abilitato") else fallback.get(channel, "")
        urls[channel] = value if valid_url(channel, value) else ""
    saved_connections = load_connections()
    for channel, value in saved_connections.items():
        if valid_url(channel, value):
            urls[channel] = value
    if not urls.get("gemini"):
        urls["gemini"] = GEMINI_HOME
    return {"urls": urls}


class Control:
    def __init__(self, directory, report):
        self.directory = Path(directory) if isinstance(directory, str) and directory else None
        self.report = report

    def stop_requested(self):
        return bool(self.directory and (self.directory / "stop").exists())

    def check(self):
        if self.stop_requested():
            raise Stopped("Arrestato. Se un invio era in corso, controlla la conversazione prima di ripartire.")

    def before_send(self):
        self.check()
        if self.directory and (self.directory / "pause").exists():
            self.report("In pausa. Il prossimo invio attende Riprendi.")
            while (self.directory / "pause").exists():
                self.check()
                time.sleep(0.15)
        self.check()


def parse_ponte_job(text):
    """Accept a Ponte launch envelope in the task box, never as a shell command."""
    task = text.strip()
    if "[[PONTE_AVVIO]]" not in task and "[[/PONTE_AVVIO]]" not in task:
        return task, {"workspace": ROOT, "job_id": None, "expected_files": []}
    match = re.fullmatch(r"\s*\[\[PONTE_AVVIO\]\]\s*(.*?)\s*\[\[/PONTE_AVVIO\]\]\s*", task, re.S)
    if not match:
        raise BridgeError("Busta PONTE_AVVIO incompleta. Incolla il blocco nel campo Incarico del Ponte.")
    try:
        payload = json.loads(match.group(1))
    except json.JSONDecodeError as exc:
        raise BridgeError(f"JSON PONTE_AVVIO non valido: {exc.msg}. Incolla il blocco nel campo Incarico del Ponte.") from exc
    if not isinstance(payload, dict):
        raise BridgeError("La busta PONTE_AVVIO deve contenere un oggetto JSON.")
    objective = payload.get("objective")
    workspace = payload.get("workspace")
    if not isinstance(objective, str) or not objective.strip():
        raise BridgeError("La busta PONTE_AVVIO non contiene un objective valido.")
    if not isinstance(workspace, str) or not workspace.strip():
        raise BridgeError("La busta PONTE_AVVIO non contiene il workspace.")
    try:
        workspace_path = Path(os.path.expandvars(workspace)).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise BridgeError(f"Workspace non disponibile: {workspace}") from exc
    if not workspace_path.is_dir():
        raise BridgeError(f"Il workspace non è una cartella: {workspace_path}")
    expected_files = payload.get("expected_files", [])
    if not isinstance(expected_files, list):
        raise BridgeError("expected_files deve essere una lista.")
    for item in expected_files:
        if not isinstance(item, dict):
            raise BridgeError("Criterio di verifica non valido.")
        relative = item.get("path")
        if not isinstance(relative, str) or not relative.strip():
            raise BridgeError("Percorso artefatto mancante.")
        expected_hash = item.get("sha256")
        if expected_hash is not None and (
            not isinstance(expected_hash, str)
            or not re.fullmatch(r"[0-9a-fA-F]{64}", expected_hash)
        ):
            raise BridgeError("SHA-256 atteso non valido.")
    return objective.strip(), {
        "workspace": workspace_path,
        "job_id": str(payload.get("id", ""))[:200] or None,
        "bridge_id": str(payload.get("bridge", ""))[:200] or None,
        "expected_files": expected_files,
    }


def verify_expected_files(workspace, expected):
    """Verifica soltanto file dichiarati: contenuto semantico escluso."""
    try:
        root = Path(workspace).resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise BridgeError("Workspace non disponibile per la verifica.") from exc
    if not root.is_dir() or not isinstance(expected, list):
        raise BridgeError("Criteri di verifica o workspace non validi.")

    results = []
    for item in expected:
        if not isinstance(item, dict):
            raise BridgeError("Criterio di verifica non valido.")
        relative = item.get("path")
        if not isinstance(relative, str) or not relative.strip():
            raise BridgeError("Percorso artefatto mancante.")
        try:
            target = (root / relative).resolve()
        except (OSError, RuntimeError) as exc:
            raise BridgeError("Percorso artefatto non risolvibile.") from exc
        if not target.is_relative_to(root):
            raise BridgeError("Artefatto fuori dal workspace previsto.")

        result = {"path": relative, "exists": target.is_file(), "verified": False}
        expected_hash = item.get("sha256")
        if expected_hash is not None and (
            not isinstance(expected_hash, str)
            or not re.fullmatch(r"[0-9a-fA-F]{64}", expected_hash)
        ):
            raise BridgeError("SHA-256 atteso non valido.")
        if target.is_file():
            digest = hashlib.sha256()
            try:
                with target.open("rb") as stream:
                    for block in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(block)
                size = target.stat().st_size
            except OSError as exc:
                raise BridgeError(f"Impossibile verificare l'artefatto: {relative}") from exc
            result.update(sha256=digest.hexdigest(), size=size)
            if expected_hash:
                result["verified"] = result["sha256"].casefold() == expected_hash.casefold()
            else:
                result["verified"] = size > 0
        results.append(result)

    return {
        "verified": bool(results) and all(item["verified"] for item in results),
        "files": results,
    }



@contextmanager
def run_slot():
    if os.name != "nt":
        yield
        return
    import msvcrt
    with (ROOT / ".ciclo.lock").open("a+b") as slot:
        if slot.tell() == 0:
            slot.write(b"\0")
            slot.flush()
        slot.seek(0)
        try:
            msvcrt.locking(slot.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise BridgeError("Un altro ciclo di questa copia è già attivo.") from exc
        try:
            yield
        finally:
            slot.seek(0)
            msvcrt.locking(slot.fileno(), msvcrt.LK_UNLCK, 1)

def relay(channel, url, control, op="read", *, cdp_port=9222, scheda=None, browser_id=None, **fields):
    control.check()
    if browser_id is not None:
        current = cdp_json(cdp_port, "/json/version")
        if (
            not isinstance(current, dict)
            or current.get("webSocketDebuggerUrl") != browser_id
        ):
            raise BridgeError(
                "La sessione Chrome e' cambiata: "
                "nessun invio al nuovo processo."
            )
    node = shutil.which("node.exe") or shutil.which("node")
    if not node:
        raise BridgeError("Node.js non è disponibile sul PC.")
    packet = {"op": op, "url": url, "scheda": scheda, "cdp_port": cdp_port, "browser_id": browser_id, **fields}
    data = json.dumps(packet, ensure_ascii=False) + "\n"
    process = subprocess.Popen([node, str(ROOT / f"relay_{channel}.cjs")], cwd=ROOT,
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    deadline = time.monotonic() + (45 if channel == "gemini" and op == "send" else 35)
    try:
        while True:
            control.check()
            try:
                stdout, _ = process.communicate(data, timeout=0.25)
                break
            except subprocess.TimeoutExpired:
                data = None
                if time.monotonic() >= deadline:
                    raise BridgeError(f"{RELAYS[channel]} non risponde entro il limite.")
        if process.returncode != 0:
            raise BridgeError(f"{RELAYS[channel]} ha interrotto il collegamento (codice {process.returncode}).")
        try:
            answer = json.loads(stdout)
        except ValueError as exc:
            raise BridgeError(f"{RELAYS[channel]} ha restituito dati illeggibili.") from exc
        if not isinstance(answer, dict) or not answer.get("ok") or not isinstance(answer.get("result"), dict):
            reason = answer.get("error") if isinstance(answer, dict) else None
            raise BridgeError(f"{RELAYS[channel]}: {str(reason or 'risposta non valida').splitlines()[0][:300]}")
        return answer["result"]
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.communicate(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.communicate()


def active_channels(config, with_task):
    raw = config.get("urls", {})
    participants = config.get("participants", [])
    if not isinstance(raw, dict) or not isinstance(participants, list) or any(
            item not in ("chatgpt", "venice") for item in participants):
        raise BridgeError("Selezione degli assistenti non valida.")
    channels = ["gemini", *dict.fromkeys(participants)]
    urls = {}
    for channel in channels:
        value = raw.get(channel, "")
        if isinstance(value, str):
            value = value.strip()
        if not valid_url(channel, value):
            raise BridgeError(f"Inserisci l'indirizzo di una conversazione aperta per {RELAYS[channel]}.")
        urls[channel] = value
    task = config.get("task")
    if with_task and (not isinstance(task, str) or not task.strip() or len(task) > 3_500):
        raise BridgeError("Scrivi un incarico da 1 a 3.500 caratteri.")
    return urls


def ready(channel, state, accepted_idle=False, allow_gemini_pending_draft=False):
    if not isinstance(state.get("key"), str) or (state.get("busy") is not False and not accepted_idle):
        raise BridgeError(f"{RELAYS[channel]} sta ancora rispondendo o il turno non è riconoscibile.")
    if state.get("draft") and not (channel == "gemini" and allow_gemini_pending_draft):
        raise BridgeError(f"{RELAYS[channel]} contiene una bozza. Completala da Chrome prima di avviare il ponte.")
    if "composer_count" in state and state["composer_count"] != 1:
        raise BridgeError(f"Il campo per scrivere a {RELAYS[channel]} non è disponibile. Controlla l'accesso nella scheda.")
    if state.get("user_key") and state.get("response_user_key") != state["user_key"] and not accepted_idle:
        raise BridgeError(f"L'ultimo turno di {RELAYS[channel]} non è ancora concluso.")


def excerpt(text, limit):
    return text if len(text) <= limit else text[:limit - 12].rstrip() + "\n[estratto]"


def normalize(text):
    # Old Gemini snapshots can prefix the visible heading of the user message.
    text = re.sub(r"^Hai detto\s*", "", text, flags=re.I)
    return " ".join(text.split())


def exact_visible_text(text):
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    normalized = re.sub(r"\n{3,}", "\n\n", normalized).strip()
    return unicodedata.normalize("NFC", normalized)


def reference_lookup(config, control):
    document = config.get("reference_document", "")
    image = config.get("reference_image", "")
    if not isinstance(document, str) or not isinstance(image, str):
        raise BridgeError("Seleziona i riferimenti Hugging Face dalla finestra del ponte.")
    if image and not document:
        raise BridgeError("Per cercare riferimenti da un PNG, scegli anche il documento di testo da confrontare.")
    if not document:
        return None

    def lookup(task):
        from riferimenti_hf import retrieve

        role = "EmbeddingGemma 2 (PNG e testo)" if image else "Qwen3 Embedding (testo)"
        control.report(f"Ricerca dei riferimenti con {role}. Il controllore gestisce l'avvio e la pausa.")
        stopping = False

        def on_poll():
            nonlocal stopping
            if not stopping and control.stop_requested():
                stopping = True
                control.report("Arresto richiesto. Attendo che Hugging Face completi la pausa dell'endpoint.")
            control.check()

        try:
            passages = retrieve(task, document, image, on_poll=on_poll)
        except (OSError, RuntimeError, ValueError) as exc:
            control.check()
            raise BridgeError(f"Ricerca riferimenti interrotta. {exc}") from exc
        control.report(f"{role}. Il controllore ha confermato la pausa dell'endpoint.")
        return passages

    return lookup


class Workflow:
    def __init__(self, urls, control, transport=relay, timeout=None, poll_delay=5.0, routes=None, new_chat=None,
                 idle_seconds=GEMINI_STABLE_SECONDS, autonomous=False, workspace=None, job_metadata=None,
                 reminder_interval=0):
        self.urls = urls
        self.control = control
        self.transport = transport
        self.timeout = timeout
        self.poll_delay = poll_delay
        self.routes = routes or {}
        self.new_chat = new_chat
        self.partial_reply = False
        self.stable_reply = False
        self.idle_seconds = idle_seconds
        self.idle_verified = set()
        self.autonomous = bool(autonomous)
        self.workspace = Path(workspace).resolve() if workspace else ROOT
        self.job_metadata = job_metadata if isinstance(job_metadata, dict) else {}
        if (not isinstance(reminder_interval, int) or isinstance(reminder_interval, bool)
                or reminder_interval not in (0, *range(60, 3601, 60))):
            raise BridgeError("L'intervallo dei richiami Gemini deve essere zero o tra 60 e 3.600 secondi.")
        self.reminder_interval = reminder_interval
        self.action_count = 0
        self.completion_verification = None
        self.checkpoint_path = None
        self.checkpoint_state = None
        if self.autonomous:
            supplied_id = str(self.job_metadata.get("job_id") or "job")
            safe_id = re.sub(r"[^A-Za-z0-9_.-]", "_", supplied_id)[:80]
            state_directory = self.workspace / ".ponte-runs" / f"workflow_{safe_id}_{uuid.uuid4().hex}"
            self.checkpoint_path = state_directory / "workflow_state.json"
            self.checkpoint_state = {
                "job_id": supplied_id[:200],
                "workspace": str(self.workspace),
                "selected_conversations": dict(self.urls),
                "action_sequence": 0,
                "last_confirmed_action": 0,
                "uncertain_action": None,
                "last_delivered_turn": None,
                "review_states": {
                    channel: "pending" for channel in self.urls if channel != "gemini"
                },
                "completion_criteria": self.job_metadata.get("expected_files", []),
                "verification": None,
                "final_state": "in_progress",
                "updated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            }
            self._checkpoint()
        self.powershell = PersistentPowerShell(
            self.workspace,
            self.control,
            self.job_metadata.get("job_id"),
            error_type=BridgeError
        ) if self.autonomous else None
        self.action_executor = (
            self.powershell.execute if self.powershell else None
        )

    def _checkpoint(self, **updates):
        if self.checkpoint_path is None or self.checkpoint_state is None:
            return
        self.checkpoint_state.update(updates)
        self.checkpoint_state["selected_conversations"] = dict(self.urls)
        self.checkpoint_state["updated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
        atomic_json(self.checkpoint_path, self.checkpoint_state)

    @staticmethod
    def parse_action(response):
        value = response or ""
        start = value.find(PONTE_ACTION_OPEN)
        if start < 0:
            return None
        payload = value[start + len(PONTE_ACTION_OPEN):].lstrip()
        fenced = re.match(r"```(?:json)?[ \t]*\r?\n", payload, re.I)
        if fenced:
            payload = payload[fenced.end():]
            closing_fence = re.search(r"\r?\n[ \t]*```[ \t]*(?=\r?\n|$)", payload)
            if closing_fence is None:
                raise BridgeError("Blocco di codice dell'azione non chiuso.")
            json_payload = payload[:closing_fence.start()]
            tail = payload[closing_fence.end():].lstrip()
        else:
            label = re.match(r"(?i)json[ \t]*\r?\n", payload)
            if label:
                payload = payload[label.end():]
            json_payload = payload
            tail = None
        decoder = json.JSONDecoder()
        try:
            action, end = decoder.raw_decode(json_payload)
        except json.JSONDecodeError as first_error:
            # Gemini can emit Windows paths with bare backslashes in JSON.
            # Escape only invalid JSON escapes; preserve the script itself.
            repaired = []
            in_string = False
            index = 0
            while index < len(json_payload):
                char = json_payload[index]
                if not in_string:
                    repaired.append(char)
                    if char == '"':
                        in_string = True
                    index += 1
                    continue
                if char == '"':
                    repaired.append(char)
                    in_string = False
                    index += 1
                    continue
                if char == "\\":
                    if index + 1 >= len(json_payload):
                        repaired.append("\\\\")
                        index += 1
                        continue
                    escaped = json_payload[index + 1]
                    valid_escape = escaped in ('"', "\\", "/", "b", "f", "n", "r", "t")
                    if escaped == "u" and re.fullmatch(
                        r"[0-9a-fA-F]{4}", json_payload[index + 2:index + 6]
                    ):
                        valid_escape = True
                    if valid_escape:
                        repaired.extend((char, escaped))
                        index += 2
                    else:
                        repaired.append("\\\\")
                        index += 1
                    continue
                if ord(char) < 0x20:
                    repaired.append({"\n": r"\n", "\r": r"\r", "\t": r"\t"}.get(
                        char, "\\u{:04x}".format(ord(char))
                    ))
                else:
                    repaired.append(char)
                index += 1
            json_payload = "".join(repaired)
            try:
                action, end = decoder.raw_decode(json_payload)
            except json.JSONDecodeError as exc:
                raise BridgeError(
                    f"JSON dell'azione Gemini non valido: {exc.msg}."
                ) from first_error
        if tail is None:
            tail = json_payload[end:].lstrip()
        elif json_payload[end:].strip():
            raise BridgeError("Il blocco di codice contiene testo dopo l'azione JSON.")
        if not tail.startswith(PONTE_ACTION_CLOSE):
            raise BridgeError(
                "Manca la chiusura del blocco PONTE_ESEGUI."
            )
        if PONTE_ACTION_OPEN in tail[len(PONTE_ACTION_CLOSE):]:
            raise BridgeError(
                "Una risposta contiene piu' azioni: "
                "serve un esito per ciascuna azione."
            )
        if not isinstance(action, dict) or action.get("type") != "powershell":
            raise BridgeError(
                "L'azione deve essere un oggetto JSON con type=powershell."
            )
        script = action.get("script")
        description = action.get("description", "")
        if not isinstance(script, str) or not script.strip():
            raise BridgeError("Script PowerShell mancante.")
        return {
            "script": script,
            "description": description if isinstance(description, str) else ""
        }

    def autonomous_prompt(self, task):
        workspace = str(self.workspace)
        job_id = self.job_metadata.get("job_id")
        context = f"ID incarico: {job_id}\n" if job_id else ""
        return (
            "Completa l'incarico in autonomia usando il ciclo del Ponte. "
            "PowerShell lavora in background nella stessa sessione per tutto il Workflow: "
            "non esiste un tetto di azioni o una durata massima degli script. "
            "Variabili, funzioni e directory restano disponibili tra le azioni. "
            "Il Ponte esegue un'azione alla volta e ti invia l'esito prima della successiva. "
            "Prepara il lavoro, correggi gli errori e verifica concretamente gli artefatti nel workspace.\n"
            f"Workspace: {workspace}\n{context}"
            "Per richiedere un solo passaggio eseguibile, restituisci questo blocco con il JSON in un blocco di codice json. "
            "La fence evita che PowerShell venga reinterpretato come formule matematiche dal browser:\n"
            "[[PONTE_ESEGUI]]\n"
            "```json\n"
            "{\"type\":\"powershell\",\"description\":\"breve descrizione\",\"script\":\"script PowerShell\"}\n"
            "```\n"
            "[[/PONTE_ESEGUI]]\n"
            "Restituisci una sola azione per risposta. Dopo l'esito, continua il lavoro e verifica i risultati. "
            f"Solo quando l'incarico e' prodotto e verificato, inizia una risposta con {PONTE_DONE}, "
            "seguito dal riepilogo e dai percorsi. Non dichiarare completato se un comando e' fallito "
            "o mancano verifiche.\n\nINCARICO\n" + task
        )

    def autonomous_loop(self, task, reuse_gemini=False, initial_response=None):
        if "gemini" not in self.urls or not self.autonomous:
            raise BridgeError(
                "Il ciclo autonomo richiede Gemini e il dispatcher PowerShell."
            )
        response = initial_response
        if response is None:
            prompt = self.autonomous_prompt(task)
            if reuse_gemini:
                state = self.read("gemini")
                visible = state.get("user_text")
                if (
                    isinstance(visible, str)
                    and exact_visible_text(visible) == exact_visible_text(prompt)
                ):
                    self.control.report(
                        "Incarico gia' presente: recupero la risposta senza reinvio."
                    )
                    response = self.read_existing_gemini(state)
            if response is None:
                response = self.exchange("gemini", prompt)

        protocol_retries = 0
        while True:
            self.control.check()
            if not isinstance(response, str):
                raise BridgeError(
                    "Risposta Gemini non testuale; nessuna azione eseguita."
                )

            protocol_error = None
            try:
                action = self.parse_action(response)
            except BridgeError as exc:
                action = None
                protocol_error = str(exc)
            completed = re.fullmatch(
                r"\s*" + re.escape(PONTE_DONE) + r"(?:\s+(.*))?\s*",
                response,
                re.S
            )

            if completed and action is not None:
                raise BridgeError(
                    "Risposta ambigua: completamento e azione nello stesso turno."
                )

            if completed:
                self.control.report(
                    f"Gemini dichiara il completamento dopo {self.action_count} "
                    "azioni; verificare le prove."
                )
                summary = (completed.group(1) or "").strip() or PONTE_DONE
                expected = self.job_metadata.get("expected_files", [])
                if expected:
                    verification = verify_expected_files(self.workspace, expected)
                    self._checkpoint(verification=verification)
                    if not verification["verified"]:
                        self.control.report("Verifica indipendente non superata; Gemini continua il lavoro.")
                        response = self.exchange(
                            "gemini",
                            "Il marcatore di completamento non basta: la verifica locale dei criteri richiesti "
                            "non è superata. Continua il lavoro e restituisci un'azione PowerShell correttiva. "
                            "Non dichiarare completato finché tutti i file richiesti risultano presenti, non vuoti "
                            "e conformi agli SHA-256 forniti.\n\n"
                            f"ESITO ATTUALE\n{excerpt(summary, 4_000)}\n\n"
                            f"VERIFICA LOCALE\n{json.dumps(verification, ensure_ascii=False, indent=2)}"
                        )
                        continue
                    self.completion_verification = "verified"
                    self._checkpoint(verification=verification)
                    evidence = json.dumps(verification["files"], ensure_ascii=False, indent=2)
                    return f"{summary}\n\nVERIFICA LOCALE DEI FILE SUPERATA\n{evidence}"
                self.completion_verification = "not_available"
                self._checkpoint(verification={"verified": False, "reason": "criteri verificabili non forniti"})
                return (
                    "Completamento dichiarato dal coordinatore, verifica indipendente non disponibile.\n\n"
                    + summary
                )

            if action is None:
                protocol_retries += 1
                if protocol_retries > 2:
                    raise BridgeError(
                        "Gemini non restituisce un'azione valida: "
                        "errore di protocollo, lavoro non concluso."
                    )
                response = self.exchange(
                    "gemini",
                    "La risposta precedente non contiene un blocco eseguibile valido. "
                    f"Dettaglio formato: {protocol_error or 'marcatore o JSON assente'}. "
                    "Correggi il formato senza ripetere il lavoro: restituisci una sola azione "
                    "tra [[PONTE_ESEGUI]] e [[/PONTE_ESEGUI]], con un oggetto JSON valido "
                    "(puoi usare una fence ```json oppure la riga JSON) oppure inizia con "
                    "[[PONTE_COMPLETATO]] se l'incarico è già verificato."
                )
                continue

            protocol_retries = 0
            if self.action_executor is None:
                raise BridgeError("Esecutore PowerShell non configurato.")

            self.control.before_send()
            number = self.action_count + 1
            self._checkpoint(
                action_sequence=number,
                uncertain_action={
                    "kind": "powershell_action",
                    "sequence": number,
                    "attempted_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                    "script_sha256": hashlib.sha256(action["script"].encode("utf-8")).hexdigest(),
                },
            )
            result = self.action_executor(
                action["script"], action["description"], number
            )
            self.action_count = number
            self._checkpoint(last_confirmed_action=number, uncertain_action=None)

            response = self.exchange(
                "gemini",
                "Il Ponte ha eseguito PowerShell. Analizza l'esito, correggi "
                "eventuali errori e verifica i criteri dell'incarico. "
                "Prosegui con un'azione oppure inizia la risposta con "
                f"{PONTE_DONE} e riporta prove e percorsi.\n\n"
                f"INCARICO\n{task}\n\nESITO AZIONE {number}\n"
                f"{json.dumps(result, ensure_ascii=False, indent=2)}"
            )

    def read(self, channel):
        return self.transport(channel, self.urls[channel], self.control, **self.routes.get(channel, {}))

    @staticmethod
    def idle_key(channel, state):
        if (channel == "gemini" and state.get("idle_candidate") is True and not state.get("draft")
                and state.get("composer_count") == 1 and state.get("user_key")
                and state.get("visible_response_user_key") == state["user_key"]
                and isinstance(state.get("visible_key"), str) and state["visible_key"]
                and isinstance(state.get("visible_text"), str) and state["visible_text"].strip()):
            return state["visible_key"]
        return None

    def confirm_visible_idle(self, channel, state):
        candidate = self.idle_key(channel, state)
        if candidate is None or candidate in self.idle_verified:
            return state, candidate
        self.control.report("Verifico lo stato della risposta visibile di Gemini.")
        deadline = time.monotonic() + self.idle_seconds
        while time.monotonic() < deadline:
            self.control.check()
            time.sleep(min(0.15, max(0, deadline - time.monotonic())))
        observed = self.read(channel)
        if self.idle_key(channel, observed) == candidate:
            self.idle_verified.add(candidate)
            return observed, candidate
        return observed, None

    def ready_state(self, channel, allow_gemini_pending_draft=False):
        state, accepted = self.confirm_visible_idle(channel, self.read(channel))
        ready(channel, state, accepted_idle=bool(accepted), allow_gemini_pending_draft=allow_gemini_pending_draft)
        return state, accepted

    def preflight(self, allow_gemini_pending_draft=False):
        for channel in self.urls:
            self.ready_state(channel, allow_gemini_pending_draft=allow_gemini_pending_draft and channel == "gemini")
            self.control.report(f"{RELAYS[channel]} pronto.")

    def exchange(self, channel, text):
        self.control.before_send()
        previous, accepted = self.ready_state(channel, allow_gemini_pending_draft=channel == "gemini")
        self.control.before_send()
        self.control.report(f"Invio a {RELAYS[channel]}.")
        idle_permission = {"allow_settled_key": accepted} if accepted else {}
        self._checkpoint(uncertain_action={
            "kind": "assistant_send",
            "channel": channel,
            "attempted_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        })
        try:
            sent = self.transport(channel, self.urls[channel], self.control, op="send", text=text,
                                  baseline=previous["key"], previous_user=previous.get("user_key"),
                                  **self.routes.get(channel, {}), **idle_permission)
        except Stopped:
            raise
        except BridgeError as exc:
            raise BridgeError(f"{exc} Controlla la chat prima di ripetere l'invio.") from exc
        user = sent.get("user_key")
        delivered = sent.get("user_text")
        if (sent.get("sent") is not True or sent.get("duplicate") or not isinstance(user, str) or not user
                or user == previous.get("user_key") or not isinstance(delivered, str)
                or normalize(delivered) != normalize(text)):
            raise BridgeError(f"Consegna a {RELAYS[channel]} non confermata. Controlla la chat prima di riprovare.")
        if channel == "gemini" and is_gemini_home(self.urls[channel]):
            new_url = sent.get("conversation_url")
            if not valid_url(channel, new_url) or is_gemini_home(new_url):
                raise BridgeError("Il messaggio a Gemini risulta consegnato, ma la nuova chat non è riconoscibile.")
            self.urls[channel] = new_url
            if self.new_chat is not None:
                self.new_chat(new_url)
        self._checkpoint(
            uncertain_action=None,
            last_delivered_turn={
                "channel": channel,
                "user_key": user,
                "delivered_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            },
        )
        self.control.report(f"Messaggio ricevuto da {RELAYS[channel]}. Attendo la risposta.")
        return self.wait_for_reply(channel, user, previous["key"])

    @staticmethod
    def reminder_is_safe(state, user):
        return (
            isinstance(state, dict)
            and state.get("user_key") == user
            and state.get("generating") is False
            and not state.get("draft")
            and not (state.get("response_user_key") == user)
            and not (state.get("visible_response_user_key") == user
                     and isinstance(state.get("visible_text"), str)
                     and state["visible_text"].strip())
            and isinstance(state.get("key"), str)
        )

    def send_reminder(self, state, user):
        text = "Continua l'incarico precedente. Se hai terminato, invia la risposta completa; altrimenti prosegui dal punto raggiunto."
        self.control.before_send()
        self._checkpoint(uncertain_action={
            "kind": "gemini_reminder",
            "channel": "gemini",
            "attempted_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        })
        try:
            sent = self.transport(
                "gemini", self.urls["gemini"], self.control, op="send", text=text,
                baseline=state["key"], previous_user=user, allow_pending_reminder=True,
                **self.routes.get("gemini", {}),
            )
        except (Stopped, BridgeError):
            raise
        except Exception as exc:
            raise BridgeError("Esito del richiamo Gemini incerto; nessun reinvio automatico.") from exc
        next_user = sent.get("user_key") if isinstance(sent, dict) else None
        if (not isinstance(sent, dict) or sent.get("sent") is not True or sent.get("duplicate")
                or not isinstance(next_user, str) or not next_user or next_user == user
                or normalize(sent.get("user_text", "")) != normalize(text)):
            raise BridgeError("Richiamo Gemini non confermato; nessun reinvio automatico.")
        self._checkpoint(
            uncertain_action=None,
            last_delivered_turn={
                "channel": "gemini",
                "user_key": next_user,
                "delivered_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "kind": "reminder",
            },
        )
        self.control.report("Richiamo automatico Gemini consegnato; attendo la risposta senza duplicarlo.")
        return next_user

    def wait_for_reply(self, channel, user, previous_key=None):
        started = time.monotonic()
        deadline = started + self.timeout if self.timeout is not None else None
        next_status = started + 30
        pending_since = None
        pending_identity = None
        stable = None
        visible_id = None
        since = None
        self.stable_reply = False
        self.partial_reply = False
        while deadline is None or time.monotonic() < deadline:
            self.control.check()
            try:
                state = self.read(channel)
            except Stopped:
                raise
            except BridgeError as exc:
                raise BridgeError(f"{exc} Il messaggio risulta già inviato.") from exc
            if state.get("user_key") != user:
                raise BridgeError(f"Il turno di {RELAYS[channel]} è cambiato dopo l'invio.")
            reply = state.get("text")
            if (state.get("busy") is False and state.get("response_user_key") == user
                    and (previous_key is None or state.get("key") != previous_key)
                    and isinstance(reply, str) and reply.strip()):
                identity = (state.get("key"), reply)
                if stable == identity:
                    return reply.strip()
                stable = identity
            else:
                stable = None
            if channel == "gemini" and self.reminder_interval:
                if self.reminder_is_safe(state, user):
                    identity = (state.get("key"), state.get("user_key"))
                    if identity != pending_identity:
                        pending_identity = identity
                        pending_since = time.monotonic()
                    elif pending_since is not None and time.monotonic() - pending_since >= self.reminder_interval:
                        self.control.report("Gemini non sta generando e non mostra una risposta da acquisire; invio un richiamo automatico.")
                        user = self.send_reminder(state, user)
                        previous_key = state["key"]
                        pending_since = None
                        pending_identity = None
                        stable = None
                        continue
                else:
                    pending_since = None
                    pending_identity = None
            candidate = self.idle_key(channel, state)
            if candidate != visible_id:
                visible_id, since = candidate, time.monotonic()
            elif candidate is not None and since is not None and time.monotonic() - since >= self.idle_seconds:
                self.idle_verified.add(candidate)
                self.stable_reply = True
                self.control.report("Il testo della risposta Gemini è stabile e il compositore è libero.")
                return state["visible_text"].strip()
            now = time.monotonic()
            if now >= next_status:
                elapsed = int(now - started)
                self.control.report(f"{RELAYS[channel]} sta ancora rispondendo dopo {elapsed} secondi. Attendo senza reinviare il messaggio.")
                next_status = now + 30
            time.sleep(self.poll_delay)
        raise BridgeError(f"Risposta di {RELAYS[channel]} in attesa. Il messaggio è già stato inviato.")

    def recover_gemini(self):
        self.control.report("Leggo l'ultima risposta dalla scheda Gemini selezionata.")
        return self.read_existing_gemini(self.read("gemini"))

    def read_existing_gemini(self, state):
        user = state.get("user_key")
        if not isinstance(user, str) or not user:
            raise BridgeError("La scheda Gemini non mostra ancora un messaggio utente riconoscibile.")
        if self.idle_key("gemini", state):
            state, accepted = self.confirm_visible_idle("gemini", state)
            if state.get("user_key") != user:
                raise BridgeError("Il turno di Gemini è cambiato durante la lettura.")
            if accepted:
                self.stable_reply = True
                return state["visible_text"].strip()
        visible = state.get("visible_text")
        if (state.get("busy") is True and state.get("visible_response_user_key") == user
                and isinstance(visible, str) and visible.strip()):
            self.control.report("Gemini sta ancora elaborando. Leggo questa risposta senza inviare un altro messaggio.")
        return self.wait_for_reply("gemini", user)

    def run(self, task, lookup=None, reuse_gemini=False):
        self.preflight(allow_gemini_pending_draft=True)
        if lookup is not None:
            self.control.before_send()
            references = lookup(task)
            self.control.check()
            task = f"{task}\n\nPASSAGGI PERTINENTI DAL DOCUMENTO SELEZIONATO\n{excerpt(references, 2_600)}"
        participants = [channel for channel in self.urls if channel != "gemini"]
        if self.autonomous:
            result = self.autonomous_loop(task, reuse_gemini=reuse_gemini)
            if not participants:
                final_state = "completed_verified" if self.completion_verification == "verified" else "completed_unverified"
                self._checkpoint(final_state=final_state)
                return result
            reviews = []
            for channel in participants:
                self._checkpoint(review_states={**self.checkpoint_state["review_states"], channel: "in_progress"})
                review = self.exchange(
                    channel,
                    "Rivedi l'esito operativo rispetto all'incarico. Segnala solo errori verificabili, "
                    "correzioni concrete e risultati mancanti.\n\n"
                    f"INCARICO\n{task}\n\nESITO GEMINI\n{excerpt(result, 5_000)}",
                )
                self._checkpoint(review_states={**self.checkpoint_state["review_states"], channel: "received"})
                reviews.append(f"{RELAYS[channel].upper()}\n{excerpt(review, 2_600)}")
            self._checkpoint(review_states={**self.checkpoint_state["review_states"], "gemini_followup": "in_progress"})
            followup = self.exchange(
                "gemini",
                "Valuta le revisioni e, se richiedono una correzione concreta, eseguila con un blocco "
                "PONTE_ESEGUI. Se l'incarico resta completato e verificato, usa PONTE_COMPLETATO.\n\n"
                f"ESITO OPERATIVO\n{excerpt(result, 5_000)}\n\nREVISIONI\n"
                + "\n\n".join(reviews),
            )
            self._checkpoint(review_states={**self.checkpoint_state["review_states"], "gemini_followup": "received"})
            result = self.autonomous_loop(task, initial_response=followup)
            final_state = "completed_verified" if self.completion_verification == "verified" else "completed_unverified"
            self._checkpoint(final_state=final_state)
            return result
        if not participants:
            if reuse_gemini and lookup is None:
                state = self.read("gemini")
                user = state.get("user_key")
                visible = state.get("user_text")
                if (isinstance(user, str) and user and isinstance(visible, str)
                        and exact_visible_text(visible) == exact_visible_text(task)):
                    self.control.report("L'incarico è già presente in Gemini. Recupero la risposta dalla chat.")
                    return self.read_existing_gemini(state)
            return self.exchange("gemini", task)
        plan = self.exchange("gemini",
                             "Coordina questo incarico. Prepara una bozza breve e indica che cosa devono "
                             "verificare gli assistenti coinvolti.\n\nINCARICO\n" + task)
        replies = []
        for channel in participants:
            review = self.exchange(channel,
                                   "Rivedi questa bozza rispetto all'incarico. Indica errori, correzioni "
                                   "concrete e punti mancanti. Rispondi in massimo 3.000 caratteri.\n\n"
                                   f"INCARICO\n{task}\n\nBOZZA GEMINI\n{excerpt(plan, 2_800)}")
            self.control.report(f"Risposta raccolta da {RELAYS[channel]}.")
            replies.append(f"{RELAYS[channel].upper()}\n{excerpt(review, 2_600)}")
        joined = "\n\n".join(replies)
        return self.exchange("gemini",
                             "Concludi l'incarico discusso qui. Valuta i contributi ricevuti, incorpora le "
                             "correzioni pertinenti e consegna il risultato finale.\n\n"
                             f"CONTRIBUTI DEGLI ASSISTENTI\n{joined}")


def cdp_ready(port=9222):
    try:
        data = cdp_json(port, "/json/version")
        return isinstance(data, dict) and str(data.get("Browser", "")).startswith(("Chrome/", "HeadlessChrome/"))
    except (OSError, ValueError):
        return False


def open_browser(config):
    identity = ChromeSession(
        TOOLS, cdp_json, BridgeError
    ).ensure(config, launch=True)
    emit(
        "status",
        message=(
            f"Chrome del ponte: porta {identity['port']}; "
            f"profilo conservato: {identity['user_data_dir']}. "
            "Le schede gia' aperte sono state conservate."
        )
    )


def connect_assistants(config, control, identity, tabs):
    raw_urls = config.get("urls", {})
    if not isinstance(raw_urls, dict):
        raise BridgeError("Configurazione indirizzi non valida.")

    saved = load_connections()
    connected, failures = {}, {}
    for channel in RELAYS:
        control.check()
        available = [
            (port, tab) for port, tab in tabs
            if valid_url(channel, tab.get("url"))
        ]
        wanted = raw_urls.get(channel, "")
        if not valid_url(channel, wanted):
            wanted = saved.get(channel, "")

        try:
            if valid_url(channel, wanted):
                port, tab = find_connected_tab(channel, wanted, tabs)
            elif len(available) == 1:
                port, tab = available[0]
            elif not available:
                raise BridgeError(f"Nessuna scheda {RELAYS[channel]} aperta.")
            else:
                raise BridgeError(
                    f"Piu' schede {RELAYS[channel]} aperte. "
                    "Indicare la conversazione esatta."
                )

            route = {
                "cdp_port": port,
                "scheda": tab["id"],
                "browser_id": identity["browser_id"],
            }
            reader = Workflow(
                {channel: tab["url"]}, control, routes={channel: route}
            )
            state = reader.read(channel)
            if state.get("composer_count") != 1:
                raise BridgeError(
                    f"{RELAYS[channel]}: compositore non identificato univocamente."
                )

            connected[channel] = tab["url"]
            try:
                ready(channel, state)
                message = f"{RELAYS[channel]} collegato e pronto."
            except BridgeError as exc:
                message = f"{RELAYS[channel]} collegato, ma non pronto: {exc}"
            emit("status", message=message)
        except (BridgeError, OSError, ValueError) as exc:
            failures[channel] = str(exc)
            emit("status", message=f"{RELAYS[channel]}: {exc}")

    if connected:
        save_connections(connected, valid_url)
    emit(
        "connections",
        urls=connected,
        failures=failures,
        message="Verifica delle conversazioni completata.",
    )
    return 0 if len(connected) == len(RELAYS) else 1


def remember_gemini_chat(url):
    if not valid_url("gemini", url):
        raise BridgeError("Nuovo indirizzo Gemini non valido.")
    save_connections({"gemini": url}, valid_url)
    emit(
        "connections",
        urls={"gemini": url},
        message="Nuova conversazione Gemini collegata.",
    )


def main():
    global attempt_report
    sys.stdin.reconfigure(encoding="utf-8-sig")
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("settings", "run", "gemini", "recover", "connect", "diagnostics", "browser", "self-test"))
    args = parser.parse_args()
    if args.command == "settings":
        print(json.dumps(settings(), ensure_ascii=False))
        return 0
    if args.command == "self-test":
        import unittest
        suite = unittest.defaultTestLoader.discover(str(ROOT), pattern="test_*.py")
        return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1
    if args.command in ("gemini", "run", "recover"):
        try:
            stream = REPORT_PATH.open("a", encoding="utf-8")
        except OSError:
            emit("error", message="Il rapporto di prova non è scrivibile.")
            return 1
        with stream:
            attempt_report = AttemptReport(stream)
            if args.command == "recover":
                attempt_report.write("Inizio recupero in sola lettura")
            else:
                attempt_report.write(f"Inizio prova ({args.command})")
            if attempt_report.failed:
                attempt_report = None
                emit("error", message="Il rapporto di prova non è scrivibile.")
                return 1
            exit_code = 1
            try:
                exit_code = run_command(args)
            finally:
                attempt_report.write(f"Fine prova, codice {exit_code}")
                failed = attempt_report.failed
                attempt_report = None
                if failed:
                    emit("status", message="Scrittura del rapporto interrotta. Vedi Stato e diagnostica per l'esito.")
            return exit_code
    return run_command(args)


def run_command(args):
    workflow = None
    try:
        config = json.loads(sys.stdin.read(65_537))
        if not isinstance(config, dict):
            raise BridgeError("Parametri del flusso non validi.")
        job_metadata = {}
        workspace = ROOT
        if args.command == "run":
            raw_task = config.get("task")
            if not isinstance(raw_task, str) or not raw_task.strip():
                raise BridgeError("Scrivi un incarico prima di avviare il ciclo autonomo.")
            config["task"], job_metadata = parse_ponte_job(raw_task)
            workspace = job_metadata.get("workspace", ROOT)
            if job_metadata.get("job_id"):
                emit("status", message=f"Incarico Ponte {job_metadata['job_id']} caricato; workspace verificato.")
        if attempt_report is not None and args.command == "gemini" and config.get("task") == PROBE_PROMPT:
            attempt_report.verify_marker = True
            attempt_report.write(f"Test {PROBE_REPLY} riconosciuto")
        if args.command == "browser":
            open_browser(config)
            return 0
        control = Control(config.get("control_dir"), lambda message: emit("status", message=message))
        identity = ChromeSession(
            TOOLS, cdp_json, BridgeError
        ).ensure(config, launch=False)
        tabs = open_tabs((identity["port"],))
        if args.command == "connect":
            return connect_assistants(config, control, identity, tabs)
        if args.command in ("gemini", "recover"):
            config["participants"] = []
        urls = active_channels(config, args.command in ("run", "gemini"))
        routes = {}
        failures = {}
        for channel, url in urls.items():
            try:
                port, tab = find_connected_tab(channel, url, tabs)
                routes[channel] = {
                    "cdp_port": port,
                    "scheda": tab["id"],
                    "browser_id": identity["browser_id"]
                }
                urls[channel] = tab["url"]
                if attempt_report is not None and channel == "gemini":
                    attempt_report.write(f"Gemini collegato alla porta locale {port}")
            except BridgeError as exc:
                if args.command != "diagnostics":
                    raise
                failures[channel] = str(exc)
        timeout = config.get("timeout_seconds")
        if timeout is not None and (not isinstance(timeout, int) or isinstance(timeout, bool)
                                    or not 20 <= timeout <= 180):
            raise BridgeError("Il limite facoltativo di attesa deve essere tra 20 e 180 secondi.")
        workflow = Workflow(urls, control, timeout=timeout, routes=routes,
                            autonomous=args.command == "run", workspace=workspace, job_metadata=job_metadata,
                            reminder_interval=config.get("reminder_interval_seconds", 0),
                            new_chat=remember_gemini_chat)
        if args.command == "recover":
            result = workflow.recover_gemini()
            emit("result", text=result, partial=workflow.partial_reply, stable=workflow.stable_reply)
            return 0
        if args.command == "diagnostics":
            failed = False
            for channel in urls:
                try:
                    if channel in failures:
                        raise BridgeError(failures[channel])
                    workflow.ready_state(channel)
                    emit("status", message=f"{RELAYS[channel]} pronto per una richiesta.")
                except Stopped:
                    raise
                except BridgeError as exc:
                    failed = True
                    emit("status", message=str(exc))
            try:
                from riferimenti_hf import diagnostics_local

                hf_status = diagnostics_local()
                for role, status in hf_status.items():
                    if status.get("configured"):
                        emit(
                            "status",
                            message=(
                                f"Hugging Face {role}: configurazione locale verificata; "
                                "endpoint remoto non interrogato."
                            ),
                        )
                    else:
                        emit(
                            "status",
                            message=f"Hugging Face {role}: {status.get('message', 'non configurato')}",
                        )
            except (OSError, RuntimeError, ValueError) as exc:
                emit("status", message=f"Diagnostica Hugging Face non disponibile: {exc}")
                failed = True
            emit("status", message="Diagnostica completata." if not failed else "Diagnostica completata con collegamenti da verificare.")
            return 1 if failed else 0
        lookup = reference_lookup(config, control)
        with run_slot():
            try:
                result = workflow.run(
                    config["task"].strip(),
                    lookup,
                    reuse_gemini=len(urls) == 1
                )
                emit(
                    "result",
                    text=result,
                    partial=workflow.partial_reply,
                    stable=workflow.stable_reply
                )
            finally:
                if workflow.powershell is not None:
                    workflow.powershell.close()
        return 0
    except (BridgeError, OSError, ValueError) as exc:
        if workflow is not None and workflow.checkpoint_path is not None:
            try:
                workflow._checkpoint(final_state="interrupted")
            except OSError:
                pass
        emit("error", message=str(exc))
        return 2 if isinstance(exc, Stopped) else 1


if __name__ == "__main__":
    raise SystemExit(main())



