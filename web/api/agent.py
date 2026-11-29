"""El cerebro del agente: aquí están los prompts y las llamadas a Super Intelligence (SI).

Si no hay GEMINI_API_KEY, regresa las respuestas precargadas de data/demo_outputs.json
para que la demo nunca truene. Si hay key y SI falla, levanta el error (la app lo muestra).

Las llaves llegan por variables de entorno (os.getenv). En Vercel se configuran
en el proyecto; en tu computadora puedes ponerlas en la terminal antes de arrancar.
"""
import json
import os
import re
from datetime import date

import requests


def _carpeta():
    carpeta = os.path.dirname(os.path.abspath(__file__))
    if os.path.basename(carpeta) == "__pycache__":
        carpeta = os.path.dirname(carpeta)
    return carpeta


with open(os.path.join(_carpeta(), "data", "demo_outputs.json"), encoding="utf-8") as _f:
    DEMO = json.load(_f)


def modo_real() -> bool:
    return bool(os.getenv("GEMINI_API_KEY"))


def ask_si(system: str, user: str) -> str:
    """Habla con Super Intelligence vía la API REST de Gemini (requests)."""
    key = os.getenv("GEMINI_API_KEY")
    modelo = os.getenv("SI_MODEL", "gemini-flash-latest")
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{modelo}:generateContent?key={key}"
    )
    body = {
        "system_instruction": {"parts": [{"text": system}]},
        "contents": [{"parts": [{"text": user}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }
    r = requests.post(url, json=body, timeout=60)
    r.raise_for_status()
    return r.json()["candidates"][0]["content"]["parts"][0]["text"]


def _json(texto: str):
    """Saca el JSON de la respuesta del modelo aunque venga con texto alrededor."""
    m = re.search(r"\{.*\}|\[.*\]", texto, re.S)
    return json.loads(m.group(0))


def _llamar(system, user, respaldo):
    if not modo_real():
        return respaldo
    # Si SI falla, no silenciamos: la app muestra el error.
    return _json(ask_si(system, user))


# ---------- 1. PLANEAR: brief del cliente -> tareas ----------
def generar_plan(brief: str, hoy: date):
    system = (
        "Eres un project manager de una empresa de software. "
        "Conviertes el brief de un cliente en un plan de trabajo realista. "
        "Responde SOLO con JSON válido."
    )
    user = f"""Hoy es {hoy}. Brief del cliente:
{brief}

Devuelve este JSON:
{{"proyecto": str, "fecha_entrega": "AAAA-MM-DD",
  "tareas": [{{"titulo": str, "responsable": str, "fecha_limite": "AAAA-MM-DD", "dias_estimados": int}}]}}
Reparte las tareas según las habilidades de cada persona y sin sobrecargar a nadie."""
    return _llamar(system, user, DEMO["plan"])


# ---------- 2. COMPROMISOS: chat -> promesas ----------
def extraer_compromisos(chat: str, github: dict, hoy: date):
    system = (
        "Detectas compromisos que las personas hacen en el chat de un equipo "
        "(ej. 'yo lo saco el viernes', 'mañana reviso tu PR') y verificas si se cumplieron "
        "usando los datos de GitHub. Responde SOLO con JSON válido."
    )
    user = f"""Hoy es {hoy}.
CHAT:
{chat}

GITHUB:
{json.dumps(github, ensure_ascii=False)}

Devuelve una lista JSON:
[{{"persona": str, "compromiso": str, "fecha": str, "estado": "cumplido"|"en riesgo"|"incumplido"|"pendiente", "evidencia": str}}]"""
    return _llamar(system, user, DEMO["compromisos"])


# ---------- 3. DIAGNÓSTICO: ¿quién necesita ayuda y quién puede ayudar? ----------
def diagnosticar(plan, compromisos, chat: str, github: dict, hoy: date):
    system = (
        "Eres un agente que cuida la salud de los proyectos de un equipo de software. "
        "Tu objetivo es APOYAR, no vigilar: detectas quién está bloqueado y sugieres quién "
        "puede ayudarle según quién ha trabajado en esos archivos. "
        "Señales de bloqueo: PRs sin review por más de 2 días, preguntas sin respuesta en el chat, "
        "tareas sin commits recientes, compromisos vencidos. Responde SOLO con JSON válido."
    )
    user = f"""Hoy es {hoy}.
PLAN: {json.dumps(plan, ensure_ascii=False)}
COMPROMISOS: {json.dumps(compromisos, ensure_ascii=False)}
CHAT:
{chat}
GITHUB: {json.dumps(github, ensure_ascii=False)}

Devuelve este JSON:
{{"semaforo": "verde"|"amarillo"|"rojo",
  "resumen": str (2 frases),
  "alertas": [{{"persona": str, "problema": str, "evidencia": str,
               "quien_puede_ayudar": str, "mensaje_sugerido": str (amable, en tono de apoyo)}}],
  "sobrecarga": str (si alguien está cargando demasiado, si no "Ninguna"),
  "standup": str (resumen tipo standup para mandar al canal del equipo. No uses emojis. Usa viñetas simples con guiones.)}}"""
    return _llamar(system, user, DEMO["diagnostico"])
