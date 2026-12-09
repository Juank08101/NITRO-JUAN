
import streamlit as st
import pandas as pd
import requests
from pathlib import Path
from datetime import timedelta
from streamlit_autorefresh import st_autorefresh
from openai import OpenAI

# ==========================================
# CONFIGURACIÓN
# ==========================================

st.set_page_config(
    page_title="NITRO JUAN FOREX",
    page_icon="⚡",
    layout="wide"
)

st.markdown("""
<style>
.stApp {
    background: linear-gradient(135deg, #080b18, #101b35);
    color: white;
}
h1 {
    color: #00d9ff;
    text-align: center;
}
</style>
""", unsafe_allow_html=True)

st.title("⚡ NITRO JUAN FOREX")
st.subheader("EUR/USD en vivo | Analizador de opciones binarias")

st.warning(
    "Análisis informativo. Las señales no son garantías "
    "de ganancias y no ejecutan operaciones en IQ Option."
)

# ==========================================
# CONFIGURACIÓN DEL PROVEEDOR
# ==========================================

try:
    API_KEY = st.secrets["TWELVE_DATA_API_KEY"]
except Exception:
    API_KEY = ""

# Actualizar cada 2 minutos para cuidar el límite gratuito.
st_autorefresh(
    interval=120000,
    key="nitro_actualizacion"
)

# ==========================================
# OBTENER VELAS EN VIVO
# ==========================================

@st.cache_data(ttl=110, show_spinner=False)
def obtener_velas(api_key):

    url = "https://api.twelvedata.com/time_series"

    parametros = {
        "symbol": "EUR/USD",
        "interval": "1min",
        "outputsize": 100,
        "timezone": "UTC",
        "apikey": api_key
    }

    respuesta = requests.get(
        url,
        params=parametros,
        timeout=20
    )

    respuesta.raise_for_status()

    contenido = respuesta.json()

    if contenido.get("status") == "error":
        raise ValueError(
            contenido.get("message", "Error de Twelve Data")
        )

    if "values" not in contenido:
        raise ValueError(
            "El proveedor no devolvió velas. "
            "Revisa tu API Key y los límites de tu cuenta."
        )

    df = pd.DataFrame(contenido["values"])

    columnas = [
        "datetime",
        "open",
        "high",
        "low",
        "close"
    ]

    if not all(c in df.columns for c in columnas):
        raise ValueError(
            "La respuesta no contiene todas las columnas necesarias."
        )

    for columna in ["open", "high", "low", "close"]:
        df[columna] = pd.to_numeric(
            df[columna],
            errors="coerce"
        )

    df["fecha"] = pd.to_datetime(
        df["datetime"],
        utc=True,
        errors="coerce"
    )

    df = df.dropna(
        subset=["fecha", "open", "high", "low", "close"]
    )

    df = df.sort_values("fecha").reset_index(drop=True)

    # Evitar analizar la vela que todavía se está formando.
    ahora = pd.Timestamp.now(tz="UTC")

    df = df[
        df["fecha"] + pd.Timedelta(minutes=1) <= ahora
    ]

    return df.reset_index(drop=True)


# ==========================================
# INDICADORES
# ==========================================

def calcular_indicadores(df):

    df = df.copy()

    df["EMA50"] = df["close"].ewm(
        span=50,
        adjust=False
    ).mean()

    ema12 = df["close"].ewm(
        span=12,
        adjust=False
    ).mean()

    ema26 = df["close"].ewm(
        span=26,
        adjust=False
    ).mean()

    df["MACD"] = ema12 - ema26

    df["MACD_SIGNAL"] = df["MACD"].ewm(
        span=9,
        adjust=False
    ).mean()

    cambio = df["close"].diff()

    ganancias = cambio.clip(
        lower=0
    ).ewm(
        alpha=1/14,
        adjust=False,
        min_periods=14
    ).mean()

    perdidas = (-cambio.clip(
        upper=0
    )).ewm(
        alpha=1/14,
        adjust=False,
        min_periods=14
    ).mean()

    rs = ganancias / perdidas.replace(
        0,
        float("nan")
    )

    df["RSI"] = 100 - (100 / (1 + rs))

    df.loc[
        (perdidas == 0) & (ganancias > 0),
        "RSI"
    ] = 100

    df.loc[
        (perdidas == 0) & (ganancias == 0),
        "RSI"
    ] = 50

    condiciones_call = (
        (df["close"] > df["EMA50"]) &
        (df["MACD"] > df["MACD_SIGNAL"]) &
        (df["RSI"] >= 50) &
        (df["RSI"] <= 70)
    )

    condiciones_put = (
        (df["close"] < df["EMA50"]) &
        (df["MACD"] < df["MACD_SIGNAL"]) &
        (df["RSI"] >= 30) &
        (df["RSI"] <= 50)
    )

    df["senal"] = "ESPERAR"

    df.loc[
        condiciones_call,
        "senal"
    ] = "CALL"

    df.loc[
        condiciones_put,
        "senal"
    ] = "PUT"

    return df


# ==========================================
# HISTORIAL EN MEMORIA
# ==========================================

if "historial_vivo" not in st.session_state:
    st.session_state.historial_vivo = []

if "ultima_senal_viva" not in st.session_state:
    st.session_state.ultima_senal_viva = None


def actualizar_historial(df):

    if df.empty:
        return

    vela = df.iloc[-1]

    senal = vela["senal"]
    fecha = str(vela["fecha"])

    if senal not in ["CALL", "PUT"]:
        return

    if st.session_state.ultima_senal_viva == fecha:
        return

    st.session_state.historial_vivo.append({
        "Fecha de confirmación": fecha,
        "Activo": "EUR/USD",
        "Señal": senal,
        "Precio al cierre": round(
            float(vela["close"]), 5
        ),
        "RSI": round(float(vela["RSI"]), 2),
        "MACD": round(float(vela["MACD"]), 6),
        "Resultado": "PENDIENTE"
    })

    st.session_state.ultima_senal_viva = fecha


# ==========================================
# PANEL EN VIVO
# ==========================================

st.divider()
st.header("📡 MERCADO EUR/USD EN VIVO")

if not API_KEY:

    st.error(
        "Falta TWELVE_DATA_API_KEY. "
        "Configúrala en Streamlit > Settings > Secrets."
    )

    st.stop()

try:

    with st.spinner("Consultando cotizaciones EUR/USD..."):

        datos = obtener_velas(API_KEY)

    if len(datos) < 55:

        st.warning(
            "Todavía no hay suficientes velas cerradas "
            "para calcular EMA50. Espera y actualiza."
        )

        st.stop()

    datos = calcular_indicadores(datos)

    actualizar_historial(datos)

    vela = datos.iloc[-1]

    # ======================================
    # DATOS PRINCIPALES
    # ======================================

    st.caption(
        f"Última vela cerrada: {vela['fecha']} UTC"
    )

    c1, c2, c3, c4 = st.columns(4)

    c1.metric(
        "EUR/USD",
        f"{vela['close']:.5f}"
    )

    c2.metric(
        "RSI 14",
        f"{vela['RSI']:.2f}"
    )

    c3.metric(
        "MACD",
        f"{vela['MACD']:.6f}"
    )

    c4.metric(
        "EMA 50",
        f"{vela['EMA50']:.5f}"
    )

    # ======================================
    # SEÑAL
    # ======================================

    st.divider()
    st.header("🎯 SEÑAL DE NITRO JUAN")

    senal = vela["senal"]

    if senal == "CALL":

        st.success("🟢 CALL — SEÑAL CONFIRMADA")

        st.write(
            "La vela cerrada cumple las condiciones "
            "alcistas de la estrategia."
        )

    elif senal == "PUT":

        st.error("🔴 PUT — SEÑAL CONFIRMADA")

        st.write(
            "La vela cerrada cumple las condiciones "
            "bajistas de la estrategia."
        )

    else:

        st.warning("🟡 ESPERAR")

        st.write(
            "No se cumplen todas las condiciones. "
            "No hay señal confirmada."
        )

    st.info(
        "La señal se calcula al cierre de la vela. "
        "La entrada de una eventual prueba se estudiaría "
        "en la vela siguiente, no antes de la confirmación."
    )

    # ======================================
    # INDICADORES DETALLADOS
    # ======================================

    st.subheader("Indicadores técnicos")

    a, b, c = st.columns(3)

    a.metric(
        "Cierre",
        f"{vela['close']:.5f}"
    )

    b.metric(
        "MACD señal",
        f"{vela['MACD_SIGNAL']:.6f}"
    )

    c.metric(
        "RSI",
        f"{vela['RSI']:.2f}"
    )

    # ======================================
    # GRÁFICO
    # ======================================

    st.divider()
    st.subheader("📈 Últimas 100 velas EUR/USD")

    grafico = datos.tail(100).set_index("fecha")

    st.line_chart(
        grafico[["close", "EMA50"]]
    )

    # ======================================
    # HISTORIAL
    # ======================================

    st.divider()
    st.header("📚 HISTORIAL DE SEÑALES EN VIVO")

    historial = pd.DataFrame(
        st.session_state.historial_vivo
    )

    if historial.empty:

        st.info(
            "Todavía no hay señales CALL o PUT confirmadas."
        )

    else:

        st.dataframe(
            historial.iloc[::-1],
            use_container_width=True,
            hide_index=True
        )

        csv = historial.to_csv(
            index=False
        ).encode("utf-8")

        st.download_button(
            "📥 Descargar señales",
            data=csv,
            file_name="nitro_juan_senales_vivo.csv",
            mime="text/csv"
        )

    if st.button("🗑️ Borrar historial de señales"):

        st.session_state.historial_vivo = []
        st.session_state.ultima_senal_viva = None
        st.rerun()

    st.caption(
        "Las señales se guardan en la sesión de Streamlit. "
        "Si la sesión se reinicia, el historial puede perderse."
    )

except requests.exceptions.RequestException as error:

    st.error(
        f"No se pudo conectar con Twelve Data: {error}"
    )

except Exception as error:

    st.error(
        f"Error al analizar el mercado: {error}"
    )


# ==========================================
# CHAT INTELIGENTE
# ==========================================

st.divider()
st.header("💬 HABLA CON NITRO JUAN")

if "mensajes" not in st.session_state:
    st.session_state.mensajes = []

for mensaje in st.session_state.mensajes:

    with st.chat_message(mensaje["role"]):
        st.markdown(mensaje["content"])

pregunta = st.chat_input(
    "Pregunta sobre Forex u opciones binarias..."
)

if pregunta:

    st.session_state.mensajes.append({
        "role": "user",
        "content": pregunta
    })

    with st.chat_message("user"):
        st.markdown(pregunta)

    try:

        cliente = OpenAI(
            api_key=st.secrets["OPENAI_API_KEY"]
        )

        with st.chat_message("assistant"):

            with st.spinner("NITRO JUAN está pensando..."):

                respuesta = cliente.responses.create(

                    model="gpt-4o-mini",

                    instructions=(
                        "Eres NITRO JUAN, asistente de análisis "
                        "Forex y opciones binarias. Responde en "
                        "español. No inventes precios ni señales. "
                        "Distingue datos históricos y en vivo. "
                        "Explica los riesgos y nunca prometas ganancias."
                    ),

                    input=st.session_state.mensajes[-10:],

                    max_output_tokens=500
                )

                texto = respuesta.output_text

                st.markdown(texto)

        st.session_state.mensajes.append({
            "role": "assistant",
            "content": texto
        })

    except KeyError:

        st.error(
            "Falta configurar OPENAI_API_KEY en Streamlit."
        )

    except Exception as error:

        st.error(
            f"Error del chat: {error}"
        )


st.caption(
    "NITRO JUAN FOREX © 2026 | Datos de Twelve Data | "
    "Simulador educativo"
)
