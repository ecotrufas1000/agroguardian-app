"""Corrige exclusivamente contraste de selectores y control de capas satelital.
Uso: python corregir_agroguardian_mobile.py agroguardian_mobile.py
Genera agroguardian_mobile_v2.py sin modificar el original; no requiere paquetes.
"""
import argparse
import ast
from pathlib import Path

MARKER = "AG MOBILE FIX: contraste selectores y capas"
CSS = """
/* AG MOBILE FIX: contraste selectores y capas */
/* Los selectores BaseWeb pueden heredar un fondo blanco del tema Cloud.
   Fijamos el par fondo claro / texto oscuro en el control y sus descendientes. */
.stApp [data-baseweb="select"] > div,
.stApp [data-baseweb="select"] [role="combobox"] {
    background-color: #f4f7f3 !important;
    border-color: #c5d0c8 !important;
    color: #172c23 !important;
    color-scheme: light;
}
.stApp [data-baseweb="select"] :is(div, span, input, p) {
    color: #172c23 !important;
    -webkit-text-fill-color: #172c23 !important;
}
.stApp [data-baseweb="select"] input {
    background-color: transparent !important;
    caret-color: #172c23 !important;
}
.stApp [data-baseweb="select"] input::placeholder {
    color: #51645b !important;
    -webkit-text-fill-color: #51645b !important;
}
.stApp [data-baseweb="select"] svg {
    color: #172c23 !important;
}
/* Opciones del desplegable (portal BaseWeb fuera de la app). */
body [data-baseweb="popover"] [role="listbox"],
body [data-baseweb="popover"] [data-baseweb="menu"] {
    background: #f4f7f3 !important;
    color: #172c23 !important;
    color-scheme: light;
}
body [role="listbox"] [role="option"],
body [role="listbox"] [role="option"] :is(div, span, p) {
    color: #172c23 !important;
    -webkit-text-fill-color: #172c23 !important;
}
body [data-baseweb="popover"] [role="option"] {
    background-color: #f4f7f3 !important;
}
body [role="listbox"] [role="option"]:hover,
body [role="listbox"] [role="option"][aria-selected="true"],
body [role="listbox"] [role="option"][aria-focused="true"] {
    background-color: #dbead8 !important;
}
"""

MAP_STYLE = '''
<style>
.leaflet-control-layers {
    font-family: system-ui, sans-serif;
    color: #172c23;
    background: #f4f7f3;
    border-radius: 10px;
    max-width: min(76vw, 300px);
    box-sizing: border-box;
}
.leaflet-control-layers-expanded { padding: 9px 12px; }
.leaflet-control-layers-list {max-height: 50vh; overflow-y: auto;}
.leaflet-control-layers label {
    display: flex;
    align-items: center;
    gap: 5px;
    min-height: 30px;
    line-height: 1.3;
    white-space: normal;
    overflow-wrap: anywhere;
    font-size: 13px;
}
.leaflet-control-layers label > span {min-width: 0;}
.leaflet-control-layers-toggle {width: 44px; height: 44px;}
</style>
'''

def replace_once(source, old, new, label):
    if source.count(old) != 1:
        raise ValueError(f"No se encontró una coincidencia única para {label}. No se modificó el archivo.")
    return source.replace(old, new, 1)

def transform(source):
    ast.parse(source)
    if MARKER in source:
        raise ValueError("Este archivo ya contiene la corrección.")
    start = source.find("/* AgroGuardian | Mobile-first visual system.")
    end = source.find("</style>", start)
    if start < 0 or end < 0:
        raise ValueError("No se encuentra el tema Mobile Refresh. Usá la versión modernizada.")
    source = source[:end] + CSS + "\n" + source[end:]
    source = replace_once(source,
        "                    gdf_prov,\n                    style_function=lambda x:",
        '                    gdf_prov,\n                    name="Departamentos de la provincia",\n                    style_function=lambda x:',
        "capa de departamentos")
    source = replace_once(source,
        "                gdf_loc,\n                style_function=lambda x:",
        '                gdf_loc,\n                name="Departamento seleccionado",\n                style_function=lambda x:',
        "capa seleccionada")
    old = "            folium.LayerControl(collapsed=False).add_to(m)\n            m.fit_bounds(gdf_loc.total_bounds.tolist())"
    new = (
        '            # Control de capas compacto: todos los nombres son legibles.\n'
        '            folium.LayerControl(collapsed=True).add_to(m)\n'
        '            m.get_root().header.add_child(folium.Element(' + repr(MAP_STYLE) + '))\n'
        '            m.fit_bounds(gdf_loc.total_bounds.tolist())'
    )
    source = replace_once(source,old,new,"control de capas del mapa satelital")
    compile(source,"agroguardian_mobile_v2.py","exec")
    return source

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archivo",type=Path)
    p.add_argument("--salida",type=Path)
    a=p.parse_args()
    src=a.archivo.resolve()
    dst=(a.salida or src.with_name("agroguardian_mobile_v2.py")).resolve()
    if src==dst or dst.exists():
        p.exit(2,"La salida ya existe o coincide con el original. Elegí otro nombre con --salida.\n")
    try:
        code=transform(src.read_text(encoding="utf-8-sig"))
        with dst.open("x",encoding="utf-8") as f:
            f.write(code)
    except (OSError,SyntaxError,ValueError) as e:
        p.exit(2,f"No se aplicó la corrección: {e}\n")
    print(f"Correcciones aplicadas: {dst}\nOriginal intacto. No se modificaron datos ni conexiones.")
if __name__=="__main__":
    main()
