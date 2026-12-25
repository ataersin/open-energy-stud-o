import hashlib
import io
import json
import sys
import time

import pytest

from hesplan.denetim import SenaryoHatasi
from hesplan.uygulama import guncelleme

DOSYA = b"kurulum" * 100


def surum(yapi="b" * 40, **ek):
    dosya = {
        "name": guncelleme.DOSYA,
        "size": len(DOSYA),
        "digest": "sha256:" + hashlib.sha256(DOSYA).hexdigest(),
        "browser_download_url": guncelleme.INDIRME + "deneme/" + guncelleme.DOSYA,
    } | ek
    return {
        "target_commitish": yapi,
        "published_at": "2026-12-25T14:33:23Z",
        "body": "- yenilik",
        "assets": [dosya],
    }


@pytest.fixture
def yayin(monkeypatch):
    def kur(yayimlanan, inen=DOSYA, simdiki="a" * 40):
        monkeypatch.setattr(guncelleme, "_getir", lambda *a: json.dumps(yayimlanan).encode())
        monkeypatch.setattr(guncelleme.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(inen))
        bilgi = simdiki and {"yapi": simdiki, "no": 1, "tarih": "2026-12-24"}
        monkeypatch.setattr(guncelleme, "yapi", lambda: bilgi)

    monkeypatch.setattr(guncelleme, "_hazir", None)
    guncelleme._durum.update(asama="yok", inen=0, toplam=0, hata=None)
    yield kur
    guncelleme._durum.update(asama="yok", inen=0, toplam=0, hata=None)


def bitir():
    son = time.monotonic() + 10
    while guncelleme.durum()["asama"] == "iniyor" and time.monotonic() < son:
        time.sleep(0.01)
    return guncelleme.durum()


@pytest.mark.parametrize(
    ("simdiki", "yayimlanan", "yeni"),
    [("a" * 40, "b" * 40, True), ("a" * 40, "a" * 40, False), (None, "b" * 40, False)],
)
def test_yeni_surum_yapi_farkindan_anlasilir(yayin, simdiki, yayimlanan, yeni):
    yayin(surum(yayimlanan), simdiki=simdiki)
    assert guncelleme.bak()["yeni"] is yeni


@pytest.mark.parametrize(
    "ek",
    [{"digest": None}, {"digest": "md5:1"}, {"browser_download_url": "https://ornek.com/x.exe"}],
)
def test_ozeti_veya_adresi_uymayan_surum_reddedilir(yayin, ek):
    yayin(surum(**ek))
    with pytest.raises(SenaryoHatasi):
        guncelleme.indir()


def test_dogru_dosya_iner_ve_kurulur(yayin, monkeypatch):
    yayin(surum())
    with pytest.raises(SenaryoHatasi, match="Önce güncellemeyi indirin"):
        guncelleme.kur()
    guncelleme.indir()
    d = bitir()
    assert (d["asama"], d["inen"]) == ("hazir", len(DOSYA))
    assert guncelleme._hazir.read_bytes() == DOSYA
    baslatilan = []
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(guncelleme.subprocess, "Popen", baslatilan.append)
    guncelleme.kur()
    assert baslatilan[0][0] == str(guncelleme._hazir)


@pytest.mark.parametrize("inen", [DOSYA[:-1], DOSYA[:-1] + b"X", DOSYA + b"X", b""])
def test_bozuk_dosya_kurulmaz(yayin, monkeypatch, inen):
    yayin(surum(), inen)
    guncelleme.indir()
    d = bitir()
    assert d["asama"] == "hata" and "kurulmadı" in d["hata"]
    monkeypatch.setattr(sys, "platform", "win32")
    with pytest.raises(SenaryoHatasi):
        guncelleme.kur()
