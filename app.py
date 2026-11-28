"""Pulso — el agente que ve cómo va cada proyecto y quién necesita ayuda.
Correr con:  streamlit run app.py
"""
import os
import urllib.parse
from datetime import date

import requests
import streamlit as st

import agent
import github_client as gh

st.set_page_config(page_title="Pulso · SI for Teams", page_icon="🌱", layout="wide")

st.markdown(
    """
    <style>
    [data-testid="stToolbar"] { display: none; }
    h1, h2, h3 { color: #4ade80 !important; }
    button[data-baseweb="tab"] {
        font-size: 1.1rem !important;
        padding: 0.6rem 1.1rem !important;
    }
    div[data-testid="stTabs"] button {
        font-size: 1.1rem !important;
        padding: 0.6rem 1.1rem !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"] {
        background-color: #132019 !important;
        border: 1px solid #22c55e !important;
        border-radius: 12px !important;
        padding: 0.5rem !important;
    }
    .stButton > button {
        border-radius: 10px !important;
        font-weight: 700 !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------- Barra lateral ----------
with st.sidebar:
    st.title("🌱 Pulso")
    st.caption("Lo que el equipo dice, lo que el tablero dice y lo que el código dice, conectados.")
    hoy = st.date_input("Fecha de hoy", value=date(2026, 11, 28))
    st.write("**IA:**", "🟢 real" if agent.modo_real() else "🟡 modo demo (sin API key)")
    st.write("**GitHub:**", "🟢 repo real" if gh.usando_github_real() else "🟡 datos de ejemplo")

ss = st.session_state
ss.setdefault("github", gh.obtener_datos())

tab1, tab2, tab3, tab4 = st.tabs(["1️⃣ Planear", "2️⃣ Compromisos", "3️⃣ Quién necesita ayuda", "📦 Datos de GitHub"])

# ---------- 1. Planear ----------
with tab1:
    st.header("Del brief del cliente a un plan")
    brief = st.text_area("Brief del cliente", open("data/brief.txt", encoding="utf-8").read(), height=200)
    if st.button("✨ Generar plan", type="primary"):
        with st.spinner("Armando el plan..."):
            ss.plan = agent.generar_plan(brief, hoy)
    if "plan" in ss:
        st.subheader(ss.plan.get("proyecto", "Plan"))
        st.caption(f"Entrega: {ss.plan.get('fecha_entrega', '')}")
        st.dataframe(ss.plan["tareas"], use_container_width=True)

# ---------- 2. Compromisos ----------
with tab2:
    st.header("Compromisos detectados en el chat")
    chat = st.text_area("Chat del equipo (Slack / Discord / WhatsApp)",
                        open("data/chat.txt", encoding="utf-8").read(), height=250)
    ss.chat = chat
    if st.button("🔍 Detectar compromisos", type="primary"):
        with st.spinner("Leyendo el chat y comparando con GitHub..."):
            ss.compromisos = agent.extraer_compromisos(chat, ss.github, hoy)
    iconos = {"cumplido": "✅", "en riesgo": "⚠️", "incumplido": "❌", "pendiente": "⏳"}
    for c in ss.get("compromisos", []):
        with st.container(border=True):
            st.markdown(f"{iconos.get(c['estado'], '•')} **{c['persona']}** — {c['compromiso']} "
                        f"· _{c['fecha']}_ · **{c['estado']}**")
            st.caption(c["evidencia"])

# ---------- 3. Diagnóstico ----------
with tab3:
    st.header("¿Cómo va el proyecto y quién necesita ayuda?")
    if st.button("🩺 Analizar proyecto", type="primary"):
        if "plan" not in ss:
            ss.plan = agent.generar_plan(open("data/brief.txt", encoding="utf-8").read(), hoy)
        if "compromisos" not in ss:
            ss.compromisos = agent.extraer_compromisos(ss.get("chat", ""), ss.github, hoy)
        with st.spinner("Analizando repo, tareas y conversaciones..."):
            ss.diag = agent.diagnosticar(ss.plan, ss.compromisos, ss.get("chat", ""), ss.github, hoy)

    if "diag" in ss:
        d = ss.diag
        color = {"verde": "🟢", "amarillo": "🟡", "rojo": "🔴"}.get(d["semaforo"], "⚪")
        col1, col2 = st.columns([1, 2])
        with col1:
            st.metric("Estado del proyecto", f"{color} {d['semaforo'].upper()}")
            pred = gh.predecir_retraso(ss.github, hoy)
            if pred:
                dias, fin = pred
                st.metric("Predicción de entrega", str(fin),
                          delta=f"{dias:+d} días vs. fecha comprometida", delta_color="inverse")
                st.caption("Calculado con la velocidad real de issues cerrados por día.")
        with col2:
            st.info(d["resumen"])
            if d.get("sobrecarga") and d["sobrecarga"] != "Ninguna":
                st.warning("⚖️ " + d["sobrecarga"])

        st.subheader("🚨 Personas que necesitan ayuda")
        for a in d["alertas"]:
            with st.container(border=True):
                st.markdown(f"### {a['persona']}: {a['problema']}")
                st.write("**Evidencia:**", a["evidencia"])
                st.write("**🤝 Quién puede ayudar:**", a["quien_puede_ayudar"])
                st.text_area("Mensaje sugerido (de apoyo, no de regaño)", a["mensaje_sugerido"],
                             key="msg_" + a["persona"])
                st.link_button(
                    f"💬 Mandar por WhatsApp",
                    "https://wa.me/?text=" + urllib.parse.quote(a["mensaje_sugerido"]),
                )

        st.subheader("📋 Standup automático para el canal")
        st.code(d["standup"], language=None)

        st.subheader("📤 Enviar standup al equipo")
        canal = st.radio("¿A dónde lo mandamos?", ["Discord", "WhatsApp"], horizontal=True)

        if canal == "Discord":
            if st.button("Enviar a Discord", type="primary"):
                url = os.getenv("DISCORD_WEBHOOK")
                if not url:
                    st.error("Falta DISCORD_WEBHOOK en el archivo .env")
                else:
                    r = requests.post(url, json={"content": d["standup"]}, timeout=10)
                    if r.status_code in (200, 204):
                        st.success("✅ ¡Enviado a Discord!")
                    else:
                        st.error(f"Error {r.status_code}: {r.text}")
        else:
            numero = st.text_input("Número de WhatsApp (opcional, ej. 5216141234567). Vacío = eliges el chat o grupo", "")
            link = f"https://wa.me/{numero.strip()}?text={urllib.parse.quote(d['standup'])}"
            st.link_button("💬 Abrir en WhatsApp", link)

# ---------- Datos crudos ----------
with tab4:
    st.caption(ss.github.get("repo", ""))
    st.subheader("Pull Requests")
    st.dataframe(ss.github["pull_requests"], use_container_width=True)
    st.subheader("Commits")
    st.dataframe(ss.github["commits"], use_container_width=True)
    st.subheader("Issues")
    st.dataframe(ss.github["issues"], use_container_width=True)
