import json
import re

import pytest
from conftest import ORNEK

from hesplan.cli import main
from hesplan.planlayici import planla
from hesplan.rapor import html, sayi
from hesplan.simulator import duz_isletme


def test_tek_komut_uc_dosya_yazar(tmp_path, capsys):
    assert main([str(ORNEK), "--cikti", str(tmp_path)]) == 0
    klasor = tmp_path / "tek_santral"
    kayit = json.loads((klasor / "run.json").read_text(encoding="utf-8"))
    assert kayit["sonuc"]["gelir_tl"] == pytest.approx(1_542_602.88, rel=1e-6)
    assert abs(kayit["sonuc"]["hacim_artigi_m3"]) < 1
    assert set(kayit["girdi_sha256"]) == {"tek_santral.json", "tek_santral.csv"}
    satirlar = (klasor / "plan.csv").read_text(encoding="utf-8-sig").splitlines()
    assert len(satirlar) == 25
    gelir = sum(float(s.split(";")[-1].replace(",", ".")) for s in satirlar[1:])
    assert gelir == pytest.approx(1_542_602.88, rel=1e-6)
    assert "1.542.603 TL" in capsys.readouterr().out
    rapor = (klasor / "rapor.html").read_text(encoding="utf-8")
    assert "%55,6" in rapor and "{{" not in rapor


def test_hata_mesaji_ve_cikis_kodu(tmp_path, capsys):
    assert main([str(tmp_path / "yok.json")]) == 1
    assert "bulunamadı" in capsys.readouterr().err


def test_senaryo_adi_html_olarak_calismaz(ornek):
    s = ornek(ad="<script>alert(1)</script>")
    assert "<script>alert" not in html(s, planla(s), duz_isletme(s))


def test_raporda_dis_kaynak_yok(ornek):
    s = ornek()
    assert not re.search(r"https?://", html(s, planla(s), duz_isletme(s)))


@pytest.mark.parametrize(
    ("x", "basamak", "beklenen"),
    [(1234567.89, 1, "1.234.567,9"), (-0.0001, 2, "0,00"), (-1500, 0, "-1.500")],
)
def test_turkce_sayi(x, basamak, beklenen):
    assert sayi(x, basamak) == beklenen
