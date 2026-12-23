"""Uç ve farklı sayılarla bütün hesaplar: sonuç sonlu, fizik sınırları içinde ve su dengesi kapalı."""

import math

import pytest

from hesplan import finansman, isletme
from hesplan import fizibilite as f
from hesplan.uygulama import model

AY_GUN = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
MEVSIM = [1 + math.sin(m / 6 * math.pi) for m in range(12)]

# ad: düşü m, türbin m3/s, verim, ortalama akış, en az ve en çok hacim hm3, tip, düşü eğrisi
DURUMLAR = {
    "mikro": (3, 0.1, 0.7, 0.05, 0, 0.0005, None, False),
    "nehir": (12, 300, 0.92, 150, 5, 6, "kaplan", False),
    "gölsüz": (60, 8, 0.9, 5, 1, 1, "francis", False),
    "kuru yaz": (90, 20, 0.9, 6, 2, 30, "francis", True),
    "yüksek düşü": (1200, 4, 0.88, 1.5, 0, 0.3, "pelton", True),
    "dev göl": (960, 636, 0.5, 31.8, 0, 25442, None, True),
    "kayıpsız": (100, 10, 1.0, 10, 0, 50, None, True),
}


def sonlu(x):
    if isinstance(x, dict):
        return all(map(sonlu, x.values()))
    if isinstance(x, list | tuple):
        return all(map(sonlu, x))
    return not isinstance(x, float) or math.isfinite(x)


@pytest.mark.parametrize("ad", DURUMLAR)
def test_uc_degerler(ad):
    h, q, verim, akis, en_az, en_cok, tip, egri = DURUMLAR[ad]
    aylik = [akis * m for m in MEVSIM]
    santral = {"net_dusu_m": h, "verim": verim, "turbin_maks_m3s": q}
    if tip:
        santral["makine"] = {"turbin_tipi": tip, "unite_sayisi": 2}
    g = {
        "santral": santral,
        "rezervuar": {"min_hm3": en_az, "maks_hm3": en_cok},
        "akis_m3s": aylik,
        "can_suyu_orani": 0.1,
        "ortalama_fiyat_tl_mwh": 2800,
        "kur_tl_usd": 51.4,
    }
    if egri:
        g["dusu_egrisi"] = [[en_az, 0.8 * h], [en_cok, 1.1 * h]]
    r = f.fizibilite(g)
    assert sonlu(r)
    # Enerji, gelen suyun en yüksek düşüden inerken verebileceğini geçemez
    su_m3 = sum(a * n for a, n in zip(aylik, AY_GUN, strict=True)) * 86400
    tavan = 1000 * 9.81 * su_m3 * h * (1.1 if egri else 1) * verim / 3.6e9
    assert 0 < r["enerji_mwh"] <= tavan * 1.001
    assert sonlu(finansman.santral_finansmani(g))

    t = g | {"gun": 7, "baslangic": "2027-02-26", "baslangic_hm3": (en_az + en_cok) / 2}
    v = isletme.takvim(t, model.calistir)
    assert sonlu(v)
    s = v["sonuc"]["santraller"][0]
    ort = sum(a * n for a, n in zip(aylik, AY_GUN, strict=True)) / 365
    can = sum(min(x["gelen_m3s"], 0.1 * ort) for x in v["gunler"]) * 0.0864
    giren = sum(x["gelen_m3s"] for x in v["gunler"]) * 0.0864
    cikan = (sum(s["turbin"]) + sum(s["savak"])) * 0.0036 + can
    fark = t["baslangic_hm3"] + giren - cikan - s["hacim"][-1]
    assert abs(fark) < 1e-4 * max(1, en_cok)
    assert all(en_az - 1e-3 * (1 + en_cok) <= x <= en_cok * 1.001 + 1e-6 for x in s["hacim"])
