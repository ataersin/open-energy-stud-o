import json
import re
import shutil

import pytest
from conftest import ORNEK

from hesplan.cli import main
from hesplan.kaskat import kaskat_oku
from hesplan.senaryo import SenaryoHatasi


@pytest.fixture
def dosya(tmp_path):
    for yol in ORNEK.parent.glob("kaskat*"):
        shutil.copy(yol, tmp_path)

    def degistir(**alt):
        yol = tmp_path / "kaskat.json"
        veri = json.loads(yol.read_text(encoding="utf-8"))
        veri["santraller"][1] |= alt
        silinen = [k for k, v in alt.items() if v is None]
        for k in silinen:
            del veri["santraller"][1][k]
        yol.write_text(json.dumps(veri), encoding="utf-8")
        return yol

    return degistir


def test_gecmis_tek_sayi_veya_liste(dosya):
    assert kaskat_oku(dosya()).baglantilar[0].gecmis_birakilan_m3s == (30, 30, 30)
    yol = dosya(gecmis_birakilan_m3s=[1, 2, 3])
    assert kaskat_oku(yol).baglantilar[0].gecmis_birakilan_m3s == (1, 2, 3)


@pytest.mark.parametrize(
    ("alt", "mesaj"),
    [
        ({"gecmis_birakilan_m3s": None}, "yazılmalı"),
        ({"gecmis_birakilan_m3s": [1, 2]}, "3 adım"),
        ({"gecmis_birakilan_m3s": "çok"}, "gecmis_birakilan_m3s"),
        ({"ulasim_saat": 2.5}, "katı"),
        ({"ulasim_saat": -1}, "katı"),
        ({"ulasim_saat": None}, "ulasim_saat"),
        ({"gecikme": 3}, "gecikme"),
    ],
)
def test_hatali_dosya(dosya, alt, mesaj):
    with pytest.raises(SenaryoHatasi, match=mesaj):
        kaskat_oku(dosya(**alt))


def test_komut_rapor_yazar(dosya, tmp_path, capsys):
    assert main(["kaskat", str(dosya()), "--cikti", str(tmp_path / "s")]) == 0
    assert "Toplam gelir" in capsys.readouterr().out
    klasor = tmp_path / "s" / "kaskat"
    kayit = json.loads((klasor / "run.json").read_text(encoding="utf-8"))
    sonuc = kayit["sonuc"]
    assert len(kayit["girdi_sha256"]) == 5
    assert abs(sonuc["hacim_artigi_m3"]) < 1
    assert sonuc["gelir_tl"] >= kayit["ayri_ayri_gelir_tl"] >= 0
    toplam = 0.0
    for i in (1, 2):
        satirlar = (klasor / f"plan_{i}.csv").read_text(encoding="utf-8-sig").splitlines()[1:]
        assert len(satirlar) == 48
        toplam += sum(float(s.split(";")[-1].replace(",", ".")) for s in satirlar)
    assert toplam == pytest.approx(sonuc["gelir_tl"], rel=1e-6)
    rapor = (klasor / "rapor.html").read_text(encoding="utf-8")
    assert "{{" not in rapor and not re.search(r"https?://", rapor)


def test_komut_hata_mesaji(tmp_path, capsys):
    assert main(["kaskat", str(tmp_path / "yok.json")]) == 1
    assert "bulunamadı" in capsys.readouterr().err
