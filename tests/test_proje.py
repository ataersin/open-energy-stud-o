import json
import shutil

import pytest
from conftest import ORNEK

from hesplan.cli import main
from hesplan.ekonomi import Proje, degerlendir
from hesplan.kaskat import kaskat_oku
from hesplan.planlayici import planla_kaskat
from hesplan.proje import proje_oku
from hesplan.senaryo import SenaryoHatasi


@pytest.fixture
def dosya(tmp_path):
    for uzanti in (".json", ".csv"):
        shutil.copy(ORNEK.with_suffix(uzanti), tmp_path)

    def yaz(uretim, **degisen):
        veri = {
            "ad": "Deneme",
            "yatirim_tl": [1_000_000_000],
            "omur_yil": 30,
            "iskonto_orani": 0.08,
            "sabit_gider_tl_yil": 10_000_000,
            "uretim": uretim,
        }
        yol = tmp_path / "proje.json"
        yol.write_text(json.dumps(veri | degisen), encoding="utf-8")
        return yol

    return yaz


GUNLUK = {"senaryo_dosyasi": "tek_santral.json", "gelir_gerceklesme_orani": 0.8}


def test_plandan_yillik_gelir(dosya):
    g = proje_oku(dosya(GUNLUK | {"yila_olcekle": True}))
    # Elle: günde 1.542.602,88 TL ve 457,69536 MWh; düz işletmede 991.673,28 TL
    assert g.ana.yillik_enerji_mwh == pytest.approx(457.69536 * 365, rel=1e-6)
    gelir = lambda p: p.yillik_enerji_mwh * p.ortalama_fiyat_tl_mwh
    assert gelir(g.ana) == pytest.approx(0.8 * 1_542_602.88 * 365, rel=1e-6)
    assert gelir(g.duz) == pytest.approx(991_673.28 * 365, rel=1e-6)
    assert "%80" in g.notlar[0] and "24 saatlik" in g.notlar[1]


def test_kisa_senaryo_izinsiz_olceklenmez(dosya):
    with pytest.raises(SenaryoHatasi, match="yila_olcekle"):
        proje_oku(dosya(GUNLUK))


@pytest.mark.parametrize(
    ("uretim", "degisen", "mesaj"),
    [
        ({"senaryo_dosyasi": "tek_santral.json"}, {}, "gelir_gerceklesme_orani"),
        (GUNLUK | {"gelir_gerceklesme_orani": 85}, {}, "0 ile 1"),
        ({"yillik_enerji_mwh": 1}, {}, "ortalama_fiyat_tl_mwh"),
        ({"yillik_enerji_mwh": 1, "ortalama_fiyat_tl_mwh": 1}, {"yatirim_tl": 5}, "liste"),
        ({"yillik_enerji_mwh": 1, "ortalama_fiyat_tl_mwh": 1}, {"yatirim_usd": 5}, "yatirim_usd"),
        ({"yillik_enerji_mwh": 1, "ortalama_fiyat_tl_mwh": 1}, {"yenileme_tl": [5]}, "yenileme"),
        (None, {}, "uretim"),
    ],
)
def test_hatali_proje(dosya, uretim, degisen, mesaj):
    with pytest.raises(SenaryoHatasi, match=mesaj):
        proje_oku(dosya(uretim, **degisen))


@pytest.mark.parametrize(("vergi", "npv"), [(0.0, 8_276_463.37), (0.25, 1_521_793.36)])
def test_sam_ile_ayni_npv(vergi, npv):
    """NREL SAM (PySAM 8.0.0, Singleowner; borç, teşvik ve enflasyon sıfır, eşit amortisman)."""
    p = Proje("SAM", (30e6,), 30, 50_000, 80, 0.08, 600e3, vergi_orani=vergi)
    assert degerlendir(p).npv_tl == pytest.approx(npv, abs=0.01)


def test_yillik_ornek_komutla_calisir(tmp_path, capsys):
    assert main(["ekonomi", str(ORNEK.parent / "yatirim.json"), "--cikti", str(tmp_path)]) == 0
    assert "NPV" in capsys.readouterr().out
    rapor = (tmp_path / "yatirim" / "ekonomi.html").read_text(encoding="utf-8")
    assert "{{" not in rapor and "Düz işletme" in rapor
    kayit = json.loads((tmp_path / "yatirim" / "ekonomi.json").read_text(encoding="utf-8"))
    assert len(kayit["sonuc"]["yillar"]) == 42


def test_elle_yazilan_uretim_ve_hata_kodu(dosya, tmp_path, capsys):
    yol = dosya({"yillik_enerji_mwh": 100_000, "ortalama_fiyat_tl_mwh": 2000})
    assert main(["ekonomi", str(yol), "--cikti", str(tmp_path)]) == 0
    assert main(["ekonomi", str(dosya(GUNLUK)), "--cikti", str(tmp_path)]) == 1
    assert "yila_olcekle" in capsys.readouterr().err


def test_kaskat_dosyasi_ile_ekonomi():
    girdi = proje_oku(ORNEK.with_name("kaskat_yatirim.json"))
    plan = planla_kaskat(kaskat_oku(ORNEK.with_name("kaskat.json")))
    assert girdi.ana.yillik_enerji_mwh == pytest.approx(plan.enerji_mwh * 8760 / 48)
    assert len(girdi.notlar) == 2 and girdi.duz is not None
