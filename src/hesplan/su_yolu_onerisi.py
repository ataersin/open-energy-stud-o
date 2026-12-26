"""Ekonomik boru çapı, boru sayısı ve su tüneli önerisi.

Büyük çap az enerji kaybettirir ama ağırdır. Ekonomik çap, borunun yıllık gideri ile yıllık kayıp enerjinin
değerinin toplamını en aza indirir. Kurallar ve sınırlar: docs/kararlar/0061-proje-kurma-ve-boru.md
"""

import math

import numpy as np

from hesplan.denetim import SenaryoHatasi
from hesplan.fizibilite import (
    ADIM_SAAT,
    EN_COK_HIZ_M_S,
    EN_COK_KAYIP,
    GUC_USSU,
    TUNEL_EN_AZ_CAP_M,
    _girdi,
    _guc,
    _kayip,
    _kur,
    _oku,
    _oran,
    _yil_plani,
    birim_maliyet,
    boru_agirligi_kg,
    tunel_usd_m,
)
from hesplan.makine import boru_kaybi_m

TEK_BORU_EN_COK_M = 5.0  # bundan geniş boru sahada kaynak ve ağır taşıma ister
DIK_BORU_KATI = 2.5  # tünelli yolda çelik boru boyu / düşü
SINIF = 40  # yıllık plandaki debiler bu kadar sınıfa toplanır
TUNEL_EN_AZ_BOY_M = 300.0  # daha kısa tünelin ağız ve şantiye işi kendini ödemez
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


def calisma(plan: dict, tam: float) -> list[tuple]:
    """Yıllık planın türbin debileri: [(m3/s, saat, o saatlerin ortalama fiyatı)]."""
    q, f = plan["debi"], plan["fiyat"]
    sinif = np.minimum((q / tam * SINIF).astype(int), SINIF - 1)
    sonuc = []
    for k in np.unique(sinif[q > 1e-6 * tam]):
        x = (sinif == k) & (q > 1e-6 * tam)
        sonuc.append((float(q[x].mean()), float(x.sum() * ADIM_SAAT), float(f[x].mean())))
    if not sonuc:
        raise SenaryoHatasi("Türbine su kalmıyor. Aylık akışı denetleyin")
    return sonuc


def ekonomik_cap(yillik_boru_tl, kayip, sureler, mwh_kati, tam, mw_tl, verim, alt) -> float:
    """Yıllık gideri en küçük yapan çap. yillik_boru_tl(çap): TL/yıl; kayip(santral debisi, çap): m;
    sureler: `calisma`nın çıktısı; mwh_kati: fiyatın ele geçen payı; mw_tl: 1 MW türbinin yıllık bedeli."""

    def gider(cap):
        return yillik_boru_tl(cap) + kayip_tl(
            lambda q: kayip(q, cap), sureler, mwh_kati, tam, mw_tl, verim
        )

    return _en_kucuk(gider, alt, 20.0)


def kayip_tl(kayip, sureler, mwh_kati, tam, mw_tl, verim) -> float:
    """Kaybın yıllık bedeli: satılamayan enerji eksi küçülen türbinin gideri. Türbin gideri kaybı tek
    başına kârlı yapamaz: en çok enerjinin %80'ini karşılar."""
    k = 9.81e-3 * verim
    enerji = mwh_kati * sum(k * q * kayip(q) * saat * f for q, saat, f in sureler)
    return enerji - min(0.8 * max(enerji, 0.0), mw_tl * k * tam * kayip(tam))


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
    vergi = e.get("vergi_orani", 0.25)
    # Kârlılık hesabıyla aynı terazi: vergi geliri azaltır, amortisman ve işletme gideri vergiyi azaltır
    anuite = r / (1 - (1 + r) ** -omur) if r > 0 else 1 / omur
    anuite *= (1 + r) ** (e.get("insaat_yil", 3) / 2)  # para inşaatta harcanır, gelir sonra başlar
    yillik = anuite - vergi / omur + birim["isletme_orani"] * (1 - vergi)
    tl = kur * (1 + birim["diger_orani"]) * yillik
    # Kaybolan her MW, daha küçük türbin ve santral demektir; kaybın bedelinden bu düşülür
    mw_tl = 1000 * (birim["elektromekanik_usd_kw"] + birim["santral_yapisi_usd_kw"]) * tl
    mw_tl *= 1 + GUC_USSU
    kati = oran * (1 - vergi)
    tl_mwh = float(yil_f.mean()) * kati
    toplam = o["boy"] + (o["isale"][1] or 0)

    def tunel_kaybi(q, cap, boy):
        return boru_kaybi_m(q, cap, boy, o["isale_puruz"], 0.0, o["sicaklik"])

    def boru_kaybi(q, cap, boy):
        return boru_kaybi_m(q, cap, boy, o["puruz"], o["yerel_k"], o["sicaklik"])

    def planla(cap):
        """Bu çapla yılın en kârlı işletmesi; kayıp, santralin gerçekten çalıştığı debilerle bulunur."""
        x = o | {"cap": cap}
        egri = _guc(x, tam, cap, g)
        if egri is None:
            raise SenaryoHatasi("Boru kaybı düşüye göre çok büyük")
        plan = _yil_plani(
            tam, g["rezervuar"], akis, can, yil_f, None, _kayip(x, tam, cap), egri, g["santral"]
        )
        return calisma(plan, tam)

    def secenek(adet, tunel_boy, sureler):
        boy, bir = toplam - tunel_boy, tam / adet
        tunel_cap, tunel_tam = None, 0.0
        if tunel_boy:
            tunel_cap = _yuvarla(
                ekonomik_cap(
                    lambda d: tunel_usd_m(d, birim) * tunel_boy * tl,
                    lambda q, d: tunel_kaybi(q, d, tunel_boy),
                    *(sureler, kati, tam, mw_tl, o["verim"], TUNEL_EN_AZ_CAP_M),
                )
            )
            tunel_tam = tunel_kaybi(tam, tunel_cap, tunel_boy)

        def bul(kat=(1.0, 1.0)):
            boru, deger = kat
            return ekonomik_cap(
                lambda d: boru * adet * boru_agirligi_kg(d, boy, brut) * birim["celik_usd_kg"] * tl,
                lambda q, d: boru_kaybi(q / adet, d, boy),
                *(sureler, deger * kati, tam, mw_tl, o["verim"], 0.1),
            )

        izin = EN_COK_KAYIP * brut - tunel_tam
        hiz_capi = math.sqrt(4 * bir / math.pi / EN_COK_HIZ_M_S)
        kayip_capi = _en_dar(lambda d: boru_kaybi(bir, d, boy) <= izin, 0.1, 20.0)
        ekonomik = bul()
        cap = max(ekonomik, hiz_capi, kayip_capi)
        sinir = "ekonomik" if cap == ekonomik else "hiz" if cap == hiz_capi else "kayip"
        cap = _yuvarla(cap)
        kayip = boru_kaybi(bir, cap, boy)

        def yol_kaybi(q):
            tunel = tunel_kaybi(q, tunel_cap, tunel_boy) if tunel_boy else 0.0
            return boru_kaybi(q / adet, cap, boy) + tunel

        kayip_mwh = sum(9.81e-3 * o["verim"] * q * yol_kaybi(q) * saat for q, saat, _ in sureler)
        bedel = kayip_tl(yol_kaybi, sureler, kati, tam, mw_tl, o["verim"])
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
            "yillik_tl": yatirim * tl + bedel,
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
    # Çalışma çapa, çap çalışmaya bağlıdır: önce %4 kayıplı boruyla, sonra bulunan çapla planlanır
    esha = _en_dar(lambda d: boru_kaybi(tam / o["adet"], d, toplam) <= ESHA_KAYIP * brut, 0.1, 20)
    o["boy"], o["isale"] = toplam, (None, None)
    sureler = planla(esha)
    ilk = secenek(o["adet"], 0.0, sureler)["cap_m"]
    if abs(ilk / esha - 1) > 0.1:
        sureler = planla(ilk)
    secenekler = [secenek(n, 0.0, sureler) for n in adetler]
    tunel = float(round(toplam - DIK_BORU_KATI * brut))
    if tunel >= TUNEL_EN_AZ_BOY_M:
        secenekler += [secenek(n, tunel, sureler) for n in adetler]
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
        "calisma_saati": sum(x[1] for x in sureler),
        "ortalama_debi_m3s": sum(q * s for q, s, _ in sureler) / sum(x[1] for x in sureler),
        "enerji_tl_mwh": tl_mwh,
        "ortalama_fiyat_tl_mwh": float(yil_f.mean()),
        "fiyat_kaynagi": kaynak,
        "celik_usd_kg": birim["celik_usd_kg"],
        "tunel_usd_m3": birim["tunel_usd_m3"],
    }
