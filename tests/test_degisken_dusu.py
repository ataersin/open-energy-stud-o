"""Düşü göl seviyesiyle değişirken plan. Beklenen değerler ayrı çözücüden ve elle hesaptan gelir."""

from dataclasses import replace
from datetime import datetime

import numpy as np
import pytest

from hesplan import isletme
from hesplan.kaskat import Baglanti, Kaskat
from hesplan.planlayici import planla, planla_kaskat
from hesplan.senaryo import Rezervuar, Santral, Senaryo, SenaryoHatasi
from hesplan.simulator import simule_et
from hesplan.uygulama import model

EGRI = [[1, 20], [3, 40], [5, 60]]  # her hm3 10 m


def senaryo(fiyat, giris=10.0, saat=3.0, rez=(1, 5, 3), egri=EGRI):
    n = len(fiyat)
    bas = datetime.fromisoformat("2027-01-01T00:00+03:00")
    santral, rezervuar = Santral(40, 0.9, 30), Rezervuar(*rez, dusu_egrisi=egri)
    return Senaryo("d", bas, saat, santral, rezervuar, [giris] * n, [0.0] * n, fiyat)


def test_guc_adim_ortasindaki_seviyeden():
    """Elle: 10 m3/s giren, 0 çıkan 1. adımda hacim 3 -> 3,108. 2. adımda 30 m3/s çıkar,
    hacim 2,892 olur; ortalama 3,0, düşü 40 m, güç 9,81 x 30 x 40 x 0,9 / 1000 = 10,5948 MW."""
    s = senaryo([1000.0, 2000.0])
    r = simule_et(s, [0, 30], [0, 0])
    assert r.guc_mw == pytest.approx([0, 10.5948])
    assert r.gelir_tl == pytest.approx(10.5948 * 3 * 2000)
    # Göl 0,1 hm3 (1 m) daha dolu başlarsa güç düşüyle orantılı artar; anma gücünü geçemez.
    # 20 m3/s ile 2. adımın ortasında hacim 3,154, düşü 41,54 m
    s2 = replace(s, rezervuar=replace(s.rezervuar, baslangic_hm3=3.1))
    r2 = simule_et(s2, [0, 20], [0, 0])
    assert r2.guc_mw[1] == pytest.approx(9.81 * 20 * 41.54 * 0.9 / 1000)
    assert simule_et(s2, [0, 30], [0, 0]).guc_mw[1] == pytest.approx(10.5948)


def dinamik_programlama(s, egri, n=2001):
    """Hacim ızgarasında en yüksek gelir; planlayıcıdan bağımsız."""
    rez, k = s.rezervuar, 0.0036 * s.adim_saat
    v = np.linspace(rez.min_hm3, rez.maks_hm3, n)
    dusu = np.interp((v[:, None] + v[None, :]) / 2, *np.transpose(egri))
    deger = np.where(v >= rez.baslangic_hm3 - 1e-9, 0.0, -np.inf)
    for t in reversed(range(len(s.fiyat_tl_mwh))):
        cikan = s.giris_m3s[t] + (v[:, None] - v[None, :]) / k
        mw = 9.81 * np.minimum(cikan, s.santral.turbin_maks_m3s) * dusu * 0.9 / 1000
        mw = np.minimum(mw, 10.5948)  # anma gücü
        kazanc = s.fiyat_tl_mwh[t] * mw * s.adim_saat + deger
        deger = np.where(cikan >= -1e-9, kazanc, -np.inf).max(axis=1)
    return float(np.interp(rez.baslangic_hm3, v, deger))


@pytest.mark.parametrize("tohum", [1, 2, 3])
def test_bagimsiz_cozucuye_yakin(tohum):
    fiyat = np.random.default_rng(tohum).uniform(500, 3500, 24).tolist()
    s = senaryo(fiyat)
    plan = planla(s)
    sabit = planla_kaskat(Kaskat("d", (s,))).sabit_dusu_plani_tl
    en_iyi = dinamik_programlama(s, EGRI)
    assert plan.gelir_tl >= 0.99 * en_iyi
    assert plan.gelir_tl >= sabit
    assert plan.son_hacim_hm3 >= 3 - 1e-6
    assert min(plan.hacim_hm3) >= 1 - 1e-6 and max(plan.hacim_hm3) <= 5 + 1e-6


@pytest.mark.parametrize("k", [4, 5, 9])
def test_yol_donemden_uzunsa_yalniz_onceki_su_gelir(k):
    """4 adımlık dönem, k adımlık yol: alta yalnız geçmişin ilk dört debisi ulaşır."""
    s = senaryo([1000.0, 3000.0, 500.0, 2000.0], saat=1.0)
    gecmis = tuple(float(x) for x in range(1, k + 1))
    yollar = (Baglanti(k, gecmis, 0, 2), Baglanti(1, (6.0,), 1, 2))
    kollar = tuple(replace(s, ad=ad) for ad in "ABC")
    r = planla_kaskat(Kaskat("k", kollar, yollar))
    b = r.santraller[1]
    kisa = [6.0] + [x + y for x, y in zip(b.turbin_m3s[:3], b.savak_m3s[:3], strict=True)]
    assert r.ustten_gelen_m3s[2] == pytest.approx([x + y for x, y in zip((1, 2, 3, 4), kisa)])
    a = r.santraller[0]
    yolda = sum(gecmis[4:]) + sum(a.turbin_m3s) + sum(a.savak_m3s)
    assert r.yolda_son_hm3[0] == pytest.approx(0.0036 * yolda)
    assert r.hacim_artigi_m3 == pytest.approx(0, abs=1e-3)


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
        senaryo([1000.0] * 4, egri=[[1, 60], [5, 20]])


@pytest.mark.parametrize("tohum", [1, 2])
def test_kaskatta_bagimsiz_cozucuye_yakin(tohum):
    """İki göl: üstte ve altta düşü seviyeyle değişir. İki boyutlu hacim ızgarasında ayrı çözüm."""
    fiyat = np.random.default_rng(tohum).uniform(500, 3500, 8)
    ust = senaryo(fiyat.tolist(), 12.0, 6.0)
    alt = replace(senaryo(fiyat.tolist(), 3.0, 6.0), ad="alt")
    plan = planla_kaskat(Kaskat("k", (ust, alt), (Baglanti(0, ()),)))
    v = np.linspace(1, 5, 33)
    k = 0.0036 * 6
    deger = np.where((v[:, None] >= 3 - 1e-9) & (v[None, :] >= 3 - 1e-9), 0.0, -np.inf)
    dusu = np.interp((v[:, None] + v[None, :]) / 2, *np.transpose(EGRI))

    def guc(q):  # q'nun son iki ekseni: baştaki ve sondaki hacim
        return np.minimum(9.81 * np.minimum(q, 30) * dusu * 0.9 / 1000, 10.5948)

    q1 = 12 + (v[:, None] - v[None, :]) / k
    g1 = np.where(q1 >= -1e-9, guc(q1), -np.inf)
    for p in fiyat[::-1]:
        q2 = 3 + q1[:, :, None, None] + (v[:, None] - v[None, :]) / k
        g2 = np.where(q2 >= -1e-9, guc(q2), -np.inf)
        kazanc = 6 * p * (g1[:, :, None, None] + g2) + deger[None, :, None, :]
        deger = kazanc.max(axis=(1, 3))
    en_iyi = deger[16, 16]  # 3 hm3, 3 hm3
    assert plan.gelir_tl >= 0.985 * en_iyi
    assert plan.gelir_tl >= plan.sabit_dusu_plani_tl
