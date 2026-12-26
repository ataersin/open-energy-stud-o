"""Boru, tünel ve debi önerisi (0061). Beklenen değerler elle veya ayrı bir formülle bulunur."""

import math

import pytest

from hesplan import fizibilite as f
from hesplan import su_yolu_onerisi as s
from hesplan.denetim import SenaryoHatasi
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


@pytest.mark.parametrize(("fiyat", "tunel_usd"), [(3000, 300), (300, 300), (300, 1e9)])
def test_tunelli_yolda_toplam_kayip_ve_hiz_siniri(fiyat, tunel_usd):
    g = girdi(debi=60, dusu=100, boy=5000, akis=40, fiyat=fiyat)
    g["birim"] = {"tunel_usd_m3": tunel_usd}
    r = s.oner(g)
    assert any(x["tunel_boyu_m"] for x in r["secenekler"])
    for x in r["secenekler"]:
        kayip = boru_kaybi_m(60 / x["boru_adedi"], x["cap_m"], x["boru_boyu_m"], 0.1, 1.0)
        if x["tunel_boyu_m"]:
            kayip += boru_kaybi_m(60, x["tunel_capi_m"], x["tunel_boyu_m"], 1.0, 0.0)
            assert 60 / (math.pi / 4 * x["tunel_capi_m"] ** 2) <= 5
        assert kayip == pytest.approx(x["kayip_m"], rel=0.02) and kayip <= 10
        assert 60 / x["boru_adedi"] / (math.pi / 4 * x["cap_m"] ** 2) <= 7


def test_sinira_uymayan_yolda_oneri_yerine_hata():
    # 5 m düşü, 50 km yol, 3.000 m3/s: 20 m boruda bile hız 9,5 m/s
    with pytest.raises(f.YolSigmaz):
        s.oner(girdi(debi=3000, dusu=5, boy=50000, akis=2000, unite_sayisi=1))


def test_eski_tunel_yeni_onerinin_planina_karismaz():
    temiz = girdi(debi=60, dusu=100, boy=5000, akis=40)
    eski = girdi(debi=60, dusu=100, boy=250, akis=40, isale_capi_m=4.5, isale_boyu_m=4750.0)
    a, b = s.oner(temiz), s.oner(eski)
    assert a["secenekler"] == b["secenekler"]
    assert a["calisma_saati"] == b["calisma_saati"]
    # Geçici su yolunun güç eğrisi de modelde yazılı tünelden etkilenmez
    o = f._oku(eski) | {"boy": 5000.0, "isale": (None, None)}
    egriler = [f._guc(o, 60, 5.0, g).guc for g in (temiz, eski)]
    assert egriler[0].tolist() == egriler[1].tolist()


def test_debi_taramasi_olanaksiz_debide_durmaz():
    # 15 m3/s gelir. Türbin 7,5 + savak 5 = 12,5: yılın suyu geçmez. Türbin 15 olunca geçer.
    g = girdi(fiyat=4000, dusu=150)
    g["santral"]["savak_maks_m3s"] = 5.0
    r = f.debi_onerisi(g)
    assert 7.5 in [x["debi_m3s"] for x in r["olanaksiz"]]
    assert 15 in [x["debi_m3s"] for x in r["noktalar"]]
    # Geçersiz girdi yutulmaz
    with pytest.raises(SenaryoHatasi, match="Dolar kuru"):
        f.debi_onerisi(g | {"kur_tl_usd": -1})


def test_tasarim_onerisi_yuvarlaninca_da_sinirlara_uyar():
    # 0,5 m3/s'yi 7 m/s ile geçiren çap 0,3016 m'dir; 0,3 m'ye yuvarlanırsa hız 7,07 olur
    for g in (
        girdi(debi=0.5, dusu=200, boy=30, akis=0.4, boru_capi_m=0.3, unite_sayisi=1),
        girdi(debi=5, dusu=20, boy=3000, akis=4, boru_capi_m=1.6, unite_sayisi=1),
    ):
        r = f.tasarim(g)
        boy, dusu = g["santral"]["makine"]["boru_boyu_m"], g["santral"]["net_dusu_m"]
        assert not r["simdiki_uyar"]
        for n in [*r["noktalar"], r["en_iyi"]]:
            assert n["debi_m3s"] / (math.pi / 4 * n["cap_m"] ** 2) <= 7 + 1e-9
            assert boru_kaybi_m(n["debi_m3s"], n["cap_m"], boy, 0.1, 1.0) <= 0.1 * dusu * 1.02


def test_yatirimin_yillik_payi_nakit_akisiyla_ayni():
    # %8, 40 yıl: yıllık taksit 0,08386016. Yatırım 0,3 / 0,4 / 0,3 ile 3 yılda, gelir 3. yıldan:
    # 0,08386016 x (0,3 x 1,08^2 + 0,4 x 1,08 + 0,3) = 0,09072999
    e = {"iskonto_orani": 0.08, "omur_yil": 40, "vergi_orani": 0.0, "insaat_yil": 3}
    g = {"ekonomi": e, "birim": {"isletme_orani": 0.0}}
    assert f.yatirim_yillik_pay(g) == pytest.approx(0.09072999, abs=1e-8)
    # Vergili ve işletme giderli: bu kadar gelir, projenin NPV'sini tam sıfır yapar (ekonomi.py)
    for insaat in (1, 2, 3):
        g = {"ekonomi": e | {"vergi_orani": 0.25, "insaat_yil": insaat}}
        gelir = 1e9 * f.yatirim_yillik_pay(g) / 0.75
        proje = f._ekonomi(g, 1e9, 1000.0, gelir, 1e9 * f.BIRIM["isletme_orani"])
        assert f.degerlendir(proje).npv_tl == pytest.approx(0, abs=1)


def test_kuculen_turbinin_degeri():
    o, g = {"brut": 100}, girdi(dusu=100)
    # Yazılan birim fiyat: 1 MW = 1.000 kW x (700 + 300) USD; sabit işler güçle değişmez
    yazili = g | {
        "birim": {"elektromekanik_usd_kw": 700, "santral_yapisi_usd_kw": 300, "sabit_usd": 1e6}
    }
    assert s.mw_marjinal_usd(yazili, o, 60) == pytest.approx(1e6)
    # Ölçekli: 700 USD/kW x 60 MW^(1 - 0,2366) türevi = 0,7634 x 700.000; sabit işlerin payı ayrıca
    olcekli = g | {"birim": {"sabit_usd": 1e6}}
    assert s.mw_marjinal_usd(olcekli, o, 60) == pytest.approx(0.7634 * 700e3, rel=2e-3)


def test_simdiki_boru_sayisi_yetmezse_oburleri_yine_denenir():
    # 1.000 m3/s, 10 m, 20 km: tek 20 m boruda kayıp 4,4 m, dört boruda 0,3 m
    g = girdi(debi=1000, dusu=10, boy=20000, akis=800, unite_sayisi=4, boru_adedi=1)
    g["santral"]["makine"]["turbin_tipi"] = "kaplan"
    adetler = {x["boru_adedi"] for x in s.oner(g)["secenekler"]}
    assert 4 in adetler and 1 not in adetler


def _sinirda(n, boy, dusu):
    hiz = n["debi_m3s"] / (math.pi / 4 * n["cap_m"] ** 2)
    return hiz <= 7 + 1e-9 and boru_kaybi_m(n["debi_m3s"], n["cap_m"], boy, 0.1, 1.0) <= 0.1 * dusu


def test_baraj_alcalinca_boru_yeni_dusunun_sinirina_uyar():
    # 1,7 m boruda kayıp 7,5 m: 100 m düşüde sınırın altında, 50 m düşüde üstünde
    g = girdi(debi=10, dusu=100, boy=1000, akis=8, boru_capi_m=1.7, unite_sayisi=1)
    assert _sinirda({"debi_m3s": 10, "cap_m": 1.7}, 1000, 100)
    assert not _sinirda({"debi_m3s": 10, "cap_m": 1.7}, 1000, 50)
    # Düz duvarlı göl: hacim yükseklikle doğru orantılı; su seviyesinin ortası yüksekliğin %80'i
    egri = [[float(z), z / 10] for z in range(5, 101, 5)]
    g["rezervuar"] = {"min_hm3": 6, "maks_hm3": 10}
    g["baraj"] = {"tip": "beton", "yukseklik_m": 100, "tepe_boyu_m": 300, "egri": egri}
    g["baraj"]["dere_kotu_m"] = 0.0
    taramalar = [f.tasarim(g)["yukseklik"], f.tasarim(g | {"yer": True})["yer"]]
    for liste in taramalar:
        assert len(liste) >= 4
        for n in liste:
            dusu = 100 - 0.8 * (100 - n["yukseklik_m"])
            assert _sinirda(n, 1000, dusu)
    caplar = {round(n["yukseklik_m"]): n["cap_m"] for n in taramalar[0]}
    assert caplar[100] == 1.7 < caplar[40]


def test_dar_tunel_hicbir_adayda_uygun_sayilmaz():
    # 3,5 m tünelde 5 m/s, 48,1 m3/s demektir; 60 m3/s 6,24 m/s olur
    g = girdi(
        *(60, 100, 250, 40), boru_capi_m=5.0, isale_capi_m=3.5, isale_boyu_m=300.0, unite_sayisi=2
    )
    r = f.tasarim(g)
    assert not r["simdiki_uyar"] and r["simdiki"]
    assert max(n["debi_m3s"] for n in [*r["noktalar"], r["en_iyi"]]) <= 48.2
    assert f.sinir_capi(f._oku(g), 60) is None
    g["santral"]["makine"]["isale_capi_m"] = 4.0
    assert f.tasarim(g)["simdiki_uyar"]
    g["santral"]["makine"]["isale_capi_m"] = 2.0  # denenen en küçük debi 20 m3/s: 6,4 m/s
    with pytest.raises(f.YolSigmaz, match="tünel dar"):
        f.tasarim(g)


def test_borusu_yazilmamis_projede_tunelin_kaybi_sayilir():
    # 4 m tünel, 5 km, 60 m3/s: hız 4,77 m/s uygun, kayıp 21 m; sınır 100 m düşünün %10'u
    g = girdi(60, 100, None, 40, boru_capi_m=None, isale_capi_m=4.0, isale_boyu_m=5000.0)
    assert boru_kaybi_m(60, 4, 5000, 1.0, 0.0) == pytest.approx(20.96, rel=0.01)
    r = f.tasarim(g)
    assert not r["simdiki_uyar"] and r["simdiki"]
    debiler = {n["debi_m3s"] for n in [*r["noktalar"], r["en_iyi"]]}
    assert debiler  # kayıp debinin karesiyle: 60 x (10 / 20,96)^0,5 = 41,4 m3/s'ye kadar uygun
    assert max(debiler) <= 41.5 and 40 in debiler
    # Baraj alçalınca sınır da küçülür: 40 m3/s'de kayıp 9,3 m, 50 m düşüde olmaz
    o = f._oku(g)
    assert f.sinira_uyar(o, 40, None) and not f.sinira_uyar(o | {"brut": 50}, 40, None)
