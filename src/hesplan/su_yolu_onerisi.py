"""Ekonomik boru çapı, boru sayısı ve su tüneli önerisi.

Büyük çap az enerji kaybettirir ama ağırdır. Ekonomik çap, borunun yıllık gideri ile yıllık kayıp enerjinin
değerinin toplamını en aza indirir. Kurallar ve sınırlar: docs/kararlar/0061-proje-kurma-ve-boru.md
"""

import math

import numpy as np

from hesplan.denetim import SenaryoHatasi
from hesplan.fizibilite import (
    TUNEL_EN_AZ_CAP_M,
    _girdi,
    _kur,
    _oku,
    _oran,
    birim_maliyet,
    boru_agirligi_kg,
    tunel_usd_m,
)
from hesplan.makine import boru_kaybi_m

EN_COK_KAYIP = 0.10  # tam debide su yolu kaybı / düşü
EN_COK_HIZ_M_S = 7.0
TEK_BORU_EN_COK_M = 5.0  # bundan geniş boru sahada kaynak ve ağır taşıma ister
DIK_BORU_KATI = 2.5  # tünelli yolda çelik boru boyu / düşü
TUNEL_EN_AZ_BOY_M = 300.0  # daha kısa tünelin ağız ve şantiye işi kendini ödemez
GOL_GUN_PAYI = (
    0.5  # göl, günlük suyun bu payını tutabiliyorsa santral hep tam yükte çalışır sayılır
)
# Aralığın uçları: (boru maliyeti katı, enerji değeri katı)
DAR, GENIS = (1.4, 0.7), (0.7, 1.4)
ESHA_KAYIP = 0.04


def _en_kucuk(f, alt: float, ust: float) -> float:
    """Tek dipli f'nin en küçük olduğu çap. Önce kaba tarama, sonra altın oran."""
    x = np.geomspace(alt, ust, 40)
    i = int(np.argmin([f(float(d)) for d in x]))
    a, b = float(x[max(0, i - 1)]), float(x[min(len(x) - 1, i + 1)])
    r = (math.sqrt(5) - 1) / 2
    for _ in range(30):
        c, d = b - r * (b - a), a + r * (b - a)
        a, b = (a, d) if f(c) < f(d) else (c, b)
    return (a + b) / 2


def _en_dar(sart, alt: float, ust: float) -> float:
    """`sart`ı sağlayan en küçük çap; şart çap büyüdükçe kolaylaşır."""
    if sart(alt):
        return alt
    if not sart(ust):
        return ust
    for _ in range(50):
        orta = (alt + ust) / 2
        alt, ust = (alt, orta) if sart(orta) else (orta, ust)
    return ust


def calisma(akis: np.ndarray, can: np.ndarray, debi: float, aktif_hm3: float) -> list[tuple]:
    """Yılın türbin debileri ve süreleri: [(m3/s, saat)]. Gölü olan santral aynı suyu tam yükte,
    gölsüz santral geldiği gibi geçirir."""
    q = np.clip(akis - can, 0, debi)
    if q.sum() <= 0:
        raise SenaryoHatasi("Türbine su kalmıyor. Aylık akışı denetleyin")
    if aktif_hm3 >= GOL_GUN_PAYI * min(debi, float(q.mean())) * 0.0864:
        return [(debi, float(q.sum()) * 24 / debi)]
    sinif = np.linspace(0, debi, 21)
    adet, _ = np.histogram(q, sinif)
    toplam, _ = np.histogram(q, sinif, weights=q)
    return [(float(t / n), float(n) * 24) for n, t in zip(adet, toplam, strict=True) if n and t]


def ekonomik_cap(
    sureler: list[tuple],
    adet: int,
    kayip,
    yillik_boru_tl,
    enerji_tl_mwh: float,
    verim: float,
    alt: float,
    kat: tuple[float, float] = (1.0, 1.0),
    ust: float = 20.0,
) -> float:
    """kayip(bir borunun debisi, çap): m. yillik_boru_tl(çap): bir borunun yıllık gideri."""

    def gider(cap):
        mwh = sum(9.81e-3 * q * verim * kayip(q / adet, cap) * saat for q, saat in sureler)
        return kat[0] * adet * yillik_boru_tl(cap) + kat[1] * mwh * enerji_tl_mwh

    return _en_kucuk(gider, alt, ust)


def _yuvarla(cap: float) -> float:
    adim = 0.05 if cap < 1 else 0.1
    return round(max(0.2, math.ceil(cap / adim - 1e-6) * adim), 2)


def oner(g: dict) -> dict:
    """Modeldeki debi, düşü ve toplam su yolu boyu için öneri.

    "secenekler": 1-4 boru, tünelli ve tünelsiz; "secilen" bunlardan biridir. Her birinin `makine` alanı
    modele yazılacak değerleri taşır."""
    o, kur, oran = _oku(g), _kur(g), _oran(g)
    if not o["boy"]:
        raise SenaryoHatasi("Boru boyunu yazın")
    akis, can, yil_f, kaynak = _girdi(g)
    e, tam, brut = g.get("ekonomi") or {}, o["debi"], o["brut"]
    birim = birim_maliyet(g, o, 9.81e-3 * tam * brut * o["verim"])
    omur, r = e.get("omur_yil", 40), e.get("iskonto_orani", 0.08)
    yillik = (r / (1 - (1 + r) ** -omur) if r > 0 else 1 / omur) + birim["isletme_orani"]
    tl = kur * (1 + birim["diger_orani"]) * yillik
    rez = g["rezervuar"]
    sureler = calisma(akis, can, tam, rez["maks_hm3"] - rez["min_hm3"])
    enerji_tl = float(yil_f.mean()) * oran
    toplam = o["boy"] + (o["isale"][1] or 0)

    def tunel_kaybi(q, cap, boy):
        return boru_kaybi_m(q, cap, boy, o["isale_puruz"], 0.0, o["sicaklik"])

    def boru_kaybi(q, cap, boy):
        return boru_kaybi_m(q, cap, boy, o["puruz"], o["yerel_k"], o["sicaklik"])

    def enerji(f):
        return sum(9.81e-3 * q * o["verim"] * f(q) * saat for q, saat in sureler)

    def secenek(adet, tunel_boy):
        boy, bir = toplam - tunel_boy, tam / adet
        tunel_cap, tunel_tam = None, 0.0
        if tunel_boy:
            tunel_cap = _yuvarla(
                ekonomik_cap(
                    sureler,
                    1,
                    lambda q, d: tunel_kaybi(q, d, tunel_boy),
                    lambda d: tunel_usd_m(d, birim) * tunel_boy * tl,
                    enerji_tl,
                    o["verim"],
                    TUNEL_EN_AZ_CAP_M,
                )
            )
            tunel_tam = tunel_kaybi(tam, tunel_cap, tunel_boy)

        def gider(d):
            return boru_agirligi_kg(d, boy, brut) * birim["celik_usd_kg"] * tl

        def bul(kat=(1.0, 1.0)):
            return ekonomik_cap(
                sureler,
                adet,
                lambda q, d: boru_kaybi(q, d, boy),
                gider,
                enerji_tl,
                o["verim"],
                0.1,
                kat,
            )

        izin = EN_COK_KAYIP * brut - tunel_tam
        hiz_capi = math.sqrt(4 * bir / math.pi / EN_COK_HIZ_M_S)
        kayip_capi = _en_dar(lambda d: boru_kaybi(bir, d, boy) <= izin, 0.1, 20.0)
        ekonomik = bul()
        cap = max(ekonomik, hiz_capi, kayip_capi)
        sinir = "ekonomik" if cap == ekonomik else "hiz" if cap == hiz_capi else "kayip"
        cap = _yuvarla(cap)
        kayip = boru_kaybi(bir, cap, boy)
        kayip_mwh = enerji(
            lambda q: (
                boru_kaybi(q / adet, cap, boy)
                + (tunel_kaybi(q, tunel_cap, tunel_boy) if tunel_boy else 0.0)
            )
        )
        yatirim = adet * boru_agirligi_kg(cap, boy, brut) * birim["celik_usd_kg"]
        yatirim += tunel_usd_m(tunel_cap, birim) * tunel_boy if tunel_boy else 0.0
        en_az = max(hiz_capi, kayip_capi)
        return {
            "boru_adedi": adet,
            "cap_m": cap,
            "aralik_m": [_yuvarla(max(bul(k), en_az)) for k in (DAR, GENIS)],
            "sinir": sinir,
            "hiz_m_s": 4 * bir / math.pi / cap**2,
            "kayip_m": kayip + tunel_tam,
            "kayip_orani": (kayip + tunel_tam) / brut,
            "kayip_mwh_yil": kayip_mwh,
            "yatirim_tl": yatirim * (1 + birim["diger_orani"]) * kur,
            "yillik_tl": yatirim * tl + kayip_mwh * enerji_tl,
            "tunel_capi_m": tunel_cap,
            "tunel_boyu_m": tunel_boy or None,
            "boru_boyu_m": boy,
            "makine": {
                "boru_adedi": adet,
                "boru_capi_m": cap,
                "boru_boyu_m": boy,
                "boru_kaybi_m": 0.0,
                "isale_capi_m": tunel_cap,
                "isale_boyu_m": tunel_boy or None,
            },
        }

    unite = (g["santral"].get("makine") or {}).get("unite_sayisi") or 2
    adetler = range(1, max(2, min(4, unite)) + 1)
    secenekler = [secenek(n, 0.0) for n in adetler]
    tunel = float(round(toplam - DIK_BORU_KATI * brut))
    if tunel >= TUNEL_EN_AZ_BOY_M:
        secenekler += [secenek(n, tunel) for n in adetler]
    # Aynı yolda tek boru hep biraz ucuzdur; geniş borunun imalat güçlüğü maliyette olmadığı için
    # çapı sınırı geçmeyen seçenekler öne alınır.
    dar = [s for s in secenekler if s["cap_m"] <= TEK_BORU_EN_COK_M]
    secilen = min(dar or secenekler, key=lambda s: s["yillik_tl"])
    esha = _en_dar(lambda d: boru_kaybi(tam, d, toplam) <= ESHA_KAYIP * brut, 0.1, 20.0)
    return {
        "secilen": secilen,
        "secenekler": secenekler,
        "esha_cap_m": esha,
        "debi_m3s": tam,
        "tam_yuk_saati": sum(q * s for q, s in sureler) / tam,
        "enerji_tl_mwh": enerji_tl,
        "ortalama_fiyat_tl_mwh": float(yil_f.mean()),
        "fiyat_kaynagi": kaynak,
        "celik_usd_kg": birim["celik_usd_kg"],
        "tunel_usd_m3": birim["tunel_usd_m3"],
    }
