"""Model denetimi. İhlaller bilerek kurulan planlardan, miktarları elle hesaplanır."""

from dataclasses import replace

import pytest

from hesplan import plan_denetimi
from hesplan.kaskat import Baglanti, Kaskat, simule_kaskat
from hesplan.makine import Makine
from hesplan.planlayici import planla_kaskat


@pytest.fixture
def denetle(ornek):
    """Gelen su 10 m3/s, göl 5 hm3 (1-9), türbin en çok 20 m3/s; 4 saat. Can suyu türbinden geçer."""

    def kur(turbin=(10,) * 4, savak=(0,) * 4, unite=None, santral=None, rezervuar=None):
        s = ornek(
            giris_m3s=(10,) * 4,
            can_suyu_m3s=(0,) * 4,
            fiyat_tl_mwh=(1000,) * 4,
            rezervuar={"min_hm3": 1, "maks_hm3": 9, "baslangic_hm3": 5, "son_min_hm3": 1}
            | (rezervuar or {}),
            santral={"turbin_maks_m3s": 20, "can_suyu_yolu": "turbin", "savak_maks_m3s": 50}
            | (santral or {}),
        )
        k = Kaskat("deneme", (s,), ())
        plan = simule_kaskat(k, [(turbin, savak) if unite is None else (turbin, savak, unite)])
        return {m["ad"]: m for m in plan_denetimi.denetle(k, plan)["maddeler"]}

    return kur


def test_sinirda_plan_gecer(denetle):
    d = denetle()
    # Elle hazırlanan planın en iyi olduğu bilinmez
    assert d.pop("En iyiye uzaklık")["durum"] == "belirsiz"
    assert {m["durum"] for m in d.values()} == {"gecti"}
    assert d["Su dengesi"]["deger"] < 1
    assert "Ünite süreleri" not in d  # makine tanımlı değil


@pytest.mark.parametrize(
    ("ad", "plan", "miktar"),
    [
        # 4. saatte 10 m3/s fazla
        ("Türbin debisi", {"turbin": (10, 10, 10, 30)}, 10),
        ("Savak kapasitesi", {"savak": (0, 55, 0, 0)}, 5),
        # Göl 4 saat dolar: 4 x 10 x 3600 = 144.000 m3; 5,1 hm3 sınırını 44.000 m3 aşar
        ("Göl sınırları", {"turbin": (0,) * 4, "rezervuar": {"maks_hm3": 5.1}}, 44_000),
        # 4 saat 20 m3/s: göl 144.000 m3 azalır, 5 hm3 istenir
        ("Dönem sonu gölü", {"turbin": (20,) * 4, "rezervuar": {"son_min_hm3": 5}}, 144_000),
    ],
)
def test_asim_kaldi_diye_ve_miktariyla_gorunur(denetle, ad, plan, miktar):
    d = denetle(**plan)
    assert d[ad]["durum"] == "kaldi"
    assert d[ad]["deger"] == pytest.approx(miktar, rel=1e-6)
    assert [k for k, m in d.items() if m["durum"] == "kaldi"] == [ad]


def test_erken_duran_unite_kalir(denetle):
    # En az 3 saat çalışmalıydı, 1 saat sonra durdu: 2 saat eksik
    makine = {"makine": Makine(en_az_calisma_saat=3)}
    d = denetle(turbin=(20, 0, 0, 0), unite=(1, 0, 0, 0), santral=makine)
    assert (d["Ünite süreleri"]["durum"], d["Ünite süreleri"]["deger"]) == ("kaldi", 2)


def test_bilinmeyen_belirsiz_kalir(denetle):
    d = denetle(
        santral={"savak_maks_m3s": None}, rezervuar={"dusu_egrisi": ((1, 78), (5, 80), (9, 82))}
    )
    assert d["Savak kapasitesi"]["durum"] == d["En iyiye uzaklık"]["durum"] == "belirsiz"


def test_cozulen_plan_gecer(ornek):
    k = Kaskat("örnek", (ornek(),), ())
    sonuc = plan_denetimi.denetle(k, planla_kaskat(k))
    assert "kaldi" not in {m["durum"] for m in sonuc["maddeler"]}
    assert sonuc["yontem"].startswith("Doğrusal")
    assert sonuc["maddeler"][-1]["durum"] == "bilgi"


@pytest.mark.parametrize(
    ("savak", "sinirlar", "durum", "asim"),
    [
        (40, (50, None), "belirsiz", None),  # ikinci santralin sınırı bilinmiyor
        (55, (50, None), "kaldi", 5),  # bilinen sınır aşıldıysa bilinmeyen onu gizlemez
        (40, (50, 50), "gecti", 0),
    ],
)
def test_kaskatta_savak_santral_santral_denetlenir(ornek, savak, sinirlar, durum, asim):
    a, b = (
        ornek(ad=ad, santral={"savak_maks_m3s": x})
        for ad, x in zip(("Üst", "Alt"), sinirlar, strict=True)
    )
    n = a.adim_sayisi
    k = Kaskat("ikili", (a, b), (Baglanti(1, (0,)),))
    plan = simule_kaskat(k, [((0,) * n, (savak,) + (0,) * (n - 1)), ((0,) * n, (0,) * n)])
    madde = {m["ad"]: m for m in plan_denetimi.denetle(k, plan)["maddeler"]}["Savak kapasitesi"]
    assert madde["durum"] == durum
    assert madde["deger"] == (None if asim is None else pytest.approx(asim))
    assert ("Alt" in madde["aciklama"]) == (durum == "belirsiz")


def test_uniteli_planda_uzaklik_bilgidir(ornek):
    # Üst sınır gelirin 1,2 katı: 0,2 / 1,2 = %16,67
    k = Kaskat("örnek", (ornek(santral={"makine": Makine()}),), ())
    plan = planla_kaskat(k)
    madde = plan_denetimi.denetle(k, replace(plan, ust_sinir_tl=1.2 * plan.gelir_tl))["maddeler"][
        -1
    ]
    assert (madde["durum"], madde["deger"]) == ("bilgi", pytest.approx(100 / 6))
