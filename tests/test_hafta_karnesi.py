"""Haftalık karne (docs/kararlar/0060). Beklenen gelirler santralin sabit gücünden elle hesaplanır."""

import json
from dataclasses import replace
from datetime import datetime

import numpy as np
import pytest

from hesplan import hafta_karnesi, optimizasyon
from hesplan.denetim import SenaryoHatasi
from hesplan.planlayici import PlanBulunamadi

GUN = 7
# Tek yükte çalışan ünite: 10 m3/s, 50 m, verim 0,9 -> 4,4145 MW. Göl 10 saatlik su harcar.
MW = 9.81 * 10 * 50 * 0.9 / 1000
SU_SAAT = 0.036  # hm3
SAAT = 10


def girdi(adim=60, gider=0.0, **ek):
    makine = {
        "turbin_tipi": "sabit",
        "unite_sayisi": 1,
        "en_az_calisma_saat": 0,
        "en_az_durus_saat": 0,
        "en_az_debi_orani": 1.0,
        "start_gideri_tl": gider,
    }
    return {
        "santral": {"net_dusu_m": 50, "verim": 0.9, "turbin_maks_m3s": 10, "makine": makine},
        "rezervuar": {"min_hm3": 1.0, "maks_hm3": 9.0},
        "baslangic_hm3": 5.0,
        "son_hacim_hm3": 5.0 - SAAT * SU_SAAT,
        "akis_m3s": [1e-9] * 12,
        "can_suyu_orani": 1.0,
        "ptf": ek.pop("ptf"),
        "optimizasyon": {
            "zaman": "2026-03-02T00:00",
            "adim_dk": adim,
            "gun": GUN,
            "mod": "agresif",
            "baslatma": 24,
            "sakla": True,
        }
        | ek,
    }


def ptf(gunler):
    return {"ilk_gun": "2026-03-02T00:00+03:00", "fiyat_tl_mwh": np.ravel(gunler).tolist()}


def en_iyi_saatler(fiyat):
    return np.argsort(-np.ravel(fiyat), kind="stable")[:SAAT]


@pytest.fixture(scope="module")
def fiyatlar():
    r = np.random.default_rng(4)
    tahmin = r.permutation(np.arange(168) * 10.0 + 1000).reshape(GUN, 24)
    gercek = r.permutation(np.arange(168) * 10.0 + 1000).reshape(GUN, 24)
    return tahmin, gercek


@pytest.mark.parametrize("adim", [60, 30])
def test_kacan_gelir_ayni_suyla_elle_bulunanla_ayni(fiyatlar, adim):
    tahmin, gercek = fiyatlar
    r = optimizasyon.calistir(girdi(adim, ptf=ptf(tahmin)))
    kayit = json.loads(json.dumps(r["karne_kaydi"]))  # projede saklandığı gibi
    k = hafta_karnesi.karne({"kayit": kayit, "ptf": gercek.tolist()})
    secilen = en_iyi_saatler(tahmin)
    g = k["gelir"]
    assert g["beklenen_tl"] == pytest.approx(MW * tahmin.ravel()[secilen].sum(), rel=1e-6)
    assert g["plan_tl"] == pytest.approx(MW * gercek.ravel()[secilen].sum(), rel=1e-6)
    en_iyi = MW * gercek.ravel()[en_iyi_saatler(gercek)].sum()
    assert g["en_iyi_tl"] == pytest.approx(en_iyi, rel=1e-6)
    assert g["kacan_tl"] == pytest.approx(g["en_iyi_tl"] - g["plan_tl"])
    assert g["uretim_tl"] is None and g["kopya_tl"] is None
    gun = k["gunler"][2]
    assert gun["tarih"] == "2026-03-04"
    assert gun["mae"] == pytest.approx(sum(abs(a - b) for a, b in zip(tahmin[2], gercek[2])) / 24)
    assert gun["sapma"] == pytest.approx((sum(tahmin[2]) - sum(gercek[2])) / 24)
    esik = [sorted(x[2], reverse=True)[7] for x in (tahmin, gercek)]
    assert gun["pahali"] == sum(a >= esik[0] and b >= esik[1] for a, b in zip(tahmin[2], gercek[2]))
    assert sum(x["gercek_tl"] for x in k["gunler"]) == pytest.approx(g["plan_tl"], rel=1e-6)


def test_tahmin_tutarsa_kacan_yoktur(fiyatlar):
    r = optimizasyon.calistir(girdi(ptf=ptf(fiyatlar[0])))
    k = hafta_karnesi.karne({"kayit": r["karne_kaydi"], "ptf": fiyatlar[0].tolist()})
    assert k["gelir"]["kacan_tl"] == pytest.approx(0, abs=1)
    assert k["ozet"]["mae"] == 0 and k["ozet"]["pahali"] == 8


def test_onceki_hafta_kopyasi_ve_gercek_uretim(fiyatlar):
    tahmin, gercek = fiyatlar
    onceki = gercek[::-1]
    kayit = optimizasyon.calistir(girdi(ptf=ptf(tahmin)))["karne_kaydi"]
    uretim = np.full((GUN, 24), 0.5)
    k = hafta_karnesi.karne(
        {
            "kayit": kayit,
            "ptf": gercek.tolist(),
            "onceki_ptf": onceki.tolist(),
            "uretim_mw": uretim.tolist(),
        }
    )
    assert k["gelir"]["kopya_tl"] == pytest.approx(
        MW * gercek.ravel()[en_iyi_saatler(onceki)].sum(), rel=1e-6
    )
    assert k["gelir"]["uretim_tl"] == pytest.approx(0.5 * gercek.sum())


def test_hafta_bitmeden_kacan_gelir_soylenmez(fiyatlar):
    tahmin, gercek = fiyatlar
    kayit = optimizasyon.calistir(girdi(ptf=ptf(tahmin)))["karne_kaydi"]
    k = hafta_karnesi.karne({"kayit": kayit, "ptf": [*gercek[:3].tolist(), None, None, None, None]})
    assert k["gelir"] is None and k["ozet"]["gun"] == 3
    assert k["gunler"][3]["mae"] is None and k["gunler"][3]["plan_mwh"] >= 0


def test_acma_gideri_her_planda_dusulur(fiyatlar):
    """Dağınık saatlerdeki açılışların gideri gelirden çıkar; kaçan gelir hiç eksi olmaz."""
    tahmin, gercek = fiyatlar
    kayit = optimizasyon.calistir(girdi(gider=500.0, ptf=ptf(tahmin)))["karne_kaydi"]
    k = hafta_karnesi.karne({"kayit": kayit, "ptf": gercek.tolist()})
    acik = [d[0] > 0 for d in kayit["unite_debisi_m3s"]]
    acilis = sum(a and not b for a, b in zip(acik, [False, *acik]))
    ciro = MW * sum(p for a, p in zip(acik, gercek.ravel(), strict=True) if a)
    assert k["gelir"]["plan_tl"] == pytest.approx(ciro - 500 * acilis, rel=1e-6)
    assert k["gelir"]["kacan_tl"] >= 0


@pytest.mark.parametrize("bozuk", [[[1.0] * 24] * 6, [[1.0] * 23] * 7, [["a"] * 24] * 7])
def test_eksik_veya_bozuk_fiyat_reddedilir(fiyatlar, bozuk):
    kayit = optimizasyon.calistir(girdi(ptf=ptf(fiyatlar[0])))["karne_kaydi"]
    with pytest.raises(SenaryoHatasi):
        hafta_karnesi.karne({"kayit": kayit, "ptf": bozuk})


def test_istenmezse_kayit_donmez(fiyatlar):
    assert "karne_kaydi" not in optimizasyon.calistir(girdi(ptf=ptf(fiyatlar[0]), sakla=False))


@pytest.mark.parametrize(
    "simdi, bitti",
    [("2026-03-07T15:00", False), ("2026-03-08T23:59", False), ("2026-03-09T00:00", True)],
)
def test_fiyati_tam_ama_bitmemis_haftada_gelir_yok(fiyatlar, simdi, bitti):
    """2-8 Mart planı: son günün fiyatı 7 Mart'ta açıklanır, hafta 9 Mart 00:00'da biter."""
    kayit = optimizasyon.calistir(girdi(ptf=ptf(fiyatlar[0])))["karne_kaydi"]
    an = datetime.fromisoformat(simdi + "+03:00")
    k = hafta_karnesi.karne({"kayit": kayit, "ptf": fiyatlar[1].tolist()}, simdi=an)
    assert k["bitti"] is bitti and (k["gelir"] is not None) is bitti
    assert k["ozet"]["gun"] == 7


def test_karsi_plan_bulunamazsa_kacan_gelir_bilinmez(fiyatlar, monkeypatch):
    tahmin, gercek = fiyatlar
    kayit = optimizasyon.calistir(girdi(ptf=ptf(tahmin)))["karne_kaydi"]

    def bulamaz(*_):
        raise PlanBulunamadi("süre doldu")

    monkeypatch.setattr(optimizasyon, "_coz", bulamaz)
    g = hafta_karnesi.karne({"kayit": kayit, "ptf": gercek.tolist()})["gelir"]
    assert g["plan_tl"] == pytest.approx(MW * gercek.ravel()[en_iyi_saatler(tahmin)].sum())
    assert g["en_iyi_tl"] is g["kacan_tl"] is g["yakalanan"] is g["aralik"] is None


def test_en_iyi_plan_gercek_gideri_kullanir():
    """Koruyucu tür gideri iki kat sayar. Tahmin 5. günün 4 saatine 1.000 TL der; gerçekte orası 0, 3. günün
    4 saati 100 TL'dir. 4 x 4,4145 x 100 - 1.000 = 765,8 TL; iki kat giderle bu blok çalışmaya değmezdi."""
    tahmin, gercek = np.zeros((GUN, 24)), np.zeros((GUN, 24))
    tahmin[4, 10:14], gercek[2, 10:14] = 1000.0, 100.0
    g = girdi(gider=1000.0, ptf=ptf(tahmin), mod="koruyucu")
    g["son_hacim_hm3"] = 5.0 - 4 * SU_SAAT
    kayit = optimizasyon.calistir(g)["karne_kaydi"]
    assert kayit["hacim_hm3"][-1] == pytest.approx(5.0 - 4 * SU_SAAT)
    r = hafta_karnesi.karne({"kayit": kayit, "ptf": gercek.tolist()})["gelir"]
    assert r["plan_tl"] == pytest.approx(-1000)
    assert r["en_iyi_tl"] == pytest.approx(4 * MW * 100 - 1000, rel=1e-6)
    assert r["fazla_su_hm3"] == pytest.approx(0, abs=1e-9)


def test_kopya_en_iyiyse_onun_suyu_yazilir(fiyatlar, monkeypatch):
    """Fiyat hep eksi. Kopya hiç çalışmaz (0 TL, 0,36 hm3 fazla su); gerçek fiyatın çözümü yarıda kalmış
    sayılır ve kullanıcının planını döndürür."""
    kayit = optimizasyon.calistir(girdi(ptf=ptf(fiyatlar[0])))["karne_kaydi"]
    asil, sira = optimizasyon._coz, []

    def coz(i):
        sira.append(1)
        kotu = fiyatlar[0] if len(sira) == 2 else np.full((GUN, 24), -1.0)
        s = replace(i.senaryo, fiyat_tl_mwh=tuple(np.ravel(kotu).tolist()))
        return asil(replace(i, senaryo=s))

    monkeypatch.setattr(optimizasyon, "_coz", coz)
    eksi = [[-100.0] * 24] * GUN
    r = hafta_karnesi.karne({"kayit": kayit, "ptf": eksi, "onceki_ptf": eksi})["gelir"]
    assert (r["en_iyi"], r["aralik"]) == ("kopya", None)
    assert r["kacan_tl"] == pytest.approx(100 * MW * SAAT)
    assert r["fazla_su_hm3"] == pytest.approx(SAAT * SU_SAAT, rel=1e-4)


def test_eksi_fiyatta_en_iyi_planin_fazla_suyu_soylenir(fiyatlar):
    """Fiyat hep eksi çıkarsa en iyisi durmaktır: 10 saatin suyu gölde kalır ve ayrı yazılır."""
    kayit = optimizasyon.calistir(girdi(ptf=ptf(fiyatlar[0])))["karne_kaydi"]
    r = hafta_karnesi.karne({"kayit": kayit, "ptf": [[-100.0] * 24] * GUN})["gelir"]
    assert r["plan_tl"] == pytest.approx(-100 * MW * SAAT)
    assert r["en_iyi_tl"] == pytest.approx(0, abs=1e-6)
    assert r["fazla_su_hm3"] == pytest.approx(SAAT * SU_SAAT, rel=1e-4)
