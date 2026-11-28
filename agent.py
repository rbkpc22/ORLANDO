"""El cerebro del agente: aquí están los prompts y las llamadas al LLM.

Si no hay ANTHROPIC_API_KEY (o algo falla), regresa las respuestas
precargadas de data/demo_outputs.json para que la demo nunca truene.
"""
import json
import os
import re
from datetime import date

from dotenv import load_dotenv

load_dotenv()

MODEL = os.getenv("LLM_MODEL", "claude-sonnet-5-5")
DEMO = json.load(open("data/demo_outputs.json", encoding="utf-8"))


def modo_real() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY"))


def ask_llm(system: str, user: str) -> str:
    """Una sola función para hablar con el LLM. Si quieren usar otro proveedor
    (OpenAI, Gemini...), solo cambian esta función."""
    import anthropic

    client = anthropic.Anthropic()
    msg = client.messages.create(
        model=MODEL,
        max_tokens=4000,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    return msg.content[0].text


def _json(texto: str):
    """Saca el JSON de la respuesta del modelo aunque venga con texto alrededor."""
    m = re.search(r"\{.*\}|\[.*\]", texto, re.S)
    return json.loads(m.group(0))


def _llamar(system, user, respaldo):
    if not modo_real():
        return respaldo
    try:
        return _json(ask_llm(system, user))
    except Exception as e:  # si falla en vivo, la demo sigue
        print("Error con el LLM, usando respaldo:", e)
        return respaldo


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
  "standup": str (resumen tipo standup para mandar al canal del equipo, con emojis)}}"""
    return _llamar(system, user, DEMO["diagnostico"])
