"""Su özellikleri: çizelge değerleri ve elle hesap."""

import math

import numpy as np
import pytest

from hesplan import su_ozellikleri as so
from hesplan.makine import Makine, santral_gucu_mw
from hesplan.senaryo import Santral, SenaryoHatasi

TEMEL = {
    "santral": {
        "net_dusu_m": 205,
        "verim": 0.9,
        "turbin_maks_m3s": 7.05,
        "makine": {"turbin_tipi": "francis", "unite_sayisi": 3},
    },
    "rezervuar": {"min_hm3": 0.0, "maks_hm3": 1e-9},
    "akis_m3s": [7.05] * 12,
    "can_suyu_orani": 0,
    "ortalama_fiyat_tl_mwh": 1000,
    "su_c": [15] * 12,
    "kot_m": 0,
    "enlem": 45,
    "kum_mg_l": 0,
    "tane_mm": 0.1,
    "sert_oran": 0.83,
    "cokeltim_orani": 0,
    "buz_gun": 0,
    "onarim_tl": 1e6,
    "olcek": 1,
}


@pytest.mark.parametrize(
    "t, beklenen", [(0, 999.84), (4, 999.97), (10, 999.70), (20, 998.21), (30, 995.65)]
)
def test_yogunluk_cizelgesi(t, beklenen):
    assert so.yogunluk(t) == pytest.approx(beklenen, abs=0.01)


def test_buhar_oksijen_ve_yercekimi_cizelgesi():
    assert so.buhar_basinci_pa(20) == pytest.approx(2339, rel=0.005)
    assert so.oksijen_mg_l(20) == pytest.approx(9.09, abs=0.02)
    assert so.oksijen_mg_l(0) == pytest.approx(14.62, abs=0.03)
    assert so.yercekimi(45, 0) == pytest.approx(9.8062, abs=2e-4)
    assert so.hava_basinci_pa(1000) == pytest.approx(89875, rel=1e-3)


def test_kumlu_suyun_yogunlugu():
    # 26,5 kg kum 0,01 m3 yer tutar: 0,99 m3 su + 26,5 kg
    assert so.karisim_yogunlugu(1000, 26.5) == pytest.approx(990 + 26.5)


def test_dere_havadan_az_oynar_ve_donmaz():
    su = so.dere_sicakligi([-20, 0, 13.3, 40])
    assert su.min() > 0 and su.max() < 26.2
    assert su[2] == pytest.approx((0.8 + 26.2) / 2)
    derin = so.dere_sicakligi([-20, 0, 13.3, 40], derin=True)
    assert np.ptp(derin) == pytest.approx(0.4 * np.ptp(su))
    assert derin.mean() == pytest.approx(su.mean())


def test_asinma_olcek_noktasi_ve_oranlari():
    """6.900 ton kum bir ünitede (2,35 m3/s, 205 m) %4 götürür."""
    yuk = 6900e3 / (2.35 * 3600)
    temel = so.asinma(yuk, 205, 0.1, 0.83)
    assert temel == pytest.approx(0.04)
    assert so.asinma(2 * yuk, 205, 0.1, 0.83) == pytest.approx(0.08)
    # Düşü dört katına çıkınca hız iki kat, aşınma 2^3,4 kat
    assert so.asinma(yuk, 820, 0.1, 0.83) == pytest.approx(0.04 * 2**3.4)


def test_kavitasyon_rehberdeki_ornekle_tutar():
    """ESHA rehberi: nQE 0,104 için sigma yaklaşık 0,052 (hız terimi olmadan)."""
    dusu = (1.924 / 0.104) ** (1 / 0.512)
    kurulum = so.en_yuksek_kurulum_m("francis", dusu, 15, 0)
    basinc = (101325 - 1705) / (999.1 * 9.81)
    assert (basinc - kurulum) / dusu == pytest.approx(0.0523, abs=0.0003)
    assert so.en_yuksek_kurulum_m("pelton", 500, 15, 0) is None
    assert so.en_yuksek_kurulum_m("francis", 100, 25, 1500) < so.en_yuksek_kurulum_m(
        "francis", 100, 5, 0
    )


def test_onarim_araligi_kapali_formulle_tutar():
    """Maliyet a G n / 2 + R / n; en ucuzu n = kök(2R / (a G))."""
    a, gelir, onarim = 0.01, 100e6, 8e6
    assert so.onarim_plani(a, gelir, onarim)["en_iyi_yil"] == round(
        math.sqrt(2 * onarim / (a * gelir))
    )


def test_temiz_15_derece_suda_etki_yalniz_yogunluk_ve_yercekimi():
    r = so.incele(TEMEL)
    assert r["enerji_mwh"] == pytest.approx(9.81 * 7.05 * 205 * 0.9 / 1000 * 8760)
    etki = {e["ad"]: e["oran"] for e in r["etkiler"]}
    assert etki.pop("Sıcaklık: suyun yoğunluğu") == pytest.approx(-0.0009, abs=2e-5)
    assert etki.pop("Yerçekiminin 9,81'den farkı") == pytest.approx(9.8062 / 9.81 - 1, abs=2e-5)
    assert all(x == pytest.approx(0) for x in etki.values())


def test_jhimruk_yuku_ayni_kaybi_verir():
    """Bütün yıl tam yükte 6.900 ton / ünite getiren derişimle yıllık kayıp %4."""
    derisim = 6900e6 / (2.35 * 8760 * 3600)  # g/m3 = mg/L
    r = so.incele(TEMEL | {"kum_mg_l": derisim, "onarim_yil": 1})
    assert r["yillik_asinma"] == pytest.approx(0.04, rel=1e-6)
    assert r["turbin_kum_ton_yil"] == pytest.approx(3 * 6900, rel=1e-6)
    assert r["ortalama_asinma"] == pytest.approx(0.02, rel=1e-6)
    # Durma sınırı: o saatin geliri = o saatin aşındırdığı payın onarıma kadarki bedeli
    saatlik = 0.04 * r["durma_mg_l"] / derisim / 8760 * r["gelir_tl"] / 2
    assert saatlik == pytest.approx(r["gelir_tl"] / 8760, rel=1e-6)


def test_gol_ve_havuz_kumu_tutar_ve_buz_soguk_aydan_duser():
    kirli = TEMEL | {"kum_mg_l": 1000}
    acik = so.incele(kirli)["yillik_asinma"]
    golde = so.incele(kirli | {"rezervuar": {"min_hm3": 10, "maks_hm3": 100}})
    havuz = so.incele(kirli | {"cokeltim_orani": 0.5})["yillik_asinma"]
    assert golde["yillik_asinma"] < 0.01 * acik
    assert havuz == pytest.approx(acik / 4)  # yarısı geçer, geçenin tanesi yarı boyda
    su = [1, 2, 8, 12, 15, 18, 20, 20, 16, 12, 8, 4]
    buz = so.incele(TEMEL | {"su_c": su, "buz_gun": 31})
    assert -buz["etkiler"][1]["oran"] == pytest.approx(31 / 365)


def test_soguk_su_boruda_daha_cok_kaybettirir():
    boru = {"boru_capi_m": 1.4, "boru_boyu_m": 1000}
    s = TEMEL["santral"]
    g = TEMEL | {"santral": s | {"makine": s["makine"] | boru}}
    soguk, sicak = (so.incele(g | {"su_c": [t] * 12}) for t in (2, 25))
    assert soguk["aylar"][0]["reynolds"] < sicak["aylar"][0]["reynolds"]
    assert soguk["etkiler"][4]["oran"] < 0 < sicak["etkiler"][4]["oran"]
    assert abs(soguk["etkiler"][4]["oran"]) < 0.002


def test_modele_islenen_etki_gucu_dusurur():
    temiz = Santral(100, 0.9, 20, makine=Makine(turbin_tipi="sabit"))
    kirli = Santral(
        100,
        0.9,
        20,
        makine=Makine(turbin_tipi="sabit", asinma_kaybi_orani=0.04, su_agirligi_orani=0.998),
    )
    tam = santral_gucu_mw(kirli, 20, 1) / santral_gucu_mw(temiz, 20, 1)
    ceyrek = santral_gucu_mw(kirli, 5, 1) / santral_gucu_mw(temiz, 5, 1)
    assert tam == pytest.approx(0.96 * 0.998)
    assert ceyrek == pytest.approx(0.92 * 0.998)  # %25 yükte kayıp iki kat


@pytest.mark.parametrize("ek", [{"su_c": [-1] * 12}, {"kum_mg_l": -1}, {"akis_m3s": [0] * 12}])
def test_gecersiz_girdi(ek):
    with pytest.raises(SenaryoHatasi):
        so.incele(TEMEL | ek)
