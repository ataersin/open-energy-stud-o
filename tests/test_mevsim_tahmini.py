"""Beklenen değerler, dizinin kurulduğu kuraldan elle bulunur (kararlar/0053)."""

import json
from datetime import date, timedelta

import numpy as np
import pytest

from hesplan.denetim import SenaryoHatasi
from hesplan.mevsim_tahmini import kayit, tahmin


def dizi(kat, ilk=date(1996, 1, 1), son=date(2026, 7, 1)):
    """Mevsimi olan akış x o günün katı; `son` günü dahil değildir."""
    gunler = [ilk + timedelta(days=i) for i in range((son - ilk).days)]
    yil = np.array([g.timetuple().tm_yday for g in gunler])
    mevsim = 20 + 10 * np.cos(2 * np.pi * (yil - 100) / 365.25)
    return mevsim * np.array([kat(g) for g in gunler])


def test_su_yili_boyunca_suren_sapma_tahmine_gecer():
    """Her su yılının (ekim-eylül) katı sabit: temmuz-eylül de o katla akar, ekimde yeni kat gelir."""
    uretec = np.random.default_rng(3)
    katlar = dict(zip(range(1995, 2027), np.exp(uretec.normal(0, 0.4, 32)), strict=True))
    katlar[2025] = 0.5
    q = dizi(lambda g: katlar[g.year if g.month >= 10 else g.year - 1])
    r = tahmin(date(1996, 1, 1), q.tolist())
    assert r["bugun"] == "2026-06-30" and r["aylar"][0]["ilk"] == "2026-07-01"
    assert r["aylar"][0]["son"] == "2026-07-30"
    olagan = dizi(lambda g: 1.0, date(2026, 7, 1), date(2026, 12, 28)).reshape(6, 30).mean(1)
    # Ceza, tahmini ortalamaya doğru çeker; yarı yarıya kuraklığın çoğu yine de görülmeli
    for k in (0, 1, 2):
        assert r["aylar"][k]["p50_m3s"] == pytest.approx(0.5 * olagan[k], rel=0.15)
        assert r["aylar"][k]["beceri"] > 0.8
    # Yeni su yılında geçmişin bilgisi yoktur
    for k in (4, 5):
        assert r["aylar"][k]["beceri"] < 0.1
        assert r["aylar"][k]["p50_m3s"] > 0.7 * olagan[k]


def test_bellegi_olmayan_akista_mevsim_normali_kullanilir_ve_aralik_tutar():
    """Her 30 günün katı bağımsız: beceri yoktur, %80 aralık logaritmik sapmanın 1,28 katıdır."""
    uretec, s = np.random.default_rng(5), 0.3
    kat = np.exp(uretec.normal(0, s, 400))
    ilk, son = date(1996, 1, 1), date(2026, 7, 1)
    # Dönem sınırları tahmin gününe denk gelir: 1 temmuzdan 30'ar gün
    q = dizi(lambda g: kat[(g - son).days // 30])
    r = tahmin(ilk, q.tolist())
    yarilar = [np.log(a["p90_m3s"] / a["p10_m3s"]) / 2 for a in r["aylar"]]
    assert np.mean(yarilar) == pytest.approx(1.2816 * s, rel=0.25)
    assert np.mean([a["beceri"] for a in r["aylar"]]) < 0.1
    assert np.mean([a["kapsama"] for a in r["aylar"]]) == pytest.approx(0.8, abs=0.12)


def test_bugunku_akis_tahmini_degistirir_ama_gecmisin_denemesini_degistirmez():
    kat = np.exp(np.random.default_rng(1).normal(0, 0.4, 40))
    kat[30] = 0.8  # 2026
    q = dizi(lambda g: kat[g.year - 1996])
    q2 = q.copy()
    q2[-90:] *= 1.5
    x, y = (tahmin(date(1996, 1, 1), z.tolist())["aylar"][0] for z in (q, q2))
    assert y["p50_m3s"] > 1.3 * x["p50_m3s"]
    assert y["beceri"] == pytest.approx(x["beceri"]) and y["yil"] == x["yil"]


def test_artik_gun_ve_kisa_bosluk():
    yg, q = kayit(date(2024, 2, 27), [1, 2, 9, 3, None, 5])  # 27, 28, 29 Şubat, 1, 2, 3 Mart
    assert yg.tolist() == [57, 58, 59, 60, 61]
    assert q.tolist() == [1, 2, 3, 4, 5]


def test_kuru_mevsimde_tahmin_sifir_ve_oran_yok():
    """Haziran-ekim her yıl kuru: 1 temmuzdan sonraki ilk dört dönem sıfır, son 30 günün oranı tanımsız."""
    q = dizi(lambda g: 0.0 if 6 <= g.month <= 10 else 1.0)
    r = tahmin(date(1996, 1, 1), q.tolist())
    assert r["son_30_gun_m3s"] == 0 and r["son_30_gun_orani"] is None
    for a in r["aylar"][:4]:  # 1 temmuz - 28 ekim
        assert a["normal_m3s"] == a["p10_m3s"] == a["p50_m3s"] == a["p90_m3s"] == a["beceri"] == 0
    olagan = dizi(lambda g: 1.0, date(2026, 11, 28), date(2026, 12, 28)).mean()
    assert r["aylar"][5]["p50_m3s"] == pytest.approx(olagan, rel=0.01)
    json.dumps(r, allow_nan=False)


@pytest.mark.parametrize(
    ("q", "hata"),
    [
        (lambda q: 0 * q, "hiç akış yok"),
        (lambda q: q[-9 * 365 :], "en az 12 yıllık"),
        (lambda q: np.r_[q[:-60], np.full(10, np.nan), q[-50:]], "son 90 gününde eksik"),
        (lambda q: -q, "negatif"),
    ],
)
def test_hatali_kayit(q, hata):
    with pytest.raises(SenaryoHatasi, match=hata):
        tahmin(date(2000, 1, 1), [None if np.isnan(x) else x for x in q(dizi(lambda g: 1.0))])
