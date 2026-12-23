"""Risk, sediment, geçmiş yıllar ve kar erimesi: beklenen değerler elle veya ayrı yoldan."""

from datetime import date, timedelta

import numpy as np
import pytest

from hesplan import fizibilite, isletme, risk
from hesplan.denetim import SenaryoHatasi
from hesplan.ekonomi import Proje, degerlendir_npv
from hesplan.uygulama import cevrim_ici


def girdi(**ek):
    return {
        "santral": {"net_dusu_m": 100, "verim": 0.9, "turbin_maks_m3s": 10},
        "rezervuar": {"min_hm3": 1, "maks_hm3": 2},
        "akis_m3s": [10] * 12,
        "can_suyu_orani": 0,
        "ortalama_fiyat_tl_mwh": 2000,
        "gerceklesme_orani": 1,
        "kur_tl_usd": 50,
        **ek,
    }


@pytest.mark.parametrize("gelir, amortisman", [(500.0, None), (120.0, 10), (60.0, 20)])
def test_npv_dizisi_ekonomi_moduluyle_ayni(gelir, amortisman):
    p = Proje("d", (300.0, 700.0), 15, 1.0, gelir, 0.08, 40.0, amortisman_yil=amortisman)
    d = risk.npv_dizisi(p, np.array([1000.0]), np.array([40.0]), np.full((1, 15), gelir))
    assert d[0] == pytest.approx(degerlendir_npv(p), rel=1e-9)


def test_belirsizlik_yoksa_tek_npv():
    g = girdi(yil_katlari=[1.0] * 12, belirsizlik={"akis": 0, "fiyat": 0, "yatirim": 0})
    r, f = risk.risk(g), fizibilite.fizibilite(g)
    for ad in ("npv_p10_tl", "npv_p50_tl", "npv_p90_tl"):
        assert r[ad] == pytest.approx(f["ekonomi"]["npv_tl"], rel=1e-9)
    assert r["enerji_p90_mwh"] == pytest.approx(8.829 * 8760, rel=1e-6)


def test_kurak_ve_sulu_yil_uretimi():
    # Sabit akışta türbin 10 m3/s: yarım akış yarım üretim, iki kat akış yine tam üretim
    r = risk.risk(girdi(yil_katlari=[0.6] * 5 + [1.0] * 5 + [2.2] * 5))
    tam = 8.829 * 8760
    assert r["enerji_mwh"][::5] == pytest.approx([0.6 * tam, tam, tam], rel=1e-4)
    assert r["enerji_p90_mwh"] == pytest.approx(0.6 * tam, rel=1e-4)
    assert r["npv_p90_tl"] < r["npv_p50_tl"] < r["npv_p10_tl"]
    assert sum(r["npv_pay"]) == pytest.approx(0.99, abs=0.003)


def test_varsayilan_yillar():
    k = risk.varsayilan_katlar()
    assert np.mean(k) == pytest.approx(1)
    assert 0.2 < np.std(k) < 0.26


def test_golun_dolmasi():
    # Hacim / akış = 31,536 / 31,536 = 1: tutma 1 / 1,032 = 0,969
    g = {"maks_hm3": 31.536, "ortalama_akis_m3s": 1, "sediment_t_km2_yil": 220, "alan_km2": 1000}
    r = risk.dolma(g)
    assert r["tutma"] == pytest.approx(0.96899, abs=1e-5)
    # İlk yıl 220 x 1000 x 0,969 / 1,1 = 193.798 m3
    assert r["hacim_hm3"][0] - r["hacim_hm3"][1] == pytest.approx(0.193798, abs=1e-6)
    assert 81 <= r["yari_yil"] <= 84  # 15,768 / 0,1938 = 81,4; tutma azaldıkça biraz uzar
    assert risk.dolma(g | {"sediment_t_km2_yil": 0})["yari_yil"] is None


def test_gecmis_yillar():
    p, s, g = {}, {}, date(2001, 1, 1)
    while g.year <= 2012:
        ad = g.strftime("%Y%m%d")
        p[ad], s[ad] = (3.0 if g.year % 2 else 1.5), 10.0
        g += timedelta(days=1)
    p["20010615"] = 44.0
    p["20120301"] = s["20120301"] = -999.0
    r = cevrim_ici.gecmis_coz({"properties": {"parameter": {"PRECTOTCORR": p, "T2M": s}}}, 39)
    assert r["yillar"] == list(range(2001, 2013))
    assert r["en_yagisli_gun_mm"][:2] == [44.0, 1.5]
    assert r["yagis_mm"][1] == pytest.approx(1.5 * 365.25, rel=2e-3)
    assert np.mean(r["katlar"]) == pytest.approx(1)
    assert r["katlar"][2] > 2 * r["katlar"][1]  # buharlaşma yüzünden akış yağıştan çok azalır
    with pytest.raises(SenaryoHatasi, match="on yıllık"):
        cevrim_ici.gecmis_coz({"properties": {"parameter": {"PRECTOTCORR": {}, "T2M": {}}}}, 39)


def test_kar_isininca_erir():
    gunler = [date(2027, 4, 1) + timedelta(days=i) for i in range(6)]
    hava = {
        "tarih": [d.isoformat() for d in gunler],
        "yagis_mm": [10.0, 0, 0, 0, 0, 0],
        "sicaklik": [-2.0, 2.0, 2.0, 2.0, 2.0, 2.0],
    }
    q = isletme.gelen_su([10] * 12, gunler, [60] * 12, hava)
    # Normal gün 2 mm. 1. gün akış yok, sonra 6 mm (3 kat), 4 mm (2 kat), sonra kuru
    a, depo, beklenen = 1 - np.exp(-1 / 3), 1.0, []
    for kat in (0, 3, 2, 0, 0, 0):
        depo += a * (kat - depo)
        beklenen.append(10 * (0.4 + 0.6 * depo))
    assert q == pytest.approx(beklenen)
