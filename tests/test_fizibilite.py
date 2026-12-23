"""Beklenen değerler elle, 0008 ve 0009 kurallarından hesaplanmıştır."""

import math
from datetime import date, timedelta

import numpy as np
import pytest
from scipy import sparse
from scipy.optimize import linprog

from hesplan import fizibilite as f
from hesplan import isletme
from hesplan.denetim import SenaryoHatasi
from hesplan.uygulama import cevrim_ici, model


def girdi(**ek):
    return {
        "santral": {"net_dusu_m": 100, "verim": 0.9, "turbin_maks_m3s": 10},
        "rezervuar": {"min_hm3": 1, "maks_hm3": 2},
        "akis_m3s": [10] * 12,
        "can_suyu_orani": 0,
        "ortalama_fiyat_tl_mwh": 2000,
        "gerceklesme_orani": 1,
        "kur_tl_usd": 50,
        **ek,
    }


def test_ay_serisi_ay_ortalamasini_korur():
    aylik = [5, 9, 20, 30, 22, 10, 4, 3, 3, 4, 5, 6]
    y = f.ay_serisi(aylik)
    assert len(y) == 365
    assert y[31:59].mean() == pytest.approx(9)
    assert y[90:120].mean() == pytest.approx(30)


def test_sabit_akista_yillik_uretim():
    # Giriş = türbin debisi: 9,81 x 10 x 100 x 0,9 / 1000 = 8,829 MW, bütün yıl
    r = f.fizibilite(girdi())
    assert r["guc_mw"] == pytest.approx(8.829)
    assert r["enerji_mwh"] == pytest.approx(8.829 * 8760, rel=1e-6)
    assert r["gelir_tl"] == pytest.approx(8.829 * 8760 * 2000, rel=1e-6)
    assert r["kapasite_faktoru"] == pytest.approx(1)
    assert sum(r["aylik"]["gelen_hm3"]) == pytest.approx(10 * 365 * 0.0864)


def test_yatirim_kalemleri_elle():
    g = girdi(
        baraj={"tip": "beton", "yukseklik_m": 30, "tepe_boyu_m": 100}, hat={"kv": 34.5, "km": 0}
    )
    birim = {
        "beton_usd_m3": 100,
        "elektromekanik_usd_kw": 400,
        "santral_yapisi_usd_kw": 200,
        "sabit_usd": 0,
        "diger_orani": 0.5,
        "isletme_orani": 0.02,
    }
    r = f.fizibilite(g | {"birim": birim})
    # Gövde: 100 x (0,4 x 900 / 3 + 3 x 30) = 21.000 m3 = 2,1 milyon USD; makine 8829 x 600
    beklenen = (2.1e6 + 8829 * 600) * 1.5 * 50
    assert r["yatirim_tl"] == pytest.approx(beklenen)
    assert r["isletme_tl_yil"] == pytest.approx(0.02 * beklenen)


def test_govde_hacmi_sayisal_toplamla_ayni():
    # V vadi: dipten z yükseklikte vadi genişliği L z / H; kesit üstten derinliğe göre değişir
    h, boy, n = 40.0, 160.0, 40000
    toplam = 0.0
    for i in range(n):  # şerit x: yerel yükseklik h' = H x / (L/2), iki yan
        y = h * (i + 0.5) / n
        toplam += (0.5 * 0.8 * y * y + 6 * y) * boy / n
    assert f.govde_hacmi_m3("beton", h, boy) == pytest.approx(toplam, rel=1e-6)


def test_boru_agirligi():
    # Çember: p = 1,3 x 9810 x 200 / 2 = 1,2753 MPa; t = p x 2 / 280e6 = 9,109 mm > 2,5/400 = 6,25 mm
    beklenen = math.pi * 2 * 0.0091093 * 1000 * 7850
    assert f.boru_agirligi_kg(2, 1000, 200) == pytest.approx(beklenen, rel=1e-4)
    # Alçak düşüde taşıma kalınlığı: 6,25 mm
    assert f.boru_agirligi_kg(2, 1000, 20) == pytest.approx(
        math.pi * 2 * 0.00625 * 7.85e6, rel=1e-6
    )


def test_tasarim_mevcut_boyutu_fizibiliteyle_ayni_bulur():
    g = girdi(akis_m3s=[4, 6, 12, 18, 14, 8, 4, 3, 3, 4, 5, 5])
    g["santral"] |= {"makine": {"turbin_tipi": "francis", "boru_capi_m": 2, "boru_boyu_m": 600}}
    t, r = f.tasarim(g), f.fizibilite(g)
    assert t["simdiki"]["npv_tl"] == pytest.approx(r["ekonomi"]["npv_tl"], rel=1e-9)
    assert t["en_iyi"]["npv_tl"] >= t["simdiki"]["npv_tl"]
    assert t["yukseklik"] == []  # kot-hacim eğrisi yok


def test_dusuk_fiyatta_proje_zarar_eder():
    assert f.fizibilite(girdi(ortalama_fiyat_tl_mwh=50))["ekonomi"]["npv_tl"] < 0


def test_yagmur_akisi_artirir_kar_artirmaz():
    gunler = [date(2027, 4, 1) + timedelta(days=i) for i in range(10)]
    tarih = [d.isoformat() for d in gunler]
    normal = [60] * 12
    kuru = isletme.gelen_su([10] * 12, gunler)
    assert kuru == pytest.approx([10] * 10)
    hava = {"tarih": tarih, "yagis_mm": [6.0] + [0.0] * 9, "sicaklik": [10.0] * 10}
    q = isletme.gelen_su([10] * 12, gunler, normal, hava)
    # Normal gün 60/30 = 2 mm; 6 mm üç kattır. a = 1 - e^(-1/3) = 0,28347
    # depo 1 + a x 2 = 1,56694; akış 10 x (0,4 + 0,6 x 1,56694) = 13,4016
    assert q[0] == pytest.approx(13.4016, abs=1e-3)
    assert q[9] < 10  # sonra kuru geçer
    kar = isletme.gelen_su([10] * 12, gunler, normal, hava | {"sicaklik": [-5.0] * 10})
    assert kar[0] < 10
    olculen = isletme.gelen_su([10] * 12, gunler, bugunku_akis_m3s=20)
    assert olculen[0] == pytest.approx(20)
    assert 10 < olculen[9] < 20


def takvim_girdisi(**ek):
    return {
        "gun": 7,
        "baslangic": "2027-04-01",
        "akis_m3s": [10] * 12,
        "santral": {
            "net_dusu_m": 100,
            "verim": 0.9,
            "turbin_maks_m3s": 20,
            "makine": {"turbin_tipi": "francis", "unite_sayisi": 2},
        },
        "rezervuar": {"min_hm3": 1, "maks_hm3": 5},
        "baslangic_hm3": 3,
        "ortalama_fiyat_tl_mwh": 2000,
        **ek,
    }


def test_takvim_gunluk_toplamlar_planla_ayni():
    r = isletme.takvim(takvim_girdisi(), model.calistir)
    assert [g["tarih"] for g in r["gunler"]][::6] == ["2027-04-01", "2027-04-07"]
    assert sum(g["gelir_tl"] for g in r["gunler"]) == pytest.approx(
        r["sonuc"]["ozet"]["gelir_tl"], rel=1e-5
    )
    assert r["gunler"][-1]["son_hacim_hm3"] >= 3 - 1e-6
    for g in r["gunler"]:
        assert g["calisma_saati"] == sum(b - a for a, b in g["araliklar"])


def test_takvim_ptf_ile_tarihi_hizalar():
    gecmis = np.tile(np.arange(24.0) + 100, 40).tolist()
    ptf = {"ilk_gun": "2027-02-20T00:00+03:00", "fiyat_tl_mwh": gecmis}  # 40 gün: son gün 31 Mart
    t = isletme.fiyat_tahmini(ptf, None, date(2027, 4, 3), 2)
    assert np.shape(t["fiyat"]) == (2, 24)
    assert t["fiyat"][0] == pytest.approx(list(np.arange(24.0) + 100))
    # Geçmişin içindeki gün gerçek değeriyle gelir: 40 günün 39.su (30 Mart) her saat 38
    ptf["fiyat_tl_mwh"] = np.repeat(np.arange(40.0), 24).tolist()
    bilinen = isletme.fiyat_tahmini(ptf, None, date(2027, 3, 30), 2)
    assert (bilinen["fiyat"][0][5], bilinen["fiyat"][1][5]) == (38, 39)


def test_takvim_hatalari():
    with pytest.raises(SenaryoHatasi, match="1, 7 veya 30"):
        isletme.takvim(takvim_girdisi(gun=3), model.calistir)
    with pytest.raises(SenaryoHatasi, match="ortalama fiyat"):
        isletme.takvim(takvim_girdisi(ortalama_fiyat_tl_mwh=None), model.calistir)


def test_baraj_listesi():
    veri = {
        "elements": [
            {
                "type": "way",
                "center": {"lat": 39.1, "lon": 35.2},
                "tags": {"waterway": "dam", "name": "Deneme", "height": "45 m"},
            },
            {
                "type": "node",
                "lat": 38,
                "lon": 36,
                "tags": {"power": "plant", "plant:output:electricity": "12.5 MW"},
            },
            {"type": "relation", "tags": {"name": "Yersiz"}},
        ]
    }
    assert cevrim_ici.barajlar_coz(veri)["barajlar"] == [
        ["Adsız HES", 38, 36, "hes", 12.5, None],
        ["Deneme", 39.1, 35.2, "baraj", None, 45.0],
    ]


def test_hava_yaniti():
    s = cevrim_ici.hava_coz(
        {
            "daily": {
                "time": ["2027-01-01"],
                "precipitation_sum": [3.2],
                "temperature_2m_mean": [4.0],
            },
            "elevation": 900,
        }
    )
    assert (s["yagis_mm"], s["olasilik"], s["kot_m"]) == ([3.2], [None], 900)
    with pytest.raises(SenaryoHatasi, match="biçimde"):
        cevrim_ici.hava_coz({})


def test_yil_plani_bagimsiz_cevrimsel_cozumle_ayni():
    """Başlangıç hacmi serbest, yıl sonu yıl başına bağlı ayrı bir LP aynı geliri vermeli."""
    akis = f.ay_serisi([9, 10, 22, 50, 58, 32, 14, 8, 7, 9, 10, 11])
    can, (fiyat, _) = np.full(365, 2.0), f.yil_fiyati(None, 2800)
    plan = f._yil_plani(40, {"min_hm3": 22, "maks_hm3": 80}, akis, can, fiyat)
    n, k = 365 * 8, 3 * 0.0036
    birim = sparse.identity(n)
    onceki = sparse.csr_matrix((np.ones(n), (np.arange(n), (np.arange(n) - 1) % n)), (n, n))
    r = linprog(
        np.r_[-3 * fiyat.reshape(n, 3).mean(axis=1), np.zeros(2 * n)],
        A_eq=sparse.hstack([k * birim, k * birim, birim - onceki]),
        b_eq=k * np.repeat(akis - can, 8),
        bounds=[(0, 40)] * n + [(0, None)] * n + [(22, 80)] * n,
    )
    assert plan["su_tl"].sum() == pytest.approx(-r.fun, rel=1e-6)
