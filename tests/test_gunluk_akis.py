"""Beklenen değerler 0040 kurallarından, test edilen fonksiyonlardan bağımsız hesaplanır."""

import re
from importlib.resources import files

import numpy as np
import pytest
from scipy.stats import lognorm
from test_fizibilite import girdi

from hesplan import fizibilite as f
from hesplan import gunluk_akis, risk
from hesplan.denetim import SenaryoHatasi
from hesplan.ekonomi import degerlendir
from hesplan.uygulama import cevrim_ici

GUN = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
MEVSIM = [9, 10, 22, 50, 58, 32, 14, 8, 7, 9, 10, 11]
GOLSUZ = {"min_hm3": 1, "maks_hm3": 1}


def ay_gunleri(cv, adet):
    """Ortalaması 1 olan ayın günleri, küçükten büyüğe (SciPy'nin lognormal dağılımından)."""
    if cv == 0:
        return np.ones(adet)
    x = lognorm.ppf((np.arange(adet) + 0.5) / adet, np.sqrt(np.log(1 + cv**2)))
    return x / x.mean()


def test_gunler_ay_ortalamasini_ve_dagilimi_korur():
    cv = [0.0, 0.2, 0.5, 1.0] * 3
    q = gunluk_akis.gunlere_dagit(np.full(365, 10.0), cv)
    for q_ay, c in zip(np.split(q, np.cumsum(GUN)[:-1]), cv, strict=True):
        np.testing.assert_allclose(np.sort(q_ay), 10 * ay_gunleri(c, len(q_ay)), rtol=1e-9)
    mevsimli = gunluk_akis.gunlere_dagit(f.ay_serisi(MEVSIM), cv)
    ortalama = [x.mean() for x in np.split(mevsimli, np.cumsum(GUN)[:-1])]
    np.testing.assert_allclose(ortalama, MEVSIM, rtol=1e-9)


def test_taskin_ani_yukselir_yavas_cekilir():
    q = gunluk_akis.gunlere_dagit(np.full(365, 10.0), [0.8] * 12)
    fark = np.diff(q)
    assert (fark < 0).sum() > 1.5 * (fark > 0).sum()
    assert fark.max() > -fark.min()


def test_golsuz_santralin_uretimi_ve_savagi_elle():
    # Türbin 10 m3/s geçirir; 1 m3/s = 9,81 x 100 x 0,9 / 1000 MW. s = 0,2: pay = 0,04 / 0,32
    r = f.fizibilite(
        girdi(rezervuar=GOLSUZ, akis_degisim={"gunluk": [0.6] * 12}, yil_katlari=[0.8, 1.2])
    )
    gunler = np.concatenate([ay_gunleri(0.6, n) for n in GUN])
    enerji = savak = 0.0
    for kat, pay in ((1, 0.75), (0.6, 0.125), (1.4, 0.125)):
        q = 10 * kat * gunler
        enerji += pay * np.minimum(q, 10).sum() * 24 * 0.8829
        savak += pay * np.maximum(q - 10, 0).sum() * 0.0864
    assert r["enerji_mwh"] == pytest.approx(enerji, rel=1e-6)
    assert sum(r["aylik"]["savak_hm3"]) == pytest.approx(savak, rel=1e-6)
    assert r["savak_orani"] == pytest.approx(savak / (10 * 365 * 0.0864), rel=1e-6)
    # Aylık tabloda su dengesi: gelen = türbin + savak (göl yok, can suyu 0)
    turbin = np.array(r["aylik"]["enerji_mwh"]) / 0.8829 * 0.0036
    kalan = np.array(r["aylik"]["gelen_hm3"]) - turbin - r["aylik"]["savak_hm3"]
    np.testing.assert_allclose(kalan, 0, atol=1e-5)


def test_akis_degisimi_verilmezse_akis_duzgun_kalir():
    r = f.fizibilite(girdi(rezervuar=GOLSUZ))
    assert r["enerji_mwh"] == pytest.approx(10 * 0.8829 * 8760, rel=1e-6)
    assert r["yillar"] == [(1.0, 1.0)]


@pytest.mark.parametrize(
    ("katlar", "sapma", "kurak"),
    [(None, 0.25, 0.6), ([0.8, 1.2], 0.2, 0.6), ([0.1, 1.9], 0.9, 0.1), ([0.0, 3.0], 0.95, 0.05)],
)
def test_yil_paylari_ortalamayi_ve_varyansi_korur(katlar, sapma, kurak):
    kat, pay = np.array(gunluk_akis.yil_paylari(katlar)).T
    assert pay.min() >= 0
    assert pay.sum() == pytest.approx(1)
    assert kat @ pay == pytest.approx(1)
    assert (kat - 1) ** 2 @ pay == pytest.approx(sapma**2)
    assert kat.min() == pytest.approx(kurak)


@pytest.mark.parametrize("savak_maks", [None, 5.0])
def test_akis_duyarliligi_butun_yillari_kaydirir(savak_maks):
    # Gölsüz, sabit 10 m3/s, türbin 10 m3/s, s = 0,25: yan pay 0,0625 / 0,32 = 0,1953125.
    # Ortalama türbin debisi 9,21875; %40 az suda 6 / 3,6 / 8,4; %40 çok suda 10 / 8,4 / 10 m3/s.
    # Savak 5 m3/s ise 1,96 kat akış sığmaz; o yılın üretimi 1,4 katlık yılınkidir, yine 10 m3/s.
    g = girdi(rezervuar=GOLSUZ, akis_degisim={"gunluk": [0] * 12})
    g["santral"]["savak_maks_m3s"] = savak_maks
    r, yan = f.fizibilite(g), 0.0625 / 0.32
    orta = 1 - 2 * yan
    assert r["savak_yetmeyen_kat"] == (savak_maks and pytest.approx(1.96))
    assert r["enerji_mwh"] == pytest.approx(9.21875 * 0.8829 * 8760, rel=1e-6)
    ad, az, cok = r["tornado"][0]
    assert ad == "Akış, %40"
    for npv, debi in (
        (az, 6 * orta + yan * (3.6 + 8.4)),
        (cok, 10 * orta + yan * (8.4 + 10)),
    ):
        mwh = debi * 0.8829 * 8760  # fiyat 2000 TL/MWh, gerçekleşme 1
        p = f.proje(g, r | {"enerji_mwh": mwh, "gelir_tl": mwh * 2000})
        assert npv == pytest.approx(degerlendir(p).npv_tl, rel=1e-5)


def test_ayni_yillar_tek_yil_sayilir():
    assert gunluk_akis.yil_paylari([1.0] * 5) == [(1.0, 1.0)]


def test_risk_yillarinin_ortalamasi_fizibiliteye_yakin():
    g = girdi(akis_m3s=MEVSIM, akis_degisim={"bolge": "marmara"})
    g["santral"]["turbin_maks_m3s"] = 35
    ortalama = np.mean(risk.risk(g)["enerji_mwh"])
    assert f.fizibilite(g)["enerji_mwh"] == pytest.approx(ortalama, rel=0.02)


@pytest.mark.parametrize("dusu", [None, [[1, 95], [2, 105]]])
def test_tasarim_ayni_boyutta_fizibiliteyle_ayni_npvyi_verir(dusu):
    g = girdi(akis_m3s=MEVSIM, akis_degisim={"bolge": "ege"}, dusu_egrisi=dusu)
    t = f.tasarim(g)
    npv = f.fizibilite(g)["ekonomi"]["npv_tl"]
    assert t["simdiki"]["npv_tl"] == pytest.approx(npv, rel=1e-9)
    # Tam hesaplanan her aday, o boyut yazılınca kârlılık ekranının gösterdiği sayıdır
    kesin = {}
    for n in t["noktalar"]:
        if n["tam"]:
            g["santral"]["turbin_maks_m3s"] = n["debi_m3s"]
            kesin[n["debi_m3s"]] = f.fizibilite(g)["ekonomi"]["npv_tl"]
            assert n["npv_tl"] == pytest.approx(kesin[n["debi_m3s"]], rel=1e-6)
    assert len(kesin) >= 4
    assert t["en_iyi"]["debi_m3s"] == max(kesin, key=kesin.get)
    assert t["en_iyi"]["npv_tl"] >= t["simdiki"]["npv_tl"]


def test_tasarim_boru_capinda_da_fizibiliteyle_ayni():
    g = girdi(akis_degisim={"bolge": "ege"})
    makine = {"turbin_tipi": "francis", "unite_sayisi": 1, "boru_boyu_m": 1500, "boru_capi_m": 2.0}
    g["santral"] |= {"makine": makine}
    t, kesin = f.tasarim(g), []
    for n in (n for n in t["noktalar"] if n["tam"]):
        boyut = {"turbin_maks_m3s": n["debi_m3s"], "makine": makine | {"boru_capi_m": n["cap_m"]}}
        npv = f.fizibilite(g | {"santral": g["santral"] | boyut})["ekonomi"]["npv_tl"]
        assert n["npv_tl"] == pytest.approx(npv, rel=1e-6)
        kesin.append((npv, n["debi_m3s"], n["cap_m"]))
    assert len({cap for _, _, cap in kesin}) >= 3
    assert (t["en_iyi"]["debi_m3s"], t["en_iyi"]["cap_m"]) == max(kesin)[1:]


def test_glofas_ay_ici_degisimi():
    # Ocak: ilk yıl 1 ve 3 (sapma/ortalama 0,5), ikinci yıl 10 ve 10 (0); kareli ortalama 0,5/√2
    gunler = [("2020-01-01", 1), ("2020-01-02", 3), ("2021-01-01", 10), ("2021-01-02", 10)]
    gunler += [(f"2020-{a:02d}-01", 4) for a in range(2, 13)]
    zaman, debi = zip(*gunler, strict=True)
    s = cevrim_ici.debi_coz({"daily": {"time": zaman, "river_discharge": debi}})
    assert s["gunluk_degisim"] == pytest.approx([0.5 / 2**0.5] + [0] * 11)


def test_ekrandaki_her_bolgenin_degisimi_var():
    js = (files("hesplan.uygulama") / "web/ekranlar.js").read_text("utf-8")
    bolum = js.split("export const REJIM = {")[1].split("\n};")[0]
    bolgeler = set(re.findall(r'(\w+): \["', bolum))
    assert len(bolgeler) == 9
    assert bolgeler | {"genel"} == set(gunluk_akis.BOLGE_DEGISIMI)
    assert gunluk_akis.ay_ici_degisim({"bolge": None}) == gunluk_akis.BOLGE_DEGISIMI["genel"]


@pytest.mark.parametrize("cv", [[0.1] * 11, [-0.1] * 12, [6] * 12, ["a"] * 12, [float("nan")] * 12])
def test_hatali_degisim(cv):
    with pytest.raises(SenaryoHatasi):
        f.fizibilite(girdi(akis_degisim={"gunluk": cv}))
