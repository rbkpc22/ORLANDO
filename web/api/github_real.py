"""Lee un repositorio de GitHub y lo deja en el mismo formato que github_mock.json."""
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

import requests

API = "https://api.github.com"
_REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


def _cabeceras():
    cabeceras = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "Pulso",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = (os.getenv("GITHUB_TOKEN") or "").strip()
    if token:
        cabeceras["Authorization"] = "Bearer " + token
    return cabeceras


def _pedir(url, params=None, vacio_si_409=False):
    try:
        respuesta = requests.get(url, headers=_cabeceras(), params=params or None, timeout=10)
    except requests.Timeout as e:
        raise ValueError("GitHub tardó demasiado") from e
    except requests.RequestException as e:
        raise ValueError("No pude hablar con GitHub") from e
    if respuesta.status_code in (401, 404):
        raise ValueError("No encontré el repo o el token no tiene acceso")
    if respuesta.status_code == 409 and vacio_si_409:
        return []
    if respuesta.status_code == 403:
        raise ValueError("GitHub limitó las consultas. Agrega la variable GITHUB_TOKEN o espera un momento.")
    if not respuesta.ok:
        raise ValueError("GitHub respondió " + str(respuesta.status_code))
    return respuesta.json()


def _dia(valor):
    return str(valor or "")[:10]


def _autor_commit(item):
    login = (item.get("author") or {}).get("login")
    if login:
        return login
    nombre = ((item.get("commit") or {}).get("author") or {}).get("name")
    return nombre or "sin autor"


def obtener_datos(repo, desde_fecha=None):
    nombre = (repo or "").strip().strip("/")
    if not _REPO.fullmatch(nombre):
        raise ValueError("Escribe el repositorio como usuario/repositorio")

    params_commits = {"per_page": 30}
    if desde_fecha:
        try:
            datetime.strptime(str(desde_fecha)[:10], "%Y-%m-%d")
            params_commits["since"] = str(desde_fecha)[:10] + "T00:00:00Z"
        except ValueError:
            pass

    crudos = _pedir(API + "/repos/" + nombre + "/commits", params_commits, vacio_si_409=True)
    if not isinstance(crudos, list):
        crudos = []

    commits = []
    for item in crudos[:30]:
        mensaje = ((item.get("commit") or {}).get("message") or "").split("\n", 1)[0]
        fecha = _dia(((item.get("commit") or {}).get("author") or {}).get("date"))
        commits.append({
            "sha": item.get("sha") or "",
            "autor": _autor_commit(item),
            "fecha": fecha,
            "mensaje": mensaje,
            "archivos": [],
        })

    prs_crudos = _pedir(API + "/repos/" + nombre + "/pulls", {"state": "all", "per_page": 20})
    if not isinstance(prs_crudos, list):
        prs_crudos = []
    pulls = []
    for pr in prs_crudos[:20]:
        if pr.get("merged_at"):
            estado = "merged"
        elif pr.get("state") == "open":
            estado = "abierto"
        else:
            estado = "cerrado"
        pulls.append({
            "numero": pr.get("number"),
            "titulo": pr.get("title") or "",
            "autor": (pr.get("user") or {}).get("login") or "sin autor",
            "estado": estado,
            "creado": _dia(pr.get("created_at")),
            "reviews": 0,
        })

    issues_crudos = _pedir(API + "/repos/" + nombre + "/issues", {"state": "all", "per_page": 50})
    if not isinstance(issues_crudos, list):
        issues_crudos = []
    issues = []
    for issue in issues_crudos:
        if "pull_request" in issue:
            continue
        issues.append({
            "titulo": issue.get("title") or "",
            "asignado": (issue.get("assignee") or {}).get("login") or "sin asignar",
            "estado": "abierto" if issue.get("state") == "open" else "cerrado",
        })
        if len(issues) >= 50:
            break

    def detalle(sha):
        data = _pedir(API + "/repos/" + nombre + "/commits/" + sha)
        return [f.get("filename") for f in (data.get("files") or []) if f.get("filename")]

    def reviews(numero):
        data = _pedir(API + "/repos/" + nombre + "/pulls/" + str(numero) + "/reviews")
        return len(data) if isinstance(data, list) else 0

    recientes = [c for c in commits[:10] if c["sha"]]
    abiertos = [p for p in pulls if p["estado"] == "abierto" and p.get("numero")]
    tareas = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        for commit in recientes:
            tareas[pool.submit(detalle, commit["sha"])] = ("commit", commit)
        for pr in abiertos:
            tareas[pool.submit(reviews, pr["numero"])] = ("pr", pr)
        for futuro in as_completed(tareas):
            tipo, destino = tareas[futuro]
            if tipo == "commit":
                destino["archivos"] = futuro.result()
            else:
                destino["reviews"] = futuro.result()

    fechas = [c["fecha"] for c in commits if c["fecha"]]
    if fechas:
        inicio = min(fechas)
    elif desde_fecha:
        inicio = str(desde_fecha)[:10]
    else:
        inicio = ""

    for commit in commits:
        commit.pop("sha", None)
    for pr in pulls:
        pr.pop("numero", None)

    return {
        "repo": nombre,
        "inicio_proyecto": inicio,
        "fecha_entrega": "",
        "commits": commits,
        "pull_requests": pulls,
        "issues": issues,
    }
