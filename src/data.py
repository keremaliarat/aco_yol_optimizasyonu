"""
Veri hazırlama ve önbellek (cache) katmanı
==========================================

Amaç: Google API'yi SADECE BİR KEZ çağırıp sonuçları diske kaydetmek; uygulama
sonraki her açılışta API'ye gitmeden bu dosyalardan okusun (hem hızlı hem ücretsiz).

Klasörler
---------
data/google/    -> Google API'den alınan GERÇEK veriler (build_data.py üretir)
    coordinates.csv     : isim, enlem, boylam, Google'ın bulduğu adres
    distance_km.csv     : N x N araç yolu mesafesi (km)
    duration_min.csv    : N x N sürüş süresi (dakika)
    route_legs.json     : harita için "i-j" -> gerçek yol çizgisi noktaları
    meta.json           : verinin kaynağı ve oluşturulma zamanı

data/fallback/  -> API anahtarı OLMADAN uygulamanın açılabilmesi için TAHMİNİ veri.
    Koordinatlar elle girilmiş yaklaşık değerlerdir; mesafeler kuş uçuşu (Haversine)
    x 1.3 yol katsayısı, süreler 30 km/sa ortalama şehir içi hız ile TAHMİN edilmiştir.
    Bu veri GERÇEK DEĞİLDİR, sadece arayüzü denemek içindir.
"""

from __future__ import annotations

import json
import math
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
LOCATIONS_FILE = ROOT / "data" / "locations.json"
GOOGLE_DIR = ROOT / "data" / "google"
FALLBACK_DIR = ROOT / "data" / "fallback"

# Tahmini (fallback) veri için varsayımlar
ROAD_FACTOR = 1.3  # şehir içinde yol mesafesi kuş uçuşundan ~%30 uzundur
CITY_SPEED_KMH = 30.0  # arıza ekibi için ortalama şehir içi hız


# ---------------------------------------------------------------------------
# Yardımcılar
# ---------------------------------------------------------------------------
def load_locations() -> list[dict]:
    """data/locations.json'daki depo + 15 mahalle listesini okur (index 0 = depo)."""
    with open(LOCATIONS_FILE, encoding="utf-8") as f:
        return json.load(f)["locations"]


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """İki koordinat arasındaki kuş uçuşu mesafe (km). Sadece fallback için."""
    r = 6371.0
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def _save_dataset(folder: Path, coords_df: pd.DataFrame, dist, dur, legs: dict, meta: dict) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    names = coords_df["name"].tolist()
    coords_df.to_csv(folder / "coordinates.csv", index=False, encoding="utf-8")
    pd.DataFrame(dist, index=names, columns=names).round(3).to_csv(folder / "distance_km.csv", encoding="utf-8")
    pd.DataFrame(dur, index=names, columns=names).round(2).to_csv(folder / "duration_min.csv", encoding="utf-8")
    (folder / "route_legs.json").write_text(json.dumps(legs, ensure_ascii=False), encoding="utf-8")
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# 1) GERÇEK veri: Google API ile oluştur
# ---------------------------------------------------------------------------
def build_google_dataset(api_key: str, log=print) -> None:
    """Geocoding + Routes API (mesafe matrisi) çağrılarını yapıp data/google/ altına kaydeder."""
    from src import google_maps as gm

    rows = []
    for loc in load_locations():
        result = gm.geocode(loc["query"], api_key)
        if result is None and loc.get("yedek_query"):  # depo adresi bulunamazsa şehir merkezi
            log(f"  '{loc['query']}' bulunamadı, yedek adres deneniyor...")
            result = gm.geocode(loc["yedek_query"], api_key)
        if result is None:
            raise RuntimeError(f"Koordinat bulunamadı: {loc['query']}")
        lat, lng, address = result
        log(f"  {loc['name']:<38} -> {lat:.5f}, {lng:.5f}")
        rows.append({"name": loc["name"], "lat": lat, "lng": lng, "address": address})

    coords_df = pd.DataFrame(rows)
    coords = list(zip(coords_df["lat"], coords_df["lng"]))
    log("Routes API ile mesafe/süre matrisi alınıyor...")
    dist, dur = gm.distance_matrix(coords, api_key)

    meta = {
        "source": "google",
        "label": "Google Maps Geocoding + Routes API (gerçek araç yolu verisi)",
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    _save_dataset(GOOGLE_DIR, coords_df, dist, dur, legs={}, meta=meta)
    log(f"Kaydedildi: {GOOGLE_DIR}")


# ---------------------------------------------------------------------------
# 2) TAHMİNİ veri: API anahtarı yokken kullanılan yedek
# ---------------------------------------------------------------------------
def build_fallback_dataset() -> None:
    """locations.json'daki YAKLAŞIK koordinatlardan tahmini matris üretir."""
    locs = load_locations()
    coords_df = pd.DataFrame(
        [{"name": l["name"], "lat": l["yaklasik_lat"], "lng": l["yaklasik_lng"], "address": "YAKLAŞIK (elle girildi)"} for l in locs]
    )
    pts = list(zip(coords_df["lat"], coords_df["lng"]))
    n = len(pts)
    dist = [[haversine_km(pts[i], pts[j]) * ROAD_FACTOR if i != j else 0.0 for j in range(n)] for i in range(n)]
    dur = [[d / CITY_SPEED_KMH * 60 for d in row] for row in dist]
    meta = {
        "source": "fallback",
        "label": (
            "TAHMİNİ VERİ - Google API kullanılmadı. Koordinatlar yaklaşık, mesafe = kuş uçuşu x "
            f"{ROAD_FACTOR}, süre = {CITY_SPEED_KMH:.0f} km/sa varsayımı."
        ),
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    _save_dataset(FALLBACK_DIR, coords_df, dist, dur, legs={}, meta=meta)


# ---------------------------------------------------------------------------
# Okuma
# ---------------------------------------------------------------------------
def load_dataset(prefer: str = "google") -> dict:
    """Önbellekten veri setini okur. Google verisi yoksa fallback'e düşer.

    Döndürür: {"coords": DataFrame, "distance": ndarray, "duration": ndarray,
               "meta": dict, "folder": Path}
    """
    folder = GOOGLE_DIR if prefer == "google" and (GOOGLE_DIR / "distance_km.csv").exists() else FALLBACK_DIR
    if not (folder / "distance_km.csv").exists():
        build_fallback_dataset()
    return {
        "coords": pd.read_csv(folder / "coordinates.csv"),
        "distance": pd.read_csv(folder / "distance_km.csv", index_col=0).to_numpy(),
        "duration": pd.read_csv(folder / "duration_min.csv", index_col=0).to_numpy(),
        "meta": json.loads((folder / "meta.json").read_text(encoding="utf-8")),
        "folder": folder,
    }


def route_geometry(dataset: dict, tour: list[int], api_key: str | None) -> tuple[list[list[tuple[float, float]]], bool]:
    """Turdaki her ardışık nokta çifti (i -> j) için yol çizgisini döndürür.

    Gerçek veri + API anahtarı varsa Routes API'den gerçek yol çizgisi alınır ve
    route_legs.json'a önbelleğe yazılır (aynı parça bir daha istenmez).
    Aksi halde iki nokta düz çizgiyle birleştirilir.
    Döndürür: (parça listesi, gerçek_yol_mu)
    """
    coords = list(zip(dataset["coords"]["lat"], dataset["coords"]["lng"]))
    legs_file = dataset["folder"] / "route_legs.json"
    cache = json.loads(legs_file.read_text(encoding="utf-8")) if legs_file.exists() else {}
    use_real = dataset["meta"]["source"] == "google"

    segments, changed, all_real = [], False, use_real
    for i, j in zip(tour[:-1], tour[1:]):
        key = f"{i}-{j}"
        if use_real and key not in cache and api_key:
            from src import google_maps as gm

            cache[key] = gm.directions_polyline(coords[i], coords[j], api_key)
            changed = True
        if use_real and key in cache:
            segments.append([tuple(p) for p in cache[key]])
        else:
            segments.append([coords[i], coords[j]])
            all_real = False
    if changed:
        legs_file.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    return segments, all_real
