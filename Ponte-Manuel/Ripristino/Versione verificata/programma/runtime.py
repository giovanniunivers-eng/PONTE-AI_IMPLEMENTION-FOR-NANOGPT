"""Ponte locale di Manuel. Python 3.11+, Windows, libreria standard."""
import argparse
import concurrent.futures
import contextlib
import hashlib
import json
import msvcrt
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import uuid
import winreg
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent
SETTINGS = HERE / "impostazioni.json"
LIVE = HERE / "stato-locale"
PS = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
NO_WINDOW = subprocess.CREATE_NO_WINDOW
PROVIDERS = {
    "huggingface": ("https://router.huggingface.co/v1", "HF_TOKEN"),
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
}
RELAYS = {"gemini": "relay_gemini.cjs", "venice": "relay_venice.cjs", "chatgpt": "relay_chatgpt.cjs"}
NUDGE = "PROCEDIAMO FINO ALLA FINE"
SITES = {"gemini": "https://gemini.google.com/app", "venice": "https://openrouter.ai/chat",
         "chatgpt": "https://chatgpt.com/", "huggingface": "https://endpoints.huggingface.co/"}


def provider_page(name, url):
    u = urlsplit(url)
    return u.scheme == "https" and u.netloc == urlsplit(SITES[name]).netloc


def conversation(name, url):
    if not provider_page(name, url):
        return False
    u = urlsplit(url)
    if name == "chatgpt":
        return bool(re.fullmatch(r"/(?:g/g-[\w-]+/)?c/[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}/?", u.path, re.I))
    if name == "gemini":
        return bool(re.fullmatch(r"/(?:u/\d+/)?app/[\w-]+", u.path))
    if name == "venice":
        rooms = parse_qs(u.query).get("room", [])
        return u.path == "/chat" and len(rooms) == 1 and bool(re.fullmatch(r"orc-[\w-]+", rooms[0]))
    return True


def binding_path(name):
    return LIVE / ("scheda-" + name + ".json")


def bind(name, enable):
    path = binding_path(name)
    if not enable:
        with mutex("invio-" + name) as held:
            if not held:
                raise ValueError("Invio in corso. Riprova fra pochi secondi.")
            record(path, {"abilitato": False})
            record(LIVE / ("attesa-" + name + ".json"), {"stato": "scollegato"})
        record(LIVE / "ricollega.json", {"id": uuid.uuid4().hex})
        print("Servizio scollegato:", name)
        return
    tabs = [t for t in chrome_api("/json/list") if t.get("type") == "page" and provider_page(name, t["url"])]
    if not tabs:
        start = read(SETTINGS)["pannello_hf"] if name == "huggingface" else SITES[name]
        selected = chrome_api("/json/new?" + quote(start, safe=""), "PUT")
    elif len(tabs) == 1:
        selected = tabs[0]
    else:
        for i, tab in enumerate(tabs, 1):
            print(f"{i}. {tab.get('title', name)}   {tab['url']}")
        choice = input("Numero della scheda da collegare (Invio annulla): ").strip()
        if not choice:
            return
        if not choice.isdecimal() or not 1 <= int(choice) <= len(tabs):
            raise ValueError("Selezione fuori elenco")
        selected = tabs[int(choice) - 1]
    with mutex("invio-" + name) as held:
        if not held:
            raise ValueError("Invio in corso, riprova fra pochi secondi.")
        record(path, {"abilitato": True, "scheda": selected["id"], "url": selected["url"]})
        record(LIVE / ("attesa-" + name + ".json"), {"stato": "nuovo collegamento"})
    record(LIVE / "ricollega.json", {"id": uuid.uuid4().hex})
    print("Scheda collegata:", selected.get("title", name))


def refresh_bindings(tabs):
    for name in SITES:
        path = binding_path(name)
        with mutex("invio-" + name) as held:
            if not held:
                continue
            saved = optional(path)
            if not saved.get("abilitato"):
                continue
            pages = [t for t in tabs if t.get("type") == "page"]
            tab = next((t for t in pages if t["id"] == saved.get("scheda")), None)
            if tab is None:
                matches = [t for t in pages if same_page(name, t["url"], saved["url"])]
                tab = matches[0] if len(matches) == 1 else None
            if tab is None:
                continue
            url = tab["url"]
            if not provider_page(name, url):
                record(path, {"abilitato": False})
            elif (url, tab["id"]) != (saved["url"], saved.get("scheda")):
                record(path, {"abilitato": True, "url": url, "scheda": tab["id"]})
                record(LIVE / ("attesa-" + name + ".json"), {"stato": "nuovo collegamento"})


def schema():
    return (HERE / "Comandi per gli assistenti.txt").read_text("utf-8-sig").strip()


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def record(path, data):
    path.parent.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8", delete=False) as f:
        tmp = Path(f.name)
        try:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write("\n")
        except Exception:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        for attempt in range(10):
            try:
                tmp.replace(path)
                break
            except PermissionError:
                if attempt == 9:
                    raise
                time.sleep(.05)
    finally:
        tmp.unlink(missing_ok=True)


def optional(path):
    try:
        return read(path)
    except FileNotFoundError:
        return {}


@contextlib.contextmanager
def mutex(name):
    LIVE.mkdir(exist_ok=True)
    with (LIVE / (name + ".lock")).open("a+b") as fd:
        if fd.tell() == 0:
            fd.write(b"1")
            fd.flush()
        fd.seek(0)
        try:
            msvcrt.locking(fd.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            yield False
        else:
            try:
                yield True
            finally:
                fd.seek(0)
                msvcrt.locking(fd.fileno(), msvcrt.LK_UNLCK, 1)


def running():
    with mutex("runtime") as acquired:
        return not acquired


def model_config(settings):
    name = settings["profilo"]
    profile = settings["profili"][name]
    kind = profile["tipo"]
    file_data = {}
    if "file_modello" in profile:
        filename = profile["file_modello"]
        if not re.fullmatch(r"[\w-]+\.config\.toml", filename):
            raise ValueError("File modello non valido")
        path = Path.home() / ".openinterpreter" / filename
        file_data = tomllib.loads(path.read_text("utf-8-sig"))
    if kind == "da_profilo":
        kind = file_data["model_provider"]
    if kind in PROVIDERS:
        base, key = PROVIDERS[kind]
    elif kind == "endpoint_hf":
        base, key = profile["base_url"].rstrip("/"), "HF_TOKEN"
        u = urlsplit(base)
        if (u.scheme != "https" or not (u.hostname or "").endswith(".endpoints.huggingface.cloud")
                or u.username or u.password or u.port or u.path != "/v1" or u.query or u.fragment):
            raise ValueError("URL endpoint chat HF non valida: usare https://...endpoints.huggingface.cloud/v1")
    elif kind == "locale":
        base, key = profile["base_url"].rstrip("/"), None
        u = urlsplit(base)
        if (u.hostname not in ("127.0.0.1", "::1", "localhost") or u.scheme not in ("http", "https")
                or u.username or u.password or u.path != "/v1" or u.query or u.fragment):
            raise ValueError("Il provider locale richiede un indirizzo loopback con percorso /v1")
    else:
        raise ValueError("Tipo di provider sconosciuto: " + kind)
    model = profile.get("modello", file_data.get("model"))
    if not isinstance(model, str) or not model.strip():
        raise ValueError("ID modello mancante")
    return name, model, base, key


def user_key(variable):
    if not variable:
        return None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as env:
            value, _ = winreg.QueryValueEx(env, variable)
            if isinstance(value, str) and value.strip():
                return value.strip()
    except OSError:
        pass
    return os.environ.get(variable)


def urls(settings, bridge):
    channels = bridge["channels"]
    tabs = {"gemini": channels["gemini"]["url"], "venice": channels["openrouter"]["url"],
            "huggingface": settings["pannello_hf"]}
    if settings.get("chatgpt"):
        tabs["chatgpt"] = settings["chatgpt"]
    for name in SITES:
        binding = optional(binding_path(name))
        if binding and not binding.get("abilitato"):
            tabs.pop(name, None)
        elif binding:
            if not provider_page(name, binding["url"]):
                raise ValueError("Indirizzo estraneo al servizio " + name)
            tabs[name] = binding["url"]
    for name, url in tabs.items():
        u = urlsplit(url)
        host = {"gemini": "gemini.google.com", "venice": "openrouter.ai", "chatgpt": "chatgpt.com",
                "huggingface": "endpoints.huggingface.co"}[name]
        if u.scheme != "https" or u.netloc != host:
            raise ValueError("URL non valida per " + name)
        if optional(binding_path(name)):
            continue  # Anche una scheda iniziale puo attendere la scelta di una chat.
        if name == "gemini" and not re.fullmatch(r"/(?:u/\d+/)?app/[A-Za-z0-9_-]+", u.path):
            raise ValueError("Specificare la conversazione Gemini")
        if name == "chatgpt" and not re.fullmatch(r"/(?:g/g-[\w-]+/)?c/[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}/?", u.path, re.I):
            raise ValueError("Specificare la conversazione ChatGPT")
        if name == "venice" and not (u.path == "/chat" and len(parse_qs(u.query).get("room", [])) == 1
                                      and re.fullmatch(r"orc-[\w-]+", parse_qs(u.query)["room"][0])):
            raise ValueError("Specificare la stanza OpenRouter")
    if bridge["cdp"].rstrip("/") != "http://127.0.0.1:9222":
        raise ValueError("I relay installati richiedono Chrome su 127.0.0.1:9222")
    return tabs


def same_page(name, current, wanted):
    a, b = urlsplit(current), urlsplit(wanted)
    if a.scheme != b.scheme or a.netloc != b.netloc:
        return False
    if name == "venice":
        return a.path == b.path and parse_qs(a.query).get("room") == parse_qs(b.query).get("room")
    if name == "gemini":
        return re.sub(r"^/u/\d+/", "/", a.path) == re.sub(r"^/u/\d+/", "/", b.path)
    return a.path.rstrip("/") == b.path.rstrip("/")


def chrome_api(path, method="GET"):
    request = Request("http://127.0.0.1:9222" + path, method=method)
    with urlopen(request, timeout=4) as response:
        return json.load(response)


def connect_tabs(bridge, wanted, opened, explicit):
    if not wanted:
        return {}
    try:
        tabs = chrome_api("/json/list")
    except OSError:
        if time.monotonic() - opened.get("_chrome", -10000) < 90:
            raise RuntimeError("Chrome in avvio o porta 9222 indisponibile")
        opened["_chrome"] = time.monotonic()
        subprocess.Popen([bridge["chrome"], "--remote-debugging-port=9222", "--remote-debugging-address=127.0.0.1",
                          "--user-data-dir=" + bridge["user_data_dir"], "--profile-directory=" + bridge["profile"],
                          "--no-first-run", "--no-default-browser-check", next(iter(wanted.values()), "about:blank")],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(30):
            time.sleep(.5)
            try:
                tabs = chrome_api("/json/list")
                break
            except OSError:
                pass
        else:
            raise RuntimeError("Chrome aperto ma porta locale 9222 indisponibile. Controllare il profilo Chrome.")
    states = {}
    for name, url in wanted.items():
        matches = [t for t in tabs if t.get("type") == "page" and same_page(name,t["url"],url)]
        selected_id = optional(binding_path(name)).get("scheda")
        count = 1 if selected_id and any(t.get("id") == selected_id for t in matches) else len(matches)
        if count:
            states[name] = "aperta" if count == 1 else "scheda duplicata"
            opened[url] = 0  # Previously connected, reopen promptly after closure.
        elif explicit or url not in opened or (name != "huggingface" and time.monotonic() - opened[url] >= 300):
            opened[url] = time.monotonic()
            chrome_api("/json/new?" + quote(url, safe=""), "PUT")
            states[name] = "apertura richiesta"
        else:
            states[name] = "verificare accesso nel browser" if name != "huggingface" else "pannello chiuso"
    return states


def relay(channel, url, op="read", **args):
    node = shutil.which("node.exe")
    if not node:
        raise ValueError("Node.js non trovato per leggere la chat")
    saved = optional(binding_path(channel))
    if saved and (not saved.get("abilitato") or saved.get("url") != url):
        raise ValueError("La selezione della scheda e cambiata")
    packet = json.dumps(dict(op=op, url=url, scheda=saved.get("scheda"), **args), ensure_ascii=False)
    result = subprocess.run([node, str(HERE / RELAYS[channel])], input=packet + "\n", capture_output=True,
                            encoding="utf-8", timeout=42, creationflags=NO_WINDOW)
    if result.returncode or not result.stdout.strip():
        raise RuntimeError("Il relay " + channel + " non ha risposto")
    data = json.loads(result.stdout.strip())
    if not data.get("ok"):
        raise RuntimeError(str(data.get("error", "Errore relay"))[:250])
    return data["result"]


def read_channel(name, url):
    try:
        r = relay(name, url)
        if r.get("count", 0):
            return ("in risposta" if r.get("busy") else "chat letta"), r
        return "scheda trovata, conversazione da verificare", None
    except Exception as e:
        return str(e)[:250], None


def live_owner():
    state = optional(TOOLS / "stato" / "ponte.json")
    if state.get("pid") and time.time() - state.get("heartbeat", 0) < 20:
        if state.get("mode") == "attivo":
            return {"openrouter": "venice", "gemini": "gemini"}.get(state.get("coordinator"))
    return None


def incoming_action(text):
    match = re.fullmatch(r"PONTE (STATO|SCHEMA|RIPARA|APP|AI|GEMINI|VENICE|CHATGPT)(?:\s+(.+))?", text.strip(),
                         re.IGNORECASE | re.DOTALL)
    if not match:
        return None
    action, body = match[1].upper(), (match[2] or "").strip()
    if action == "APP" and body.lower() not in {"github","github-copilot","abacus","aiwith"}:
        return None
    if action in {"STATO", "SCHEMA", "RIPARA"} and body or action not in {"STATO", "SCHEMA", "RIPARA"} and not 1 <= len(body) <= 16000:
        return None
    return action, body


def on_turn(name, wanted, settings, snap, baseline=False):
    # Baseline the first observation of each room. Claim before network I/O so a
    # crash or an ambiguous delivery can never resubmit a paid request.
    checkpoint = LIVE / ("turno-" + name + ".json")
    saved = optional(checkpoint)
    key = snap.get("user_key")
    if not key or (saved.get("url") == wanted[name] and saved.get("key") == key):
        return
    entry = {"url": wanted[name], "key": key}
    action = incoming_action(snap.get("user_text", "")) if not snap.get("user_is_bridge") else None
    if baseline or saved.get("url") != wanted[name] or not action:
        if saved.get("url") == wanted[name] and "esito" in saved:
            entry["esito"] = saved["esito"]
        record(checkpoint, entry)
        return
    if snap.get("busy") or snap.get("response_user_key") != key:
        return
    cmd, body = action
    dest = cmd.lower() if cmd.lower() in RELAYS else name
    if dest not in wanted or live_owner() in (name, dest):
        return
    target = snap if dest == name else relay(dest, wanted[dest])
    if target.get("busy"):
        return
    record(checkpoint, dict(entry, esito="consegna da verificare"))
    try:
        if cmd == "AI":
            reply = ask(settings, body)
        elif cmd == "SCHEMA":
            reply = schema()
        elif cmd == "APP":
            app = body.lower()
            if not (LIVE / ("app-" + app + ".on")).is_file():
                reply = "Applicazione scollegata. Per abilitarla usa il suo pulsante Attiva sul PC."
            else:
                result = subprocess.run([str(PS), "-NoProfile", "-ExecutionPolicy", "RemoteSigned",
                                         "-File", str(HERE / "Assistenza.ps1"), "app-apri", app],
                                        timeout=12, capture_output=True, creationflags=NO_WINDOW)
                reply = "Apertura richiesta per " + app if not result.returncode else "Apertura fallita. Controlla il collegamento sul Desktop."
        elif cmd == "RIPARA":
            record(LIVE / "ricollega.json", {"id": uuid.uuid4().hex, "origine": name})
            reply = "Controllo dei collegamenti richiesto. Il risultato compare in Mostra stato del ponte."
        elif cmd == "STATO":
            profile, model, _, _ = model_config(settings)
            reply = "Runtime personale attivo. Profilo " + profile + ", modello " + model + "."
        else:
            reply = schema() + "\n\nRichiesta dalla chat " + name + ":\n" + body
        before = relay(dest, wanted[dest])
        if before["user_key"] != target["user_key"] or before.get("busy") or live_owner() in (name, dest):
            raise ValueError("Conversazione cambiata durante la richiesta. Invio sospeso.")
        with mutex("invio-" + dest) as held:
            if not held or urls(read(SETTINGS), read(TOOLS / "ponte-locale.json")).get(dest) != wanted[dest]:
                raise ValueError("Destinazione occupata o cambiata.")
            message = "PONTE_RISPOSTA\n" + reply
            if cmd.lower() in RELAYS:
                remembered_send(dest, wanted[dest], message, before, 60)
            else:
                result = relay(dest, wanted[dest], "send", text=message, baseline=before["key"])
                if not result.get("sent"):
                    raise ValueError("Consegna non confermata")
        record(checkpoint, dict(entry, esito="consegnato", destinazione=dest))
    except Exception as error:
        record(checkpoint, dict(entry, esito="da verificare", errore=str(error)[:200]))


def legacy_state():
    try:
        s = optional(TOOLS / "stato" / "ponte.json")
        if s.get("pid") and time.time() - s.get("heartbeat", 0) < 20:
            return str(s.get("mode")) + " / " + str(s.get("phase"))
    except (OSError, ValueError, TypeError):
        pass
    return "inattivo"


def remembered_send(name, url, message, snap, interval, count=0, periodic=False):
    path = LIVE / ("attesa-" + name + ".json")
    digest = hashlib.sha256(" ".join(message.split()).encode()).hexdigest()
    record(path, {"stato": "consegna da verificare", "url":url, "prima":snap.get("user_key"),
                  "impronta":digest, "baseline":snap["key"], "inviato":time.time(),
                  "intervallo":interval, "numero":count})
    result = relay(name, url, "send", text=message, baseline=snap["key"],
                   previous_user=snap.get("user_key"), periodic=periodic)
    if not result.get("sent") or result.get("duplicate"):
        raise ValueError("Invio gia presente o non confermato. Controllare la chat.")
    after = relay(name, url)
    norm = lambda s: " ".join(s.split())
    if norm(after["user_text"]) != norm(message):
        raise ValueError("La chat e cambiata durante la conferma")
    sent_at = time.time()
    record(path, {"stato": "attesa", "url": url, "user_key": after["user_key"], "inviato": sent_at,
                  "baseline": result["baseline"], "prossimo": sent_at + interval, "numero": count})


def check_reminder(name, now):
    path = LIVE / ("attesa-" + name + ".json")
    if not path.exists():
        return
    with mutex("invio-" + name) as acquired:
        if not acquired:
            return
        pending = optional(path)
        if pending.get("stato") == "consegna da verificare" and pending.get("impronta") and pending.get("prima"):
            if now < pending.get("ricontrollo",pending["inviato"]+60):
                return
            url = urls(read(SETTINGS), read(TOOLS / "ponte-locale.json")).get(name)
            if url != pending["url"] or live_owner() == name:
                return
            record(path, dict(pending,ricontrollo=now+60))
            observed = relay(name,url)
            digest = hashlib.sha256(" ".join(observed.get("user_text","").split()).encode()).hexdigest()
            if digest == pending["impronta"] and observed.get("user_key") and observed["user_key"] != pending["prima"]:
                answered = observed.get("response_user_key") == observed["user_key"] and observed.get("text") and not observed.get("busy")
                record(path,dict(pending,stato="risposta ricevuta" if answered else "attesa",
                                 user_key=observed["user_key"],prossimo=now+pending["intervallo"]))
            return
        if pending.get("stato") != "attesa" or now < pending["prossimo"]:
            return
        url = urls(read(SETTINGS), read(TOOLS / "ponte-locale.json")).get(name)
        if pending["url"] != url or live_owner() == name:
            record(path, {"stato": "sospeso per cambio canale o incarico"})
            return
        snap = relay(name, url)
        if snap["user_key"] != pending["user_key"] or (snap["key"] != pending["baseline"] and snap.get("text")):
            record(path, {"stato": "risposta ricevuta o conversazione proseguita", "inviato": pending.get("inviato", now)})
        elif snap.get("busy") or snap.get("draft"):
            record(path, dict(pending, prossimo=now + 5))
        else:
            n = pending["numero"] + 1
            msg = NUDGE if name == "gemini" or n == 1 else f"PONTE_SOLLECITO {n} - {NUDGE}"
            remembered_send(name, url, msg, snap, 50, n, periodic=name == "gemini")


def pulse_gemini(now):
    settings = read(SETTINGS)
    if not settings.get("gemini_ogni_minuto") or live_owner() == "gemini":
        return
    with mutex("invio-gemini") as held:
        if not held:
            return
        pending = optional(LIVE / "attesa-gemini.json")
        if pending.get("stato") in ("attesa", "consegna da verificare", "annullato"):
            return
        url = urls(settings, read(TOOLS / "ponte-locale.json")).get("gemini")
        if not url or not conversation("gemini", url):
            return
        snap = relay("gemini", url)
        if not snap.get("count") or snap.get("busy") or snap.get("draft") or snap.get("user_key") != snap.get("response_user_key"):
            return
        if incoming_action(snap.get("user_text", "")) and optional(LIVE / "turno-gemini.json").get("key") != snap.get("user_key"):
            return
        remembered_send("gemini", url, NUDGE, snap, 60, periodic=True)


def timer(name, stop):
    due_pulse = time.time() + 60
    while not stop.wait(1):
        try:
            now = time.time()
            check_reminder(name, now)
            if name == "gemini" and now >= due_pulse:
                state = optional(LIVE / "attesa-gemini.json")
                due_pulse = max(now + 4, state.get("inviato", 0) + 60)
                if now >= state.get("inviato", 0) + 60 and state.get("stato") != "attesa":
                    pulse_gemini(now)
        except Exception as error:
            record(LIVE / ("timer-" + name + ".json"), {"errore":str(error)[:200], "ora":time.time()})
            stop.wait(10)


def cycle(opened, explicit, jobs=None, baselines=None):
    settings, bridge = read(SETTINGS), read(TOOLS / "ponte-locale.json")
    if any(binding_path(n).exists() for n in SITES):
        try:
            refresh_bindings(chrome_api("/json/list"))
        except OSError:
            pass
    wanted = urls(settings, bridge)
    states = connect_tabs(bridge, wanted, opened, explicit)
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        for name in RELAYS.keys() & wanted.keys():
            if not conversation(name, wanted[name]):
                states[name] = "scheda collegata, apri una conversazione"
        probes = {n: pool.submit(read_channel, n, wanted[n]) for n in RELAYS if n in wanted and
                  states[n] != "scheda duplicata" and conversation(n, wanted[n])}
        snapshots = {}
        for name, job in probes.items():
            states[name], snapshots[name] = job.result()
    for name, snap in snapshots.items():
        if snap:
            if jobs is None:
                on_turn(name, wanted, settings, snap)
            elif name not in jobs or not jobs[name].is_alive():
                initial = (name, wanted[name]) not in baselines
                baselines.add((name, wanted[name]))
                jobs[name] = threading.Thread(target=on_turn, args=(name, wanted, settings, snap, initial), daemon=True)
                jobs[name].start()
    profile, model, base, key = model_config(settings)
    return dict(canali=states, profilo=profile, modello=model, api=base,
                credenziale="configurata" if not key or user_key(key) else "manca " + key,
                esecutore_precedente=legacy_state())


def serve():
    with mutex("runtime") as acquired:
        if not acquired:
            return
        opened = {}
        jobs, baselines = {}, set()
        stop = threading.Event()
        for name in RELAYS:
            # A cold start restores the connections. A stale request cannot
            # authorize fresh paid reminders across a shutdown.
            with mutex("invio-" + name) as held:
                pending_path = LIVE / ("attesa-" + name + ".json")
                if held and optional(pending_path).get("stato") == "attesa":
                    record(pending_path, {"stato": "sospeso al riavvio"})
            threading.Thread(target=timer, args=(name, stop), daemon=True).start()
        previous = None
        due = 0
        while True:
            command = optional(LIVE / "comando.json")
            if command.get("azione") == "ferma":
                stop.set()
                return
            now = time.monotonic()
            trigger = (command, optional(LIVE / "ricollega.json"))
            if previous != trigger or now >= due:
                try:
                    data = cycle(opened, previous != trigger, jobs, baselines)
                except Exception as e:
                    data = {"errore": str(e)[:350]}
                record(LIVE / "stato.json", dict(data, pid=os.getpid(), controllo=time.time(), richiesta=command.get("id")))
                previous = trigger
                due = now + 60
            time.sleep(1)


def status():
    state = optional(LIVE / "stato.json")
    fresh = running() and time.time() - state.get("controllo", 0) < 130
    state["scambi"] = {n: optional(LIVE / ("turno-" + n + ".json")).get("esito") for n in RELAYS}
    state["solleciti"] = {n: optional(LIVE / ("attesa-" + n + ".json")).get("stato") for n in RELAYS}
    print(json.dumps(dict(state, runtime="attivo" if fresh else "fermo o controllo scaduto"),
                     ensure_ascii=False, indent=2))
    return 0 if (fresh and "errore" not in state and state.get("credenziale") == "configurata"
                 and all(state.get("canali", {}).get(n) in ("chat letta", "in risposta")
                         for n in urls(read(SETTINGS), read(TOOLS / "ponte-locale.json")) if n in RELAYS)) else 2


def launch():
    with mutex("avvio") as first:
        if not first:
            print("Avvio gia in corso.")
            return 0
        request = uuid.uuid4().hex
        record(LIVE / "comando.json", {"azione": "avvia", "id": request})
        if not running():
            subprocess.Popen([str(PS), "-NoProfile", "-ExecutionPolicy", "RemoteSigned",
                              "-File", str(HERE / "Ponte.ps1"), "servizio"],
                             cwd=HERE, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        until = time.monotonic() + 115
        while time.monotonic() < until:
            if optional(LIVE / "stato.json").get("richiesta") == request:
                return status()
            time.sleep(.4)
        raise RuntimeError("Tempo di avvio scaduto. Consultare stato.")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def ask(settings, message):
    _, model, base, key = model_config(settings)
    token = user_key(key)
    if key and not token:
        raise ValueError("Manca la variabile " + key)
    payload = json.dumps({"model": model, "messages": [{"role": "system", "content": schema()},
                                                      {"role": "user", "content": message}]}).encode()
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = Request(base + "/chat/completions", data=payload, headers=headers)
    with build_opener(NoRedirect()).open(request, timeout=120) as response:
        data = json.load(response)
    answer = data["choices"][0]["message"]["content"]
    if not isinstance(answer, str) or not answer.strip():
        raise ValueError("Risposta vuota dal provider")
    return answer


def text_input(filename):
    content = sys.stdin.read() if filename == "-" else Path(filename).read_text("utf-8-sig")
    if not content.strip() or len(content) > 16000:
        raise ValueError("Usare un testo da 1 a 16000 caratteri")
    return content.strip()


def main():
    parser = argparse.ArgumentParser(description="Ponte Manuel")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("avvia", "accesso", "servizio", "stato", "ferma", "auto-on", "auto-off", "configura", "profili", "ciclo-on", "ciclo-off"):
        sub.add_parser(name)
    for name in ("collega", "scollega"):
        sub.add_parser(name).add_argument("canale",choices=SITES)
    sub.add_parser("profilo").add_argument("nome")
    for name in ("leggi", "invia", "incarico", "annulla", "schema"):
        p = sub.add_parser(name)
        p.add_argument("canale", choices=RELAYS)
        if name in ("invia", "incarico"):
            p.add_argument("file")
    sub.add_parser("chiedi").add_argument("file")
    local_script = sub.add_parser("esegui", help="Avvia da questo PC un proprio file .py o .ps1")
    local_script.add_argument("file")
    local_script.add_argument("argomenti", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.cmd in ("collega", "scollega"):
        bind(args.canale, args.cmd == "collega")
    elif args.cmd in ("ciclo-on", "ciclo-off"):
        settings = read(SETTINGS)
        settings["gemini_ogni_minuto"] = args.cmd == "ciclo-on"
        record(SETTINGS, settings)
        with mutex("invio-gemini") as held:
            if not held:
                raise ValueError("Invio in corso. Riprova fra pochi secondi.")
            record(LIVE / "attesa-gemini.json", {"stato": "ciclo abilitato" if settings["gemini_ogni_minuto"] else "annullato"})
        print("Ciclo Gemini", "abilitato" if settings["gemini_ogni_minuto"] else "disabilitato")
    elif args.cmd == "servizio":
        serve()
    elif args.cmd in ("accesso", "avvia"):
        return launch()
    elif args.cmd == "stato":
        return status()
    elif args.cmd == "ferma":
        with mutex("avvio") as acquired:
            if not acquired:
                raise ValueError("Avvio gia in corso. Riprova tra poco.")
            record(LIVE / "comando.json", {"azione": "ferma"})
            for _ in range(65):
                if not running():
                    print("Runtime Ponte Manuel fermo.")
                    return
                time.sleep(1)
            raise RuntimeError("Arresto richiesto, controllo in corso.")
    elif args.cmd in ("auto-on", "auto-off"):
        return subprocess.call([str(PS), "-NoProfile", "-ExecutionPolicy", "RemoteSigned", "-File",
                                str(HERE / "Accesso.ps1"), args.cmd])
    elif args.cmd == "configura":
        subprocess.Popen(["notepad.exe", str(SETTINGS)])
    elif args.cmd == "esegui":
        path = Path(args.file).resolve(strict=True)
        if not path.is_file():
            raise ValueError("Selezionare un file di progetto")
        if path.suffix.lower() == ".py":
            cmd = [sys.executable, "-B", "-X", "utf8", str(path)]
        elif path.suffix.lower() == ".ps1":
            cmd = [str(PS), "-NoProfile", "-ExecutionPolicy", "RemoteSigned", "-File", str(path)]
        else:
            raise ValueError("Formati eseguibili dal pannello: .py e .ps1")
        return subprocess.call(cmd + args.argomenti, cwd=path.parent)
    else:
        settings = read(SETTINGS)
        if args.cmd == "profili":
            print("Attivo:", settings["profilo"], "\nDisponibili:", ", ".join(settings["profili"]))
        elif args.cmd == "profilo":
            if args.nome not in settings["profili"]:
                raise ValueError("Profilo sconosciuto. Usare profili.")
            settings["profilo"] = args.nome
            model_config(settings)
            record(SETTINGS, settings)
            print("Profilo attivo:", args.nome)
        elif args.cmd == "chiedi":
            print(ask(settings, text_input(args.file)))
        elif args.cmd == "annulla":
            with mutex("invio-" + args.canale) as held:
                if not held:
                    raise ValueError("Invio in corso. Riprovare tra poco.")
                record(LIVE / ("attesa-" + args.canale + ".json"), {"stato": "annullato"})
                print("Solleciti annullati")
        else:
            if args.cmd in ("invia", "incarico") and live_owner() == args.canale:
                raise ValueError("Il ponte precedente sta lavorando in questa chat. Attendere la fine dell'incarico.")
            url = urls(settings, read(TOOLS / "ponte-locale.json")).get(args.canale)
            if not url or not conversation(args.canale, url):
                raise ValueError("Scegli una conversazione con Collega nella cartella Servizi.")
            snap = relay(args.canale, url)
            if args.cmd == "leggi":
                print(snap["text"] or "Nessuna risposta leggibile")
            elif args.cmd == "schema":
                with mutex("invio-" + args.canale) as held:
                    if not held or live_owner() == args.canale or snap.get("busy") or snap.get("draft"):
                        raise ValueError("Conversazione occupata. Riprova quando la risposta e terminata.")
                    message = "PONTE_SCHEMA\n" + schema()
                    result = relay(args.canale, url, "send", text=message, baseline=snap["key"])
                    if not result.get("sent"):
                        raise ValueError("Schema da verificare nella chat.")
                    print("Schema presente nella conversazione.")
            elif args.cmd in ("incarico","invia"):
                with mutex("invio-" + args.canale) as held:
                    if not held or not running() or live_owner() == args.canale or snap.get("busy"):
                        raise ValueError("Incarico indisponibile: controllare runtime e disponibilita del canale")
                    remembered_send(args.canale, url, text_input(args.file), snap, 60)
                    print("Incarico inviato. Primo controllo a 60 secondi.")


if __name__ == "__main__":
    try:
        sys.exit(main() or 0)
    except HTTPError as e:
        sys.exit("Errore HTTP " + str(e.code))
    except (OSError, ValueError, RuntimeError, KeyError, IndexError, TypeError, subprocess.SubprocessError) as e:
        sys.exit("Ponte: " + str(e))
