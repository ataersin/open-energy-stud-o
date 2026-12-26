"""Türkiye geneli güneş ve rüzgâr göstergesi: Open-Meteo'nun bir gün önceden yaptığı hava tahmininden.

EPİAŞ güneş üretimi tahmini yayımlamaz. Panellerin yoğun olduğu yerlerdeki güneş ışınımının ağırlıklı
ortalaması, ülkenin güneş üretiminin saatten saate nasıl değiştiğini gösterir. Rüzgâr göstergesi yalnız
EPİAŞ'ın rüzgâr tahmini yarını içermediğinde kullanılır. Geçmiş için de o günün bir gün önceki tahmini
alınır; böylece sınavda gerçekleşen hava kopya verilmez. Kabuller: docs/kararlar/0055-ptf-tahmini.md
"""

import json
import urllib.parse
from datetime import date, datetime, timedelta

import numpy as np

from hesplan.denetim import SenaryoHatasi
from hesplan.fiyat import TR
from hesplan.uygulama import depo
from hesplan.uygulama.cevrim_ici import _getir

ADRES = "https://previous-runs-api.open-meteo.com/v1/forecast"
ILK_GUN = date(2024, 1, 15)  # önceki tahminlerin arşivi Ocak 2024'te başlar
GUN = 520  # fiyat modelinin en uzun penceresine yeter
YENILE_GUN = 3
ILERI_GUN = 7
# (enlem, boylam, kurulu güçteki yaklaşık pay); paylar varsayımdır, modeli kabaca yönlendirir
GUNES = (
    (37.8, 32.6, 0.25),  # Konya ovası
    (39.7, 33.0, 0.15),  # Ankara çevresi
    (38.7, 35.4, 0.15),  # Kayseri çevresi
    (37.3, 38.0, 0.20),  # Güneydoğu
    (38.5, 28.2, 0.15),  # Ege
    (37.0, 35.3, 0.10),  # Çukurova
)
RUZGAR = (
    (39.8, 26.6, 0.20),  # Çanakkale
    (39.6, 27.9, 0.25),  # Balıkesir
    (38.6, 27.0, 0.30),  # İzmir ve Manisa
    (41.3, 27.6, 0.15),  # Trakya
    (36.3, 36.1, 0.10),  # Hatay
)
TURLER = {"gunes": ("shortwave_radiation", GUNES), "ruzgar": ("wind_speed_80m", RUZGAR)}


def turbin_payi(hiz_ms: np.ndarray) -> np.ndarray:
    """Rüzgâr hızından çalışma payı: 3 m/s'te başlar, 12'de tam güç, 25'te durur."""
    v = np.asarray(hiz_ms, float)
    pay = np.clip((v**3 - 3**3) / (12**3 - 3**3), 0, 1)
    return np.where(v > 25, 0.0, pay)


def _dosya():
    return depo.ana_klasor() / "epias" / "hava.json"


def oku() -> dict:
    """{"gunes": {"2026-01-31": [24 değer]}, "ruzgar": {...}}; hiç alınmadıysa boş."""
    try:
        return json.loads(_dosya().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def guncelle(bugun: date | None = None) -> dict:
    """Eksik günleri ve gelecek haftayı alır. Alınan gün sayısını döndürür."""
    bugun = bugun or datetime.now(TR).date()
    veri, sonuc = oku(), {}
    for tur, (alan, yerler) in TURLER.items():
        kayit = veri.get(tur, {})
        ilk = max(ILK_GUN, bugun - timedelta(days=GUN))
        if kayit and min(kayit) <= ilk.isoformat():
            ilk = max(ilk, date.fromisoformat(max(kayit)) - timedelta(days=ILERI_GUN + YENILE_GUN))
        sorgu = {
            "latitude": ",".join(str(y[0]) for y in yerler),
            "longitude": ",".join(str(y[1]) for y in yerler),
            "hourly": f"{alan},{alan}_previous_day1",
            "start_date": ilk.isoformat(),
            "end_date": (bugun + timedelta(days=ILERI_GUN)).isoformat(),
            "timezone": "Europe/Istanbul",
        } | ({"wind_speed_unit": "ms"} if tur == "ruzgar" else {})
        adres = f"{ADRES}?{urllib.parse.urlencode(sorgu)}"
        yeni = coz(json.loads(_getir(adres, "Türkiye hava tahmini", sure=90)), tur, bugun)
        en_eski = (bugun - timedelta(days=GUN + 30)).isoformat()
        veri[tur] = {g: v for g, v in sorted((kayit | yeni).items()) if g >= en_eski}
        sonuc[tur] = len(yeni)
    _dosya().parent.mkdir(parents=True, exist_ok=True)
    _dosya().write_text(json.dumps(veri), encoding="utf-8")
    return sonuc


def coz(yanit, tur: str, bugun: date) -> dict[str, list[float]]:
    """Yerlerin ağırlıklı ortalaması. Bugüne kadar bir gün önceki tahmin, sonrası için en son tahmin."""
    alan, yerler = TURLER[tur]
    try:
        yanit = yanit if isinstance(yanit, list) else [yanit]
        if len(yanit) != len(yerler):
            raise ValueError
        zaman = yanit[0]["hourly"]["time"]
        gunler = [z[:10] for z in zaman[::24]]
        if len(zaman) % 24 or any(y["hourly"]["time"] != zaman for y in yanit):
            raise ValueError

        def al(ad):
            d = [np.array(y["hourly"][ad], float).reshape(-1, 24) for y in yanit]
            d = [turbin_payi(x) for x in d] if tur == "ruzgar" else d
            agirlik = np.array([y[2] for y in yerler])
            return np.tensordot(agirlik / agirlik.sum(), np.array(d), 1)

        son, onceki = al(alan), al(f"{alan}_previous_day1")
    except (KeyError, TypeError, ValueError, IndexError):
        raise SenaryoHatasi("Türkiye hava tahmini beklenen biçimde gelmedi") from None
    sonuc = {}
    for i, g in enumerate(gunler):
        x = onceki[i] if g <= bugun.isoformat() else son[i]
        if np.isfinite(x).all():
            sonuc[g] = np.round(x, 4).tolist()
    return sonuc
