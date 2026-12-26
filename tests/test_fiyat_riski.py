"""Beklenen gelirler, en pahalı saatler sıralanarak bulunur (kararlar/0054)."""

import numpy as np
import pytest

from hesplan import fiyat
from hesplan.denetim import SenaryoHatasi
from hesplan.fiyat_riski import _durum, fiyat_riski
from hesplan.uygulama import model

SAAT_SU = 6  # göldeki su tam 6 saatlik tam yüke yeter
MW = 9.81e-3 * 20 * 60 * 0.9


def girdi(**ek):
    hm3 = SAAT_SU * 20 * 0.0036
    return {
        "ad": "Sentetik",
        "gun": 1,
        "baslangic": "2026-07-10",
        "akis_m3s": [0.0] * 12,
        "can_suyu_orani": 0.0,
        "santral": {"net_dusu_m": 60, "verim": 0.9, "turbin_maks_m3s": 20},
        "rezervuar": {"min_hm3": 0, "maks_hm3": 5, "baslangic_hm3": hm3, "son_min_hm3": 0},
        "baslangic_hm3": hm3,
        "son_hacim_hm3": 0.0,
        "dusu_egrisi": None,
        "ptf": fiyat.sentetik_gecmis(),
        "ortalama_fiyat_tl_mwh": None,
        **ek,
    }


def test_gelirler_en_pahali_saatlerin_siralamasiyla_ayni(monkeypatch):
    from hesplan import fiyat_riski as modul

    kayit = {}

    def yakala(*a):
        r = asil(*a)
        kayit["yollar"], kayit["fiyat"] = np.array(a[4]).reshape(-1, 24), np.ravel(r["fiyat"])
        return r

    asil = modul.fiyat_tahmini
    monkeypatch.setattr(modul, "fiyat_tahmini", yakala)
    r = fiyat_riski(girdi(), model.calistir)
    yollar, beklenen = kayit["yollar"], kayit["fiyat"]
    # Planı elle kur: tahminde en pahalı altı saat tam güç
    saat = np.argsort(-beklenen)[:SAAT_SU]
    sabit = MW * yollar[:, saat].sum(1)
    assert r["tahminle_tl"] == pytest.approx(MW * beklenen[saat].sum(), rel=1e-6)
    assert r["gelirler_tl"] == pytest.approx(np.sort(sabit), rel=1e-6)
    assert r["p10_tl"] == pytest.approx(np.quantile(sabit, 0.1), rel=1e-6)
    sec = np.unique(np.linspace(0, len(yollar) - 1, 20).round().astype(int))
    bilen = MW * np.sort(yollar[sec], axis=1)[:, -SAAT_SU:].sum(1)
    assert r["bilen_tl"] == pytest.approx(bilen.mean(), rel=1e-6)
    assert r["kayip_tl"] == pytest.approx((bilen - sabit[sec]).mean(), rel=1e-4)
    pay = (np.argsort(np.argsort(-yollar[sec], axis=1), axis=1) < SAAT_SU).mean(0)
    assert [x["pay"] for x in r["saatler"]] == pytest.approx(pay.tolist(), abs=1e-9)
    assert sum(x["guc_mw"] > 1 for x in r["saatler"]) == SAAT_SU


def test_yollarin_ortalama_hatasi_denemedeki_hatayla_ayni():
    """Yollar, tahminin geçmişte ölçülen hatasını taşır: ortalama sapma, bildirilen hataya eşittir."""
    g, yollar = fiyat.gecmis_kur(fiyat.sentetik_gecmis()), []
    r = fiyat.tahmin_et(g, 3, yollar)
    assert len(yollar) == r["deneme_sayisi"] and yollar[0].shape == (3, 24)
    sapma = np.abs(np.array(yollar) - np.reshape(r["tahmin"], (3, 24))).mean()
    assert sapma == pytest.approx(r["mae"], rel=0.02)  # tavana değen saatler kırpılır


@pytest.mark.parametrize(
    ("planda", "pay", "durum"),
    [
        (True, 0.8, "saglam"),
        (True, 0.5, "bagli"),
        (True, 0.1, "zayif"),
        (False, 0.4, "yedek"),
        (False, 0.3, "bos"),
    ],
)
def test_saatin_durumu(planda, pay, durum):
    assert _durum(planda, pay) == durum


@pytest.mark.parametrize(
    ("ek", "hata"),
    [({"gun": 30}, "1, 3 veya 7"), ({"ptf": None, "ortalama_fiyat_tl_mwh": 2000}, "PTF geçmişi")],
)
def test_hesaplanamayan_durum(ek, hata):
    with pytest.raises(SenaryoHatasi, match=hata):
        fiyat_riski(girdi(**ek), model.calistir)
