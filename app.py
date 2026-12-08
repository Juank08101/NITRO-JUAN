
import streamlit as st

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

st.success("¡NITRO JUAN está funcionando!")

nombre = st.text_input("¿Cómo te llamas?")

if nombre:
    st.write(f"¡Hola, {nombre}! Bienvenido a NITRO JUAN.")

pregunta = st.text_input("Escribe tu mensaje")

if st.button("Enviar"):
    if pregunta:
        st.write("NITRO JUAN: ¡Hola! He recibido tu mensaje:")
        st.write(pregunta)

st.caption("NITRO JUAN © 2026")
