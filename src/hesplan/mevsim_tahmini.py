"""Uzun günlük debi kaydından gelecek altı ayın su tahmini.

Yöntem, sınama ve sınırları: docs/kararlar/0053-mevsim-tahmini.md
"""

import itertools
import math
from datetime import date, timedelta

import numpy as np

from hesplan.denetim import SenaryoHatasi

AY = 6  # tahmin edilen 30 günlük dönem sayısı
GUN = 30
GECMIS = (7, 30, 90)  # son bu kadar günün ortalaması tahmine girer
CEZA = 0.3  # ridge; değişkenler birbirine çok benzer
EN_AZ_YIL = 12
OGRENME_YILI = 10  # denemede ilk tahminden önce görülen en az yıl
Z80 = 1.2816


def _yil_gunu(gun: date) -> int:
    """29 Şubat 28 Şubat sayılır; her yıl 365 gündür."""
    n = gun.timetuple().tm_yday - 1
    return n - (n >= 59 and gun.year % 4 == 0 and (gun.year % 100 != 0 or gun.year % 400 == 0))


def kayit(ilk: date, debi: list) -> tuple[np.ndarray, np.ndarray]:
    """Günlük debi, 29 Şubatlar atılmış: (yıl günü, m3/s). En çok 5 günlük boşluk doldurulur."""
    q = np.array([math.nan if x is None else x for x in debi], float)
    if len(q) == 0 or np.nanmin(np.where(np.isfinite(q), q, 0)) < 0:
        raise SenaryoHatasi("Günlük debi negatif olamaz")
    gunler = [ilk + timedelta(days=i) for i in range(len(q))]
    tut = [i for i, g in enumerate(gunler) if (g.month, g.day) != (2, 29)]
    q, yg = q[tut], np.array([_yil_gunu(gunler[i]) for i in tut])
    var = np.flatnonzero(np.isfinite(q))
    if len(var) == 0:
        raise SenaryoHatasi("Kayıtta debi yok")
    q, yg = q[var[0] : var[-1] + 1], yg[var[0] : var[-1] + 1]
    var = np.flatnonzero(np.isfinite(q))
    for a, b in itertools.pairwise(var):
        if 1 < b - a <= 6:
            q[a : b + 1] = np.linspace(q[a], q[b], b - a + 1)
    return yg, q


def _log(x: np.ndarray, taban: float) -> np.ndarray:
    return np.log(np.maximum(x, taban))


def _ogren(X, y):
    ort, sapma = X.mean(0), X.std(0)
    sapma = np.where(sapma < 1e-9, np.inf, sapma)
    z, yo = (X - ort) / sapma, y.mean()
    b = np.linalg.solve(z.T @ z + CEZA * len(y) * np.eye(X.shape[1]), z.T @ (y - yo))
    kalan = y - yo - z @ b
    return ort, sapma, b, yo, math.sqrt((kalan**2).sum() / max(1, len(y) - X.shape[1] - 1))


def tahmin(ilk: date, debi: list) -> dict:
    """Kaydın bittiği günün ertesinden başlayan altı 30 günlük dönem.

    Beceri: öğrenmede kullanılmayan yıllarda, tahminin hata karesi mevsim normalininkinden ne kadar küçük.
    Beceri göstermeyen dönemde tahmin mevsim normalidir."""
    yg, q = kayit(ilk, debi)
    n = len(q)
    if not np.isfinite(q[-max(GECMIS) :]).all():
        raise SenaryoHatasi("Kaydın son 90 gününde eksik gün var")
    if np.nanmean(q) <= 0:
        raise SenaryoHatasi("Kayıtta hiç akış yok. Akarsuyun üstünde başka bir yer seçin")
    taban = 1e-3 * float(np.nanmean(q))  # bundan az akan dönem kuru sayılır
    birikim = np.r_[0, np.cumsum(q)]  # eksik günden sonrası NaN olmasın diye aşağıda ayrıca bakılır
    if not np.isfinite(q).all():
        birikim = np.r_[0, np.cumsum(np.where(np.isfinite(q), q, 0))]
    eksik = np.r_[0, np.cumsum(~np.isfinite(q))]

    def ortalama(bas, uzun):
        """bas gününden başlayan uzun günün ortalaması; içinde eksik gün varsa NaN."""
        bas = np.asarray(bas)
        sonuc = (birikim[bas + uzun] - birikim[bas]) / uzun
        return np.where(eksik[bas + uzun] == eksik[bas], sonuc, np.nan)

    hedef_gun = (yg[-1] + 1) % 365
    gunler = np.arange(n - 365, -1, -365)[::-1]  # önceki yılların aynı günü
    gunler = gunler[gunler >= max(GECMIS)]
    assert (yg[gunler] == hedef_gun).all()
    simdi = np.array([_log(ortalama(n - k, k), taban) for k in GECMIS])
    X = np.column_stack([_log(ortalama(gunler - k, k), taban) for k in GECMIS])
    aylar = []
    bugun = ilk + timedelta(days=len(debi) - 1)
    while (bugun.month, bugun.day) == (2, 29) or debi[(bugun - ilk).days] is None:
        bugun -= timedelta(days=1)
    for k in range(AY):
        bas = gunler + k * GUN
        sigan = bas + GUN <= n
        ham = np.full(len(gunler), np.nan)
        ham[sigan] = ortalama(bas[sigan], GUN)
        iyi = np.isfinite(ham) & np.isfinite(X).all(1)
        x, y = X[iyi], _log(ham[iyi], taban)
        if len(y) < EN_AZ_YIL:
            raise SenaryoHatasi(
                f"Mevsim tahmini için en az {EN_AZ_YIL} yıllık günlük kayıt gerekli, "
                f"kullanılabilen {len(y)} yıl var"
            )
        # Deneme: her yıl yalnız önceki yıllardan öğrenilerek tahmin edilir
        model, normal, icinde = 0.0, 0.0, []
        for t in range(OGRENME_YILI, len(y)):
            ort, sapma, b, yo, s = _ogren(x[:t], y[:t])
            p = yo + (x[t] - ort) / sapma @ b
            model += (y[t] - p) ** 2
            normal += (y[t] - yo) ** 2
            icinde.append(abs(y[t] - p) <= Z80 * s)
        beceri = 1 - model / normal if normal > 0 else 0.0
        if beceri > 0:
            ort, sapma, b, yo, s = _ogren(x, y)
            orta = float(yo + (simdi - ort) / sapma @ b)
        else:
            orta, s = float(y.mean()), float(y.std(ddof=1))
        s *= math.sqrt(1 + 1 / len(y))
        # Görülmüş yılların çok dışına taşan tahmin güvenilmez
        orta = float(np.clip(orta, y.min() - s, y.max() + s))
        normali = float(ham[iyi].mean())
        kuru = normali <= taban
        aylar.append(
            {
                "ilk": (bugun + timedelta(days=1 + k * GUN)).isoformat(),
                "son": (bugun + timedelta(days=(k + 1) * GUN)).isoformat(),
                "normal_m3s": 0.0 if kuru else normali,
                "p10_m3s": 0.0 if kuru else math.exp(orta - Z80 * s),
                "p50_m3s": 0.0 if kuru else math.exp(orta),
                "p90_m3s": 0.0 if kuru else math.exp(orta + Z80 * s),
                "beceri": 0.0 if kuru else float(max(0.0, beceri)),
                "kapsama": float(np.mean(icinde)),
                "yil": len(y),
            }
        )
    son30 = float(ortalama(n - 30, 30))
    onceki = float(np.nanmean(ortalama(gunler - 30, 30)))
    return {
        "bugun": bugun.isoformat(),
        "son_30_gun_m3s": son30,
        "son_30_gun_orani": son30 / onceki if onceki > taban else None,  # kuru dönemde oran yok
        "aylar": aylar,
        "ortalama_m3s": float(np.nanmean(q)),
    }
