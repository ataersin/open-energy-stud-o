"""Saatlik yağıştan saatlik gelen suya: yağmur akarsuya ne kadar gecikmeyle ve nasıl yayılarak gelir?

Yağmurun akışa geçen payı SCS birim hidrografıyla saatlere yayılır. Günlük debinin düzeyi bu modülden değil,
`isletme.su_tahmini`nden gelir; burada yalnız gün içindeki dağılım bulunur. Kurallar:
docs/kararlar/0055-saatlik-yagis-ve-akis.md
"""

import itertools
from datetime import date, datetime, timedelta

import numpy as np

from hesplan.denetim import SenaryoHatasi, _sayi
from hesplan.taskin import BIRIM_Q, BIRIM_T, gecis_suresi
from hesplan.yagis_akis import KAR_SINIRI

ADIM = 0.25  # saat; birim hidrografın hesap adımı
AKIS_PAYI = (0.1, 0.9)  # yağışın akışa geçen payının sınırları
VARSAYILAN_PAY = 0.4
EN_COK_HIZLI = 0.8  # bir günün suyunda yağmurdan hemen gelen payın üst sınırı


def toplanma_suresi(alan_km2: float, boy_km: float | None = None, egim: float | None = None):
    """Suyun havzanın en uzak ucundan gelme süresi (saat) ve bulunduğu yöntem.

    Dere boyu ve eğimi biliniyorsa Kirpich, yoksa yalnız alanla Pilgrim-McDermott: 0,76 A^0,38."""
    if boy_km and egim:
        return gecis_suresi(boy_km, egim), "Kirpich, dere boyu ve eğimi"
    return 0.76 * alan_km2**0.38, "Pilgrim-McDermott, yalnız yağış alanı"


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
    isteğe bağlı `boy_km`, `egim` ve `akis_payi` (yağışın akışa geçen payı)."""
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
    tc, yontem = toplanma_suresi(alan, g.get("boy_km"), g.get("egim"))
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
    # Günün suyunun en çok EN_COK_HIZLI kadarı yağmurdan sayılır; aşıyorsa bütün yağmur payı küçülür
    n = len(gunler)
    hizli = np.bincount(no, dogrudan[sec], n) / np.bincount(no, minlength=n)
    kat = min(
        1.0, float(np.min(EN_COK_HIZLI * debi["orta"][hizli > 0] / hizli[hizli > 0], initial=1))
    )
    orta = kat * dogrudan[sec] + _gunluk_yumusak(debi["orta"] - kat * hizli, no)
    oran = {
        k: np.divide(debi[k], debi["orta"], out=np.ones(len(gunler)), where=debi["orta"] > 0)[no]
        for k in ("az", "cok")
    }
    return {
        "zaman": [z.isoformat(timespec="minutes") for z, s in zip(zaman, sec, strict=True) if s],
        "yagis_mm": yagis[sec].tolist(),
        "yagmur_mm": yagmur[sec].tolist(),
        "sicaklik": sicaklik[sec].tolist(),
        "gelen_m3s": orta.tolist(),
        "gelen_az_m3s": (orta * oran["az"]).tolist(),
        "gelen_cok_m3s": (orta * oran["cok"]).tolist(),
        "toplanma_saat": tc,
        "yontem": yontem,
        "akis_payi": pay,
        "yagmurdan_m3s": (kat * dogrudan[sec]).tolist(),
        # 10 mm'lik bir saatlik yağmurun akarsuya eklediği debi
        "ornek_m3s": (10 * pay * alan / 3.6 * birim).tolist(),
        "tepe_saat": int(np.argmax(birim)) + 1,
        "yarisi_saat": int(np.searchsorted(np.cumsum(birim), 0.5)) + 1,
        "hepsi_saat": int(np.searchsorted(np.cumsum(birim), 0.95)) + 1,
    }
