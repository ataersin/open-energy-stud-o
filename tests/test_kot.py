"""Göl kotları, işletme bandı ve suyun değeri: elle ve bağımsız yöntemle bulunan sonuçlar."""

import math

import numpy as np
import pytest
from scipy.optimize import linprog

from hesplan import isletme, kot, su_degeri
from hesplan.senaryo import SenaryoHatasi
from hesplan.uygulama import model

EGRI = [[v, 4 * v**0.5] for v in range(0, 101, 5)]
G = {
    "akis_m3s": [10.0] * 12,
    "can_suyu_orani": 0.0,
    "rezervuar": {"min_hm3": 25.0, "maks_hm3": 100.0},
    "turbin_maks_m3s": 20.0,
    "gol_egrisi": EGRI,
    "dere_kotu_m": 500.0,
    "ek_dusu_m": 30.0,
}
MEVSIM = [20.0] * 6 + [5.0] * 6


def test_sabit_akista_guvenli_debi_kurak_akistir():
    b = kot.bant(G | {"kurak_orani": 0.6, "guvenli_pay": 1.0})
    assert b["guvenli_m3s"] == pytest.approx(6.0, rel=1e-6)
    assert b["alt"] == pytest.approx(np.full(365, 25.0))
    assert b["ust"] == pytest.approx(np.full(365, 100.0))  # sulu yıl 15 m3/s, türbin 20


def test_alt_sinir_kurak_donemin_acigi_kadar():
    """Güvenli debiyle kurak yılı elle yürüt: alt sınırdan başlayan göl en az hacmin altına inmez,
    bir damla eksik başlayan iner."""
    g = G | {"akis_m3s": MEVSIM, "kurak_orani": 0.6}
    b, q = kot.bant(g), kot.ay_serisi(MEVSIM) * 0.6
    tepe = int(b["alt"].argmax())
    v = b["alt"][tepe] + np.cumsum((np.roll(q, -tepe) - b["guvenli_m3s"]) * 0.0864)
    assert v.min() == pytest.approx(25.0, abs=1e-6)
    assert 25 < b["alt"].max() <= 100
    assert (b["ust"] >= b["alt"]).all()


def test_benzetim_su_dengesi():
    q = kot.ay_serisi(MEVSIM)
    b = kot.bant(G | {"akis_m3s": MEVSIM})
    y = kot.isletme(q, q * 0.1, 20.0, 25.0, 100.0, b, 60.0)
    degisim = (q - y["turbin"] - y["savak"] - y["can"]) * 0.0864
    assert np.diff(y["hacim"]) == pytest.approx(degisim[:-1], abs=1e-9)
    assert y["hacim"].min() >= 25 - 1e-9 and y["hacim"].max() <= 100 + 1e-9


def test_dere_derinligi_manning_denklemini_saglar():
    y = float(kot.dere_derinligi(40.0, 20.0, 0.004, 0.035))
    alan = 20 * y
    assert alan * (alan / (20 + 2 * y)) ** (2 / 3) * math.sqrt(0.004) / 0.035 == pytest.approx(
        40, rel=1e-3
    )


def test_batiklik_gordon():
    """D = 2 m, V = 3 m/s: Fr = 3 / sqrt(9,81 * 2) = 0,677; yandan yaklaşımda 2,27 Fr D."""
    assert kot.batiklik(3 * math.pi, 2.0) == pytest.approx(2.27 * 0.6773 * 2, rel=1e-3)


def test_kotlar_ve_seyir():
    r = kot.kotlar(G | {"taskin_yukselme_m": 2.0, "hava_payi_m": 1.0, "olu_hacim_hm3": 4.0})
    k = {x["kod"]: x["kot_m"] for x in r["kotlar"]}
    assert k["maks"] == pytest.approx(540) and k["min"] == pytest.approx(520)
    assert k["kret"] == pytest.approx(543) and k["kuyruk"] == pytest.approx(470)
    # 25 hm3'ten 100 hm3'e net 15 m3/s: 75 / (15 * 0,0864) gün
    s = kot.seyir(G | {"gelen_m3s": 15.0, "giden_m3s": 0.0, "kot_m": 520.0, "gun": 100})
    assert s["sinira_gun"] == pytest.approx(75 / (15 * 0.0864))
    assert s["son_kot_m"] == pytest.approx(540) and s["yon"] == "dolar"
    assert kot.seyir(G | {"gelen_m3s": 5, "giden_m3s": 5, "kot_m": 530})["sinira_gun"] is None


@pytest.mark.parametrize("ek", [{"kot_m": 545.0}, {"gelen_m3s": -1}, {"gun": 0}])
def test_seyir_hatali_girdi(ek):
    with pytest.raises(SenaryoHatasi):
        kot.seyir(G | {"gelen_m3s": 15.0, "giden_m3s": 0.0, "kot_m": 530.0} | ek)


def plan(**ek):
    return isletme.takvim(
        {
            "gun": 7,
            "baslangic": "2026-07-10",
            "akis_m3s": MEVSIM,
            "can_suyu_orani": 0.0,
            "santral": {"net_dusu_m": 60, "verim": 0.9, "turbin_maks_m3s": 20.0},
            "rezervuar": G["rezervuar"],
            "ortalama_fiyat_tl_mwh": 2000,
        }
        | ek,
        model.calistir,
    )


def test_plan_kural_bandina_uyar():
    kural = {"kurak_orani": 0.6, "guvenli_pay": 1.0}
    b = kot.bant(G | {"akis_m3s": MEVSIM} | kural)
    alt = b["alt"][190:198].min()
    bas = float(b["alt"][190]) + 1.0
    serbest = plan(baslangic_hm3=bas, son_hacim_hm3=25.0)
    uyan = plan(baslangic_hm3=bas, son_hacim_hm3=25.0, kural=kural)
    assert serbest["gunler"][-1]["son_hacim_hm3"] < alt - 1  # serbest plan sınırın altına iner
    assert min(x["son_hacim_hm3"] for x in uyan["gunler"]) >= alt - 1e-6


def test_siniflar_ortalamayi_ve_olasiligi_korur():
    oran, gecis = su_degeri.siniflar(0.5, 0.8)
    assert oran.mean() == pytest.approx(1) and (np.diff(oran) > 0).all()
    assert gecis.sum(axis=1) == pytest.approx(np.ones(5))
    assert np.full(5, 0.2) @ gecis == pytest.approx(np.full(5, 0.2), abs=1e-3)
    assert su_degeri.siniflar(0.0, 0.8)[0] == pytest.approx(np.ones(5))


SU = {
    **{k: G[k] for k in ("can_suyu_orani", "rezervuar", "turbin_maks_m3s")},
    "akis_m3s": MEVSIM,
    "santral": {"net_dusu_m": 60, "verim": 0.9},
    "ortalama_fiyat_tl_mwh": 2000,
    "baslangic": "2026-07-10",
    "hacim_hm3": 60.0,
}


def test_belirsizlik_yoksa_dogrusal_programla_ayni():
    """Değişkenlik sıfırken yıllık gelir, aynı haftalık modelin döngüsel LP çözümüne eşittir."""
    m = su_degeri._Model(SU | {"akis_degisimi": 0.0})
    _, P = m.coz(np.ones(1), np.ones((1, 1)))
    yol = np.zeros((3 * 52, 1), int)
    toplam, *_ = m.benzet(P, yol, np.ones(1), 60.0)
    ilk, *_ = m.benzet(P, yol[:52], np.ones(1), 60.0)
    # LP: haftanın 168 saati fiyat sırasına göre 12 dilim
    f = np.diff(m.birikim, axis=1).reshape(52, 12, 14).mean(axis=2)
    dilim = 14 * 0.0036  # hm3 / (m3/s)
    n = 52 * 12
    A = np.zeros((52, n + 52 + 52))
    for h in range(52):
        A[h, h * 12 : h * 12 + 12] = dilim
        A[h, n + h], A[h, n + (h - 1) % 52] = 1, -1
        A[h, n + 52 + h] = 1
    c = np.r_[-(f.ravel() * 14 * m.mw_debi), np.zeros(104)]
    sinir = [(0, 20.0)] * n + [(25, 100)] * 52 + [(0, None)] * 52
    lp = linprog(c, A_eq=A, b_eq=m.q * m.k, bounds=sinir)
    assert float((toplam - ilk)[0]) / 2 == pytest.approx(-lp.fun, rel=0.01)


def test_su_degeri_ekrani():
    r = su_degeri.su_degeri(SU)
    assert r["sonuc"]["belirsiz"]["gelir_tl"] >= r["sonuc"]["ortalama"]["gelir_tl"] * 0.999
    dolu, bos = r["tablo"][0]["deger"], r["tablo"][-1]["deger"]
    assert all(a <= b + 1 for a, b in zip(dolu, bos, strict=True))  # dolu gölde su daha ucuz
    assert dolu[3] < dolu[8]  # bol su mevsiminde ucuz, kurak dönem başında değerli
    assert 0 <= r["calisma_saati"] <= 168


@pytest.mark.parametrize(
    "ek",
    [{"hacim_hm3": 5.0}, {"akis_surekliligi": 1.0}, {"rezervuar": {"min_hm3": 5, "maks_hm3": 5}}],
)
def test_su_degeri_hatali_girdi(ek):
    with pytest.raises(SenaryoHatasi):
        su_degeri.su_degeri(SU | ek)
