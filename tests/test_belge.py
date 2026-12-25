import base64
import io
import struct
import zlib

import openpyxl
import pytest

from hesplan.denetim import SenaryoHatasi
from hesplan.uygulama import belge, pencere


def png(en=4, boy=2):
    def parca(tur, veri):
        ham = tur + veri
        return struct.pack(">I", len(veri)) + ham + struct.pack(">I", zlib.crc32(ham))

    satirlar = b"".join(b"\0" + b"\x20\x60\xa0" * en for _ in range(boy))
    baslik = struct.pack(">IIBBBBB", en, boy, 8, 2, 0, 0, 0)
    return base64.b64encode(
        b"\x89PNG\r\n\x1a\n"
        + parca(b"IHDR", baslik)
        + parca(b"IDAT", zlib.compress(satirlar))
        + parca(b"IEND", b"")
    ).decode()


def ornek(satir=3):
    grafik = {"baslik": ["m³/s", "Verim"], "satirlar": [[1.5, 80.25], [2, 90]], "tip": "egri"}
    parcalar = [
        {"tur": "baslik", "metin": "Göl & <su>"},
        {"tur": "metin", "metin": "İğne ışığı şöyle: 3 m³/s"},
        {"tur": "uyari", "metin": "Dikkat"},
        {"tur": "degerler", "satirlar": [["Düşü", "1.234,5", "m"]]},
        {"tur": "tablo", "baslik": ["Saat", "Güç"], "satirlar": [[f"{k}:00", "%12,5"] for k in range(satir)]},
        {"tur": "resim", "ad": "Verim eğrisi", "veri": png(), "en": 480, "boy": 230, "tablo": grafik},
    ]  # fmt: skip
    return {
        "baslik": "Örnek proje",
        "tarih": "25.12.2026",
        "kunye": [["Senaryo", "Baz"]],
        "ozet": [["Kurulu güç", "60,0", "MW"]],
        "bolumler": [
            {"ad": "Su: gelen/giden", "parcalar": parcalar},
            {"ad": "=1+1", "parcalar": []},
        ],
    }


@pytest.mark.parametrize(
    ("metin", "deger", "bicim"),
    [
        ("1.234,5", 1234.5, "#,##0.0"),
        ("12", 12, "#,##0"),
        ("-0,25", -0.25, "#,##0.00"),
        ("−3", -3, "#,##0"),
        ("%12,5", 0.125, "0.0%"),
        ("%-4", -0.04, "0%"),
        (2.5, 2.5, "General"),
    ],
)
def test_ekrandaki_sayi_excel_sayisi_olur(metin, deger, bicim):
    x, b = belge.sayiya(metin)
    assert x == pytest.approx(deger) and b == bicim


@pytest.mark.parametrize(
    "metin", ["", "26 Ara", "1,2,3", "12.34", "07:00", "5-8", "–", None, True, "1.5"]
)
def test_sayi_olmayan_yazi_kalir(metin):
    assert belge.sayiya(metin) is None


def test_excelde_sayilar_ve_grafik_var():
    k = openpyxl.load_workbook(io.BytesIO(belge.xlsx(ornek())))
    assert k.sheetnames == ["Kapak", "Su  gelen giden", "=1+1"]
    s = k["Su  gelen giden"]
    hucreler = {c.value: c for r in s.iter_rows() for c in r if c.value is not None}
    assert hucreler[1234.5].number_format == "#,##0.0"
    assert 80.25 in hucreler and 0.125 in hucreler
    assert len(s._charts) == 1
    assert k["=1+1"]["A1"].data_type == "s"  # ad formül sayılmaz


def test_pdf_kapakli_ve_icindekilidir():
    kisa, uzun = belge.pdf(ornek()), belge.pdf(ornek(satir=600))
    assert kisa.startswith(b"%PDF")
    # Kapak, içindekiler, iki bölüm; uzun tablo sayfalara bölünür ama sınırsız uzamaz
    say = [x.count(b"/Type /Page\n") + x.count(b"/Type /Page ") for x in (kisa, uzun)]
    assert say[0] == 4 and 4 < say[1] < 12


def test_gecersiz_istek_dosya_birakmaz(tmp_path):
    b = ornek()
    for bozuk, bicimler in ((b, ["exe"]), (b, []), (b | {"bolumler": []}, ["pdf"])):
        with pytest.raises(SenaryoHatasi):
            belge.yaz(bozuk, bicimler, tmp_path, "x")
    b["bolumler"][0]["parcalar"][-1]["veri"] = "AAAA"
    with pytest.raises(SenaryoHatasi, match="Grafik"):
        belge.yaz(b, ["pdf"], tmp_path, "x")
    assert not list(tmp_path.iterdir())


def test_paket_denemesi_belgeyi_yazip_okur():
    assert pencere._belge_dene() == "tamam"
