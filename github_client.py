"""Lee datos de GitHub. Si no hay GITHUB_TOKEN y GITHUB_REPO, usa datos de ejemplo."""
import json
import os
from datetime import date, datetime

import requests
from dotenv import load_dotenv

load_dotenv()
API = "https://api.github.com"


def usando_github_real() -> bool:
    return bool(os.getenv("GITHUB_TOKEN") and os.getenv("GITHUB_REPO"))


def obtener_datos() -> dict:
    if not usando_github_real():
        return json.load(open("data/github_mock.json", encoding="utf-8"))
    try:
        return _datos_reales()
    except Exception as e:
        print("Error leyendo GitHub, usando datos de ejemplo:", e)
        return json.load(open("data/github_mock.json", encoding="utf-8"))


def _get(url, **params):
    h = {"Authorization": f"Bearer {os.getenv('GITHUB_TOKEN')}", "Accept": "application/vnd.github+json"}
    r = requests.get(url, headers=h, params=params, timeout=20)
    r.raise_for_status()
    return r.json()


def _datos_reales() -> dict:
    repo = os.getenv("GITHUB_REPO")
    base = f"{API}/repos/{repo}"

    commits = []
    for c in _get(f"{base}/commits", per_page=20):
        detalle = _get(c["url"])  # para saber qué archivos tocó (sirve para saber quién sabe qué)
        commits.append({
            "autor": (c.get("author") or {}).get("login") or c["commit"]["author"]["name"],
            "fecha": c["commit"]["author"]["date"][:10],
            "mensaje": c["commit"]["message"].split("\n")[0],
            "archivos": [f["filename"] for f in detalle.get("files", [])][:10],
        })

    prs = []
    for p in _get(f"{base}/pulls", state="all", per_page=20):
        reviews = _get(f"{base}/pulls/{p['number']}/reviews")
        estado = "merged" if p.get("merged_at") else ("abierto" if p["state"] == "open" else "cerrado")
        prs.append({"titulo": p["title"], "autor": p["user"]["login"], "estado": estado,
                    "creado": p["created_at"][:10], "reviews": len(reviews)})

    issues = []
    for i in _get(f"{base}/issues", state="all", per_page=50):
        if "pull_request" in i:  # la API mezcla PRs con issues
            continue
        issues.append({"titulo": i["title"],
                       "asignado": (i.get("assignee") or {}).get("login", "sin asignar"),
                       "estado": "abierto" if i["state"] == "open" else "cerrado"})

    fechas = [c["fecha"] for c in commits] or [str(date.today())]
    return {"repo": repo, "inicio_proyecto": min(fechas), "fecha_entrega": os.getenv("FECHA_ENTREGA", ""),
            "commits": commits, "pull_requests": prs, "issues": issues}


def predecir_retraso(github: dict, hoy: date):
    """Cálculo simple (sin IA): velocidad = issues cerrados / días transcurridos.
    Regresa (días de retraso, fecha estimada de fin) o None si no hay datos."""
    issues = github.get("issues", [])
    cerrados = sum(1 for i in issues if i["estado"] == "cerrado")
    pendientes = len(issues) - cerrados
    if not issues or not cerrados or not github.get("fecha_entrega"):
        return None
    inicio = datetime.strptime(github["inicio_proyecto"], "%Y-%m-%d").date()
    entrega = datetime.strptime(github["fecha_entrega"], "%Y-%m-%d").date()
    dias = max((hoy - inicio).days, 1)
    velocidad = cerrados / dias  # issues por día
    from datetime import timedelta
    fin_estimado = hoy + timedelta(days=round(pendientes / velocidad))
    return (fin_estimado - entrega).days, fin_estimado
