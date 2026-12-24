"""Aynı yazı uygulamanın her yerinde aynı sayı olmalı; belirsiz yazı sessizce kabul edilmemeli."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

import hesplan.uygulama
from hesplan import fiyat, sayi
from hesplan.denetim import SenaryoHatasi
from hesplan.uygulama import olcum

WEB = Path(hesplan.uygulama.__file__).parent / "web"
OKUNAN = {
    "12,345": 12.345,
    "1.234,5": 1234.5,
    "1,234.5": 1234.5,
    "1.234.567": 1234567,
    "1234.5": 1234.5,
    "0.500": 0.5,
    "12.3456": 12.3456,
    "-3,25": -3.25,
}
BOZUK = [
    "12.34,5",
    "1,2,3",
    "1.23.4",
    "1,23.4",
    "1.234,5.6",
    "0.500,1",
    "1e999",
    "NaN",
    "inf",
    "abc",
    "",
]
BELIRSIZ = ["12.345", "1.000", "999.999", "-12.345"]


def js(kod):
    if not shutil.which("node"):
        pytest.skip("Node.js yok")
    metin = "".join(
        f"import * as {ad} from {json.dumps((WEB / dosya).as_uri())};"
        for ad, dosya in (("S", "sayioku.js"), ("O", "olcumkural.js"))
    )
    s = subprocess.run(
        ["node", "--input-type=module", "-e", f"{metin}console.log(JSON.stringify({kod}))"],
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    assert s.returncode == 0, s.stderr
    return json.loads(s.stdout)


def test_ekran():
    assert js(f"{json.dumps(list(OKUNAN))}.map(S.sayiOku)") == list(OKUNAN.values())
    assert js(f"{json.dumps(BELIRSIZ)}.map(S.sayiOku)") == [None] * len(BELIRSIZ)
    assert js(f"{json.dumps(BOZUK)}.map(S.sayiOku)") == [None] * len(BOZUK)
    assert js('Number.isNaN(S.sayiOku("1e999"))')  # Infinity de JSON'da null görünür
    yazi = js('S.sayiUyarisi("12.345", "x")')
    assert "12345" in yazi and "12,345" in yazi
    assert js('S.sayiUyarisi("abc", "x")') == "x"


@pytest.mark.parametrize("metin, deger", OKUNAN.items())
def test_dosya_ve_yapistirma(metin, deger):
    assert fiyat._sayi_oku(metin, 1) == deger
    assert sayi.oku(metin) == deger


@pytest.mark.parametrize("metin", BOZUK)
def test_kuralsiz_yazi_sayi_degil(metin):
    assert sayi.oku(metin) is None
    with pytest.raises(SenaryoHatasi, match=r"2\. satır"):
        fiyat._sayi_oku(metin, 2)


@pytest.mark.parametrize(
    ("metin", "ondalik", "deger"),
    [("1,234", ".", 1234), ("1.234", ",", 1234), ("12,5", ".", None), ("1234.5", ",", None)],
)
def test_secilen_ondaliga_uymayan_okunmaz(metin, ondalik, deger):
    assert sayi.oku(metin, ondalik) == deger


def test_yapistirilan_ustlu_sayi_bolunmez():
    satirlar = [f"01.03.2026 {s:02d}:00 2000" for s in range(24)]
    for bozuk in ("1e999", "1e+", "2100.50x", "12.34,5", "--5"):
        satirlar[5] = f"01.03.2026 05:00 {bozuk}"
        with pytest.raises(SenaryoHatasi, match=r"6\. satır"):
            fiyat.metinden("\n".join(satirlar))
        with pytest.raises(SenaryoHatasi, match=r"6\. satır"):  # yalnız fiyat sütunu
            fiyat.metinden("\n".join([*["2000"] * 5, bozuk, *["2000"] * 18]), "2026-03-01")


@pytest.mark.parametrize(
    ("hucre", "deger"),
    [
        (".5", 0.5),
        ("-.5", -0.5),
        (",5", 0.5),
        ("−3,25", -3.25),
        ("2.100,50TL", 2100.5),
        ("₺2100,50", 2100.5),
        ('"2100,50"', 2100.5),
        ("2\u00a0100,50", 2100.5),
        ("2100,50 55,2", 2100.5),
    ],
)
def test_yapistirilan_hucrenin_tamami_okunur(hucre, deger):
    satirlar = [f"01.03.2026 {s:02d}:00 2000" for s in range(24)]
    satirlar[5] = f"01.03.2026 05:00 {hucre}"
    assert fiyat.metinden("\n".join(satirlar))["fiyat_tl_mwh"][5] == deger
    yalniz = "\n".join([*["2000"] * 5, hucre, *["2000"] * 18])
    assert fiyat.metinden(yalniz, "2026-03-01")["fiyat_tl_mwh"][5] == deger


def test_virgullu_satirda_sutun_ayirici_sayi_sanilmaz():
    satirlar = [f"2026-03-01T{s:02d}:00:00+03:00,2000.5" for s in range(24)]
    assert fiyat.metinden("\n".join(satirlar))["fiyat_tl_mwh"] == [2000.5] * 24


@pytest.mark.parametrize("metin", BELIRSIZ)
def test_belirsiz_reddedilir(metin):
    for oku in (sayi.oku, lambda m: fiyat._sayi_oku(m, 1)):
        with pytest.raises(SenaryoHatasi, match="iki türlü"):
            oku(metin)


def test_ptf_yapistirmada_belirsiz_satir_soylenir():
    with pytest.raises(SenaryoHatasi, match=r"3\. satır.*850125 veya 850,125"):
        fiyat.metinden("\n".join(["2100,50", "1990,25", "850.125"] + ["2000"] * 21))


@pytest.mark.parametrize(
    "satirlar, ondalik, beklenen",
    [
        (["1.045,25", "12.345"], "oto", 12345),  # virgül ondalıksa nokta binliktir
        (["9.875", "12.345", "7.5", "12.345"], "oto", 12.345),
        (["12.345"], "nokta", 12.345),
        (["12.345"], "virgul", 12345),
    ],
)
def test_scada_sutunu(tmp_path, satirlar, ondalik, beklenen):
    d = tmp_path / "s.csv"
    d.write_text("t;q\n" + "".join(f"{i};{x}\n" for i, x in enumerate(satirlar)))
    g = {"kaynak": "dosya", "dosya": str(d), "ondalik": ondalik, "sinyaller": {"q": {"sutun": "q"}}}
    assert olcum.oku(g)["deger"] == {"q": beklenen}


def test_scada_belirsiz_sutun_okunmaz(tmp_path):
    d = tmp_path / "s.csv"
    d.write_text("t;q\n1;12.345\n2;13.456\n")
    r = olcum.oku({"kaynak": "dosya", "dosya": str(d), "sinyaller": {"q": {"sutun": "q"}}})
    assert r["deger"] == {} and "iki türlü" in r["hata"]["q"]
    d.write_text("t,q\n1,12.345\n")  # virgül sütun ayırıcıysa nokta ondalıktır
    r = olcum.oku({"kaynak": "dosya", "dosya": str(d), "sinyaller": {"q": {"sutun": "q"}}})
    assert r["deger"] == {"q": 12.345}


def test_scada_celiskili_sutun(tmp_path):
    d = tmp_path / "s.csv"
    g = {"kaynak": "dosya", "dosya": str(d), "sinyaller": {"q": {"sutun": "q"}}}
    d.write_text("t;q\n1;7.5\n2;7,5\n")
    r = olcum.oku(g)
    assert r["deger"] == {} and "hem noktalı hem virgüllü" in r["hata"]["q"]
    r = olcum.oku(g | {"ondalik": "nokta"})  # son değer seçilen ayırıcıya uymuyor
    assert r["deger"] == {} and "uymuyor" in r["hata"]["q"]
    assert olcum.oku(g | {"ondalik": "virgul"})["deger"] == {"q": 7.5}


def test_olcum_yasi():
    assert js("[0, 900, -300].map((yas) => O.olcumSorunu(1e6, 1e6 + yas))") == [None] * 3
    assert "15 dakika eski" in js("O.olcumSorunu(1e6, 1e6 + 901)")
    assert "ileride" in js("O.olcumSorunu(1e6, 1e6 - 301)")
    assert js("O.olcumSorunu(undefined, 1e6)")
    # Ölçüm 23:58'de alındıysa, gece yarısından sonra da önceki günün 23. saatine aittir
    an = js("O.olcumAni(Date.UTC(2026, 2, 31, 20, 58) / 1000)")  # Türkiye saati UTC+3
    assert an == {"gun": "2026-03-31", "saat": 23}


@pytest.mark.parametrize("bozuk", ["NaN", "inf", "-inf", "yok", "null"])
@pytest.mark.parametrize("ayirici", [" ", ";", "\t"])
def test_bozuk_fiyatta_yandaki_sutuna_gecilmez(bozuk, ayirici):
    satirlar = [ayirici.join([f"01.03.2026 {s:02d}:00", "2000", "55,2"]) for s in range(24)]
    assert fiyat.metinden("\n".join(satirlar))["fiyat_tl_mwh"] == [2000] * 24
    for no in (1, 6):
        kotu = satirlar.copy()
        kotu[no - 1] = ayirici.join([f"01.03.2026 {no - 1:02d}:00", bozuk, "55,2"])
        with pytest.raises(SenaryoHatasi, match=rf"\b{no}\. satır"):
            fiyat.metinden("\n".join(kotu))
        kotu = ["2000"] * 24  # yalnız fiyat: ilk satır başlık sayılıp saatler kaymasın
        kotu[no - 1] = bozuk
        with pytest.raises(SenaryoHatasi, match=rf"\b{no}\. satır"):
            fiyat.metinden("\n".join(kotu), "2026-03-01")


def test_bos_fiyat_ve_sira_sutunu():
    satirlar = [f"{s + 1};01.03.2026;{s:02d}:00;2 100,50;55,2" for s in range(24)]
    assert fiyat.metinden("\n".join(satirlar))["fiyat_tl_mwh"] == [2100.5] * 24
    satirlar[5] = "6;01.03.2026;05:00;;55,2"
    with pytest.raises(SenaryoHatasi, match=r"6\. satırda fiyat bulunamadı"):
        fiyat.metinden("\n".join(satirlar))


def test_boslukla_ayrilmis_binlik_belirsizdir():
    with pytest.raises(SenaryoHatasi, match="tek sayı mı iki sütun mu"):
        fiyat.metinden("\n".join(f"01.03.2026 {s:02d}:00 2 100,50" for s in range(24)))


def test_birimli_ilk_satir_baslik_sayilmaz():
    metin = "\n".join(["2100 TL/MWh", *["2000"] * 23])
    assert fiyat.metinden(metin, "2026-03-01")["fiyat_tl_mwh"] == [2100] + [2000] * 23
