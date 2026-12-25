import io
import zipfile
from datetime import datetime

import openpyxl
import pytest

from hesplan.denetim import SenaryoHatasi
from hesplan.uygulama import veri_dosyasi


def kitap(**sayfalar):
    k = openpyxl.Workbook()
    k.remove(k.active)
    for ad, satirlar in sayfalar.items():
        s = k.create_sheet(ad)
        for r in satirlar:
            s.append(r)
    b = io.BytesIO()
    k.save(b)
    return b.getvalue()


def test_exceldeki_butun_sayfalar_okunur():
    veri = kitap(
        Bos=[], Kot=[["Kot (m)", "Hacim"], [], [500, 0], [520.5, 4.25, None]],
        Akis=[["Tarih", "Debi"], [datetime(2020, 1, 2, 3), 12]],
    )  # fmt: skip
    assert veri_dosyasi.oku("a.xlsx", veri) == [
        {"ad": "Kot", "satirlar": [["Kot (m)", "Hacim"], [500, 0], [520.5, 4.25]]},
        {"ad": "Akis", "satirlar": [["Tarih", "Debi"], ["2020-01-02 03:00", 12]]},
    ]


@pytest.mark.parametrize("ayirac", ["\t", ";"])
def test_ondalik_virgullu_csv_bolunmez(ayirac):
    metin = f"Kot{ayirac}Hacim\n500,5{ayirac}1,25\n"
    [s] = veri_dosyasi.oku("a.csv", metin.encode("cp1254"))
    assert s["satirlar"] == [["Kot", "Hacim"], ["500,5", "1,25"]]


def test_virgullu_csv():
    [s] = veri_dosyasi.oku("a.csv", b"kot,hacim\n500.5,1.25\n")
    assert s["satirlar"][1] == ["500.5", "1.25"]


def test_bozuk_ve_tehlikeli_dosya_reddedilir(monkeypatch):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("xl/workbook.xml", '<!DOCTYPE x [<!ENTITY a "b">]><x/>')
    for veri in (b.getvalue(), b"PK\x03\x04bozuk", b"", b"\xd0\xcf\x11\xe0eski"):
        with pytest.raises(SenaryoHatasi):
            veri_dosyasi.oku("a.xlsx", veri)
    monkeypatch.setattr(veri_dosyasi, "EN_BUYUK_SAYFA", 10)
    with pytest.raises(SenaryoHatasi, match="çok büyük"):
        veri_dosyasi.oku("a.xlsx", kitap(A=[[1]]))
