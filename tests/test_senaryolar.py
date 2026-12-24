"""Senaryolar: sürüm geçişi, değişmez kayıt, fark listesi, göstergeler ve iptal."""

import copy
import json
import threading

import pytest

from hesplan import iptal, unite
from hesplan.senaryo import SenaryoHatasi
from hesplan.uygulama import depo, model, senaryolar


@pytest.fixture(autouse=True)
def klasor(tmp_path, monkeypatch):
    monkeypatch.setenv("HESPLAN_KLASOR", str(tmp_path / "p"))
    return tmp_path / "p"


def eski_proje(ad="Eski"):
    """Sürüm 1 dosyanın biçimi: senaryo alanları yoktur, simülasyonların senaryosu yazılmaz."""
    p = model.yeni_proje() | {"surum": 1, "ad": ad}
    del p["senaryolar"], p["senaryo"]
    sonuc = model.calistir(p)
    del sonuc["kunye"]
    kayit = {"id": 1, "ad": "Simülasyon 1", "zaman": "2026-12-01T10:00:00Z", "sonuc": sonuc}
    p["calismalar"] = [kayit | {"model": {k: p[k] for k in model.MODEL_ALANLARI}}]
    return p


def iki_senaryolu():
    p = model.yeni_proje()
    disi = senaryolar.ORTAK_ALANLAR
    girdi = copy.deepcopy({k: v for k, v in p.items() if k not in disi})
    p["senaryolar"].append(
        {"id": "b", "ad": "B", "aciklama": "", "ust": "baz", "zaman": None, "girdi": girdi}
    )
    return p


def test_eski_dosya_acilir_ve_ilk_hali_saklanir(klasor):
    eski = eski_proje()
    klasor.mkdir()
    dosya = klasor / "Eski.hes.json"
    dosya.write_text(json.dumps(eski), encoding="utf-8")
    p = depo.ac("Eski")
    assert (p["surum"], p["senaryo"], [s["id"] for s in p["senaryolar"]]) == (2, "baz", ["baz"])
    assert {k: p[k] for k in model.MODEL_ALANLARI} == {k: eski[k] for k in model.MODEL_ALANLARI}
    assert p["calismalar"] == [eski["calismalar"][0] | {"senaryo": "baz"}]
    # Açmak dosyayı değiştirmez; ilk kayıtta eskisi bir kez kopyalanır
    assert json.loads(dosya.read_text(encoding="utf-8")) == eski
    depo.kaydet(p, True)
    depo.kaydet(p, True)
    assert depo.ac("Eski")["surum"] == 2
    assert json.loads((klasor / "Eski.surum1.json").read_text(encoding="utf-8")) == eski
    assert [k["ad"] for k in depo.listele()] == ["Eski"]


def test_kayit_dosyada_degisirse_isaretlenir():
    p = model.yeni_proje()
    girdi = {k: p[k] for k in model.MODEL_ALANLARI}
    kayit = {"id": 1, "ad": "x", "senaryo": "baz", "model": girdi, "sonuc": model.calistir(p)}
    p["calismalar"] = [kayit]
    saglam = json.dumps(p)
    # Ekran 40.0 yerine 40 yazar; bu bir değişiklik değildir
    assert "degismis" not in depo.denetle(json.loads(saglam.replace("40.0", "40")))["calismalar"][0]
    for yol in ("model", "sonuc"):
        q = json.loads(saglam)
        kok = q["calismalar"][0][yol]
        if yol == "model":
            kok["fiyat_tl_mwh"][0] += 1
        else:
            kok["ozet"]["gelir_tl"] += 1
        assert depo.denetle(q)["calismalar"][0]["degismis"] is True


def test_ayni_girdi_ayni_sonucu_verir():
    p = model.yeni_proje()
    ilk = model.calistir(p)
    model._coz.cache_clear()
    ikinci = model.calistir(json.loads(json.dumps(p)))
    assert ikinci["ozet"]["gelir_tl"] == pytest.approx(ilk["ozet"]["gelir_tl"], rel=1e-5)
    assert ikinci["kunye"]["motor"] == ilk["kunye"]["motor"] == senaryolar.MOTOR
    assert set(ilk["kunye"]["ayarlar"]) >= {"goreli_aralik", "sure_siniri_s"}


@pytest.mark.parametrize(
    "boz",
    [
        lambda p: p.update(senaryo="yok"),
        lambda p: p["senaryolar"].append(p["senaryolar"][0]),
        lambda p: p["senaryolar"][1].pop("girdi"),
        lambda p: p["senaryolar"][1].update(ust="yok"),
        lambda p: p["senaryolar"][0].update(ust="b"),
        lambda p: p["senaryolar"][1]["girdi"].update(fiyat_tl_mwh=[1.0]),
        lambda p: p.update(senaryolar=5),
        lambda p: p.update(calismalar=[{"senaryo": "yok"}]),
    ],
)
def test_bozuk_senaryo_kaydi_reddedilir(boz):
    p = iki_senaryolu()
    depo.denetle(copy.deepcopy(p))
    boz(p)
    with pytest.raises(SenaryoHatasi):
        depo.denetle(p)


def test_fark_listesi():
    p = iki_senaryolu()
    a, b = p, p["senaryolar"][1]["girdi"]
    assert senaryolar.farklar(a, b) == []
    s = b["santraller"][0]
    s["santral"]["verim"] = 0.8
    s["santral"]["savak_maks_m3s"] = 25
    s["rezervuar"]["maks_hm3"] = 6
    b["fiyat_tl_mwh"][3] += 240  # 24 adımın ortalaması 10 artar
    b["ekonomi"] = {"yatirim_tl": [3e6, 2e6]}
    b["ptf"], a["ptf"] = {"ilk_gun": "2026-01-01"}, {"ilk_gun": "2026-01-02"}
    # Bir ekran açılınca yazılan varsayılan ayrıntı fark sayılmaz
    a["tesisler"], b["tesisler"] = [{"km": 5}], [{"km": 5, "kv": 154}, {"km": 9}]
    ort = (8 * 1000 + 8 * 2000 + 6 * 3000 + 2 * 1000) / 24
    satirlar = {(f["yer"], f["ad"]): f for f in senaryolar.farklar(a, b)}
    beklenen = {
        ("Bütün santraller", "Fiyat serisi, ortalama (1 adım farklı)"): (ort, ort + 10, "TL/MWh"),
        ("1. santral", "En yüksek verim"): (90, 80, "%"),
        ("1. santral", "Savak kapasitesi"): (None, 25, "m³/s"),
        ("1. santral", "En çok göl hacmi"): (5, 6, "hm³"),
        ("Ekonomi", "Yatırım toplamı"): (0, 5e6, "TL"),
        ("Diğer", "Fiyat geçmişi"): (None, None, ""),
    }
    assert satirlar.keys() == beklenen.keys()
    for k, (once, sonra, birim) in beklenen.items():
        assert satirlar[k]["birim"] == birim
        assert (satirlar[k]["once"], satirlar[k]["sonra"]) == (
            once if once is None else pytest.approx(once),
            sonra if sonra is None else pytest.approx(sonra),
        )


def test_gostergeler_elle_hesapla_ayni():
    # Günde 24 x (20 - 2) = 432 m3/s-saat su: 240'ı 3000 TL'lik, 192'si 2000 TL'lik saatlerde.
    p = model.yeni_proje()
    del p["santraller"][0]["santral"]["makine"]
    r = model.calistir(p)
    mw = 9.81 * 50 * 0.9 / 1000  # 1 m3/s'nin gücü
    o, s = r["ozet"], r["santraller"][0]["ozet"]
    assert o["ortalama_guc_mw"] == pytest.approx(432 * mw / 24, rel=1e-6)
    assert o["en_buyuk_guc_mw"] == pytest.approx(40 * mw, rel=1e-6)
    assert o["ihlaller"] == []
    assert s["turbin_hm3"] == pytest.approx(432 * 3600 / 1e6, rel=1e-6)
    assert s["can_suyu_hm3"] == pytest.approx(2 * 86400 / 1e6)
    gelir = mw * (240 * 3000 + 192 * 2000)
    assert s["su_geliri_tl_bin_m3"] == pytest.approx(gelir / (432 * 3.6), rel=1e-6)


def test_calismayan_santralde_su_geliri_yok():
    p = model.yeni_proje()
    s = p["santraller"][0]
    s["giris_m3s"] = [2.0] * 24
    r = model.calistir(p)
    assert r["santraller"][0]["ozet"]["su_geliri_tl_bin_m3"] is None


def test_iptal_siradaki_cozumden_once_durdurur(monkeypatch):
    isaret, sayac, asil = threading.Event(), [], unite.milp

    def milp(*a, **k):
        sayac.append(1)
        isaret.set()  # ilk çözüm sürerken durdurulur
        return asil(*a, **k)

    monkeypatch.setattr(unite, "milp", milp)
    p = model.yeni_proje()
    p["fiyat_tl_mwh"][0] = 1234.5  # önbellekte olmayan model
    with pytest.raises(iptal.Iptal), iptal.izle(isaret):
        model.calistir(p)
    assert len(sayac) == 1
    isaret.clear()
    assert model.calistir(p)["ozet"]["gelir_tl"] > 0  # yarım kalan hesap önbelleğe girmez
