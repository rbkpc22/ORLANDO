"""Servidor de Pulso para Vercel.

La variable `app` es la aplicación Flask. Vercel la carga y atiende las rutas.
Las llaves (GEMINI_API_KEY, DISCORD_WEBHOOK) se leen con os.getenv.
"""
import json
import os
import re
import sys
from datetime import date, datetime, timedelta

import requests
from flask import Flask, jsonify, request, send_from_directory

_CARPETA = os.path.dirname(os.path.abspath(__file__))
if os.path.basename(_CARPETA) == "__pycache__":
    _CARPETA = os.path.dirname(_CARPETA)
sys.path.insert(0, _CARPETA)

import agent
import github_real

WEB = os.path.dirname(_CARPETA)

app = Flask(__name__)
app.json.ensure_ascii = False
app.url_map.strict_slashes = False


def _cuerpo():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _hoy(valor):
    if not valor:
        return date.today()
    try:
        return datetime.strptime(str(valor)[:10], "%Y-%m-%d").date()
    except ValueError:
        raise ValueError("La fecha debe tener el formato AAAA-MM-DD") from None


def _github():
    ruta = os.path.join(_CARPETA, "data", "github_mock.json")
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def _datos_github(data):
    """Si viene un repo, lee GitHub. Si no, usa el ejemplo."""
    repo = str(data.get("repo") or "").strip()
    if repo:
        datos = github_real.obtener_datos(repo, data.get("desde") or None)
        fuente = "github"
    else:
        datos = _github()
        fuente = "ejemplo"
    datos = dict(datos)
    entrega = str(data.get("fecha_entrega") or "")[:10]
    if entrega:
        datos["fecha_entrega"] = entrega
    datos["_fuente"] = fuente
    return datos


def predecir_retraso(github: dict, hoy: date, fecha_entrega: str):
    """Velocidad = issues cerrados / días desde inicio_proyecto hasta hoy.
    La fecha estimada es hoy más los issues abiertos a esa velocidad.
    Los días de retraso se miden contra la fecha de entrega del formulario."""
    issues = github.get("issues") or []
    cerrados = sum(1 for i in issues if i.get("estado") == "cerrado")
    pendientes = len(issues) - cerrados
    if not issues or not cerrados or not github.get("inicio_proyecto") or not fecha_entrega:
        return None
    try:
        inicio = datetime.strptime(str(github["inicio_proyecto"])[:10], "%Y-%m-%d").date()
        entrega = datetime.strptime(str(fecha_entrega)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None
    dias = max((hoy - inicio).days, 1)
    velocidad = cerrados / dias
    fin_estimado = hoy + timedelta(days=round(pendientes / velocidad))
    return (fin_estimado - entrega).days, fin_estimado


def _mensaje_error(e):
    """Quita llaves secretas si el error de la red las trae pegadas en la URL."""
    texto = str(e)
    for variable in ("GEMINI_API_KEY", "DISCORD_WEBHOOK", "GITHUB_TOKEN"):
        secreto = os.getenv(variable) or ""
        if secreto:
            texto = texto.replace(secreto, "***")
    texto = re.sub(r"(key=)[^&\s'\"]+", r"\1***", texto)
    if len(texto) > 500:
        texto = texto[:500] + "…"
    return texto or "Error de Super Intelligence"


def _respuesta_si(funcion):
    try:
        return jsonify(funcion())
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": "Error de Super Intelligence: " + _mensaje_error(e)}), 500


@app.post("/api/plan")
def plan():
    data = _cuerpo()
    return _respuesta_si(lambda: agent.generar_plan(data.get("brief", ""), _hoy(data.get("hoy"))))


@app.post("/api/compromisos")
def compromisos():
    data = _cuerpo()

    def correr():
        github = _datos_github(data)
        github.pop("_fuente", None)
        return agent.extraer_compromisos(data.get("chat", ""), github, _hoy(data.get("hoy")))

    return _respuesta_si(correr)


@app.post("/api/github")
def github_en_vivo():
    data = _cuerpo()

    def correr():
        return github_real.obtener_datos(data.get("repo") or "", data.get("desde") or None)

    return _respuesta_si(correr)


@app.post("/api/diagnostico")
def diagnostico():
    data = _cuerpo()

    def correr():
        github = _datos_github(data)
        fuente = github.pop("_fuente", "ejemplo")
        hoy = _hoy(data.get("hoy"))
        diag = dict(agent.diagnosticar(
            data.get("plan") or {},
            data.get("compromisos") or [],
            data.get("chat", ""),
            github,
            hoy,
        ))
        entrega = data.get("fecha_entrega") or (data.get("plan") or {}).get("fecha_entrega") or github.get("fecha_entrega")
        pred = predecir_retraso(github, hoy, entrega)
        if pred:
            dias, fin = pred
            diag["prediccion"] = {"dias": dias, "fin": fin.isoformat()}
        else:
            diag["prediccion"] = {"mensaje": "Sin datos suficientes"}
        diag["github"] = github
        diag["fuente"] = fuente
        return diag

    return _respuesta_si(correr)


@app.post("/api/discord")
def discord():
    data = _cuerpo()
    texto = data.get("texto", "")
    url = os.getenv("DISCORD_WEBHOOK")
    if not url:
        return jsonify({"error": "Falta la variable DISCORD_WEBHOOK"}), 500
    try:
        r = requests.post(url, json={"content": texto}, timeout=10)
    except Exception as e:
        return jsonify({"error": _mensaje_error(e)}), 500
    if r.status_code in (200, 204):
        return jsonify({"ok": True})
    return jsonify({"error": f"Discord respondió {r.status_code}: {r.text[:300]}"}), 500


@app.get("/api/estado")
def estado():
    return jsonify({"si_activa": agent.modo_real()})


@app.route("/api/index", methods=["GET", "POST"])
@app.route("/api/index.py", methods=["GET", "POST"])
def entrada_reescrita():
    """Vercel manda /api/plan (y el resto) a este archivo.

    Si el navegador sigue viendo /api/plan, entran las rutas de arriba.
    Si Vercel entrega la petición ya reescrita, el nombre llega en ?ruta=.
    """
    nombre = (request.args.get("ruta") or "").strip().strip("/")
    vistas = {
        ("POST", "plan"): plan,
        ("POST", "compromisos"): compromisos,
        ("POST", "diagnostico"): diagnostico,
        ("POST", "github"): github_en_vivo,
        ("POST", "discord"): discord,
        ("GET", "estado"): estado,
    }
    vista = vistas.get((request.method, nombre))
    if vista is None:
        return jsonify({"error": "Ruta no encontrada"}), 404
    return vista()


@app.get("/")
def inicio():
    return send_from_directory(WEB, "index.html")


@app.get("/favicon.ico")
def favicon():
    return "", 204


if __name__ == "__main__":
    print("Pulso listo en http://127.0.0.1:3000")
    app.run(host="127.0.0.1", port=3000, debug=False)
