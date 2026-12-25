"""Santral çıkışındaki derenin su yüzü: debi artınca yükselir, düşü o kadar azalır.

Kurallar: docs/kararlar/0038-kuyruksuyu-ve-rampa.md
"""

import math
from dataclasses import dataclass, fields
from functools import lru_cache

import numpy as np
from scipy.optimize import brentq

from hesplan.denetim import SenaryoHatasi, _alanlar, _sayi

SINIRLAR = {  # alan: (ekrandaki adı, en az, en çok)
    "genislik_m": ("Dere genişliği", 0.5, 5000),
    "egim": ("Dere eğimi", 1e-5, 0.5),
    "manning": ("Pürüzlülük", 0.01, 0.2),
}


@dataclass(frozen=True)
class Dere:
    """Dikdörtgen kesitli dere. Modeldeki düşü, `ortalama_m3s` akarkenki su yüzüne göredir."""

    genislik_m: float
    egim: float
    manning: float
    ortalama_m3s: float

    @classmethod
    def sozlukten(cls, veri: dict) -> "Dere":
        _alanlar(veri, "dere", {f.name for f in fields(cls)}, set())
        return cls(**veri)

    def __post_init__(self):
        dere_denetle({k: getattr(self, k) for k in SINIRLAR})
        _sayi("Ortalama akış", self.ortalama_m3s)
        if self.ortalama_m3s < 0:
            raise SenaryoHatasi(f"Ortalama akış negatif olamaz: {self.ortalama_m3s}")

    def derinlik(self, debi_m3s: float) -> float:
        """Düzgün akım derinliği (Manning), m."""
        return _derinlik(debi_m3s, self.genislik_m, self.egim, self.manning)

    def yukselme(self, debi_m3s: float) -> float:
        """Su yüzünün ortalama akıştakinden yüksekliği, m. Daha az suda düşü kazancı sayılmaz."""
        return max(0.0, self.derinlik(debi_m3s) - self.derinlik(self.ortalama_m3s))


def dere_denetle(d: dict) -> None:
    for k, (ad, alt, ust) in SINIRLAR.items():
        _sayi(ad, d.get(k))
        if not alt <= d[k] <= ust:
            raise SenaryoHatasi(f"{ad} {alt:g} ile {ust:g} arasında olmalı")


def manning_debisi(derinlik_m, genislik_m: float, egim: float, manning: float):
    alan = genislik_m * derinlik_m
    return alan * (alan / (genislik_m + 2 * derinlik_m)) ** (2 / 3) * math.sqrt(egim) / manning


@lru_cache(maxsize=20_000)
def _derinlik(debi, genislik, egim, manning) -> float:
    if debi <= 0:
        return 0.0
    ust = 1.0
    while manning_debisi(ust, genislik, egim, manning) < debi:
        ust *= 2
    return brentq(lambda y: manning_debisi(y, genislik, egim, manning) - debi, 0.0, ust, xtol=1e-12)


def dere_derinligi(debi, genislik_m: float, egim: float, manning: float):
    """`Dere.derinlik` değerinin diziler için tablodan okunan karşılığı, m."""
    y = np.r_[0, np.geomspace(1e-3, 60, 1500)]
    return np.interp(debi, manning_debisi(y, genislik_m, egim, manning), y)
