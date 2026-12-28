"""Denge bacası: tünelle baca arasındaki kütle salınımı, gereken kesit ve cebri borudaki kazanç.

Yöntem ve sınırları: docs/kararlar/0023-denge-bacasi.md
z: bacadaki su seviyesinin göl seviyesine göre yüksekliği, m (yukarı artı).
"""

import math

import numpy as np

from hesplan.denetim import SenaryoHatasi, _sayi
from hesplan.fizibilite import _oku, et_kalinligi_m
from hesplan.su_yolu import G, dalga_hizi, darbe_ya_da_hata, kayiplar

OLAYLAR = {"kapanma": (1.0, 0.0), "acilma": (0.0, 1.0), "yarim": (0.5, 1.0)}
BACA_GUVENLIK = 1.6  # Thoma kesitinin katı; İTÜ ders notu 1,5-1,8 önerir


def tunel_kaybi(debi: float, cap: float, boy: float, manning: float) -> float:
    """Manning ile dairesel tünelde yük kaybı, m."""
    hiz = 4 * debi / math.pi / cap**2
    return manning**2 * boy * hiz**2 / (cap / 4) ** (4 / 3)


def thoma_kesiti(cap: float, boy: float, manning: float, net_dusu_m: float) -> float:
    """Salınımın sönmesi için en küçük baca kesiti, m2: F = L f / (2 g b H), kayıp = b V^2."""
    b = manning**2 * boy / (cap / 4) ** (4 / 3)
    return boy * math.pi * cap**2 / 4 / (2 * G * b * net_dusu_m)


def salinim(
    bas: float,
    son: float,
    brut: float,
    cap: float,
    boy: float,
    manning: float,
    kesit: float,
    sure: float,
    olay_s: float = 0.0,
    sabit_guc: bool = True,
    adim: int = 6000,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Türbin debisi bas'tan son'a geçerken (zaman s, baca seviyesi z m, tünel debisi m3/s).

    sabit_guc: regülatör gücü sabit tutar, düşü azalınca debi artar (en çok %20)."""
    f = math.pi * cap**2 / 4
    b = tunel_kaybi(1.0, cap, boy, manning)  # kayıp = b Q |Q|
    guc = son * (brut - b * son * son)

    def turbin(t, z):
        if olay_s > 0 and t < olay_s:
            return bas + (son - bas) * t / olay_s
        if not sabit_guc or son <= 0:
            return son
        return min(1.2 * son, guc / max(brut + z, 0.2 * brut))

    def turev(t, z, q):
        return (q - turbin(t, z)) / kesit, G * f / boy * (-z - b * q * abs(q))

    dt = sure / adim
    z, q = -b * bas * bas, bas
    Z, Q = np.empty(adim + 1), np.empty(adim + 1)
    Z[0], Q[0] = z, q
    for i in range(adim):  # dördüncü dereceden Runge-Kutta
        t = i * dt
        a1, c1 = turev(t, z, q)
        a2, c2 = turev(t + dt / 2, z + dt / 2 * a1, q + dt / 2 * c1)
        a3, c3 = turev(t + dt / 2, z + dt / 2 * a2, q + dt / 2 * c2)
        a4, c4 = turev(t + dt, z + dt * a3, q + dt * c3)
        z += dt / 6 * (a1 + 2 * a2 + 2 * a3 + a4)
        q += dt / 6 * (c1 + 2 * c2 + 2 * c3 + c4)
        Z[i + 1], Q[i + 1] = z, q
    return np.linspace(0, sure, adim + 1), Z, Q


def denge(g: dict) -> dict:
    """Denge bacası ekranı: seçilen olay, bütün olayların uç seviyeleri ve su darbesine etkisi."""
    o, ek = _oku(g), g.get("denge") or {}
    if not o["boy"] or not o["cap"]:
        raise SenaryoHatasi("Boru çapını ve boyunu yazın")
    # Modelde tünel yazılıysa su yolu tünel ve boru, değilse yalnız borudur
    isale_cap, isale_boy = o["isale"]
    toplam_boy = o["boy"] + (isale_boy or 0)
    boy = ek.get("tunel_boyu_m") or isale_boy or 0.8 * o["boy"]
    cap = ek.get("tunel_capi_m") or isale_cap or o["cap"] * math.sqrt(o["adet"])
    n = ek.get("manning") or 0.014
    kapanma, olay = ek.get("kapanma_s") or 6.0, ek.get("olay") or "kapanma"
    for ad, x, alt, ust in (
        ("Tünel boyu", boy, 10, 1e5),
        ("Tünel çapı", cap, 0.2, 25),
        ("Pürüzlülük", n, 0.008, 0.05),
        ("Kapanma süresi", kapanma, 0.1, 600),
    ):
        _sayi(ad, x)
        if not alt <= x <= ust:
            raise SenaryoHatasi(f"{ad} {alt:g} ile {ust:g} arasında olmalı")
    if boy >= toplam_boy:
        raise SenaryoHatasi("Tünel boyu, bütün su yolunun boyundan kısa olmalı")
    if olay not in OLAYLAR:
        raise SenaryoHatasi("Bilinmeyen olay")
    debi, brut = o["debi"], o["brut"]
    kayip = tunel_kaybi(debi, cap, boy, n)
    if kayip > 0.4 * brut:
        raise SenaryoHatasi("Tüneldeki kayıp düşünün %40'ını geçiyor. Tünel çapını büyütün")
    thoma = thoma_kesiti(cap, boy, n, brut - kayip)
    onerilen = math.sqrt(4 * BACA_GUVENLIK * thoma / math.pi)
    baca = ek.get("baca_capi_m") or round(max(onerilen, cap), 1)
    _sayi("Baca çapı", baca)
    if not 0.3 <= baca <= 100:
        raise SenaryoHatasi("Baca çapı 0,3 ile 100 m arasında olmalı")
    kesit, tunel = math.pi * baca**2 / 4, math.pi * cap**2 / 4
    periyot = 2 * math.pi * math.sqrt(boy * kesit / (G * tunel))
    adim = min(40_000, max(6000, int(5 * periyot / 0.5)))
    uclar, secili = {}, None
    for ad, (a, b) in OLAYLAR.items():
        t, z, q = salinim(
            a * debi, b * debi, brut, cap, boy, n, kesit, 5 * periyot, kapanma, adim=adim
        )
        uclar[ad] = {"en_yuksek_m": float(z.max()), "en_dusuk_m": float(z.min())}
        if ad == olay:
            sec = np.linspace(0, len(t) - 1, 600).round().astype(int)
            secili = {"saat_s": t[sec], "seviye_m": z[sec], "tunel_debisi_m3s": q[sec]}
    # Su darbesi: baca serbest yüzey olduğu için dalga yalnız baca ile türbin arasında gider gelir
    a = dalga_hizi(o["cap"], et_kalinligi_m(o["cap"], brut))
    darbe = {}
    bir = debi / o["adet"]
    for ad, uzun in (("bacasiz", toplam_boy), ("bacali", toplam_boy - boy)):
        k = kayiplar(bir, o["cap"], uzun, o["puruz"], 0.0, o["sicaklik"])["surtunme_m"]
        hiz = 4 * bir / math.pi / o["cap"] ** 2
        d = darbe_ya_da_hata(
            brut_m=brut,
            debi_m3s=bir,
            cap_m=o["cap"],
            boy_m=uzun,
            kayip_m=min(k, 0.45 * brut),
            a=a,
            kapanma_s=kapanma,
        )
        darbe[ad] = {
            "yukselme_orani": d["yukselme_orani"],
            "hizlanma_s": uzun * hiz / (G * brut),
        }
    return {
        **secili,
        "olay": olay,
        "uclar": uclar,
        "periyot_s": periyot,
        "surtunmesiz_m": 4 * debi / math.pi / cap**2 * math.sqrt(boy * tunel / (G * kesit)),
        "tunel_kaybi_m": kayip,
        "tunel_boyu_m": boy,
        "tunel_capi_m": cap,
        "baca_capi_m": baca,
        "baca_kesiti_m2": kesit,
        "thoma_m2": thoma,
        "onerilen_cap_m": max(onerilen, cap),
        "ust_m": max(x["en_yuksek_m"] for x in uclar.values()) + 2,
        "alt_m": min(x["en_dusuk_m"] for x in uclar.values()) - 2,
        "darbe": darbe,
    }
