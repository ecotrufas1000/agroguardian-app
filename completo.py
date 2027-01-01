
    
  
import streamlit as st
import google.generativeai as genai
import requests
import json
import os
import math

import pandas as pd
import io
import plotly.express as px
import urllib.parse
import base64
from io import BytesIO
from supabase import create_client
from supabase.client import ClientOptions
import html
from streamlit_folium import folium_static
import folium
from streamlit_folium import st_folium
from streamlit_js_eval import streamlit_js_eval
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.units import cm
from datetime import datetime, timedelta
# Al inicio de completo.py, junto con los demás imports
import ee

def inicializar_ee():
    try:
        # 1. Convertimos el secreto en un diccionario de Python
        gee_dict = dict(st.secrets["gee"])
        
        # 2. Limpieza crítica de la private_key (reemplaza \\n por \n real)
        if "private_key" in gee_dict:
            gee_dict["private_key"] = gee_dict["private_key"].replace("\\n", "\n")
        
        # 3. Autenticación
        credentials = ee.ServiceAccountCredentials(
            gee_dict["client_email"], 
            key_data=gee_dict["private_key"]
