"""Beklenen değerler elle, 0008 ve 0009 kurallarından hesaplanmıştır."""

import math
from datetime import date, datetime, timedelta

import numpy as np
import pytest
from scipy import sparse
from scipy.optimize import linprog

from hesplan import fizibilite as f
from hesplan import isletme
from hesplan.denetim import SenaryoHatasi
from hesplan.planlayici import planla
from hesplan.senaryo import Rezervuar, Santral, Senaryo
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


def test_uc_gunluk_takvim():
    r = isletme.takvim(takvim_girdisi(gun=3), model.calistir)
    assert [g["tarih"] for g in r["gunler"]] == ["2027-04-01", "2027-04-02", "2027-04-03"]
    assert len(r["sonuc"]["fiyat"]) == 72


def test_takvim_hatalari():
    with pytest.raises(SenaryoHatasi, match="1, 3, 7 veya 30"):
        isletme.takvim(takvim_girdisi(gun=5), model.calistir)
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
        [None, 38, 36, "hes", 12.5, None],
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
    gelir = 3 * (plan["debi"] * plan["fiyat"]).sum()
    assert gelir == pytest.approx(-r.fun, rel=1e-6)
    # Uygulamanın saatlik planlayıcısı da, yıl deponun boşaldığı gün başlatılınca aynı geliri bulur
    kay = (int(np.argmin(np.cumsum(akis - akis.mean()))) + 1) % 365 * 8
    s = Senaryo(
        "yıl",
        datetime.fromisoformat("2027-01-01T00:00+03:00"),
        3,
        Santral(1000 / 9.81, 1.0, 40),
        Rezervuar(22, 80, 22),
        np.roll(np.repeat(akis, 8), -kay).tolist(),
        np.roll(np.repeat(can, 8), -kay).tolist(),
        np.roll(plan["fiyat"], -kay).tolist(),
    )
    assert gelir == pytest.approx(planla(s).gelir_tl, rel=1e-6)


def cevrimsel_dp(debi, rez, akis, can, fiyat, dusu, kayip, nokta=161, tur=3):
    """Değişken düşülü yılın en iyi geliri: hacim ızgarasında, yıl kendini tekrarlayana dek geriye."""
    v = np.linspace(rez["min_hm3"], rez["maks_hm3"], nokta)
    brut = np.interp((v[:, None] + v[None, :]) / 2, *np.transpose(dusu)) - kayip
    anma = np.interp(v.mean(), *np.transpose(dusu)) - kayip
    f3, k = fiyat.reshape(-1, 3).mean(axis=1), 3 * 0.0036
    gelen = np.repeat(akis - can, 8)
    deger = np.zeros(nokta)
    for _ in range(tur):
        onceki = deger.copy()
        for i in range(len(f3) - 1, -1, -1):
            su = gelen[i] - (v[None, :] - v[:, None]) / k  # satır: başta, sütun: sonda
            guc = np.minimum(np.minimum(su, debi) * brut, debi * anma)
            deger = np.where(su >= -1e-9, 3 * f3[i] * guc + deger[None, :], -np.inf).max(axis=1)
    return (deger - onceki).max()


@pytest.mark.parametrize("maks, ust_dusu", [(5, 60), (9, 105)])
def test_degisken_dusulu_yil_dp_ile_ayni(maks, ust_dusu):
    akis = f.ay_serisi([9, 10, 22, 50, 58, 32, 14, 8, 7, 9, 10, 11])
    can, (fiyat, _) = np.full(365, 2.0), f.yil_fiyati(None, 2800)
    rez = {"min_hm3": 1, "maks_hm3": maks}
    dusu = [[v, 40 + (ust_dusu - 40) * (v - 1) / (maks - 1)] for v in np.linspace(1, maks, 9)]
    plan = f._yil_plani(40, rez, akis, can, fiyat, dusu, 2.0)
    # Su dengesi ve sınırlar
    hacim = plan["hacim_gun"]
    assert hacim.min() >= 1 - 1e-6 and hacim.max() <= maks + 1e-6
    giren = (akis - can).sum() * 0.0864
    assert plan["debi"].sum() * 0.0108 + plan["savak_hm3"].sum() == pytest.approx(giren)
    anma = (40 + ust_dusu) / 2 - 2
    guc = np.minimum(plan["debi"] * (plan["brut"] - 2.0), 40 * anma)
    gelir = 3 * (guc * plan["fiyat"]).sum()
    dp = cevrimsel_dp(40, rez, akis, can, fiyat, dusu, 2.0, nokta=321, tur=2)
    assert 0.995 * dp <= gelir <= 1.01 * dp  # ızgara, DP'yi biraz düşük gösterir
    assert plan["sabit_oran"] < 0.97


def test_suyun_esik_fiyati_ek_suyun_gelirine_esit():
    akis = f.ay_serisi([9, 10, 22, 50, 58, 32, 14, 8, 7, 9, 10, 11])
    can, (fiyat, _) = np.zeros(365), f.yil_fiyati(None, 2800)
    rez = {"min_hm3": 22, "maks_hm3": 80}

    def gelir(x):
        p = f._yil_plani(40, rez, x, can, fiyat)
        return 3 * (p["debi"] * p["fiyat"]).sum(), p["esik_tl_mwh"]

    for gun in (20, 240):
        ek = akis.copy()
        ek[gun] += 0.01
        fark = (gelir(ek)[0] - gelir(akis)[0]) / (0.01 * 24)  # TL / MWh (1 m3/s = 1 MW)
        assert fark == pytest.approx(gelir(akis)[1][gun], rel=0.02)


def test_goz_onune_alinan_seviye_tasarimda_da_ayni():
    egri = [[1, 80], [1.5, 100], [2, 112]]
    g = girdi(akis_m3s=[4, 6, 12, 18, 14, 8, 4, 3, 3, 4, 5, 5], dusu_egrisi=egri)
    g["santral"] |= {"makine": {"turbin_tipi": "francis", "boru_capi_m": 2, "boru_boyu_m": 600}}
    r = f.fizibilite(g)
    assert f.tasarim(g)["simdiki"]["npv_tl"] == pytest.approx(r["ekonomi"]["npv_tl"], rel=1e-9)
    assert r["enerji_mwh"] <= r["guc_mw"] * 8760
    assert r["seviye_kazanci"] > 0


def test_yere_gore_baraj_onerisi():
    """Haritasız V vadide hacim yüksekliğin 2,5. kuvvetiyle büyür."""
    g = girdi(yer=True, baraj={"tip": "beton", "yukseklik_m": 40, "tepe_boyu_m": 160})
    r = f.tasarim(g)["yer"]
    h, v = [x["yukseklik_m"] for x in r], [x["hacim_hm3"] for x in r]
    tam = g["baraj"]["yukseklik_m"]
    assert tam in h and max(h) == pytest.approx(1.4 * tam)
    for a, b in zip(h, v, strict=True):
        assert b == pytest.approx(g["rezervuar"]["maks_hm3"] * (a / tam) ** 2.5, rel=0.01)
    assert {x["tip"] for x in r} <= {"beton", "dolgu"}


def test_hafta_sonu_ucuzsa_golu_olan_santral_hafta_ici_calisir():
    """Hafta içi 2000, cumartesi 1500, pazar 1000 TL/MWh. Haftanın suyu beş güne yeter."""
    hafta = [2000] * 5 + [1500, 1000]
    ptf = {
        "ilk_gun": "2026-01-05T00:00+03:00",  # pazartesi; bu sekiz haftada resmî tatil yoktur
        "fiyat_tl_mwh": [float(x) for x in np.repeat(hafta * 8, 24)],
    }
    yil, kaynak = f.yil_fiyati(ptf, None)
    assert "hafta içi" in kaynak
    assert yil[:364].mean() == pytest.approx(12500 / 7, rel=1e-6)  # 52 tam haftanın ortalaması
    sali, cumartesi, pazar = yil[5, 0], yil[9, 0], yil[10, 0]  # yıl perşembe başlar
    assert (cumartesi / sali, pazar / sali) == pytest.approx((0.75, 0.5), rel=1e-6)

    def ortalama_satis(hacim):
        plan = f._yil_plani(
            14.0, {"min_hm3": 0, "maks_hm3": hacim}, np.full(365, 10.0), np.zeros(365), yil
        )
        return float((plan["debi"] * plan["fiyat"]).sum() / plan["debi"].sum())

    # Göl yoksa her gün aynı su satılır; haftalık göl varsa su beş iş gününe toplanır
    assert ortalama_satis(1e-6) == pytest.approx(12500 / 7, rel=1e-3)
    assert ortalama_satis(10.0) == pytest.approx(2000, rel=0.02)
    # Kısa geçmişte fark uygulanmaz
    kisa = ptf | {"fiyat_tl_mwh": ptf["fiyat_tl_mwh"][: 24 * 49]}
    yil, kaynak = f.yil_fiyati(kisa, None)
    assert "hafta içi" not in kaynak
    assert np.abs(np.diff(yil[:, 0])).max() < 30  # yalnız aydan aya yumuşak geçiş kalır
