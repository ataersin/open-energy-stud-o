"""Taşkın denemesi: tasarım yağışından göl seviyesine ve dolusavak genişliğine.

Yöntem ve sınırları: docs/kararlar/0011-piyasa-fikirleri.md
"""

import math

import numpy as np

from hesplan.denetim import SenaryoHatasi, _sayi

TEKERRUR = (2, 10, 50, 100, 500, 1000, 10000)  # yıl
SAVAK_KATSAYISI = 2.0  # serbest savak, Q = C L h^1,5 (m^0,5/s)
GUN_DUZELTME = 1.13  # takvim günü yağışından kayan 24 saatlik yağışa
# SCS boyutsuz birim hidrografı (tepe katsayısı 484): t/Tp, q/qp
BIRIM_T = np.r_[np.arange(0, 2.05, 0.1), np.arange(2.2, 4.1, 0.2), 4.5, 5.0]
BIRIM_Q = np.array(
    [0, 0.03, 0.1, 0.19, 0.31, 0.47, 0.66, 0.82, 0.93, 0.99, 1, 0.99, 0.93, 0.86, 0.78, 0.68]
    + [0.56, 0.46, 0.39, 0.33, 0.28, 0.207, 0.147, 0.107, 0.077, 0.055, 0.04, 0.029, 0.021]
    + [0.015, 0.011, 0.005, 0]
)


def gumbel(yillik_mm: list[float]) -> tuple[float, float]:
    """Yıllık en büyük yağışların Gumbel dağılımı (moment yöntemi): (konum, ölçek)."""
    x = np.asarray(yillik_mm, float)
    if len(x) < 10 or not np.isfinite(x).all() or x.min() < 0:
        raise SenaryoHatasi("Tasarım yağışı için en az 10 yılın en büyük günlük yağışı gerekli")
    olcek = float(x.std(ddof=1)) * math.sqrt(6) / math.pi
    return float(x.mean()) - 0.5772 * olcek, olcek


def yagis_birikimi(t: np.ndarray) -> np.ndarray:
    """24 saatlik SCS Tip II yağışının t saatine kadar düşen payı (tablonun kapalı yaklaşığı)."""
    x = np.clip(t, 0, 24) - 12
    return 0.5 + x / 24 * (24.04 / (2 * np.abs(x) + 0.04)) ** 0.75


def akisa_gecen(yagis_mm: np.ndarray, cn: float) -> np.ndarray:
    """SCS eğri numarasıyla yüzey akışına geçen yağış, mm."""
    s = 25400 / cn - 254
    p = np.maximum(np.asarray(yagis_mm, float) - 0.2 * s, 0)
    return p * p / (p + s)


def gecis_suresi(boy_km: float, egim: float) -> float:
    """Kirpich: suyun havzanın en uzak ucundan gelme süresi, saat."""
    return 0.0663 * boy_km**0.77 * egim**-0.385


def hidrograf(
    yagis_mm: float, alan_km2: float, cn: float, tc_saat: float, taban_m3s: float
) -> tuple[np.ndarray, np.ndarray]:
    """Göle gelen taşkın: (saat, m3/s)."""
    dt = min(0.25, tc_saat / 7.5)
    tp = dt / 2 + 0.6 * tc_saat
    birim_t = np.arange(0, 5 * tp + dt, dt)
    birim = np.interp(birim_t / tp, BIRIM_T, BIRIM_Q)
    birim *= alan_km2 / 3.6 / (birim.sum() * dt)  # 1 mm yağışın hacmi korunur: m3/s / mm
    sinir = np.linspace(0, 24, round(24 / dt) + 1)
    etkin = np.diff(akisa_gecen(yagis_mm * yagis_birikimi(sinir), cn))
    q = np.convolve(etkin, birim)
    return dt * np.arange(len(q) + 1), np.r_[0, q] + taban_m3s


class Gol:
    """Dolu seviyeden başlayan hacim. Eğrinin üstünde göl alanı sabit kabul edilir (güvenli yan)."""

    def __init__(self, egri: list, dolu_hm3: float):
        try:
            v, z = np.asarray(egri, float).T
        except ValueError:
            raise SenaryoHatasi("Göl eğrisi [hacim, seviye] noktalarından oluşmalı") from None
        if len(v) < 2 or (np.diff(v) <= 0).any() or (np.diff(z) <= 0).any():
            raise SenaryoHatasi("Göl eğrisinde hacim ve seviye birlikte artmalı")
        self.dolu = float(np.interp(dolu_hm3, v, z))
        alan = (v[-1] - v[-2]) / (z[-1] - z[-2])  # hm3/m
        self.v = np.r_[v, v[-1] + 200 * alan] - np.interp(self.dolu, z, v)
        self.z = np.r_[z, z[-1] + 200] - self.dolu

    def fazla_hacim(self, h):
        """Dolu seviyenin h metre üstündeki ek hacim, m3."""
        return np.interp(h, self.z, self.v) * 1e6


def otele(saat, gelen, gol: Gol, genislik_m: float) -> tuple[np.ndarray, np.ndarray]:
    """Göl dolu başlar, su yalnız serbest savaktan çıkar. (çıkan m3/s, dolu seviyenin üstü m)."""
    h = np.r_[np.linspace(0, 20, 4001), np.linspace(20.1, 200, 1800)]
    dt = (saat[1] - saat[0]) * 3600
    cikis = SAVAK_KATSAYISI * genislik_m * h**1.5
    denge = 2 * gol.fazla_hacim(h) / dt + cikis  # seviyeye göre artar: ters çevrilebilir
    seviye, q = np.zeros(len(saat)), np.zeros(len(saat))
    for i in range(1, len(saat)):
        sol = gelen[i - 1] + gelen[i] + 2 * gol.fazla_hacim(seviye[i - 1]) / dt - q[i - 1]
        seviye[i] = np.interp(max(sol, 0.0), denge, h)
        q[i] = SAVAK_KATSAYISI * genislik_m * seviye[i] ** 1.5
    return q, seviye


def gereken_genislik(saat, gelen, gol: Gol, en_cok_m: float) -> float | None:
    """Suyu dolu seviyenin en çok en_cok_m üstüne çıkaran en dar savak, m. 2 km yetmezse None."""

    def tepe(genislik):
        return otele(saat, gelen, gol, genislik)[1].max()

    alt, ust = 0.5, 2000.0
    if tepe(ust) > en_cok_m:
        return None
    if tepe(alt) <= en_cok_m:
        return alt
    while ust / alt > 1.005:
        orta = math.sqrt(alt * ust)
        alt, ust = (orta, ust) if tepe(orta) > en_cok_m else (alt, orta)
    return ust


def deneme(g: dict) -> dict:
    """Seçilen tekerrürün taşkını ve bütün tekerrürlerin özeti."""
    sayilar = {
        "Yağış alanı": (g["alan_km2"], 0.01, 1e6),
        "Eğri numarası": (g["cn"], 30, 100),
        "En uzun dere boyu": (g["boy_km"], 0.05, 3000),
        "Dere eğimi": (g["egim"], 1e-4, 1),
        "Taban akışı": (g["taban_m3s"], 0, 1e6),
        "Savak genişliği": (g["savak_genisligi_m"], 0.5, 2000),
        "Savak eşiği ile baraj tepesi arası": (g["tepe_payi_m"], 0.1, 50),
        "Hava payı": (g["hava_payi_m"], 0, 50),
        "Tekerrür süresi": (g["tekerrur"], 2, 10000),
    }
    for ad, (x, alt, ust) in sayilar.items():
        _sayi(ad, x)
        if not alt <= x <= ust:
            raise SenaryoHatasi(f"{ad} {alt:g} ile {ust:g} arasında olmalı")
    en_cok = g["tepe_payi_m"] - g["hava_payi_m"]
    if en_cok <= 0:
        raise SenaryoHatasi("Hava payı, savak eşiği ile baraj tepesi arasından küçük olmalı")
    gol = Gol(g["gol_egrisi"], g["dolu_hm3"])
    tc = gecis_suresi(g["boy_km"], g["egim"])
    yagislar = g.get("yillik_yagis_mm")
    if yagislar:
        konum, olcek = gumbel(yagislar)
        carpan, kaynak = g.get("yagis_carpani", 1.0), "NASA günlük yağışı"
        _sayi("Yağış çarpanı", carpan)
        if not 0.5 <= carpan <= 5:
            raise SenaryoHatasi("Yağış çarpanı 0,5 ile 5 arasında olmalı")
    else:  # yalnız bir yağış biliniyor: 100 yıllık sayılır, diğerleri tipik değişkenlikle bulunur
        _sayi("100 yıllık yağış", g["yagis_100_mm"])
        if g["yagis_100_mm"] <= 0:
            raise SenaryoHatasi("100 yıllık yağış pozitif olmalı")
        konum, olcek, carpan, kaynak = 1 - 0.5772 * 0.273, 0.273, None, "yazılan yağış"

    def yagis(t):
        x = konum - olcek * math.log(-math.log(1 - 1 / t))
        if carpan is None:
            return g["yagis_100_mm"] * x / (konum - olcek * math.log(-math.log(0.99)))
        return GUN_DUZELTME * carpan * x

    def calis(t):
        saat, gelen = hidrograf(yagis(t), g["alan_km2"], g["cn"], tc, g["taban_m3s"])
        return saat, gelen, *otele(saat, gelen, gol, g["savak_genisligi_m"])

    ozet = []
    for t in sorted({*TEKERRUR, g["tekerrur"]}):
        saat, gelen, cikan, seviye = calis(t)
        ozet.append(
            {
                "tekerrur": t,
                "yagis_mm": yagis(t),
                "gelen_m3s": float(gelen.max()),
                "cikan_m3s": float(cikan.max()),
                "yukselme_m": float(seviye.max()),
                "kalan_m": g["tepe_payi_m"] - float(seviye.max()),
                "genislik_m": gereken_genislik(saat, gelen, gol, en_cok),
            }
        )
    saat, gelen, cikan, seviye = calis(g["tekerrur"])
    son = int(np.searchsorted(saat, 24 + 5 * tc)) + 1
    sec = slice(0, son, max(1, son // 240))
    return {
        "gecis_saat": tc,
        "kaynak": kaynak,
        "ozet": ozet,
        "secili": next(x for x in ozet if x["tekerrur"] == g["tekerrur"]),
        "saat": saat[sec].tolist(),
        "gelen_m3s": gelen[sec].tolist(),
        "cikan_m3s": cikan[sec].tolist(),
        "yukselme_m": seviye[sec].tolist(),
    }
