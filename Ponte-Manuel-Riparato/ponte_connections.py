"""Persistenza locale degli indirizzi delle chat del Ponte."""
import json
import os
from pathlib import Path

from ponte_chrome import atomic_json


LOCAL_DATA = Path(
    os.environ.get(
        "LOCALAPPDATA",
        str(Path.home() / "AppData" / "Local"),
    )
) / "PonteManuelRiparato"
CONNECTIONS_PATH = LOCAL_DATA / "connections.json"
CHANNELS = ("gemini", "chatgpt", "venice")


def load_connections():
    if not CONNECTIONS_PATH.exists():
        return {}
    value = json.loads(CONNECTIONS_PATH.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError("Configurazione connessioni non valida.")
    urls = value.get("urls", {})
    if not isinstance(urls, dict):
        raise ValueError("Indirizzi connessioni non validi.")
    return {
        channel: urls[channel]
        for channel in CHANNELS
        if isinstance(urls.get(channel), str)
    }


def save_connections(urls, validator):
    current = load_connections()
    if not isinstance(urls, dict):
        raise ValueError("Indirizzi connessioni non validi.")
    for channel, url in urls.items():
        if channel not in CHANNELS:
            raise ValueError(f"Canale sconosciuto: {channel}")
        if not validator(channel, url):
            raise ValueError(f"Indirizzo non valido: {channel}")
        current[channel] = url
    atomic_json(
        CONNECTIONS_PATH,
        {"schema_version": 1, "urls": current},
    )
    return current
