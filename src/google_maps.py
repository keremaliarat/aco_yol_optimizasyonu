"""
Google Maps API yardımcı fonksiyonları
======================================

Bu modül iki Google Maps Platform servisini doğrudan HTTP (REST) çağrısı ile kullanır:

1. Geocoding API -> adres / mahalle adı  ==>  (enlem, boylam)
2. Routes API
   a) computeRouteMatrix -> N x N araç yolu mesafesi (metre) ve süresi (saniye)
   b) computeRoutes      -> iki nokta arasındaki gerçek yol çizgisi (encoded polyline)

Not: Eski "Distance Matrix API" ve "Directions API", Mart 2025'ten sonra açılan
Google Cloud projelerinde etkinleştirilemiyor ("legacy API"). Bu yüzden yerlerine
Google'ın önerdiği yeni Routes API kullanılmıştır; yaptığı iş aynıdır.

`googlemaps` kütüphanesi yerine `requests` kullandık; böylece her isteğin hangi
URL'ye, hangi parametrelerle gittiği açıkça görülebiliyor (sunumda anlatması kolay).

API anahtarı ASLA koda yazılmaz. `get_api_key()` sırasıyla şunlara bakar:
    1) Streamlit secrets  (.streamlit/secrets.toml -> GOOGLE_MAPS_API_KEY)
    2) Ortam değişkeni / .env dosyası (GOOGLE_MAPS_API_KEY)
"""

from __future__ import annotations

import os

import requests

GEOCODE_URL = "https://maps.googleapis.com/maps/api/geocode/json"
ROUTE_MATRIX_URL = "https://routes.googleapis.com/distanceMatrix/v2:computeRouteMatrix"
ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"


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
    """Geocoding için GET isteği: hata durumunu anlaşılır bir mesaja çevirir."""
    data = requests.get(url, params=params, timeout=30).json()
    status = data.get("status")
    if status not in ("OK", "ZERO_RESULTS"):
        raise RuntimeError(f"Google API hatası: {status} - {data.get('error_message', '')}")
    return data


def _post_routes(url: str, body: dict, field_mask: str, api_key: str):
    """Routes API için POST isteği. Anahtar ve istenen alanlar başlıkta (header) gönderilir."""
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": field_mask,  # sadece ihtiyacımız olan alanlar döner
    }
    response = requests.post(url, json=body, headers=headers, timeout=60)
    data = response.json()
    if response.status_code != 200:
        err = data[0]["error"] if isinstance(data, list) else data.get("error", {})
        raise RuntimeError(f"Routes API hatası: {err.get('status')} - {err.get('message')}")
    return data


def _waypoint(lat: float, lng: float) -> dict:
    return {"waypoint": {"location": {"latLng": {"latitude": lat, "longitude": lng}}}}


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
# 2) Mesafe / süre matrisi (Routes API - computeRouteMatrix)
# ---------------------------------------------------------------------------
def distance_matrix(coords: list[tuple[float, float]], api_key: str):
    """Tüm noktalar arası ARAÇ YOLU mesafe (km) ve süre (dk) matrislerini döndürür.

    16 nokta -> 16 x 16 = 256 eleman; Routes API tek istekte 625 elemana kadar
    izin verdiği için tek bir istek yeterli. Cevap, her (origin, destination)
    çifti için ayrı bir satır olarak gelir; bunları N x N matrise yerleştiriyoruz.
    """
    n = len(coords)
    dist_km = [[0.0] * n for _ in range(n)]
    dur_min = [[0.0] * n for _ in range(n)]

    waypoints = [_waypoint(lat, lng) for lat, lng in coords]
    body = {
        "origins": waypoints,
        "destinations": waypoints,
        "travelMode": "DRIVE",  # araçla sürüş mesafesi (kuş uçuşu DEĞİL)
        "routingPreference": "TRAFFIC_UNAWARE",  # trafikten bağımsız, sabit sonuç
    }
    elements = _post_routes(
        ROUTE_MATRIX_URL, body, "originIndex,destinationIndex,distanceMeters,duration,condition", api_key
    )

    for el in elements:
        i, j = el.get("originIndex", 0), el.get("destinationIndex", 0)
        if i == j:
            continue
        if el.get("condition") != "ROUTE_EXISTS":
            raise RuntimeError(f"{i}->{j} için rota bulunamadı: {el.get('condition')}")
        dist_km[i][j] = el.get("distanceMeters", 0) / 1000.0  # metre -> km
        dur_min[i][j] = float(el["duration"].rstrip("s")) / 60.0  # "754s" -> dakika
    return dist_km, dur_min


# ---------------------------------------------------------------------------
# 3) Yol çizgisi (Routes API - computeRoutes), harita için
# ---------------------------------------------------------------------------
def directions_polyline(a: tuple[float, float], b: tuple[float, float], api_key: str):
    """a -> b arasındaki gerçek yolu [(lat, lng), ...] nokta listesi olarak döndürür."""
    body = {"origin": _waypoint(*a)["waypoint"], "destination": _waypoint(*b)["waypoint"], "travelMode": "DRIVE"}
    data = _post_routes(ROUTES_URL, body, "routes.polyline.encodedPolyline", api_key)
    if not data.get("routes"):
        return [a, b]
    return decode_polyline(data["routes"][0]["polyline"]["encodedPolyline"])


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
