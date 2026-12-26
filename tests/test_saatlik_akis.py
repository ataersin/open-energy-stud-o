"""Saatlik yağıştan saatlik gelen su. Beklenenler elle veya su dengesinden hesaplanır."""

from datetime import datetime, timedelta

import numpy as np
import pytest

from hesplan import saatlik_akis
from hesplan.senaryo import SenaryoHatasi
from hesplan.uygulama import cevrim_ici

ILK = datetime(2026, 3, 1)


def girdi(yagis, gunluk, alan=100.0, sicaklik=8.0, **ek):
    n = len(yagis)
    return {
        "hava": {
            "zaman": [(ILK + timedelta(hours=i)).isoformat() for i in range(n)],
            "yagis_mm": yagis,
            "sicaklik": [sicaklik] * n,
        },
        "gunluk": {
            "tarih": [(ILK + timedelta(days=i)).date().isoformat() for i in range(n // 24)],
            "orta": gunluk,
            "az": [x / 2 for x in gunluk],
            "cok": [x * 2 for x in gunluk],
        },
        "alan_km2": alan,
    } | ek


def test_gun_ortalamasi_gunluk_tahmindir():
    yagis = [0.0] * 96
    yagis[30:33] = [4.0, 6.0, 2.0]
    r = saatlik_akis.saatlik(girdi(yagis, [5, 9, 7, 6]))
    q = np.array(r["gelen_m3s"])
    assert q.reshape(-1, 24).mean(axis=1) == pytest.approx([5, 9, 7, 6])
    assert (q >= 0).all()
    assert np.array(r["gelen_cok_m3s"]) == pytest.approx(2 * q)


def test_yagmurun_suyu_alan_carpi_yagis_carpi_paydir():
    """10 mm, 100 km2, pay 0,4: 0,01 x 1e8 x 0,4 = 400.000 m3."""
    yagis = [0.0] * 120
    yagis[34] = 10.0
    r = saatlik_akis.saatlik(girdi(yagis, [50, 60, 60, 50, 50], akis_payi=0.4))
    assert sum(r["yagmurdan_m3s"]) * 3600 == pytest.approx(400_000)
    assert sum(r["ornek_m3s"]) * 3600 == pytest.approx(400_000)
    # Yağmurdan önce ek su yoktur
    assert max(r["yagmurdan_m3s"][:34]) == 0


def test_gecikme_toplanma_suresiyle_uzar():
    """SCS: tepe = 0,5 + 0,6 tc. tc 5 saatte 3,5; tc 20 saatte 12,5 saat."""
    yagis = [0.0] * 144
    yagis[0] = 1.0
    kisa = saatlik_akis.saatlik(girdi(yagis, [50] * 6, toplanma_saat=5))
    uzun = saatlik_akis.saatlik(girdi(yagis, [50] * 6, toplanma_saat=20))
    assert kisa["tepe_saat"] in (4, 5)
    assert uzun["tepe_saat"] in (13, 14)
    assert kisa["yarisi_saat"] < uzun["yarisi_saat"] < uzun["hepsi_saat"]
    # Pilgrim-McDermott, 100 km2: 0,76 x 100^0,38 = 4,374 saat
    assert saatlik_akis.toplanma_suresi(100) == pytest.approx(4.374, abs=0.001)


def test_gunluk_tahmin_artmiyorsa_su_cukurlasmaz():
    """Günlük su sabitken yağmurun payı en çok onda birdir; su yağmurdan önce belirgin azalmaz."""
    yagis = [0.0] * 120
    yagis[50] = 20.0
    q = np.array(saatlik_akis.saatlik(girdi(yagis, [30] * 5))["gelen_m3s"])
    assert q.min() > 0.8 * 30


def test_kar_hemen_akmaz():
    r = saatlik_akis.saatlik(girdi([3.0] * 48, [5, 5], sicaklik=-6))
    assert max(r["yagmurdan_m3s"]) == 0
    assert np.array(r["gelen_m3s"]) == pytest.approx(5)


def test_buyuk_yagmur_gunluk_suyu_asmaz():
    r = saatlik_akis.saatlik(girdi([20.0] * 48, [2, 2]))
    q = np.array(r["gelen_m3s"])
    assert (q >= 0).all()
    assert q.reshape(-1, 24).mean(axis=1) == pytest.approx([2, 2])


def test_beklenen_su_sifirken_cok_su_kaybolmaz():
    g = girdi([0.0] * 24, [0.0])
    g["gunluk"]["cok"] = [2.0]
    r = saatlik_akis.saatlik(g)
    assert sum(r["gelen_cok_m3s"]) * 3600 == pytest.approx(2 * 24 * 3600)  # 172.800 m3
    assert sum(r["gelen_m3s"]) == sum(r["gelen_az_m3s"]) == 0


def test_gecersiz_girdi():
    with pytest.raises(SenaryoHatasi, match="Yağış alanı"):
        saatlik_akis.saatlik(girdi([0.0] * 24, [1], alan=0))
    with pytest.raises(SenaryoHatasi, match="Toplanma"):
        saatlik_akis.saatlik(girdi([0.0] * 24, [1], toplanma_saat=1000))


def test_saatlik_hava_modellerin_ortalamasidir():
    zaman = [f"2026-03-0{g}T{h:02}:00" for g in (1, 2) for h in range(24)]
    v = {
        "hourly": {
            "time": zaman,
            "precipitation_ecmwf_ifs025": [1.0] * 24 + [None] * 24,
            "precipitation_gfs_seamless": [3.0] * 24 + [None] * 24,
            "temperature_2m_ecmwf_ifs025": [5.0] * 48,
        }
    }
    r = cevrim_ici.saatlik_coz(v)
    assert r["yagis_mm"] == [2.0] * 24  # modellerin bilmediği ikinci gün atılır
    assert r["zaman"][-1] == "2026-03-01T23:00"
    with pytest.raises(SenaryoHatasi):
        cevrim_ici.saatlik_coz({"hourly": {"time": []}})
