"""Ricerca di passaggi testuali tramite il wrapper Hugging Face di Interpreter."""

import base64
import json
import math
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import unicodedata
from urllib.parse import urlsplit


TEXT_ENDPOINT = "https://6b03167fbe865bdfb512b515.endpoints.huggingface.cloud"
MODES = {
    "text": ("embedding", "qwen3-embedding-0-6b-gguf-yll", "Qwen/Qwen3-Embedding-0.6B-GGUF", 1024),
    "multimodal": ("multimodal", "oi-embeddinggemma-2", "google/embeddinggemma-2", 768),
}
MAX_TEXT_BYTES = 128 * 1024
MAX_TEXT_CHARS = 32_000
MAX_PNG_BYTES = 4 * 1024 * 1024
MAX_OUTPUT_BYTES = 4 * 1024 * 1024
PASSAGE_SIZE = 900
PASSAGE_OVERLAP = 100


def _read_bytes(path, limit, description):
    try:
        with path.open("rb") as source:
            data = source.read(limit + 1)
    except OSError:
        raise RuntimeError(f"Impossibile leggere {description}.") from None
    if len(data) > limit:
        raise ValueError(f"{description.capitalize()} supera il limite di {limit // 1024} KiB.")
    return data


def _read_json(path, limit, description):
    data = _read_bytes(path, limit, description)
    try:
        return json.loads(data.decode("utf-8-sig"))
    except (UnicodeError, ValueError):
        raise ValueError(f"{description.capitalize()} non contiene JSON valido.") from None


def _local_file(value, extensions, description):
    if not isinstance(value, (str, Path)) or not value:
        raise ValueError(f"Seleziona {description}.")
    path = Path(value)
    if not path.is_absolute() or path.suffix.lower() not in extensions:
        raise ValueError(f"Seleziona {description} con un percorso assoluto.")
    if os.name == "nt":
        import ctypes

        if path.anchor.startswith("\\\\") or ctypes.windll.kernel32.GetDriveTypeW(path.anchor) == 4:
            raise ValueError(f"Seleziona {description} su un'unità locale.")
    return path


def _valid_text(text, maximum):
    return bool(text.strip()) and len(text) <= maximum and not any(
        unicodedata.category(character) in {"Cc", "Cs"} and character not in "\r\n\t"
        for character in text
    )


def _passages(value):
    path = _local_file(value, {".txt", ".md", ".markdown"}, "un documento TXT o Markdown")
    data = _read_bytes(path, MAX_TEXT_BYTES, "il documento")
    try:
        encoding = "utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
        text = data.decode(encoding).strip()
    except UnicodeError:
        raise ValueError("Il documento deve essere salvato in UTF-8 o UTF-16 con BOM.") from None
    if not _valid_text(text, MAX_TEXT_CHARS):
        raise ValueError("Il documento deve contenere testo valido fino a 32.000 caratteri.")

    passages = []
    start = 0
    while start < len(text):
        end = min(start + PASSAGE_SIZE, len(text))
        if end < len(text):
            boundary = max(text.rfind(delimiter, end - 200, end) for delimiter in ("\n", " "))
            if boundary >= 0:
                end = boundary + 1
        passage = text[start:end].strip()
        if passage:
            passages.append(passage)
        if end == len(text):
            break
        start = end - PASSAGE_OVERLAP
    return list(dict.fromkeys(passages))


def _image(value):
    path = _local_file(value, {".png"}, "un'immagine PNG")
    data = _read_bytes(path, MAX_PNG_BYTES, "il file PNG")
    if (len(data) < 45 or data[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
            or data[-12:] != b"\x00\x00\x00\x00IEND\xae\x42\x60\x82"):
        raise ValueError("Il file selezionato non è un PNG completo.")
    width, height = struct.unpack_from(">II", data, 16)
    if not (1 <= width <= 4096 and 1 <= height <= 4096):
        raise ValueError("Il PNG deve misurare al massimo 4.096 pixel per lato.")
    return {"image": "data:image/png;base64," + base64.b64encode(data).decode("ascii")}


def _configured_wrapper(role):
    profile = Path.home()
    script = profile / "Documents" / "Interpreter-Tools" / "hf_endpoints.py"
    if not script.is_file():
        raise RuntimeError("Il wrapper locale degli endpoint Hugging Face non è disponibile.")
    config = _read_json(profile / ".openinterpreter" / "hf_endpoints.json", 64 * 1024, "la configurazione Hugging Face")
    if not isinstance(config, dict):
        raise ValueError("La configurazione Hugging Face non è valida.")
    switching = config.get("exclusive_switching")
    if (not isinstance(switching, dict) or switching.get("enabled") is not True
            or switching.get("pause_after_request") is not True
            or type(switching.get("max_active_endpoints")) is not int
            or switching["max_active_endpoints"] != 1):
        raise RuntimeError("La ricerca richiede alternanza esclusiva e pausa automatica Hugging Face.")

    key, name, model, dimensions = MODES[role]
    endpoints = config.get("endpoints")
    endpoint = endpoints.get(key) if isinstance(endpoints, dict) else None
    if (not isinstance(endpoint, dict) or endpoint.get("name") != name or endpoint.get("model") != model
            or endpoint.get("enabled") is not True or endpoint.get("task") != "embeddings"):
        raise RuntimeError("L'endpoint di ricerca atteso non è attivo nella configurazione Hugging Face.")

    url = endpoint.get("url")
    if role == "text":
        valid_url = url == TEXT_ENDPOINT
    else:
        match = isinstance(url, str) and re.fullmatch(r"https://[a-z0-9.-]+\.endpoints\.huggingface\.cloud", url)
        valid_url = bool(match and urlsplit(url).hostname)
    if not valid_url:
        raise RuntimeError("L'indirizzo dell'endpoint di ricerca non corrisponde alla configurazione attesa.")
    return script, dimensions


def diagnostics_local():
    """Controlla solo wrapper e configurazioni locali; non contatta gli endpoint."""
    results = {}
    for role in MODES:
        try:
            script, dimensions = _configured_wrapper(role)
        except (OSError, RuntimeError, ValueError) as exc:
            results[role] = {"configured": False, "message": str(exc)}
        else:
            results[role] = {
                "configured": True,
                "message": "Configurazione locale verificata; endpoint remoto non interrogato.",
                "wrapper": str(script),
                "dimensions": dimensions,
            }
    return results


def _run_wrapper(script, role, input_path, output_path, on_poll):
    if on_poll is not None and on_poll():
        return False
    arguments = [
        sys.executable, "-E", "-s", "-B", "-X", "utf8", str(script), "embed", "--role", role,
        "--json-file", str(input_path), "--output", str(output_path),
    ]
    callback_error = None
    stop_requested = False
    with tempfile.TemporaryFile() as diagnostics:
        try:
            process = subprocess.Popen(
                arguments, cwd=script.parent, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=diagnostics,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
        except OSError:
            raise RuntimeError("Impossibile avviare il wrapper locale Hugging Face.") from None

        with process:
            while True:
                try:
                    return_code = process.wait(timeout=0.35)
                    break
                except subprocess.TimeoutExpired:
                    if on_poll is not None and not stop_requested and callback_error is None:
                        try:
                            stop_requested = bool(on_poll())
                        except Exception as error:
                            # Il wrapper deve raggiungere il finally che riporta l'endpoint in pausa.
                            callback_error = error
        if callback_error is not None:
            raise callback_error
        if stop_requested or (on_poll is not None and on_poll()):
            return False
        if return_code:
            diagnostics.seek(0)
            error = diagnostics.read(64 * 1024).decode("utf-8", errors="replace")
            if re.search(r"HTTP (401|403):|endpoint_management_http_401|management_permission_denied_403", error):
                raise RuntimeError("Hugging Face ha rifiutato l'autorizzazione.")
            if "HF_TOKEN assente" in error:
                raise RuntimeError("HF_TOKEN non è disponibile per il wrapper locale.")
            raise RuntimeError("Ricerca Hugging Face interrotta. Controlla il registro del wrapper locale.")
        return True


def _vectors(response, count, dimension):
    rows = response.get("data") if isinstance(response, dict) else None
    invalid = "Il wrapper Hugging Face ha restituito vettori non validi."
    if not isinstance(rows, list) or len(rows) != count:
        raise ValueError(invalid)
    vectors = [None] * count
    for row in rows:
        index = row.get("index") if isinstance(row, dict) else None
        if type(index) is not int or not 0 <= index < count or vectors[index] is not None:
            raise ValueError(invalid)
        values = row.get("embedding")
        if (not isinstance(values, list) or len(values) != dimension
                or any(type(value) not in (int, float) for value in values)):
            raise ValueError(invalid)
        try:
            norm = math.hypot(*values)
        except OverflowError:
            raise ValueError(invalid) from None
        if not math.isfinite(norm) or norm == 0:
            raise ValueError(invalid)
        vectors[index] = [value / norm for value in values]
    return vectors


def _cosine(left, right):
    return math.fsum(a * b for a, b in zip(left, right))


def retrieve(task: str, document_path: str, image_path: str = "", on_poll=None) -> str:
    """Restituisce fino a tre passaggi, con un solo batch di embedding per ricerca."""
    if not isinstance(task, str) or not _valid_text(task, 20_000):
        raise ValueError("L'incarico deve contenere testo valido fino a 20.000 caratteri.")
    passages = _passages(document_path)
    role = "multimodal" if image_path else "text"
    queries = [task.strip()]
    if image_path:
        queries.append(_image(image_path))
    script, dimensions = _configured_wrapper(role)

    with tempfile.TemporaryDirectory(prefix="PonteManuel-hf-") as directory:
        input_path = Path(directory) / "input.json"
        output_path = Path(directory) / "vectors.json"
        body = {"input": [*queries, *passages], "encoding_format": "float"}
        input_path.write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
        if not _run_wrapper(script, role, input_path, output_path, on_poll):
            return ""
        result = _read_json(output_path, MAX_OUTPUT_BYTES, "la risposta Hugging Face")
        vectors = _vectors(result, len(body["input"]), dimensions)

    def relevance(index):
        passage = vectors[index + len(queries)]
        task_score = _cosine(vectors[0], passage)
        if role == "multimodal":
            return 0.65 * _cosine(vectors[1], passage) + 0.35 * task_score
        return task_score

    ranking = sorted(range(len(passages)), key=relevance, reverse=True)
    return "\n\n".join(passages[index] for index in ranking[:3])
