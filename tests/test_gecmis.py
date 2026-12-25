"""Proje geçmişi ve yedek: hiçbir kayıt sessizce kaybolmaz, bozuk yedek hiçbir şeyi değiştirmez."""

import base64
import io
import json
import os
import zipfile
from datetime import datetime, timedelta

import pytest

from hesplan.senaryo import SenaryoHatasi
from hesplan.uygulama import depo, gecmis


@pytest.fixture(autouse=True)
def klasor(tmp_path, monkeypatch):
    monkeypatch.setenv("HESPLAN_KLASOR", str(tmp_path / "ev"))
    return tmp_path / "ev"


def proje(ad="Dere", hacim=8.0):
    p = depo.ornek_ac("tek") | {"ad": ad}
    p["santraller"][0]["rezervuar"]["maks_hm3"] = hacim
    return p


def hacim(p):
    return p["santraller"][0]["rezervuar"]["maks_hm3"]


def test_her_kayitta_onceki_hal_kalir(klasor):
    for x in (8, 9, 9, 10):  # aynı içerikle kaydetmek yeni hâl üretmez
        depo.kaydet(proje(hacim=x), True)
    v = gecmis.listele("Dere")
    assert v["simdi"]["ozet"]["hacim_hm3"] == 10
    assert [h["ozet"]["hacim_hm3"] for h in v["haller"]] == [9, 8]
    assert hacim(gecmis.ac("Dere", v["haller"][1]["no"])) == 8
    assert [k["ad"] for k in depo.listele()] == ["Dere"]  # geçmiş, proje listesine karışmaz
    (fark,) = gecmis.farklar("Dere", v["haller"][1]["no"], proje(hacim=10))
    assert (fark["once"], fark["sonra"]) == (8, 10)


def test_baska_yerde_degisen_dosya_sessizce_ezilmez():
    ilk = depo.kaydet(proje(hacim=8), False)["iz"]
    assert depo.ac_izli("Dere")["iz"] == ilk
    depo.kaydet(proje(hacim=9), True, ilk)  # öbür pencere
    r = depo.kaydet(proje(hacim=10), True, ilk)
    assert r["var"] and r["degisti"] and hacim(depo.ac("Dere")) == 9
    depo.kaydet(proje(hacim=10), True)
    assert [h["ozet"]["hacim_hm3"] for h in gecmis.listele("Dere")["haller"]] == [9, 8]


def test_budama_isaretliyi_ve_gunun_son_halini_tutar(klasor):
    """40 gün, günde iki kayıt: son 30 hâl (15 gün) tam, kalan 25 günün yalnız akşam hâli."""
    yer = klasor / "Dere.hes.json"
    ilk_gun = datetime(2026, 1, 1, 9)
    depo.kaydet(proje(hacim=1), False)
    for k in range(80):
        an = (ilk_gun + timedelta(days=k // 2, hours=8 * (k % 2))).timestamp()
        os.utime(yer, (an, an))
        depo.kaydet(proje(hacim=k + 2), True)
        if k == 0:
            gecmis.isaretle("Dere", "2026-01-01_09-00-00", "  Banka   sunumu ")
    haller = gecmis.listele("Dere")["haller"]
    assert len(haller) == 30 + 25 + 1
    assert haller[-1]["isaret"] == "Banka sunumu" and haller[-1]["no"].endswith("09-00-00")
    assert all(h["no"][11:13] == "17" for h in haller[30:-1])
    gecmis.isaretle("Dere", haller[-1]["no"], "")
    depo.kaydet(proje(hacim=500), True)
    assert len(gecmis.listele("Dere")["haller"]) == 30 + 25 + 1  # işareti kalkan sabah hâli gitti


@pytest.mark.parametrize("no", ["../../Dere", "2026-01-01_09-00-00", "", None])
def test_olmayan_hal(no):
    depo.kaydet(proje(), False)
    with pytest.raises(SenaryoHatasi, match="bulunamadı"):
        gecmis.ac("Dere", no)


def test_bozuk_dizin_gecmisi_gizlemez(klasor):
    for x in (8, 9):
        depo.kaydet(proje(hacim=x), True)
    (klasor / "Gecmis" / "Dere" / "dizin.json").write_text("{yarım", encoding="utf-8")
    (h,) = gecmis.listele("Dere")["haller"]
    assert h["ozet"]["hacim_hm3"] == 8


def test_yedek_baska_bilgisayarda_acilir(klasor, monkeypatch, tmp_path):
    for x in (8, 9):
        depo.kaydet(proje(hacim=x), True)
    depo.kaydet(proje("Çay: 2", 5), False)
    (klasor / "epias").mkdir()
    (klasor / "epias" / "giris.bin").write_bytes(b"sentetik sifre")
    r = gecmis.yedekle()
    assert r["proje"] == 2
    veri = (klasor / "Yedekler" / r["ad"]).read_bytes()
    assert not any("epias" in ad for ad in zipfile.ZipFile(io.BytesIO(veri)).namelist())

    monkeypatch.setenv("HESPLAN_KLASOR", str(tmp_path / "yeni"))
    metin = base64.b64encode(veri).decode()
    assert {x["durum"] for x in gecmis.geri_al(veri_b64=metin)} == {"geldi"}
    assert hacim(depo.ac("Dere")) == 9 and depo.ac("Çay: 2")["ad"] == "Çay: 2"
    assert [h["ozet"]["hacim_hm3"] for h in gecmis.listele("Dere")["haller"]] == [8]
    assert {x["durum"] for x in gecmis.geri_al(veri_b64=metin)} == {"ayni"}


def test_geri_alma_var_olani_ezmez():
    depo.kaydet(proje(hacim=8), False)
    ad = gecmis.yedekle()["ad"]
    depo.kaydet(proje(hacim=9), True)
    (r,) = gecmis.geri_al(ad)
    assert r == {"ad": "Dere", "durum": "ayri", "yeni_ad": "Dere (yedekten)"}
    assert hacim(depo.ac("Dere")) == 9 and hacim(depo.ac("Dere (yedekten)")) == 8
    assert gecmis.geri_al(ad)[0]["durum"] == "ayni"
    assert len(depo.listele()) == 2


def _zip(icerik: dict) -> str:
    akis = io.BytesIO()
    with zipfile.ZipFile(akis, "w") as z:
        for ad, veri in icerik.items():
            z.writestr(ad, veri)
    return base64.b64encode(akis.getvalue()).decode()


def test_bozuk_yedek_hicbir_seyi_degistirmez(klasor):
    veri = json.dumps(proje()).encode()
    listeler = [{"Dere.hes.json": "0" * 64}, {"yok.hes.json": gecmis.iz(veri)}, ["Dere.hes.json"]]
    denemeler = [_zip({"a.txt": b"1"}), base64.b64encode(b"zip degil").decode(), "%%"]
    for izler in listeler:
        denemeler.append(_zip({"Dere.hes.json": veri, "yedek.json": json.dumps({"izler": izler})}))
    for metin in denemeler:
        with pytest.raises(SenaryoHatasi):
            gecmis.geri_al(veri_b64=metin)
    with pytest.raises(SenaryoHatasi):
        gecmis.geri_al("../gizli.zip")
    assert not klasor.exists() or depo.listele() == []


@pytest.mark.parametrize(
    ("ad", "neden"),
    [
        ("../kacak.hes.json", "proje yok"),
        ("Gecmis/../../kacak.hes.json", "proje yok"),
        # Windows'ta zipfile ters bölüyü düz yapar, ad listeyle tutmaz ve yedeğin tamamı reddedilir
        ("..\\kacak.hes.json", "proje yok|yedeği değil"),
    ],
)
def test_yedekteki_yol_klasorden_cikamaz(klasor, ad, neden):
    veri = json.dumps(proje()).encode()
    icerik = {ad: veri, "yedek.json": json.dumps({"izler": {ad: gecmis.iz(veri)}})}
    with pytest.raises(SenaryoHatasi, match=neden):
        gecmis.geri_al(veri_b64=_zip(icerik))
    assert not list(klasor.parent.rglob("*kacak*"))
