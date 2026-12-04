# Uşak Elektrik Arıza Ekibi - ACO ile Rota Optimizasyonu

**Senaryo 2:** Elektrik firması Uşak'ta 15 farklı mahalleden aynı anda arıza bildirimi alıyor. Tek bir teknik ekip
depodan çıkıp bütün mahalleleri gezecek ve depoya geri dönecek. Amaç en kısa (veya en hızlı) rotayı bulmak.

Derste kuş uçuşu mesafe ile yapılan uygulama burada Google Maps API'den gelen gerçek koordinatlar ve
araç yolu mesafeleriyle yapılıyor. Rota Karınca Kolonisi Algoritması (ACO) ile bulunuyor, sonuçlar Streamlit
arayüzünde gösteriliyor.

## Dosyalar

```
app.py                 Streamlit arayüzü
build_data.py          Google API'den veriyi çekip kaydeder
aco_usak_ariza.ipynb   Adım adım notebook
src/aco.py             Karınca kolonisi algoritması
src/google_maps.py     Google API çağrıları
src/data.py            Veriyi kaydetme / okuma
data/locations.json    Depo + 15 mahalle
data/google/           Google'dan gelen veri
data/fallback/         API verisi yokken kullanılan tahmini veri
```

## Lokasyonlar

- **Depo:** Elektrik dağıtım işletmesi (OEDAŞ), Fevzi Çakmak Mah., Halil Kaya Gedik Bulvarı
- **Mahalleler:** Kemalöz, Atatürk, Cumhuriyet, Fatih, Dikilitaş, Mehmet Akif Ersoy, Işık, Kalfa, Köme,
  Kurtuluş, İslice, Durak, Elmalıdere, Ünalan, Aybey

Koordinatlar Google Geocoding API ile alındı (`data/google/coordinates.csv`).

## Google Maps API

- **Geocoding API:** mahalle adından koordinat
- **Routes API:** iki nokta arası araç yolu mesafesi ve süresi. Eski Distance Matrix API yeni projelerde
  açılamadığı için Routes API kullanılıyor.

Sonuçlar CSV olarak kaydediliyor, uygulama her açılışta API'yi tekrar çağırmıyor.

Ücretsiz "Maps Demo Key" route matrix servisine izin vermiyor ve günlük kotası düşük. Bu yüzden
`build_data.py` nokta çiftlerini tek tek istiyor (A→B ile B→A aynı kabul edildi, toplam 120 istek),
her sonucu `data/google/route_cache.json` dosyasına yazıyor ve kota dolunca duruyor. Ertesi gün tekrar
çalıştırınca kaldığı yerden devam ediyor. Gerçek mesafeler tamamlanana kadar uygulama tahmini mesafe
(kuş uçuşu x 1.3) kullanıyor ve bunu ekranda uyarı olarak gösteriyor.

## ACO nasıl çalışıyor

1. Her yolda başlangıçta eşit feromon var.
2. Her karınca depodan başlıyor ve bir sonraki mahalleyi şu olasılıkla seçiyor:
   `P(i,j) = feromon^alpha * (1/mesafe)^beta / toplam`
3. Bütün mahalleleri gezip depoya dönüyor, tur uzunluğu hesaplanıyor.
4. Feromon önce `(1 - rho)` ile buharlaşıyor, sonra her karınca kendi turuna `Q / tur_uzunluğu` kadar ekliyor.
   Kısa turlar daha çok feromon bırakıyor.
5. Bu, iterasyon sayısı kadar tekrarlanıyor ve en iyi tur saklanıyor.

| Parametre | Anlamı | Varsayılan |
|---|---|---|
| Karınca sayısı | her iterasyondaki tur sayısı | 30 |
| İterasyon | kaç tekrar | 200 |
| alpha | feromonun etkisi | 1.0 |
| beta | mesafenin etkisi | 3.0 |
| rho | buharlaşma oranı | 0.1 |
| Q | feromon sabiti | 100 |

Karşılaştırma için "en yakın komşu" yöntemi de hesaplanıyor.

## Kurulum

```
pip install -r requirements.txt
```

API anahtarı için `.env.example` dosyasını `.env` olarak kopyalayıp anahtarı yazın:

```
copy .env.example .env      (Windows)
cp .env.example .env        (Linux / Mac)
```

`.env` içeriği: `GOOGLE_MAPS_API_KEY=anahtarınız`

Google Cloud Console'da **Geocoding API** ve **Routes API** etkin olmalı.

## Çalıştırma

```
python build_data.py
streamlit run app.py
```

Arayüzde soldan parametreler seçilip "Algoritmayı Başlat"a basılıyor. Sağda iterasyon grafiği ve ziyaret
sırası, solda haritada rota görünüyor.

## Güvenlik

`.env`, `.streamlit/secrets.toml` ve `figure/` `.gitignore` içinde. Repoda gerçek API anahtarı yok.
