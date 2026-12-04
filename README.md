# ⚡ Uşak Elektrik Arıza Ekibi – Karınca Kolonisi (ACO) ile Rota Optimizasyonu

**Senaryo 2:** Elektrik firması, Uşak ilinde 15 farklı mahallede aynı anda arıza bildirimi almıştır.
Tek bir teknik ekip, depodan (elektrik dağıtım işletmesi) çıkıp tüm lokasyonları **minimum sürede / mesafede**
gezerek müdahale etmeli ve depoya geri dönmelidir.

Bu bir **Gezgin Satıcı Problemi (TSP)**'dir. Derste kuş uçuşu mesafelerle yapılan uygulama burada
**Google Maps API**'den alınan gerçek koordinatlar ve **araç yolu (driving)** mesafe/süre verisiyle yapılmıştır.
En kısa tur, Python ile sıfırdan yazılmış bir **Karınca Kolonisi Algoritması (ACO)** ile bulunur ve
sonuçlar bir **Streamlit** arayüzünde gösterilir.

---

## 📁 Proje yapısı

```
aco_yol_optimizasyonu/
├── app.py                    # Streamlit arayüzü
├── build_data.py             # Google API'den koordinat + mesafe matrisini çekip kaydeder
├── aco_usak_ariza.ipynb      # Adım adım açıklamalı notebook
├── src/
│   ├── aco.py                # Karınca Kolonisi Algoritması (yorumlu)
│   ├── google_maps.py        # Geocoding ve Routes API çağrıları
│   └── data.py               # Önbellek (CSV/JSON) okuma-yazma, fallback veri
├── data/
│   ├── locations.json        # Depo + 15 mahalle (Google'a gönderilecek adresler)
│   ├── google/               # Google API'den gelen GERÇEK veri (build_data.py üretir)
│   └── fallback/             # API anahtarı yokken kullanılan TAHMİNİ veri (bkz. BENI_OKU.md)
├── .env.example              # API anahtarı şablonu
├── .streamlit/secrets.toml.example
├── requirements.txt
└── .gitignore                # .env, .streamlit/secrets.toml, figure/ hariç tutulur
```

## 📍 Lokasyonlar

| # | Lokasyon | Rol |
|---|----------|-----|
| 0 | Elektrik Dağıtım Uşak İşletme (OEDAŞ, Fevzi Çakmak Mah., Halil Kaya Gedik Bulvarı) | **Depo** (başlangıç ve bitiş) |
| 1–15 | Kemalöz, Atatürk, Cumhuriyet, Fatih, Dikilitaş, Mehmet Akif Ersoy, Işık, Kalfa, Köme, Kurtuluş, İslice, Durak, Elmalıdere, Ünalan, Aybey mahalleleri | Arıza noktaları |

Hepsi Uşak Merkez ilçesindeki mahallelerdir; Google Geocoding sonuçları `data/google/coordinates.csv`
dosyasındadır (`address` sütununda Google'ın bulduğu adres). Liste `data/locations.json` dosyasındadır;
buraya yeni mahalle eklenebilir. Depo adresi bulunamazsa yedek adres (Cumhuriyet Meydanı) kullanılır.

## 🔄 Veri akışı

```
locations.json ──Geocoding API──► coordinates.csv
                                       │
               Routes API – computeRouteMatrix (driving)
                                       ▼
                     distance_km.csv  +  duration_min.csv   ◄── uygulama BURADAN okur
                                       │
                                     ACO ──► en iyi tur ──Routes API──► haritada gerçek yol çizgisi
                                                                            (route_legs.json'a önbelleklenir)
```

* API **yalnızca bir kez** çağrılır, sonuçlar `data/google/` altına CSV/JSON olarak kaydedilir.
  Uygulama sonraki açılışlarda API'ye gitmez (hızlı ve ücretsiz kotayı harcamaz).
* Mesafe matrisi için Google'ın yeni **Routes API**'si (`computeRouteMatrix`) kullanılır. Eski
  "Distance Matrix API" ve "Directions API", Mart 2025'ten sonra açılan projelerde "legacy" olduğu için
  etkinleştirilemiyor; Routes API aynı işi yapar. 16 × 16 = 256 elemanlık matris tek istekte alınır.
* Google mesafeleri tek yönlü yollar nedeniyle **asimetrik** olabilir (A→B ≠ B→A); algoritma bunu destekler.

> ⚠️ **Gerçek mesafe matrisi oluşana kadar** uygulama `data/fallback/` klasöründeki **TAHMİNİ** veriyle açılır
> (Google'dan alınmış koordinatlar, mesafe = kuş uçuşu × 1.3). Arayüzde bu durum kırmızı uyarıyla belirtilir.

### Ücretsiz "Maps Demo Key" ile kullanım

Demo Key faturalandırma gerektirmez ama **Geocoding** ve **Compute Routes** dışındaki servislere izin vermez
ve günlük kotası düşüktür. Bu durumda `build_data.py`:

1. Koordinatları alır ve `data/google/coordinates.csv`'ye kaydeder (bir daha istenmez).
2. Route Matrix'e izin olmadığını görünce nokta çiftlerini tek tek `computeRoutes` ile ister.
   Kotayı yarıya indirmek için A→B mesafesi B→A için de kullanılır (16 nokta → 120 istek).
3. Her sonucu anında `data/google/route_cache.json`'a yazar. **Kota dolarsa kaldığı yerde durur;**
   ertesi gün aynı komut tekrar çalıştırıldığında sadece eksik çiftleri ister.
4. 120 çiftin hepsi tamamlanınca `distance_km.csv` / `duration_min.csv` oluşur ve uygulama otomatik olarak gerçek veriye geçer.

Faturalandırma açık bir anahtarda ise tüm matris tek bir `computeRouteMatrix` isteğiyle alınır.
> Ödevdeki gerçek sonuçlar için mutlaka kendi API anahtarınızla `python build_data.py` çalıştırın.

## 🐜 Karınca Kolonisi Algoritması (`src/aco.py`)

1. Başlangıçta tüm yollarda eşit feromon (τ = 1) vardır. Sezgisel bilgi η = 1 / mesafe.
2. Her iterasyonda `karınca sayısı` kadar karınca depodan çıkar. Bulunduğu `i` noktasından
   henüz gitmediği bir `j` noktasını şu olasılıkla seçer (rulet tekerleği):

   P(i→j) = τᵢⱼ^α · ηᵢⱼ^β / Σₖ τᵢₖ^α · ηᵢₖ^β

3. Tüm noktaları gezen karınca depoya döner, tur uzunluğu L hesaplanır.
4. Feromon güncellemesi: önce buharlaşma `τ ← (1 − ρ)·τ`, sonra her karınca kullandığı kenarlara `Q / L` ekler.
   Kısa turlar daha çok feromon bırakır → sonraki karıncalar o yolları daha sık seçer.
5. Her iterasyonda o ana kadarki en iyi tur kaydedilir (iterasyon grafiği buradan çizilir).

| Parametre | Anlamı | Varsayılan |
|-----------|--------|-----------|
| Karınca sayısı | Her iterasyonda kurulan tur sayısı | 30 |
| İterasyon sayısı | Koloni kaç kez güncellenecek | 200 |
| α (alpha) | Feromonun önemi – büyükse sürüyü takip eder | 1.0 |
| β (beta) | Mesafenin önemi – büyükse en yakına gider (açgözlü) | 3.0 |
| ρ (rho) | Buharlaşma oranı – büyükse eski bilgi hızla unutulur | 0.1 |
| Q | Bırakılan feromon miktarı sabiti | 100 |
| seed | Rastgelelik tohumu; sabitlenirse sonuç tekrarlanabilir | 42 |

Karşılaştırma için basit **en yakın komşu** sezgiseli de hesaplanır; ACO genellikle ondan daha kısa tur bulur.

## 🚀 Kurulum

```bash
git clone https://github.com/keremaliarat/aco_yol_optimizasyonu.git
cd aco_yol_optimizasyonu
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 🔑 Google Maps API anahtarı

1. [Google Cloud Console](https://console.cloud.google.com/)'da bir proje oluşturun, faturalandırmayı açın (aylık ücretsiz kullanım hakkı vardır).
2. *APIs & Services → Library* bölümünden **Geocoding API** ve **Routes API**'yi etkinleştirin.
3. *APIs & Services → Credentials* bölümünden bir API anahtarı oluşturun (tercihen bu iki API ile sınırlandırın).
4. Anahtarı **iki yoldan biriyle** projeye verin:

```bash
cp .env.example .env                                   # .env içine GOOGLE_MAPS_API_KEY=... yazın
# veya
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
```

Bu iki dosya da `.gitignore` içindedir, **GitHub'a gönderilmez**. Koda hiçbir yerde anahtar yazılmamıştır.

### 📥 Gerçek veriyi çekme (bir kez)

```bash
python build_data.py
```

Çıktı `data/google/` klasörüne yazılır. `coordinates.csv` dosyasını açıp koordinatların doğru mahalleye
düştüğünü kontrol edin. Aynı işlem arayüzdeki **"Koordinat ve mesafeleri Google'dan yeniden çek"** butonuyla da yapılabilir.

## 🖥️ Kullanım

```bash
streamlit run app.py
```

* **Kenar çubuğu:** amaç (mesafe ya da süre), karınca sayısı, iterasyon sayısı, α, β, ρ, Q, sabit seed.
* **🐜 Algoritmayı Başlat** ile ACO çalışır; ilerleme çubuğunda anlık en iyi değer görünür.
* **Harita:** en iyi rota, ziyaret sırası numaralarıyla (API anahtarı varsa gerçek yol çizgisiyle).
* **İterasyon grafiği:** şimdiye kadarki en iyi, iterasyonun en iyisi ve iterasyon ortalaması.
* **Ziyaret sırası tablosu:** her ayağın mesafesi ve süresi; altında tam mesafe/süre matrisi.

Notebook için: `jupyter notebook aco_usak_ariza.ipynb` (grafikler `figure/` klasörüne kaydedilir, bu klasör de `.gitignore` içindedir).

## 🔒 Güvenlik

* `.env`, `.streamlit/secrets.toml` ve `figure/` `.gitignore` içindedir.
* Repoda yalnızca **örnek** dosyalar (`.env.example`, `secrets.toml.example`) vardır; gerçek anahtar yoktur.
* Önbelleğe alınan CSV/JSON dosyalarında anahtar bulunmaz, sadece koordinat ve mesafe verisi vardır.

## 🛠️ Kullanılan teknolojiler

Python 3.10+, NumPy, pandas, requests, Streamlit, Folium (streamlit-folium), Plotly, Matplotlib, Google Maps Platform (Geocoding API, Routes API).
