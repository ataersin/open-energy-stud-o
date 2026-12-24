"""Beklenen değerler elle, 0007 kurallarından hesaplanmıştır."""

import math
from dataclasses import replace

import pytest

from hesplan import havza
from hesplan.denetim import SenaryoHatasi
from hesplan.planlayici import planla
from hesplan.uygulama import cevrim_ici


def test_turc():
    # T = 10: L = 300 + 250 + 50 = 600. P = 600: 600 / sqrt(1,9) = 435,29
    assert havza.turc_buharlasma_mm(600, 10) == pytest.approx(435.29, abs=0.01)
    assert havza.turc_buharlasma_mm(100, 10) == 100  # çok kurak yerde yağışın tamamı buharlaşır


def test_yillik_akis_turc_farkina_esit():
    # Akış 600 - 435,29 = 164,71 mm; 100 km2'den yılda 16,471 hm3 = 0,5219 m3/s
    s = havza.aylik_akis([50] * 12, [10] * 12, 39, 100)
    assert s["akis_mm"] == pytest.approx(164.71, abs=0.01)
    assert s["ortalama_m3s"] == pytest.approx(16.471e6 / (365.25 * 86400), rel=1e-4)
    toplam = sum(q * g for q, g in zip(s["debi_m3s"], havza.AY_GUN, strict=True))
    assert toplam / 365.25 == pytest.approx(s["ortalama_m3s"])


def test_kar_akisi_bahara_kayar():
    sicaklik = [-8, -7, -2, 4, 9, 14, 18, 18, 13, 7, 1, -5]
    s = havza.aylik_akis([60] * 12, sicaklik, 39, 100)["debi_m3s"]
    assert max(range(12), key=s.__getitem__) in (3, 4)  # nisan veya mayıs
    assert s[0] < 0.5 * max(s)


def test_sicaklik_yukseklikle_duser():
    assert havza.sicaklik_tasi([10], 500, 1500) == pytest.approx([3.5])


def test_hat_kaybi():
    # 20 MW, 34,5 kV, cos 0,95: I = 352,3 A; 3 x I^2 x 0,12 x 10 km = 446,8 kW, %2,234
    assert havza.hat_kaybi(20, 10, 34.5) == pytest.approx(0.02234, abs=2e-5)


@pytest.mark.parametrize("yagis", [[1] * 11, [-1] + [1] * 11])
def test_hatali_yagis(yagis):
    with pytest.raises(SenaryoHatasi):
        havza.aylik_akis(yagis, [10] * 12, 39, 100)


def test_iletim_kaybi_geliri_ayni_oranda_dusurur(ornek):
    s = ornek()
    kayipli = replace(s, santral=replace(s.santral, iletim_kaybi_orani=0.03))
    assert planla(kayipli).gelir_tl == pytest.approx(0.97 * planla(s).gelir_tl, rel=1e-6)


def test_iklim_yaniti():
    aylar = dict.fromkeys(cevrim_ici.AYLAR, 2.0)
    veri = {
        "properties": {"parameter": {"PRECTOTCORR": aylar, "T2M": aylar}},
        "geometry": {"coordinates": [35, 39, 1200.5]},
    }
    s = cevrim_ici.iklim_coz(veri)
    assert (s["yagis_mm"][0], s["kot_m"]) == (62, 1200.5)
    with pytest.raises(SenaryoHatasi, match="biçimde"):
        cevrim_ici.iklim_coz({})


def test_glofas_yaniti():
    gun = {"time": [f"2020-{a:02d}-01" for a in range(1, 13)] * 2}
    gun["river_discharge"] = [3.0] * 12 + [5.0] * 11 + [None]
    s = cevrim_ici.debi_coz({"daily": gun})
    assert s["debi_m3s"] == [4.0] * 11 + [3.0]


def test_en_yakin_hat():
    # 39. enlemde 0,1 derece boylam = 0,1 x 111,195 x cos 39 = 8,641 km
    yol = {
        "tags": {"voltage": "154000;34500"},
        "geometry": [{"lat": 38.9, "lon": 35.1}, {"lat": 39.1, "lon": 35.1}],
    }
    uzak = {"tags": {"voltage": "34500"}, "geometry": [{"lat": 39, "lon": 36}]}
    hatlar = cevrim_ici.hat_coz({"elements": [uzak, yol]}, 39, 35, 50)
    assert len(hatlar) == 2
    beklenen = 0.1 * 111.195 * math.cos(math.radians(39))
    assert all(h["uzaklik_km"] == pytest.approx(beklenen, rel=1e-4) for h in hatlar)
    # 50 MW'ta 34,5 kV hattın kaybı %4,8, 154 kV'un %0,12
    kayip = {h["kv"]: h["kayip_orani"] for h in hatlar}
    assert kayip[34.5] == pytest.approx(0.0483, abs=2e-4)
    assert kayip[154] < 0.002


def test_kis_akisi_sifira_inmez():
    """Yeraltı deposu ayda en çok %15 boşalır; en kurak ay ortalamanın onda birinden az olmaz."""
    sicaklik = [-8, -7, -2, 4, 9, 14, 18, 18, 13, 7, 1, -5]
    s = havza.aylik_akis([60] * 12, sicaklik, 39, 100)
    assert min(s["debi_m3s"]) > 0.1 * s["ortalama_m3s"]
