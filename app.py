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
