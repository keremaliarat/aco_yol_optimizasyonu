"""
Uşak Elektrik Arıza Ekibi Rota Optimizasyonu - Streamlit Arayüzü
================================================================
Çalıştırmak için:   streamlit run app.py
"""

import folium
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from streamlit_folium import st_folium

from src.aco import ACOParams, AntColony, nearest_neighbor_tour
from src.data import build_google_dataset, load_dataset, route_geometry
from src.google_maps import get_api_key

st.set_page_config(page_title="Uşak Arıza Rotası (ACO)", page_icon="⚡", layout="wide")

API_KEY = get_api_key()


# ---------------------------------------------------------------------------
# Veri yükleme (önbellekten; API'ye her açılışta gidilmez)
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def get_dataset(_version: int):
    return load_dataset(prefer="google")


if "data_version" not in st.session_state:
    st.session_state.data_version = 0
data = get_dataset(st.session_state.data_version)
coords_df = data["coords"]
names = coords_df["name"].tolist()

# ---------------------------------------------------------------------------
# Kenar çubuğu: parametreler
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("⚙️ ACO Parametreleri")
    objective = st.radio("Neyi en aza indirelim?", ["Mesafe (km)", "Süre (dakika)"], horizontal=True)
    n_ants = st.slider("Karınca sayısı", 5, 200, 30, step=5)
    n_iterations = st.slider("İterasyon sayısı", 10, 1000, 200, step=10)
    alpha = st.slider("α (alpha) – feromon önemi", 0.0, 5.0, 1.0, step=0.1)
    beta = st.slider("β (beta) – mesafe önemi", 0.0, 10.0, 3.0, step=0.5)
    evaporation = st.slider("ρ (rho) – buharlaşma oranı", 0.01, 0.99, 0.10, step=0.01)
    Q = st.number_input("Q – feromon sabiti", min_value=1.0, max_value=10000.0, value=100.0, step=10.0)
    fixed_seed = st.checkbox("Sabit rastgelelik (seed=42)", value=True, help="İşaretliyse her çalıştırmada aynı sonuç çıkar.")
    run = st.button("🐜 Algoritmayı Başlat", type="primary")

    st.divider()
    st.subheader("🔑 Google Maps verisi")
    if API_KEY:
        st.success("API anahtarı bulundu.")
        if st.button("Koordinat ve mesafeleri Google'dan yeniden çek"):
            with st.status("Google Maps API çağrılıyor...", expanded=True) as status:
                if build_google_dataset(API_KEY, log=st.write):
                    status.update(label="Veriler kaydedildi (data/google/)", state="complete")
                else:
                    status.update(label="Kota doldu, kısmi veri kaydedildi. Yarın tekrar deneyin.", state="error")
                    st.stop()
            st.session_state.data_version += 1
            st.session_state.pop("result", None)
            st.rerun()
    else:
        st.warning("API anahtarı yok. `.env` veya `.streamlit/secrets.toml` içine GOOGLE_MAPS_API_KEY ekleyin.")

# ---------------------------------------------------------------------------
# Başlık ve veri kaynağı uyarısı
# ---------------------------------------------------------------------------
st.title("⚡ Uşak Elektrik Arıza Ekibi – En Kısa Rota")
st.caption(
    "Senaryo 2: Elektrik firması Uşak'ta 15 farklı mahalleden aynı anda arıza bildirimi aldı. "
    "Tek teknik ekip depodan çıkıp tüm mahalleleri gezip depoya dönmeli. Rota Karınca Kolonisi "
    "Algoritması (ACO) ile bulunur."
)
if data["meta"]["source"] == "google":
    st.info(f"📡 Veri kaynağı: {data['meta']['label']} · {data['meta']['created_at']}")
else:
    st.error(f"⚠️ {data['meta']['label']}  Gerçek sonuç için API anahtarı ekleyip veriyi Google'dan çekin.")

cost = data["distance"] if objective.startswith("Mesafe") else data["duration"]
unit = "km" if objective.startswith("Mesafe") else "dk"

# ---------------------------------------------------------------------------
# Algoritmayı çalıştır
# ---------------------------------------------------------------------------
if run:
    params = ACOParams(n_ants, n_iterations, alpha, beta, evaporation, Q, 42 if fixed_seed else None)
    bar = st.progress(0.0, text="Karıncalar yola çıktı...")

    def on_progress(i, total, best):
        if i % max(1, total // 50) == 0 or i == total:
            bar.progress(i / total, text=f"İterasyon {i}/{total} · en iyi: {best:.2f} {unit}")

    result = AntColony(cost, params).run(on_progress)
    bar.empty()
    st.session_state.result = {"res": result, "objective": objective, "unit": unit, "cost": cost}

if "result" not in st.session_state:
    st.subheader("📍 Arıza noktaları")
    m = folium.Map(location=[coords_df.lat.mean(), coords_df.lng.mean()], zoom_start=13, tiles="cartodbpositron")
    for i, r in coords_df.iterrows():
        color = "red" if i == 0 else "blue"
        folium.Marker([r.lat, r.lng], tooltip=r["name"], icon=folium.Icon(color=color, icon="bolt", prefix="fa")).add_to(m)
    st_folium(m, height=480, use_container_width=True, returned_objects=[])
    st.dataframe(coords_df, hide_index=True)
    st.stop()

# ---------------------------------------------------------------------------
# Sonuçlar
# ---------------------------------------------------------------------------
saved = st.session_state.result
res, unit, cost = saved["res"], saved["unit"], saved["cost"]
tour = res.best_tour

# Diğer ölçüyü de hesaplayalım (km'yi optimize ettiysek süreyi de göster, ya da tersi)
total_km = sum(data["distance"][i][j] for i, j in zip(tour[:-1], tour[1:]))
total_min = sum(data["duration"][i][j] for i, j in zip(tour[:-1], tour[1:]))
_, nn_len = nearest_neighbor_tour(cost)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Toplam mesafe", f"{total_km:.2f} km")
c2.metric("Toplam sürüş süresi", f"{total_min:.0f} dk")
c3.metric("En iyi tur bulunduğu iterasyon", res.found_at_iteration)
c4.metric("ACO sonucu (en yakın komşuya göre fark)", f"{res.best_length:.2f} {unit}",
          delta=f"{res.best_length - nn_len:+.2f} {unit}", delta_color="inverse",
          help=f"Basit 'en yakın komşu' yöntemi {nn_len:.2f} {unit} buldu. Negatif fark = ACO daha iyi.")

left, right = st.columns([3, 2])

with left:
    st.subheader(f"🗺️ En iyi rota ({saved['objective']})")
    segments, real_roads = route_geometry(data, tour, API_KEY)
    m = folium.Map(location=[coords_df.lat.mean(), coords_df.lng.mean()], zoom_start=13, tiles="cartodbpositron")
    for seg in segments:
        folium.PolyLine(seg, color="#d62728", weight=4, opacity=0.8).add_to(m)
    for order, idx in enumerate(tour[:-1]):
        r = coords_df.iloc[idx]
        label = "DEPO" if idx == 0 else str(order)
        html = (
            f'<div style="background:{"#222" if idx == 0 else "#1f77b4"};color:white;border-radius:12px;'
            f'padding:2px 6px;font-size:12px;font-weight:bold;white-space:nowrap;">{label}</div>'
        )
        folium.Marker([r.lat, r.lng], tooltip=f"{label} · {r['name']}", icon=folium.DivIcon(html=html)).add_to(m)
    st_folium(m, height=520, use_container_width=True, returned_objects=[])
    if not real_roads:
        st.caption("Not: Noktalar düz çizgiyle birleştirildi. Gerçek yol çizgisi için Google verisi + API anahtarı gerekir.")

with right:
    st.subheader("📈 İterasyonlara göre en kısa mesafe")
    x = list(range(1, len(res.best_per_iteration) + 1))
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=x, y=res.iteration_mean, name="İterasyon ortalaması", line=dict(color="#bbbbbb")))
    fig.add_trace(go.Scatter(x=x, y=res.iteration_best, name="İterasyonun en iyisi", line=dict(color="#7fb3d5")))
    fig.add_trace(go.Scatter(x=x, y=res.best_per_iteration, name="Şimdiye kadarki en iyi", line=dict(color="#d62728", width=3)))
    fig.update_layout(xaxis_title="İterasyon", yaxis_title=f"Tur uzunluğu ({unit})", height=380,
                      legend=dict(orientation="h", y=-0.25), margin=dict(l=10, r=10, t=10, b=10))
    st.plotly_chart(fig)

    st.subheader("🧭 Ziyaret sırası")
    legs = [
        {"#": k + 1, "Nereden": names[i], "Nereye": names[j],
         "Mesafe (km)": round(data["distance"][i][j], 2), "Süre (dk)": round(data["duration"][i][j], 1)}
        for k, (i, j) in enumerate(zip(tour[:-1], tour[1:]))
    ]
    st.dataframe(pd.DataFrame(legs), hide_index=True, height=300)

with st.expander("Mesafe / süre matrisini göster"):
    tab1, tab2 = st.tabs(["Mesafe (km)", "Süre (dk)"])
    tab1.dataframe(pd.DataFrame(data["distance"], index=names, columns=names).round(2))
    tab2.dataframe(pd.DataFrame(data["duration"], index=names, columns=names).round(1))
