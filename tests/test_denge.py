"""Denge bacası: İTÜ ders notundaki çözülmüş örnekler ve kararlılık sınırı.

Kaynak: https://web.itu.edu.tr/~bulu/hyroelectic_power_files/lecture_notes_11.pdf
"""

import math

import numpy as np
import pytest

from hesplan import denge
from hesplan.senaryo import SenaryoHatasi


def test_surtunmesiz_ornek():
    """L = 10 km, f = 10 m2, V = 2 m/s, F = 100 m2: en yüksek 20,2 m."""
    cap = math.sqrt(40 / math.pi)
    t, z, _ = denge.salinim(20, 0, 500, cap, 10_000, 1e-6, 100, 700)
    assert z.max() == pytest.approx(20.2, rel=2e-3)
    assert t[z.argmax()] == pytest.approx(634 / 4, rel=5e-3)


def test_surtunmeli_ornek():
    """Q = 30, D = 4 m, L = 5 km, n = 0,014, F = 150 m2: kayıp 5,60, tepe 12,1, ilk dip -8,8 m."""
    assert denge.tunel_kaybi(30, 4, 5000, 0.014) == pytest.approx(5.60, abs=0.02)
    _, z, _ = denge.salinim(30, 0, 500, 4, 5000, 0.014, 150, 490)
    assert z.max() == pytest.approx(12.1, abs=0.1)
    assert z[z.argmax() :].min() == pytest.approx(-8.8, abs=0.1)


@pytest.mark.parametrize("kat, soner", [(0.6, False), (1.8, True)])
def test_thoma_kesitinin_altinda_salinim_buyur(kat, soner):
    boy, cap, n, brut, debi = 3000, 4.0, 0.014, 60.0, 25.0
    kayip = denge.tunel_kaybi(debi, cap, boy, n)
    kesit = kat * denge.thoma_kesiti(cap, boy, n, brut - kayip)
    periyot = 2 * math.pi * math.sqrt(boy * kesit / (9.81 * math.pi * 4))
    # %2 yük artışı: küçük salınım kuramı geçerli
    t, z, _ = denge.salinim(0.98 * debi, debi, brut, cap, boy, n, kesit, 10 * periyot)
    genlik = np.abs(z + kayip)
    ilk, son = genlik[t < 2 * periyot].max(), genlik[t > 8 * periyot].max()
    assert (son < 0.7 * ilk) if soner else (son > 1.2 * ilk)


G = {
    "santral": {
        "net_dusu_m": 100,
        "verim": 0.9,
        "turbin_maks_m3s": 20,
        "makine": {
            "turbin_tipi": "francis",
            "unite_sayisi": 2,
            "boru_capi_m": 2.8,
            "boru_boyu_m": 2500,
        },
    },
    "rezervuar": {"min_hm3": 1, "maks_hm3": 2},
    "akis_m3s": [10] * 12,
}


def test_baca_su_darbesini_kucultur():
    r = denge.denge(G | {"denge": {"olay": "acilma"}})
    assert r["darbe"]["bacali"]["yukselme_orani"] < 0.5 * r["darbe"]["bacasiz"]["yukselme_orani"]
    assert r["baca_kesiti_m2"] >= 1.5 * r["thoma_m2"]
    assert r["uclar"]["kapanma"]["en_yuksek_m"] > 0 > r["uclar"]["acilma"]["en_dusuk_m"]
    assert len(r["saat_s"]) == 600


@pytest.mark.parametrize("ek", [{"tunel_boyu_m": 3000}, {"olay": "x"}, {"baca_capi_m": 0.1}])
def test_denge_hatali_girdi(ek):
    with pytest.raises(SenaryoHatasi):
        denge.denge(G | {"denge": ek})
