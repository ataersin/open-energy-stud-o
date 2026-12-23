import math

import pytest
from test_fizibilite import girdi

from hesplan import ekonomi, fizibilite, govde
from hesplan.denetim import SenaryoHatasi

SADE = govde.VARSAYILAN | {
    "beton_kn_m3": 24.0,
    "dren_etkisi": 0.0,
    "temel_kohezyon_kpa": 0.0,
    "tepe_payi_m": 0.0,
}


def test_dikdortgen_kesit_elle_hesap():
    # 10 m yüksek, 10 m geniş blok, su tepede. Ağırlık 2400 kN; itki 9,81x100/2 = 490,5 kN;
    # üçgen kaldırma 9,81x10x10/2 = 490,5 kN, kolu mansap ucundan 20/3 m
    r = govde.beton(10, 10, 10, "olagan", SADE)
    assert r["agirlik_kn"] == pytest.approx(2400)
    assert r["yatay_kn"] == pytest.approx(490.5)
    assert r["kaldirma_kn"] == pytest.approx(490.5)
    assert r["kayma"] == pytest.approx((2400 - 490.5) / 490.5)  # sürtünme açısı 45 derece
    kol = (2400 * 5 - 490.5 * 20 / 3 - 490.5 * 10 / 3) / 1909.5
    assert r["bileske_orani"] == pytest.approx(kol / 10)
    assert r["gerilme_kpa"] == pytest.approx(190.95 * (1 + 6 * (5 - kol) / 10))
    assert r["devrilme"] == pytest.approx(12000 / (490.5 * 10))


def test_ucgen_barajin_klasik_tabani():
    # Klasik sonuç: tam kaldırmalı üçgen kesitte taban = h / sqrt(s - 1) iken bileşke orta üçte
    # birin tam ucundadır (s: betonun suya göre yoğunluğu)
    h, s = 40.0, 24 / 9.81
    taban = h / math.sqrt(s - 1)
    r = govde.beton(h, 1e-9, taban, "olagan", SADE)
    assert r["bileske_orani"] == pytest.approx(1 / 3, abs=1e-6)
    assert r["catlak_orani"] == pytest.approx(0, abs=1e-5)


def test_deprem_yukleri():
    a = SADE | {"deprem_katsayisi": 0.2}
    r0, r = (govde.beton(30, 5, 25, d, a) for d in ("olagan", "deprem"))
    # Westergaard: 7/12 x k x 9,81 x h²; gövde: k x ağırlık
    ek = 7 / 12 * 0.2 * 9.81 * 900 + 0.2 * r0["agirlik_kn"]
    assert r["yatay_kn"] - r0["yatay_kn"] == pytest.approx(ek)


def test_gereken_taban_guvenli_ve_en_kucuk():
    g = {"yukseklik_m": 60, "temel_kohezyon_kpa": 100}
    r = govde.hesapla(g)
    oran = r["gereken_oran"]
    assert govde.hesapla(g | {"taban_orani": oran})["guvenli"]
    assert not govde.hesapla(g | {"taban_orani": oran - 0.02})["guvenli"]
    # Kötü zemin daha geniş taban ister
    assert govde.hesapla(g | {"temel_surtunme_derece": 38})["gereken_oran"] > oran


def test_dalga_usda_ornegi():
    # USDA WDEN-V01-I2, 1. örnek: 76 ft/s, 10.560 ft, derinlik 10 ft, yüz 3:1
    # Dalga 3,2 ft, tırmanma 2,9 ft; su üstünde 63 mil/saat rüzgârla yığma 0,6 ft
    ayak = 0.3048
    h, boy = govde.dalga(76 * ayak, 10_560 * ayak)
    assert h / ayak == pytest.approx(3.2, abs=0.05)
    assert govde.tirmanma(h, boy, 3) / ayak == pytest.approx(2.9, abs=0.05)
    assert govde.kabarma(63 * 0.44704, 10_560 * ayak, 10 * ayak) / ayak == pytest.approx(
        0.6, abs=0.05
    )


def test_dolgu_sevi():
    # Depremsiz: tan(phi) x yatay / düşey
    assert govde.sev_guvenligi(1.6, 40) == pytest.approx(1.6 * math.tan(math.radians(40)))
    # Depremde şev açısı + atan(k) kadar dikleşmiş gibi davranır
    aci = math.atan(1 / 2) + math.atan(0.15)
    beklenen = math.tan(math.radians(38)) / math.tan(aci)
    assert govde.sev_guvenligi(2, 38, 0.15) == pytest.approx(beklenen)
    r = govde.hesapla({"yukseklik_m": 50, "tip": "dolgu"})
    yeni = {f"{y}_egimi": e for y, e in r["gereken"].items()}
    assert govde.hesapla({"yukseklik_m": 50, "tip": "dolgu"} | yeni)["guvenli"]


def test_taban_orani_maliyete_girer():
    # Beton: b x (oran/2 x h²/3 + 3h)
    assert fizibilite.govde_hacmi_m3("beton", 30, 100, 1.0) == pytest.approx(100 * (150 + 90))
    assert fizibilite.govde_hacmi_m3("beton", 30, 100) == pytest.approx(100 * (120 + 90))


def test_hatali_girdi():
    for g in ({"yukseklik_m": 0}, {"yukseklik_m": 50, "deprem_katsayisi": 2}):
        with pytest.raises(SenaryoHatasi):
            govde.hesapla(g)


def test_karlilik_vergisiz_elle_hesap():
    # 1000 TL yatırım, 2 yıl, yılda 10 MWh x 80 TL, gider 100 TL, iskonto %10
    p = ekonomi.Proje("x", (1000.0,), 2, 10.0, 80.0, 0.1, 100.0)
    k = ekonomi.karlilik(p)
    yillik = 1000 / (1 / 1.1 + 1 / 1.21)  # yatırımın yıllık karşılığı: 576,19
    assert k["basabas"]["fiyat_tl_mwh"] == pytest.approx((yillik + 100) / 10)
    assert k["basabas"]["yatirim_kati"] == pytest.approx(700 / yillik)
    assert k["basabas"]["uretim_kati"] == pytest.approx((yillik + 100) / 800)
    assert k["mwh_tl"] == pytest.approx(
        {"satis": 80, "isletme": 10, "yatirim": yillik / 10, "vergi": 0, "kar": 70 - yillik / 10}
    )
    assert k["yillik_es_kar_tl"] == pytest.approx(700 - yillik)


def test_kuyruksuyu_yukselmesi_dusuden_duser():
    g = girdi()
    g["santral"] = g["santral"] | {"turbin_maks_m3s": 25.0}
    once = fizibilite.fizibilite(g)
    d = {"genislik_m": 12.0, "egim": 0.004, "manning": 0.035}
    r = fizibilite.fizibilite(g | {"dere": d})

    def derinlik(q):  # Manning, ikiye bölerek
        a, b = 0.0, 50.0
        for _ in range(80):
            y = (a + b) / 2
            hiz = (12 * y / (12 + 2 * y)) ** (2 / 3) * math.sqrt(0.004) / 0.035
            a, b = (y, b) if 12 * y * hiz < q else (a, y)
        return a

    ort = float(fizibilite.ay_serisi(g["akis_m3s"]).mean())
    fark = max(0, derinlik(g["santral"]["turbin_maks_m3s"]) - derinlik(ort))
    assert fark > 0
    assert r["kuyruk_yukselmesi_m"] == pytest.approx(fark, abs=0.02)
    assert once["net_dusu_m"] - r["net_dusu_m"] == pytest.approx(fark, abs=0.02)
    assert r["enerji_mwh"] < once["enerji_mwh"]
