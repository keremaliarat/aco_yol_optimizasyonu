# Uşak elektrik arıza ekibi rota optimizasyonu
# Çalıştırmak için: streamlit run app.py

import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from src.aco import aco
from src.data import load_dataset

st.title("Uşak Elektrik Arıza Ekibi - En Kısa Rota")

# Kaydedilmiş veriyi oku (koordinatlar + mesafe matrisi)
veri = load_dataset()
noktalar = veri["coords"]
st.caption(veri["meta"]["label"])

# Kenar çubuğundaki parametreler
st.sidebar.header("Parametreler")
secim = st.sidebar.radio("Neye göre?", ["Mesafe (km)", "Süre (dk)"])
karinca = st.sidebar.slider("Karınca sayısı", 5, 100, 30)
iterasyon = st.sidebar.slider("İterasyon sayısı", 10, 500, 200)
alpha = st.sidebar.slider("alpha", 0.0, 5.0, 1.0)
beta = st.sidebar.slider("beta", 0.0, 10.0, 3.0)
rho = st.sidebar.slider("rho (buharlaşma)", 0.01, 0.99, 0.1)
Q = st.sidebar.number_input("Q", value=100.0)

if secim == "Mesafe (km)":
    matris = veri["distance"]
else:
    matris = veri["duration"]

# Butona basınca sonucu st.session_state içinde saklıyoruz.
# Streamlit her etkileşimde sayfayı baştan çalıştırdığı için, saklamazsak harita kaybolur.
if st.sidebar.button("Başlat"):
    st.session_state["sonuc"] = aco(matris, karinca, iterasyon, alpha, beta, rho, Q)

if "sonuc" in st.session_state:
    tur, uzunluk, gecmis = st.session_state["sonuc"]

    st.subheader(f"Sonuç: {uzunluk:.2f} {secim}")

    # Rotanın sırası
    sira = [noktalar["name"][i] for i in tur]
    st.write(" → ".join(sira))

    # Harita: noktalar ve rota çizgisi
    harita = folium.Map(location=[noktalar["lat"].mean(), noktalar["lng"].mean()], zoom_start=13)
    rota = []
    for adim, i in enumerate(tur):
        lat = noktalar["lat"][i]
        lng = noktalar["lng"][i]
        rota.append([lat, lng])
        if adim < len(tur) - 1:
            folium.Marker([lat, lng], tooltip=f"{adim}. {noktalar['name'][i]}").add_to(harita)
    folium.PolyLine(rota, color="red").add_to(harita)
    st_folium(harita, width=700, height=450, returned_objects=[])

    # İterasyon grafiği
    st.subheader("İterasyonlara göre en kısa mesafe")
    st.line_chart(gecmis)
else:
    st.write("Soldan parametreleri seçip Başlat'a basın.")
    st.dataframe(noktalar)
