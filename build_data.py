"""
Google Maps API'den koordinat ve mesafe/süre matrisini çekip data/google/ altına kaydeder.

Kullanım:
    python build_data.py              # gerçek veri (GOOGLE_MAPS_API_KEY gerekir)
    python build_data.py --fallback   # API'siz TAHMİNİ veriyi yeniden üretir (data/fallback/)

Bu komut bir kez çalıştırıldıktan sonra uygulama API'ye tekrar gitmeden çalışır.
"""

import sys

from src.data import build_fallback_dataset, build_google_dataset
from src.google_maps import get_api_key

if __name__ == "__main__":
    if "--fallback" in sys.argv:
        build_fallback_dataset()
        print("TAHMİNİ (fallback) veri data/fallback/ altına yazıldı.")
        sys.exit(0)

    key = get_api_key()
    if not key:
        sys.exit("HATA: GOOGLE_MAPS_API_KEY bulunamadı. .env.example dosyasını .env olarak kopyalayıp anahtarınızı yazın.")
    print("Google Geocoding API ile koordinatlar alınıyor...")
    if not build_google_dataset(key):
        sys.exit(1)
