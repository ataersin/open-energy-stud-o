"""Saatlik yağıştan saatlik gelen suya: yağmur akarsuya ne kadar gecikmeyle ve nasıl yayılarak gelir?

Yağmurun akışa geçen payı SCS birim hidrografıyla saatlere yayılır. Günlük debinin düzeyi bu modülden değil,
`isletme.su_tahmini`nden gelir; burada yalnız gün içindeki dağılım bulunur. Kurallar:
docs/kararlar/0056-saatlik-yagis-ve-akis.md
"""

import itertools
from datetime import date, datetime, timedelta

import numpy as np

from hesplan.denetim import SenaryoHatasi, _sayi
from hesplan.taskin import BIRIM_Q, BIRIM_T
from hesplan.yagis_akis import KAR_SINIRI

ADIM = 0.25  # saat; birim hidrografın hesap adımı
AKIS_PAYI = (0.1, 0.9)  # yağışın akışa geçen payının sınırları
VARSAYILAN_PAY = 0.4
TABAN_GUN = 3  # günlük suyun son bu kadar gündeki en azı taban sayılır
EN_AZ_HIZLI = 0.1  # günlük tahmin artış göstermese de yeni yağmurdan sayılabilen pay


def toplanma_suresi(alan_km2: float) -> float:
    """Suyun havzanın en uzak ucundan gelme süresi, saat. Pilgrim-McDermott: 0,76 A^0,38."""
    return 0.76 * alan_km2**0.38


def birim_hidrograf(tc_saat: float) -> np.ndarray:
    """1 saatte yağan yağmurun, sonraki her saatte akarsuya gelen payı. Toplamı 1'dir."""
    tp = 0.5 + 0.6 * tc_saat  # yağmurun başından tepeye
    t = np.arange(0, BIRIM_T[-1] * tp + 1 + ADIM, ADIM)
    birikim = np.r_[0, np.cumsum(np.interp((t[1:] + t[:-1]) / 2 / tp, BIRIM_T, BIRIM_Q))]
    saatlik = np.diff(np.interp(np.arange(0, np.ceil(t[-1]) + 1), t, birikim))
    return saatlik / saatlik.sum()


def _gunluk_yumusak(hedef: np.ndarray, gun_no: np.ndarray) -> np.ndarray:
    """Gün ortalamaları `hedef` olan, gün ortalarından geçen yumuşak saatlik seri."""
    n, saat = len(hedef), np.arange(len(gun_no))
    adet = np.bincount(gun_no, minlength=n)
    merkez = np.bincount(gun_no, saat, n) / adet
    dugum = hedef.copy()
    for _ in range(30):
        q = np.maximum(0.0, np.interp(saat, merkez, dugum))
        dugum = dugum + hedef - np.bincount(gun_no, q, n) / adet
    ort = np.bincount(gun_no, q, n) / adet
    return q * np.divide(hedef, ort, out=np.zeros(n), where=ort > 0)[gun_no]


def saatlik(g: dict) -> dict:
    """Saatlik gelen su, m3/s.

    `hava`: zaman (ISO, saat başı), yagis_mm, sicaklik; `gunluk`: tarih, orta, az, cok (m3/s); `alan_km2`;
    isteğe bağlı `toplanma_saat` (yoksa alandan) ve `akis_payi` (yağışın akışa geçen payı)."""
    hava, gunluk, alan = g["hava"], g["gunluk"], g["alan_km2"]
    _sayi("Yağış alanı", alan)
    if not 0.01 <= alan <= 1e6:
        raise SenaryoHatasi("Yağış alanı 0,01 ile 1.000.000 km² arasında olmalı")
    pay = g.get("akis_payi") or VARSAYILAN_PAY
    _sayi("Yağışın akışa geçen payı", pay)
    pay = min(AKIS_PAYI[1], max(AKIS_PAYI[0], pay))
    zaman = [datetime.fromisoformat(z) for z in hava["zaman"]]
    if len(zaman) < 24 or any(b - a != timedelta(hours=1) for a, b in itertools.pairwise(zaman)):
        raise SenaryoHatasi("Saatlik yağış en az bir gün ve aralıksız olmalı")
    yagis = np.array([x or 0.0 for x in hava["yagis_mm"]], float)
    sicaklik = np.array([5.0 if x is None else x for x in hava["sicaklik"]], float)
    alt, ust = KAR_SINIRI
    yagmur = yagis * np.clip((sicaklik - alt) / (ust - alt), 0, 1)
    if tc := g.get("toplanma_saat"):
        _sayi("Toplanma süresi", tc)
        if not 0.1 <= tc <= 240:
            raise SenaryoHatasi("Toplanma süresi 0,1 ile 240 saat arasında olmalı")
    else:
        tc = toplanma_suresi(alan)
    birim = birim_hidrograf(tc)
    # 1 saatte 1 mm = alan / 3,6 m3/s
    dogrudan = np.convolve(pay * yagmur, birim)[: len(yagmur)] * alan / 3.6

    sira = {date.fromisoformat(t): i for i, t in enumerate(gunluk["tarih"])}
    sec = np.array([z.date() in sira for z in zaman])
    if not sec.any():
        raise SenaryoHatasi("Saatlik yağış ile günlük akış tahmininin ortak günü yok")
    gunler = sorted({z.date() for z in zaman if z.date() in sira})
    no = np.array([gunler.index(z.date()) for z, s in zip(zaman, sec, strict=True) if s])
    debi = {k: np.array([gunluk[k][sira[d]] for d in gunler], float) for k in ("az", "orta", "cok")}
    n = len(gunler)
    adet = np.bincount(no, minlength=n)
    hizli = np.bincount(no, dogrudan[sec], n) / adet
    # Yeni yağmurun suyu, günlük tahminin son günlerin tabanı üstündeki artışı kadardır; artış
    # yoksa en çok EN_AZ_HIZLI payı gösterilir. Yoksa yağmur saatinde taban yapay olarak çukurlaşır
    taban = np.array([debi["orta"][max(0, i - TABAN_GUN) : i + 1].min() for i in range(n)])
    izin = np.maximum(debi["orta"] - taban, EN_AZ_HIZLI * debi["orta"])
    pay_gun = np.minimum(1, np.divide(izin, hizli, out=np.ones(n), where=hizli > 1e-12))
    merkez = np.bincount(no, np.arange(len(no)), n) / adet
    yeni = dogrudan[sec] * np.interp(np.arange(len(no)), merkez, pay_gun)
    # Komşu günlerin payı araya girince günün suyunu aşan pay kısılır
    yeni_gun = np.bincount(no, yeni, n) / adet
    asan = np.divide(debi["orta"], yeni_gun, out=np.ones(n), where=yeni_gun > debi["orta"])
    yeni, yeni_gun = yeni * asan[no], yeni_gun * asan
    orta = yeni + _gunluk_yumusak(debi["orta"] - yeni_gun, no)
    # Az ve çok su, beklenenle aynı biçimde dağılır; beklenen su yoksa güne eşit yayılır
    sinir = {
        k: np.where(
            debi["orta"][no] > 0,
            orta * np.divide(debi[k], debi["orta"], out=np.ones(n), where=debi["orta"] > 0)[no],
            debi[k][no],
        )
        for k in ("az", "cok")
    }
    return {
        "zaman": [z.isoformat(timespec="minutes") for z, s in zip(zaman, sec, strict=True) if s],
        "yagis_mm": yagis[sec].tolist(),
        "yagmur_mm": yagmur[sec].tolist(),
        "sicaklik": sicaklik[sec].tolist(),
        "gelen_m3s": orta.tolist(),
        "gelen_az_m3s": sinir["az"].tolist(),
        "gelen_cok_m3s": sinir["cok"].tolist(),
        "toplanma_saat": tc,
        "akis_payi": pay,
        "yagmurdan_m3s": yeni.tolist(),
        # 10 mm'lik bir saatlik yağmurun akarsuya eklediği debi
        "ornek_m3s": (10 * pay * alan / 3.6 * birim).tolist(),
        "tepe_saat": int(np.argmax(birim)) + 1,
        "yarisi_saat": int(np.searchsorted(np.cumsum(birim), 0.5)) + 1,
        "hepsi_saat": int(np.searchsorted(np.cumsum(birim), 0.95)) + 1,
    }
