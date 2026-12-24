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
    # KGÜP 31, talimatla 37; sapma 4, tolerans 37 x 0,05 = 1,85;
    # 2,15 x 2500 x 0,05 = 268,75 TL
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
        kgup_mwh=31,
    )
    r = uzlastir(g)
    k = kalem(r)
    assert k["gop"] == pytest.approx((40, 80_000))
    assert k["gip"] == pytest.approx((5, 10_500))
    assert k["ikili"] == pytest.approx((-8, -15_200))
    assert k["yal"] == pytest.approx((6, 15_000))
    assert k["yat"] == pytest.approx((0, 0))
    assert k["dengesizlik"] == pytest.approx((-2, -5300))
    assert k["kupst"] == pytest.approx((2.15, -268.75))
    assert r["toplam_tl"] == pytest.approx(80_000 + 10_500 - 15_200 + 15_000 - 5300 - 268.75)
    assert len(r["uyarilar"]) == 2  # çeyrek SMF ve yön; arıza sayısı
    tam = g | {"smf": [2500.0] * 4 + [0.0] * 92, "yon": [-1.0] + [0.0] * 23, "ariza_sayisi": 0}
    tam["smf_saatlik"] = g["smf"]
    assert uzlastir(tam)["uyarilar"] == []
    assert uzlastir(tam)["toplam_tl"] == pytest.approx(r["toplam_tl"])


def test_yuk_atma_talimati_dengesizlik_sayilmaz():
    # 30 satıldı, 10 atıldı, 20 üretildi: dengesizlik yok; atılan enerji SMF'den geri ödenir
    r = uzlastir(saat0(gercek_mw=20, gop_mwh=30, ptf=2000, smf=1500, yat_mwh=10))
    assert kalem(r)["dengesizlik"] == pytest.approx((0, 0))
    assert r["toplam_tl"] == pytest.approx(30 * 2000 - 10 * 1500)
    assert any("KGÜP" in x for x in r["uyarilar"])


@pytest.mark.parametrize(("tarih", "v"), [("2026-10-31", 150), ("2026-11-01", 100)])
def test_ucuz_saatte_eksik_uretim_v_fiyatindan(tarih, v):
    # PTF ve SMF 20: eksik 1 MWh, denge durumunda V x 1,03; fazla üretim de para öder: B x 1,03
    g = saat0(gercek_mw=9, gop_mwh=10, ptf=20, smf=20) | {"tarih": tarih}
    assert kalem(uzlastir(g))["dengesizlik"][1] == pytest.approx(-v * 1.03)
    g = saat0(gercek_mw=11, gop_mwh=10, ptf=20, smf=20) | {"tarih": tarih}
    assert kalem(uzlastir(g))["dengesizlik"][1] == pytest.approx(-100 * 1.03)


@pytest.mark.parametrize("tarih", ["2026-01-01", "2026-10-31", "2026-11-01"])
@pytest.mark.parametrize(
    ("ariza", "ptf", "smf", "tl"),
    [(29, 2000, 2500, 1000), (30, 2000, 2500, 1600), (29, 100, 100, 300), (30, 100, 100, 480)],
)
def test_plandan_sapma_arizaya_ve_taban_fiyata_gore(tarih, ariza, ptf, smf, tl):
    # Plan 40, üretim 30: 10 - 2 = 8 MWh; x max(750, PTF, SMF) x 0,05 veya 0,08
    g = saat0(gercek_mw=30, gop_mwh=30, ptf=ptf, smf=smf, kgup_mwh=40)
    r = uzlastir(g | {"tarih": tarih, "ariza_sayisi": ariza})
    assert r["kupst_tl"] == pytest.approx(tl)


@pytest.mark.parametrize(
    ("talimat", "gercek", "tl"),
    # YAL: plan 50, sapma 10, muafiyet 2,5 -> 7,5 x 125. YAT: plan 30, sapma 10, muafiyet 1,5 -> 8,5 x 125
    [("yal_mwh", 40, 937.5), ("yat_mwh", 40, 1062.5), ("yat_mwh", 30, 0)],
)
def test_sapma_toleransi_talimatla_duzeltilmis_plandan(talimat, gercek, tl):
    g = saat0(gercek_mw=gercek, gop_mwh=40, ptf=2000, smf=2500, kgup_mwh=40) | {"ariza_sayisi": 0}
    r = uzlastir(g | {talimat: [10.0] + [0.0] * 23})
    assert r["kupst_tl"] == pytest.approx(tl)


def test_fiyat_sinirinda_eksik_uretim_ayrica_pahali():
    # Azami fiyat 3000'ken 10 MWh eksik: 10 x 3000 x 1,06 x 1,05 = 33.390 TL
    g = saat0(gercek_mw=0, gop_mwh=10, ptf=2000, smf=3000)
    assert kalem(uzlastir(g | {"azami_fiyat": 3000}))["dengesizlik"][1] == pytest.approx(-33_390)
    assert kalem(uzlastir(g))["dengesizlik"][1] == pytest.approx(-31_800)
    # Kayıtlı sınır: 3 Nisan 2026'ya kadar 3400, sonra 4500
    g = saat0(gercek_mw=9, gop_mwh=10, ptf=3000, smf=3400)
    for tarih, ek in (("2026-04-03", 1.05), ("2026-04-04", 1.0)):
        r = uzlastir(g | {"tarih": tarih})
        assert kalem(r)["dengesizlik"][1] == pytest.approx(-3400 * 1.06 * ek)


def test_cok_ucuz_saatte_fazla_uretim_para_oder():
    # Sistem fazla (50 < 75), V = 100: 5 x 100 x 1,06 = 530 TL ödenir
    r = uzlastir(saat0(gercek_mw=15, gop_mwh=10, ptf=75, smf=50))
    assert kalem(r)["dengesizlik"][1] == pytest.approx(-530)


def test_ceyrek_smf_ve_gercek_yon():
    # Ortalama SMF 2000 = PTF ama en yüksek çeyrek 2500 ve sistem açık: 10 x 2500 x 1,06
    g = saat0(gercek_mw=0, gop_mwh=10, ptf=2000)
    g["smf"] = [1500.0, 2000.0, 2000.0, 2500.0] + [0.0] * 92
    g["yon"] = [-1.0] + [0.0] * 23
    r = uzlastir(g)
    assert kalem(r)["dengesizlik"][1] == pytest.approx(-26_500)
    assert len(r["uyarilar"]) == 1 and "KGÜP" in r["uyarilar"][0]
    # Aynı saatte 10 MWh fazla: en düşük çeyrek, l = 0,03
    r = uzlastir(g | {"gercek_mw": [20.0] + [0.0] * 23})
    assert kalem(r)["dengesizlik"][1] == pytest.approx(10 * 1500 * 0.97)
    # Yalnız saatlik değer: 10 x 2000 x 1,03 ve sonuçta uyarı
    r = uzlastir(g | {"smf": [2000.0] + [0.0] * 23, "yon": None})
    assert kalem(r)["dengesizlik"][1] == pytest.approx(-20_600)
    assert any("çeyrek saatlik" in x and "yön" in x for x in r["uyarilar"])


def test_plandan_sapmada_saatlik_smf():
    # 8 MWh ücretli, n = 0,05. Çeyreklerin ortalaması 2000: 800 TL; resmî saatlik SMF 2300: 920 TL
    g = saat0(gercek_mw=30, gop_mwh=40, ptf=2000, kgup_mwh=40) | {"ariza_sayisi": 0}
    g["smf"] = [1500.0, 2000.0, 2000.0, 2500.0] + [0.0] * 92
    g["yon"] = [-1.0] + [0.0] * 23
    r = uzlastir(g)
    assert r["kupst_tl"] == pytest.approx(800) and any("ortalaması" in x for x in r["uyarilar"])
    s = uzlastir(g | {"smf_saatlik": [2300.0] + [0.0] * 23})
    assert s["kupst_tl"] == pytest.approx(920) and s["uyarilar"] == []
    assert kalem(s)["dengesizlik"] == kalem(r)["dengesizlik"]


def test_plan_yazilmadiysa_sapma_sifir_gibi_gosterilmez():
    g = saat0(gercek_mw=30, gop_mwh=40, ptf=2000, smf=2500)
    assert any("toplam bu kalemi içermiyor" in x for x in uzlastir(g)["uyarilar"])
    # Yazılmış sıfır plan geçerlidir: 30 MWh x 2500 x 0,05
    r = uzlastir(g | {"kgup_mwh": [0.0] * 24, "ariza_sayisi": 0})
    assert r["kupst_tl"] == pytest.approx(3750)
    assert not any("KGÜP" in x for x in r["uyarilar"])


def test_azami_fiyati_asan_girdi_soylenir():
    g = saat0(gercek_mw=0, gop_mwh=10, ptf=2000, smf=5000)
    r = uzlastir(g)
    assert kalem(r)["dengesizlik"][1] == pytest.approx(-10 * 5000 * 1.06)  # %5 ek yalnız eşitlikte
    assert any("1 saatte fiyat" in x and "4500" in x for x in r["uyarilar"])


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
    assert sum("doğrulanmadı" in x for x in r["uyarilar"]) == 5  # miktar, katsayı, V, B, azami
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
        {"yon": [2.0] * 24},
        {"azami_fiyat": 0},
        {"azami_fiyat": -5},
        {"smf": [1.0] * 48},
        {"kgup_mwh": [1.0] * 24, "ariza_sayisi": 1.5},
        {"tarih": None},
    ],
)
def test_eksik_veya_hatali_girdi(ek):
    with pytest.raises(SenaryoHatasi):
        uzlastir(saat0(gercek_mw=1, gop_mwh=1, ptf=100, smf=100) | ek)
