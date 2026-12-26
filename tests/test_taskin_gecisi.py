"""Beklenen değerler yayımlanmış örnekten, tablolardan veya ayrı bir çözümden gelir (kararlar/0052)."""

import math

import numpy as np
import pytest
from scipy.integrate import solve_ivp
from scipy.stats import genextreme
from test_taskin import girdi

from hesplan import taskin as t
from hesplan.denetim import SenaryoHatasi
from hesplan.taskin_frekansi import cozumle, debi

SAAT = 6.0 * np.arange(18)
GELEN = [42, 45, 57, 88, 147, 210, 272, 340, 350, 338, 314, 288, 263, 240, 198, 170, 143, 120]


def test_ders_notundaki_kapaksiz_savak_ornegi():
    """İTÜ su kaynakları ders notu 8, örnek 8.3: 6 saatlik adımla kapaksız savaktan geçiş."""
    hacim = [0, 1.23, 2.45, 3.72, 5.00, 6.30, 7.62, 8.97, 10.34, 11.73]  # eşiğin üstü, hm3
    kot = 100 + 0.3 * np.arange(10)
    egri = [[0, 90], *[[50 + v, z] for v, z in zip(hacim, kot, strict=True)]]
    # Tablodaki savak debileri C b = 91: 0,3 m'de 14,9; 2,7 m'de 405 m3/s
    assert [91 * h**1.5 for h in (0.3, 1.5, 2.7)] == pytest.approx([14.9, 167, 405], rel=0.01)
    q, h = t.otele(SAAT, np.array(GELEN, float), t.Gol(egri, 50), 91 / t.SAVAK_KATSAYISI)
    beklenen = [0, 10, 23, 42, 77, 130, 194, 261, 316, 334, 329, 311, 287, 264, 237, 205, 177, 151]
    assert q == pytest.approx(beklenen, abs=4)
    assert (q.argmax(), q.max()) == (9, pytest.approx(334, abs=3))
    assert h.max() == pytest.approx(2.4, abs=0.03)


def test_kapakli_savak_diferansiyel_denklemle_ayni():
    saat = np.arange(0, 60, 0.1)
    gelen = 20 + 900 * np.exp(-(((saat - 15) / 5) ** 2))
    savak, alan = t.Savak(15, 6, 2.1, 30), 1.5e6
    q, h = t.otele(saat, gelen, t.Gol([[0, 0], [30, 20], [60, 40]], 60), savak, -1.0)

    def turev(x, y):
        giren, en_cok = np.interp(x, saat * 3600, gelen), 2.1 * 15 * (max(y[0], 0) + 6) ** 1.5 + 30
        if y[0] < 0:
            cikan = 0.0
        elif y[0] < 1e-4 and giren < en_cok:  # göl dolu, kapak seviyeyi tutar
            cikan = giren
        else:
            cikan = en_cok
        return [(giren - cikan) / alan]

    c = solve_ivp(turev, (0, saat[-1] * 3600), [-1.0], t_eval=saat * 3600, max_step=20)
    assert h == pytest.approx(c.y[0], abs=0.02)
    # Göl dolana kadar su çıkmaz; dolduktan sonra ve kapasite aşılmadan giren kadar çıkar
    dolma = int(np.argmax(h >= 0))
    assert q[: dolma - 1].max() == 0
    tutan = (h == 0) & (np.arange(len(h)) > dolma)
    assert q[tutan] == pytest.approx(gelen[tutan], abs=6)
    # Su dengesi: giren - çıkan = gölde kalan. Hata, taşkın hacminin binde üçünü geçmez
    dt = 360
    biriken = ((gelen[1:] + gelen[:-1] - q[1:] - q[:-1]) / 2 * dt).sum()
    assert biriken == pytest.approx(alan * (h[-1] + 1), abs=3e-3 * gelen.sum() * dt)


def test_kapagi_acilmayan_savak_ve_gereken_genislik():
    tam = t.deneme(girdi(kapak_m=5, kapak_sayisi=4, savak_genisligi_m=16))["secili"]
    eksik = t.deneme(girdi(kapak_m=5, kapak_sayisi=4, savak_genisligi_m=16, kapali_kapak=1))
    uc = t.deneme(girdi(kapak_m=5, kapak_sayisi=3, savak_genisligi_m=12))["secili"]
    assert eksik["secili"]["yukselme_m"] == uc["yukselme_m"] >= tam["yukselme_m"]
    # Kapasite, izin verilen 3 m yükselmede: 2 x 12 x (3 + 5)^1,5 = 543,06 m3/s
    assert eksik["savak_kapasitesi_m3s"] == pytest.approx(543.06, abs=0.01)
    acik = t.deneme(girdi(savak_genisligi_m=4))["secili"]
    assert (
        t.deneme(girdi(savak_genisligi_m=4, bos_pay_m=3))["secili"]["yukselme_m"]
        < (acik["yukselme_m"])
    )
    with pytest.raises(SenaryoHatasi, match="Kapak sayısı"):
        t.deneme(girdi(kapak_m=5, kapak_sayisi=2, kapali_kapak=2))


def _kayit(ortalama, sapma, carpiklik, n=40):
    """Log10'larının ortalaması, sapması ve çarpıklığı istenen kayıt."""
    z = np.linspace(-1.5, 1.5, n)

    def olc(a):
        y = z + a * z**2
        y = (y - y.mean()) / y.std(ddof=1)
        return y, n * (y**3).sum() / ((n - 1) * (n - 2))

    alt, ust = -0.3, 0.3
    for _ in range(80):
        orta = (alt + ust) / 2
        alt, ust = (orta, ust) if olc(orta)[1] < carpiklik else (alt, orta)
    return 10 ** (ortalama + sapma * olc(alt)[0])


@pytest.mark.parametrize(("g", "k100"), [(-0.4, 2.029), (0, 2.326), (0.4, 2.615)])
def test_log_pearson_sikligi_yayimlanmis_tabloyla_ayni(g, k100):
    # Sıklık çarpanı K (Bulletin 17B tablosu), 100 yıl
    assert debi(_kayit(2.5, 0.2, g), "lp3", [100])[0] == pytest.approx(
        10 ** (2.5 + 0.2 * k100), rel=2e-3
    )


def test_gumbel_ve_lognormal_elle():
    x = np.r_[[100.0] * 10, [300.0] * 10]
    s = 100 * math.sqrt(20 / 19)
    # Gumbel: ortalama + K s, K100 = -(sqrt6/pi)(0,5772 + ln ln(100/99)) = 3,1367
    assert debi(x, "gumbel", [100])[0] == pytest.approx(200 + 3.1367 * s, rel=1e-4)
    ln = np.log10(x)
    assert debi(x, "lognormal", [100])[0] == pytest.approx(
        10 ** (ln.mean() + 2.3263 * ln.std(ddof=1)), rel=1e-4
    )


def test_gev_uretilen_kayittan_bulunur():
    x = genextreme.rvs(-0.15, loc=200, scale=60, size=20000, random_state=3)
    assert debi(x, "gev", [100, 1000]) == pytest.approx(
        genextreme.isf([0.01, 0.001], -0.15, loc=200, scale=60), rel=0.05
    )


def test_guven_araligi_kisa_kayitta_genis():
    uretec = np.random.default_rng(7)
    kisa, uzun = (10 ** uretec.normal(2.3, 0.25, n) for n in (15, 80))
    a, b = (cozumle(x.tolist(), [100, 1000]) for x in (kisa, uzun))
    for r in (a, b):
        secilen = r["debi_m3s"][r["secilen"]]
        assert r["alt_m3s"][0] < secilen[0] < r["ust_m3s"][0]
        assert r["uzaklik"][r["secilen"]] == min(r["uzaklik"].values()) < r["sinir"]
    genislik = [
        (r["ust_m3s"][0] - r["alt_m3s"][0]) / r["debi_m3s"][r["secilen"]][0] for r in (a, b)
    ]
    assert genislik[0] > genislik[1]
    with pytest.raises(SenaryoHatasi, match="en az 10 yıl"):
        cozumle([100.0] * 9, [100])


def test_kayittan_gelen_tepe_hidrografa_gecer():
    yillik = (10 ** np.random.default_rng(5).normal(2.0, 0.2, 30)).tolist()
    kayit = {"yillik_m3s": yillik, "dagilim": "gumbel", "anlik_carpani": 1.5}
    r = t.deneme(girdi(debi_kaydi=kayit))
    x = 1.5 * np.array(yillik)
    q100 = x.mean() + 3.1367 * x.std(ddof=1)
    assert r["secili"]["gelen_m3s"] == pytest.approx(q100, rel=1e-3)
    yagistan = t.deneme(girdi())["secili"]["gelen_m3s"]
    assert r["secili"]["yagistan_m3s"] == pytest.approx(yagistan)
    kapali = t.deneme(girdi(debi_kaydi=kayit | {"kullan": False}))
    assert kapali["secili"]["gelen_m3s"] == pytest.approx(yagistan)
    assert kapali["frekans"]["secilen"] == "gumbel"


def test_dolarken_kapaklar_gelenden_cok_acilmaz():
    """Gelen 5, tam açık kapaklar 6,4 m3/s geçirir: göl dolunca çıkan 5'i aşmaz, seviye yükselmez."""
    saat, gelen = np.arange(0, 400, 1.0), np.full(400, 5.0)
    savak = t.Savak(1.036, 2, 2.195)
    assert savak.en_cok(0) == pytest.approx(6.43, abs=0.01)
    q, h = t.otele(saat, gelen, t.Gol([[0, 0], [30, 20], [60, 40]], 60), savak, -0.5)
    dolma = 0.5 * 1.5e6 / 5 / 3600  # saat
    assert int(np.argmax(h >= 0)) == pytest.approx(dolma, abs=1)
    assert h.max() == 0 and q.max() == pytest.approx(5)


def test_kapak_adim_ortasinda_acilinca_su_dengesi():
    """1.000 m3 boş yer 1 m3/s ile 1.000 saniyede dolar; saatin kalan 2.600 saniyesinde 2.600 m3 çıkar."""
    saat, gelen, gol = np.array([0.0, 1.0]), np.ones(2), t.Gol([[0, 0], [1, 1]], 1)
    q, h = t.otele(saat, gelen, gol, t.Savak(1, 2), -0.001)
    assert h.tolist() == [-0.001, 0] and q.tolist() == [0, 1]
    assert t.cikan_hacim(saat, gelen, gol, h) == pytest.approx([2600])


def test_dolma_ani_adim_boyuna_bagli_degil():
    """Artan gelen, kapaksız ve kapaklı savak: saatlik çözüm, saniyelik basit toplama ile aynı yere varır."""
    saat = np.arange(0, 13.0)
    gelen = np.interp(saat, [0, 6, 12], [2, 40, 5])
    gol = t.Gol([[0, 0], [1, 1]], 1)  # 1 m = 1 hm3
    for savak in (t.Savak(4), t.Savak(4, 1.5)):
        _, h = t.otele(saat, gelen, gol, savak, -0.25)
        v, cikan = -0.25e6, 0.0
        for sn in range(12 * 3600):
            g = np.interp((sn + 0.5) / 3600, saat, gelen)
            kapasite = 2 * 4 * (max(v, 0) / 1e6 + savak.kapak_m) ** 1.5
            c = 0.0 if v < 0 else kapasite if v > 0 else min(g, kapasite)
            c = min(c, g + v) if v >= 0 else c  # göl dolu seviyenin altına boşaltılmaz
            v, cikan = v + g - c, cikan + c
        assert h[-1] == pytest.approx(v / 1e6, abs=0.004)
        assert t.cikan_hacim(saat, gelen, gol, h).sum() == pytest.approx(cikan, rel=0.01)


def test_yagis_hic_akmasa_da_kayittaki_tepe_korunur():
    """CN 60 ilk 33,9 mm'yi emer; 10 mm yağıştan akış çıkmaz. Tepe yine kayıttan gelir."""
    r = t.deneme(
        girdi(
            cn=60,
            yagis_100_mm=10,
            taban_m3s=0,
            debi_kaydi={"yillik_m3s": list(range(100, 130)), "dagilim": "gumbel"},
        )
    )
    # Gumbel, moment: ort 114,5, s 8,803, ölçek 6,864, konum 110,54; Q100 = 110,54 + 4,600 x 6,864
    assert r["secili"]["yagistan_m3s"] == 0
    assert r["secili"]["gelen_m3s"] == pytest.approx(142.1, abs=0.1)
    assert max(r["cikan_m3s"]) > 0 and np.isfinite(r["gelen_m3s"]).all()
    for s in r["ozet"]:
        assert s["gelen_m3s"] == pytest.approx(s["kayittan_m3s"])


def test_gol_tam_adim_sonunda_dolunca_sonraki_adim_yukselmez():
    """3.600 m3 boş yer 1 m3/s ile tam bir saatte dolar; ikinci saatte gelen 3.600 m3'ün hepsi çıkar."""
    saat, gelen = np.array([0.0, 1.0, 2.0]), np.ones(3)
    gol, savak = t.Gol([[0, 0], [0.0036, 1]], 0.0036), t.Savak(0.75, 1)  # kapasite 1,5 m3/s
    q, h = t.otele(saat, gelen, gol, savak, -1)
    assert h.tolist() == [-1, 0, 0] and q.tolist() == [0, 1, 1]
    assert t.cikan_hacim(saat, gelen, gol, h) == pytest.approx([0, 3600], abs=1e-6)
