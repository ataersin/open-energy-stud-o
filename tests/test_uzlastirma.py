"""Uzlaştırma: beklenen tutarlar kurallardan elle hesaplandı, motor kullanılmadı."""

from itertools import pairwise

import pytest

from hesplan import masa
from hesplan.senaryo import SenaryoHatasi
from hesplan.uzlastirma import KURALLAR, kural, uzlastir


def saat0(**ek):
    """Yalnız 00-01 saatinde değer olan gün; öbür saatler sıfırdır."""
    g = {"gercek_mw": 0.0, "gop_mwh": 0.0, "ptf": 0.0, "smf": 0.0} | ek
    return {k: [float(x)] + [0.0] * 23 for k, x in g.items()} | {"tarih": "2026-12-10"}


def kalem(r):
    return {k["kod"]: (k["mwh"], k["tl"]) for k in r["kalemler"]}


def test_butun_kalemler_elle():
    # Satışlar 40 + 5 - 8 = 37, yük alma 6: beklenen teslim 43; üretim 41, 2 MWh eksik.
    # Sistem açık (2500 > 2000): eksik 2 x 2500 x 1,06 = 5300 TL.
    # KGÜP 37, talimatla 43; sapma 2, tolerans 1,85; 0,15 x 2500 x 0,03 = 11,25 TL
    g = saat0(
        gercek_mw=41,
        gop_mwh=40,
        ptf=2000,
        smf=2500,
        gip_mwh=5,
        gip_fiyat=2100,
        ikili_mwh=-8,
        ikili_fiyat=1900,
        yal_mwh=6,
        kgup_mwh=37,
    )
    r = uzlastir(g)
    k = kalem(r)
    assert k["gop"] == pytest.approx((40, 80_000))
    assert k["gip"] == pytest.approx((5, 10_500))
    assert k["ikili"] == pytest.approx((-8, -15_200))
    assert k["yal"] == pytest.approx((6, 15_000))
    assert k["yat"] == pytest.approx((0, 0))
    assert k["dengesizlik"] == pytest.approx((-2, -5300))
    assert k["kupst"] == pytest.approx((0.15, -11.25))
    assert r["toplam_tl"] == pytest.approx(80_000 + 10_500 - 15_200 + 15_000 - 5300 - 11.25)
    assert r["uyarilar"] == []


def test_yuk_atma_talimati_dengesizlik_sayilmaz():
    # 30 satıldı, 10 atıldı, 20 üretildi: dengesizlik yok; atılan enerji SMF'den geri ödenir
    r = uzlastir(saat0(gercek_mw=20, gop_mwh=30, ptf=2000, smf=1500, yat_mwh=10))
    assert kalem(r)["dengesizlik"] == pytest.approx((0, 0))
    assert r["toplam_tl"] == pytest.approx(30 * 2000 - 10 * 1500)
    assert any("KGÜP" in x for x in r["uyarilar"])


@pytest.mark.parametrize(("tarih", "v"), [("2026-10-31", 150), ("2026-11-01", 100)])
def test_ucuz_saatte_eksik_uretim_v_fiyatindan(tarih, v):
    # PTF ve SMF 20: eksik 1 MWh, denge durumunda V x 1,03; fazla üretimde V kullanılmaz
    g = saat0(gercek_mw=9, gop_mwh=10, ptf=20, smf=20) | {"tarih": tarih}
    assert kalem(uzlastir(g))["dengesizlik"][1] == pytest.approx(-v * 1.03)
    g = saat0(gercek_mw=11, gop_mwh=10, ptf=20, smf=20) | {"tarih": tarih}
    assert kalem(uzlastir(g))["dengesizlik"][1] == pytest.approx(20 * 0.97)


def test_kalemlerin_toplami_plandan_gerceklesene_koprudur():
    g = {
        "plan_mw": [10.0] * 24,
        "plan_fiyat": [1800.0 + 10 * s for s in range(24)],
        "gercek_mw": [8.0 + s % 5 for s in range(24)],
        "ptf": [2000.0 - 30 * s for s in range(24)],
        "smf": [1900.0 + 5 * s for s in range(24)],
        "gop_mwh": [9.0] * 24,
        "gip_mwh": [(-1.0) ** s for s in range(24)],
        "gip_fiyat": [1950.0] * 24,
        "yal_mwh": [0.5] * 24,
        "yal_fiyat": [2200.0] * 24,
        "kgup_mwh": [10.0] * 24,
        "tarih": "2026-12-10",
    }
    r = masa.gerceklesen(g)
    kopru = r["plan_tl"] + r["fiyat_etkisi_tl"] + r["uretim_etkisi_tl"] + r["islem_etkisi_tl"]
    assert r["gercek_tl"] == pytest.approx(kopru - r["dengesizlik_tl"] - r["kupst_tl"])
    assert r["gercek_tl"] == pytest.approx(sum(r["saatlik_tl"]))
    # Satılan ve teslim edilen enerji üretime eşit
    assert sum(m for ad, (m, _) in kalem(r).items() if ad != "kupst") == pytest.approx(
        r["gercek_mwh"]
    )


def test_bilinmeyen_donem_acikca_soylenir():
    k, uyari = kural("katsayi", "2027-01-01")
    assert k.deger["acik"] == (0.03, 0.06) and "2027-01-01 için kural doğrulanmadı" in uyari
    assert kural("katsayi", "2026-12-31")[1] is None
    assert "kayıtlı değil" in kural("katsayi", "2025-06-01")[1]
    r = uzlastir(saat0(gercek_mw=1, gop_mwh=2, ptf=100) | {"tarih": "2027-02-01"})
    assert sum("doğrulanmadı" in x for x in r["uyarilar"]) == 3  # miktar, katsayı, V
    # Aynı konunun dönemleri çakışmaz
    for konu in {k.konu for k in KURALLAR}:
        d = sorted((k.baslangic, k.bitis) for k in KURALLAR if k.konu == konu)
        assert all(a[1] is not None and a[1] < b[0] for a, b in pairwise(d))


@pytest.mark.parametrize(
    "ek",
    [
        {"gip_mwh": [1.0] * 24},  # fiyatı yok
        {"yal_mwh": [1.0] * 24, "smf": None},
        {"yat_mwh": [-1.0] * 24},
        {"gop_mwh": [1.0] * 23},
        {"tarih": "10.12.2026"},
        {"tarih": None},
    ],
)
def test_eksik_veya_hatali_girdi(ek):
    with pytest.raises(SenaryoHatasi):
        uzlastir(saat0(gercek_mw=1, gop_mwh=1, ptf=100, smf=100) | ek)
