"""Beklenen değerler elle veya taşkın kodunu kullanmayan ayrı bir sayısal çözümle bulunur."""

import math

import numpy as np
import pytest
from scipy.integrate import solve_ivp

from hesplan import taskin as t
from hesplan.denetim import SenaryoHatasi


def girdi(**ek):
    return {
        "alan_km2": 100,
        "cn": 75,
        "boy_km": 20,
        "egim": 0.02,
        "taban_m3s": 5,
        "savak_genisligi_m": 20,
        "tepe_payi_m": 4,
        "hava_payi_m": 1,
        "tekerrur": 100,
        "gol_egrisi": [[0, 0], [5, 15], [20, 30]],
        "dolu_hm3": 20,
        "yagis_100_mm": 100,
        **ek,
    }


def test_akisa_gecen_yagis_elle():
    # S = 25400/75 - 254 = 84,667; Ia = 16,933; (100 - 16,933)^2 / (100 - 16,933 + 84,667) = 41,137
    assert t.akisa_gecen([100.0, 10.0], 75) == pytest.approx([41.137, 0], abs=2e-3)


def test_yagis_dagilimi_scs_tip_iki_tablosu():
    # SCS Tip II tablosu: 6. saat 0,080; 11. saat 0,235; 18. saat 0,921; 24. saat 1
    assert t.yagis_birikimi(np.array([0, 6, 11, 18, 24.0])) == pytest.approx(
        [0, 0.080, 0.235, 0.921, 1], abs=0.003
    )


def test_hidrograf_hacmi_ve_tepesi():
    saat, q = t.hidrograf(100, 100, 75, 5.0, 0)
    dt = saat[1]
    # 41,137 mm x 100 km2 = 4,1137 hm3
    assert q.sum() * dt * 3600 / 1e6 == pytest.approx(4.1137, rel=1e-3)
    # Kısa yağışta tepe SCS formülüne iner: 0,208 A R / Tp; Tp = dt/2 + 0,6 tc
    tek = np.convolve([1.0], np.interp(np.arange(0, 16, dt) / (dt / 2 + 3), t.BIRIM_T, t.BIRIM_Q))
    tek *= 100 / 3.6 / (tek.sum() * dt)
    assert tek.max() == pytest.approx(0.208 * 100 / (dt / 2 + 3), rel=0.02)


def test_goldeki_oteleme_diferansiyel_denklemle_ayni():
    saat, gelen = t.hidrograf(120, 100, 80, 4.0, 5)
    egri = [[0, 0], [5, 15], [20, 30]]
    q, h = t.otele(saat, gelen, t.Gol(egri, 20), 15)
    alan = 1e6  # son dilim: 15 hm3 / 15 m = 1 km2

    def turev(x, y):
        giren = np.interp(x, saat * 3600, gelen)
        return [(giren - 2.0 * 15 * max(y[0], 0) ** 1.5) / alan]

    c = solve_ivp(turev, (0, saat[-1] * 3600), [0.0], t_eval=saat * 3600, rtol=1e-8, max_step=300)
    assert h == pytest.approx(c.y[0], abs=0.01)
    assert q.max() < gelen.max()


def test_gumbel_yagisi_elle():
    # Ortalama 40, sapma 10: ölçek 7,797; konum 35,5; 100 yıl: 35,5 + 7,797 x 4,6001 = 71,37 mm
    x = [40 - 10 * math.sqrt(9 / 10)] * 5 + [40 + 10 * math.sqrt(9 / 10)] * 5
    r = t.deneme(girdi(yillik_yagis_mm=x, yagis_carpani=2))
    assert r["secili"]["yagis_mm"] == pytest.approx(2 * 1.13 * 71.37, rel=1e-3)


def test_gereken_genislik_payi_tam_kullanir():
    r = t.deneme(girdi(savak_genisligi_m=2))
    s = r["secili"]
    assert s["yagis_mm"] == pytest.approx(100)
    assert s["genislik_m"] > 2 and s["yukselme_m"] > 3
    yeni = t.deneme(girdi(savak_genisligi_m=s["genislik_m"]))["secili"]
    assert yeni["yukselme_m"] == pytest.approx(3, abs=0.03) and yeni["yukselme_m"] <= 3
    assert [x["gelen_m3s"] for x in r["ozet"]] == sorted(x["gelen_m3s"] for x in r["ozet"])


def test_hatali_girdi():
    with pytest.raises(SenaryoHatasi, match="Eğri numarası"):
        t.deneme(girdi(cn=120))
    with pytest.raises(SenaryoHatasi, match="Hava payı"):
        t.deneme(girdi(hava_payi_m=4))


def test_hic_emmeyen_arazide_yagisin_hepsi_akar():
    """CN = 100: 100 km2'ye düşen 100 mm yağış 10 hm3'tür; taban akışı sıfır."""
    assert t.akisa_gecen([0, 25, 100], 100).tolist() == [0, 25, 100]
    assert t.deneme(girdi(cn=100, taban_m3s=0))["gelen_hm3"] == pytest.approx(10, rel=0.005)
