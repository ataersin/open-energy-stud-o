"""Verilen işletme planını adım adım uygular.

Planlayıcıdan bağımsızdır: hacmi, enerjiyi ve geliri plandaki debilerden yeniden hesaplar.
Kurallar: docs/kararlar/0001-hesap-kurallari.md
"""

import math
from dataclasses import dataclass

from hesplan.fizik import guc_mw
from hesplan.senaryo import Senaryo

HACIM_TOLERANSI_HM3 = 1e-6  # 1 m3
DEBI_TOLERANSI_M3S = 1e-6


@dataclass(frozen=True)
class Ihlal:
    tur: str
    adim: int
    miktar: float
    birim: str


@dataclass(frozen=True)
class Sonuc:
    turbin_m3s: tuple[float, ...]
    savak_m3s: tuple[float, ...]
    hacim_hm3: tuple[float, ...]
    guc_mw: tuple[float, ...]
    gelir_adim_tl: tuple[float, ...]
    enerji_mwh: float
    gelir_tl: float
    savak_hm3: float
    hacim_artigi_m3: float
    ihlaller: tuple[Ihlal, ...]

    @property
    def son_hacim_hm3(self) -> float:
        return self.hacim_hm3[-1]


def simule_et(senaryo: Senaryo, turbin_m3s, savak_m3s) -> Sonuc:
    """Planı uygular. Sınır aşılırsa planı düzeltmez, aşımı `ihlaller` içinde bildirir."""
    turbin, savak = tuple(map(float, turbin_m3s)), tuple(map(float, savak_m3s))
    if not len(turbin) == len(savak) == senaryo.adim_sayisi:
        raise ValueError(f"Plan {senaryo.adim_sayisi} adım olmalı")
    if not all(math.isfinite(x) and x >= -DEBI_TOLERANSI_M3S for x in turbin + savak):
        raise ValueError("Plandaki debiler negatif veya geçersiz olamaz")
    turbin = tuple(max(0.0, x) for x in turbin)
    savak = tuple(max(0.0, x) for x in savak)

    santral, rezervuar = senaryo.santral, senaryo.rezervuar
    baypas = santral.can_suyu_yolu == "baypas"
    ihlaller = []

    def denetle(tur, adim, asim, tolerans, birim):
        if asim > tolerans:
            ihlaller.append(Ihlal(tur, adim, asim, birim))

    v = rezervuar.baslangic_hm3
    hacim, guc, gelir = [], [], []
    for t in range(senaryo.adim_sayisi):
        can_suyu = senaryo.can_suyu_m3s[t]
        birakilan = turbin[t] + savak[t] + (can_suyu if baypas else 0.0)
        v += senaryo.hm3_carpani * (senaryo.giris_m3s[t] - birakilan)
        p = guc_mw(turbin[t], santral.net_dusu_m, santral.verim)
        hacim.append(v)
        guc.append(p)
        gelir.append(p * senaryo.adim_saat * senaryo.fiyat_tl_mwh[t])

        hm3, m3s = (HACIM_TOLERANSI_HM3, "hm3"), (DEBI_TOLERANSI_M3S, "m3/s")
        denetle("en az hacmin altında", t, rezervuar.min_hm3 - v, *hm3)
        denetle("en çok hacmin üstünde", t, v - rezervuar.maks_hm3, *hm3)
        denetle("türbin kapasitesi aşıldı", t, turbin[t] - santral.turbin_maks_m3s, *m3s)
        if santral.savak_maks_m3s is not None:
            denetle("savak kapasitesi aşıldı", t, savak[t] - santral.savak_maks_m3s, *m3s)
        if not baypas:
            denetle("can suyu eksik", t, can_suyu - birakilan, *m3s)
    denetle("son hacim eksik", senaryo.adim_sayisi - 1, rezervuar.son_min_hm3 - v, *hm3)

    # Toplam su dengesi, adım adım biriken hacimden ayrı hesaplanır.
    saniye = 3600 * senaryo.adim_saat
    giren_m3 = math.fsum(q * saniye for q in senaryo.giris_m3s)
    cikan_m3 = math.fsum(q * saniye for q in turbin + savak)
    if baypas:
        cikan_m3 += math.fsum(q * saniye for q in senaryo.can_suyu_m3s)
    artik = (v - rezervuar.baslangic_hm3) * 1e6 - (giren_m3 - cikan_m3)

    return Sonuc(
        turbin_m3s=turbin,
        savak_m3s=savak,
        hacim_hm3=tuple(hacim),
        guc_mw=tuple(guc),
        gelir_adim_tl=tuple(gelir),
        enerji_mwh=math.fsum(p * senaryo.adim_saat for p in guc),
        gelir_tl=math.fsum(gelir),
        savak_hm3=math.fsum(savak) * senaryo.hm3_carpani,
        hacim_artigi_m3=artik,
        ihlaller=tuple(ihlaller),
    )


def duz_plan(senaryo: Senaryo) -> tuple[list[float], list[float]]:
    """Fiyata bakmayan plan: gelen suyu bekletmeden türbinler, fazlasını savaklar."""
    can_suyu_ayri = senaryo.santral.can_suyu_yolu == "baypas"
    turbin, savak = [], []
    for giris, can_suyu in zip(senaryo.giris_m3s, senaryo.can_suyu_m3s, strict=True):
        su = max(0.0, giris - can_suyu) if can_suyu_ayri else max(giris, can_suyu)
        turbin.append(min(su, senaryo.santral.turbin_maks_m3s))
        savak.append(su - turbin[-1])
    return turbin, savak


def duz_isletme(senaryo: Senaryo) -> Sonuc:
    return simule_et(senaryo, *duz_plan(senaryo))
