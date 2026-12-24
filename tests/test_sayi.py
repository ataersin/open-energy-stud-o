"""Aynı yazı uygulamanın her yerinde aynı sayı olmalı; belirsiz yazı sessizce kabul edilmemeli."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

import hesplan.uygulama
from hesplan import fiyat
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
    assert js('["1.23.4", "12.34,5", "1,2,3", "abc", ""].map(S.sayiOku)') == [None] * 5
    yazi = js('S.sayiUyarisi("12.345", "x")')
    assert "12345" in yazi and "12,345" in yazi
    assert js('S.sayiUyarisi("abc", "x")') == "x"


@pytest.mark.parametrize("metin, deger", OKUNAN.items())
def test_dosya_ve_yapistirma(metin, deger):
    assert fiyat._sayi_oku(metin, 1) == deger
    assert olcum.sayi(metin) == deger


@pytest.mark.parametrize("metin", BELIRSIZ)
def test_belirsiz_reddedilir(metin):
    for oku in (olcum.sayi, lambda m: fiyat._sayi_oku(m, 1)):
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


def test_olcum_yasi():
    assert js("[0, 900, -300].map((yas) => O.olcumSorunu(1e6, 1e6 + yas))") == [None] * 3
    assert "15 dakika eski" in js("O.olcumSorunu(1e6, 1e6 + 901)")
    assert "ileride" in js("O.olcumSorunu(1e6, 1e6 - 301)")
    assert js("O.olcumSorunu(undefined, 1e6)")
    # Ölçüm 23:58'de alındıysa, gece yarısından sonra da önceki günün 23. saatine aittir
    an = js("O.olcumAni(new Date(2026, 2, 31, 23, 58).getTime() / 1000)")
    assert an == {"gun": "2026-03-31", "saat": 23}
