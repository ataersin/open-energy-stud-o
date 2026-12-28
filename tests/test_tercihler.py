import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from hesplan import iptal
from hesplan.denetim import SenaryoHatasi
from hesplan.uygulama import depo, tercihler
from hesplan.uygulama.sunucu import ISLEMLER, _isler

VARSAYILAN = {
    "tema": "sistem",
    "gunluk": False,
    "aciklama": True,
    "guncelleme": True,
    "debi": "m3s",
    "hacim": "hm3",
    "guc": "mw",
    "para": "tl",
    "dil": "tr",
}


def test_bozuk_dosya_varsayilana_doner(tmp_path, monkeypatch):
    monkeypatch.setenv("HESPLAN_KLASOR", str(tmp_path / "yok"))
    assert tercihler.oku() == VARSAYILAN
    tercihler.yaz("tema", "koyu")
    assert tercihler.oku() == VARSAYILAN | {"tema": "koyu"}
    (tmp_path / "yok" / tercihler.DOSYA).write_text('{"tema": "mor", "gunluk": true, "x": 1}')
    assert tercihler.oku() == VARSAYILAN | {"gunluk": True}
    (tmp_path / "yok" / tercihler.DOSYA).write_text("[")
    assert tercihler.oku() == VARSAYILAN


@pytest.mark.parametrize(("ad", "deger"), [("tema", "mor"), ("yok", True), ("gunluk", None)])
def test_bilinmeyen_tercih_yazilmaz(tmp_path, monkeypatch, ad, deger):
    monkeypatch.setenv("HESPLAN_KLASOR", str(tmp_path))
    with pytest.raises(SenaryoHatasi):
        tercihler.yaz(ad, deger)


def test_ilerleme_sayilir_ve_durur():
    isi = iptal.Is()
    iptal.ilerle()  # izlenmeyen hesapta etkisi yoktur
    with iptal.izle(isi):
        iptal.basla(2)
        for _ in range(3):
            iptal.ilerle()
        assert (isi.biten, isi.toplam) == (2, 2)
        isi.set()
        with pytest.raises(iptal.Iptal):
            iptal.denetle()
    assert ISLEMLER["is_durumu"]({"is": "yok"}) == {"biten": 0, "toplam": None}


def test_tasarim_ilerlemesini_bildirir(monkeypatch):
    """Taramanın bildirdiği toplam üst sınırdır; hesap bitince iş listeden düşer."""
    from test_fizibilite import girdi

    gorulen, asil = [], iptal.ilerle

    def izle():
        asil()
        gorulen.append((_isler["t"].biten, _isler["t"].toplam))

    monkeypatch.setattr(iptal, "ilerle", izle)
    ISLEMLER["tasarim"](girdi() | {"is": "t"})
    assert [b for b, _ in gorulen] == list(range(1, len(gorulen) + 1))
    assert len({t for _, t in gorulen}) == 1 and gorulen[-1][0] <= gorulen[-1][1]
    assert "t" not in _isler


def test_kollarda_sirayi_korur_ve_durdurulunca_baslamaz():
    isi, denenen = iptal.Is(), []

    def kare(x):
        denenen.append(x)
        if x == 5:
            isi.set()
        return x * x

    assert list(iptal.kollarda(lambda x: x * x, range(20))) == [x * x for x in range(20)]
    with iptal.izle(isi), pytest.raises(iptal.Iptal):
        list(iptal.kollarda(kare, range(500)))
    assert 5 in denenen and len(denenen) < 500


def test_ayni_anda_yazilan_tercihler_birbirini_silmez(tmp_path, monkeypatch):
    monkeypatch.setenv("HESPLAN_KLASOR", str(tmp_path))
    asil = depo.yaz

    def yavas(yol, veri):
        time.sleep(0.05)
        asil(yol, veri)

    monkeypatch.setattr(depo, "yaz", yavas)
    yeni = {"tema": "koyu", "debi": "ls", "para": "usd", "dil": "en"}
    with ThreadPoolExecutor(4) as havuz:
        list(havuz.map(lambda x: tercihler.yaz(*x), yeni.items()))
    assert tercihler.oku() == VARSAYILAN | yeni
