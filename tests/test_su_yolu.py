import math

import pytest
from scipy.integrate import solve_ivp
from scipy.optimize import brentq

from hesplan import su_yolu
from hesplan.denetim import SenaryoHatasi


@pytest.mark.parametrize("re", [5e3, 1e5, 3e6, 2e8])
@pytest.mark.parametrize("puruz", [0, 1e-5, 1e-3, 0.03])
def test_colebrook_ayri_cozucuyle(re, puruz):
    def fark(f):
        return 1 / math.sqrt(f) + 2 * math.log10(puruz / 3.7 + 2.51 / (re * math.sqrt(f)))

    assert su_yolu.surtunme_katsayisi(re, puruz) == pytest.approx(brentq(fark, 1e-3, 0.5), rel=1e-7)


def test_laminer_ve_gecis():
    assert su_yolu.surtunme_katsayisi(1000, 0.01) == pytest.approx(0.064)
    f = [su_yolu.surtunme_katsayisi(r, 1e-4) for r in (2299.999, 2300.001, 3999.999, 4000.001)]
    assert f[0] == pytest.approx(f[1], rel=1e-4) and f[2] == pytest.approx(f[3], rel=1e-4)


def test_viskozite_tablo_degerleri():
    # Yaygın su tablosu: 5 C 1,519e-6, 20 C 1,004e-6, 40 C 0,658e-6 m2/s
    for t, nu in ((5, 1.519e-6), (20, 1.004e-6), (40, 0.658e-6)):
        assert su_yolu.viskozite(t) == pytest.approx(nu, rel=0.015)


def test_yerel_kayip():
    # 1 m çapta 3,1416 m3/s 4 m/s eder; K 1,5 kayıp 1,5 x 16 / 19,62 = 1,2232 m
    k = su_yolu.kayiplar(math.pi, 1, 1, 0.1, 1.5)
    assert k["hiz_m_s"] == pytest.approx(4)
    assert k["yerel_m"] == pytest.approx(1.2232, rel=1e-4)


BORU = {
    "brut_m": 100,
    "debi_m3s": 2 * math.pi,
    "cap_m": 2,
    "boy_m": 1000,
    "kayip_m": 1,
    "a": 1000,
}  # 2 m/s


def test_ani_kapanma_joukowsky():
    # a V / g = 203,9 m; dalganın gidip gelme süresi 2 s
    for sure in (0, 1.9):
        d = su_yolu.su_darbesi(kapanma_s=sure, **BORU)
        assert max(d["vana_m"]) - 100 == pytest.approx(203.9, rel=0.01)


def test_agir_kapanma_sikismayan_su_kolonu():
    """Dalga süresinden çok uzun kapanmada L/g dV/dt = H0 - H - kayıp, V = açıklık V0 kök(H / Hn)."""
    sure = 60

    def dv(t, y):
        aciklik = max(1 - t / sure, 1e-9)
        h = 99 * (y[0] / (2 * aciklik)) ** 2
        return [9.81 / 1000 * (100 - h - (y[0] / 2) ** 2)]

    c = solve_ivp(dv, (0, 0.98 * sure), [2.0], method="LSODA", rtol=1e-8, atol=1e-10)
    en_cok = max(99 * (v / (2 * (1 - t / sure))) ** 2 for t, v in zip(c.t, c.y[0], strict=True))
    d = su_yolu.su_darbesi(kapanma_s=sure, **BORU)
    assert max(d["vana_m"]) == pytest.approx(en_cok, abs=0.4)


def test_vana_oynamazsa_basinc_degismez():
    d = su_yolu.su_darbesi(kapanma_s=1e9, **BORU)
    assert max(d["vana_m"]) == pytest.approx(99, abs=1e-3) == min(d["vana_m"])


def test_kisa_boruda_yavas_kapanma_sonuna_kadar_hesaplanir():
    """20 m boru, 300 s kapanma: yükselme L V / (g T H) = 20 x 2 / (9,81 x 300 x 100) = 1,36e-4."""
    d = su_yolu.su_darbesi(**BORU | {"boy_m": 20, "kayip_m": 0.02}, kapanma_s=300)
    assert d["tamam"] and d["saat_s"][-1] >= 300
    assert d["yukselme_orani"] == pytest.approx(1.36e-4, rel=0.03)


def test_bitmeyen_hesap_sonuc_vermez():
    d = su_yolu.su_darbesi(**BORU | {"boy_m": 5}, kapanma_s=300)
    assert not d["tamam"] and d["yukselme_orani"] is None and d["en_dusuk_basinc_m"] is None
    with pytest.raises(SenaryoHatasi, match="basınç sonucu yok"):
        su_yolu.incele(G | {"boy_m": 1, "kapanma_s": 600})


def test_en_az_kapanma_izin_sinirinda():
    t = su_yolu.en_az_kapanma(0.3, **BORU)
    assert su_yolu.su_darbesi(kapanma_s=t, **BORU)["yukselme_orani"] <= 0.3
    assert su_yolu.su_darbesi(kapanma_s=0.95 * t, **BORU)["yukselme_orani"] > 0.3


G = {
    "debi_m3s": 20,
    "brut_m": 80,
    "cap_m": 2.6,
    "boy_m": 300,
    "puruzluluk_mm": 0.1,
    "kalinlik_mm": 12,
}


@pytest.mark.parametrize(
    "ek",
    [
        {},
        {"debi_m3s": 0.05, "cap_m": 0.2, "boy_m": 900, "brut_m": 400, "kalinlik_mm": 6},
        {"debi_m3s": 500, "brut_m": 12, "cap_m": 12, "boy_m": 30},
        {
            "debi_m3s": 8,
            "brut_m": 900,
            "cap_m": 1.3,
            "boy_m": 2500,
            "kalinlik_mm": 40,
            "kapanma_s": 0,
        },
        {"debi_m3s": 0.0002, "cap_m": 0.3, "boy_m": 10},
    ],
)
def test_sinir_degerlerde_sonuc_anlamli(ek):
    r = su_yolu.incele(G | ek)
    assert 0 <= r["kayip_m"] < (G | ek)["brut_m"] / 2
    assert 300 < r["dalga_hizi_m_s"] < 1440
    assert -1e-9 <= r["darbe"]["yukselme_orani"] <= r["joukowsky_m"] / (G | ek)["brut_m"] * 1.01
    kayip = [a + b for _, a, b in r["kayip_egrisi"]]
    assert kayip == sorted(kayip)


def test_hatali_girdi():
    with pytest.raises(SenaryoHatasi):
        su_yolu.incele(G | {"cap_m": 0})
    with pytest.raises(SenaryoHatasi, match="çapını büyütün"):
        su_yolu.incele(G | {"cap_m": 0.6})


def test_az_parcali_boru_yavas_kapanmada_ayni_basinci_verir():
    """Yavaş kapanmada parça sayısı azaltılır: 40 ve 8 parçanın ikisi de süreyi tamamlar."""
    ince, kaba = (
        su_yolu.su_darbesi(**BORU | {"boy_m": 100, "kayip_m": 0.1}, kapanma_s=60, parca=n)
        for n in (40, 8)
    )
    for d in (ince, kaba):
        assert d["tamam"] and d["saat_s"][-1] >= 60
    # L V / (g T) = 100 x 2 / (9,81 x 60) = 0,34 m; iki çözüm arasındaki fark bunun %5'inden az
    for ad in ("en_cok_m", "en_az_m"):
        assert kaba[ad][-1] == pytest.approx(ince[ad][-1], abs=0.05 * 0.34)
