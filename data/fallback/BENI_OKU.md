# ⚠️ TAHMİNİ (fallback) veri – GERÇEK DEĞİLDİR

Bu klasördeki **mesafe/süre** değerleri Google Routes API kullanılmadan, **tahmini** olarak üretilmiştir ve yalnızca API anahtarı
olmadan uygulamanın açılıp denenebilmesi içindir.

- `coordinates.csv` : `data/locations.json` içindeki koordinatlar (Google Geocoding'den bir kez alındı)
- `distance_km.csv` : kuş uçuşu (Haversine) mesafe × 1.3 yol katsayısı
- `duration_min.csv`: mesafe / 30 km/sa ortalama şehir içi hız

Gerçek veri için `.env` dosyasına `GOOGLE_MAPS_API_KEY` yazıp `python build_data.py` çalıştırın.
Gerçek veriler `data/google/` klasörüne yazılır ve uygulama otomatik olarak onları kullanır.

Yeniden üretmek için: `python build_data.py --fallback`
