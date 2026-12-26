"""Eksik değer önerileri. Beklenen sayılar elle hesaplandı."""

import pytest

from hesplan import havza, oneri
from hesplan.senaryo import SenaryoHatasi


def deger(r, ad):
    return r["alanlar"][ad]["deger"], r["alanlar"][ad]["kaynak"]


def test_guc_ve_dusuden_kalani():
    r = oneri.tamamla({"mw": 8.829, "dusu_m": 50}, True, 40)
    # Q = 8829 / (9,81 x 50 x 0,9) = 20; akış 20 / 1,5 = 13,33
    # Sınır 120 x (8,829 / 50)^0,8614 = 26,95 m; 50 m, iki katına giden yolun 0,8555'inde
    # Baraj 0,1445 x 62,5 + 0,8555 x bağlama (2,5 x 20^0,4 = 8,286) = 16,12
    # Göl 10^0,1445 = 1,395 günlük su: 13,33 x 0,0864 x 1,395
    assert deger(r, "debi_m3s") == (pytest.approx(20), "hesap")
    assert deger(r, "akis_m3s") == (pytest.approx(13.33), "tahmin")
    assert deger(r, "baraj_m") == (pytest.approx(16.12, abs=0.02), "tahmin")
    assert deger(r, "hacim_hm3") == (pytest.approx(1.607, abs=0.003), "tahmin")
    assert deger(r, "mw") == (8.829, "siz")
    assert (r["unite_sayisi"], r["turbin_tipi"], r["uyarilar"]) == (2, "francis", [])
    # Ünite 4,4145 MW: (150 + 44,145) x 40 = 7.766 TL, iki basamak
    assert r["start_gideri_tl"] == 7800


def test_buyuk_santralde_dusuyu_baraj_saglar():
    # Q = 88290 / (9,81 x 50 x 0,9) = 200; akış 200 / 1,5; baraj 50 / 0,8; hacim 10 gün x 11,52 hm3
    r = oneri.tamamla({"mw": 88.29, "dusu_m": 50}, True, 40)
    assert deger(r, "baraj_m") == (pytest.approx(62.5), "tahmin")
    assert deger(r, "hacim_hm3") == (pytest.approx(115.2), "tahmin")


def test_tahminden_hesaplanan_tahmindir():
    # Yalnız akış yazıldı: Q = 1,5 x 4 = 6 ve H = 100 kabul; P = 9,81 x 6 x 100 x 0,9 / 1000 = 5,297
    r = oneri.tamamla({"akis_m3s": 4}, True, 40)
    assert deger(r, "mw") == (pytest.approx(5.297, abs=0.001), "tahmin")
    assert "türbin debisi ve net düşü tahmindir" in r["alanlar"]["mw"]["neden"]
    olculen = oneri.tamamla({"debi_m3s": 8, "dusu_m": 100}, True, 40)
    assert deger(olculen, "mw") == (pytest.approx(7.063, abs=0.001), "hesap")


def test_akis_ve_dusuden_guc():
    r = oneri.tamamla({"akis_m3s": 4, "dusu_m": 100, "hacim_hm3": None}, True, 40)
    assert deger(r, "debi_m3s") == (6, "tahmin")
    assert deger(r, "mw") == (pytest.approx(5.297, abs=0.001), "tahmin")  # debisi tahmin
    assert deger(oneri.tamamla({"akis_m3s": 4, "dusu_m": 100}, False, 40), "debi_m3s")[0] == 10


def test_guc_ve_akistan_dusu():
    # Q = 1,5 x 10 = 15; H = 17658 / (9,81 x 15 x 0,9) = 133,3
    r = oneri.tamamla({"mw": 17.658, "akis_m3s": 10}, True, 40)
    assert deger(r, "dusu_m") == (pytest.approx(133.3), "tahmin")  # debisi tahmin


def test_gol_alanindan_hacim():
    # V = A H / 2,5 = 3 x 50 / 2,5 = 60 hm3; km2 x m = hm3
    r = oneri.tamamla({"mw": 20, "baraj_m": 50, "alan_km2": 3}, False, 40)
    assert deger(r, "hacim_hm3") == (pytest.approx(60), "tahmin")
    assert deger(r, "dusu_m") == (40, "tahmin")


def test_yalniz_guc_kaba_varsayim_der():
    r = oneri.tamamla({"mw": 5}, True, 40)
    assert deger(r, "dusu_m") == (100, "tahmin")
    assert "kaba" in r["alanlar"]["dusu_m"]["neden"]


def test_tutarsiz_yazilan_uyarir():
    r = oneri.tamamla({"mw": 20, "dusu_m": 50, "debi_m3s": 20}, True, 40)
    assert "8,8 MW" in r["uyarilar"][0]
    assert deger(r, "mw") == (20, "siz")


@pytest.mark.parametrize("yazilan", [{}, {"dusu_m": 50}, {"mw": 0}, {"mw": -1}, {"olmayan": 3}])
def test_yetersiz_veya_hatali(yazilan):
    with pytest.raises(SenaryoHatasi):
        oneri.tamamla(yazilan, True, 40)


def test_ilk_yukseklik_goleti_buyutmez():
    # 100 km2 x 230 mm = 23 hm3; onda biri 2,3 hm3. 20 m'de 2 hm3, 25 m'de 4 hm3.
    egri = [[500 + z, 2 * (z / 20) ** 3] for z in range(5, 65, 5)]
    assert oneri.ilk_yukseklik_m(egri, 500, 100, 60) == 20
    assert oneri.ilk_yukseklik_m(egri, 500, 1e6, 60) == 60
    assert oneri.ilk_yukseklik_m(egri, 500, 0.01, 60) == 5


def test_ege_ikliminde_sonbahar_akisi_eylulden_az_degil():
    """Uydurma kış yağışlı iklim: kasım yağmuru zemini doldurmadan da dereyi besler."""
    yagis = [130, 100, 60, 45, 30, 15, 3, 3, 20, 50, 85, 110]
    sicaklik = [8, 9, 11, 15, 19, 24, 27, 27, 23, 18, 13, 10]
    s = havza.aylik_akis(yagis, sicaklik, 38.3, 100)["debi_m3s"]
    assert s[10] > s[8]
    assert max(range(12), key=s.__getitem__) in (0, 1)


def test_dusu_sinirinda_proje_birden_degismez():
    """Sınırın ve 50 MW'ın iki yanında baraj ve göl aynı kalır; eskiden 125 m'den 20 m'ye atlıyordu."""
    # 10 MW'ta sınır 30 m
    for a, b in (
        ({"mw": 10, "dusu_m": 29.9}, {"mw": 10, "dusu_m": 30.1}),
        ({"mw": 49.9, "dusu_m": 100}, {"mw": 50.1, "dusu_m": 100}),
    ):
        a, b = (oneri.tamamla(x, True, 40) for x in (a, b))
        for ad in ("baraj_m", "hacim_hm3"):
            assert deger(a, ad)[0] == pytest.approx(deger(b, ad)[0], rel=0.03)
    # Yarım MW'lık santrale 50 m'lik baraj önerilmez: Q = 500 / (9,81 x 40 x 0,9) = 1,416
    kucuk = oneri.tamamla({"mw": 0.5, "dusu_m": 40}, True, 40)
    assert deger(kucuk, "baraj_m")[0] == pytest.approx(3.0, abs=0.01)
    # Tam bağlama: 2,5 x 1^0,4 = 2,5 -> en az 3 m; 2,5 x 250^0,4 = 22,8 -> en çok 20 m
    assert (oneri.baglama_m(1), oneri.baglama_m(250)) == (3, 20)


def test_turbin_tipi_debiye_de_bakar():
    # Düşü kuralı 40 m'de Francis der; ünite debisi çok küçükse Francis yapılmaz
    assert oneri.turbin_tipi(20, 40, 2) == "francis"
    assert oneri.turbin_tipi(0.1, 40, 1) != "francis"
    assert oneri.turbin_tipi(20, 400, 2) == "pelton"
