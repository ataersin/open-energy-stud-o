"""İşletme masası: beklenen değerler elle hesaplandı."""

import numpy as np
import pytest

from hesplan import masa
from hesplan.senaryo import SenaryoHatasi
from hesplan.uygulama import depo


def plan(calisan, fiyat, gun=2, guc=10.0, hacim=None, **ek):
    g = np.zeros(24 * gun)
    g[list(calisan)] = guc
    v = np.full(24 * gun, 5.0) if hacim is None else hacim
    return {
        "fiyat": np.asarray(fiyat, float).tolist(),
        "guc": g.tolist(),
        "hacim": np.asarray(v, float).tolist(),
        "maks_hm3": 10.0,
        "guc_maks": 10.0,
        "mwh_hm3": 100.0,
    } | ek


def test_taban_fiyat_suyun_ertesi_gunku_degeri():
    # 18-21 arası 30 MWh; satılmazsa ertesi günün en pahalı üç boş saatine gider: 900, 800, 700
    fiyat = np.full(48, 100.0)
    fiyat[18:21] = 1000
    fiyat[[40, 41, 42]] = 900, 800, 700
    r = masa.teklif(plan(range(18, 21), fiyat, start_gideri_tl=600))
    (b,) = r["bloklar"]
    assert (b["bas"], b["son"], b["mwh"], b["blok"]) == (18, 21, 30.0, True)
    assert b["taban_tl_mwh"] == pytest.approx(800 + 600 / 30)
    assert b["beklenen_tl_mwh"] == pytest.approx(1000)
    assert r["lot"] == 300 and [x["saat"] for x in r["satirlar"]] == [18, 19, 20]


def test_gol_doluyken_su_yarina_kalmaz():
    fiyat = np.full(48, 100.0)
    fiyat[18:21] = 1000
    fiyat[[40, 41, 42]] = 900, 800, 700
    # Gölde 0,1 hm3 = 10 MWh yer var: 10 MWh 900'e, kalan 20 MWh göl dolmadan önceki 100'lük saatlere
    r = masa.teklif(plan(range(18, 21), fiyat, hacim=np.full(48, 9.9)))
    (b,) = r["bloklar"]
    assert b["taban_tl_mwh"] == pytest.approx((10 * 900 + 20 * 100) / 30, abs=0.11)
    assert b["saklanan"] == pytest.approx(1)
    # Boş saat yoksa satılmayan suyun değeri yoktur
    dolu = plan(range(48), fiyat, hacim=np.full(48, 10.0))
    assert masa.teklif(dolu)["bloklar"][0]["taban_tl_mwh"] == 0


def test_kisa_calisma_saatlik_ve_uc_kat_kurali():
    fiyat = np.full(48, 500.0)
    g = plan((), fiyat)
    g["guc"][5:7] = [10, 10]
    g["guc"][12:18] = [2, 2, 2, 9.99, 10, 10]  # üç kattan büyük sıçrama bloğu böler
    r = masa.teklif(g)
    assert [(b["bas"], b["son"], b["blok"]) for b in r["bloklar"]] == [
        (5, 7, False),
        (12, 15, True),
        (15, 18, True),
    ]
    assert r["satirlar"][5]["mwh"] == 9.9  # lota aşağı yuvarlanır
    assert masa.teklif(plan((), fiyat))["satirlar"] == []


def gun(**ek):
    sabit = {"plan_mw": [10.0] * 24, "plan_fiyat": [900.0] * 24, "ptf": [1000.0] * 24}
    sabit["tarih"] = "2026-12-10"
    return sabit | {"gercek_mw": [10.0] * 24} | ek


def test_plan_tutarsa_dengesizlik_yok():
    r = masa.gerceklesen(gun())
    assert r["dengesizlik_tl"] == 0
    assert (r["plan_tl"], r["gercek_tl"]) == (216_000, 240_000)
    assert r["fiyat_etkisi_tl"] == 24_000


def test_dengesizlik_bedeli_sistemin_yonune_gore():
    # Eksik 1 MWh, sistem açık: 1100 x 1,06 = 1166 öder; PTF'ye göre kayıp 166
    # Fazla 1 MWh, sistem açık: 1000 x 0,97 = 970 alır; kayıp 30
    gercek, smf = [10.0] * 24, [1000.0] * 24
    gercek[0], gercek[1], smf[0], smf[1] = 9.0, 11.0, 1100.0, 1100.0
    # Eksik 1 MWh, sistem fazla: 1000 x 1,03; kayıp 30. Fazla 1 MWh: 800 x 0,94 = 752; kayıp 248
    gercek[2], gercek[3], smf[2], smf[3] = 9.0, 11.0, 800.0, 800.0
    r = masa.gerceklesen(gun(gercek_mw=gercek, smf=smf))
    assert r["dengesizlik_tl"] == pytest.approx(166 + 30 + 30 + 248)
    assert r["gercek_tl"] == pytest.approx(240_000 - 1166 + 970 - 1030 + 752)
    toplam = r["plan_tl"] + r["fiyat_etkisi_tl"] + r["uretim_etkisi_tl"] - r["dengesizlik_tl"]
    assert r["gercek_tl"] == pytest.approx(toplam)


def tesis(unite, maks_hm3, akis):
    return {
        "santral": {
            "net_dusu_m": 50.0,
            "verim": 0.9,
            "turbin_maks_m3s": 20.0,
            "makine": {"unite_sayisi": unite, "turbin_tipi": "sabit"},
        },
        "rezervuar": {"min_hm3": 1.0, "maks_hm3": maks_hm3},
        "akis_m3s": akis,
        "can_suyu_orani": 0.0,
        "ortalama_fiyat_tl_mwh": 2000.0,
    }


def test_bakim_suyun_az_oldugu_aya_duser():
    akis = [18, 18, 20, 20, 20, 15, 6, 4, 4, 6, 12, 16]
    iki = masa.bakim(tesis(2, 1.5, akis) | {"bakim_gun": 14})
    assert iki["en_iyi"]["tarih"][:2] in ("07", "08", "09", "10")
    assert iki["en_kotu"]["tarih"][:2] in ("02", "03", "04", "05")
    # Kurak ayda tek ünite bütün suyu alır; tek üniteli santralde aynı su boşa akar
    tek = masa.bakim(tesis(1, 1.5, akis) | {"bakim_gun": 14})
    assert iki["en_iyi"]["kayip_tl"] < 0.2 * tek["en_iyi"]["kayip_tl"]
    # Üst sınır: tek ünitede kayıp, 14 gün tam debinin gelirini geçemez (en yüksek saat fiyatıyla)
    assert tek["en_kotu"]["kayip_tl"] < 9.81 * 20 * 50 * 0.9 / 1000 * 24 * 14 * 2000 * 1.6


@pytest.mark.parametrize(
    ("is_", "girdi"),
    [
        (masa.gerceklesen, gun(gercek_mw=[1.0] * 23)),
        (masa.gerceklesen, gun(gercek_mw=[-1.0] * 24)),
        (masa.teklif, plan((), [1.0] * 48) | {"guc_maks": 0}),
        (masa.bakim, tesis(1, 2.0, [5] * 12) | {"bakim_gun": 0}),
    ],
)
def test_hatali_girdi(is_, girdi):
    with pytest.raises(SenaryoHatasi):
        is_(girdi)


def test_belge_yalniz_rapor_klasorune_yazilir(tmp_path, monkeypatch):
    monkeypatch.setenv("HESPLAN_KLASOR", str(tmp_path))
    yol = depo.belge_yaz("Deneme", "teklif.csv", "Gün;Çark\r\n")
    assert yol.read_bytes().startswith(b"\xef\xbb\xbf") and yol.is_relative_to(tmp_path)
    for ad in ("../x.csv", "a/b.html", "x.exe", "..\\x.csv"):
        with pytest.raises(SenaryoHatasi):
            depo.belge_yaz("Deneme", ad, "")
