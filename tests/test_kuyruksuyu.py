"""Kuyruksuyu ve debi değişim hızı. Beklenen değerler Manning denkleminden elle ve sayımla bulunur."""

import itertools
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest
from scipy.optimize import linprog

from hesplan import fizibilite, gun_ici
from hesplan.denetim import SenaryoHatasi
from hesplan.iz_rapor import izler
from hesplan.kaskat import Kaskat, simule_kaskat
from hesplan.kuyruksuyu import Dere, dere_derinligi
from hesplan.makine import Makine, santral_gucu_mw
from hesplan.plan_denetimi import denetle
from hesplan.planlayici import planla
from hesplan.senaryo import Rezervuar, Santral, Senaryo
from hesplan.simulator import simule_et

TR = timezone(timedelta(hours=3))
# B = 20 m, √S / n = 0,05 / 0,05 = 1. Su 1 m derinken A = 20 m2, R = 20 / 22; 2 m derinken A = 40, R = 40 / 24
Q1, Q2 = 20 * (20 / 22) ** (2 / 3), 40 * (40 / 24) ** (2 / 3)  # 18,771 ve 56,229 m3/s
DERE = {"genislik_m": 20, "egim": 0.0025, "manning": 0.05, "ortalama_m3s": Q1}


def santral(tam=Q2, **makine):
    m = {"turbin_tipi": "sabit", "en_az_debi_orani": 0.1, "dere": DERE} | makine
    return Santral(50, 0.9, tam, makine=Makine(**m))


def senaryo(s, fiyat, giris, bas=1.0, en_az=0.0, en_cok=2.0, son=None):
    n = len(fiyat)
    return Senaryo(
        "deneme",
        datetime(2026, 1, 1, tzinfo=TR),
        1,
        s,
        Rezervuar(en_az, en_cok, bas, bas if son is None else son),
        (float(giris),) * n,
        (0.0,) * n,
        tuple(map(float, fiyat)),
    )


def test_derinlik_manning_denklemini_saglar():
    d = Dere(**DERE)
    assert d.derinlik(Q1) == pytest.approx(1) and d.derinlik(Q2) == pytest.approx(2)
    assert d.derinlik(0) == 0
    assert dere_derinligi(Q2, 20, 0.0025, 0.05) == pytest.approx(2, abs=1e-4)
    assert d.yukselme(Q2) == pytest.approx(1)
    assert d.yukselme(Q1 / 2) == 0  # az suda fazladan düşü sayılmaz


def test_tam_debide_guc_bir_metre_eksik_dusuyle():
    beklenen = 9.81 * Q2 * (50 - 1) * 0.9 / 1000
    assert santral_gucu_mw(santral(), Q2, 1) == pytest.approx(beklenen)
    # Farklı ünitelerde ve boru kaybıyla birlikte: 50 - 1 - 2 m
    u = [{"kimlik": k, "turbin_tipi": "sabit", "verim": 0.9, "debi_maks_m3s": Q2 / 2} for k in "AB"]
    s = Santral(50, 0.9, Q2, makine=Makine(uniteler=u, dere=Dere(**DERE), boru_kaybi_m=2))
    r = simule_et(senaryo(s, [1000], Q2), [Q2], [0], [(Q2 / 2, Q2 / 2)])
    assert r.guc_mw[0] == pytest.approx(9.81 * Q2 * 47 * 0.9 / 1000)


def test_pelton_kuyruksuyundan_etkilenmez():
    p = {"turbin_tipi": "pelton", "en_az_debi_orani": 0.1}
    dereli, deresiz = (Santral(400, 0.9, Q2, makine=Makine(**p, dere=d)) for d in (DERE, None))
    assert santral_gucu_mw(dereli, Q2, 1) == santral_gucu_mw(deresiz, Q2, 1)


def test_plan_suyu_yayarak_kuyruksuyunu_alcak_tutar():
    # İki eşit fiyatlı saatte 60 m3/s: verim sabitken bir saate toplamak yalnız düşü kaybettirir
    s = santral()
    plan = planla(senaryo(s, [1000, 1000], 30))
    guc = lambda q: santral_gucu_mw(s, q, 1)
    en_iyi = max(guc(q) + guc(60 - q) for q in np.arange(6, 54.01, 0.25))
    assert sum(plan.guc_mw) == pytest.approx(en_iyi, rel=1e-4)
    assert sum(plan.guc_mw) > guc(Q2)  # tek saatte tam yük daha az üretir


def test_yillik_hesapla_ayni_guc():
    # Yıllık hesap kuyruksuyunu kendi düşer; makineye yazılmış dere ikinci kez sayılmaz
    s = {
        "net_dusu_m": 50,
        "verim": 0.9,
        "turbin_maks_m3s": Q2,
        "makine": {"turbin_tipi": "sabit", "en_az_debi_orani": 0.1, "dere": DERE},
    }
    g = {
        "santral": s,
        "rezervuar": {"min_hm3": 1, "maks_hm3": 2},
        "akis_m3s": [Q1] * 12,
        "can_suyu_orani": 0,
        "ortalama_fiyat_tl_mwh": 2000,
        "gerceklesme_orani": 1,
        "kur_tl_usd": 50,
        "dere": {k: DERE[k] for k in ("genislik_m", "egim", "manning")},
    }
    beklenen = 9.81 * Q2 * 49 * 0.9 / 1000
    assert fizibilite.fizibilite(g)["guc_mw"] == pytest.approx(beklenen, rel=1e-4)


def test_hesap_izinde_kuyruksuyu():
    x = senaryo(santral(), [1000], Q2)
    kaskat = Kaskat("x", (x,))
    r = simule_kaskat(kaskat, [([Q2], [0.0], [1])]).santraller
    satirlar = {z["kimlik"]: z for z in izler(kaskat, r)[0]["satirlar"]}
    assert satirlar["HES-KUYRUK-01"]["sonuc"] == pytest.approx(1)
    assert satirlar["HES-DUSU-01"]["sonuc"] == pytest.approx(49)
    assert all(z["tutuyor"] for z in satirlar.values())


@pytest.mark.parametrize(
    ("degisen", "mesaj"),
    [({"genislik_m": 0.1}, "Dere genişliği"), ({"ortalama_m3s": -1}, "Ortalama akış")],
)
def test_dere_girdi_hatalari(degisen, mesaj):
    with pytest.raises(SenaryoHatasi, match=mesaj):
        Makine(dere=DERE | degisen)
    with pytest.raises(SenaryoHatasi, match="yarısını"):  # 1,5 m düşüde 1 m yükselme
        Santral(1.5, 0.9, Q2, makine=Makine(dere=DERE))


# ---- Debi değişim hızı ----
def rampali(rampa, **ek):
    m = {"en_az_debi_orani": 0.4, "en_az_calisma_saat": 1, "en_az_durus_saat": 1, "dere": None}
    return santral(tam=10, rampa_m3s_saat=rampa, **(m | ek))


@pytest.mark.parametrize("fiyat", [[1, 5, 2, 9, 3], [9, 1, 1, 8, 2], [3, 3, 9, 1, 1]])
def test_rampali_plan_sayimla_ayni(fiyat):
    """En az 4, en çok 10 m3/s; en az debinin üstü saatte en çok 2 m3/s değişir. 24 birim su var."""
    s, fiyat = rampali(2), [1000 * f for f in fiyat]
    su = 24 * 0.0036
    x = senaryo(s, fiyat, 0, bas=su, son=0.0)
    plan = planla(x)
    # Her açık-kapalı dizisi için ayrı doğrusal program: |üstü(t) - üstü(t-1)| <= 2, toplam su <= 24
    mw, en_iyi = 9.81 * 50 * 0.9 / 1000, 0.0
    fark = np.diff(np.eye(5), axis=0)
    for acik in itertools.product((0, 1), repeat=5):
        taban = 4 * np.array(acik)
        r = linprog(
            -mw * np.array(fiyat),
            A_ub=np.vstack([np.ones(5), fark, -fark]),
            b_ub=np.r_[24, 2 + fark @ taban, 2 - fark @ taban],
            bounds=[(4 * a, 10 * a) for a in acik],
        )
        if r.status == 0:
            en_iyi = max(en_iyi, -r.fun)
    assert not plan.ihlaller
    assert plan.gelir_tl == pytest.approx(en_iyi, rel=1e-4)
    serbest = planla(replace(x, santral=rampali(None)))
    assert serbest.gelir_tl >= plan.gelir_tl - 1e-6


def test_hizli_degisim_ihlal_olarak_gorunur():
    x = senaryo(rampali(2), [1000] * 3, 5)
    kaskat = Kaskat("x", (x,))
    r = simule_kaskat(kaskat, [([4.0, 10.0, 0.0], [0.0] * 3, [1, 1, 0])])
    # 0 -> 6 -> 0: sınırı 4 m3/s aşar. İlk adımın öncesi bilinmez, denetlenmez
    ihlal = [i for i in r.santraller[0].ihlaller if "hızlı" in i.tur]
    assert [(i.adim, i.miktar) for i in ihlal] == [(1, pytest.approx(4)), (2, pytest.approx(4))]
    (madde,) = [m for m in denetle(kaskat, r)["maddeler"] if m["ad"] == "Debi değişim hızı"]
    assert madde["durum"] == "kaldi"


def test_uzun_donemde_pencere_sinirinda_da_tutar():
    fiyat = [2000 + 1500 * np.sin(2 * np.pi * k / 24) for k in range(300)]
    fiyat[119:122] = [100, 9000, 100]  # pencere 120. adımda biter
    plan = planla(senaryo(rampali(1.5), fiyat, 5, bas=0.2, en_cok=0.4))
    assert not plan.ihlaller


def test_farkli_unitelerde_rampa():
    u = [
        {"kimlik": k, "turbin_tipi": "sabit", "verim": 0.9, "debi_min_m3s": a, "debi_maks_m3s": b}
        | {"en_az_calisma_saat": 1}
        for k, a, b in (("A", 4, 8), ("B", 3, 6))
    ]
    s = Santral(50, 0.9, 14, makine=Makine(uniteler=u, rampa_m3s_saat=2))
    x = senaryo(s, [1000, 9000, 1000, 5000], 7, bas=0.5, en_cok=1.0)
    plan = planla(x)
    assert not plan.ihlaller
    # İki ünite açıkken 7 m3/s tabanın üstü saatte 2 artar; pahalı saate tam yükle birden girilemez
    en_az = [
        sum(v["debi_min_m3s"] for v, q in zip(u, d, strict=True) if q > 0)
        for d in plan.unite_debisi_m3s
    ]
    ustu = np.array(plan.turbin_m3s) - en_az
    assert np.abs(np.diff(ustu)).max() <= 2 + 1e-6
    assert plan.turbin_m3s[1] > plan.turbin_m3s[0]


def test_gun_ici_plan_rampaya_uyar():
    g = {
        "santral": {
            "net_dusu_m": 100,
            "verim": 0.9,
            "turbin_maks_m3s": 20,
            "makine": {
                "turbin_tipi": "sabit",
                "unite_sayisi": 2,
                "en_az_debi_orani": 0.5,
                "rampa_m3s_saat": 2,
            },
        },
        "rezervuar": {"min_hm3": 1.0, "maks_hm3": 3.0},
        "hacim_hm3": 2.0,
        "son_hacim_hm3": 2.0,
        "akis_m3s": [9.0] * 12,
        "can_suyu_orani": 0,
        "ortalama_fiyat_tl_mwh": 2000,
        "bilinen_fiyat": [3000.0 if 17 <= k % 24 < 21 else 1000.0 for k in range(48)],
        "baslangic": "2026-03-10",
        "saat": 0,
        "unite": 0,
        "sure_saat": 24,
    }
    r = gun_ici.simdiki_plan(g)
    ustu = np.array(r["turbin"]) - 5 * np.array(r["unite"])
    assert np.abs(np.diff(ustu)).max() <= 2 + 1e-6
    assert max(r["turbin"]) == pytest.approx(20, abs=0.05)
