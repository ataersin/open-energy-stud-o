"""Kurak ve sulu yılların üretime, belirsizliklerin kazanca etkisi; gölün çamurla dolması.

Kurallar ve kabuller: docs/kararlar/0011-piyasa-fikirleri.md
"""

import math
from statistics import NormalDist

import numpy as np

from hesplan import fizibilite as fz
from hesplan.denetim import SenaryoHatasi, _sayi
from hesplan.ekonomi import Proje
from hesplan.gunluk_akis import YIL_SAPMASI
from hesplan.havza import aylik_akis

DENEME = 5000
KATLAR = (0.0, 0.3, 0.6, 0.8, 1.0, 1.25, 1.6, 2.2, 3.0)  # yıllık planın çözüldüğü akış katları
VARSAYIM_DEGISKENLIK = YIL_SAPMASI  # geçmiş yıllar bilinmiyorsa
SEDIMENT_T_M3 = 1.1  # göl tabanına çöken malzemenin kuru birim ağırlığı


def yil_katlari(yagis_mm: list, sicaklik: list, enlem: float) -> list[float]:
    """Her yılın akışı / ortalama yılın akışı. Yıllar aylık yağış ve sıcaklıktan hesaplanır."""
    akis = [
        aylik_akis(y, s, enlem, 1.0)["ortalama_m3s"]
        for y, s in zip(yagis_mm, sicaklik, strict=True)
    ]
    ort = sum(akis) / len(akis)
    if ort <= 0:
        raise SenaryoHatasi("Geçmiş yıllarda akış hesaplanamadı")
    return [a / ort for a in akis]


def varsayilan_katlar(adet: int = 35) -> list[float]:
    """Ortalaması 1, değişkenliği VARSAYIM_DEGISKENLIK olan lognormal dağılımın eşit aralıkları."""
    s = math.sqrt(math.log(1 + VARSAYIM_DEGISKENLIK**2))
    x = [math.exp(s * NormalDist().inv_cdf((i + 0.5) / adet)) for i in range(adet)]
    return [v * adet / sum(x) for v in x]


def npv_dizisi(p: Proje, yatirim: np.ndarray, isletme: np.ndarray, gelir: np.ndarray) -> np.ndarray:
    """Her satırı bir deneme olan yıllık gelirlerin NPV'si. Vergi ekonomi.nakit_akisi ile aynıdır."""
    n, omur = gelir.shape
    pay = np.array(p.yatirim_tl) / math.fsum(p.yatirim_tl)
    npv = -yatirim * (pay / (1 + p.iskonto_orani) ** np.arange(len(pay))).sum()
    zarar = np.zeros((n, p.zarar_devir_yil))  # sütun 0: en eski yıl
    for i in range(omur):
        kar = gelir[:, i] - isletme
        matrah = kar - (yatirim / p.amortisman_yil if i < p.amortisman_yil else 0.0)
        if i == omur - 1:
            matrah = matrah - yatirim * max(0, 1 - omur / p.amortisman_yil)
        artik = np.maximum(matrah, 0)
        for j in range(p.zarar_devir_yil):
            dusulen = np.minimum(artik, zarar[:, j])
            zarar[:, j] -= dusulen
            artik = artik - dusulen
        if p.zarar_devir_yil:
            zarar = np.c_[zarar[:, 1:], np.maximum(-matrah, 0)]
        npv = npv + (kar - artik * p.vergi_orani) / (1 + p.iskonto_orani) ** (len(pay) + i)
    return npv


def risk(g: dict) -> dict:
    """Yılların üretimi (P50, P90) ve 5.000 denemede NPV dağılımı."""
    temel = fz.fizibilite(g)
    if temel["enerji_mwh"] <= 0:
        raise SenaryoHatasi("Üretim yok; risk hesaplanamadı")
    katlar = g.get("yil_katlari") or varsayilan_katlar()
    sapma = {"akis": 0.25, "fiyat": 0.15, "yatirim": 0.2} | (g.get("belirsizlik") or {})
    for ad, x in [*sapma.items(), *(("yıl katı", k) for k in katlar)]:
        _sayi(ad, x)
        if x < 0:
            raise SenaryoHatasi(f"{ad} negatif olamaz")
    enerji_egri, gelir_egri = [], []
    for k in KATLAR:
        e, t = (0.0, 0.0) if k == 0 else fz.yil_uretimi(g, k)
        enerji_egri.append(e)
        gelir_egri.append(t)
    k = np.array(katlar)
    enerji = np.interp(k, KATLAR, enerji_egri)
    proje = fz.proje(g, temel)
    uretec = np.random.default_rng(1)

    def carpan(s, adet=DENEME):  # ortalaması 1 olan lognormal
        t = math.sqrt(math.log(1 + s * s))
        return np.exp(t * uretec.standard_normal(adet) - t * t / 2)

    akis, fiyat, yatirim = carpan(sapma["akis"]), carpan(sapma["fiyat"]), carpan(sapma["yatirim"])
    yil = uretec.integers(0, len(k), (DENEME, proje.omur_yil))
    gelir = np.interp(k[yil] * akis[:, None], KATLAR, gelir_egri) * fiyat[:, None]
    npv = npv_dizisi(proje, temel["yatirim_tl"] * yatirim, temel["isletme_tl_yil"] * yatirim, gelir)
    p10, p50, p90 = np.percentile(npv, [90, 50, 10])  # P90: denemelerin %90'ının aştığı değer
    alt, ust = np.percentile(npv, [0.5, 99.5])
    if ust <= alt:
        alt, ust = alt - 1, ust + 1
    adet, sinir = np.histogram(npv, bins=np.linspace(alt, ust, 31))
    return {
        "yillar": g.get("yillar"),
        "varsayim": not g.get("yil_katlari"),
        "kat": k.tolist(),
        "enerji_mwh": enerji.tolist(),
        "enerji_p50_mwh": float(np.percentile(enerji, 50)),
        "enerji_p90_mwh": float(np.percentile(enerji, 10)),
        "npv_p10_tl": float(p10),
        "npv_p50_tl": float(p50),
        "npv_p90_tl": float(p90),
        "zarar_olasiligi": float((npv < 0).mean()),
        "npv_sinir_tl": sinir.tolist(),
        "npv_pay": (adet / DENEME).tolist(),
        "belirsizlik": sapma,
    }


def tutma_orani(hacim_akis_orani: float) -> float:
    """Brune eğrisinin orta çizgisi (Gill): gelen çamurun gölde kalan payı."""
    x = hacim_akis_orani
    return min(1.0, x / (0.012 + 1.02 * x)) if x > 0 else 0.0


def dolma(g: dict) -> dict:
    """Gölün toplam hacminin çamurla azalması. Çamurun gölün her yerine dağıldığı varsayılır."""
    hacim, akis = g["maks_hm3"], g["ortalama_akis_m3s"] * 31.536
    verim, alan = g["sediment_t_km2_yil"], g["alan_km2"]
    for ad, x in (("Göl hacmi", hacim), ("Akış", akis), ("Sediment", verim), ("Alan", alan)):
        _sayi(ad, x)
        if x < 0 or (x == 0 and ad != "Sediment"):
            raise SenaryoHatasi(f"{ad} pozitif olmalı")
    seri, yari, ilk = [hacim], None, tutma_orani(hacim / akis)
    for yil in range(1, 201):
        v = seri[-1]
        v -= verim * alan * tutma_orani(v / akis) / SEDIMENT_T_M3 / 1e6
        seri.append(max(0.0, v))
        if yari is None and seri[-1] <= hacim / 2:
            yari = yil
    return {
        "hacim_hm3": seri[:101],
        "tutma": ilk,
        "yari_yil": yari,
        "yillik_kayip_orani": (seri[0] - seri[1]) / hacim,
    }
