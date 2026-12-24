from dataclasses import replace

import pytest

from hesplan.denetim import SenaryoHatasi
from hesplan.ekonomi import Proje, degerlendir
from hesplan.finansman import YEKDEM, Kosullar, incele, nakit

P = Proje("p", (300e6, 400e6, 300e6), 30, 60_000, 2800.0, 0.08, 25e6, vergi_orani=0.25)
SADE = Kosullar(
    enflasyon_1=0,
    enflasyon_2=0,
    enflasyon_5=0,
    enflasyon_uzun=0,
    dolar_enflasyonu=0,
    iletim_tl_mwh=0,
    iletim_tl_mw_yil=0,
    dsi_havza_tl_mwh=0,
    kredi_orani=0,
    amortisman_yil=30,
)


def test_sade_kosullarda_ekonomi_modulune_esit():
    r, e = nakit(P, 20, SADE, False), degerlendir(P)
    assert r["npv_tl"] == pytest.approx(e.npv_tl, rel=1e-12)
    assert r["irr_reel"] == pytest.approx(e.irr, rel=1e-9)
    assert [s["proje"] for s in r["yillar"]] == pytest.approx([y.net_tl for y in e.yillar])


def test_vergisiz_ve_iskontoya_esit_faizde_kredi_deger_yaratmaz():
    """Modigliani-Miller: faiz iskonto oranına eşitse ve vergi yoksa NPV kredi oranından bağımsızdır."""
    k = replace(SADE, vergi_orani=0, faiz=0.08)
    beklenen = nakit(P, 20, k, False)["npv_tl"]
    for oran in (0.3, 0.7, 0.95):
        for dolar in (True, False):
            r = nakit(P, 20, replace(k, kredi_orani=oran, kredi_dolar=dolar), False)
            assert r["npv_tl"] == pytest.approx(beklenen, rel=1e-9)


def test_enflasyon_vergisiz_kredisiz_reel_sonucu_degistirmez():
    k = replace(SADE, vergi_orani=0)
    r = nakit(P, 20, replace(k, enflasyon_1=0.3, enflasyon_2=0.2, enflasyon_5=0.1), False)
    assert r["npv_tl"] == pytest.approx(nakit(P, 20, k, False)["npv_tl"], rel=1e-9)
    # Tarihî bedelle amortisman enflasyonda erir, vergi artar; yeniden değerleme bunu önler
    e = replace(SADE, enflasyon_1=0.3, enflasyon_2=0.2, enflasyon_5=0.1)
    a, b = nakit(P, 20, e, False), nakit(P, 20, replace(e, yeniden_degerleme=True), False)
    assert a["npv_tl"] < b["npv_tl"] < nakit(P, 20, SADE, False)["npv_tl"] * 1.05


def test_kredi_elle():
    """Tek yıl inşaat, 100 yatırım, %50 kredi, %10 faiz, 2 yıl vade: ödemeler 25+5 ve 25+2,5."""
    p = Proje("k", (100.0,), 2, 1.0, 100.0, 0.0, 0.0)
    k = replace(SADE, kredi_orani=0.5, kredi_dolar=False, faiz=0.1, vade_yil=2, vergi_orani=0.2)
    r = nakit(p, 1, replace(k, amortisman_yil=2), False)["yillar"]
    assert [s["borc_odeme"] for s in r] == pytest.approx([0, 30, 27.5])
    # Matrah 100 - 5 - 50 = 45 ve 100 - 2,5 - 50 = 47,5
    assert [s["vergi"] for s in r] == pytest.approx([0, 9, 9.5])
    assert [s["ozkaynak"] for s in r] == pytest.approx([-50, 61, 63])
    assert r[1]["dscr"] == pytest.approx(91 / 30)


def test_dolar_kredisi_yil_yil_elle():
    """İki yıl inşaat, her yıl %20 enflasyon ve kur artışı; tablo elle hesaplandı.

    Kur 10; 12; 14,4; 17,28. Yatırım 100 ve 120 TL, yarısı kredi: 5 + 5 dolar. İnşaat faiziyle borç
    10,5 dolar = 126 TL; çekilen 110 TL. Aktif 220 + 16 = 236 TL (6 TL faiz, 10 TL kur farkı)."""
    p = Proje("k", (100.0, 100.0), 2, 1.0, 200.0, 0.1, 0.0)
    k = replace(
        SADE,
        kur_tl_usd=10,
        enflasyon_1=0.2,
        enflasyon_2=0.2,
        enflasyon_5=0.2,
        enflasyon_uzun=0.2,
        kredi_orani=0.5,
        faiz=0.1,
        vade_yil=2,
        amortisman_yil=2,
        vergi_orani=0.25,
    )
    r = nakit(p, 1, k, False)
    # Faiz 15,12 ve 9,072; ana para 75,6 ve 90,72; matrah 129,68 ve 203,408
    assert [s["borc_odeme"] for s in r["yillar"]] == pytest.approx([0, 0, 90.72, 99.792])
    assert [s["vergi"] for s in r["yillar"]] == pytest.approx([0, 0, 32.42, 50.852])
    assert [s["ozkaynak"] for s in r["yillar"]] == pytest.approx([-50, -60, 164.86, 194.956])
    assert r["en_dusuk_dscr"] == pytest.approx(255.58 / 90.72)
    # Bugünün parası: -50; -50; 114,486; 112,822 ve %10 iskonto
    assert r["npv_tl"] == pytest.approx(83.926733, abs=1e-5)


def test_yekdem_on_yil_ve_dolar_siniri():
    k = replace(SADE, enflasyon_1=0.4, enflasyon_2=0.4, enflasyon_5=0.4, enflasyon_uzun=0.4)
    r = nakit(P, 20, replace(k, reel_kur_degisimi=-0.2), True)
    f = [s["fiyat"] for s in r["yillar"][3:]]
    for n in range(10):
        dolar = f[n] / r["kur"][3 + n]
        assert (
            YEKDEM["rezervuar"]["taban_usd"] - 1e-9
            <= dolar
            <= YEKDEM["rezervuar"]["tavan_usd"] + 1e-9
        )
    assert f[10] == pytest.approx(2800 * r["tl_duzeyi"][13])  # destek bitti, PTF
    assert 67.5 <= 4035.8 / 51.4 <= 82.5  # yayımlanan fiyat kendi sınırlarının içinde


def test_incele_yonler_dogru():
    r = incele(P, 20)
    npv = {ad: x for ad, x, *_ in r["denemeler"]}
    dscr = {ad: x for ad, _, _, x in r["denemeler"]}
    for ad in ("Faiz 3 puan yüksekse", "Su %25 az gelirse", "Yatırım %25 artarsa"):
        assert npv[ad] < npv["Bu kabullerle"], ad
    egri = [d for _, d, *_ in r["kredi_egrisi"] if d is not None]
    assert egri == sorted(egri, reverse=True)
    assert r["yekdem"] is not None and r["isletme_yili"] == 2030
    assert incele(P, 20, {"ilk_yil": 2029})["yekdem"] is None
    # Dolar şoku: taksit %30 artar. YEKDEM fiyatı da kura bağlı olduğu için uzun dönemde kazandırabilir,
    # ama ilk yılların borç karşılama oranı iki durumda da düşer. TL gelirde (PTF) NPV de düşer.
    assert dscr["Dolar %30 fazla artarsa"] < dscr["Bu kabullerle"]
    a, b = (nakit(P, 20, Kosullar(sok=s), False) for s in (0, 0.3))
    assert b["npv_tl"] < a["npv_tl"] and b["en_dusuk_dscr"] < a["en_dusuk_dscr"]


@pytest.mark.parametrize(
    "ek", [{"faiz": -1}, {"kredi_orani": 1}, {"yekdem_tipi": "x"}, {"kur_tl_usd": 0}]
)
def test_hatali_kosul(ek):
    with pytest.raises(SenaryoHatasi):
        incele(P, 20, ek)
