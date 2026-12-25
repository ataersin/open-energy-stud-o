"""GİP alım satımı ve ortak teklif: elle bulunan kazanç, kapanmış saatler, su yolculuğu."""

import pytest
from test_gun_ici import MW, TEMEL

from hesplan import gun_ici, isletme
from hesplan.senaryo import SenaryoHatasi
from hesplan.uygulama import model

TAM = 20 * MW
SATILAN = [TAM if 10 <= k < 16 else 0.0 for k in range(24)]
G = TEMEL | {"saat": 2, "bilinen_fiyat": [2000.0] * 48, "satilan_mw": SATILAN}


def gip_fiyati(ucuz, pahali):
    return [ucuz if 10 <= k < 16 else pahali if 17 <= k < 23 else None for k in range(24)]


def test_ucuz_saatte_alip_pahali_saatte_satar():
    r = gun_ici.gip(G | {"gip_fiyat": gip_fiyati(1500.0, 2600.0), "makas_orani": 0.01})
    assert [(x["saat"], x["yon"]) for x in r["islemler"]] == [(k, "al") for k in range(10, 16)] + [
        (k, "sat") for k in range(17, 23)
    ]
    assert {x["mwh"] for x in r["islemler"]} == {17.6}  # 17,658 MWh aşağı lota
    assert r["kazanc_tl"] == pytest.approx(6 * TAM * (2600 * 0.99 - 1500 * 1.01), rel=1e-3)
    assert r["nakit_tl"] == pytest.approx(6 * 17.6 * (2600 * 0.99 - 1500 * 1.01), rel=1e-6)


def test_satilandan_bol_suyu_pahali_saatte_satmak_kazandirir():
    """Hiç satılmamış günde akşam 2600 TL: bugünün suyu yarının 2000 TL'si yerine burada satılır."""
    r = gun_ici.gip(
        G | {"satilan_mw": [0.0] * 24, "gip_fiyat": gip_fiyati(None, 2600.0), "makas_orani": 0.0}
    )
    assert sum(x["mwh"] for x in r["islemler"]) == pytest.approx(6 * 17.6)
    assert r["kazanc_tl"] == pytest.approx(6 * TAM * (2600 - 2000), rel=0.02)


def test_fark_makasi_karsilamiyorsa_islem_yok():
    # Yarın 2000 TL'ye satılabilen suyu bugün 2015 TL'ye satmak, %1 giderle 1995 TL getirir
    r = gun_ici.gip(G | {"gip_fiyat": gip_fiyati(2000.0, 2015.0), "makas_orani": 0.01})
    assert r["islemler"] == [] and r["kazanc_tl"] == pytest.approx(0, abs=1)


def test_teslimata_yakin_saat_kapali():
    r = gun_ici.gip(G | {"saat": 9, "gip_fiyat": gip_fiyati(100.0, 2600.0)})
    assert r["acik"][:3] == [False, False, True]
    assert min(x["saat"] for x in r["islemler"]) >= 11
    with pytest.raises(SenaryoHatasi, match="açık saat yok"):
        gun_ici.gip(G | {"saat": 22, "gip_fiyat": gip_fiyati(1500.0, 2600.0)})


@pytest.mark.parametrize(
    "ek", [{"satilan_mw": []}, {"makas_orani": 0.9}, {"gip_fiyat": [1.0] * 49}]
)
def test_gip_hatali_girdi(ek):
    with pytest.raises(SenaryoHatasi):
        gun_ici.gip(G | {"gip_fiyat": gip_fiyati(1500.0, 2600.0)} | ek)


def santral(ad, akis, **ek):
    return {
        "ad": ad,
        "akis_m3s": [akis] * 12,
        "can_suyu_orani": 0,
        "santral": TEMEL["santral"],
        "rezervuar": TEMEL["rezervuar"],
        "baslangic_hm3": 2.0,
        "son_hacim_hm3": 2.0,
    } | ek


def test_ortak_plan_ustten_gelen_suyu_kullanir():
    """Altın kendi suyu yok: yoldaki 2 saatlik su ile üstten 2 saat gecikmeyle geleni kullanır."""
    g = {"gun": 3, "baslangic": "2026-03-10", "ortalama_fiyat_tl_mwh": 2000}
    r = isletme.ortak(
        g | {"santraller": [santral("Üst", 5.0), santral("Alt", 5.0, ulasim_saat=2)]},
        model.calistir,
    )
    ust, alt = r["santraller"]
    assert ust["enerji_mwh"] == pytest.approx(72 * 5 * MW, rel=1e-3)
    assert alt["enerji_mwh"] == pytest.approx(2 * 5 * MW + sum(ust["guc"][:-2]), rel=1e-3)
    for x in r["saatler"]:
        fiyat, mwh = zip(*x["basamak"], strict=True)
        assert list(fiyat) == sorted(fiyat) and list(mwh) == sorted(mwh)
        assert mwh[-1] == x["mwh"] == pytest.approx(sum(x["santral_mwh"].values()))


def test_ortak_planda_ayri_nehirlerin_suyu_karismaz():
    """Boş bağlantı listesi iki ayrı nehirdir; alan hiç yoksa santraller sırayla birbirinin altındadır."""
    girdiler = []

    def calistir(p):
        girdiler.append(p["santraller"])
        return model.calistir(p)

    g = {"gun": 1, "baslangic": "2026-03-10", "ortalama_fiyat_tl_mwh": 2000}
    g["santraller"] = [santral("A", 5.0), santral("B", 7.0)]
    r = isletme.ortak(g | {"baglantilar": []}, calistir)
    isletme.ortak(g, calistir)
    ayri, sirali = girdiler
    assert [s["bosaltim"] for s in ayri] == [None, None]
    assert ayri[1]["giris_m3s"] == pytest.approx([7.0] * 24)
    assert r["santraller"][1]["enerji_mwh"] == pytest.approx(24 * 7 * MW, rel=1e-3)
    assert sirali[0]["bosaltim"]["hedef"] == sirali[1]["kimlik"]
    assert sirali[1]["giris_m3s"] == pytest.approx([2.0] * 24)


def test_ortak_teklif_basamaklari():
    a = [{"saat": 5, "mwh": 3.0, "taban_tl_mwh": 1800.0}]
    b = [
        {"saat": 5, "mwh": 2.5, "taban_tl_mwh": 1200.0},
        {"saat": 6, "mwh": 2.5, "taban_tl_mwh": 9.0},
    ]
    bes, alti = isletme._ortak_saatler([a, b])
    assert bes["basamak"] == [[1200.0, 2.5], [1800.0, 5.5]]
    assert (alti["saat"], alti["mwh"]) == (6, 2.5)


@pytest.mark.parametrize("ek", [{"gun": 30}, {"santraller": [santral("Tek", 5.0)]}])
def test_ortak_hatali_girdi(ek):
    g = {"gun": 1, "baslangic": "2026-03-10", "ortalama_fiyat_tl_mwh": 2000}
    with pytest.raises(SenaryoHatasi):
        isletme.ortak(
            g | {"santraller": [santral("A", 5.0), santral("B", 1.0)]} | ek, model.calistir
        )
