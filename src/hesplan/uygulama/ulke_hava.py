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
ERKEN_GUN = (
    140  # kaç günün 2-7 gün önceden yapılmış tahmini saklanır; fiyat denemesi son 127 güne bakar
)
AYAR_EN_AZ_GUN = 42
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
        _erken_guncelle(veri, tur, sorgu, bugun)
        en_eski = (bugun - timedelta(days=GUN + 30)).isoformat()
        veri[tur] = {g: v for g, v in sorted((kayit | yeni).items()) if g >= en_eski}
        sonuc[tur] = len(yeni)
    _dosya().parent.mkdir(parents=True, exist_ok=True)
    _dosya().write_text(json.dumps(veri), encoding="utf-8")
    return sonuc


def _erken_guncelle(veri: dict, tur: str, sorgu: dict, bugun: date) -> None:
    """2-7 gün önceden yapılmış tahminler: {"erken": {"gunes": {"2": {gün: [24 değer]}}}}. Bugünden L gün
    sonrası için L gün önceki tahmin, en son tahmindir."""
    alan, kayit = TURLER[tur][0], veri.setdefault("erken", {}).setdefault(tur, {})
    ilk = bugun - timedelta(days=ERKEN_GUN)
    eski = [max(g) for g in kayit.values() if g]
    if len(eski) == ILERI_GUN - 1:
        ilk = max(ilk, date.fromisoformat(min(eski)) - timedelta(days=ILERI_GUN + YENILE_GUN))
    onceler = range(2, ILERI_GUN + 1)
    alanlar = [alan, *(f"{alan}_previous_day{n}" for n in onceler)]
    adres = f"{ADRES}?{urllib.parse.urlencode(sorgu | {'hourly': ','.join(alanlar), 'start_date': ilk.isoformat()})}"
    gunler, son, *diziler = _oku_yanit(
        json.loads(_getir(adres, "Türkiye hava tahmini", sure=90)), tur, alanlar
    )
    en_eski = (bugun - timedelta(days=ERKEN_GUN)).isoformat()
    for n, x in zip(onceler, diziler, strict=True):
        yarin = (bugun + timedelta(days=n)).isoformat()
        yeni = {
            g: np.round(v, 4).tolist()
            for i, g in enumerate(gunler)
            if g <= yarin and np.isfinite(v := son[i] if g == yarin else x[i]).all()
        }
        hepsi = kayit.get(str(n), {}) | yeni
        kayit[str(n)] = {g: v for g, v in sorted(hepsi.items()) if g >= en_eski}


def ileri_gunler(hedef: dict, tur: str, hava: dict, ilk_tahmin: date, bugun: date) -> dict | None:
    """Fiyat tahmininin 1-7. günleri için rüzgâr veya güneş, tahminin yapıldığı gün bilinen hâliyle.

    `hedef`, modelin öğrendiği seridir (EPİAŞ rüzgârı veya bir gün önceki hava tahmini). Uzak günün hava
    tahmini daha az tutar; olduğu gibi kullanılsa model ona yarınınki kadar güvenir. Bu yüzden her uzaklık
    için, saat ortalamasından sapma son günlerde hedefe uyan oranla küçültülür (en küçük kareler)."""
    erken, fark = hava.get("erken", {}).get(tur, {}), max(1, (ilk_tahmin - bugun).days)
    ilk = min((min(g) for g in erken.values() if g), default=None)
    if ilk is None:
        return None
    gunler = [
        (date.fromisoformat(ilk) + timedelta(days=i)).isoformat()
        for i in range((ilk_tahmin - date.fromisoformat(ilk)).days + ILERI_GUN)
    ]
    sonuc = []
    for uzak in range(fark, ILERI_GUN + 1):
        if uzak == 1:
            sonuc.append([v for g in gunler for v in hedef.get(g) or [None] * 24])
            continue
        x = erken.get(str(uzak), {})
        ortak = [g for g in x if g in hedef and g <= bugun.isoformat()]
        if len(ortak) < AYAR_EN_AZ_GUN:
            return None
        a, y = np.array([x[g] for g in ortak]), np.array([hedef[g] for g in ortak], float)
        a_ort, y_ort = a.mean(axis=0), y.mean(axis=0)
        egim = max(
            0.0, float(((a - a_ort) * (y - y_ort)).sum() / max(((a - a_ort) ** 2).sum(), 1e-12))
        )
        hane = 0 if y.max() > 100 else 3
        satir = []
        for g in gunler:
            v = [None] * 24
            if g in x:
                v = np.round(np.maximum(0, y_ort + egim * (np.array(x[g]) - a_ort)), hane).tolist()
            satir += v
        sonuc.append(satir)
    return {"ilk_gun": f"{gunler[0]}T00:00+03:00", "degerler": sonuc}


def coz(yanit, tur: str, bugun: date) -> dict[str, list[float]]:
    """Yerlerin ağırlıklı ortalaması. Bugüne kadar bir gün önceki tahmin, sonrası için en son tahmin."""
    alan = TURLER[tur][0]
    gunler, son, onceki = _oku_yanit(yanit, tur, [alan, f"{alan}_previous_day1"])
    sonuc = {}
    for i, g in enumerate(gunler):
        x = onceki[i] if g <= bugun.isoformat() else son[i]
        if np.isfinite(x).all():
            sonuc[g] = np.round(x, 4).tolist()
    return sonuc


def _oku_yanit(yanit, tur: str, alanlar: list[str]) -> list:
    """Günler ve her alan için gün x 24 değer: yerlerin ağırlıklı ortalaması."""
    yerler = TURLER[tur][1]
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

        return [gunler, *(al(ad) for ad in alanlar)]
    except (KeyError, TypeError, ValueError, IndexError):
        raise SenaryoHatasi("Türkiye hava tahmini beklenen biçimde gelmedi") from None
