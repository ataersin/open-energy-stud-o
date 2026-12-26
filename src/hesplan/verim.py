"""Türbin tipleri ve göreli verim eğrileri. Kaynaklar: docs/kararlar/0005-makine.md"""

import math
from itertools import pairwise

from hesplan.denetim import SenaryoHatasi, _sayi

# tip: (ekrandaki ad, en az debi oranı, önerilen düşü aralığı m)
TIPLER = {
    "francis": ("Francis", 0.40, (25, 350)),
    "kaplan": ("Kaplan", 0.15, (2, 40)),
    "uskur": ("Sabit kanatlı pervane", 0.75, (2, 40)),
    "pelton": ("Pelton", 0.10, (50, 1300)),
    "capraz": ("Çapraz akışlı (Banki)", 0.15, (5, 200)),
    "ozel": ("Kendi eğrim", 0.40, None),
    "sabit": ("Sabit verim", 0.0, None),
}
# Düşü tasarımdan ayrılınca verim kaybı: k (sqrt(Hd/H) - 1)^2. Kaynaklar: docs/kararlar/0051
DUSU_ETKISI = {"francis": 3.6, "kaplan": 1.9, "uskur": 1.9, "pelton": 1.0, "capraz": 1.0}


def egri_denetle(egri) -> tuple[tuple[float, float], ...]:
    if not isinstance(egri, (list, tuple)) or len(egri) < 2:
        raise SenaryoHatasi("verim_egrisi en az iki [debi oranı, verim] noktası içermeli")
    noktalar = []
    for nokta in egri:
        if not isinstance(nokta, (list, tuple)) or len(nokta) != 2:
            raise SenaryoHatasi("verim_egrisi [[debi oranı, verim], ...] biçiminde olmalı")
        for x in nokta:
            _sayi("verim_egrisi", x)
            if not 0 <= x <= 1:
                raise SenaryoHatasi(f"verim_egrisi değerleri 0 ile 1 arasında olmalı: {x}")
        noktalar.append(tuple(nokta))
    if any(b[0] <= a[0] for a, b in pairwise(noktalar)):
        raise SenaryoHatasi("verim_egrisi debi oranına göre artarak sıralanmalı")
    if max(v for _, v in noktalar) <= 0:
        raise SenaryoHatasi("verim_egrisi içinde pozitif verim olmalı")
    return tuple(noktalar)


def goreli_verim(makine, x: float, dusu_m: float) -> float:
    """Yükün (x) en yüksek verime oranı. makine: Makine veya Unite."""
    tip = makine.turbin_tipi
    if tip == "sabit":
        return 1.0
    if tip == "ozel":
        return ara_deger(makine.verim_egrisi, x) / max(v for _, v in makine.verim_egrisi)
    if tip == "francis":
        # Özgül hız bağıntısı önerilen düşü aralığının dışında anlamını yitirir.
        alt, ust = TIPLER["francis"][2]
        nq = 600 / math.sqrt(min(ust, max(alt, dusu_m)))
        tepe = 0.65 * nq**0.05
        if x < tepe:
            eta = 1 - 1.25 * ((tepe - x) / tepe) ** (3.94 - 0.0195 * nq)
        else:
            eta = 1 - ((x - tepe) / (1 - tepe)) ** 2 * 0.0072 * nq**0.4
    elif tip == "kaplan":
        eta = 1 - 3.5 * ((0.75 - x) / 0.75) ** 6
    elif tip == "uskur":
        eta = 1 - 1.25 * (1 - x) ** 1.13
    elif tip == "pelton":
        j = makine.jet_sayisi
        tepe = 0.662 + 0.001 * j
        eta = 1 - (1.31 + 0.025 * j) * abs((tepe - x) / tepe) ** (5.6 + 0.4 * j)
    else:  # çapraz akışlı; bağıntı mutlak verim verir, en yükseği 0,79
        eta = (0.79 - 0.15 * (1 - x) - 1.37 * (1 - x) ** 14) / 0.79
    return max(0.0, eta)


def dusulu_verim(makine, x: float, dusu_m: float, tasarim_m: float) -> float:
    """Tasarımdan farklı düşüde göreli verim. Devir sabit olduğundan en verimli debi düşünün
    kareköküyle kayar, tepe de alçalır. Eğrisi elle yazılan veya sabit verimli türbinde etki yoktur."""
    k = DUSU_ETKISI.get(makine.turbin_tipi)
    if k is None or dusu_m <= 0:
        return goreli_verim(makine, x, tasarim_m)
    r = math.sqrt(tasarim_m / dusu_m)
    acik = max(1.0, x * r)  # düşük düşüde kanat tam açıkken geçebilenden fazlası güç vermez
    tepe = max(0.0, 1 - k * (r - 1) ** 2)
    return goreli_verim(makine, min(1.0, x * r), tasarim_m) * tepe / acik


def ara_deger(noktalar, x: float) -> float:
    if x <= noktalar[0][0]:
        return noktalar[0][1]
    for (x0, y0), (x1, y1) in pairwise(noktalar):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return noktalar[-1][1]
