
import streamlit as st
from openai import OpenAI

st.set_page_config(
    page_title="NITRO JUAN",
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

st.title("⚡ NITRO JUAN")
st.subheader("Tu asistente inteligente personal")

st.success("¡NITRO JUAN está listo para conversar!")

if "mensajes" not in st.session_state:
    st.session_state.mensajes = []

for mensaje in st.session_state.mensajes:
    with st.chat_message(mensaje["role"]):
        st.markdown(mensaje["content"])

pregunta = st.chat_input("Escribe tu mensaje a NITRO JUAN...")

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
                        "Eres NITRO JUAN, un asistente inteligente, "
                        "amable y útil. Responde siempre en español. "
                        "Procura responder de forma clara y breve."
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
        st.error("Falta configurar la clave API de OpenAI en Streamlit.")
    except Exception as error:
        st.error(f"No se pudo obtener la respuesta: {error}")

st.caption("NITRO JUAN © 2026")
