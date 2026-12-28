# AgroGuardian - pantalla temporal de mantenimiento.
# Reemplaza temporalmente el contenido de completo.py; conservar el original.
# No consulta Supabase, no autentica usuarios y no procesa pagos.
import streamlit as st
from pathlib import Path

st.set_page_config(
    page_title="AgroGuardian | Mantenimiento",
    page_icon="🌱",
    layout="centered",
    initial_sidebar_state="collapsed",
)

st.markdown("""
<style>
.stApp {
    background: radial-gradient(ellipse at 50% 0%, #20463b 0%, #102721 56%, #0d1d19 100%);
    color: #f2f8ed;
}
[data-testid="stSidebar"], [data-testid="stToolbar"] {display:none;}
.block-container { max-width: 580px; padding-top: 3.5rem; padding-bottom: 3rem; }
.ag-maint { padding: 2rem 1.6rem; border: 1px solid #3e6955; border-radius: 1.3rem;
    background: #17342b; text-align:center; box-shadow: 0 14px 40px #07171077; }
.ag-maint h1 { color:#eff8ec; font-size: clamp(1.6rem, 5vw, 2.3rem); 
    margin: 0 0 .5rem; line-height:1.15; }
.ag-maint h2 { color:#e9f4e7; font-size:1.4rem; margin:1.1rem 0 .65rem; }
.ag-maint p { color:#c9dbcc; line-height:1.6; margin:.7rem 0; }
.ag-brand {color:#a8d995; font-size:.78rem; letter-spacing:.12em; font-weight:650;}
.ag-status { display:inline-block; border-radius:2rem; background:#385742; 
    color:#d4eeaa; font-weight:600; padding:.45rem .9rem; margin-top:1rem; }
.ag-line { border:0; border-top:1px solid #466455; margin:1.4rem 0; }
.ag-maint a { color:#c5e7aa; text-decoration:underline; }
@media(max-width: 550px) {
    .block-container { padding-top: 2rem; padding-left: 1rem; padding-right: 1rem; }
    .ag-maint { padding:1.5rem 1rem; }
}
</style>
""", unsafe_allow_html=True)

logo = Path(__file__).resolve().parent / "logo1.png"
if logo.is_file():
    _, middle, _ = st.columns([1, 1, 1])
    with middle:
        st.image(str(logo), width=110)

st.markdown("""
<section class="ag-maint" aria-label="AgroGuardian en mantenimiento">
  <h1>AgroGuardian</h1>
  <div class="ag-brand">CASSANDRA-AGRIS · PRECISION LAB</div>
  <div class="ag-status">Mantenimiento programado</div>
  <h2>Estamos mejorando AgroGuardian</h2>
  <p>Temporalmente no se puede ingresar a la plataforma.
  Estamos trabajando para fortalecer la seguridad y mejorar la experiencia del productor.</p>
  <p>Durante esta etapa no se realizan nuevos registros ni cobros desde esta pantalla.</p>
  <hr class="ag-line">
  <p><strong>Ciencia para anticipar.<br>Tecnología para decidir.</strong></p>
  <p><a href="https://www.cassandra-agris.com" target="_blank" rel="noopener noreferrer">www.cassandra-agris.com</a></p>
</section>
""", unsafe_allow_html=True)

st.stop()
