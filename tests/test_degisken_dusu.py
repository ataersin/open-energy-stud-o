"""Düşü göl seviyesiyle değişirken plan. Beklenen değerler ayrı çözücüden ve elle hesaptan gelir."""

from dataclasses import replace
from datetime import datetime

import numpy as np
import pytest

from hesplan import isletme
from hesplan.degisken_dusu import gercek_sonuc, planla_degisken
from hesplan.planlayici import planla
from hesplan.senaryo import Rezervuar, Santral, Senaryo, SenaryoHatasi
from hesplan.simulator import simule_et
from hesplan.uygulama import model


def senaryo(fiyat, giris=10.0, saat=3.0, rez=(1, 5, 3)):
    n = len(fiyat)
    bas = datetime.fromisoformat("2027-01-01T00:00+03:00")
    santral, rezervuar = Santral(40, 0.9, 30), Rezervuar(*rez)
    return Senaryo("d", bas, saat, santral, rezervuar, [giris] * n, [0.0] * n, fiyat)


EGRI = [[1, 20], [3, 40], [5, 60]]  # her hm3 10 m


def test_guc_adim_ortasindaki_seviyeden():
    """Elle: 10 m3/s giren, 0 çıkan 1. adımda hacim 3 -> 3,108. 2. adımda 30 m3/s çıkar,
    hacim 2,892 olur; ortalama 3,0, düşü 40 m, güç 9,81 x 30 x 40 x 0,9 / 1000 = 10,5948 MW."""
    s = senaryo([1000.0, 2000.0])
    r = gercek_sonuc(s, simule_et(s, [0, 30], [0, 0]), EGRI)
    assert r.guc_mw == pytest.approx([0, 10.5948])
    assert r.gelir_tl == pytest.approx(10.5948 * 3 * 2000)
    # Göl bir metre daha dolu başlarsa güç düşüyle orantılı artar
    s2 = replace(s, rezervuar=Rezervuar(1, 5, 3.1, son_min_hm3=1))
    r2 = gercek_sonuc(s2, simule_et(s2, [0, 30], [0, 0]), EGRI)
    assert r2.guc_mw[1] == pytest.approx(10.5948 * 41 / 40)


def dinamik_programlama(s, egri, n=2001):
    """Hacim ızgarasında en yüksek gelir; planlayıcıdan bağımsız."""
    rez, k = s.rezervuar, 0.0036 * s.adim_saat
    v = np.linspace(rez.min_hm3, rez.maks_hm3, n)
    dusu = np.interp((v[:, None] + v[None, :]) / 2, *np.transpose(egri))
    deger = np.where(v >= rez.baslangic_hm3 - 1e-9, 0.0, -np.inf)
    for t in reversed(range(len(s.fiyat_tl_mwh))):
        cikan = s.giris_m3s[t] + (v[:, None] - v[None, :]) / k
        mw = 9.81 * np.minimum(cikan, s.santral.turbin_maks_m3s) * dusu * 0.9 / 1000
        kazanc = s.fiyat_tl_mwh[t] * mw * s.adim_saat + deger
        deger = np.where(cikan >= -1e-9, kazanc, -np.inf).max(axis=1)
    return float(np.interp(rez.baslangic_hm3, v, deger))


@pytest.mark.parametrize("tohum", [1, 2, 3])
def test_bagimsiz_cozucuye_yakin(tohum):
    fiyat = np.random.default_rng(tohum).uniform(500, 3500, 24).tolist()
    s = senaryo(fiyat)
    plan, sabit = planla_degisken(s, EGRI, planla)
    en_iyi = dinamik_programlama(s, EGRI)
    assert plan.gelir_tl >= 0.99 * en_iyi
    assert plan.gelir_tl >= sabit.gelir_tl
    assert plan.son_hacim_hm3 >= 3 - 1e-6
    assert min(plan.hacim_hm3) >= 1 - 1e-6 and max(plan.hacim_hm3) <= 5 + 1e-6


def test_takvimde_duz_egri_sabit_dusuyle_ayni():
    g = {
        "gun": 1,
        "baslangic": "2027-04-01",
        "akis_m3s": [10] * 12,
        "santral": {"net_dusu_m": 100, "verim": 0.9, "turbin_maks_m3s": 20},
        "rezervuar": {"min_hm3": 1, "maks_hm3": 5},
        "baslangic_hm3": 3,
        "ortalama_fiyat_tl_mwh": 2000,
    }
    sabit = isletme.takvim(g, model.calistir)["sonuc"]
    duz = isletme.takvim(g | {"dusu_egrisi": [[1, 100], [5, 100]]}, model.calistir)["sonuc"]
    assert duz["ozet"]["gelir_tl"] == pytest.approx(sabit["ozet"]["gelir_tl"], rel=1e-6)
    egimli = isletme.takvim(g | {"dusu_egrisi": [[1, 80], [5, 120]]}, model.calistir)
    s = egimli["sonuc"]["santraller"][0]
    assert sum(x["gelir_tl"] for x in egimli["gunler"]) == pytest.approx(
        egimli["sonuc"]["ozet"]["gelir_tl"], rel=1e-5
    )
    assert min(s["dusu"]) >= 80 and max(s["dusu"]) <= 120


def test_hatali_egri():
    with pytest.raises(SenaryoHatasi, match="azalmamalı"):
        planla_degisken(senaryo([1000.0] * 4), [[1, 60], [5, 20]], planla)
