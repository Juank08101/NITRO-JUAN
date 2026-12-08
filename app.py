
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
    "Simulación con datos históricos. Las señales no son "
    "predicciones seguras ni operaciones en vivo."
)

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

    for col in columnas:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(subset=columnas)
    df = df.sort_values("timestamp")
    df = df.drop_duplicates(subset=["timestamp"])

    df["fecha"] = pd.to_datetime(
        df["timestamp"], unit="ms", utc=True
    )

    return df.reset_index(drop=True)

def calcular_indicadores(df):
    df = df.copy()

    df["EMA50"] = df["close"].ewm(
        span=50, adjust=False
    ).mean()

    ema12 = df["close"].ewm(
        span=12, adjust=False
    ).mean()

    ema26 = df["close"].ewm(
        span=26, adjust=False
    ).mean()

    df["MACD"] = ema12 - ema26

    df["MACD_SIGNAL"] = df["MACD"].ewm(
        span=9, adjust=False
    ).mean()

    cambio = df["close"].diff()

    ganancias = cambio.clip(lower=0).ewm(
        alpha=1/14, adjust=False, min_periods=14
    ).mean()

    perdidas = (-cambio.clip(upper=0)).ewm(
        alpha=1/14, adjust=False, min_periods=14
    ).mean()

    rs = ganancias / perdidas.replace(0, float("nan"))
    df["RSI"] = 100 - (100 / (1 + rs))

    df.loc[
        (perdidas == 0) & (ganancias > 0), "RSI"
    ] = 100

    df.loc[
        (perdidas == 0) & (ganancias == 0), "RSI"
    ] = 50

    call = (
        (df["close"] > df["EMA50"]) &
        (df["MACD"] > df["MACD_SIGNAL"]) &
        (df["RSI"] >= 50) &
        (df["RSI"] <= 70)
    )

    put = (
        (df["close"] < df["EMA50"]) &
        (df["MACD"] < df["MACD_SIGNAL"]) &
        (df["RSI"] >= 30) &
        (df["RSI"] <= 50)
    )

    df["senal"] = "ESPERAR"
    df.loc[call, "senal"] = "CALL"
    df.loc[put, "senal"] = "PUT"

    return df

if subida is not None:
    datos = cargar_datos(subida)
elif archivo.exists():
    datos = cargar_datos(str(archivo))
else:
    datos = None

if datos is None:
    st.info("Sube el archivo EUR/USD CSV para comenzar.")
else:
    datos = calcular_indicadores(datos)

    st.divider()
    st.header("📊 Análisis histórico EUR/USD")

    ultimo = datos.iloc[-1]

    st.caption(f"Última vela: {ultimo['fecha']}")

    c1, c2, c3 = st.columns(3)

    c1.metric("Precio de cierre", f"{ultimo['close']:.5f}")
    c2.metric(
        "RSI",
        f"{ultimo['RSI']:.2f}"
        if pd.notna(ultimo["RSI"]) else "Calculando"
    )
    c3.metric("MACD", f"{ultimo['MACD']:.6f}")

    st.subheader("Historial del precio")
    grafico = datos.tail(500).set_index("fecha")
    st.line_chart(grafico["close"])

    # Evaluación histórica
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

    evaluadas = datos[
        datos["resultado"].isin(["ACIERTO", "FALLO", "EMPATE"])
    ]

    aciertos = (evaluadas["resultado"] == "ACIERTO").sum()
    fallos = (evaluadas["resultado"] == "FALLO").sum()
    empates = (evaluadas["resultado"] == "EMPATE").sum()

    total = aciertos + fallos
    precision = aciertos / total * 100 if total else 0

    st.subheader("Resultados de la estrategia")

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Señales evaluadas", len(evaluadas))
    m2.metric("Aciertos", int(aciertos))
    m3.metric("Fallos", int(fallos))
    m4.metric("Precisión histórica", f"{precision:.2f}%")

    st.caption(
        "El cálculo no incluye pagos de IQ Option, spreads, "
        "deslizamientos ni otros costes."
    )

    st.subheader("Últimas señales históricas")
    tabla = datos[
        ["fecha", "close", "RSI", "MACD", "senal", "resultado"]
    ].tail(30).sort_values("fecha", ascending=False)

    st.dataframe(tabla, use_container_width=True, hide_index=True)

    # Simulador de siguiente vela
    st.divider()
    st.header("⏱️ Simulador de velas históricas")
    st.write(
        "Avanza una vela de un minuto para revisar la señal "
        "que generan los datos disponibles hasta ese momento."
    )

    if "indice_simulacion" not in st.session_state:
        st.session_state.indice_simulacion = min(100, len(datos) - 2)

    max_indice = len(datos) - 2
    st.session_state.indice_simulacion = min(
        st.session_state.indice_simulacion, max_indice
    )

    col_a, col_b, col_c = st.columns(3)

    with col_a:
        if st.button("⏮️ Reiniciar simulación"):
            st.session_state.indice_simulacion = min(100, max_indice)
            st.rerun()

    with col_b:
        if st.button("▶️ Analizar siguiente vela"):
            if st.session_state.indice_simulacion < max_indice:
                st.session_state.indice_simulacion += 1
            st.rerun()

    with col_c:
        if st.button("⏭️ Avanzar 5 velas"):
            st.session_state.indice_simulacion = min(
                st.session_state.indice_simulacion + 5,
                max_indice
            )
            st.rerun()

    indice = st.session_state.indice_simulacion
    vela = datos.iloc[indice]
    siguiente = datos.iloc[indice + 1]

    st.caption(
        f"Vela analizada: {indice + 1:,} de {len(datos):,} "
        f" | Fecha: {vela['fecha']}"
    )

    senal = vela["senal"]

    if senal == "CALL":
        st.success("🟢 SEÑAL SIMULADA: CALL")
        explicacion = "Precio sobre EMA50, MACD por encima de su señal y RSI entre 50 y 70."
    elif senal == "PUT":
        st.error("🔴 SEÑAL SIMULADA: PUT")
        explicacion = "Precio bajo EMA50, MACD por debajo de su señal y RSI entre 30 y 50."
    else:
        st.warning("🟡 SEÑAL SIMULADA: ESPERAR")
        explicacion = "No se cumplen todas las condiciones de la estrategia."

    st.write("**Motivo:**", explicacion)

    a, b, c = st.columns(3)
    a.metric("Cierre", f"{vela['close']:.5f}")
    b.metric("RSI", f"{vela['RSI']:.2f}" if pd.notna(vela["RSI"]) else "N/D")
    c.metric("MACD", f"{vela['MACD']:.6f}")

    st.write(f"**EMA50:** {vela['EMA50']:.5f}")
    st.write(f"**MACD señal:** {vela['MACD_SIGNAL']:.6f}")

    # Resultado conocido de la vela siguiente, solo para aprendizaje
    if senal == "ESPERAR":
        st.info("No se abrió ninguna operación simulada.")
    elif siguiente["close"] > vela["close"]:
        resultado_simulado = "ACIERTO" if senal == "CALL" else "FALLO"
        st.write(f"**Resultado de la vela siguiente:** {resultado_simulado}")
    elif siguiente["close"] < vela["close"]:
        resultado_simulado = "ACIERTO" if senal == "PUT" else "FALLO"
        st.write(f"**Resultado de la vela siguiente:** {resultado_simulado}")
    else:
        st.write("**Resultado de la vela siguiente:** EMPATE")

    st.caption(
        "La señal se calcula con la vela seleccionada y las anteriores. "
        "El resultado de la vela siguiente se muestra únicamente como "
        "dato histórico después de esa vela; no es una predicción."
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
