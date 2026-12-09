
import streamlit as st
import pandas as pd
import requests
from streamlit_autorefresh import st_autorefresh
from openai import OpenAI

# --------------------------------------------------
# CONFIGURACION
# --------------------------------------------------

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
st.subheader("EUR/USD en vivo | Simulador de opciones binarias")

st.warning(
    "Simulador educativo. No ejecuta operaciones en IQ Option "
    "ni garantiza ganancias. Los resultados pueden diferir "
    "de los precios y reglas de liquidación de IQ Option."
)

# --------------------------------------------------
# CLAVES
# --------------------------------------------------

try:
    API_KEY = st.secrets["TWELVE_DATA_API_KEY"]
except Exception:
    API_KEY = ""

# --------------------------------------------------
# ACTUALIZACION AUTOMATICA
# --------------------------------------------------

st_autorefresh(
    interval=120000,
    key="nitro_actualizacion"
)

# --------------------------------------------------
# OBTENER DATOS EUR/USD
# --------------------------------------------------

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
            "No se recibieron velas. Revisa tu API Key "
            "y los límites de Twelve Data."
        )

    df = pd.DataFrame(contenido["values"])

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

    # Descartar la vela que todavía se está formando
    ahora = pd.Timestamp.now(tz="UTC")

    df = df[
        df["fecha"] + pd.Timedelta(minutes=1) <= ahora
    ]

    return df.reset_index(drop=True)

# --------------------------------------------------
# INDICADORES Y SEÑALES
# --------------------------------------------------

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

    df.loc[condiciones_call, "senal"] = "CALL"
    df.loc[condiciones_put, "senal"] = "PUT"

    return df

# --------------------------------------------------
# HISTORIAL DEL SIMULADOR
# --------------------------------------------------

if "operaciones_nitro" not in st.session_state:
    st.session_state.operaciones_nitro = []

if "pendientes_nitro" not in st.session_state:
    st.session_state.pendientes_nitro = []

if "ultima_vela_revisada" not in st.session_state:
    st.session_state.ultima_vela_revisada = None

# --------------------------------------------------
# SELECCION DEL VENCIMIENTO
# --------------------------------------------------

st.divider()
st.header("⏱️ CONFIGURAR VENCIMIENTO")

vencimiento = st.selectbox(
    "Duración de la operación simulada",
    options=[1, 2, 5],
    index=0,
    format_func=lambda x: f"{x} minuto(s)"
)

st.caption(
    "El vencimiento inicial es 1 minuto. "
    "Puedes cambiarlo a 2 o 5 minutos."
)

# --------------------------------------------------
# REGISTRAR SEÑALES NUEVAS
# --------------------------------------------------

def registrar_senales_nuevas(df, minutos):
    ultima = st.session_state.ultima_vela_revisada

    if ultima is None:
        # Al iniciar, revisar solamente la última vela cerrada
        nuevas = df.tail(1)
    else:
        ultima_fecha = pd.Timestamp(ultima)
        nuevas = df[df["fecha"] > ultima_fecha]

    for _, vela in nuevas.iterrows():
        senal = vela["senal"]

        if senal in ["CALL", "PUT"]:
            st.session_state.pendientes_nitro.append({
                "fecha_senal": vela["fecha"].isoformat(),
                "senal": senal,
                "vencimiento": int(minutos),
                "precio_senal": float(vela["close"]),
                "estado": "PENDIENTE"
            })

    if not df.empty:
        st.session_state.ultima_vela_revisada = (
            df.iloc[-1]["fecha"].isoformat()
        )

# --------------------------------------------------
# RESOLVER OPERACIONES SIMULADAS
# --------------------------------------------------

def resolver_operaciones(df):
    pendientes_restantes = []

    for operacion in st.session_state.pendientes_nitro:
        fecha_senal = pd.Timestamp(
            operacion["fecha_senal"]
        )

        minutos = int(operacion["vencimiento"])

        fecha_entrada = (
            fecha_senal + pd.Timedelta(minutes=1)
        )

        fecha_salida = (
            fecha_senal + pd.Timedelta(minutes=minutos)
        )

        vela_entrada = df[
            df["fecha"] == fecha_entrada
        ]

        vela_salida = df[
            df["fecha"] == fecha_salida
        ]

        # Esperar hasta tener las velas necesarias
        if vela_entrada.empty or vela_salida.empty:
            pendientes_restantes.append(operacion)
            continue

        precio_entrada = float(
            vela_entrada.iloc[0]["open"]
        )

        precio_salida = float(
            vela_salida.iloc[0]["close"]
        )

        if precio_salida == precio_entrada:
            resultado = "EMPATE"

        elif (
            operacion["senal"] == "CALL"
            and precio_salida > precio_entrada
        ):
            resultado = "GANADA"

        elif (
            operacion["senal"] == "PUT"
            and precio_salida < precio_entrada
        ):
            resultado = "GANADA"

        else:
            resultado = "PERDIDA"

        st.session_state.operaciones_nitro.append({
            "Fecha señal": fecha_senal.strftime(
                "%Y-%m-%d %H:%M UTC"
            ),
            "Señal": operacion["senal"],
            "Vencimiento": f"{minutos} min",
            "Entrada simulada": round(
                precio_entrada, 5
            ),
            "Salida simulada": round(
                precio_salida, 5
            ),
            "Resultado": resultado
        })

    st.session_state.pendientes_nitro = pendientes_restantes

# --------------------------------------------------
# MERCADO EN VIVO
# --------------------------------------------------

st.divider()
st.header("📡 MERCADO EUR/USD EN VIVO")

if not API_KEY:
    st.error(
        "Falta TWELVE_DATA_API_KEY. Configúrala "
        "en Streamlit > Settings > Secrets."
    )
    st.stop()

try:
    with st.spinner("Consultando EUR/USD..."):
        datos = obtener_velas(API_KEY)

    if len(datos) < 55:
        st.warning(
            "No hay suficientes velas cerradas para "
            "calcular correctamente los indicadores."
        )
        st.stop()

    datos = calcular_indicadores(datos)

    registrar_senales_nuevas(datos, vencimiento)
    resolver_operaciones(datos)

    vela = datos.iloc[-1]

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

    # --------------------------------------------------
    # SENAL ACTUAL
    # --------------------------------------------------

    st.divider()
    st.header("🎯 SEÑAL DE NITRO JUAN")

    senal = vela["senal"]

    if senal == "CALL":
        st.success("🟢 CALL — SEÑAL CONFIRMADA")
        st.write(
            "La última vela cerrada cumple las condiciones "
            "alcistas de la estrategia."
        )

    elif senal == "PUT":
        st.error("🔴 PUT — SEÑAL CONFIRMADA")
        st.write(
            "La última vela cerrada cumple las condiciones "
            "bajistas de la estrategia."
        )

    else:
        st.warning("🟡 ESPERAR")
        st.write(
            "No se cumplen todas las condiciones. "
            "No hay señal confirmada."
        )

    st.info(
        "La señal se confirma al cierre de una vela. "
        "La entrada simulada se calcula con la apertura "
        "de la vela siguiente."
    )

    # --------------------------------------------------
    # OPERACIONES PENDIENTES
    # --------------------------------------------------

    st.divider()
    st.header("⌛ OPERACIONES EN ESPERA")

    if st.session_state.pendientes_nitro:
        pendientes_df = pd.DataFrame(
            st.session_state.pendientes_nitro
        )

        pendientes_df["fecha_senal"] = pd.to_datetime(
            pendientes_df["fecha_senal"],
            utc=True
        )

        st.dataframe(
            pendientes_df,
            use_container_width=True,
            hide_index=True
        )

        st.caption(
            "Se espera a que estén disponibles las velas "
            "necesarias para calcular el resultado."
        )
    else:
        st.info("No hay operaciones pendientes.")

    # --------------------------------------------------
    # ESTADISTICAS
    # --------------------------------------------------

    st.divider()
    st.header("📊 RESULTADOS DEL SIMULADOR")

    historial = pd.DataFrame(
        st.session_state.operaciones_nitro
    )

    if historial.empty:
        st.info(
            "Todavía no hay operaciones simuladas finalizadas."
        )

    else:
        total = len(historial)

        ganadas = (
            historial["Resultado"] == "GANADA"
        ).sum()

        perdidas = (
            historial["Resultado"] == "PERDIDA"
        ).sum()

        empates = (
            historial["Resultado"] == "EMPATE"
        ).sum()

        c1, c2, c3, c4 = st.columns(4)

        c1.metric("Operaciones", total)
        c2.metric("Ganadas", int(ganadas))
        c3.metric("Perdidas", int(perdidas))
        c4.metric("Empates", int(empates))

        evaluadas = ganadas + perdidas

        if evaluadas > 0:
            precision = ganadas / evaluadas * 100
            st.metric(
                "Acierto histórico del simulador",
                f"{precision:.2f}%"
            )

        st.subheader("📚 Historial de operaciones")

        st.dataframe(
            historial.iloc[::-1],
            use_container_width=True,
            hide_index=True
        )

        csv = historial.to_csv(
            index=False
        ).encode("utf-8")

        st.download_button(
            "📥 Descargar historial CSV",
            data=csv,
            file_name="nitro_juan_operaciones_simuladas.csv",
            mime="text/csv"
        )

    # --------------------------------------------------
    # GRAFICO
    # --------------------------------------------------

    st.divider()
    st.header("📈 ÚLTIMAS 100 VELAS EUR/USD")

    grafico = datos.tail(100).set_index("fecha")

    st.line_chart(
        grafico[["close", "EMA50"]]
    )

    # --------------------------------------------------
    # BORRAR HISTORIAL
    # --------------------------------------------------

    if st.button("🗑️ Borrar historial y pendientes"):
        st.session_state.operaciones_nitro = []
        st.session_state.pendientes_nitro = []

        st.session_state.ultima_vela_revisada = (
            datos.iloc[-1]["fecha"].isoformat()
        )

        st.rerun()

    st.caption(
        "El historial se guarda en la sesión de Streamlit. "
        "Puede perderse si la sesión se reinicia."
    )

except requests.exceptions.RequestException as error:
    st.error(
        f"No se pudo conectar con Twelve Data: {error}"
    )

except Exception as error:
    st.error(
        f"Error al analizar el mercado: {error}"
    )

# --------------------------------------------------
# CHAT DE NITRO JUAN
# --------------------------------------------------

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
                        "Forex y opciones binarias. Responde "
                        "en español. No inventes precios ni "
                        "señales. Distingue datos históricos "
                        "y en vivo. Explica los riesgos y "
                        "nunca prometas ganancias."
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
            "Falta configurar OPENAI_API_KEY en Streamlit Secrets."
        )

    except Exception as error:
        st.error(
            f"Error en el chat: {error}"
        )

st.caption(
    "NITRO JUAN FOREX © 2026 | Twelve Data | "
    "Simulador educativo de opciones binarias"
)
