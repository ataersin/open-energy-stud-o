"""EPİAŞ istemcisi: yanıtlar sentetiktir, ağa çıkılmaz."""

import io
import json
import sys
import urllib.error
from datetime import date, timedelta

import pytest

from hesplan.senaryo import SenaryoHatasi
from hesplan.uygulama import epias

BUGUN = date(2026, 3, 10)


class Sahte:
    """EPİAŞ'ın yerine geçer: seri başına saatlik fiyat = ayın günü * 100 + saat."""

    def __init__(self, yarin=None, bilet_dusuk=False):
        self.istekler, self.girisler = [], []
        self.yarin, self.bilet_dusuk = yarin, bilet_dusuk

    def __call__(self, istek, timeout):
        if istek.full_url == epias.GIRIS:
            self.girisler.append(istek.data)
            if b"yanlis" in istek.data:
                raise urllib.error.HTTPError(istek.full_url, 401, "", {}, None)
            return io.BytesIO(b"TGT-%d" % len(self.girisler))
        if self.bilet_dusuk and istek.get_header("Tgt") == "TGT-1":
            raise urllib.error.HTTPError(istek.full_url, 401, "", {}, None)
        yol, govde = istek.full_url.removeprefix(epias.TABAN), json.loads(istek.data)
        self.istekler.append((yol, govde))
        ilk = date.fromisoformat(govde["startDate"][:10])
        son = date.fromisoformat(govde.get("endDate", govde["startDate"])[:10])
        on = "interim" in yol
        satirlar = []
        for n in range(ilk.toordinal(), son.toordinal() + 1):
            g = date.fromordinal(n)
            if g > BUGUN and self.yarin != ("on" if on else "kesin"):
                continue
            for h in range(24):
                fiyat = g.day * 100 + h
                alan = {"wap": fiyat} if "weighted" in yol else {"price": fiyat, "priceUsd": 1}
                if "trade-value" in yol:
                    alan = {"hacim": fiyat * 5}
                if "load" in yol:
                    alan = {"lep": 30000 + h}
                satirlar.append({"date": f"{g}T{h:02}:00:00+03:00", "hour": f"{h:02}:00", **alan})
        return io.BytesIO(json.dumps({"items": satirlar, "statistics": {"max": 1}}).encode())


@pytest.fixture
def kur(tmp_path, monkeypatch):
    monkeypatch.setenv("HESPLAN_KLASOR", str(tmp_path))
    epias._oturum.clear()

    def yap(**k):
        s = Sahte(**k)
        monkeypatch.setattr(epias.urllib.request, "urlopen", s)
        epias.giris("deneme@ornek.test", "gizli&=ş")
        return s

    yield yap
    epias._oturum.clear()


def test_giris_sifreyi_yalniz_giris_adresine_yollar(kur, tmp_path):
    s = kur()
    assert s.girisler == [b"username=deneme%40ornek.test&password=gizli%26%3D%C5%9F"]
    epias.cek("ptf", 3, BUGUN)
    assert "gizli" not in json.dumps(s.istekler)
    assert not any(b"gizli" in y.read_bytes() for y in tmp_path.rglob("*") if y.is_file())
    with pytest.raises(SenaryoHatasi, match="kabul etmedi"):
        epias.giris("a", "yanlis")


def test_aylara_boler_ve_eldeki_gunleri_yeniden_istemez(kur):
    s = kur()
    epias.cek("ptf", 40, BUGUN)  # 30 Ocak - 10 Mart
    aralik = [(g["startDate"][:10], g.get("endDate", "")[:10]) for _, g in s.istekler]
    assert aralik[:3] == [
        ("2026-01-30", "2026-01-31"),
        ("2026-02-01", "2026-02-28"),
        ("2026-03-01", "2026-03-10"),
    ]
    s.istekler.clear()
    epias.cek("ptf", 40, BUGUN)
    assert s.istekler[0][1]["startDate"][:10] == "2026-03-04"  # yalnız son yedi gün


@pytest.mark.parametrize("yarin", [None, "kesin", "on"])
def test_yarinin_fiyati(kur, yarin):
    kur(yarin=yarin)
    epias.cek("ptf", 3, BUGUN)
    r = epias.goster(3, BUGUN)
    assert r["bugun"]["fiyat"] == [1000 + h for h in range(24)]
    assert r["yarin"]["durum"] == yarin
    assert r["yarin"]["fiyat"] == ([1100 + h for h in range(24)] if yarin else None)
    g = epias.ptf_gecmisi(BUGUN)
    assert g["ilk_gun"].startswith("2026-03-08")
    assert len(g["fiyat_tl_mwh"]) == 24 * (4 if yarin else 3)
    assert g["fiyat_tl_mwh"][:2] == [800, 801]


def test_gip_miktari_hacimden_bulunur(kur):
    kur()
    epias.cek("gip", 1, BUGUN)
    epias.cek("gip_tl", 1, BUGUN)
    r = epias.goster(1, BUGUN)["seriler"]
    assert r["gip"][3] == 1003
    assert r["gip_mwh"] == pytest.approx([5] * 24)
    assert r["smf"] == [None] * 24


def test_biten_bilet_yenilenir(kur):
    s = kur(bilet_dusuk=True)
    epias.cek("ptf", 1, BUGUN)
    assert len(s.girisler) == 2


def test_gecmis_bosluktan_sonra_baslar(kur):
    kur()
    epias._yaz({"ptf": {"2026-03-01": [1] * 24, "2026-03-09": [2] * 24, "2026-03-10": [3] * 24}})
    assert epias.ptf_gecmisi(BUGUN)["fiyat_tl_mwh"] == [2] * 24 + [3] * 24


def test_taninmayan_alan_sessizce_gecilmez():
    with pytest.raises(SenaryoHatasi, match="tanınmadı"):
        epias.gunlere_ayir([{"date": "2026-01-01T00:00:00+03:00", "a": 1, "b": 2}], ("price",))


def test_oturumsuz_istek(tmp_path, monkeypatch):
    monkeypatch.setenv("HESPLAN_KLASOR", str(tmp_path))
    epias._oturum.clear()
    with pytest.raises(SenaryoHatasi, match="giriş yapın"):
        epias.cek("ptf", 1, BUGUN)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows şifrelemesi")
def test_sifre_windowsta_sifreli_saklanir(kur, tmp_path):
    kur()
    epias.giris("deneme@ornek.test", "gizli", hatirla=True)
    ham = (tmp_path / "epias" / "giris.bin").read_bytes()
    assert b"gizli" not in ham
    epias._oturum.clear()
    assert epias.durum()["kullanici"] == "deneme@ornek.test"
    epias.cikis()
    assert not epias.durum()["giris"]


def test_verinin_alinma_zamani_ve_eksikleri(kur, monkeypatch):
    kur()
    epias.cek("ptf", 2, BUGUN)
    monkeypatch.setattr(epias, "AZAMI_FIYAT_TL_MWH", 1020)  # 10 Mart 21, 22 ve 23 saatleri aşar
    k = epias.goster(3, BUGUN)["kalite"]
    assert k["ptf"]["alindi"].endswith("+03:00")
    assert (k["ptf"]["eksik"], k["ptf"]["supheli"]) == (24, 3)
    assert k["smf"] == {"alindi": None, "denendi": None, "eksik": 72, "supheli": 0}


def test_bos_cevap_veriyi_ve_zamanini_degistirmez(kur, monkeypatch):
    kur()
    epias.cek("ptf", 2, BUGUN)
    veri = epias._oku()
    veri["alindi"]["ptf"] = "2026-01-01T10:00+03:00"
    veri |= {"gip": {}, "gip_tl": {}}
    veri["alindi"] |= {"gip": "2026-01-02T10:00+03:00", "gip_tl": "2026-01-03T10:00+03:00"}
    epias._yaz(veri)
    once = epias.goster(2, BUGUN)["seriler"]["ptf"]
    gun = BUGUN.isoformat()
    monkeypatch.setattr(epias, "_veri_iste", lambda *a: [])
    monkeypatch.setattr(epias, "gunlere_ayir", lambda *a: {gun: [None] * 24})
    epias.cek("ptf", 2, BUGUN)
    r = epias.goster(2, BUGUN)
    assert r["seriler"]["ptf"] == once
    assert r["kalite"]["ptf"]["alindi"] == "2026-01-01T10:00+03:00"
    assert r["kalite"]["ptf"]["denendi"] > r["kalite"]["ptf"]["alindi"]
    assert r["kalite"]["gip_mwh"]["alindi"] == "2026-01-02T10:00+03:00"


def test_ilk_fiyat_kesinlesene_kadar_isaretli_kalir(kur):
    kur()
    yarin = (BUGUN + timedelta(days=1)).isoformat()
    epias._yaz({"ptf": {BUGUN.isoformat(): [1200.0] * 24}, "on_ptf": {yarin: [1000.0] * 24}})
    v = epias.ptf_gecmisi(BUGUN)
    assert v["fiyat_tl_mwh"][-24:] == [1000.0] * 24 and v["on_gun"] == yarin
    epias._yaz(epias._oku() | {"ptf": {BUGUN.isoformat(): [1200.0] * 24, yarin: [1300.0] * 24}})
    v = epias.ptf_gecmisi(BUGUN)
    assert v["fiyat_tl_mwh"][-24:] == [1300.0] * 24 and "on_gun" not in v
