# Uşak elektrik arıza ekibi rota optimizasyonu
# Çalıştırmak için: streamlit run app.py

import folium
import streamlit as st
from streamlit_folium import st_folium

from src.aco import aco
from src.data import load_dataset

# Yazı boyutunu biraz küçült
st.markdown("<style>html, body, p, label { font-size: 15px; }</style>", unsafe_allow_html=True)

st.title("Uşak Elektrik Arıza Ekibi - En Kısa Rota")

# Kaydedilmiş veriyi oku (koordinatlar + mesafe matrisi)
veri = load_dataset()
noktalar = veri["coords"]
st.caption(veri["meta"]["label"])

# Sonuçlar sayfanın üstünde, parametreler altta görünsün diye önce boş bir alan ayırıyoruz
sonuc_alani = st.container()

# ---- Parametreler (sayfanın altında) ----
st.divider()
st.subheader("Parametreler")
secim = st.radio("Neye göre?", ["Mesafe (km)", "Süre (dk)"], horizontal=True)
karinca = st.slider("Karınca sayısı", 5, 100, 30)
iterasyon = st.slider("İterasyon sayısı", 10, 500, 200)
alpha = st.slider("alpha", 0.0, 5.0, 1.0)
beta = st.slider("beta", 0.0, 10.0, 3.0)
rho = st.slider("rho (buharlaşma)", 0.01, 0.99, 0.1)
Q = st.number_input("Q", value=100.0)

if secim == "Mesafe (km)":
    matris = veri["distance"]
else:
    matris = veri["duration"]

# Butona basınca sonucu st.session_state içinde saklıyoruz.
# Streamlit her etkileşimde sayfayı baştan çalıştırdığı için, saklamazsak harita kaybolur.
if st.button("Başlat"):
    st.session_state["sonuc"] = aco(matris, karinca, iterasyon, alpha, beta, rho, Q)

# ---- Sonuçlar (yukarıda ayırdığımız alana yazılır) ----
with sonuc_alani:
    if "sonuc" in st.session_state:
        tur, uzunluk, gecmis = st.session_state["sonuc"]

        st.subheader(f"Sonuç: {uzunluk:.2f} {secim}")

        # Rotanın sırası
        sira = [noktalar["name"][i] for i in tur]
        st.write(" → ".join(sira))

        # Harita: OpenStreetMap altlığı (anahtar istemez), siyah noktalar ve siyah rota çizgisi
        harita = folium.Map(location=[noktalar["lat"].mean(), noktalar["lng"].mean()],
                            zoom_start=13, tiles="OpenStreetMap")
        rota = []
        for adim, i in enumerate(tur):
            lat = noktalar["lat"][i]
            lng = noktalar["lng"][i]
            rota.append([lat, lng])
            if adim < len(tur) - 1:
                folium.CircleMarker([lat, lng], radius=5, color="black", fill=True,
                                    tooltip=f"{adim}. {noktalar['name'][i]}").add_to(harita)
        folium.PolyLine(rota, color="black", weight=2).add_to(harita)
        st_folium(harita, width=700, height=450, returned_objects=[])

        # İterasyon grafiği
        st.subheader("İterasyonlara göre en kısa mesafe")
        st.line_chart(gecmis, color="#000000")
    else:
        st.write("Aşağıdan parametreleri seçip Başlat'a basın.")
        st.dataframe(noktalar)
