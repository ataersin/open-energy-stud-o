"""Aylık ortalama akıştan taşkın ve kurak günleri olan günlük seri; kurak, normal ve sulu yıl payları.

Kurallar, kaynak ve doğrulama: docs/kararlar/0040-gunluk-akis.md
"""

import math
from functools import lru_cache
from statistics import NormalDist

import numpy as np

from hesplan.denetim import SenaryoHatasi, _sayi

AY_SON = (31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334, 365)
AY = np.repeat(np.arange(12), np.diff((0, *AY_SON)))  # 365 günün ayı
SONUM_GUN = 8.0  # yağıştan sonra akışın çekilme süresi
YAGIS_OLASILIGI = 1 / 6  # bir günde yeni yağış dalgası gelme olasılığı
EN_BUYUK_DEGISIM = 5.0
YIL_SAPMASI = 0.25  # geçmiş yıllar bilinmiyorsa yıllık akışın standart sapması / ortalama
YIL_FARKI = 0.4  # kurak yıl 0,6 kat, sulu yıl 1,4 kat akış; yıllar daha değişkense fark büyür
EN_BUYUK_YIL_FARKI = 0.95
# Ay içindeki günlük akışın standart sapması / o ayın ortalaması, ocaktan aralığa. Bölgedeki
# akarsuların ortancası; Copernicus GloFAS v4 modelinin 2016-2025 günlük debilerinden (CC BY 4.0).
BOLGE_DEGISIMI = {
    "ege": (0.73, 0.45, 0.53, 0.43, 0.35, 0.21, 0.05, 0.05, 0.05, 0.11, 0.52, 0.63),
    "toros": (0.83, 0.72, 0.6, 0.41, 0.47, 0.38, 0.29, 0.28, 0.31, 0.68, 1.19, 1.11),
    "marmara": (0.58, 0.52, 0.45, 0.53, 0.52, 0.45, 0.32, 0.19, 0.48, 0.44, 0.56, 0.54),
    "ic": (0.34, 0.4, 0.59, 0.52, 0.55, 0.36, 0.16, 0.15, 0.2, 0.12, 0.2, 0.19),
    "batikara": (0.31, 0.53, 0.44, 0.43, 0.38, 0.52, 0.19, 0.06, 0.06, 0.1, 0.23, 0.21),
    "dogukara": (0.11, 0.1, 0.25, 0.32, 0.2, 0.17, 0.21, 0.19, 0.17, 0.17, 0.24, 0.15),
    "dogu": (0.62, 0.95, 0.79, 0.39, 0.26, 0.38, 0.23, 0.15, 0.24, 0.54, 0.6, 0.65),
    "guneydogu": (0.97, 0.77, 0.76, 0.68, 0.64, 0.45, 0.19, 0.16, 0.23, 1.03, 1.27, 1.15),
    "duz": (0.0,) * 12,  # kullanıcı "yıl boyunca aynı" dedi
    "genel": (0.47, 0.48, 0.53, 0.43, 0.39, 0.35, 0.21, 0.17, 0.17, 0.2, 0.44, 0.36),
}


@lru_cache(1)
def _gun_sirasi() -> np.ndarray:
    """Her günün kendi ayı içindeki yağışlılık sırası, 0-1 arası. Taşkınlar ani yükselip yavaş
    çekilsin diye rastgele yağış dalgalarından gelir; tohum sabit, sonuç her seferinde aynıdır."""
    uretec, v, seri = np.random.default_rng(1), 0.0, []
    for _ in range(3 * 365):
        dalga = uretec.exponential() if uretec.random() < YAGIS_OLASILIGI else 0.0
        v = v * math.exp(-1 / SONUM_GUN) + dalga
        seri.append(v)
    yil, sira = np.array(seri[365:730]), np.empty(365)
    for ay in range(12):
        gunler = np.flatnonzero(AY == ay)
        sira[gunler] = (np.argsort(np.argsort(yil[gunler])) + 0.5) / len(gunler)
    return sira


def ay_ici_degisim(degisim: dict | None) -> tuple[float, ...] | None:
    """{"gunluk": 12 sayı} veya {"bolge": ad}; tanınmayan bölge genel ortancayı alır."""
    if degisim is None:
        return None
    cv = degisim.get("gunluk")
    if cv is None:
        return BOLGE_DEGISIMI.get(degisim.get("bolge") or "genel", BOLGE_DEGISIMI["genel"])
    if len(cv) != 12:
        raise SenaryoHatasi("Ay içi akış değişimi 12 sayı olmalı")
    for x in cv:
        _sayi("Ay içi akış değişimi", x)
        if not 0 <= x <= EN_BUYUK_DEGISIM:
            raise SenaryoHatasi(f"Ay içi akış değişimi 0 ile {EN_BUYUK_DEGISIM:g} arasında olmalı")
    return tuple(cv)


def gunlere_dagit(duzgun: np.ndarray, cv) -> np.ndarray:
    """365 günlük düzgün seriye ay içi iniş çıkış ekler; her ayın ortalaması aynen kalır.

    Bir ayın günleri, ortalaması 1 ve değişim katsayısı cv olan lognormal dağılımın eşit aralıklı
    noktalarıdır. Hangi günün sulu olduğunu `_gun_sirasi` belirler."""
    sira, sonuc = _gun_sirasi(), np.array(duzgun, float)
    for ay in range(12):
        if cv[ay] == 0:
            continue
        gunler = AY == ay
        s = math.sqrt(math.log(1 + cv[ay] ** 2))
        y = duzgun[gunler] * np.exp([s * NormalDist().inv_cdf(p) for p in sira[gunler]])
        if y.sum() > 0:
            sonuc[gunler] = y * (duzgun[gunler].sum() / y.sum())
    return sonuc


def yil_paylari(yil_katlari=None) -> list[tuple[float, float]]:
    """(akış katı, payı): normal, kurak ve sulu yıl. Ortalaması 1, varyansı yılların varyansıdır."""
    s = YIL_SAPMASI
    if yil_katlari:
        for k in yil_katlari:
            _sayi("yıl katı", k)
        s = float(np.std(yil_katlari))
    s = min(s, EN_BUYUK_YIL_FARKI)
    fark = max(YIL_FARKI, s)
    pay = s * s / (2 * fark**2)
    if pay == 0:
        return [(1.0, 1.0)]
    return [(1.0, 1 - 2 * pay), (1 - fark, pay), (1 + fark, pay)]
