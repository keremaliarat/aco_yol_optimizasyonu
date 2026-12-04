"""
Google Maps API yardımcı fonksiyonları
======================================

Bu modül üç Google Maps Platform servisini doğrudan HTTP (REST) çağrısı ile kullanır:

1. Geocoding API        -> adres / mahalle adı  ==>  (enlem, boylam)
2. Distance Matrix API  -> N x N araç yolu mesafesi (metre) ve süresi (saniye)
3. Directions API       -> iki nokta arasındaki gerçek yol çizgisi (encoded polyline)

`googlemaps` kütüphanesi yerine `requests` kullandık; böylece her isteğin hangi
URL'ye, hangi parametrelerle gittiği açıkça görülebiliyor (sunumda anlatması kolay).

API anahtarı ASLA koda yazılmaz. `get_api_key()` sırasıyla şunlara bakar:
    1) Streamlit secrets  (.streamlit/secrets.toml -> GOOGLE_MAPS_API_KEY)
    2) Ortam değişkeni / .env dosyası (GOOGLE_MAPS_API_KEY)
"""

from __future__ import annotations

import os
import time

import requests

GEOCODE_URL = "https://maps.googleapis.com/maps/api/geocode/json"
DISTANCE_MATRIX_URL = "https://maps.googleapis.com/maps/api/distancematrix/json"
DIRECTIONS_URL = "https://maps.googleapis.com/maps/api/directions/json"

# Distance Matrix API tek istekte en fazla 100 "eleman" (origin x destination) kabul eder.
MAX_ELEMENTS_PER_REQUEST = 100


# ---------------------------------------------------------------------------
# API anahtarı
# ---------------------------------------------------------------------------
def get_api_key() -> str | None:
    """API anahtarını secrets.toml veya .env'den okur. Bulamazsa None döner."""
    # 1) Streamlit secrets (sadece Streamlit içinde çalışırken anlamlı)
    try:
        import streamlit as st

        key = st.secrets.get("GOOGLE_MAPS_API_KEY")  # dosya yoksa hata fırlatabilir
        if key:
            return str(key)
    except Exception:
        pass

    # 2) .env dosyası / ortam değişkeni
    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:
        pass
    key = os.getenv("GOOGLE_MAPS_API_KEY")
    if key and key.strip() and "BURAYA" not in key:  # .env.example'daki yer tutucuyu yok say
        return key.strip()
    return None


def _get(url: str, params: dict) -> dict:
    """Ortak GET isteği: hata durumunu anlaşılır bir mesaja çevirir."""
    response = requests.get(url, params=params, timeout=30)
    response.raise_for_status()
    data = response.json()
    status = data.get("status")
    if status not in ("OK", "ZERO_RESULTS"):
        raise RuntimeError(f"Google API hatası: {status} - {data.get('error_message', '')}")
    return data


# ---------------------------------------------------------------------------
# 1) Geocoding
# ---------------------------------------------------------------------------
def geocode(address: str, api_key: str) -> tuple[float, float, str] | None:
    """Bir adresi (ör. 'Kemalöz Mahallesi, Merkez, Uşak, Türkiye') koordinata çevirir.

    Döndürür: (enlem, boylam, Google'ın bulduğu tam adres) ya da bulunamazsa None.
    """
    data = _get(GEOCODE_URL, {"address": address, "key": api_key, "language": "tr", "region": "tr"})
    if not data["results"]:
        return None
    best = data["results"][0]
    loc = best["geometry"]["location"]
    return loc["lat"], loc["lng"], best["formatted_address"]


# ---------------------------------------------------------------------------
# 2) Distance Matrix
# ---------------------------------------------------------------------------
def distance_matrix(coords: list[tuple[float, float]], api_key: str):
    """Tüm noktalar arası ARAÇ YOLU mesafe (km) ve süre (dk) matrislerini döndürür.

    16 nokta -> 16 x 16 = 256 eleman. API limiti 100 eleman olduğu için
    origin'leri küçük parçalara bölüp (ör. 6 satır x 16 sütun = 96 eleman)
    birden fazla istek atıyoruz ve sonuçları tek matriste birleştiriyoruz.
    """
    n = len(coords)
    dist_km = [[0.0] * n for _ in range(n)]
    dur_min = [[0.0] * n for _ in range(n)]

    as_text = [f"{lat},{lng}" for lat, lng in coords]
    rows_per_request = max(1, MAX_ELEMENTS_PER_REQUEST // n)

    for start in range(0, n, rows_per_request):
        origin_idx = list(range(start, min(start + rows_per_request, n)))
        data = _get(
            DISTANCE_MATRIX_URL,
            {
                "origins": "|".join(as_text[i] for i in origin_idx),
                "destinations": "|".join(as_text),
                "mode": "driving",  # araçla sürüş mesafesi (kuş uçuşu DEĞİL)
                "units": "metric",
                "key": api_key,
            },
        )
        for row_pos, i in enumerate(origin_idx):
            for j, element in enumerate(data["rows"][row_pos]["elements"]):
                if i == j:
                    continue
                if element["status"] != "OK":
                    raise RuntimeError(f"{i}->{j} için rota bulunamadı: {element['status']}")
                dist_km[i][j] = element["distance"]["value"] / 1000.0  # metre -> km
                dur_min[i][j] = element["duration"]["value"] / 60.0  # saniye -> dakika
        time.sleep(0.2)  # API'ye nazik davranalım
    return dist_km, dur_min


# ---------------------------------------------------------------------------
# 3) Directions (harita üzerinde gerçek yol çizgisi için)
# ---------------------------------------------------------------------------
def directions_polyline(a: tuple[float, float], b: tuple[float, float], api_key: str):
    """a -> b arasındaki gerçek yolu [(lat, lng), ...] nokta listesi olarak döndürür."""
    data = _get(
        DIRECTIONS_URL,
        {"origin": f"{a[0]},{a[1]}", "destination": f"{b[0]},{b[1]}", "mode": "driving", "key": api_key},
    )
    if not data["routes"]:
        return [a, b]
    return decode_polyline(data["routes"][0]["overview_polyline"]["points"])


def decode_polyline(encoded: str) -> list[tuple[float, float]]:
    """Google'ın 'encoded polyline' formatını (lat, lng) listesine çevirir.

    Algoritma: her koordinat bir önceki noktaya göre FARK olarak, 5 bitlik
    parçalar halinde ve ASCII karakterlere (+63) kodlanmıştır.
    Kaynak: developers.google.com/maps/documentation/utilities/polylinealgorithm
    """
    points, index, lat, lng = [], 0, 0, 0
    while index < len(encoded):
        for is_lng in (False, True):
            shift, result = 0, 0
            while True:
                b = ord(encoded[index]) - 63
                index += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            delta = ~(result >> 1) if result & 1 else (result >> 1)
            if is_lng:
                lng += delta
            else:
                lat += delta
        points.append((lat / 1e5, lng / 1e5))
    return points
