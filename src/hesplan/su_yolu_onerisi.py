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
    EN_COK_TUNEL_HIZI_M_S,
    EN_GENIS_CAP_M,
    TUNEL_EN_AZ_CAP_M,
    YolSigmaz,
    _aylik,
    _girdi,
    _guc,
    _kayip,
    _kur,
    _oku,
    _oran,
    _yil_plani,
    birim_maliyet,
    boru_agirligi_kg,
    cap_yuvarla,
    en_dar,
    maliyet,
    tunel_usd_m,
    yatirim_yillik_pay,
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


def mw_marjinal_usd(g: dict, o: dict, mw: float) -> float:
    """Santral 1 MW küçülünce azalan yatırım, ABD doları. Yazılan birim fiyatta ölçek etkisi yoktur."""

    def yatirim(x):
        b = birim_maliyet(g, o, x)
        kw = b["elektromekanik_usd_kw"] + b["santral_yapisi_usd_kw"]
        return 1000 * x * kw + b["sabit_usd"]

    return (yatirim(mw) - yatirim(0.99 * mw)) / (0.01 * mw)


def oner(g: dict) -> dict:
    """Modeldeki debi, düşü ve toplam su yolu boyu için öneri.

    "secenekler": 1-4 boru, tünelli ve tünelsiz; "secilen" bunlardan biridir. Her birinin `makine` alanı
    modele yazılacak değerleri taşır."""
    o, kur, oran = _oku(g), _kur(g), _oran(g)
    if not o["boy"]:
        raise SenaryoHatasi("Boru boyunu yazın")
    akis, can, yil_f, kaynak = _girdi(g)
    e, tam, brut = g.get("ekonomi") or {}, o["debi"], o["brut"]
    mw = 9.81e-3 * tam * brut * o["verim"]
    birim = birim_maliyet(g, o, mw)
    omur, vergi = e.get("omur_yil", 40), e.get("vergi_orani", 0.25)
    mw_usd = mw_marjinal_usd(g, o, mw)  # kaybolan her MW, daha küçük türbin ve santral demektir
    toplam = o["boy"] + (o["isale"][1] or 0)

    def tunel_kaybi(q, cap, boy):
        return boru_kaybi_m(q, cap, boy, o["isale_puruz"], 0.0, o["sicaklik"])

    def boru_kaybi(q, cap, boy):
        return boru_kaybi_m(q, cap, boy, o["puruz"], o["yerel_k"], o["sicaklik"])

    def planla(cap):
        """Bu çapla yılın en kârlı işletmesi ve kaybın hangi parayla tartılacağı. Kayıp, santralin gerçekten
        çalıştığı debilerle bulunur. Proje vergi ödemiyorsa vergi indirimi de sayılmaz."""
        x = o | {"cap": cap}
        egri = _guc(x, tam, cap, g)
        if egri is None:
            raise YolSigmaz("Boru kaybı düşüye göre çok büyük")
        plan = _yil_plani(
            tam, g["rezervuar"], akis, can, yil_f, None, _kayip(x, tam, cap), egri, g["santral"]
        )
        gelir = float(_aylik(plan, egri.uret(plan))[1].sum()) * oran
        yatirim = sum(y for _, y in maliyet(g, x, tam, cap, egri.mw)) * kur
        vergi_var = gelir - yatirim * (birim["isletme_orani"] + 1 / omur) > 0
        tl = kur * (1 + birim["diger_orani"]) * yatirim_yillik_pay(g, vergi_var)
        kati = oran * (1 - (vergi if vergi_var else 0.0))
        return {"sureler": calisma(plan, tam), "tl": tl, "kati": kati, "mw_tl": mw_usd * tl}

    def secenek(adet, tunel_boy, t):
        """Sınırlara uyan seçenek; hiçbir çap uymuyorsa None."""
        boy, bir, sinir_m = toplam - tunel_boy, tam / adet, EN_COK_KAYIP * brut

        def ekonomik(yatirim_usd, kayip, alt, kat=(1.0, 1.0)):
            maliyet_kati, deger = kat
            return ekonomik_cap(
                lambda d: maliyet_kati * yatirim_usd(d) * t["tl"],
                kayip,
                *(t["sureler"], deger * t["kati"], tam, t["mw_tl"], o["verim"], alt),
            )

        def boru_usd(d):
            return adet * boru_agirligi_kg(d, boy, brut) * birim["celik_usd_kg"]

        def bul(kat=(1.0, 1.0)):
            return ekonomik(boru_usd, lambda q, d: boru_kaybi(q / adet, d, boy), 0.1, kat)

        en_ucuz = bul()
        tunel_cap, tunel_tam = None, 0.0
        if tunel_boy:
            tunel_cap = ekonomik(
                lambda d: tunel_usd_m(d, birim) * tunel_boy,
                lambda q, d: tunel_kaybi(q, d, tunel_boy),
                TUNEL_EN_AZ_CAP_M,
            )
            # Toplam kayıp sınırı aşıyorsa sınır, tünel ve boruya ekonomik çaplardaki kayıpları oranında bölünür
            tunel_tam = tunel_kaybi(tam, tunel_cap, tunel_boy)
            pay = sinir_m * tunel_tam / max(sinir_m, tunel_tam + boru_kaybi(bir, en_ucuz, boy))
            dar = en_dar(
                lambda d: tunel_kaybi(tam, d, tunel_boy) <= pay * (1 + 1e-9),
                *(TUNEL_EN_AZ_CAP_M, EN_GENIS_CAP_M),
            )
            if dar is None:
                return None
            hiz_capi = math.sqrt(4 * tam / math.pi / EN_COK_TUNEL_HIZI_M_S)
            tunel_cap = cap_yuvarla(max(tunel_cap, dar, hiz_capi))
            tunel_tam = tunel_kaybi(tam, tunel_cap, tunel_boy)
        hiz_capi = math.sqrt(4 * bir / math.pi / EN_COK_HIZ_M_S)
        kayip_capi = en_dar(
            lambda d: boru_kaybi(bir, d, boy) <= sinir_m - tunel_tam, 0.1, EN_GENIS_CAP_M
        )
        if kayip_capi is None or max(hiz_capi, en_ucuz, tunel_cap or 0) > EN_GENIS_CAP_M:
            return None
        cap = max(en_ucuz, hiz_capi, kayip_capi)
        sinir = "ekonomik" if cap == en_ucuz else "hiz" if cap == hiz_capi else "kayip"
        cap = cap_yuvarla(cap)
        kayip = boru_kaybi(bir, cap, boy)

        def yol_kaybi(q):
            tunel = tunel_kaybi(q, tunel_cap, tunel_boy) if tunel_boy else 0.0
            return boru_kaybi(q / adet, cap, boy) + tunel

        kayip_mwh = sum(
            9.81e-3 * o["verim"] * q * yol_kaybi(q) * saat for q, saat, _ in t["sureler"]
        )
        bedel = kayip_tl(yol_kaybi, t["sureler"], t["kati"], tam, t["mw_tl"], o["verim"])
        yatirim = boru_usd(cap)
        yatirim += tunel_usd_m(tunel_cap, birim) * tunel_boy if tunel_boy else 0.0
        en_az = max(hiz_capi, kayip_capi)
        return {
            "boru_adedi": adet,
            "cap_m": cap,
            "aralik_m": [cap_yuvarla(max(bul(k), en_az)) for k in (DAR, GENIS)],
            "sinir": sinir,
            "hiz_m_s": 4 * bir / math.pi / cap**2,
            "kayip_m": kayip + tunel_tam,
            "kayip_orani": (kayip + tunel_tam) / brut,
            "kayip_mwh_yil": kayip_mwh,
            "yatirim_tl": yatirim * (1 + birim["diger_orani"]) * kur,
            "yillik_tl": yatirim * t["tl"] + bedel,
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
    o["boy"], o["isale"] = toplam, (None, None)

    def esha_capi(q):
        return en_dar(lambda d: boru_kaybi(q, d, toplam) <= ESHA_KAYIP * brut, 0.1, EN_GENIS_CAP_M)

    # Şimdiki boru sayısı bu yola yetmiyorsa ilk plan, yeten en az boruyla yapılır; öbür seçenekler yine denenir
    ilkler = (n for n in (o["adet"], *adetler) if esha_capi(tam / n))
    o["adet"] = next(ilkler, max(o["adet"], *adetler))
    ilk = esha_capi(tam / o["adet"]) or EN_GENIS_CAP_M
    t = planla(ilk)
    s = secenek(o["adet"], 0.0, t)
    if s and abs(s["cap_m"] / ilk - 1) > 0.1:
        t = planla(s["cap_m"])
    yollar = [0.0]
    tunel = float(round(toplam - DIK_BORU_KATI * brut))
    if tunel >= TUNEL_EN_AZ_BOY_M:
        yollar.append(tunel)
    secenekler = [x for y in yollar for n in adetler if (x := secenek(n, y, t))]
    if not secenekler:
        raise YolSigmaz(
            f"Bu yolda {EN_GENIS_CAP_M:g} m çap bile kaybı düşünün %{100 * EN_COK_KAYIP:g} altına indirmiyor. "
            "Boru boyunu, debiyi veya düşüyü denetleyin"
        )
    # Aynı yolda tek boru hep biraz ucuzdur; geniş borunun imalat güçlüğü maliyette olmadığı için
    # çapı sınırı geçmeyen seçenekler öne alınır.
    dar = [s for s in secenekler if s["cap_m"] <= TEK_BORU_EN_COK_M]
    secilen = min(dar or secenekler, key=lambda s: s["yillik_tl"])
    sureler = t["sureler"]
    return {
        "secilen": secilen,
        "secenekler": secenekler,
        "esha_cap_m": esha_capi(tam),
        "debi_m3s": tam,
        "calisma_saati": sum(x[1] for x in sureler),
        "ortalama_debi_m3s": sum(q * s for q, s, _ in sureler) / sum(x[1] for x in sureler),
        "enerji_tl_mwh": float(yil_f.mean()) * t["kati"],
        "ortalama_fiyat_tl_mwh": float(yil_f.mean()),
        "fiyat_kaynagi": kaynak,
        "celik_usd_kg": birim["celik_usd_kg"],
        "tunel_usd_m3": birim["tunel_usd_m3"],
    }
