"""Boru, tünel ve debi önerisi (0061). Beklenen değerler elle veya ayrı bir formülle bulunur."""

import math

import pytest

from hesplan import fizibilite as f
from hesplan import su_yolu_onerisi as s
from hesplan.makine import Makine, boru_kaybi_m


def girdi(debi=20.0, dusu=80.0, boy=400.0, akis=15.0, fiyat=3000.0, **makine):
    m = {"turbin_tipi": "francis", "unite_sayisi": 2, "boru_capi_m": 2.0, "boru_boyu_m": boy}
    m |= {"yerel_kayip_k": 1.0} | makine
    return {
        "santral": {"net_dusu_m": dusu, "verim": 0.9, "turbin_maks_m3s": debi, "makine": m},
        "rezervuar": {"min_hm3": 1, "maks_hm3": 6},
        "akis_m3s": [akis] * 12,
        "can_suyu_orani": 0,
        "ortalama_fiyat_tl_mwh": fiyat,
        "kur_tl_usd": 50,
        "hat": {"kv": 34.5, "km": 5},
    }


def test_ekonomik_cap_kapali_formulle_ayni():
    # Gider A·D², kayıp c·q²/D⁵ ise en ucuz çap D = (5·K/(2·A))^(1/7); K, D = 1 m'deki yıllık kayıp bedeli
    a, c, q, saat, fiyat = 4e5, 0.02, 10.0, 4000.0, 2000.0
    k = 9.81e-3 * 0.9 * q * c * q**2 * saat * fiyat * 0.5
    d = s.ekonomik_cap(
        lambda x: a * x**2,
        lambda x, cap: c * x**2 / cap**5,
        *([(q, saat, fiyat)], 0.5, q, 0.0, 0.9, 0.1),
    )
    assert d == pytest.approx((5 * k / (2 * a)) ** (1 / 7), rel=1e-3)


def test_az_calisan_santralde_boru_dar_kalir():
    # Aynı santral, su yarıya inince daha az saat çalışır: kaybın bedeli ve ekonomik çap küçülür
    bol = s.oner(girdi(akis=16))["secenekler"][0]
    az = s.oner(girdi(akis=5))["secenekler"][0]
    assert az["cap_m"] < bol["cap_m"]


def test_oneri_karlilik_taramasinin_dibine_yakin():
    # Ayrı hesap: her çapın bütün projeyle NPV'si. Öneri bunun en iyisine %15'ten uzak kalmaz.
    g = girdi(debi=100, dusu=150, boy=1000, akis=80, fiyat=2900)
    cap = s.oner(g)["secenekler"][0]["cap_m"]

    def npv(d):
        g["santral"]["makine"]["boru_capi_m"] = d
        return f.fizibilite(g)["ekonomi"]["npv_tl"]

    caplar = [cap * x for x in (0.7, 0.8, 0.9, 1, 1.1, 1.2, 1.3)]
    en_iyi = max(caplar, key=npv)
    assert en_iyi == pytest.approx(cap, rel=0.15)


def test_oneri_hiz_ve_kayip_sinirini_asmaz():
    # Çok ucuz elektrikte ekonomik çap küçülür; sınırlar yine tutulur
    r = s.oner(girdi(debi=6, dusu=390, boy=3000, akis=3, fiyat=300))
    for x in r["secenekler"]:
        hiz = (6 / x["boru_adedi"]) / (math.pi / 4 * x["cap_m"] ** 2)
        assert hiz == pytest.approx(x["hiz_m_s"]) and hiz <= 7
        assert x["kayip_m"] <= 0.1 * 390
        assert x["sinir"] != "ekonomik"


def test_paralel_borular_debiyi_esit_boler():
    m = Makine(unite_sayisi=2, boru_capi_m=2.0, boru_boyu_m=400.0, boru_adedi=2, yerel_kayip_k=1.0)
    assert m.boru_kaybi(20.0) == pytest.approx(
        boru_kaybi_m(10.0, 2.0, 400.0, m.boru_puruzlulugu_mm, 1.0)
    )
    g1, g2 = girdi(), girdi(boru_adedi=2)
    kalem = [dict(f.fizibilite(g)["maliyet"])["Cebri boru"] for g in (g1, g2)]
    assert kalem[1] == pytest.approx(2 * kalem[0])


def test_tunel_yolu_boler_ve_kaybi_toplanir():
    # 100 m düşü, 5.000 m yol: çelik boru 2,5 x 100 = 250 m, kalan 4.750 m tünel
    r = s.oner(girdi(debi=60, dusu=100, boy=5000, akis=40))
    t = next(x for x in r["secenekler"] if x["tunel_boyu_m"] and x["boru_adedi"] == 1)
    assert (t["boru_boyu_m"], t["tunel_boyu_m"]) == (250, 4750)
    m = Makine(unite_sayisi=2, yerel_kayip_k=1.0, **t["makine"])
    tunel = boru_kaybi_m(60, t["tunel_capi_m"], 4750, 1.0, 0.0)
    boru = boru_kaybi_m(60, t["cap_m"], 250, m.boru_puruzlulugu_mm, 1.0)
    assert m.boru_kaybi(60.0) == pytest.approx(tunel + boru)
    assert t["kayip_m"] == pytest.approx(tunel + boru)
    # Öneri modele yazılınca bir daha istenen öneri aynı yolu bulur
    g = girdi(debi=60, dusu=100, boy=5000, akis=40)
    g["santral"]["makine"] |= t["makine"]
    yine = s.oner(g)["secenekler"]
    assert {x["boru_boyu_m"] + (x["tunel_boyu_m"] or 0) for x in yine} == {5000}
    # Tünel yalnız uzun yolda önerilir
    assert not any(x["tunel_boyu_m"] for x in s.oner(girdi())["secenekler"])


def test_kisa_tunel_metresinin_bedeli_elle():
    # 3 m iç çap, iki yanda kazı payı f.TUNEL_KAZI_PAYI_M; 1 m tünel = kazı kesiti x 300 USD
    kazi = 3 + f.TUNEL_KAZI_PAYI_M
    assert f.tunel_usd_m(3, {"tunel_usd_m3": 300}) == pytest.approx(math.pi * kazi**2 / 4 * 300)


def test_birim_maliyet_olcegi_ve_yazilan_deger():
    g = girdi(dusu=100)
    o = {"brut": 100}
    # Dayanak 60 MW, 100 m, 2 ünite. Güç iki katına çıkınca USD/kW 2^-0,2366 = 0,8488 katı olur
    dayanak, buyuk = f.birim_maliyet(g, o, 60), f.birim_maliyet(g, o, 120)
    assert dayanak["elektromekanik_usd_kw"] == pytest.approx(450)
    assert buyuk["elektromekanik_usd_kw"] == pytest.approx(450 * 0.8488, rel=1e-3)
    assert buyuk["santral_yapisi_usd_kw"] == pytest.approx(250 * 0.8488, rel=1e-3)
    # Dört ünite, ikiye göre 2^0,2366 = 1,1782 katı pahalıdır
    g["santral"]["makine"]["unite_sayisi"] = 4
    assert f.birim_maliyet(g, o, 60)["elektromekanik_usd_kw"] == pytest.approx(530.2, rel=1e-3)
    g["birim"] = {"elektromekanik_usd_kw": 700}
    assert f.birim_maliyet(g, o, 5)["elektromekanik_usd_kw"] == 700


def test_debi_onerisi_dogal_akisi_degistirmez_ve_zararli_projeyi_onermez():
    iyi = f.debi_onerisi(girdi(fiyat=4000, dusu=150))
    assert iyi["ortalama_akis_m3s"] == pytest.approx(15)
    en = max(iyi["noktalar"], key=lambda n: n["npv_tl"])
    assert iyi["debi_m3s"] == en["debi_m3s"] and en["npv_tl"] > 0
    # Akarsuyun taşıdığından fazla enerji üretilemez: 15 m3/s, 150 m, bütün yıl
    tavan = 9.81e-3 * 15 * 150 * 8760
    assert all(0 < n["enerji_mwh"] < tavan for n in iyi["noktalar"])
    kotu = f.debi_onerisi(girdi(fiyat=300))
    assert kotu["debi_m3s"] is None
    assert all(n["npv_tl"] < 0 for n in kotu["noktalar"])
