"""Tarama, hassasiyet ve tohumlu denemeler; beklenen değerler elle hesaplanır."""

import copy

import numpy as np
import pytest

from hesplan import tarama
from hesplan.planlayici import CozumYok
from hesplan.senaryo import SenaryoHatasi
from hesplan.uygulama import model, senaryolar

MW = 9.81 * 50 * 0.9 / 1000  # 1 m3/s'nin gücü


@pytest.fixture
def proje():
    """Gelen 20, can suyu 2 m3/s; türbin 40 m3/s. Fiyat: 6 saat 3000, 8 saat 2000, 10 saat 1000."""
    p = model.yeni_proje()
    del p["santraller"][0]["santral"]["makine"]
    p["santraller"][0]["rezervuar"]["maks_hm3"] = 50  # göl hiçbir denemede sınır olmaz
    p["santraller"][0]["rezervuar"]["baslangic_hm3"] = 25
    return p


# Gün boyunca türbinlenen su (m3/s-saat) = 24 x (20 kat - 2); önce pahalı saatler dolar
@pytest.mark.parametrize(
    ("katlar", "su", "tl"),
    [
        ({}, 432, 240 * 3000 + 192 * 2000),
        ({"akis": 1.5}, 672, 240 * 3000 + 320 * 2000 + 112 * 1000),
        ({"akis": 0.1}, 0, 0),
        ({"fiyat": 1.2}, 432, 1.2 * (240 * 3000 + 192 * 2000)),
        ({"akis": 1.5, "fiyat": 0.5}, 672, 0.5 * (240 * 3000 + 320 * 2000 + 112 * 1000)),
        ({"turbin_maks_m3s": 0.75}, 432, 180 * 3000 + 240 * 2000 + 12 * 1000),
        ({"verim": 0.5}, 432, 0.5 * (240 * 3000 + 192 * 2000)),
        # Ortalama fiyat 44000 / 24; oynaklık sıfırsa her saat bu fiyat
        ({"oynaklik": 0}, 432, 432 * 44000 / 24),
    ],
)
def test_deneme_elle_hesapla_ayni(proje, katlar, su, tl):
    once = copy.deepcopy(proje)
    r = model.deneme(proje, katlar, 0)
    enerji = su * MW * katlar.get("verim", 1)
    assert r["gelir_tl"] == pytest.approx(tl * MW, rel=1e-6, abs=1e-3)
    assert r["enerji_mwh"] == pytest.approx(enerji, rel=1e-6, abs=1e-6)
    assert proje == once


def test_gosterilen_deger(proje):
    assert model.deneme(proje, {"verim": 0.5}, 0)["deger"] == pytest.approx(45)
    assert model.deneme(proje, {"turbin_maks_m3s": 0.75}, 0)["deger"] == pytest.approx(30)
    assert model.deneme(proje, {"akis": 0.8}, 0)["deger"] == 0.8


def test_uygunsuz_deneme_hata_verir(proje):
    with pytest.raises(CozumYok):  # gelen 1, bırakılması gereken 2 m3/s
        model.deneme(proje, {"akis": 0.05}, 0)
    with pytest.raises(SenaryoHatasi):  # verim %100'ü aşar
        model.deneme(proje, {"verim": 1.2}, 0)
    for katlar in ({"akis": -1}, {"yok": 1}, {"start_gideri_tl": 1.1}, {"akis": float("nan")}):
        with pytest.raises(SenaryoHatasi):
            tarama.uygula(proje, katlar)


def test_yalniz_secili_santral_degisir(proje):
    proje["santraller"].append(copy.deepcopy(proje["santraller"][0]))
    yeni = tarama.uygula(proje, {"verim": 0.9, "akis": 2}, 1)
    assert [s["santral"]["verim"] for s in yeni["santraller"]] == [0.9, pytest.approx(0.81)]
    assert [s["giris_m3s"][0] for s in yeni["santraller"]] == [40, 40]
    assert [s["can_suyu_m3s"][0] for s in yeni["santraller"]] == [2, 2]


def test_ornekler_tekrarlanir_ve_dagilima_uyar():
    sapma = {"akis": 0.4, "fiyat": 0.2}
    a = tarama.ornekle(2000, 7, sapma, -0.6)
    assert a == tarama.ornekle(2000, 7, sapma, -0.6)
    assert a[:50] == tarama.ornekle(50, 7, sapma, -0.6)
    assert a[:50] != tarama.ornekle(50, 8, sapma, -0.6)
    x = np.array([[k["akis"], k["fiyat"]] for k in a])
    # 2000 denemede standart hata: ortalamada en çok 0,4 / 44,7 = 0,009; sınırlar 4 katı
    assert x.mean(axis=0) == pytest.approx([1, 1], abs=0.036)
    assert x.std(axis=0) == pytest.approx([0.4, 0.2], rel=0.12)
    assert np.corrcoef(np.log(x).T)[0, 1] == pytest.approx(-0.6, abs=0.06)


def test_ornek_sinir_durumlari():
    assert all(k == {"akis": 1, "fiyat": 1} for k in tarama.ornekle(10, 0, SIFIR, 0.5))
    x = tarama.ornekle(20, 3, {"akis": 0.3, "fiyat": 0.3}, 1)
    assert all(k["akis"] == pytest.approx(k["fiyat"]) for k in x)
    for adet, tohum, sapma, r in (
        (9, 1, SIFIR, 0),
        (2001, 1, SIFIR, 0),
        (10, -1, SIFIR, 0),
        (10, 1.5, SIFIR, 0),
        (10, 1, SIFIR | {"akis": 2.1}, 0),
        (10, 1, SIFIR, 1.01),
    ):
        with pytest.raises(SenaryoHatasi):
            tarama.ornekle(adet, tohum, sapma, r)


SIFIR = {"akis": 0, "fiyat": 0}


def test_dagilim():
    # 1..11: ortalama 6, örneklem varyansı 110 / 10 = 11, standart hata sqrt(11 / 11) = 1
    d = tarama.dagilim(list(range(11, 0, -1)))
    assert (d["ortalama"], d["p90"], d["p50"], d["p10"]) == pytest.approx((6, 2, 6, 10))
    assert (d["sapma"], d["ortalama_hatasi"]) == pytest.approx((11**0.5, 1))
    assert sum(d["sayi"]) == d["adet"] == 11 and len(d["sinir"]) == len(d["sayi"]) + 1
    assert tarama.dagilim([5, 5])["sayi"] == [2]
    with pytest.raises(SenaryoHatasi):
        tarama.dagilim([1])


def test_deneme_kunyesi_temel_modele_baglidir(proje):
    a = senaryolar.deneme_kunyesi(proje)
    baska = copy.deepcopy(proje)
    baska["santraller"][0]["giris_m3s"][5] += 0.1
    assert a["model"] == senaryolar.deneme_kunyesi(copy.deepcopy(proje))["model"]
    assert a["model"] != senaryolar.deneme_kunyesi(baska)["model"]
    assert np.__version__ in a["uretec"]


def test_log_korelasyon_katsayi_korelasyonundan_ayrilir():
    # Yazılan 0,5 logaritmalar arasındadır; CV %200 iken katsayıların kendi korelasyonu
    # (e^(0,5 ln 5) - 1) / 4 = 0,309 olur
    k = np.array([list(x.values()) for x in tarama.ornekle(2000, 3, {"akis": 2, "fiyat": 2}, 0.5)])
    assert np.corrcoef(np.log(k).T)[0, 1] == pytest.approx(0.5, abs=0.04)
