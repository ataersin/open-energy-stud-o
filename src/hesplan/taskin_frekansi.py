"""Yıllık en büyük debilerden tekerrürlü taşkın debileri (Q100, Q1000).

Dağılımlar, seçim kuralı ve sınırları: docs/kararlar/0052-taskin-gecisi.md
"""

import math

import numpy as np
from scipy.stats import norm, pearson3

from hesplan.denetim import SenaryoHatasi, _sayi

DAGILIMLAR = {
    "gumbel": "Gumbel",
    "lognormal": "Log-normal",
    "lp3": "Log-Pearson III",
    "gev": "Genel uç değer (GEV)",
}
EN_AZ_YIL = 10
ORNEKLEME = 500  # güven aralığı için yeniden örnekleme sayısı
EULER = 0.5772156649


def _gumbel(x):
    olcek = x.std(ddof=1) * math.sqrt(6) / math.pi
    return x.mean() - EULER * olcek, olcek


def _gumbel_ters(p, konum, olcek):
    return konum - olcek * np.log(-np.log(p))


def _gumbel_dagilim(x, konum, olcek):
    return np.exp(-np.exp(-(x - konum) / olcek))


def _lognormal(x):
    y = np.log10(x)
    return y.mean(), y.std(ddof=1)


def _lp3(x):
    y, n = np.log10(x), len(x)
    s = y.std(ddof=1)
    carpiklik = 0.0
    if s > 0:
        carpiklik = n * ((y - y.mean()) ** 3).sum() / ((n - 1) * (n - 2) * s**3)
    return y.mean(), s, carpiklik


def _gev(x):
    """L-momentleriyle (Hosking): konum, ölçek, biçim (k > 0 üstten sınırlı)."""
    x, n = np.sort(x), len(x)
    i = np.arange(1, n + 1)
    b0 = x.mean()
    b1 = ((i - 1) * x).sum() / (n * (n - 1))
    b2 = ((i - 1) * (i - 2) * x).sum() / (n * (n - 1) * (n - 2))
    l2 = 2 * b1 - b0
    t3 = (6 * b2 - 6 * b1 + b0) / l2 if l2 > 0 else 0.1699
    c = 2 / (3 + t3) - math.log(2) / math.log(3)
    k = 7.8590 * c + 2.9554 * c * c
    if abs(k) < 1e-6:
        olcek = l2 / math.log(2)
        return b0 - EULER * olcek, olcek, 0.0
    gama = math.gamma(1 + k)
    olcek = l2 * k / ((1 - 2**-k) * gama)
    return b0 - olcek * (1 - gama) / k, olcek, k


def _gev_ters(p, konum, olcek, k):
    y = -np.log(p)
    return konum - olcek * np.log(y) if k == 0 else konum + olcek * (1 - y**k) / k


def _gev_dagilim(x, konum, olcek, k):
    if k == 0:
        return _gumbel_dagilim(x, konum, olcek)
    return np.exp(-(np.maximum(1 - k * (x - konum) / olcek, 0.0) ** (1 / k)))


# ad: (uydurma, ters dağılım, dağılım)
YONTEM = {
    "gumbel": (_gumbel, _gumbel_ters, _gumbel_dagilim),
    "lognormal": (
        _lognormal,
        lambda p, m, s: 10 ** (m + s * norm.ppf(p)),
        lambda x, m, s: norm.cdf((np.log10(x) - m) / s),
    ),
    "lp3": (
        _lp3,
        lambda p, m, s, g: 10 ** (m + s * pearson3.ppf(p, g)),
        lambda x, m, s, g: pearson3.cdf((np.log10(x) - m) / s, g),
    ),
    "gev": (_gev, _gev_ters, _gev_dagilim),
}


def debi(x: np.ndarray, dagilim: str, tekerrur) -> np.ndarray:
    """Tekerrür süresine (yıl) karşılık gelen debi, m3/s."""
    uydur, ters, _ = YONTEM[dagilim]
    return ters(1 - 1 / np.asarray(tekerrur, float), *uydur(x))


def _uzaklik(x: np.ndarray, dagilim: str) -> float:
    """Kolmogorov-Smirnov uzaklığı: kayıtla dağılım arasındaki en büyük olasılık farkı."""
    uydur, _, f = YONTEM[dagilim]
    y, n = np.sort(x), len(x)
    p = f(y, *uydur(x))
    return float(max((np.arange(1, n + 1) / n - p).max(), (p - np.arange(n) / n).max()))


def cozumle(yillik_m3s: list, tekerrur, dagilim: str | None = None) -> dict:
    """Dört dağılımın debileri; seçilmediyse kayda en yakın olanı, %90 örnekleme aralığıyla."""
    for q in yillik_m3s:
        _sayi("Yıllık en büyük debi", q)
    x = np.asarray(yillik_m3s, float)
    if len(x) < EN_AZ_YIL:
        raise SenaryoHatasi(
            f"Taşkın hesabı için en az {EN_AZ_YIL} yılın en büyük debisi gerekli, {len(x)} yıl var"
        )
    if x.min() <= 0:
        raise SenaryoHatasi("Yıllık en büyük debiler pozitif olmalı")
    if x.max() / x.min() < 1 + 1e-9:
        raise SenaryoHatasi("Yıllık en büyük debilerin hepsi aynı; dağılım kurulamaz")
    if dagilim is not None and dagilim not in YONTEM:
        raise SenaryoHatasi(f"Dağılım şunlardan biri olmalı: {', '.join(YONTEM)}")
    uzaklik = {ad: _uzaklik(x, ad) for ad in YONTEM}
    secilen = dagilim or min(uzaklik, key=uzaklik.get)
    uydur, ters, _ = YONTEM[secilen]
    parametre = uydur(x)
    # Aynı uzunlukta kayıtlar bu dağılımdan yeniden çekilir; aralık yalnız kaydın kısalığını gösterir
    uretec = np.random.default_rng(1)
    olasilik = 1 - 1 / np.asarray(tekerrur, float)
    ornek = ters(uretec.uniform(1e-9, 1 - 1e-9, (ORNEKLEME, len(x))), *parametre)
    ornek = np.maximum(ornek, 1e-3 * x.min())
    tekrar = np.array([ters(olasilik, *uydur(o)) for o in ornek])
    alt, ust = np.nanpercentile(tekrar, [5, 95], axis=0)
    sirali, n = np.sort(x)[::-1], len(x)
    return {
        "secilen": secilen,
        "uzaklik": uzaklik,
        "sinir": 1.36 / math.sqrt(n),
        "yil": n,
        "tekerrur": list(tekerrur),
        "debi_m3s": {ad: debi(x, ad, tekerrur).tolist() for ad in YONTEM},
        "alt_m3s": alt.tolist(),
        "ust_m3s": ust.tolist(),
        # Gözlemlerin çizim yeri (Gringorten): [tekerrür yıl, debi]
        "gozlem": [[(n + 0.12) / (k + 1 - 0.44), float(q)] for k, q in enumerate(sirali)],
    }
