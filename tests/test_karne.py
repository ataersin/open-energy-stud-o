import numpy as np
import pytest

from hesplan import fiyat
from hesplan.uygulama import sunucu


def _gecmis():
    r = np.random.default_rng(3)
    saat = 2000 + 600 * np.sin((np.arange(24) - 12) * np.pi / 12)
    p = np.concatenate([saat + r.normal(0, 60, 24) + r.normal(0, 90) for _ in range(150)])
    return {"ilk_gun": "2026-03-01", "fiyat_tl_mwh": p.round(2).tolist()}


def test_karne_olculeri_bagimsiz_hesapla_ayni():
    g = _gecmis()
    r = sunucu.ISLEMLER["ptf_karne"]({"ptf": g})
    gercek, tahmin = np.asarray(r["gercek"], float), np.asarray(r["tahmin"], float)
    n = len(r["gunler"])
    assert gercek.ravel() == pytest.approx(np.asarray(g["fiyat_tl_mwh"])[-24 * n :], abs=0.01)
    assert np.asarray(r["gun_mae"]) == pytest.approx(np.abs(gercek - tahmin).mean(1), abs=0.5)
    # Yakalanan gelir: tahminin en pahalı 8 saati / gerçekten en pahalı 8 saat
    pay = sum(d[np.argsort(-t)[:8]].sum() for d, t in zip(gercek, tahmin, strict=True))
    assert r["gelir_orani"] == pytest.approx(pay / np.sort(gercek, 1)[:, -8:].sum(), abs=2e-3)
    assert r["gelir_orani"] <= 1


def test_karne_gelecegi_gormez():
    # Son günün gerçeği değişince o günün tahmini değişmemeli
    a, b = _gecmis(), _gecmis()
    b["fiyat_tl_mwh"][-24:] = [x * 3 for x in b["fiyat_tl_mwh"][-24:]]
    ta, tb = (fiyat.karne(fiyat.gecmis_kur(g), gun=10)["tahmin"][-1] for g in (a, b))
    assert np.asarray(ta) == pytest.approx(np.asarray(tb))
