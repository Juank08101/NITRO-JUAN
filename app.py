
import streamlit as st
import pandas as pd
from openai import OpenAI
from pathlib import Path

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
st.subheader("Analizador de EUR/USD - Temporalidad 1 minuto")

st.warning(
    "Modo de pruebas históricas. Las señales no son "
    "predicciones seguras ni operaciones en vivo."
)

# Cargar archivo histórico
archivo = Path(
    "download/eurusd-m1-bid-2025-01-01-2026-01-01.csv"
)

subida = st.file_uploader(
    "Sube los datos históricos EUR/USD en CSV",
    type=["csv"]
)

@st.cache_data
def cargar_datos(archivo_csv):
    df = pd.read_csv(archivo_csv)

    columnas = ["timestamp", "open", "high", "low", "close"]

    if not all(col in df.columns for col in columnas):
        raise ValueError("El CSV no tiene las columnas esperadas.")

    for col in ["open", "high", "low", "close", "timestamp"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(subset=columnas)
    df = df.sort_values("timestamp")
    df = df.drop_duplicates(subset=["timestamp"])

    df["fecha"] = pd.to_datetime(
        df["timestamp"],
        unit="ms",
        utc=True
    )

    return df.reset_index(drop=True)

if subida is not None:
    datos = cargar_datos(subida)
elif archivo.exists():
    datos = cargar_datos(str(archivo))
else:
    datos = None

if datos is None:
    st.info(
        "Sube el archivo EUR/USD CSV para comenzar el análisis."
    )
else:
    # Indicadores técnicos
    datos["EMA50"] = datos["close"].ewm(
        span=50,
        adjust=False
    ).mean()

    ema12 = datos["close"].ewm(
        span=12,
        adjust=False
    ).mean()

    ema26 = datos["close"].ewm(
        span=26,
        adjust=False
    ).mean()

    datos["MACD"] = ema12 - ema26

    datos["MACD_SIGNAL"] = datos["MACD"].ewm(
        span=9,
        adjust=False
    ).mean()

    cambio = datos["close"].diff()

    ganancias = cambio.clip(lower=0).ewm(
        alpha=1/14,
        adjust=False,
        min_periods=14
    ).mean()

    perdidas = (-cambio.clip(upper=0)).ewm(
        alpha=1/14,
        adjust=False,
        min_periods=14
    ).mean()

    rs = ganancias / perdidas.replace(0, float("nan"))

    datos["RSI"] = 100 - (100 / (1 + rs))

    datos.loc[
        (perdidas == 0) & (ganancias > 0),
        "RSI"
    ] = 100

    # Reglas de análisis
    condiciones_call = (
        (datos["close"] > datos["EMA50"]) &
        (datos["MACD"] > datos["MACD_SIGNAL"]) &
        (datos["RSI"] >= 50) &
        (datos["RSI"] <= 70)
    )

    condiciones_put = (
        (datos["close"] < datos["EMA50"]) &
        (datos["MACD"] < datos["MACD_SIGNAL"]) &
        (datos["RSI"] >= 30) &
        (datos["RSI"] <= 50)
    )

    datos["senal"] = "ESPERAR"
    datos.loc[condiciones_call, "senal"] = "CALL"
    datos.loc[condiciones_put, "senal"] = "PUT"

    # Evaluar movimiento de la siguiente vela
    datos["siguiente_cierre"] = datos["close"].shift(-1)

    datos["resultado"] = "SIN EVALUAR"

    call = datos["senal"] == "CALL"
    put = datos["senal"] == "PUT"

    datos.loc[
        call & (datos["siguiente_cierre"] > datos["close"]),
        "resultado"
    ] = "ACIERTO"

    datos.loc[
        call & (datos["siguiente_cierre"] < datos["close"]),
        "resultado"
    ] = "FALLO"

    datos.loc[
        put & (datos["siguiente_cierre"] < datos["close"]),
        "resultado"
    ] = "ACIERTO"

    datos.loc[
        put & (datos["siguiente_cierre"] > datos["close"]),
        "resultado"
    ] = "FALLO"

    datos.loc[
        datos["siguiente_cierre"] == datos["close"],
        "resultado"
    ] = "EMPATE"

    datos.loc[
        datos["siguiente_cierre"].isna(),
        "resultado"
    ] = "SIN EVALUAR"

    # Panel
    st.divider()
    st.header("📊 Análisis histórico EUR/USD")

    st.caption(
        f"Última vela del archivo: "
        f"{datos['fecha'].iloc[-1]}"
    )

    ultimo = datos.iloc[-1]

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "Precio de cierre",
        f"{ultimo['close']:.5f}"
    )

    c2.metric(
        "RSI",
        f"{ultimo['RSI']:.2f}"
        if pd.notna(ultimo["RSI"]) else "Calculando"
    )

    c3.metric(
        "MACD",
        f"{ultimo['MACD']:.6f}"
    )

    st.subheader("Historial del precio")

    grafico = datos.tail(500).set_index("fecha")
    st.line_chart(grafico["close"])

    st.subheader("Resultados de la estrategia")

    evaluadas = datos[
        datos["resultado"].isin(["ACIERTO", "FALLO", "EMPATE"])
    ]

    aciertos = (evaluadas["resultado"] == "ACIERTO").sum()
    fallos = (evaluadas["resultado"] == "FALLO").sum()
    empates = (evaluadas["resultado"] == "EMPATE").sum()

    total = aciertos + fallos

    precision = (
        aciertos / total * 100
        if total > 0 else 0
    )

    m1, m2, m3, m4 = st.columns(4)

    m1.metric("Señales evaluadas", len(evaluadas))
    m2.metric("Aciertos", int(aciertos))
    m3.metric("Fallos", int(fallos))
    m4.metric("Precisión histórica", f"{precision:.2f}%")

    st.caption(
        "La precisión compara el sentido de la señal con el "
        "cierre de la vela siguiente. No incluye spreads, "
        "empates, pagos de IQ Option ni deslizamientos."
    )

    st.subheader("Últimas señales históricas")

    tabla = datos[
        ["fecha", "close", "RSI", "MACD", "senal", "resultado"]
    ].tail(30).sort_values("fecha", ascending=False)

    st.dataframe(
        tabla,
        use_container_width=True,
        hide_index=True
    )

# Chat inteligente
st.divider()
st.header("💬 Habla con NITRO JUAN")

if "mensajes" not in st.session_state:
    st.session_state.mensajes = []

for mensaje in st.session_state.mensajes:
    with st.chat_message(mensaje["role"]):
        st.markdown(mensaje["content"])

pregunta = st.chat_input(
    "Pregunta sobre Forex o análisis técnico..."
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
                        "técnico Forex. Responde siempre en español. "
                        "No inventes precios ni señales en vivo. "
                        "Explica los riesgos y distingue los datos "
                        "históricos de los datos actuales."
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
        st.error("Falta configurar OPENAI_API_KEY en Streamlit.")
    except Exception as error:
        st.error(f"Error de conexión: {error}")

st.caption("NITRO JUAN FOREX © 2026")
