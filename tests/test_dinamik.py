"""Santral dinamiği: beklenen değerler hareket ve süreklilik denklemlerinden elle türetildi."""

import math

import numpy as np
import pytest

from hesplan import dinamik as d
from hesplan.senaryo import SenaryoHatasi
from hesplan.su_yolu import su_darbesi


def girdi(tip="pelton", dusu=300.0, debi=8.0, cap=1.6, boy=900.0, unite=2, **dinamik):
    makine = {
        "turbin_tipi": tip,
        "unite_sayisi": unite,
        "boru_capi_m": cap,
        "boru_boyu_m": boy,
    }
    santral = {"net_dusu_m": dusu, "turbin_maks_m3s": debi, "verim": 0.9, "makine": makine}
    return {"santral": santral, "dinamik": dinamik}


def test_takili_vanada_hiz_ustel_olarak_ambalmana_gider():
    # Pelton'da su hıza bağlı değildir: Tm dn/dt = (A - n)/(A - 1), n(0) = 1.
    # Çözüm n = A - (A - 1) exp(-t / (Tm (A - 1)))
    r = d.dinamik(girdi(olay="takili", tm_s=6.0, ambalman=1.8))
    t = np.array(r["saat_s"])
    assert np.array(r["hiz"]) == pytest.approx(1.8 - 0.8 * np.exp(-t / 4.8), abs=0.003)


def test_kapanan_vananin_basinci_su_darbesi_hesabiyla_ayni():
    # Pelton iğnesinin gördüğü boru, hızdan bağımsızdır; sonuç ayrı yazılmış hesapla aynı olmalı
    s = d._Sistem(girdi(olay="yuk_atma", kapanma_s=8.0, saptirici=False))
    kayit = s.coz("yuk_atma", 20, 40)[1]
    y = s.aciklik(1.0)
    beklenen = su_darbesi(s.brut, s.debi, s.cap, s.boy, s.kayip, s.a, 8.0)
    assert y == pytest.approx(1.0, abs=1e-3)
    assert kayit[:, 3].max() / s.brut - 1 == pytest.approx(beklenen["yukselme_orani"], abs=0.01)


def test_saptirici_hizi_dusuk_tutar():
    acik = d.dinamik(girdi(kapanma_s=30.0))["en_yuksek_hiz"]
    kapali = d.dinamik(girdi(kapanma_s=30.0, saptirici=False))["en_yuksek_hiz"]
    # Saptırıcı torku 1,5 s'de doğrusal keser: hız artışı en çok 1,5 / 2 / Tm
    tm = d.dinamik(girdi())["tm_s"]
    assert 0.6 * 0.75 / tm < acik - 1 < 0.75 / tm
    assert kapali > 1.5


def test_kendi_basina_calisan_santral_egim_kadar_sapar():
    r = d.dinamik(
        girdi(
            "francis",
            100,
            20,
            3.0,
            200,
            olay="yuk_degisimi",
            yuk=0.5,
            hedef=0.6,
            droop=0.05,
            tm_s=8.0,
        )
    )
    # Güç dengesi: su = boşta payı + yük (1 - boşta payı), boşta payı 0,08. Kayıp çok küçük.
    fark = (0.6 - 0.5) * (1 - 0.08)
    assert r["kararli"]
    assert r["son_hiz"] == pytest.approx(1 - 0.05 * fark, abs=6e-4)
    assert r["guc"][-1] == pytest.approx(0.6, abs=0.003)
    assert 0.9 < r["en_dusuk_hiz"] < r["son_hiz"]


def test_agir_su_hafif_unite_kararsiz():
    r = d.dinamik(
        girdi("francis", 80, 20, 2.4, 1500, olay="yuk_degisimi", yuk=0.6, hedef=0.7, tm_s=3.0)
    )
    assert r["tw_s"] == pytest.approx(1500 * 20 / (math.pi * 1.2**2) / 9.81 / 74, rel=0.02)
    assert not r["kararli"]


@pytest.mark.parametrize(
    ("tip", "dusu", "debi", "cap", "boy"),
    [("francis", 120, 30, 3.4, 300), ("kaplan", 15, 60, 5.0, 40), ("pelton", 500, 5, 1.2, 1200)],
)
def test_devreye_alma(tip, dusu, debi, cap, boy):
    r = d.dinamik(girdi(tip, dusu, debi, cap, boy, olay="devreye_alma", yuk=0.8))
    assert r["hiz"][0] == 0 and 5 < r["senkron_s"] < 120
    assert r["elektrik"][-1] == pytest.approx(0.8, abs=0.02)
    once = [e for t, e in zip(r["saat_s"], r["elektrik"], strict=True) if t < r["senkron_s"]]
    assert max(once) == 0


def test_kapanma_suresi_taramasi():
    r = d.dinamik(girdi("francis", 120, 30, 3.4, 300, tm_s=9.0))
    sure, basinc, hiz = np.array(r["tarama"]).T
    assert (np.diff(basinc) < 1e-3).all() and (np.diff(hiz) > 0).all()
    assert r["uygun"] and r["uygun"][0] <= r["uygun"][1]
    for t, p, n in zip(sure, basinc, hiz, strict=True):
        assert (p <= 0.3 and n <= 0.5) == (r["uygun"][0] <= t <= r["uygun"][1])
    # Hafif ünitede hiçbir süre yetmez; önerilen atalet yeterli olmalı
    zor = d.dinamik(girdi("francis", 120, 30, 2.8, 400, tm_s=4.0))
    assert zor["uygun"] is None
    yeni = d.dinamik(girdi("francis", 120, 30, 2.8, 400, tm_s=zor["gereken_tm_s"] * 1.01))
    assert yeni["uygun"]


def test_hiz_ucgeni_euler_denklemini_saglar():
    g = girdi("francis", 100, 20, 3.0, 200)
    r = d.turbin_ici(g)
    en_iyi = next(x for x in r["satirlar"] if x["yuk"] == r["en_iyi_yuk"])
    assert en_iyi["cu2"] == pytest.approx(0)
    # Dönmeden çıkan su: u1 cu1 = g H verim (hidrolik verim = toplam / 0,96)
    assert en_iyi["u1"] * en_iyi["cu1"] == pytest.approx(9.81 * r["net_m"] * 0.9 / 0.96, rel=1e-4)
    assert en_iyi["u1"] == pytest.approx(math.pi * r["giris_capi_m"] * r["devir_dk"] / 60)
    assert 3000 / r["devir_dk"] == pytest.approx(r["cift_kutup"])
    bolgeler = {x["yuk"]: x["bolge"] for x in r["satirlar"]}
    assert bolgeler[0.2] == "girdap" and bolgeler[0.45] == "halat"


def test_pelton_cevre_hizi_huzmenin_yarisina_yakin():
    r = d.turbin_ici(girdi())
    x = r["satirlar"][-1]
    assert x["c1"] == pytest.approx(0.97 * math.sqrt(2 * 9.81 * r["net_m"]))
    assert 0.42 < x["u1"] / x["c1"] < 0.52
    # İki huzme, tam debide ünitenin suyunu taşır
    debi = 2 * math.pi * x["huzme_m"] ** 2 / 4 * x["c1"]
    assert debi == pytest.approx(4.0, rel=1e-6)
    assert r["halat_hz"] is None and r["kurulum_m"] is None


def test_turu_olmayan_ve_ozel_turbin():
    g = girdi("ozel", 80, 10, 2.0, 200)
    g["santral"]["makine"]["verim_egrisi"] = [[0.2, 0.5], [0.8, 0.9], [1, 0.88]]
    assert d.turbin_ici(g)["tip"] == "francis"
    g["santral"]["makine"] = None
    assert d.turbin_ici(g)["satirlar"]


@pytest.mark.parametrize(
    ("ek", "mesaj"),
    [
        ({"olay": "yok"}, "Bilinmeyen olay"),
        ({"yuk": 1.4}, "Yük"),
        ({"tm_s": 500}, "Atalet"),
        ({"kapanma_s": 0}, "Kapanma"),
        ({"izin_hiz": 9}, "hız artışı"),
    ],
)
def test_gecersiz_girdiler(ek, mesaj):
    with pytest.raises(SenaryoHatasi, match=mesaj):
        d.dinamik(girdi(**ek))


def test_boru_olmadan_hata():
    g = girdi()
    del g["santral"]["makine"]["boru_capi_m"], g["santral"]["makine"]["boru_boyu_m"]
    with pytest.raises(SenaryoHatasi, match="boru"):
        d.dinamik(g)
