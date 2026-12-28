"""Beklenen değerler kapalı formülle veya elle hesaplanmıştır."""

import math

import numpy as np
import pytest
from scipy.optimize import brentq

from hesplan.ekonomi import (
    Proje,
    _irr_kokleri,
    degerlendir,
    duyarlilik,
    geri_odeme,
    irr,
    nakit_akisi,
    npv,
)
from hesplan.senaryo import SenaryoHatasi


def proje(**degisen):
    temel = {
        "ad": "Deneme",
        "yatirim_tl": (1000,),
        "omur_yil": 2,
        "yillik_enerji_mwh": 10,
        "ortalama_fiyat_tl_mwh": 70,
        "iskonto_orani": 0.10,
        "sabit_gider_tl_yil": 50,
    }
    return Proje(**temel | degisen)


def net(p):
    return [y.net_tl for y in nakit_akisi(p)]


def test_sifir_iskontoda_npv_akislarin_toplamidir():
    # 2 x (700 - 50) - 1000
    assert degerlendir(proje(iskonto_orani=0)).npv_tl == pytest.approx(300)


def test_npv_ve_lcoe_elle():
    s = degerlendir(proje())
    assert s.npv_tl == pytest.approx(-1000 + 650 / 1.1 + 650 / 1.21)
    # (1000 + 50/1,1 + 50/1,21) / (10/1,1 + 10/1,21) = 1086,777 / 17,355
    assert s.lcoe_tl_mwh == pytest.approx(62.6190, abs=1e-4)


def test_fiyat_lcoe_olunca_npv_sifir():
    lcoe = degerlendir(proje()).lcoe_tl_mwh
    assert degerlendir(proje(ortalama_fiyat_tl_mwh=lcoe)).npv_tl == pytest.approx(0, abs=1e-9)


def test_irr_ikinci_derece_denklem():
    # 60x + 60x² = 100, x = 1/(1+IRR)
    x = (-1 + math.sqrt(1 + 400 / 60)) / 2
    assert irr([-100, 60, 60])[0] == pytest.approx(1 / x - 1, abs=1e-10)


def test_irr_uc_durumlar():
    assert irr([-100, 50])[0] == pytest.approx(-0.5)
    assert irr([-100, 0, 0])[0] is None
    # -100 + 230x - 132x² = 0: x = 1/1,1 ve 1/1,2
    oran, notu = irr([-100, 230, -132])
    assert oran is None
    assert "%10,0" in notu and "%20,0" in notu


def test_uzun_omurde_irr():
    # 49 yıl eşit akış, oran %8: yıllık = yatırım x r / (1 - (1+r)^-n)
    yillik = 1e9 * 0.08 / (1 - 1.08**-49)
    assert irr([-1e9] + [yillik] * 49)[0] == pytest.approx(0.08, abs=1e-10)


def test_geri_odeme():
    assert geri_odeme([-100, 40, 40, 40]) == pytest.approx(2.5)
    assert geri_odeme([-100, 40]) is None
    # Yenileme birikimi yeniden eksiye düşürür: son geçiş sayılır
    assert geri_odeme([-100, 120, -50, 60]) == pytest.approx(2.5)


def test_vergi_ve_amortisman():
    # Matrah 700 - 50 - 1000/2 = 150, vergi %20 = 30, net 620
    assert net(proje(vergi_orani=0.2)) == pytest.approx([-1000, 620, 620])


def test_zarar_devri_ve_suresi():
    # 1. yıl yenileme 400: matrah 150 - 400 = -250. Sonra yılda +150.
    ortak = {
        "omur_yil": 4,
        "amortisman_yil": 4,
        "yatirim_tl": (2000,),
        "vergi_orani": 0.2,
        "yenileme_tl": ((1, 400),),
    }
    vergi = lambda **d: [y.vergi_tl for y in nakit_akisi(proje(**ortak | d))][1:]
    # Matrah: 700 - 50 - 500 = 150. Zarar 2. yılda 150, 3. yılda 100 düşülür.
    assert vergi() == pytest.approx([0, 0, 10, 30])
    assert vergi(zarar_devir_yil=1) == pytest.approx([0, 0, 30, 30])
    assert vergi(zarar_devir_yil=0) == pytest.approx([0, 30, 30, 30])


def test_hurda_ve_amorti_edilmemis_tutar():
    # Amortisman 4 yıl, ömür 2: yılda 250, kalan 500. Hurda 600'ün 100'ü vergilenir.
    s = nakit_akisi(proje(amortisman_yil=4, hurda_tl=600, vergi_orani=0.2))
    assert s[1].vergi_tl == pytest.approx(0.2 * 400)
    assert s[2].vergi_tl == pytest.approx(0.2 * 500)
    assert s[2].net_tl == pytest.approx(650 + 600 - 100)


def test_yatirim_yillara_yayilir():
    p = proje(yatirim_tl=(400, 600))
    assert [y.yil for y in nakit_akisi(p)] == [0, 1, 2, 3]
    assert degerlendir(p).npv_tl == pytest.approx(npv([-400, -600, 650, 650], 0.10))


def test_duyarlilik_yonleri():
    sonuc = {ad: (dusuk, yuksek) for ad, dusuk, yuksek in duyarlilik(proje())}
    # Fiyat ±%20: yılda ±140 TL
    fark = 140 / 1.1 + 140 / 1.21
    temel = degerlendir(proje()).npv_tl
    assert sonuc["Elektrik fiyatı"] == pytest.approx((temel - fark, temel + fark))
    assert sonuc["Yatırım"] == pytest.approx((temel + 200, temel - 200))
    assert sonuc["İskonto oranı"][0] > sonuc["İskonto oranı"][1]


@pytest.mark.parametrize(
    ("alan", "mesaj"),
    [
        ({"iskonto_orani": 8}, "0.08"),
        ({"omur_yil": 2.5}, "omur_yil"),
        ({"yatirim_tl": ()}, "yatirim_tl"),
        ({"yatirim_tl": (-5,)}, "negatif"),
        ({"yenileme_tl": ((3, 10),)}, "yenileme yılı"),
        ({"sabit_gider_tl_yil": "50"}, "sayı"),
        ({"vergi_orani": 25}, "vergi_orani"),
    ],
)
def test_hatali_girdi(alan, mesaj):
    with pytest.raises(SenaryoHatasi, match=mesaj):
        proje(**alan)


def test_yakin_koklerde_tek_irr_verilmez():
    # -100 (1 - 1,1001x)(1 - 1,1002x)(1 - 1,2x) açılımı: üç kök %10,01, %10,02 ve %20
    a, b, c = 1.1001, 1.1002, 1.2
    akis = [-100, 100 * (a + b + c), -100 * (a * b + a * c + b * c), 100 * a * b * c]
    assert akis == pytest.approx([-100, 340.03, -385.069002, 145.2396024], abs=1e-6)
    oran, notu = irr([-100, 340.03, -385.069002, 145.2396024])
    assert oran is None and "%20,00" in notu and "NPV kullanın" in notu


def test_npv_sifira_degip_donerse_tek_irr_verilmez():
    # -100 (1 - 1,1x)²: %10'da sıfır, başka her oranda eksi
    oran, notu = irr([-100, 220, -121])
    assert oran is None and "%10,00" in notu and "NPV kullanın" in notu


def test_birden_cok_isaret_degisse_de_tek_kok_bulunur():
    # Yenileme yılında eksiye düşen akış: NPV'yi sıfır yapan oran ayrı bir kökbulucuyla aynı
    akis = [-1000.0, *[150.0] * 9, -100.0, *[150.0] * 10]
    x = brentq(lambda r: sum(a / (1 + r) ** t for t, a in enumerate(akis)), 0.01, 1)
    assert irr(akis)[0] == pytest.approx(x, abs=1e-9)


@pytest.mark.parametrize(
    ("akis", "kok"),
    [
        ([-100, 1], -0.99),  # aralığın alt ucu
        ([-100, 1100], 10),  # üst ucu
        ([-100, 1.001], -0.98999),
        ([-100, 0.999], None),  # -0,99001: aralığın dışında
        ([-100, 1100.1], None),
    ],
)
def test_irr_araligin_uclari(akis, kok):
    oran = irr(akis)[0]
    assert oran is None if kok is None else oran == pytest.approx(kok, abs=1e-9)


@pytest.mark.parametrize(
    ("akis", "kok"),
    [
        ([16, -24, 1, -15, 25], 0.25),  # (5x - 4)² (1 + x + x²)
        (np.convolve([16, -8, 1], [1] * 49).tolist(), -0.75),  # (x - 4)² (1 + x + ... + x^48)
    ],
)
def test_cift_kok_tek_kume_sayilir(akis, kok):
    kokler, katli = _irr_kokleri(akis)
    assert kokler == pytest.approx([kok], abs=1e-6) and katli
    assert irr(akis)[0] is None


def test_ayri_kokler_kumelenmez():
    # (1+r) olarak 1e-5 aralıklı iki kök: 1,1 ve 1,100011
    a, b = 1.1, 1.1 * (1 + 1e-5)
    kokler, katli = _irr_kokleri([-100, 100 * (a + b), -100 * a * b])
    assert kokler == pytest.approx([a - 1, b - 1], abs=1e-8) and not katli


@pytest.mark.parametrize("dis", [11.0000022, 0.009999998])
def test_aralik_disindaki_cift_kok_icerideki_tek_koku_etkilemez(dis):
    # (1 - dis x)² (1 - 1,1x): çift kök aralığın hemen dışında, %10 içeride
    akis = np.convolve(np.convolve([1, -dis], [1, -dis]), [1, -1.1]).tolist()
    assert irr(akis)[0] == pytest.approx(0.1, abs=1e-8)
