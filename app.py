# Uşak elektrik arıza ekibi rota optimizasyonu - Streamlit arayüzü
# Çalıştırmak için: streamlit run app.py

import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from src.aco import aco, en_yakin_komsu
from src.data import build_google_dataset, load_dataset, route_geometry
from src.google_maps import get_api_key

st.set_page_config(page_title="Uşak Arıza Rotası", layout="wide")
API_KEY = get_api_key()

veri = load_dataset()
koordinat = veri["coords"]
isimler = koordinat["name"].tolist()

# ---- Kenar çubuğu: parametreler ----
st.sidebar.header("ACO Parametreleri")
amac = st.sidebar.radio("Neyi en aza indirelim?", ["Mesafe (km)", "Süre (dakika)"])
karinca = st.sidebar.slider("Karınca sayısı", 5, 200, 30, step=5)
iterasyon = st.sidebar.slider("İterasyon sayısı", 10, 1000, 200, step=10)
alpha = st.sidebar.slider("alpha (feromon önemi)", 0.0, 5.0, 1.0, step=0.1)
beta = st.sidebar.slider("beta (mesafe önemi)", 0.0, 10.0, 3.0, step=0.5)
rho = st.sidebar.slider("rho (buharlaşma oranı)", 0.01, 0.99, 0.10, step=0.01)
Q = st.sidebar.number_input("Q (feromon sabiti)", 1.0, 10000.0, 100.0)
baslat = st.sidebar.button("Algoritmayı Başlat", type="primary")

if API_KEY and st.sidebar.button("Verileri Google'dan tekrar çek"):
    with st.spinner("Google Maps API çağrılıyor..."):
        tamam = build_google_dataset(API_KEY, log=st.sidebar.write)
    if tamam:
        st.rerun()
    else:
        st.sidebar.error("Günlük kota doldu, kalan rotalar yarın çekilebilir.")

# ---- Başlık ----
st.title("Uşak Elektrik Arıza Ekibi - En Kısa Rota")
st.write("15 mahalleden aynı anda arıza bildirimi geldi. Ekip depodan çıkıp hepsini gezip depoya dönecek. "
         "Rota Karınca Kolonisi Algoritması (ACO) ile bulunuyor.")
if veri["meta"]["source"] == "google":
    st.info("Veri kaynağı: " + veri["meta"]["label"])
else:
    st.warning(veri["meta"]["label"])

if amac.startswith("Mesafe"):
    matris, birim = veri["distance"], "km"
else:
    matris, birim = veri["duration"], "dk"

if baslat:
    with st.spinner("Karıncalar çalışıyor..."):
        tur, uzunluk, gecmis = aco(matris, karinca, iterasyon, alpha, beta, rho, Q)
    st.session_state.sonuc = (tur, uzunluk, gecmis, birim, amac)

# Algoritma henüz çalışmadıysa sadece noktaları göster
if "sonuc" not in st.session_state:
    harita = folium.Map(location=[koordinat.lat.mean(), koordinat.lng.mean()], zoom_start=13)
    for i, r in koordinat.iterrows():
        folium.Marker([r.lat, r.lng], tooltip=r["name"],
                      icon=folium.Icon(color="red" if i == 0 else "blue")).add_to(harita)
    st_folium(harita, height=500, use_container_width=True, returned_objects=[])
    st.dataframe(koordinat)
    st.stop()

# ---- Sonuçlar ----
tur, uzunluk, gecmis, birim, amac = st.session_state.sonuc
toplam_km = sum(veri["distance"][tur[k]][tur[k + 1]] for k in range(len(tur) - 1))
toplam_dk = sum(veri["duration"][tur[k]][tur[k + 1]] for k in range(len(tur) - 1))
_, nn_uzunluk = en_yakin_komsu(matris)

c1, c2, c3 = st.columns(3)
c1.metric("Toplam mesafe", f"{toplam_km:.2f} km")
c2.metric("Toplam süre", f"{toplam_dk:.0f} dk")
c3.metric("En yakın komşu yöntemi", f"{nn_uzunluk:.2f} {birim}")

sol, sag = st.columns([3, 2])

with sol:
    st.subheader(f"En iyi rota ({amac})")
    parcalar, gercek_yol = route_geometry(veri, tur, API_KEY)
    harita = folium.Map(location=[koordinat.lat.mean(), koordinat.lng.mean()], zoom_start=13)
    for p in parcalar:
        folium.PolyLine(p, color="red", weight=4).add_to(harita)
    for sira, i in enumerate(tur[:-1]):
        r = koordinat.iloc[i]
        etiket = "DEPO" if i == 0 else str(sira)
        folium.Marker([r.lat, r.lng], tooltip=f"{etiket} - {r['name']}",
                      icon=folium.DivIcon(html=f'<b style="background:white;padding:2px;border:1px solid black">{etiket}</b>')
                      ).add_to(harita)
    st_folium(harita, height=500, use_container_width=True, returned_objects=[])
    if not gercek_yol:
        st.caption("Noktalar düz çizgiyle birleştirildi (gerçek yol çizgisi için Google verisi gerekli).")

with sag:
    st.subheader("İterasyonlara göre en kısa mesafe")
    st.line_chart(pd.DataFrame({f"En iyi tur ({birim})": gecmis}))

    st.subheader("Ziyaret sırası")
    satirlar = []
    for k in range(len(tur) - 1):
        i, j = tur[k], tur[k + 1]
        satirlar.append([isimler[i], isimler[j], round(veri["distance"][i][j], 2), round(veri["duration"][i][j], 1)])
    st.dataframe(pd.DataFrame(satirlar, columns=["Nereden", "Nereye", "km", "dk"]))
