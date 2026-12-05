"""Language of the texts the bridge sends (the firmware has its own table, see firmware/src/i18n.cpp).

GOTCHI_LANG=en|es picks it; otherwise the system locale decides, with English as the fallback.
The device font is ASCII-only, so device-bound texts carry no accents.
"""
from __future__ import annotations

import locale
import os

LANGS = ("en", "es")

TEXT = {
    "ready": ("Ready", "Listo"),
    "session_started": ("Session started", "Sesion iniciada"),
    "thinking": ("Thinking...", "Pensando..."),
    "question": ("Has a question for you", "Te hace una pregunta"),
    "permission": ("Permission: {}", "Permiso: {}"),
    "needs_permission": ("Needs your permission", "Necesita tu permiso"),
    "needs_you": ("Needs you", "Te necesita"),
    "waiting_message": ("Waiting for your message", "Esperando tu mensaje"),
    "done": ("Done!", "Terminado!"),
    "api_error": ("API error", "Fallo de la API"),
    "editing": ("Editing {}", "Editando {}"),
    "reading": ("Reading {}", "Leyendo {}"),
    "searching": ("Searching {}", "Buscando {}"),
    "agent": ("Agent: {}", "Agente: {}"),
    "planning": ("Planning", "Planificando"),
    "copied": ("Copied!", "Copiado!"),
    "opened": ("Opened in browser", "Abierto en el navegador"),
    "no_coins": ("Not enough coins", "Te faltan monedas"),
    "link": ("LINK", "ENLACE"),
    "model": ("Model", "Modelo"),
    "weekdays": ("MTWTFSS", "LMXJVSD"),
}


def detect() -> str:
    code = (os.environ.get("GOTCHI_LANG") or "").strip().lower()
    if not code:
        try:
            code = (locale.getlocale()[0] or "").lower()
        except ValueError:
            code = ""
    code = code[:2]
    # Windows reports names like "Spanish_Spain"
    if code == "sp":
        code = "es"
    return code if code in LANGS else "en"


LANG = detect()


def t(key: str, *args: object) -> str:
    text = TEXT[key][LANGS.index(LANG)]
    return text.format(*args) if args else text
