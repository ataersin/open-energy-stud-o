"""Düşünün göl seviyesiyle değiştiği plan.

Planlayıcı düşüyü sabit alır. Burada aynı planlayıcı birkaç kez, her seferinde düzeltilmiş fiyatla
çalıştırılır. Kurallar ve sınama: docs/kararlar/0010-degisken-dusu.md
"""

from collections.abc import Callable
from dataclasses import replace
from itertools import pairwise

import numpy as np

from hesplan.denetim import SenaryoHatasi, _sayi
from hesplan.makine import santral_gucu_mw
from hesplan.senaryo import Senaryo
from hesplan.simulator import Sonuc, simule_et

EN_AZ_FIYAT_ORANI = 0.05  # düzeltilmiş fiyat bunun altına inmez; yoksa plan boşa su bırakabilir


def egri_denetle(egri) -> tuple[np.ndarray, np.ndarray]:
    """[[hacim hm3, düşü m], ...]: boru kaybından önceki düşü, hacimle azalmaz."""
    if not isinstance(egri, (list, tuple)) or len(egri) < 2:
        raise SenaryoHatasi("Düşü eğrisi en az iki [hacim, düşü] noktası içermeli")
    for n in egri:
        for x in n:
            _sayi("dusu_egrisi", x)
    if any(b[0] <= a[0] or b[1] < a[1] for a, b in pairwise(egri)) or egri[0][1] <= 0:
        raise SenaryoHatasi("Düşü eğrisinde hacim artmalı, düşü pozitif olmalı ve azalmamalı")
    return np.array([n[0] for n in egri], float), np.array([n[1] for n in egri], float)


def adim_dususu(senaryo: Senaryo, sonuc: Sonuc, egri) -> np.ndarray:
    """Her adımın düşüsü (m), adımın başındaki ve sonundaki hacmin ortalamasına göre."""
    v, h = egri_denetle(egri)
    hacim = np.r_[senaryo.rezervuar.baslangic_hm3, sonuc.hacim_hm3]
    return np.interp((hacim[:-1] + hacim[1:]) / 2, v, h)


def gercek_sonuc(senaryo: Senaryo, sonuc: Sonuc, egri) -> Sonuc:
    """Aynı su planının, düşü seviyeyle değişirken verdiği güç ve gelir (senaryonun fiyatıyla)."""
    r = simule_et(senaryo, sonuc.turbin_m3s, sonuc.savak_m3s, sonuc.unite)
    guc = [
        santral_gucu_mw(replace(senaryo.santral, net_dusu_m=float(h)), q, m)
        for h, q, m in zip(
            adim_dususu(senaryo, r, egri), r.turbin_m3s, r.unite or [1] * len(r.guc_mw), strict=True
        )
    ]
    dt = senaryo.adim_saat
    gelir = [
        g + (yeni - eski) * dt * p
        for g, yeni, eski, p in zip(
            r.gelir_adim_tl, guc, r.guc_mw, senaryo.fiyat_tl_mwh, strict=True
        )
    ]
    return replace(
        r,
        guc_mw=tuple(guc),
        gelir_adim_tl=tuple(gelir),
        enerji_mwh=float(sum(guc) * dt),
        gelir_tl=float(sum(gelir)),
    )


def planla_degisken(
    senaryo: Senaryo, egri, planla: Callable[[Senaryo], Sonuc], tur: int = 4
) -> tuple[Sonuc, Sonuc]:
    """(en iyi plan, sabit düşü planı); ikisinin de geliri değişken düşüyle hesaplanır.

    Suyun bir hm3'ü iki iş görür: türbinden geçince enerji verir, gölde durunca sonraki saatlerin
    düşüsünü artırır. İkincisinin değeri fiyattan düşülür; düşük seviyeli saatin fiyatı da düşü
    oranında azalır. Fiyat her turda eskisiyle ortalanır ve gerçek geliri en yüksek plan seçilir.
    """
    v, h = egri_denetle(egri)
    santral, dt = senaryo.santral, senaryo.adim_saat
    p = np.array(senaryo.fiyat_tl_mwh, float)
    h0 = santral.net_dusu_m
    mwh_hm3 = 9.81 * h0 * santral.satis_verimi / 3.6
    fiyat = p.copy()
    ilk = en_iyi = gercek_sonuc(senaryo, planla(senaryo), egri)
    son = ilk
    for _ in range(tur):
        hacim = np.r_[senaryo.rezervuar.baslangic_hm3, son.hacim_hm3]
        orta = (hacim[:-1] + hacim[1:]) / 2
        dusu = np.interp(orta, v, h)
        fark = 1e-3 * (v[-1] - v[0])
        egim = (np.interp(orta + fark, v, h) - np.interp(orta - fark, v, h)) / (2 * fark)
        # Adım boyunca ortalama hacim 1 hm3 fazla olsaydı artacak gelir, TL
        deger = p * np.array(son.guc_mw) * dt * egim / dusu
        su_degeri = np.cumsum(deger[::-1])[::-1] - deger / 2  # TL/hm3, o adımda bırakılan su için
        yeni = p * dusu / h0 - su_degeri / mwh_hm3
        taban = np.where(p > 0, EN_AZ_FIYAT_ORANI * p, p)
        fiyat = (fiyat + np.maximum(yeni, taban)) / 2
        aday = planla(replace(senaryo, fiyat_tl_mwh=tuple(fiyat.tolist())))
        son = gercek_sonuc(senaryo, aday, egri)
        if son.gelir_tl > en_iyi.gelir_tl:
            en_iyi = son
    return en_iyi, ilk
