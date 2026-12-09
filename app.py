
import math
import streamlit as st
import pandas as pd
import requests
from streamlit_autorefresh import st_autorefresh
from openai import OpenAI

# ==================================================
# CONFIGURACION
# ==================================================

ZONA_HORARIA = "America/Bogota"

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
    "ni garantiza ganancias. Los precios del proveedor pueden "
    "diferir de los de IQ Option."
)

try:
    API_KEY = st.secrets["TWELVE_DATA_API_KEY"]
except Exception:
    API_KEY = ""

# ==================================================
# HORA COLOMBIANA
# ==================================================

def hora_colombia(fecha, formato="%Y-%m-%d %H:%M"):
    fecha_utc = pd.to_datetime(fecha, utc=True)
    return fecha_utc.tz_convert(
        ZONA_HORARIA
    ).strftime(formato)


# ==================================================
# ACTUALIZACION AUTOMATICA
# ==================================================

st_autorefresh(
    interval=1000,
    key="nitro_actualizacion"
)

# ==================================================
# CONFIGURACION DEL SIMULADOR
# ==================================================

st.sidebar.header("⚙️ Configuración del simulador")

vencimiento = st.sidebar.selectbox(
    "Tiempo de vencimiento",
    options=[1, 2, 3, 5],
    index=0,
    format_func=lambda x: f"{x} minuto(s)"
)

st.sidebar.caption(
    "Operaciones exclusivamente simuladas."
)

# ==================================================
# ESTADO DE LA SESION
# ==================================================

valores_iniciales = {
    "operaciones_nitro": [],
    "pendientes_nitro": [],
    "ultima_vela_revisada": None,
    "ultima_senal_registrada": None,
    "mensajes": [],
    "alertas_nitro": []
}

for clave, valor in valores_iniciales.items():
    if clave not in st.session_state:
        st.session_state[clave] = valor

# ==================================================
# DESCARGAR VELAS EUR/USD
# ==================================================

@st.cache_data(ttl=15, show_spinner=False)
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
            "Twelve Data no devolvió velas. "
            "Revisa tu API Key y los límites de tu cuenta."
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
    ).dt.floor("min")

    df = df.dropna(
        subset=["fecha", "open", "high", "low", "close"]
    )

    df = (
        df.sort_values("fecha")
        .drop_duplicates(
            subset=["fecha"],
            keep="last"
        )
        .reset_index(drop=True)
    )

    # Solo velas completamente cerradas.
    ahora = pd.Timestamp.now(tz="UTC")

    df = df[
        df["fecha"] + pd.Timedelta(minutes=1) <= ahora
    ]

    return df.reset_index(drop=True)


# ==================================================
# INDICADORES Y SEÑALES
# ==================================================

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
        alpha=1 / 14,
        adjust=False,
        min_periods=14
    ).mean()

    perdidas = (-cambio.clip(
        upper=0
    )).ewm(
        alpha=1 / 14,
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


# ==================================================
# RECUPERAR ULTIMA SEÑAL
# ==================================================

def recuperar_ultima_senal():

    registros = []

    for op in st.session_state.pendientes_nitro:
        if op.get("senal") in ["CALL", "PUT"]:
            registros.append((
                pd.Timestamp(op["fecha_senal"]),
                op["senal"]
            ))

    for op in st.session_state.operaciones_nitro:
        if op.get("Señal") in ["CALL", "PUT"]:
            registros.append((
                pd.to_datetime(
                    op["Fecha señal"],
                    utc=True
                ),
                op["Señal"]
            ))

    if registros:
        mas_reciente = max(
            registros,
            key=lambda x: x[0]
        )
        return mas_reciente[1]

    return st.session_state.ultima_senal_registrada


# ==================================================
# REGISTRAR SEÑALES CONFIRMADAS
# ==================================================

def registrar_senales(df, vencimiento):

    alertas_nuevas = []

    if df.empty:
        return alertas_nuevas

    ultima = st.session_state.ultima_vela_revisada

    if ultima is None:
        nuevas = df.tail(1)
    else:
        ultima = pd.Timestamp(ultima).floor("min")
        nuevas = df[df["fecha"] > ultima]

    ultima_senal = recuperar_ultima_senal()

    ids_existentes = {
        op.get("id")
        for op in st.session_state.pendientes_nitro
    }

    ids_existentes.update({
        op.get("ID")
        for op in st.session_state.operaciones_nitro
    })

    for _, vela in nuevas.iterrows():

        senal = vela["senal"]

        if senal not in ["CALL", "PUT"]:
            continue

        if senal == ultima_senal:
            continue

        fecha = vela["fecha"]
        identificador = f"{fecha.isoformat()}_{senal}"

        if identificador in ids_existentes:
            continue

        # La entrada se programa dos minutos después
        # del inicio de la vela de señal.
        # Esto deja tiempo para confirmar la señal
        # y avisar 30 segundos antes de la entrada.

        fecha_entrada = (
            fecha + pd.Timedelta(minutes=2)
        )

        st.session_state.pendientes_nitro.append({
            "id": identificador,
            "fecha_senal": fecha.isoformat(),
            "fecha_entrada": fecha_entrada.isoformat(),
            "senal": senal,
            "vencimiento": int(vencimiento),
            "precio_senal": float(vela["close"]),
            "estado": "PENDIENTE",
            "error": ""
        })

        ids_existentes.add(identificador)

        alerta = {
            "id": identificador,
            "fecha": fecha.isoformat(),
            "fecha_entrada": fecha_entrada.isoformat(),
            "senal": senal,
            "par": "EUR/USD",
            "precio_senal": round(
                float(vela["close"]),
                5
            ),
            "precio_entrada": None,
            "vencimiento": int(vencimiento),
            "aviso_30_segundos": False,
            "entrada_vencida": False
        }

        alertas_nuevas.append(alerta)

        ultima_senal = senal
        st.session_state.ultima_senal_registrada = senal

    st.session_state.ultima_vela_revisada = (
        df.iloc[-1]["fecha"].isoformat()
    )

    return alertas_nuevas


# ==================================================
# ACTUALIZAR PRECIO DE ENTRADA
# ==================================================

def actualizar_precios_alertas(df):

    if df.empty:
        return

    velas = {
        pd.Timestamp(fila["fecha"]): fila
        for _, fila in df.iterrows()
    }

    for alerta in st.session_state.alertas_nitro:

        fecha_entrada = pd.Timestamp(
            alerta["fecha_entrada"]
        ).floor("min")

        vela_entrada = velas.get(fecha_entrada)

        if vela_entrada is not None:
            alerta["precio_entrada"] = round(
                float(vela_entrada["open"]),
                5
            )


# ==================================================
# AVISO 30 SEGUNDOS ANTES
# ==================================================

def actualizar_avisos_preparacion():

    ahora = pd.Timestamp.now(tz="UTC")

    for alerta in st.session_state.alertas_nitro:

        fecha_entrada = pd.Timestamp(
            alerta["fecha_entrada"]
        )

        if fecha_entrada.tzinfo is None:
            fecha_entrada = fecha_entrada.tz_localize("UTC")

        segundos = (
            fecha_entrada - ahora
        ).total_seconds()

        # Aviso una sola vez.
        if 0 < segundos <= 30:

            if not alerta.get("aviso_30_segundos", False):

                st.toast(
                    f"PREPÁRATE: {alerta['senal']} EUR/USD. "
                    "Entrada en menos de 30 segundos.",
                    icon="⚡"
                )

                alerta["aviso_30_segundos"] = True

        # La hora de entrada ya pasó.
        if segundos <= 0:
            alerta["entrada_vencida"] = True


# ==================================================
# RESOLVER OPERACIONES SIMULADAS
# ==================================================

def resolver_operaciones(df):

    if df.empty:
        return

    velas = {
        fila["fecha"]: fila
        for _, fila in df.iterrows()
    }

    pendientes_restantes = []

    ids_finalizados = {
        op.get("ID")
        for op in st.session_state.operaciones_nitro
    }

    for operacion in st.session_state.pendientes_nitro:

        try:

            fecha_senal = pd.Timestamp(
                operacion["fecha_senal"]
            ).floor("min")

            fecha_entrada = pd.Timestamp(
                operacion["fecha_entrada"]
            ).floor("min")

            minutos = int(operacion["vencimiento"])

            fecha_salida = (
                fecha_entrada +
                pd.Timedelta(minutes=minutos - 1)
            )

            vela_entrada = velas.get(fecha_entrada)
            vela_salida = velas.get(fecha_salida)

            if (
                vela_entrada is None or
                vela_salida is None
            ):
                operacion["estado"] = "PENDIENTE"
                operacion["error"] = (
                    "Esperando las velas de entrada o salida."
                )

                pendientes_restantes.append(operacion)
                continue

            precio_entrada = float(
                vela_entrada["open"]
            )

            precio_salida = float(
                vela_salida["close"]
            )

            if operacion["senal"] == "CALL":

                if precio_salida > precio_entrada:
                    resultado = "GANADA"
                elif precio_salida < precio_entrada:
                    resultado = "PERDIDA"
                else:
                    resultado = "EMPATE"

            elif operacion["senal"] == "PUT":

                if precio_salida < precio_entrada:
                    resultado = "GANADA"
                elif precio_salida > precio_entrada:
                    resultado = "PERDIDA"
                else:
                    resultado = "EMPATE"

            else:
                operacion["error"] = "Señal desconocida."
                pendientes_restantes.append(operacion)
                continue

            registro = {
                "ID": operacion["id"],
                "Fecha señal": fecha_senal.isoformat(),
                "Fecha entrada": fecha_entrada.isoformat(),
                "Fecha salida": fecha_salida.isoformat(),
                "Señal": operacion["senal"],
                "Vencimiento": f"{minutos} minuto(s)",
                "Precio entrada": round(precio_entrada, 5),
                "Precio salida": round(precio_salida, 5),
                "Resultado": resultado
            }

            if registro["ID"] not in ids_finalizados:
                st.session_state.operaciones_nitro.append(
                    registro
                )

                ids_finalizados.add(registro["ID"])

        except Exception as error:

            operacion["estado"] = "PENDIENTE"
            operacion["error"] = str(error)

            pendientes_restantes.append(operacion)

    st.session_state.pendientes_nitro = pendientes_restantes


# ==================================================
# MERCADO EUR/USD
# ==================================================

st.divider()
st.header("📡 MERCADO EUR/USD EN VIVO")

if not API_KEY:
    st.error(
        "Falta TWELVE_DATA_API_KEY en Streamlit Secrets."
    )
    st.stop()

try:

    with st.spinner("Consultando datos EUR/USD..."):
        datos = obtener_velas(API_KEY)

    if len(datos) < 55:
        st.warning(
            "Todavía no hay suficientes velas cerradas "
            "para calcular EMA50."
        )
        st.stop()

    datos = calcular_indicadores(datos)

    resolver_operaciones(datos)

    alertas_nuevas = registrar_senales(
        datos,
        vencimiento
    )

    for alerta in alertas_nuevas:

        if alerta["senal"] == "CALL":
            st.toast(
                "SEÑAL CALL CONFIRMADA | EUR/USD",
                icon="🟢"
            )
        else:
            st.toast(
                "SEÑAL PUT CONFIRMADA | EUR/USD",
                icon="🔴"
            )

        st.session_state.alertas_nitro.insert(
            0,
            alerta
        )

    st.session_state.alertas_nitro = (
        st.session_state.alertas_nitro[:20]
    )

    actualizar_precios_alertas(datos)

    actualizar_avisos_preparacion()

    vela = datos.iloc[-1]

    hora_ultima_vela = hora_colombia(
        vela["fecha"]
    )

    st.caption(
        f"Última vela cerrada: {hora_ultima_vela} hora Colombia"
    )

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("EUR/USD", f"{vela['close']:.5f}")
    c2.metric("RSI 14", f"{vela['RSI']:.2f}")
    c3.metric("MACD", f"{vela['MACD']:.6f}")
    c4.metric("EMA 50", f"{vela['EMA50']:.5f}")

    # ==================================================
    # SEÑAL ACTUAL
    # ==================================================

    st.divider()
    st.header("🎯 SEÑAL DE NITRO JUAN")

    senal = vela["senal"]

    if senal == "CALL":
        st.success("🟢 CALL — SEÑAL CONFIRMADA")
    elif senal == "PUT":
        st.error("🔴 PUT — SEÑAL CONFIRMADA")
    else:
        st.warning("🟡 ESPERAR")

    st.write(
        "La señal se calcula con una vela cerrada. "
        "La entrada se programa para una vela posterior, "
        "para dar tiempo al aviso anticipado."
    )

    st.caption(
        "El filtro evita registrar señales CALL o PUT "
        "iguales consecutivamente. ESPERAR no reinicia el filtro."
    )

    # ==================================================
    # CONTADOR COLOMBIA
    # ==================================================

    st.divider()
    st.subheader("⏱️ PRÓXIMA VELA EUR/USD")

    ahora_colombia = pd.Timestamp.now(
        tz=ZONA_HORARIA
    )

    siguiente_vela = (
        ahora_colombia.floor("min") +
        pd.Timedelta(minutes=1)
    )

    segundos_restantes = max(
        0,
        math.ceil(
            (siguiente_vela - ahora_colombia).total_seconds()
        )
    )

    minutos_restantes = segundos_restantes // 60
    segundos = segundos_restantes % 60

    st.metric(
        "Tiempo para la siguiente vela",
        f"{minutos_restantes:02d}:{segundos:02d}"
    )

    st.caption(
        f"Hora actual de Colombia: "
        f"{ahora_colombia.strftime('%Y-%m-%d %H:%M:%S')}"
    )

    st.info(
        "El contador sigue la hora colombiana. "
        "Los datos de Twelve Data pueden llegar con retraso."
    )

    # ==================================================
    # CENTRO DE ALERTAS
    # ==================================================

    st.divider()
    st.header("🔔 CENTRO DE ALERTAS")

    if st.session_state.alertas_nitro:

        for alerta in st.session_state.alertas_nitro[:10]:

            fecha_local = hora_colombia(
                alerta["fecha"],
                "%H:%M"
            )

            entrada_local = hora_colombia(
                alerta["fecha_entrada"],
                "%H:%M"
            )

            precio_entrada = alerta.get(
                "precio_entrada"
            )

            if alerta["senal"] == "CALL":
                st.success("🟢 NUEVA SEÑAL CALL")
            else:
                st.error("🔴 NUEVA SEÑAL PUT")

            segundos_entrada = (
                pd.Timestamp(alerta["fecha_entrada"]) -
                pd.Timestamp.now(tz="UTC")
            ).total_seconds()

            if 0 < segundos_entrada <= 30:

                st.warning(
                    "⚡ PREPÁRATE PARA ENTRAR — "
                    f"{alerta['senal']} | "
                    f"Faltan {math.ceil(segundos_entrada)} segundos"
                )

            elif segundos_entrada > 30:

                st.info(
                    "⏳ Entrada programada. "
                    "El aviso aparecerá 30 segundos antes."
                )

            else:

                st.error(
                    "⛔ ENTRADA VENCIDA — "
                    "No utilizar esta señal tarde."
                )

            a, b = st.columns(2)

            with a:

                st.write("**Par**")
                st.write("EUR/USD")

                st.write("**Precio de entrada**")

                if precio_entrada is not None:
                    st.write(f"`{precio_entrada:.5f}`")
                else:
                    st.write("Esperando precio de la vela de entrada...")

                st.write("**Hora de señal**")
                st.write(fecha_local)

            with b:

                st.write("**Hora de entrada**")
                st.write(entrada_local)

                st.write("**Vencimiento**")
                st.write(
                    f"{alerta['vencimiento']} minuto(s)"
                )

                st.write("**Estado del precio**")

                if precio_entrada is not None:
                    st.write("Precio de entrada registrado")
                else:
                    st.write("Pendiente de confirmación")

            st.divider()

    else:

        st.info(
            "Todavía no hay alertas nuevas. "
            "NITRO JUAN avisará cuando registre una señal."
        )

    st.caption(
        "Horas de Colombia. El precio de entrada corresponde "
        "a la apertura de la vela programada según Twelve Data."
    )

    # ==================================================
    # OPERACIONES PENDIENTES
    # ==================================================

    st.divider()
    st.header("⌛ OPERACIONES EN ESPERA")

    pendientes = st.session_state.pendientes_nitro

    if pendientes:

        tabla_pendientes = []

        for op in pendientes:

            tabla_pendientes.append({
                "Fecha señal (Colombia)": hora_colombia(
                    op["fecha_senal"]
                ),
                "Entrada (Colombia)": hora_colombia(
                    op["fecha_entrada"]
                ),
                "Señal": op["senal"],
                "Vencimiento": op["vencimiento"],
                "Precio de señal": round(
                    op["precio_senal"],
                    5
                ),
                "Estado": op["estado"],
                "Detalle": op.get("error", "")
            })

        st.dataframe(
            pd.DataFrame(tabla_pendientes),
            use_container_width=True,
            hide_index=True
        )

    else:

        st.info("No hay operaciones pendientes.")

    # ==================================================
    # RESULTADOS
    # ==================================================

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

        ganadas = (
            historial["Resultado"] == "GANADA"
        ).sum()

        perdidas = (
            historial["Resultado"] == "PERDIDA"
        ).sum()

        empates = (
            historial["Resultado"] == "EMPATE"
        ).sum()

        total = len(historial)

        a, b, c, d = st.columns(4)

        a.metric("Operaciones", total)
        b.metric("Ganadas", int(ganadas))
        c.metric("Perdidas", int(perdidas))
        d.metric("Empates", int(empates))

        evaluadas = ganadas + perdidas

        if evaluadas > 0:

            acierto = ganadas / evaluadas * 100

            st.metric(
                "Porcentaje de acierto (sin empates)",
                f"{acierto:.2f}%"
            )

        st.subheader("📚 Historial de operaciones")

        historial_mostrar = historial.iloc[::-1].copy()

        for columna in [
            "Fecha señal",
            "Fecha entrada",
            "Fecha salida"
        ]:

            if columna in historial_mostrar.columns:

                historial_mostrar[columna] = (
                    historial_mostrar[columna].apply(
                        hora_colombia
                    )
                )

        historial_mostrar = historial_mostrar.rename(
            columns={
                "Fecha señal": "Fecha señal (Colombia)",
                "Fecha entrada": "Fecha entrada (Colombia)",
                "Fecha salida": "Fecha salida (Colombia)"
            }
        )

        st.dataframe(
            historial_mostrar,
            use_container_width=True,
            hide_index=True
        )

        st.download_button(
            "📥 Descargar historial CSV",
            data=historial_mostrar.to_csv(
                index=False
            ).encode("utf-8"),
            file_name="nitro_juan_historial_colombia.csv",
            mime="text/csv"
        )

    # ==================================================
    # GRAFICO
    # ==================================================

    st.divider()
    st.header("📈 ÚLTIMAS 100 VELAS EUR/USD")

    grafico = datos.tail(100).copy()

    grafico["fecha"] = (
        grafico["fecha"].dt.tz_convert(
            ZONA_HORARIA
        )
    )

    grafico = grafico.set_index("fecha")

    st.line_chart(
        grafico[["close", "EMA50"]]
    )

    # ==================================================
    # BORRAR HISTORIAL
    # ==================================================

    st.divider()

    if st.button("🗑️ Borrar historial y pendientes"):

        st.session_state.operaciones_nitro = []
        st.session_state.pendientes_nitro = []
        st.session_state.alertas_nitro = []
        st.session_state.ultima_senal_registrada = None

        st.session_state.ultima_vela_revisada = (
            datos.iloc[-1]["fecha"].isoformat()
        )

        st.rerun()

    st.caption(
        "El historial y las alertas viven en la sesión de Streamlit. "
        "Si la sesión se reinicia, los registros pueden perderse."
    )

except requests.exceptions.RequestException as error:

    st.error(
        f"No se pudo conectar con Twelve Data: {error}"
    )

except Exception as error:

    st.error(
        f"Error al analizar el mercado: {error}"
    )

# ==================================================
# CHAT NITRO JUAN
# ==================================================

st.divider()
st.header("💬 HABLA CON NITRO JUAN")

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
                        "en español. No inventes cotizaciones "
                        "ni señales. Explica los riesgos y "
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
            "Falta OPENAI_API_KEY en Streamlit Secrets."
        )

    except Exception as error:

        st.error(
            f"Error en el chat: {error}"
        )

st.caption(
    "NITRO JUAN FOREX © 2026 | Twelve Data | "
    "Simulador educativo | Horario Colombia"
)
