"""Saatlik planı 15 dakikalık yük programına çevirir.

Yöntem ve sınırları: docs/kararlar/0024-ceyrek-ve-karne.md
"""

import math

import numpy as np
from scipy.optimize import linprog

from hesplan.denetim import SenaryoHatasi, _sayi


def ceyrek_fiyati(fiyat) -> np.ndarray:
    """Komşu saatlerin eğimiyle çeyrek fiyatı; saatin ortalaması korunur."""
    p = np.asarray(fiyat, float)
    egim = np.gradient(p) if len(p) > 1 else np.zeros(1)
    return (p[:, None] + egim[:, None] * np.array([-0.375, -0.125, 0.125, 0.375])).ravel()


def program(g: dict) -> dict:
    """guc: saatlik ortalama MW, unite: saatlik çalışan ünite. Saatin enerjisi korunur; ünite
    sayısı değişirken yük, dakikada en çok `rampa_orani` x ünite gücü kadar değişir.

    Farklı ünitelerde unite: saat başına her ünitenin çalışıp çalışmadığı; unite_mw ve en_az_mw: her
    ünitenin en çok ve en az gücü."""
    e, u = np.asarray(g["guc"], float), np.asarray(g["unite"], int)
    fiyat, n = np.asarray(g["fiyat"], float), len(e)
    if not 1 <= n <= 48 or len(u) != n or len(fiyat) != n:
        raise SenaryoHatasi("Güç, ünite ve fiyat 1 ile 48 saat arasında ve eşit uzunlukta olmalı")
    if u.ndim == 1:
        u = u[:, None]
    ustler, rampa = np.atleast_1d(g["unite_mw"]).tolist(), g.get("rampa_orani", 0.05)
    altlar = np.atleast_1d(g.get("en_az_mw", [0.0] * len(ustler))).tolist()
    if not len(ustler) == len(altlar) == u.shape[1]:
        raise SenaryoHatasi("Her ünitenin en çok ve en az gücü yazılmalı")
    for ad, x, a, b in (
        *(("Ünite gücü", x, 1e-3, 2000) for x in ustler),
        *(("Ünitenin en az yükü", x, 0, y) for x, y in zip(altlar, ustler, strict=True)),
        ("Yük değişim hızı", rampa, 1e-3, 1),
    ):
        _sayi(ad, x)
        if not a <= x <= b:
            raise SenaryoHatasi(f"{ad} {a:g} ile {b:g} arasında olmalı")
    m, qu = 4 * n, np.repeat(u, 4, axis=0)
    ust = qu @ np.array(ustler)
    cf = ceyrek_fiyati(fiyat)
    # Değişkenler: p (4n), |fark| (4n - 1), eksik (n), fazla (n)
    N = m + (m - 1) + 2 * n
    P, D, S, F = 0, m, 2 * m - 1, 2 * m - 1 + n
    gec = math.ceil(1 / (15 * rampa)) + 1  # sıfırdan tam yüke geçen çeyrek sayısı
    sinir = []
    for k in range(m):
        komsu = qu[max(0, k - gec) : k + gec + 1]
        # Açılmakta veya durmakta olan ünitenin en az yükü aranmaz, süreklice çalışanlarınki aranır
        alt = float(komsu.min(axis=0) @ np.array(altlar))
        sinir.append((min(alt, e[k // 4]), ust[k]))
    adim = [15 * rampa * max(ust[k], ust[k + 1], min(ustler)) for k in range(m - 1)]
    sinir += [(0, a) for a in adim] + [(0, None)] * (2 * n)
    Aeq, beq = np.zeros((n, N)), e
    for h in range(n):
        Aeq[h, P + 4 * h : P + 4 * h + 4] = 0.25
        Aeq[h, S + h], Aeq[h, F + h] = 1, -1
    A = np.zeros((2 * (m - 1), N))
    for k in range(m - 1):
        A[2 * k, [k + 1, k, D + k]] = 1, -1, -1
        A[2 * k + 1, [k + 1, k, D + k]] = -1, 1, -1
    buyuk = 10 * max(1.0, float(np.abs(fiyat).max()))

    def coz(kazanc):
        c = np.zeros(N)
        c[P : P + m] = -kazanc / 4
        c[D : D + m - 1] = 1e-3 * buyuk / 40  # gereksiz yük oynatma
        c[S:] = buyuk
        r = linprog(c, A_ub=A, b_ub=np.zeros(len(A)), A_eq=Aeq, b_eq=beq, bounds=sinir)
        if not r.success:
            raise SenaryoHatasi("15 dakikalık program kurulamadı")
        return r.x[:m], r.x[S : S + n], r.x[F : F + n]

    p, eksik, fazla = coz(np.zeros(m))
    p15, _, _ = coz(cf)
    return {
        "guc": p,
        "eksik_mwh": eksik,
        "fazla_mwh": fazla,
        "fiyat15": cf,
        "guc15": p15,
        "kazanc15_tl": float(((p15 - p) * cf).sum() / 4),
    }
