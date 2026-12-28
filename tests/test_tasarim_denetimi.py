"""Tasarım denetimi (0067): sentetik dört örnek, bilerek bozuk bir örnek ve elle bulunan değerler."""

import copy
import math

import pytest

from hesplan import tasarim_denetimi as td
from hesplan.su_yolu import dalga_hizi, su_darbesi
from hesplan.su_yolu_onerisi import oner

BICIM = [0.9, 1, 1.4, 1.9, 1.6, 1, 0.6, 0.45, 0.45, 0.6, 0.9, 1.2]
# ad: (MW, düşü m, baraj m, göl hm3, ortalama akış m3/s, tip, boru boyu m)
ORNEKLER = {
    "barajli": (60, 120, 90, 150, 41, "francis", 448),
    "nehir": (12, 14, 12, 2, 65, "kaplan", 44),
    "yuksek": (25, 420, 15, 0.4, 4.9, "pelton", 3275),
    "kucuk": (3, 55, 10, 0.1, 4.7, "francis", 150),
}


def girdi(ad):
    mw, dusu, H, V, akis, tip, boy = ORNEKLER[ad]
    aylik = [akis * x for x in BICIM]
    alan = akis * 31.536 / 0.3
    hesap = {
        "santral": {
            "net_dusu_m": dusu,
            "verim": 0.9,
            "turbin_maks_m3s": mw * 1000 / (9.81 * dusu * 0.9),
            "makine": {
                "turbin_tipi": tip,
                "unite_sayisi": 2,
                "boru_boyu_m": boy,
                "yerel_kayip_k": 1.2,
            },
        },
        "rezervuar": {"min_hm3": 0.28 * V, "maks_hm3": V},
        "akis_m3s": aylik,
        "can_suyu_orani": 0.1,
        "baraj": {
            "tip": "dolgu" if H > 60 else "beton",
            "yukseklik_m": H,
            "tepe_boyu_m": 4 * H,
            "en_az_oran": 0.6,
            "ek_dusu_m": dusu - 0.8 * H,
        },
        "hat": {"kv": 34.5, "km": 10},
        "kur_tl_usd": 50,
        "ortalama_fiyat_tl_mwh": 2500,
    }
    boru = oner(hesap)["secilen"]["makine"]
    hesap["santral"]["makine"] |= {k: v for k, v in boru.items() if v is not None}
    return {
        "hesap": hesap,
        "dinamik": {},
        "govde": {},
        "taskin": {
            "cn": 78,
            "boy_km": 1.27 * alan**0.6,
            "egim": 0.02,
            "savak_genisligi_m": 20,
            "tepe_payi_m": 4,
            "hava_payi_m": 1,
            "tekerrur": 1000,
            "yagis_100_mm": 100,
            "yagis_carpani": 1.5,
            "alan_km2": alan,
            "taban_m3s": max(aylik),
            "gol_egrisi": [[V * (k / 20) ** 2.5, H * k / 20] for k in range(21)],
            "dolu_hm3": V,
        },
    }


def uygula(g, r):
    g = copy.deepcopy(g)
    g["hesap"]["santral"]["makine"] |= r["makine"]
    g["hesap"]["baraj"] |= r["baraj"]
    g["dinamik"] |= r["dinamik"]
    g["taskin"] |= r["taskin"]
    return g


@pytest.mark.parametrize("ad", ORNEKLER)
def test_ornek_santral_kendi_denetiminden_gecer(ad):
    g = girdi(ad)
    assert not all(x["tamam"] for x in td.denetle(g)["satirlar"])  # kendi hâliyle geçmiyordu
    y = uygula(g, td.tuttur(g))
    kotu = [x for x in td.denetle(y)["satirlar"] if x["tamam"] is not True]
    assert not kotu
    assert not td.tuttur(y)["degisen"]  # geçen tasarıma dokunulmaz


def test_basinc_ayri_hesapla_da_sinirin_icinde():
    """Dinamik ekranından ayrı olan, vanası düzgün kapanan boru hesabı."""
    g = girdi("kucuk")
    y = uygula(g, td.tuttur(g))
    m, s = y["hesap"]["santral"]["makine"], y["hesap"]["santral"]
    q = s["turbin_maks_m3s"] / (m.get("boru_adedi") or 1)
    d = su_darbesi(
        55,
        q,
        m["boru_capi_m"],
        150,
        0,
        dalga_hizi(m["boru_capi_m"], 0.01),
        y["dinamik"]["kapanma_s"],
    )
    assert d["yukselme_orani"] < 0.35


def test_bilerek_bozuk_ornek_satir_satir_yakalanir():
    g = girdi("barajli")
    m = g["hesap"]["santral"]["makine"]
    m |= {"boru_capi_m": 2.5, "boru_adedi": 1}
    g["hesap"]["baraj"] |= {"memba_egimi": 1.0, "mansap_egimi": 1.0}
    g["taskin"] |= {"savak_genisligi_m": 5}
    l = {x["ad"]: x for x in td.denetle(g)["satirlar"]}
    # Q = 60000 / (9,81 x 120 x 0,9) = 56,63 m3/s; V = Q / (pi 2,5² / 4) = 11,5 m/s
    assert 60000 / (9.81 * 120 * 0.9) / (math.pi * 2.5**2 / 4) == pytest.approx(11.54, abs=0.01)
    assert l["Borudaki su hızı"]["deger"] == "11,5 m/s"
    for ad in (
        "Borudaki su hızı",
        "Şebeke koparsa türbin hızının artışı",
        "1.000 yıllık taşkında baraj tepesine kalan",
        "Gövdenin kayma, devrilme ve deprem hesabı",
    ):
        assert l[ad]["tamam"] is False and l[ad]["neden"]


def test_sigmayan_savak_uygun_sayilmaz():
    g = girdi("nehir")
    g["taskin"]["savak_genisligi_m"] = 40  # tepe 48 m, %80'i 38,4 m
    [x] = [x for x in td.denetle(g)["satirlar"] if x["ad"] == "Savak genişliği"]
    assert x["tamam"] is False and x["sinir"] == "en çok 38,4 m"


def test_cozulemeyen_yuk_atma_oldugu_gibi_soylenir():
    g = girdi("kucuk")
    g["hesap"]["santral"]["makine"] |= {"boru_boyu_m": 2000, "boru_capi_m": 2.2}
    r = td.tuttur(g)
    assert "boru_capi_m" not in r["makine"] and not r["dinamik"]
    kotu = [x["ekran"] for x in td.denetle(uygula(g, r))["satirlar"] if x["tamam"] is False]
    assert "dinamik" in kotu


def test_haritadan_gelen_tepe_uzunlugu_degismez():
    g = girdi("nehir")
    g["hesap"]["baraj"] |= {"egri": [[0, 0], [12, 2]]}
    assert "tepe_boyu_m" not in td.tuttur(g)["baraj"]


@pytest.mark.parametrize("ek", [{"kapali_kapak": 0}, {"kapali_kapak": 1, "kapak_sayisi": 2}])
def test_hicbir_savak_yetmezse_olcu_yazilmaz(ek):
    g = girdi("barajli")
    # Göle sığmayacak kadar büyük taşkın: 200.000 km2, tekerrür 1.000 yıl
    g["taskin"] |= {"alan_km2": 200_000, "boy_km": 200, "yagis_100_mm": 400, "kapak_m": 3} | ek
    r = td.tuttur(g)
    assert "savak_genisligi_m" not in r["taskin"] and "kapak_m" not in r["taskin"]
    [x] = [x for x in td.denetle(uygula(g, r))["satirlar"] if x["ekran"] == "taskin"][:1]
    assert x["tamam"] is False and "2 km" in x["neden"]


@pytest.mark.parametrize(
    ("genislik", "adet"), [(600, 50), (612, 50), (740, 50), (751, None), (2500, None)]
)
def test_kapak_sayisi_taskin_hesabinin_sinirini_asmaz(genislik, adet):
    t = {"kapak_m": 3, "kapak_sayisi": 1, "kapali_kapak": 0, "savak_genisligi_m": 20}
    b = {"tepe_boyu_m": 3000, "tip": "beton", "yukseklik_m": 30}
    yaz = {"taskin": {}, "baraj": {}}
    td._savak(t, b, {"genislik_m": genislik}, yaz, [])
    assert yaz["taskin"].get("kapak_sayisi") == adet
    assert yaz["taskin"].get("savak_genisligi_m") == (genislik if adet else None)
