"""Cebri boruda akış: türbülanslı sürtünme, yerel kayıplar ve su darbesi.

Kurallar ve kaynaklar: docs/kararlar/0012-su-yolu.md
"""

import math

import numpy as np

from hesplan.denetim import SenaryoHatasi, _sayi

G = 9.81
SU_KG_M3 = 1000.0
SU_ESNEKLIK_PA = 2.07e9
CELIK_ESNEKLIK_PA = 2.06e11
LAMINER, TURBULANSLI = 2300.0, 4000.0
# Yerel kayıp katsayıları K: kayıp = K V^2 / 2g
YEREL = {
    "giris": ("Boru ağzı", {"keskin": 0.5, "yuvarlak": 0.1}),
    "dirsek": ("Dirsek (tanesi)", 0.2),
    "vana": ("Kelebek vana, açık", 0.3),
}
# Malzeme: (ad, pürüzlülük mm)
MALZEMELER = {
    "celik": ("Yeni kaynaklı çelik", 0.05),
    "celik_eski": ("Boyalı veya birkaç yıllık çelik", 0.1),
    "celik_pasli": ("Paslı çelik", 0.5),
    "ctp": ("Cam elyaf takviyeli (CTP)", 0.03),
    "beton": ("Düzgün beton", 0.6),
}
DARBE_PARCA = 40
DARBE_ADIM = 40_000  # kapanma çok yavaşsa parça sayısı, adım sayısı bunu aşmasın diye azaltılır
DARBE_EN_AZ_PARCA = 8
DARBE_ADIM_SINIRI = 200_000
VAKUM_M = -7.0  # bunun altında su buharlaşıp kolon kopabilir


def viskozite(sicaklik_c: float) -> float:
    """Suyun kinematik viskozitesi, m2/s (0-40 derece)."""
    return 2.414e-5 * 10 ** (247.8 / (sicaklik_c + 133.15)) / SU_KG_M3


def surtunme_katsayisi(reynolds: float, goreli_puruz: float) -> float:
    """Darcy f. Laminer 64/Re, türbülanslı Colebrook-White, arada doğrusal geçiş."""
    if reynolds <= LAMINER:
        return 64 / reynolds
    if reynolds < TURBULANSLI:
        a, b = 64 / LAMINER, surtunme_katsayisi(TURBULANSLI, goreli_puruz)
        return a + (b - a) * (reynolds - LAMINER) / (TURBULANSLI - LAMINER)
    r = goreli_puruz / 3.7
    x = -2 * math.log10(r + 5.74 / reynolds**0.9)  # Swamee-Jain ile başlar; x = 1 / kök f
    for _ in range(20):
        yeni = -2 * math.log10(r + 2.51 * x / reynolds)
        if abs(yeni - x) < 1e-12:
            break
        x = yeni
    return 1 / x**2


def kayiplar(
    debi_m3s: float,
    cap_m: float,
    boy_m: float,
    puruzluluk_mm: float,
    yerel_k: float = 0.0,
    sicaklik_c: float = 15.0,
) -> dict:
    """Hız, Reynolds, f ve kayıplar (m)."""
    if debi_m3s <= 0:
        return {"hiz_m_s": 0.0, "reynolds": 0.0, "f": None, "surtunme_m": 0.0, "yerel_m": 0.0}
    hiz = debi_m3s / (math.pi * cap_m**2 / 4)
    re = hiz * cap_m / viskozite(sicaklik_c)
    f = surtunme_katsayisi(re, puruzluluk_mm / 1000 / cap_m)
    hiz_yuku = hiz**2 / (2 * G)
    return {
        "hiz_m_s": hiz,
        "reynolds": re,
        "f": f,
        "surtunme_m": f * boy_m / cap_m * hiz_yuku,
        "yerel_m": yerel_k * hiz_yuku,
    }


def dalga_hizi(cap_m: float, kalinlik_m: float) -> float:
    """Basınç dalgasının çelik borudaki hızı, m/s."""
    esneme = SU_ESNEKLIK_PA * cap_m / (CELIK_ESNEKLIK_PA * kalinlik_m)
    return math.sqrt(SU_ESNEKLIK_PA / SU_KG_M3 / (1 + esneme))


def su_darbesi(
    brut_m: float,
    debi_m3s: float,
    cap_m: float,
    boy_m: float,
    kayip_m: float,
    a: float,
    kapanma_s: float,
    agiz_derinligi_m: float = 5.0,
    parca: int = DARBE_PARCA,
    kare: int = 0,
) -> dict:
    """Türbin vanası düzgün kapanırken borudaki basınç: karakteristikler yöntemi.

    Üst uç sabit seviyeli göl, alt uç açıklığı doğrusal azalan vana. Kot, borunun ağzından santrale
    doğrusal iner. Basınç yükü ve seviye metre sudur.

    Yavaş kapanan kısa boruda parça sayısı azaltılır ki istenen sürenin tamamı hesaplansın. Yine de
    bitmiyorsa `tamam` False olur, basınç artışı ve en düşük basınç None döner."""
    alan = math.pi * cap_m**2 / 4
    v0, net = debi_m3s / alan, brut_m - kayip_m
    sure = max(kapanma_s, 2 * boy_m / a) + 8 * boy_m / a
    parca = max(min(parca, DARBE_EN_AZ_PARCA), min(parca, int(DARBE_ADIM * boy_m / a / sure)))
    dt = boy_m / parca / a
    adim = min(DARBE_ADIM_SINIRI, math.ceil(sure / dt))
    tamam = adim * dt >= sure - 1e-9 * sure
    b, r = a / G, kayip_m / v0**2 / parca if v0 else 0.0  # r: parça başına kayıp / V|V|
    x = np.linspace(0, 1, parca + 1)
    kot = (brut_m - agiz_derinligi_m) * (1 - x)
    h, v = brut_m - kayip_m * x, np.full(parca + 1, v0)
    en_cok, en_az = h.copy(), h.copy()
    izle = np.empty(adim + 1)
    izle[0] = h[-1]
    # Ekrandaki hareketli çizim için boru boyunca basınç: ilk kareler dalgayı ayrıntılı gösterir
    kareler = set(np.linspace(0, adim, kare).round().astype(int).tolist()) if kare else set()
    dalga = [[0.0, h[:: max(1, parca // 40)].tolist()]] if kare else []
    for i in range(1, adim + 1):
        arti = h[:-1] + b * v[:-1] - r * v[:-1] * np.abs(v[:-1])  # C+: soldan gelen
        eksi = h[1:] - b * v[1:] + r * v[1:] * np.abs(v[1:])  # C-: sağdan gelen
        yh, yv = np.empty_like(h), np.empty_like(v)
        yh[1:-1] = (arti[:-1] + eksi[1:]) / 2
        yv[1:-1] = (arti[:-1] - eksi[1:]) / (2 * b)
        yh[0] = brut_m
        yv[0] = (brut_m - eksi[0]) / b
        aciklik = max(0.0, 1 - i * dt / kapanma_s) if kapanma_s > 0 else 0.0
        # Vana: V = aciklik v0 kök(H / net) ve H = arti - b V
        c = (aciklik * v0) ** 2 / net
        yv[-1] = (-b * c + math.sqrt((b * c) ** 2 + 4 * c * max(arti[-1], 0.0))) / 2
        yh[-1] = arti[-1] - b * yv[-1]
        h, v = yh, yv
        en_cok, en_az = np.maximum(en_cok, h), np.minimum(en_az, h)
        izle[i] = h[-1]
        if i in kareler:
            dalga.append([i * dt, h[:: max(1, parca // 40)].tolist()])
    sec = np.unique(np.linspace(0, adim, min(adim + 1, 300)).round().astype(int))
    return {
        "saat_s": (sec * dt).tolist(),
        "vana_m": izle[sec].tolist(),
        "konum_m": (x * boy_m).tolist(),
        "boru_kotu_m": kot.tolist(),
        "en_cok_m": en_cok.tolist(),
        "en_az_m": en_az.tolist(),
        "dalga": dalga,
        "tamam": tamam,
        "yukselme_orani": float(en_cok[-1] / brut_m - 1) if tamam else None,
        "en_dusuk_basinc_m": float((en_az - kot).min()) if tamam else None,
    }


def darbe_ya_da_hata(**g) -> dict:
    """`su_darbesi`, ama istenen süre bitmediyse yarım sonuç yerine hata verir."""
    d = su_darbesi(**g)
    if not d["tamam"]:
        raise SenaryoHatasi(
            f"{g['boy_m']:g} m boruda {g['kapanma_s']:g} saniyelik kapanma hesaplanamıyor, "
            "basınç sonucu yok. Kapanma süresini kısaltın"
        )
    return d


def en_az_kapanma(izin: float, **boru) -> float | None:
    """Basınç artışını brüt düşünün izin katında tutan en kısa kapanma süresi, s."""

    def oran(t):
        return darbe_ya_da_hata(kapanma_s=t, **boru)["yukselme_orani"]

    alt, ust = 0.0, 4.0
    if oran(alt) <= izin:
        return 0.0
    while oran(ust) > izin:
        alt, ust = ust, ust * 2
        if ust > 300:
            return None
    while ust - alt > 0.05 * max(1.0, ust / 10):
        orta = (alt + ust) / 2
        alt, ust = (orta, ust) if oran(orta) > izin else (alt, orta)
    return ust


def incele(g: dict) -> dict:
    """Su yolu ekranının bütün sonuçları."""
    debi, brut, cap, boy = g["debi_m3s"], g["brut_m"], g["cap_m"], g["boy_m"]
    puruz, k, sicak = g["puruzluluk_mm"], g.get("yerel_k", 0.0), g.get("sicaklik_c", 15.0)
    kapanma, izin = g.get("kapanma_s", 6.0), g.get("izin_orani", 0.3)
    for ad, x, alt, ust in (
        ("Debi", debi, 1e-4, 1e4),
        ("Düşü", brut, 0.5, 3000),
        ("Boru çapı", cap, 0.05, 20),
        ("Boru boyu", boy, 1, 1e5),
        ("Pürüzlülük", puruz, 1e-4, 50),
        ("Yerel kayıp katsayısı", k, 0, 100),
        ("Su sıcaklığı", sicak, 0, 40),
        ("Kapanma süresi", kapanma, 0, 600),
        ("İzin verilen basınç artışı", izin, 0.05, 2),
        ("Et kalınlığı", g["kalinlik_mm"], 1, 500),
    ):
        _sayi(ad, x)
        if not alt <= x <= ust:
            raise SenaryoHatasi(f"{ad} {alt:g} ile {ust:g} arasında olmalı")
    tam = kayiplar(debi, cap, boy, puruz, k, sicak)
    kayip = tam["surtunme_m"] + tam["yerel_m"]
    if kayip >= brut / 2:
        raise SenaryoHatasi("Boru kaybı düşünün yarısını geçiyor. Boru çapını büyütün")
    a = dalga_hizi(cap, g["kalinlik_mm"] / 1000)
    boru = {"brut_m": brut, "debi_m3s": debi, "cap_m": cap, "boy_m": boy, "kayip_m": kayip, "a": a}
    boru["agiz_derinligi_m"] = min(g.get("agiz_derinligi_m", 5.0), brut)
    darbe = darbe_ya_da_hata(kapanma_s=kapanma, kare=360, **boru)
    oranlar = np.linspace(0, 1.2, 25)
    egri = [kayiplar(debi * o, cap, boy, puruz, k, sicak) for o in oranlar]
    re = np.logspace(math.log10(600), 8.5, 60)
    hiz = tam["hiz_m_s"]
    return {
        **tam,
        "kayip_m": kayip,
        "rejim": "laminer"
        if tam["reynolds"] <= LAMINER
        else "geçiş"
        if tam["reynolds"] < TURBULANSLI
        else "türbülanslı",
        "kayip_egrisi": [
            [debi * o, e["surtunme_m"], e["yerel_m"]] for o, e in zip(oranlar, egri, strict=True)
        ],
        "moody": [
            [r, surtunme_katsayisi(r, puruz / 1000 / cap), surtunme_katsayisi(r, 0.0)] for r in re
        ],
        "dalga_hizi_m_s": a,
        "gidis_donus_s": 2 * boy / a,
        "joukowsky_m": a * hiz / G,
        "darbe": darbe,
        "en_az_kapanma_s": en_az_kapanma(izin, **boru),
        "hizlanma_s": boy * hiz / (G * (brut - kayip)),
    }
