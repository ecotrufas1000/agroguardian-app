import io
import datetime
import json
import os
import base64
import socket
 
import numpy as np
import cfgrib
import requests
import pandas as pd
import matplotlib.pyplot as plt
import folium
from folium.plugins import HeatMap
from streamlit_folium import folium_static
import streamlit as st
 
# ================= CONFIGURACIÓN GENERAL =================
st.set_page_config(
    page_title="AgroGuardian 24/7",
    layout="wide",
    page_icon="🚜"
)
 
# ================= DATOS BASE =================
LAT, LON = -38.298, -58.208
API_KEY = st.secrets.get("OPENWEATHER_API_KEY")
BITACORA_JSON = "bitacora_campo.json"
WIDGET_MODE = st.query_params.get("widget") == "1"
 
if not WIDGET_MODE:
    st.header("📖 Bitácora de Campo (desde Telegram)")
    st.caption(f"Script en ejecución: `{os.path.basename(__file__)}`")
 
    if os.path.exists(BITACORA_JSON):
        with open(BITACORA_JSON, "r", encoding="utf-8") as f:
            bitacora = json.load(f)
 
        for uid, eventos in bitacora.items():
            with st.expander(f"👤 Usuario {uid}"):
                for e in reversed(eventos[-20:]):
                    st.markdown(
                        f"**{e['fecha']}** | 🌾 {e['lote']} | 🌱 {e['cultivo']}  \n"
                        f"_{e['tipo']}_ → {e['detalle']}"
                    )
    else:
        st.info("Aún no hay eventos registrados desde el bot.")
 
if not API_KEY:
    st.warning("AgroGuardian: falta configurar OPENWEATHER_API_KEY.") if WIDGET_MODE else st.error("❌ Falta configurar la API Key de OpenWeather")
    st.stop()
 
# ================= FUNCIONES =================
def obtener_direccion_cardinal(grados):
    direcciones = ["N","NNE","NE","ENE","E","ESE","SE","SSE",
                   "S","SSO","SO","OSO","O","ONO","NO","NNO"]
    return direcciones[int((grados + 11.25) / 22.5) % 16]
 
@st.cache_data(ttl=600)
def traer_datos_pro(lat, lon):
    datos = {
        "temp": 0.0, "hum": 0, "presion": 1013,
        "v_vel": 0.0, "v_dir": 0,
        "etc": 4.0, "lluvia_est": 0.0, "descripcion": ""
    }
    try:
        r = requests.get(
            f"https://api.openweathermap.org/data/2.5/weather"
            f"?lat={lat}&lon={lon}&appid={API_KEY}&units=metric&lang=es",
            timeout=5
        ).json()
 
        if "main" in r:
            datos["temp"] = r["main"]["temp"]
            datos["descripcion"] = r.get("weather", [{}])[0].get("description", "")
            datos["hum"] = r["main"]["humidity"]
            datos["presion"] = r["main"]["pressure"]
            datos["v_vel"] = round(r["wind"]["speed"] * 3.6, 1)
            datos["v_dir"] = r["wind"]["deg"]
    except Exception:
        pass
    return datos
 
@st.cache_data(ttl=3300)
def get_sentinel_token() -> str | None:
    """
    Obtiene un token OAuth para Sentinel Hub (client credentials).
    Requiere `SENTINEL_CLIENT_ID` y `SENTINEL_CLIENT_SECRET` en `st.secrets`.
    """
    cid = st.secrets.get("SENTINEL_CLIENT_ID")
    csec = st.secrets.get("SENTINEL_CLIENT_SECRET")
    if not cid or not csec:
        return None
 
    url = "https://services.sentinel-hub.com/auth/realms/main/protocol/openid-connect/token"
    try:
        r = requests.post(
            url,
            data={"grant_type": "client_credentials"},
            auth=(cid, csec),
            timeout=20,
        )
        if r.status_code == 200:
            return r.json().get("access_token")
        return None
    except Exception:
        return None
 
def get_sentinel_process_png(
    token: str,
    evalscript: str,
    bbox_epsg4326: list[float],
    *,
    time_from: str,
    time_to: str,
    maxcc: int = 20,
    width: int = 768,
    height: int = 768,
) -> tuple[bytes | None, str | None]:
    """
    Llama a Sentinel Hub Process API y devuelve PNG (bytes).
    bbox_epsg4326 = [minLon, minLat, maxLon, maxLat]
    """
    url = "https://services.sentinel-hub.com/api/v1/process"
    payload = {
        "input": {
            "bounds": {
                "bbox": bbox_epsg4326,
                "properties": {"crs": "http://www.opengis.net/def/crs/EPSG/0/4326"},
            },
            "data": [
                {
                    "type": "sentinel-2-l2a",
                    "dataFilter": {
                        "timeRange": {"from": time_from, "to": time_to},
                        "maxCloudCoverage": maxcc,
                        "mosaickingOrder": "leastCC",
                    },
                }
            ],
        },
        "output": {
            "width": width,
            "height": height,
            "responses": [{"identifier": "default", "format": {"type": "image/png"}}],
        },
        "evalscript": evalscript,
    }
    headers = {"Authorization": f"Bearer {token}", "Accept": "image/png"}
    try:
        r = requests.post(url, headers=headers, json=payload, timeout=60)
        if r.status_code == 200:
            return r.content, None
        err_text = r.text
        if err_text and len(err_text) > 1500:
            err_text = err_text[:1500] + "…"
        return None, f"HTTP {r.status_code}: {err_text or 'sin detalle'}"
    except Exception:
        return None, "Error de red/timeout llamando a Sentinel Hub"
 
@st.cache_data(ttl=600)
def obtener_pronostico():
    try:
        r = requests.get(
            f"https://api.openweathermap.org/data/2.5/forecast"
            f"?lat={LAT}&lon={LON}&appid={API_KEY}&units=metric&lang=es",
            timeout=5
        ).json()
 
        diario = {}
        for i in r["list"]:
            fecha = i["dt_txt"].split(" ")[0]
            temp = i["main"]["temp"]
            desc = i["weather"][0]["description"]
            if fecha not in diario:
                diario[fecha] = {"min": temp, "max": temp, "desc": desc}
            else:
                diario[fecha]["min"] = min(diario[fecha]["min"], temp)
                diario[fecha]["max"] = max(diario[fecha]["max"], temp)
 
        dias = ["Lun","Mar","Mié","Jue","Vie","Sáb","Dom"]
        salida = []
        for f, v in list(diario.items())[:5]:
            d = datetime.datetime.strptime(f, "%Y-%m-%d")
            salida.append({
                "f": f"{dias[d.weekday()]} {d.day}",
                "min": round(v["min"],1),
                "max": round(v["max"],1),
                "d": v["desc"].capitalize()
            })
        return salida
    except Exception:
        return []
 
# ================= DATOS INICIALES =================
clima = traer_datos_pro(LAT, LON)

# ================= WIDGET METEOROLÓGICO PARA WIX =================
if WIDGET_MODE:
    clima_widget = traer_datos_pro(LAT, LON)
    pronostico_widget = obtener_pronostico()
    logo_data = "data:image/jpeg;base64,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"

    def icono_tiempo(descripcion):
        d = (descripcion or "").lower()
        if "torment" in d: return "⛈️"
        if "lluv" in d: return "🌧️"
        if "nieve" in d: return "❄️"
        if "nube" in d: return "☁️"
        if "niebla" in d or "bruma" in d: return "🌫️"
        return "☀️"

    pronostico_html = ""
    for p in pronostico_widget:
        pronostico_html += (
            '<div class="day">'
            f'<span class="day-name">{p["f"]}</span>'
            f'<span class="day-icon">{icono_tiempo(p["d"])}</span>'
            f'<span class="day-temp">{p["max"]:.0f}° <small>/ {p["min"]:.0f}°</small></span>'
            f'<span class="day-desc">{p["d"]}</span>'
            '</div>'
        )
    if not pronostico_html:
        pronostico_html = '<div class="forecast-empty">Pronóstico temporalmente no disponible.</div>'

    direccion = obtener_direccion_cardinal(clima_widget["v_dir"])
    actualizado = datetime.datetime.now().strftime("%d/%m/%Y · %H:%M")

    st.markdown("""
    <style>
      #MainMenu, footer, header, [data-testid="stToolbar"],
      [data-testid="stDecoration"], [data-testid="stStatusWidget"] {display:none !important;}
      .block-container {padding: .5rem .65rem .7rem !important; max-width: 100% !important;}
      [data-testid="stAppViewContainer"] {background: transparent;}
      .agw {font-family:Arial,sans-serif;color:#eaf3ff;background:linear-gradient(145deg,#071735,#102c5c);
        border:1px solid rgba(123,170,235,.28);border-radius:20px;overflow:hidden;box-shadow:0 12px 32px rgba(4,18,46,.22);}
      .agw-head {display:flex;align-items:center;gap:13px;padding:16px 18px;background:linear-gradient(110deg,#0b1e43,#173f85);border-bottom:1px solid rgba(255,255,255,.1);}
      .agw-logo {width:60px;height:60px;object-fit:cover;border-radius:13px;background:#0a1b3e;}
      .agw-brand {font-size:20px;font-weight:800;letter-spacing:.4px;margin:0;color:#fff;}
      .agw-sub {font-size:10px;color:#b8d6ff;margin-top:4px;letter-spacing:.8px;}
      .agw-live {margin-left:auto;font-size:10px;font-weight:800;color:#c6f7d5;background:#145b43;border:1px solid #23845f;padding:6px 9px;border-radius:20px;white-space:nowrap;}
      .agw-body {padding:16px 18px;}
      .agw-location {font-size:12px;color:#b8c9e2;margin-bottom:12px;}
      .agw-current {display:flex;align-items:center;gap:14px;margin-bottom:16px;}
      .agw-temp {font-size:46px;line-height:1;font-weight:800;color:#fff;letter-spacing:-2px;}
      .agw-condition {font-size:12px;color:#c8d9f2;margin-top:7px;}
      .agw-metrics {display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;}
      .agw-metric {background:rgba(255,255,255,.075);border:1px solid rgba(255,255,255,.09);border-radius:12px;padding:10px;min-width:0;}
      .agw-metric-label {font-size:10px;color:#b7cbe8;margin-bottom:6px;}
      .agw-metric-value {font-size:16px;font-weight:750;color:#fff;white-space:nowrap;}
      .agw-divider {height:1px;background:rgba(255,255,255,.13);margin:16px 0 12px;}
      .agw-section {font-size:12px;font-weight:800;letter-spacing:.7px;color:#fff;margin-bottom:10px;}
      .agw-forecast {display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:7px;}
      .day {text-align:center;background:rgba(255,255,255,.055);border-radius:10px;padding:9px 3px;min-width:0;}
      .day-name {display:block;font-size:10px;color:#c0d2ec;font-weight:700;}
      .day-icon {display:block;font-size:20px;margin:6px 0;}
      .day-temp {display:block;font-size:13px;color:#fff;font-weight:800;}
      .day-temp small {font-size:10px;color:#b7cbe8;font-weight:500;}
      .day-desc {display:block;font-size:9px;color:#b7cbe8;margin-top:5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
      .forecast-empty {font-size:12px;color:#b7cbe8;}
      .agw-foot {display:flex;align-items:center;justify-content:space-between;gap:10px;margin-top:14px;}
      .agw-updated {font-size:10px;color:#9fb5d5;}
      .agw-link {display:inline-block;background:#f28a2e;color:#102449 !important;text-decoration:none !important;font-size:11px;font-weight:900;padding:10px 14px;border-radius:9px;white-space:nowrap;}
      @media(max-width:520px) {
        .agw-head {padding:12px;} .agw-logo {width:48px;height:48px;}
        .agw-brand {font-size:17px;} .agw-body {padding:13px;}
        .agw-temp {font-size:39px;} .agw-metrics {grid-template-columns:repeat(2,minmax(0,1fr));}
        .agw-forecast {gap:4px;} .day {padding:8px 2px;} .day-desc {font-size:8px;}
        .agw-foot {align-items:flex-start;flex-direction:column;}
      }
    </style>
    """, unsafe_allow_html=True)

    st.markdown(f"""
    <section class="agw">
      <div class="agw-head">
        <img class="agw-logo" src="{logo_data}" alt="Logo AgroGuardian">
        <div>
          <div class="agw-brand">AGROGUARDIAN</div>
          <div class="agw-sub">CASSANDRA AGRIS · MONITOREO AGROCLIMÁTICO</div>
        </div>
        <span class="agw-live">● EN LÍNEA</span>
      </div>
      <div class="agw-body">
        <div class="agw-location">📍 Estación AgroGuardian · {LAT:.3f}, {LON:.3f}</div>
        <div class="agw-current">
          <div style="font-size:44px">{icono_tiempo(clima_widget.get("descripcion", ""))}</div>
          <div>
            <div class="agw-temp">{clima_widget["temp"]:.1f}°C</div>
            <div class="agw-condition">Condiciones actuales · OpenWeather</div>
          </div>
        </div>
        <div class="agw-metrics">
          <div class="agw-metric"><div class="agw-metric-label">HUMEDAD</div><div class="agw-metric-value">{clima_widget["hum"]}%</div></div>
          <div class="agw-metric"><div class="agw-metric-label">VIENTO</div><div class="agw-metric-value">{clima_widget["v_vel"]:.1f} km/h</div></div>
          <div class="agw-metric"><div class="agw-metric-label">DIRECCIÓN</div><div class="agw-metric-value">{direccion}</div></div>
          <div class="agw-metric"><div class="agw-metric-label">PRESIÓN</div><div class="agw-metric-value">{clima_widget["presion"]} hPa</div></div>
        </div>
        <div class="agw-divider"></div>
        <div class="agw-section">PRONÓSTICO · PRÓXIMOS DÍAS</div>
        <div class="agw-forecast">{pronostico_html}</div>
        <div class="agw-foot">
          <span class="agw-updated">Consulta: {actualizado} · Datos en caché hasta 10 min</span>
          <a class="agw-link" href="https://agroguardian-app-eowdpzknk8ybcuyf78gmq.streamlit.app/" target="_blank" rel="noopener">ABRIR AGROGUARDIAN ↗</a>
        </div>
      </div>
    </section>
    """, unsafe_allow_html=True)
    st.stop()

 
# ================= SIDEBAR =================
with st.sidebar:
    st.caption(f"Script en ejecución: `{os.path.basename(__file__)}`")
    st.markdown("""
    <div style="background:#26A69A;padding:12px;border-radius:10px;color:white;text-align:center">
        <h3> AGROGUARDIAN</h3>
        <small>Sistema activo 24/7</small>
    </div>
 
    <style>
        div[role="radiogroup"] {
            display: flex;
            flex-direction: column;
            gap: 0px;
        }
        div[role="radiogroup"] > label {
            display: flex;
            align-items: center;
            width: 100%;
            box-sizing: border-box;
            padding: 2px 12px;
            border-radius: 10px;
            margin-bottom: 8px;
            font-weight: 600;
            font-size: 14px;
            cursor: pointer;
            color: white;
            background: linear-gradient(to bottom, #a8e6a2, #4caf50);
            transition: all 0.2s ease;
        }
        div[role="radiogroup"] > label div:first-child {
            margin-right: 10px;
        }
        div[role="radiogroup"] > label:hover {
            background: linear-gradient(to bottom, #b4f0b0, #57b657);
        }
        div[role="radiogroup"] > label[data-checked="true"] {
            background: linear-gradient(to bottom, #4caf50, #2e7d32);
        }
    </style>
    """, unsafe_allow_html=True)
 
    menu = st.radio(
        "MENÚ",
        ["📊 Monitoreo Total", "🛰️ Índices Satelitales", "💧 Balance Hídrico",
         "⛈️ Radar Granizo", "❄️ Heladas", "📝 Bitácora"],
        index=0,
        label_visibility="collapsed"
    )
 
    if st.button("🔄 Actualizar"):
        st.rerun()
 
# ================= PÁGINAS =================
 
# ---------- MONITOREO TOTAL ----------
if menu == "📊 Monitoreo Total":
    st.markdown("""
    <div style="
        background: linear-gradient(135deg, #26A69A, #00897B);
        padding: 20px 40px;
        border-radius: 50px;
        color: white;
        text-align: center;
        margin-bottom: 25px;
        box-shadow: 0px 4px 10px rgba(0,0,0,0.1);
    ">
        <h1 style="color: white; margin: 0; padding: 0; font-size: 28px;">🚜 AgroGuardian 24/7</h1>
        <p style="color: white; margin: 5px 0 0 0; opacity: 0.9; font-size: 16px;">Monitoreo Inteligente del agroclima</p>
    </div>
    """, unsafe_allow_html=True)
 
    d_viento = obtener_direccion_cardinal(clima["v_dir"])
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Temperatura", f"{clima['temp']} °C")
    c2.metric("Humedad", f"{clima['hum']} %")
    c3.metric("Viento", f"{clima['v_vel']} km/h", d_viento)
    c4.metric("Presión", f"{clima['presion']} hPa")
    c5.metric("Estado", "OK")
 
    st.divider()
 
    st.subheader("🗺️ CENTRO DE MONITOREO GEOPRESENCIAL")
    m = folium.Map(location=[LAT, LON], zoom_start=15, control_scale=True)
 
    folium.TileLayer(
        tiles='https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
        attr='Esri',
        name='Vista Satelital (HD)',
        overlay=False
    ).add_to(m)
 
    folium.Marker([LAT, LON], icon=folium.Icon(color="purple", icon="leaf")).add_to(m)
    folium.LayerControl().add_to(m)
    folium_static(m, width=700, height=400)
 
    st.subheader("📅 Pronóstico")
    for p in obtener_pronostico():
        st.write(f"**{p['f']}** {p['min']}° / {p['max']}°")
        st.caption(p["d"])
 
    st.subheader("🌧️ Radar meteorológico")
    windy_link = f"https://www.windy.com/-Radar-radar?radar,{LAT},{LON},8"
    st.markdown(f"""
    <div style="display:flex;justify-content:center;margin-top:25px">
        <a href="{windy_link}" target="_blank"
        style="background:#2563eb;color:white;padding:18px 34px;
        border-radius:14px;font-weight:700;text-decoration:none;">
        🌧️ Abrir radar Windy
        </a>
    </div>
    <p style="text-align:center;color:#555;font-size:0.85rem">
    Se abre en una nueva pestaña (recomendado)
    </p>
    """, unsafe_allow_html=True)
 
    st.divider()
 
# ---------- ÍNDICES SATELITALES ----------
elif menu == "🛰️ Índices Satelitales":
    st.subheader("🛰️ Índices Satelitales (Sentinel-2)")
    st.caption("NDVI/NDWI calculados al vuelo con Sentinel Hub Process API.")
 
    token = get_sentinel_token()
    if not token:
        st.error("Faltan credenciales de Sentinel Hub. Configurá `SENTINEL_CLIENT_ID` y `SENTINEL_CLIENT_SECRET` en `st.secrets`.")
        st.stop()
 
    evalscripts = {
        "🌿 NDVI (Vegetación)": """
//VERSION=3
function setup() { return { input: ["B04","B08"], output: { bands: 4 } } }
function evaluatePixel(s) {
  let val = (s.B08 - s.B04) / (s.B08 + s.B04);
  if (val < 0.1) return [0.5, 0.5, 0.5, 1.0];
  else if (val < 0.2) return [0.9, 0.1, 0.1, 1.0];
  else if (val < 0.4) return [1.0, 0.8, 0.2, 1.0];
  else return [0.0, 0.4, 0.0, 1.0];
}
""",
        "💧 NDWI (Humedad)": """
//VERSION=3
function setup() { return { input: ["B03","B08"], output: { bands: 4 } } }
function evaluatePixel(s) {
  let val = (s.B03 - s.B08) / (s.B03 + s.B08);
  if (val > 0.1) return [0.0, 0.0, 0.8, 1.0];
  else if (val > 0.0) return [0.2, 0.6, 1.0, 1.0];
  else return [0.8, 0.4, 0.1, 1.0];
}
""",
    }
 
    cpos1, cpos2, cpos3, cpos4 = st.columns([1, 1, 1, 1])
    with cpos1:
        indice_sel = st.selectbox("Índice", list(evalscripts.keys()))
    with cpos2:
        lat = st.number_input("Lat", value=float(LAT), format="%.6f")
    with cpos3:
        lon = st.number_input("Lon", value=float(LON), format="%.6f")
    with cpos4:
        maxcc = st.slider("Nubosidad máx. (%)", 0, 90, 35, step=5)
 
    area = st.slider(
        "Tamaño del área (grados aprox.)",
        0.005, 0.20, 0.04, step=0.005,
        help="Si el overlay sale transparente, probá aumentar el tamaño (ej: 0.08–0.12).",
    )
 
    hoy = datetime.date.today()
    col_f1, col_f2 = st.columns(2)
    with col_f1:
        f_desde = st.date_input("Desde", value=hoy - datetime.timedelta(days=30))
    with col_f2:
        f_hasta = st.date_input("Hasta", value=hoy)
 
    time_from = f"{f_desde.isoformat()}T00:00:00Z"
    time_to   = f"{f_hasta.isoformat()}T23:59:59Z"
    bbox = [lon - area, lat - area, lon + area, lat + area]
 
    if st.button("🛰️ Mostrar índice", type="primary"):
        with st.spinner("Consultando Sentinel-2 y renderizando..."):
            img_bytes, err = get_sentinel_process_png(
                token, evalscripts[indice_sel], bbox,
                time_from=time_from, time_to=time_to, maxcc=maxcc,
            )
 
        if not img_bytes:
            st.warning("No se pudo obtener imagen para ese lugar/rango.")
            if err:
                st.code(err)
        else:
            data_url = "data:image/png;base64," + base64.b64encode(img_bytes).decode("utf-8")
            m = folium.Map(location=[lat, lon], zoom_start=13, control_scale=True)
            folium.TileLayer(
                tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
                attr="Esri", name="Vista Satelital (HD)", overlay=False,
            ).add_to(m)
            bounds = [[bbox[1], bbox[0]], [bbox[3], bbox[2]]]
            folium.raster_layers.ImageOverlay(
                image=data_url, bounds=bounds, opacity=0.75, name=indice_sel,
            ).add_to(m)
            folium.Marker([lat, lon], tooltip="Punto de referencia").add_to(m)
            m.fit_bounds(bounds)
            folium.LayerControl(collapsed=False).add_to(m)
            folium_static(m, width=900, height=520)
 
# ---------- BALANCE HÍDRICO ----------
elif menu == "💧 Balance Hídrico":
    st.title("💧 Balance Hídrico — CFSv2 NOAA")
    st.caption(
        "Datos: NCEP CFSv2 · Variables: Precipitación (prate), "
        "Humedad de suelo 10-40 cm (soilm2), Escurrimiento (runoff)"
    )
 
    col_a, col_b, col_c = st.columns(3)
    with col_a:
        lat_u = st.number_input("Latitud", value=float(LAT), format="%.4f",
                                min_value=-90.0, max_value=90.0)
    with col_b:
        lon_u = st.number_input("Longitud", value=float(LON), format="%.4f",
                                min_value=-180.0, max_value=180.0)
    with col_c:
        area_deg = st.slider("Radio del área (grados)", 2, 12, 6, step=1,
                             help="Tamaño de la región a visualizar alrededor del punto")
 
    col_d, col_e = st.columns(2)
    with col_d:
        fecha_sel = st.date_input(
            "Fecha del pronóstico",
            value=datetime.date.today() - datetime.timedelta(days=2),
            min_value=datetime.date(2011, 4, 1),
            max_value=datetime.date.today(),
            help="CFSv2 genera pronósticos 4 veces al día (00, 06, 12, 18 UTC). "
                 "Solo los últimos 7 días están en el archivo rotante de NOMADS."
        )
    with col_e:
        ciclo_h = st.selectbox("Ciclo horario (UTC)", ["00", "06", "12", "18"], index=0)
 
    miembro = "01"
 
    # ── ÚNICA definición de descargar_grb2 ──────────────────
    @st.cache_data(ttl=3600, show_spinner=False)
    def descargar_grb2(variable: str, fecha_str: str, ciclo: str, miembro: str) -> bytes | None:
        """
        Descarga un archivo .daily.grb2 del CFSv2 desde NOMADS.
        Retorna bytes o None si falla.
        """
        old_getaddrinfo = socket.getaddrinfo
 
        def getaddrinfo_ipv4(host, port, family=0, *args, **kwargs):
            return old_getaddrinfo(host, port, socket.AF_INET, *args, **kwargs)
 
        socket.getaddrinfo = getaddrinfo_ipv4
        try:
            base = "https://nomads.ncep.noaa.gov/pub/data/nccf/com/cfs/prod"
            nombre = f"{variable}.{miembro}.{fecha_str}{ciclo}.daily.grb2"
            url = f"{base}/cfs.{fecha_str}/{ciclo}/time_grib_{miembro}/{nombre}"
            r = requests.get(url, timeout=60, stream=True)
            if r.status_code == 200:
                return r.content
            return None
        except Exception as e:
            st.warning(f"DEBUG descarga {variable}: {e}")
            return None
        finally:
            socket.getaddrinfo = old_getaddrinfo
 
    def extraer_region(
        grb2_bytes: bytes,
        lat_c: float,
        lon_c: float,
        radio: float,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
        """
        Extrae una región del grb2 alrededor de (lat_c, lon_c).
        Retorna (lats_1d, lons_1d_180, data_2d) o None.
        """
        try:
 
            ds = cfgrib.open_dataset(
                io.BytesIO(grb2_bytes),
                engine="cfgrib",
                backend_kwargs={"indexing_time": False},
            )
            var_name = [v for v in ds.data_vars][0]
            da = ds[var_name]
 
            lats_full = da.latitude.values
            lons_full = da.longitude.values
            lon_c360  = lon_c % 360
 
            lat_mask    = (lats_full >= lat_c - radio) & (lats_full <= lat_c + radio)
            lon_mask    = (lons_full >= lon_c360 - radio) & (lons_full <= lon_c360 + radio)
            region_mask = lat_mask & lon_mask
 
            lats_r = lats_full[region_mask]
            lons_r = lons_full[region_mask]
            data_r = da.values[region_mask]
 
            lons_r180 = np.where(lons_r > 180, lons_r - 360, lons_r)
            return lats_r, lons_r180, data_r
        except Exception as e:
            st.error(f"DEBUG extraer_region: {type(e).__name__}: {e}")
            return None
 
    def construir_heatmap(lats, lons, data, factor=1.0, min_val=None):
        puntos = []
        for la, lo, v in zip(lats, lons, data):
            val = float(v) * factor
            if np.isfinite(val) and val > 0:
                if min_val is None or val > min_val:
                    puntos.append([float(la), float(lo), val])
        return puntos
 
    if st.button("🌍 Generar mapas de balance hídrico", type="primary"):
        fecha_str = fecha_sel.strftime("%Y%m%d")
        variables_cfg = {
            "prate":  ("💧 Precipitación",        "mm/día", 86400, "Blues"),
            "soilm2": ("🌱 Humedad Suelo 10-40cm", "m³/m³",  1.0,   "Greens"),
            "runoff": ("🏞️ Escurrimiento",         "mm/día", 86400, "Reds"),
        }
 
        resultados = {}
        prog = st.progress(0, text="Descargando datos de NOMADS...")
 
        for idx, (var, (label, unit, factor, _)) in enumerate(variables_cfg.items()):
            prog.progress(idx / 3, text=f"Descargando {label}...")
            grb_bytes = descargar_grb2(var, fecha_str, ciclo_h, miembro)
            st.write(f"DEBUG {var}: bytes={len(grb_bytes) if grb_bytes else 'None'}")
 
            if grb_bytes is None:
                st.warning(
                    f"⚠️ No se encontró **{label}** para {fecha_str} {ciclo_h}z. "
                    "Puede que esa fecha ya no esté en el archivo rotante (solo últimos 7 días)."
                )
                resultados[var] = None
                continue
 
            extraccion = extraer_region(grb_bytes, lat_u, lon_u, area_deg)
            if extraccion is None:
                st.warning(f"⚠️ Error procesando {label}.")
                resultados[var] = None
                continue
 
            lats_r, lons_r, data_r = extraccion
            resultados[var] = (lats_r, lons_r, data_r, label, unit, factor)
 
        prog.progress(1.0, text="✅ Datos descargados")
 
        vars_ok = {k: v for k, v in resultados.items() if v is not None}
 
        if not vars_ok:
            st.error(
                "No se pudieron descargar datos. Verificá que la fecha esté dentro "
                "de los últimos 7 días y que NOMADS esté disponible."
            )
        else:
            tab_names = [v[3] for v in vars_ok.values()]
            tabs = st.tabs(tab_names)
 
            for tab, (var, datos) in zip(tabs, vars_ok.items()):
                lats_r, lons_r, data_r, label, unit, factor = datos
                with tab:
                    m = folium.Map(location=[lat_u, lon_u], zoom_start=6, control_scale=True)
                    folium.TileLayer(
                        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/"
                              "World_Imagery/MapServer/tile/{z}/{y}/{x}",
                        attr="Esri", name="Satelital", overlay=False,
                    ).add_to(m)
                    folium.TileLayer("CartoDB positron", name="Mapa base", overlay=False).add_to(m)
 
                    heat_pts = construir_heatmap(lats_r, lons_r, data_r, factor)
                    if heat_pts:
                        HeatMap(
                            heat_pts, radius=25, blur=20,
                            min_opacity=0.3, max_zoom=10,
                            name=f"Heatmap {label}",
                        ).add_to(m)
 
                    idx_cercano = np.argmin((lats_r - lat_u) ** 2 + (lons_r - lon_u) ** 2)
                    val_punto = float(data_r[idx_cercano]) * factor
 
                    folium.Marker(
                        [lat_u, lon_u],
                        tooltip=f"{label}: {val_punto:.3f} {unit}",
                        popup=folium.Popup(
                            f"<b>{label}</b><br>"
                            f"Lat: {lat_u:.4f} | Lon: {lon_u:.4f}<br>"
                            f"Valor: <b>{val_punto:.3f} {unit}</b><br>"
                            f"Fecha: {fecha_str} {ciclo_h}z",
                            max_width=220,
                        ),
                        icon=folium.Icon(color="purple", icon="tint", prefix="fa"),
                    ).add_to(m)
 
                    folium.LayerControl(collapsed=False).add_to(m)
                    folium_static(m, width=900, height=480)
 
                    mc1, mc2, mc3 = st.columns(3)
                    mc1.metric(f"{label} en punto", f"{val_punto:.3f} {unit}")
                    mc2.metric("Mín. región", f"{float(data_r.min()) * factor:.3f} {unit}")
                    mc3.metric("Máx. región", f"{float(data_r.max()) * factor:.3f} {unit}")
    else:
        st.info(
            "👆 Ingresá la latitud, longitud y fecha deseada, "
            "luego hacé clic en **Generar mapas** para consultar los datos del CFSv2."
        )
        st.markdown("""
        **Variables que se van a mostrar:**
        - 💧 **prate** — Tasa de precipitación (convertida a mm/día)
        - 🌱 **soilm2** — Humedad volumétrica del suelo 10–40 cm (m³/m³)
        - 🏞️ **runoff** — Escurrimiento superficial (convertido a mm/día)
 
        **Fuente:** NCEP CFSv2 — archivo rotante NOMADS (últimos 7 días).
        Para fechas históricas, consultá el archivo de NCEI.
        """)
 
# ---------- RADAR GRANIZO ----------
elif menu == "⛈️ Radar Granizo":
    st.title("⛈️ Riesgo de granizo")
 
    riesgo = 0
    if clima["presion"] < 1010: riesgo += 30
    if clima["hum"] > 70:       riesgo += 30
    if clima["temp"] > 28:      riesgo += 40
 
    nivel = "BAJO" if riesgo < 40 else "MODERADO" if riesgo < 75 else "ALTO"
    st.metric("Riesgo agrometeorológico", nivel)
 
    windy_link = f"https://www.windy.com/-Radar-radar?radar,{LAT},{LON},8"
    st.markdown(f"""
    <div style="display:flex;justify-content:center;margin-top:15px">
        <a href="{windy_link}" target="_blank"
        style="background:#2563eb;color:white;padding:18px 34px;
        border-radius:14px;font-weight:700;text-decoration:none;">
        🌧️ Abrir mapa de granizo Windy
        </a>
    </div>
    <p style="text-align:center;color:#555;font-size:0.85rem">
    Se abre en una nueva pestaña (recomendado)
    </p>
    """, unsafe_allow_html=True)
 
    st.subheader("💡 Recomendaciones para el productor")
    if nivel == "ALTO":
        st.warning("""
        🚨 **ALTO riesgo de granizo**
        - Revisar seguros de cultivos.
        - Proteger invernaderos y coberturas.
        - Evitar tareas de campo en parcelas expuestas.
        """)
    elif nivel == "MODERADO":
        st.info("""
        ⚠️ **Riesgo moderado**
        - Vigilar radar en las próximas horas.
        - Preparar medidas preventivas.
        """)
    else:
        st.success("✅ Riesgo bajo. Condiciones estables.")
 
# ---------- HELADAS ----------
elif menu == "❄️ Heladas":
    st.title("❄️ Riesgo de Heladas")
 
    try:
        pronos = requests.get(
            f"https://api.openweathermap.org/data/2.5/forecast"
            f"?lat={LAT}&lon={LON}&appid={API_KEY}&units=metric&lang=es",
            timeout=5
        ).json()
        temp_min_48h = min([i["main"]["temp_min"] for i in pronos["list"][:16]])
    except Exception:
        temp_min_48h = clima["temp"]
        pronos = {}
 
    riesgo = "BAJO"
    if temp_min_48h <= 0:   riesgo = "ALTO"
    elif temp_min_48h <= 2: riesgo = "MODERADO"
 
    st.metric("Riesgo agrometeorológico (24-48h)", riesgo, f"{temp_min_48h} °C")
 
    windy_link = f"https://www.windy.com/-Temperature-temperature?temp,slp,{LAT},{LON},4"
    st.markdown(f"""
    <div style="display:flex;justify-content:center;margin-top:15px">
        <a href="{windy_link}" target="_blank"
        style="background:#2563eb;color:white;padding:18px 34px;
        border-radius:14px;font-weight:700;text-decoration:none;">
        ❄️ Abrir mapa de temperatura Windy
        </a>
    </div>
    <p style="text-align:center;color:#555;font-size:0.85rem">
    Se abre en una nueva pestaña (recomendado)
    </p>
    """, unsafe_allow_html=True)
 
    st.subheader("💡 Recomendaciones para el productor")
    if riesgo == "ALTO":
        st.warning("""
        🚨 **ALTO riesgo de helada**
        - Activar sistemas de riego anti-helada.
        - Cubrir cultivos sensibles.
        - Evitar actividades de cosecha y siembra.
        """)
    elif riesgo == "MODERADO":
        st.info("""
        ⚠️ **Riesgo moderado**
        - Monitorear temperatura mínima en la madrugada.
        - Preparar medidas preventivas.
        """)
    else:
        st.success("✅ Riesgo bajo. Condiciones estables.")
 
    st.subheader("📈 Histórico y pronóstico de temperaturas mínimas")
 
    fechas_hist = pd.date_range(end=pd.Timestamp.today(), periods=7)
    temps_hist  = [clima["temp"] - i for i in range(7, 0, -1)]
 
    fechas_fut = [pd.Timestamp.today() + pd.Timedelta(hours=3 * i) for i in range(16)]
    temps_fut  = (
        [i["main"]["temp_min"] for i in pronos["list"][:16]]
        if "list" in pronos
        else [clima["temp"]] * 16
    )
 
    plt.figure(figsize=(10, 4))
    plt.plot(fechas_hist, temps_hist, marker="o", label="Histórico")
    plt.plot(fechas_fut, temps_fut, marker="x", linestyle="--", color="red", label="Pronóstico 48h")
    plt.axhline(0, color="blue", linestyle=":", label="Cero °C")
    plt.title("Temperaturas mínimas - Histórico vs Pronóstico")
    plt.xlabel("Fecha")
    plt.ylabel("°C")
    plt.xticks(rotation=45)
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()
    st.pyplot(plt)
 
# ---------- BITÁCORA ----------
elif menu == "📝 Bitácora":
    st.title("📝 Bitácora de eventos agroclimáticos")
 
    BITACORA_JSON_LOCAL = os.path.join(os.path.dirname(__file__), "bitacora_campo.json")
 
    if os.path.exists(BITACORA_JSON_LOCAL):
        with open(BITACORA_JSON_LOCAL, "r", encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = {}
 
    bitacora_total = []
    for chat_id, eventos in data.items():
        for e in eventos:
            bitacora_total.append({
                "fecha":   e["fecha"],
                "lote":    e.get("lote", "No definido"),
                "cultivo": e.get("cultivo", "No definido"),
                "detalle": e["detalle"]
            })
 
    if bitacora_total:
        for item in reversed(bitacora_total):
            st.markdown(
                f"- **{item['fecha']}** | Lote: {item['lote']} "
                f"| Cultivo: {item['cultivo']} | {item['detalle']}"
            )
    else:
        st.info("No hay eventos registrados todavía.")

