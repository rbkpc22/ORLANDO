# 🌱 Pulso — SI for Teams (Bambú Code)

Agente que **planea** un proyecto desde el brief del cliente, **detecta compromisos** en el chat
del equipo y, cruzando todo con GitHub, dice **cómo va el proyecto y quién necesita ayuda**
(y quién puede ayudarle).

## Cómo correrlo (5 min)

```bash
pip install -r requirements.txt
cp .env.example .env        # en Windows: copy .env.example .env
streamlit run app.py
```

Se abre en el navegador. **Sin API key ya funciona** en "modo demo" con respuestas precargadas.
Para usar IA real, pon tu `ANTHROPIC_API_KEY` en `.env` (si tienen otra IA, cambien solo
la función `ask_llm` en `agent.py`).

## Archivos

| Archivo | Qué hace |
|---|---|
| `app.py` | La pantalla (Streamlit): 3 pestañas = planear, compromisos, quién necesita ayuda |
| `agent.py` | Los prompts y llamadas a la IA |
| `github_client.py` | Lee GitHub (real o de ejemplo) y calcula la predicción de retraso |
| `data/` | Brief, chat y GitHub de ejemplo + respuestas de respaldo para la demo |

## Guion de demo (2 min)
1. **Planear:** "Llega un cliente nuevo" → Generar plan.
2. **Compromisos:** "El equipo platica en Slack…" → Detectar compromisos (Luis prometió revisar y no lo hizo).
3. **Quién necesita ayuda:** Analizar → semáforo amarillo, Ana bloqueada por review, Diego atorado con
   Stripe y **Luis puede ayudar porque él escribió `webhooks.js`**. Predicción: se retrasan X días.
4. Cierre: "No es vigilancia: el agente le ofrece ayuda a la persona antes que nada."
