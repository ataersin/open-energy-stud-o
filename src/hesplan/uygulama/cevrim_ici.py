"""Harita için internetten açık veri alır. Uygulamanın öbür bölümleri internetsiz çalışır.

Kaynaklar ve koşulları: docs/kararlar/0007-harita.md. İsteklerde kullanıcıya veya projeye ait bilgi
gönderilmez; yalnız seçilen yerin koordinatı gider.
"""

import json
import math
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from itertools import pairwise

from hesplan.denetim import SenaryoHatasi
from hesplan.havza import AY_GUN, hat_kaybi
from hesplan.uygulama import depo

KARO = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{}/{}/{}.png"
IKLIM = "https://power.larc.nasa.gov/api/temporal/climatology/point"
DEBI = "https://flood-api.open-meteo.com/v1/flood"
HAT = "https://overpass-api.de/api/interpreter"
AYLAR = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
YARICAP_KM = 6371.0


def _getir(adres: str, kaynak: str, veri: bytes | None = None, sure: float = 40) -> bytes:
    istek = urllib.request.Request(adres, veri, {"User-Agent": "HES-Planlayici/1.0"})
    try:
        with urllib.request.urlopen(istek, timeout=sure) as yanit:
            return yanit.read()
    except (urllib.error.URLError, TimeoutError, ConnectionError) as hata:
        raise SenaryoHatasi(
            f"{kaynak} verisine ulaşılamadı. İnternet bağlantısını denetleyip yeniden deneyin "
            f"({getattr(hata, 'code', None) or getattr(hata, 'reason', hata)})"
        ) from None


def karo(zoom: int, x: int, y: int) -> bytes:
    """Yükseklik karosu; bir kez indirilen karo bilgisayarda saklanır."""
    if not (0 <= zoom <= 15 and 0 <= x < 2**zoom and 0 <= y < 2**zoom):
        raise SenaryoHatasi("Harita sınırının dışı")
    dosya = depo.ana_klasor() / "harita-onbellek" / f"{zoom}-{x}-{y}.png"
    if dosya.exists():
        return dosya.read_bytes()
    veri = _getir(KARO.format(zoom, x, y), "Yükseklik")
    dosya.parent.mkdir(parents=True, exist_ok=True)
    gecici = dosya.with_suffix(f".{id(veri)}.tmp")
    gecici.write_bytes(veri)
    gecici.replace(dosya)
    return veri


def iklim(enlem: float, boylam: float) -> dict:
    """Uzun yıllar aylık yağış (mm) ve sıcaklık (derece): NASA POWER, yaklaşık 50 km'lik hücre."""
    sorgu = urllib.parse.urlencode(
        {
            "parameters": "PRECTOTCORR,T2M",
            "community": "RE",
            "latitude": round(enlem, 3),
            "longitude": round(boylam, 3),
            "format": "JSON",
        }
    )
    return iklim_coz(json.loads(_getir(f"{IKLIM}?{sorgu}", "NASA POWER iklim")))


def iklim_coz(veri: dict) -> dict:
    try:
        seriler = veri["properties"]["parameter"]
        yagis = [float(seriler["PRECTOTCORR"][a]) * g for a, g in zip(AYLAR, AY_GUN, strict=True)]
        sicaklik = [float(seriler["T2M"][a]) for a in AYLAR]
        kot = float(veri["geometry"]["coordinates"][2])
    except (KeyError, IndexError, TypeError, ValueError):
        raise SenaryoHatasi("NASA POWER beklenen biçimde yanıt vermedi") from None
    if min(yagis) < 0 or min(sicaklik) < -100:  # -999: veri yok
        raise SenaryoHatasi("NASA POWER'da bu yer için veri yok")
    return {"yagis_mm": yagis, "sicaklik": sicaklik, "kot_m": kot}


def model_debisi(enlem: float, boylam: float) -> dict:
    """Son 10 tam yılın aylık ortalama akarsu debisi: GloFAS, Open-Meteo üzerinden (5 km hücre)."""
    yil = datetime.now(UTC).year
    sorgu = urllib.parse.urlencode(
        {
            "latitude": round(enlem, 4),
            "longitude": round(boylam, 4),
            "daily": "river_discharge",
            "start_date": f"{yil - 10}-01-01",
            "end_date": f"{yil - 1}-12-31",
        }
    )
    veri = json.loads(_getir(f"{DEBI}?{sorgu}", "GloFAS akış"))
    return debi_coz(veri) | {"yillar": f"{yil - 10}-{yil - 1}"}


def debi_coz(veri: dict) -> dict:
    aylar = [[] for _ in range(12)]
    try:
        for gun, q in zip(veri["daily"]["time"], veri["daily"]["river_discharge"], strict=True):
            if q is not None:
                aylar[int(gun[5:7]) - 1].append(q)
    except (KeyError, TypeError, ValueError):
        raise SenaryoHatasi("GloFAS beklenen biçimde yanıt vermedi") from None
    if not all(aylar):
        raise SenaryoHatasi("GloFAS'ta bu yer için akarsu debisi yok")
    debi = [sum(a) / len(a) for a in aylar]
    return {
        "debi_m3s": debi,
        "ortalama_m3s": sum(d * g for d, g in zip(debi, AY_GUN, strict=True)) / sum(AY_GUN),
    }


def yakin_hat(enlem: float, boylam: float, guc_mw: float) -> dict:
    """En yakın iletim hatları (OpenStreetMap) ve o hatta bağlanmanın tam güçteki kaybı."""
    for yaricap in (15_000, 50_000):
        sorgu = (
            f'[out:json][timeout:30];way["power"~"^(line|minor_line)$"]["voltage"]'
            f"(around:{yaricap},{enlem:.4f},{boylam:.4f});out tags geom;"
        )
        govde = urllib.parse.urlencode({"data": sorgu}).encode()
        veri = json.loads(_getir(HAT, "OpenStreetMap", govde))
        hatlar = hat_coz(veri, enlem, boylam, guc_mw)
        if hatlar:
            return {"hatlar": hatlar, "yaricap_km": yaricap / 1000}
    return {"hatlar": [], "yaricap_km": 50}


def hat_coz(veri: dict, enlem: float, boylam: float, guc_mw: float) -> list[dict]:
    """Her gerilim için en yakın nokta; önerilen, kaybı %5'in altında kalan en yakın hattır."""
    en_yakin = {}
    for yol in veri.get("elements", []):
        gerilimler = [
            int(g) / 1000
            for g in yol.get("tags", {}).get("voltage", "").split(";")
            if g.strip().isdigit()
        ]
        if not gerilimler or not yol.get("geometry"):
            continue
        uzaklik, nokta = _yola_uzaklik(yol["geometry"], enlem, boylam)
        for kv in set(gerilimler):
            if kv >= 30 and (kv not in en_yakin or uzaklik < en_yakin[kv]["uzaklik_km"]):
                en_yakin[kv] = {
                    "kv": kv,
                    "uzaklik_km": uzaklik,
                    "enlem": nokta[0],
                    "boylam": nokta[1],
                }
    hatlar = sorted(en_yakin.values(), key=lambda h: h["uzaklik_km"])
    for h in hatlar:
        h["kayip_orani"] = hat_kaybi(guc_mw, h["uzaklik_km"], h["kv"])
    uygun = next((h for h in hatlar if h["kayip_orani"] <= 0.05), None)
    for h in hatlar:
        h["onerilen"] = h is uygun
    return hatlar


def _yola_uzaklik(geometri: list[dict], enlem: float, boylam: float):
    """Kırık çizgiye en kısa uzaklık (km) ve en yakın nokta; küçük alanda düzlem kabulüyle."""
    kx = math.radians(1) * YARICAP_KM * math.cos(math.radians(enlem))
    ky = math.radians(1) * YARICAP_KM
    p = [((g["lon"] - boylam) * kx, (g["lat"] - enlem) * ky) for g in geometri]
    en_iyi = (math.hypot(*p[0]), p[0])
    for (x0, y0), (x1, y1) in pairwise(p):
        dx, dy = x1 - x0, y1 - y0
        boy = dx * dx + dy * dy
        t = max(0.0, min(1.0, -(x0 * dx + y0 * dy) / boy)) if boy else 0.0
        n = (x0 + t * dx, y0 + t * dy)
        en_iyi = min(en_iyi, (math.hypot(*n), n))
    uzaklik, (x, y) = en_iyi
    return uzaklik, (enlem + y / ky, boylam + x / kx)
