"""Formül kayıtları ve hesap izi. Beklenen sayılar elle hesaplanmıştır, gerekçesi yanındadır."""

import ast
import csv
import importlib
import json
import math
from pathlib import Path

import pytest
import test_kiyas

from hesplan import formuller
from hesplan.formuller import KAYITLAR
from hesplan.iz_rapor import deger, formul_csv, izler
from hesplan.kaskat import Baglanti, Kaskat, simule_kaskat
from hesplan.makine import Makine
from hesplan.rapor import html
from hesplan.senaryo import Santral
from hesplan.uygulama import depo, model

KOK = Path(__file__).parent.parent


@pytest.fixture(autouse=True)
def klasor(tmp_path, monkeypatch):
    monkeypatch.setenv("HESPLAN_KLASOR", str(tmp_path / "p"))


@pytest.mark.parametrize("k", KAYITLAR, ids=lambda k: k.kimlik)
def test_kayit_gercek_koda_belgeye_ve_teste_baglidir(k):
    for yol in k.islevler:
        modul, *adlar = yol.split(".")
        nesne = importlib.import_module(f"hesplan.{modul}")
        for ad in adlar:
            nesne = getattr(nesne, ad)
    assert (KOK / "docs" / "kararlar" / k.belge).exists()
    assert k.testler
    for test in k.testler:
        dosya, ad = test.split("::")
        if dosya.endswith("test_kiyas.py"):
            konu = ad.removeprefix("test_kiyas[").removesuffix("]")
            assert konu in {x.konu for x in test_kiyas.KIYASLAR}
        else:
            agac = ast.parse((KOK / dosya).read_text(encoding="utf-8"))
            assert ad in {x.name for x in agac.body if isinstance(x, ast.FunctionDef)}


def test_kimlikler_tektir():
    assert len({k.kimlik for k in KAYITLAR}) == len(KAYITLAR)


def tek_iz(santral, q, savak=0.0, unite=None, t=3, giris=10.0, can=2.0, **rez):
    s = test_kiyas.senaryo(santral, giris, can, **rez)
    planlar = [([q] * 24, [savak] * 24, *([[unite] * 24] if unite else []))]
    kaskat = Kaskat("x", (s,))
    r = simule_kaskat(kaskat, planlar).santraller[0]
    seri = {
        "turbin": r.turbin_m3s,
        "savak": r.savak_m3s,
        "hacim": r.hacim_hm3,
        "guc": r.guc_mw,
        "gelir": r.gelir_adim_tl,
        "unite": r.unite,
        "ustten": [0.0] * 24,
    }
    z = formuller.iz(kaskat, [seri], 0, t, r.gelir_tl)
    return {x["kimlik"]: x for x in z["satirlar"]}


def test_guc_dusu_ve_su_dengesi_elle():
    z = tek_iz(Santral(50, 0.9, 8), 8, savak=1)
    # 9,81 x 8 x 50 x 0,9 / 1000
    assert z["HES-GUC-01"]["sonuc"] == pytest.approx(3.5316, rel=1e-12)
    assert z["HES-GUC-01"]["degerler"] == [1000, 9.81, 8, 50, 0.9]
    assert z["HES-DUSU-01"]["sonuc"] == 50
    # Her saat 10 - 8 - 1 - 2 = -1 m3/s: dördüncü saatin başında 5 - 3 x 0,0036, sonunda 5 - 4 x 0,0036
    assert z["HES-SU-01"]["degerler"][0] == pytest.approx(4.9892, abs=1e-12)
    assert z["HES-SU-01"]["sonuc"] == pytest.approx(4.9856, abs=1e-12)
    assert z["HES-GELIR-01"]["sonuc"] == pytest.approx(7063.2, rel=1e-12)  # 3,5316 x 2000
    assert z["HES-PLAN-01"]["sonuc"] == pytest.approx(169516.8, rel=1e-12)
    assert all(x["tutuyor"] for x in z.values())
    assert "HES-KAYIP-01" not in z and "HES-KASKAT-01" not in z


def test_unite_verimi_ve_elle_yazilan_kayip():
    # Kıyas tablosundaki örnek: Q = 6 / 20, kayıp 8 x 0,3^2 = 0,72 m, verim 0,75
    z = tek_iz(Santral(100, 0.9, 20, makine=test_kiyas.OZEL), 6, unite=1)
    assert z["HES-KAYIP-04"]["sonuc"] == pytest.approx(0.72)
    assert z["HES-DUSU-01"]["sonuc"] == pytest.approx(99.28)
    assert z["HES-VERIM-01"]["sonuc"] == pytest.approx(0.75)
    assert z["HES-GUC-01"]["sonuc"] == pytest.approx(4.382716, rel=1e-6)
    assert all(x["tutuyor"] for x in z.values())


def test_boru_kaybinin_parcalari():
    # Kıyas tablosundaki boru: 20 m3/s, çap 2,5 m, boy 800 m, pürüz 0,5 mm, K 1,5, 20 °C
    boru = {"boru_capi_m": 2.5, "boru_boyu_m": 800, "boru_puruzlulugu_mm": 0.5}
    m = Makine("sabit", yerel_kayip_k=1.5, su_sicakligi_c=20, **boru)
    z = tek_iz(Santral(100, 0.9, 20, makine=m), 20, unite=1)
    # Hız 4,07437 m/s, hız yükü 0,846097 m; yerel 1,5 katı
    assert z["HES-KAYIP-03"]["sonuc"] == pytest.approx(1.269146, rel=1e-5)
    toplam = z["HES-KAYIP-01"]["sonuc"] + z["HES-KAYIP-03"]["sonuc"]
    assert toplam == pytest.approx(5.01553, rel=1e-3)
    assert z["HES-DUSU-01"]["sonuc"] == pytest.approx(100 - toplam)
    assert z["HES-KAYIP-02"]["yerine"] == pytest.approx(z["HES-KAYIP-02"]["sonuc"], rel=1e-9)
    assert all(x["tutuyor"] for x in z.values())


def test_degisken_dusu_ve_jenerator_siniri():
    egri = {"hacim": (0, 10, 5), "son_min_hm3": 0, "dusu_egrisi": ((0, 40), (10, 60))}
    z = tek_iz(Santral(60, 0.9, 10), 10, t=0, giris=0, can=0, **egri)
    # Adımın ortasında 5 - 0,018 = 4,982 hm3; düşü 40 + 2 x 4,982 = 49,964 m
    assert z["HES-DUSU-02"]["sonuc"] == pytest.approx(49.964)
    assert "uygulanmaz" in z["HES-GUC-02"]["not"]
    assert z["HES-GUC-02"]["sonuc"] == pytest.approx(4.41132156, rel=1e-9)
    z = tek_iz(Santral(45, 0.9, 10), 10, t=0, giris=0, can=0, **egri)
    # 45 m için anma gücü 9,81 x 10 x 45 x 0,9 / 1000
    # Suyun verdiği güç 9,81 x 10 x 49,964 x 0,9 / 1000; plandaki güç ikisinin küçüğüdür
    assert z["HES-GUC-01"]["sonuc"] == pytest.approx(4.41132156, rel=1e-9)
    assert z["HES-GUC-02"]["degerler"] == pytest.approx([4.41132156, 3.97305], rel=1e-9)
    assert z["HES-GUC-02"]["sonuc"] == pytest.approx(3.97305)
    assert "Jeneratör sınırı" in z["HES-GUC-02"]["not"] and z["HES-GUC-02"]["tutuyor"]


def test_sinir_uygulanmayan_dusude_guc_kesilmez():
    # Tek ünite yarım debide: ortak boru kaybı 12 x 0,5^2 = 3 m, 9,81 x 10 x 47 x 0,9 / 1000 = 4,14963 MW
    m = Makine("sabit", unite_sayisi=2, boru_kaybi_m=12)
    for egri in ({}, {"dusu_egrisi": ((0, 40), (10, 50))}):  # sabit düşü ve anma düşüsünün altı
        z = tek_iz(Santral(50, 0.9, 20, makine=m), 10, unite=1, t=0, giris=0, can=0, **egri)
        g = z["HES-GUC-02"]
        assert g["denklem"] == "P = P_h" and g["degerler"][1] is None and g["tutuyor"]
        assert "uygulanmaz" in g["not"]
        if not egri:
            assert g["sonuc"] == g["yerine"] == pytest.approx(4.14963)
        else:
            # Orta hacim 5 - 0,018 hm3: düşü 44,982, kayıptan sonra 41,982 m
            assert g["sonuc"] == pytest.approx(9.81 * 10 * 41.982 * 0.9 / 1000)


@pytest.mark.parametrize(("bas", "dusu"), [(1, 40), (9, 60)])
def test_egrinin_disinda_uc_deger_yazilir(tmp_path, bas, dusu):
    s = test_kiyas.senaryo(
        Santral(60, 0.9, 10), 5, 0, hacim=(0, 10, bas), dusu_egrisi=((2, 40), (8, 60))
    )
    kaskat = Kaskat("x", (s,))
    r = simule_kaskat(kaskat, [([5] * 24, [0] * 24)]).santraller
    formul_csv(izler(kaskat, r), [], tmp_path / "f.csv")
    with (tmp_path / "f.csv").open(encoding="utf-8-sig", newline="") as d:
        satirlar = [x for x in csv.DictReader(d, delimiter=";") if x["formul"] == "HES-DUSU-02"]
    x = {y["simge"]: y["deger"] for y in satirlar}
    assert {y["denklem"] for y in satirlar} == {"H₀ = a"}
    assert float(x["a"]) == float(x["H₀"]) == dusu and x["V_b"] == x["b"] == ""
    assert "eğrinin ucundaki" in satirlar[-1]["not"] and "kullanılmadı" in html(s, r[0], r[0])


@pytest.mark.parametrize(
    ("q", "sicaklik", "denklem"),
    [(20, 20, "1 / √f"), (0.003, 20, "f = 64 / Re"), (0.006, 20, "f = f₁")],
)
def test_surtunme_yazilan_denklem_ve_birimle_bulunur(tmp_path, q, sicaklik, denklem):
    """f, yalnız CSV'deki sayılar ve yazılan denklemle, motorun fonksiyonu çağrılmadan aranır."""
    boru = {"boru_capi_m": 2.5, "boru_boyu_m": 800, "boru_puruzlulugu_mm": 0.5}
    m = Makine("sabit", su_sicakligi_c=sicaklik, **boru)
    s = test_kiyas.senaryo(Santral(100, 0.9, 20, makine=m), 10, 0)
    kaskat = Kaskat("x", (s,))
    r = simule_kaskat(kaskat, [([q] * 24, [0] * 24, [1] * 24)]).santraller
    formul_csv(izler(kaskat, r), [], tmp_path / "f.csv")
    with (tmp_path / "f.csv").open(encoding="utf-8-sig", newline="") as d:
        satirlar = [x for x in csv.DictReader(d, delimiter=";") if x["formul"] == "HES-KAYIP-02"]
    x = {y["simge"]: float(y["deger"].replace(",", ".")) for y in satirlar}
    assert satirlar[0]["denklem"].startswith(denklem) and satirlar[0]["birim"] == "mm"

    def colebrook(re):  # ikiye bölme; ε mm, D m
        a, b = 1e-3, 1.0
        for _ in range(200):
            f = (a + b) / 2
            sag = -2 * math.log10(x["ε"] / (1000 * 3.7 * x["D"]) + 2.51 / (re * math.sqrt(f)))
            a, b = (f, b) if 1 / math.sqrt(f) > sag else (a, f)
        return f

    re = x["Re"]
    if re >= 4000:
        beklenen = colebrook(re)
    elif re <= 2300:
        beklenen = 64 / re
    else:
        f1 = 64 / 2300
        beklenen = f1 + (colebrook(4000) - f1) * (re - 2300) / 1700
        assert "Re = 4000" in satirlar[-1]["not"]
    assert x["f"] == pytest.approx(beklenen, rel=1e-8)


def test_kaskatta_ustten_gelen_su():
    ust = test_kiyas.senaryo(Santral(50, 0.9, 30), 10, 2)
    alt = test_kiyas.senaryo(Santral(30, 0.85, 40), 0)
    kaskat = Kaskat("x", (ust, alt), (Baglanti(3, (7.0,) * 3),))
    plan = simule_kaskat(kaskat, [([8.0] * 24, [1.0] * 24), ([10.0] * 24, [0.0] * 24)])
    seriler = json.loads(
        json.dumps(
            [
                {
                    "turbin": r.turbin_m3s,
                    "savak": r.savak_m3s,
                    "hacim": r.hacim_hm3,
                    "guc": r.guc_mw,
                    "gelir": r.gelir_adim_tl,
                    "ustten": g,
                }
                for r, g in zip(plan.santraller, plan.ustten_gelen_m3s, strict=True)
            ]
        )
    )
    for t, beklenen in ((2, 7.0), (3, 11.0)):  # önce geçmiş, sonra 8 + 1 + baypas 2
        z = {x["kimlik"]: x for x in formuller.iz(kaskat, seriler, 1, t, 0)["satirlar"]}
        assert z["HES-KASKAT-01"]["sonuc"] == z["HES-KASKAT-01"]["yerine"] == beklenen


@pytest.mark.parametrize("kod", ["yeni", "kaskat"])
def test_kayittaki_butun_adimlar_formullerle_tutar(kod):
    p = model.yeni_proje() if kod == "yeni" else depo.ornek_ac(kod)
    r = json.loads(json.dumps(model.calistir(p)))
    for i, s in enumerate(r["santraller"]):
        for t in range(len(s["guc"])):
            kotu = [x for x in model.hesap_izi(p, r, i, t)["satirlar"] if not x["tutuyor"]]
            assert kotu == [], (i, t)
    t = max(range(24), key=r["santraller"][0]["guc"].__getitem__)
    r["santraller"][0]["guc"][t] *= 1.001
    z = {x["kimlik"]: x["tutuyor"] for x in model.hesap_izi(p, r, 0, t)["satirlar"]}
    assert not z["HES-GUC-02"] and not z["HES-GELIR-01"] and z["HES-SU-01"]


def test_rapor_kunyesi_ve_formul_dosyasi():
    p = depo.ornek_ac("kaskat")
    r = model.simulasyon(p, [["olcum", "Gelen su", "Ölçüm <istasyonu>"]])
    kayit = {
        "ad": "Simülasyon 1",
        "senaryo": "Kurak",
        "zaman": "24.12.2026 21:00",
        "gelir_tl": r["ozet"]["gelir_tl"],
        "kunye": r["kunye"],
        "kaynaklar": r["kunye"]["kaynaklar"],
    }
    klasor = depo.disa_aktar(p, kayit)
    metin = (klasor / "rapor.html").read_text(encoding="utf-8")
    for x in (
        "HES-GUC-01",
        "HES-KASKAT-01",
        "Kurak",
        r["kunye"]["ozet"],
        "Ölçüm &lt;istasyonu&gt;",
    ):
        assert x in metin
    assert "Uyarı" not in metin and "tutmuyor" not in metin and "{{" not in metin
    with (klasor / "formuller.csv").open(encoding="utf-8-sig", newline="") as d:
        satirlar = list(csv.DictReader(d, delimiter=";"))
    guc = [x for x in satirlar if x["formul"] == "HES-GUC-02" and x["tur"] == "Sonuç"]
    assert len(guc) == 2 and guc[0]["birim"] == "MW"
    en_karli = max(range(48), key=r["santraller"][0]["gelir"].__getitem__)
    assert float(guc[0]["deger"].replace(",", ".")) == pytest.approx(
        r["santraller"][0]["guc"][en_karli], rel=1e-6
    )
    assert {x["tur"] for x in satirlar if x["simge"] == "Q_g"} == {"Ölçüm"}
    assert {x["tur"] for x in satirlar if x["simge"] == "Q_c"} == {
        "Girdi"
    }  # can suyu ölçüm değildir
    eski = kayit["kunye"] | {"motor": kayit["kunye"]["motor"] | {"parmak_izi": "eski"}}
    depo.disa_aktar(p, kayit | {"kunye": eski})
    assert "orijinal iz değildir" in (klasor / "rapor.html").read_text(encoding="utf-8")
    # Önceki raporun yatırım ve santral dosyaları kalmaz, kullanıcının kendi dosyası kalır
    kendi = ("notum.csv", "plan_1_notlar.csv", "plan_2026_arsiv.csv", "plan_2026.csv")
    for ad in ("ekonomi.html", "plan_9.csv", *kendi):
        (klasor / ad).write_text("eski", encoding="utf-8")
    depo.disa_aktar(p, kayit | {"gelir_tl": 1.0})
    adlar = {x.name for x in klasor.iterdir()}
    assert {"plan_1.csv", "plan_2.csv"} <= adlar
    assert all((klasor / ad).read_text(encoding="utf-8") == "eski" for ad in kendi)
    assert not adlar & {"ekonomi.html", "plan_9.csv"}
    assert "kayıtla aynı değil" in (klasor / "rapor.html").read_text(encoding="utf-8")


def test_degisken_dusu_raporda_dogru_anlatilir():
    s = test_kiyas.senaryo(
        Santral(60, 0.9, 10), 0, hacim=(0, 10, 5), son_min_hm3=0, dusu_egrisi=((0, 40), (10, 60))
    )
    kaskat = Kaskat("x", (s,))
    r = simule_kaskat(kaskat, [([10] * 24, [0] * 24)]).santraller
    metin = html(s, r[0], r[0])
    assert "göl seviyesine göre hesaplanır" in metin and "değişmez" not in metin
    assert izler(kaskat, r)[0]["zaman"] == "01.01 00:00"
    assert "49,964" in metin


@pytest.mark.parametrize(
    ("x", "yazi"),
    [
        (0, "0"),
        (5.0594, "5,0594"),
        (177992.64, "177.993"),
        (0.9, "0,9"),
        (0.0001234567, "0,0001235"),
        (-3.5, "-3,5"),
    ],
)
def test_deger_yazimi(x, yazi):
    assert deger(x) == yazi
