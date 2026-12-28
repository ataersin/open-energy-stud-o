"""Uygulamanın ekranını gerçek tarayıcıda dener. Tarayıcı yoksa atlanır, GitHub'da atlanmaz."""

import copy
import csv
import functools
import itertools
import json
import math
import operator
import os
import re
import struct
import threading
import time
import zlib
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import openpyxl
import pytest
from playwright.sync_api import Error, expect, sync_playwright
from test_yagis_akis import veri as yagis_akis_verisi

from hesplan import havza_verimi, isletme
from hesplan.denetim import SenaryoHatasi
from hesplan.kaskat import simule_kaskat
from hesplan.makine import kurulu_guc_mw
from hesplan.senaryo import Santral
from hesplan.uygulama import cevrim_ici, depo, epias, model, pencere
from hesplan.uygulama import sunucu as sunucu_modulu
from hesplan.uygulama.sunucu import Sunucu

YEREL = Path("/opt/pw-browsers/chromium")


@pytest.fixture(scope="module")
def tarayici():
    with sync_playwright() as p:
        yol = {"executable_path": str(YEREL)} if YEREL.exists() else {"channel": "chrome"}
        try:
            t = p.chromium.launch(**yol)
        except Error:
            if os.environ.get("CI"):
                raise
            pytest.skip("Chrome yok")
        yield t
        t.close()


@pytest.fixture
def olcumler(monkeypatch):
    """Sahte SCADA: her okumada sıradaki işlev çalışır, istekler `istekler` listesinde kalır."""
    islevler, istekler = [], []

    def oku(g):
        istekler.append(g)
        return islevler.pop(0)()

    monkeypatch.setitem(sunucu_modulu.ISLEMLER, "olcum", oku)
    return islevler, istekler


def proje():
    p = model.yeni_proje()
    ilk = p["santraller"][0]
    ilk["ad"] = "Birinci"
    ikinci = {**copy.deepcopy(ilk), "ad": "İkinci", "ulasim_saat": 0, "gecmis_birakilan_m3s": 0}
    ilk["santral"]["makine"]["boru_kaybi_m"] = 5
    p["santraller"] = [ilk, ikinci]
    return p


def dereli(p):
    """İlk santralin motora giden hâli: dere genişliği 4,8 √Q ile kestirilir (0021), eğim ve pürüzlülük varsayılan."""
    s, akis = p["santraller"][0]["santral"], np.mean(p["santraller"][0]["giris_m3s"])
    genislik = round(4.8 * max(s["turbin_maks_m3s"], akis) ** 0.5, 1)
    dere = {"genislik_m": genislik, "egim": 0.005, "manning": 0.035, "ortalama_m3s": akis}
    return s | {"makine": s["makine"] | {"dere": dere}}


@pytest.fixture
def sayfa(tarayici, tmp_path, monkeypatch, olcumler):
    monkeypatch.setenv("HESPLAN_KLASOR", str(tmp_path / "p"))
    monkeypatch.setenv("HESPLAN_CEVRIMDISI", "1")  # hava kendiliğinden istenmez
    monkeypatch.setitem(sunucu_modulu.ISLEMLER, "ornek", lambda i: proje())

    def baglanti_yok(*_, **__):
        raise SenaryoHatasi("bağlantı yok")

    # Sonuç, testin çalıştığı makinenin internetine ve o günün havasına bağlı olmamalı
    monkeypatch.setattr(sunucu_modulu.cevrim_ici, "_getir", baglanti_yok)
    # Kapanış süren hesapları bekler; çözücü çalışırken Python kapanırsa süreç çöker
    monkeypatch.setattr(Sunucu, "daemon_threads", False)
    s = Sunucu()
    s.baslat()
    # Bilgisayarın saat dilimi sonucu değiştirmemeli: plan Türkiye saatiyledir
    p = tarayici.new_page(
        viewport={"width": 1400, "height": 900}, locale="tr-TR", timezone_id="America/New_York"
    )
    p.set_default_timeout(10_000)
    hatalar = []
    p.on("pageerror", lambda e: hatalar.append(str(e)))
    alinamayan = []
    p.on("requestfailed", lambda i: alinamayan.append(f"{i.url.split('?')[0]}: {i.failure}"))
    p.goto(s.adres)
    try:
        p.wait_for_selector("body[data-hazir]")
    except Error as e:
        pytest.fail(f"Ekran açılmadı. Alınamayan: {alinamayan}, sayfa hatası: {hatalar}\n{e}")
    p.get_by_text("Örnek projeyle dene").click()
    p.get_by_role("button", name="Tek santral, 24 saat").click()
    expect(yaprak(p, "genel")).to_have_attribute("aria-current", "page")
    yield p
    p.close()
    s.shutdown()
    s.server_close()
    assert hatalar == []


def yaprak(p, ekran):
    return p.locator(f"nav [data-ekran={ekran}]")


def kadar(p, kosul):
    """Söz döndüren koşul doğru olana kadar bekler; wait_for_function sözü beklemeden doğru sayar."""
    son = time.monotonic() + 10
    while not p.evaluate(kosul):
        assert time.monotonic() < son, f"Koşul sağlanmadı: {kosul}"
        p.wait_for_timeout(50)


def ekrana_git(p, grup, ekran):
    """Sol ağaçta grubu açar, ekranı seçer."""
    if p.locator(f"[data-grup={grup}]").get_attribute("aria-expanded") == "false":
        p.locator(f"[data-grup={grup}]").click()
    if ekran == "optimizasyon":  # plan ekranının ünite kuralları açık hâli; ayrı satırı yoktur
        ekrana_git(p, grup, "takvim")
        p.get_by_role("group", name="Ünite kuralları").get_by_role("button", name="Kurallı").click()
        expect(p.locator("#opt-calistir")).to_be_visible()
        return
    if not yaprak(p, ekran).count():  # ayrıntı ekranları "İsteğe bağlı" satırının altındadır
        p.locator(f"[data-ek={grup}]").click()
    yaprak(p, ekran).click()
    expect(yaprak(p, ekran)).to_have_attribute("aria-current", "page")


def scada_dosyadan(p):
    ekrana_git(p, "isletme", "scada")
    p.get_by_label("Kaynak").select_option(label="SCADA'nın yazdığı CSV dosyası")
    p.get_by_label("Gelen akış sütunu").fill("q")
    p.keyboard.press("Tab")


def olcum(akis, yas_s=0):
    dogru = {"zaman_kaynagi": "sutun", "kalite": "GOOD"}
    return lambda: {"deger": {"akis": akis}, "hata": {}, "zaman": time.time() - yas_s} | dogru


PLANA = "Gün içi plana yaz"


def test_belirsiz_sayi_modele_girmez(sayfa):
    ekrana_git(sayfa, "model", "turbin")
    kutu, uyari = sayfa.get_by_label("En büyük türbin debisi"), sayfa.locator(".uyari:not(:empty)")
    kutu.fill("12.345")
    kutu.press("Tab")
    expect(uyari).to_contain_text("12345 veya 12,345")
    ekrana_git(sayfa, "model", "turbin")  # ekran modeldeki değerle yeniden çizilir
    expect(kutu).to_have_value("40")
    kutu.fill("12,345")
    kutu.press("Tab")
    expect(uyari).to_have_count(0)
    ekrana_git(sayfa, "model", "turbin")
    expect(kutu).to_have_value("12,345")


def test_ekrandaki_guc_motorunki(sayfa):
    # İki ünitenin toplam gücü; 5 m boru kaybı ve verim eğrisi dahil. Q x H x verim 17,7 MW verir.
    mw = kurulu_guc_mw(Santral(**dereli(proje())))
    assert mw < 16.5
    yazi = f"{mw:.1f}".replace(".", ",")
    ozet = sayfa.locator("[data-grup=model]")
    expect(ozet).to_contain_text(f"{mw:.0f} MW")
    ekrana_git(sayfa, "proje", "genel")
    expect(sayfa.locator(".olculer").first).to_contain_text(yazi)
    ekrana_git(sayfa, "model", "turbin")
    expect(sayfa.locator(".olculer").first).to_contain_text(yazi)


def test_okurken_santral_degisirse_olcum_atilir(sayfa, olcumler):
    islevler, istekler = olcumler
    birak = threading.Event()

    def yavas():
        birak.wait(10)
        return olcum(77.7)()

    islevler += [yavas, olcum(33.3)]
    scada_dosyadan(sayfa)
    with sayfa.expect_response("**/api/olcum") as yanit:
        sayfa.get_by_role("button", name="Şimdi oku").click()
        sayfa.locator("#santral-sec").select_option("1")
        expect(sayfa.get_by_text("Şu an gösterilen ölçümler uydurmadır")).to_be_visible()
        birak.set()
    assert "77.7" in yanit.value.text()
    sayfa.wait_for_timeout(300)
    expect(sayfa.locator("main")).not_to_contain_text("77,7")
    expect(sayfa.get_by_role("button", name=PLANA)).to_be_disabled()
    # Birinci santrale dönünce eski yanıt değil yeni okuma görünür
    sayfa.locator("#santral-sec").select_option("0")
    expect(sayfa.get_by_label("Gelen akış sütunu")).to_have_value("q")
    expect(sayfa.locator("main")).not_to_contain_text("77,7")
    sayfa.get_by_role("button", name="Şimdi oku").click()
    expect(sayfa.locator(".olculer")).to_contain_text("33,3")
    assert len(istekler) == 2


def test_geri_donulunce_geciken_yanit_atilir(sayfa, olcumler):
    islevler, istekler = olcumler
    birak = threading.Event()

    def yavas():
        birak.wait(10)
        return olcum(77.7)()

    islevler += [yavas, olcum(33.3)]
    scada_dosyadan(sayfa)
    oku = sayfa.get_by_role("button", name="Şimdi oku")
    oku.click()
    for sira in ("1", "0"):  # A santralinden B'ye geçip geri dönülür
        sayfa.locator("#santral-sec").select_option(sira)
    expect(sayfa.get_by_label("Gelen akış sütunu")).to_have_value("q")
    oku.click()
    expect(sayfa.locator(".olculer")).to_contain_text("33,3")
    with sayfa.expect_response("**/api/olcum") as yanit:
        birak.set()
    assert "77.7" in yanit.value.text()
    sayfa.wait_for_timeout(300)
    expect(sayfa.locator(".olculer")).to_contain_text("33,3")
    assert len(istekler) == 2


def kotu_kalite():
    raise SenaryoHatasi("SCADA son ölçümü iyi saymıyor (kalite: BAD)")


def test_son_okuma_basarisizsa_onceki_olcum_yazilmaz(sayfa, olcumler):
    olcumler[0].extend([olcum(21.5), kotu_kalite, olcum(22.5)])
    scada_dosyadan(sayfa)
    oku = sayfa.get_by_role("button", name="Şimdi oku")
    plana = sayfa.get_by_role("button", name=PLANA)
    oku.click()
    expect(plana).to_be_enabled()
    oku.click()
    expect(sayfa.locator("main")).to_contain_text("kalite: BAD")
    expect(sayfa.locator(".olculer")).to_contain_text("21,5")  # son bilinen değer görünür
    expect(sayfa.locator("main")).to_contain_text("son bilinen değerdir")
    expect(plana).to_be_disabled()
    plana.evaluate("e => { e.disabled = false; e.click(); }")  # düğme aşılsa da işlev yazmaz
    expect(sayfa.locator("footer")).to_contain_text("Son okuma başarısız")
    expect(yaprak(sayfa, "scada")).to_have_attribute("aria-current", "page")
    oku.click()
    expect(plana).to_be_enabled()
    plana.click()
    expect(sayfa.get_by_label("Ölçülen akış")).to_have_value("22,5")
    main = sayfa.locator("main")
    expect(main).to_contain_text("Ölçüm zamanı doğrulandı. Kalite: GOOD.")
    expect(main).not_to_contain_text("sonra elle değiştirildi")  # yalnız akış ölçüldü
    sayfa.get_by_label("Ölçülen akış").fill("30")
    sayfa.keyboard.press("Tab")
    expect(main).to_contain_text("sonra elle değiştirildi")


def test_zamani_dogrulanmamis_olcum_sorulur(sayfa, olcumler):
    olcumler[0].append(lambda: olcum(21.5)() | {"zaman_kaynagi": "dosya", "kalite": None})
    scada_dosyadan(sayfa)
    sayfa.get_by_role("button", name="Şimdi oku").click()
    sayfa.get_by_role("button", name=PLANA).click()
    sayfa.get_by_role("button", name="Vazgeç").click()
    expect(yaprak(sayfa, "scada")).to_have_attribute("aria-current", "page")
    sayfa.get_by_role("button", name=PLANA).click()
    sayfa.get_by_role("button", name="Doğrulanmadan yaz").click()
    expect(sayfa.locator("main")).to_contain_text("Ölçüm zamanı doğrulanmadı. Kalite bilinmiyor.")


def test_uc_guc_ayri_yazilir(sayfa):
    ekrana_git(sayfa, "model", "sebeke")
    kayip = sayfa.locator("main").get_by_label("Hesapta kullanılan kayıp")
    kayip.fill("10")
    kayip.press("Tab")
    ekrana_git(sayfa, "model", "turbin")
    mw = kurulu_guc_mw(Santral(**dereli(proje())))
    olculer = sayfa.locator(".olculer").first
    for ad, x in (("Hesaplanan en büyük güç", mw), ("Hesaplanan en büyük net güç", 0.9 * mw)):
        satir = olculer.locator("div", has_text=ad)
        expect(satir).to_contain_text(f"{x:.1f}".replace(".", ","))
    etiket = sayfa.get_by_label("Etiket gücü")
    etiket.fill("30")
    etiket.press("Tab")
    expect(olculer).to_contain_text("Etiket gücü")
    expect(sayfa.locator("main")).to_contain_text("etiket gücünden %")
    expect(olculer).to_contain_text(f"{mw:.1f}".replace(".", ","))  # hesap değişmez


def test_eski_olcum_plana_yazilmaz(sayfa, olcumler):
    olcumler[0].append(olcum(77.7, 3 * 3600))
    scada_dosyadan(sayfa)
    sayfa.get_by_role("button", name="Şimdi oku").click()
    expect(sayfa.locator("main")).to_contain_text("180 dakika eski")
    expect(sayfa.get_by_role("button", name=PLANA)).to_be_disabled()


def test_ekranda_beklerken_eskiyen_olcum_yazilmaz(sayfa, olcumler):
    olcumler[0].append(olcum(77.7))
    scada_dosyadan(sayfa)
    sayfa.get_by_role("button", name="Şimdi oku").click()
    dugme = sayfa.get_by_role("button", name=PLANA)
    expect(dugme).to_be_enabled()
    sayfa.evaluate("() => { const t = Date.now; Date.now = () => t() + 16 * 60000; }")
    dugme.click()
    expect(sayfa.locator("footer")).to_contain_text("dakika eski")
    expect(yaprak(sayfa, "scada")).to_have_attribute("aria-current", "page")


def test_baglanti_degisince_eski_olcum_yazilmaz(sayfa, olcumler):
    olcumler[0].append(olcum(77.7))
    scada_dosyadan(sayfa)
    sayfa.get_by_role("button", name="Şimdi oku").click()
    expect(sayfa.locator(".olculer")).to_contain_text("77,7")
    sayfa.get_by_label("Gelen akış carpan").fill("2")
    sayfa.keyboard.press("Tab")
    sayfa.get_by_role("button", name=PLANA).click()
    expect(sayfa.locator("footer")).to_contain_text("Yeniden okuyun")


def test_plana_olcumun_saati_yazilir(sayfa, olcumler):
    tr = timezone(timedelta(hours=3))
    zaman = datetime(2026, 3, 31, 23, 58, tzinfo=tr)  # ölçüm gece yarısından önce, düğme sonra
    ani = zaman.timestamp()
    sayfa.clock.set_fixed_time(datetime(2026, 4, 1, 0, 5, tzinfo=tr))
    olcumler[0].append(lambda: olcum(21.5)() | {"zaman": ani})
    scada_dosyadan(sayfa)
    sayfa.get_by_role("button", name="Şimdi oku").click()
    sayfa.get_by_role("button", name=PLANA).click()
    expect(sayfa.get_by_label("Ölçülen akış")).to_have_value("21,5")
    expect(sayfa.locator("#gi-gun")).to_have_value(f"{zaman:%Y-%m-%d}")
    assert sayfa.get_by_label("Saat", exact=True).evaluate("e => e.selectedIndex") == zaman.hour


def test_uydurma_olcum_sorulmadan_yazilmaz(sayfa):
    ekrana_git(sayfa, "isletme", "scada")
    sayfa.get_by_role("button", name="Şimdi oku").click()
    dugme = sayfa.get_by_role("button", name=PLANA)
    dugme.click()
    sayfa.get_by_role("button", name="Vazgeç").click()
    expect(yaprak(sayfa, "scada")).to_have_attribute("aria-current", "page")
    dugme.click()
    sayfa.get_by_role("button", name="Uydurma değeri yaz").click()
    expect(sayfa.locator("#gi-gun")).to_be_visible()


def saatlik_coz(p):
    ekrana_git(p, "plan", "veri")
    p.locator("#calistir").click()
    expect(yaprak(p, "sonuc")).to_have_attribute("aria-current", "page", timeout=60_000)


def ekran_kodlari(p):
    return p.evaluate("async () => Object.keys((await import('/uygulama.js')).CIZIMLER)")


def test_butun_ekranlar_agacta_ve_aciliyor(sayfa):
    agac = sayfa.evaluate(
        "async () => (await import('/kabuk.js')).AGAC.flatMap((g) => [...g.ekranlar, ...(g.kip ?? []), ...g.ek].map((e) => [g.id, e]))"
    )
    # Başlangıç ekranı "HES Planlayıcı" düğmesinden açılır
    assert sorted(e for _, e in agac) == sorted(set(ekran_kodlari(sayfa)) - {"baslangic"})
    saatlik_coz(sayfa)
    ekrana_git(sayfa, "model", "turbin")
    sayfa.locator("main").get_by_label("En yüksek verim").fill("80")
    sayfa.keyboard.press("Tab")
    saatlik_coz(sayfa)  # karşılaştırma ekranı iki simülasyon ister
    for grup, ekran in agac:
        ekrana_git(sayfa, grup, ekran)
        sayfa.wait_for_timeout(150)
        yazi = sayfa.locator("main").inner_text()
        assert yazi.strip(), ekran
        assert "NaN" not in yazi and "undefined" not in yazi, ekran


def test_agacta_arama_ve_klavye(sayfa):
    ara = sayfa.get_by_label("Ekran ara")
    ara.fill("denge")
    expect(sayfa.locator("nav .yaprak")).to_have_text(["Denge bacası"])
    for _ in range(3):  # grup, birinci santral, ekran
        sayfa.keyboard.press("ArrowDown")
    expect(yaprak(sayfa, "denge")).to_be_focused()
    sayfa.keyboard.press("Enter")
    expect(yaprak(sayfa, "denge")).to_have_attribute("aria-current", "page")
    ara.fill("böyle bir ekran yok")
    expect(sayfa.locator(".agac")).to_contain_text("Bu adda ekran yok")


def test_plan_tek_ekrandir_ve_ayarlar_tasinir(sayfa):
    """Süre, adım ve ünite kuralları bir satırdadır; geçişte süre ve başlangıç günü korunur."""
    ekrana_git(sayfa, "plan", "takvim")

    def grup(ad):
        return sayfa.locator("main").get_by_role("group", name=ad, exact=True)

    def dugme(ad, metin):
        return grup(ad).get_by_role("button", name=metin, exact=True)

    ilk_gun = sayfa.locator("#t-bas").input_value()
    dugme("Süre", "Haftalık").click()
    dugme("Zaman adımı", "15 dk").click()  # kısa adım kuralları açar, en çok 2 gün çözülür
    expect(sayfa.locator("#opt-gun")).to_have_value(ilk_gun)
    expect(sayfa.locator("#opt-saat")).to_have_value("00:00")
    expect(dugme("Ünite kuralları", "Kurallı")).to_have_attribute("aria-pressed", "true")
    expect(dugme("Süre", "2 günlük")).to_have_attribute("aria-pressed", "true")
    expect(dugme("Süre", "Haftalık")).to_be_disabled()
    expect(sayfa.locator("#durum")).to_contain_text("Süre 2 güne indi")
    dugme("Zaman adımı", "1 saat").click()  # kurallar açık kalır
    dugme("Süre", "Haftalık").click()
    expect(dugme("Süre", "Haftalık")).to_have_attribute("aria-pressed", "true")
    expect(dugme("Süre", "Aylık")).to_be_disabled()
    # Tek satır, tek sekme; başka ekrandan dönünce son hâli açılır
    expect(yaprak(sayfa, "optimizasyon")).to_have_count(0)
    expect(yaprak(sayfa, "takvim")).to_have_attribute("aria-current", "page")
    expect(sayfa.locator("[data-sekme=takvim]")).to_have_count(0)
    expect(sayfa.locator("[data-sekme=optimizasyon]")).to_have_count(1)
    ekrana_git(sayfa, "model", "turbin")
    yaprak(sayfa, "takvim").click()
    expect(sayfa.locator("#opt-calistir")).to_be_visible()
    # Öğleden sonra başlayan kurallı plan, kuralsız hâlde ertesi gece yarısı başlar
    sayfa.locator("#opt-saat").fill("13:00")
    sayfa.keyboard.press("Tab")
    dugme("Ünite kuralları", "Kuralsız").click()
    ertesi = (datetime.fromisoformat(ilk_gun) + timedelta(days=1)).date().isoformat()
    expect(sayfa.locator("#t-bas")).to_have_value(ertesi)
    expect(dugme("Süre", "Haftalık")).to_have_attribute("aria-pressed", "true")
    expect(dugme("Süre", "Aylık")).to_be_enabled()


@pytest.mark.parametrize(
    ("eski", "gorunen"),
    [("Optimizasyon", "#opt-calistir"), ("Günlük, haftalık, aylık plan", "#t-bas")],
)
def test_eski_ekran_adlari_aramada_bulunur(sayfa, eski, gorunen):
    sayfa.get_by_label("Ekran ara").fill(eski)
    expect(sayfa.locator("nav .yaprak")).to_have_text(["Plan ve optimizasyon"])
    sayfa.get_by_label("Ekran ara").fill("")
    sayfa.keyboard.press("Control+k")
    sayfa.get_by_label("Komut ara").fill(eski)
    sayfa.locator("#komut-liste [role=option]", has_text=f"eski adı: {eski}").click()
    expect(sayfa.locator(gorunen)).to_be_visible()


def test_calisma_kisayollari_gercek_ekranlari_aciyor(sayfa):
    akis = sayfa.locator("#is-akisi")
    expect(akis).to_be_visible()
    sayfa.locator("#yol-sec").select_option("islet")
    expect(akis).to_contain_text("İşletme çalışması")
    assert akis.locator("[data-ak-is]").count() == 5
    akis.locator("[data-ak-is=hidroloji]").click()
    expect(yaprak(sayfa, "hidroloji")).to_have_attribute("aria-current", "page")
    expect(akis.locator("[data-ak-is=hidroloji]")).to_have_attribute("aria-current", "page")
    akis.locator("[data-ak-is=takvim]").click()
    expect(yaprak(sayfa, "takvim")).to_have_attribute("aria-current", "page")
    sayfa.locator("#yol-sec").select_option("kur")
    expect(akis).to_contain_text("Yatırım çalışması")
    expect(akis.locator("[data-ak-is=takvim]")).to_have_count(0)
    akis.locator("[data-ak-is=fizibilite]").click()
    expect(yaprak(sayfa, "fizibilite")).to_have_attribute("aria-current", "page")
    expect(akis.locator("[data-ak-is=fizibilite]")).to_have_attribute("aria-current", "page")
    # Kısayol ağacın yerine geçmez; ekran arama yine çalışır.
    sayfa.get_by_label("Ekran ara").fill("denge")
    expect(yaprak(sayfa, "denge")).to_be_visible()


def test_denetim_motorun_sonucunu_gosterir(sayfa):
    with sayfa.expect_response("**/api/calistir", timeout=60_000) as yanit:
        saatlik_coz(sayfa)
    beklenen = yanit.value.json()
    maddeler = beklenen["denetim"]["maddeler"]
    ad = {"gecti": "Geçti", "kaldi": "Kaldı", "belirsiz": "Belirsiz", "bilgi": "Bilgi"}
    satirlar = sayfa.locator("#panel .denetim li")
    expect(satirlar.locator("b")).to_have_text([m["ad"] for m in maddeler])
    expect(satirlar.locator(".sonuc")).to_have_text([ad[m["durum"]] for m in maddeler])
    expect(sayfa.locator("#sonuc-durumu")).to_have_text("Güncel")
    expect(sayfa.locator("#cozucu")).to_contain_text(beklenen["denetim"]["yontem"])


def test_girdi_degisince_sonuc_eski_gorunur(sayfa):
    saatlik_coz(sayfa)
    sayfa.locator("#ps-ozellik").click()
    kutu = sayfa.locator("#panel").get_by_label("En yüksek verim")
    kutu.fill("50")
    kutu.press("Tab")
    sayfa.locator("#ps-denetim").click()
    expect(sayfa.locator("#sonuc-durumu")).to_have_text("Güncelliğini yitirdi")
    expect(sayfa.locator("#senaryo-sec")).to_contain_text("(eski sonuç)")
    # Paneldeki alan ayrı bir kopya değildir: kendi ekranında da aynı değer görünür
    ekrana_git(sayfa, "model", "turbin")
    expect(sayfa.locator("main").get_by_label("En yüksek verim")).to_have_value("50")


def test_plan_ekrani_tablo_ve_imlec(sayfa):
    ekrana_git(sayfa, "plan", "takvim")
    sayfa.get_by_role("button", name="Günlük", exact=True).click()
    satirlar = sayfa.locator("#gun-tablosu tbody tr")
    expect(satirlar).to_have_count(24, timeout=60_000)
    satirlar.nth(5).click()
    expect(satirlar.nth(5)).to_have_class(re.compile(r"\bsecili\b"))
    expect(sayfa.locator("#gun-tablosu tr.secili")).to_have_count(1)
    # Yeni çözülen takvim eski motorun kaydı sanılmaz
    sayfa.get_by_role("tab", name="Formüller").click()
    expect(sayfa.locator("#f-HES-GUC-02 table")).to_be_visible()
    expect(sayfa.locator("#formul-motor")).to_have_count(0)
    # Kutudaki üretim, tablodaki saatlik güçlerin toplamıdır
    guc = [
        float(x.replace(".", "").replace(",", "."))
        for x in sayfa.locator("#gun-tablosu tbody td[data-k=mw]").all_inner_texts()
    ]
    kutu = sayfa.locator(".kpi > div", has_text="Üretim").locator("b").inner_text()
    assert float(kutu.split()[0].replace(".", "").replace(",", ".")) == pytest.approx(
        sum(guc), abs=24 * 0.05 + 0.05
    )


def _tam(metin):
    return float(re.sub(r"[^0-9,\-]", "", metin.replace("−", "-")).replace(",", "."))


def test_haftalik_calisma_tablosu_ozetle_ve_hesapla_tutar(sayfa):
    ekrana_git(sayfa, "plan", "takvim")
    tablo = sayfa.locator("#calisma-tablosu")
    expect(tablo.locator("tbody tr")).to_have_count(24, timeout=60_000)
    expect(tablo.locator("thead th")).to_have_count(9)  # saat, 7 gün, toplam
    v = sayfa.evaluate("async () => (await import('./takvim.js')).sonPlan()")
    sn, gunler = v["sonuc"]["santraller"][0], v["gunler"]
    # Hücreler hesabın saatlik gücüdür; duran saatte nokta vardır
    hucreler = [x.split("\n")[0] for x in tablo.locator("tbody td:not(.toplam)").all_inner_texts()]
    for i, metin in enumerate(hucreler):
        guc = sn["guc"][24 * (i % 7) + i // 7]
        assert metin == "·" if guc == 0 else _tam(metin) == pytest.approx(guc, abs=0.051)
    dip = {
        x.locator("th").inner_text(): [_tam(y) for y in x.locator("td").all_inner_texts()]
        for x in tablo.locator("tfoot tr").all()
    }
    su = [sum(sn["turbin"][24 * d : 24 * d + 24]) * 0.0036 for d in range(7)]
    assert dip["Kullanılan su, hm³"] == pytest.approx([*su, sum(su)], abs=6e-4)
    gelir = [x["gelir_tl"] for x in gunler]
    assert dip["Gelir, TL"] == pytest.approx([*gelir, sum(gelir)], abs=0.6)
    assert dip["Çalışma, saat"][:7] == [x["calisma_saati"] for x in gunler]
    # Göl değişimi = gelen - kullanılan - savak - ayrı bırakılan can suyu
    satirlar = sayfa.locator("#gun-ozeti tbody tr, #gun-ozeti tfoot tr")
    expect(satirlar).to_have_count(8)
    for r in satirlar.all():
        t = r.locator("td").all_inner_texts()
        gelen, giden, savak, can, fark = (_tam(x) for x in t[4:9])
        assert gelen - giden - savak - can == pytest.approx(fark, abs=2.1e-3)
    # Başka ölçü seçilince aynı hücreler değişir; fiyat, duran saatte de yazılır
    tablo.page.get_by_role("group", name="Tabloda ne görünsün?").get_by_role(
        "button", name="PTF"
    ).click()
    expect(tablo.locator("tbody td", has_text="·")).to_have_count(0)
    # Güne basınca ayrıntısı açılır; düğme çubuğu tabloyu kaydırmaz
    tablo.locator("thead button").nth(2).click()
    expect(sayfa.locator("#gun-ozeti tr.secili")).to_have_count(1)
    uretim = sayfa.locator("#gun-tablosu td[data-k=mw]").all_inner_texts()
    assert sum(map(_tam, uretim)) == pytest.approx(gunler[2]["enerji_mwh"], abs=0.13)
    # Sıralanan tabloda da basılan saat seçilir
    gun = sayfa.locator("#gun-tablosu")
    gun.get_by_role("button", name="PTF TL/MWh").click()
    ilk = gun.locator("tbody tr").first
    assert ilk.get_attribute("data-sira") != "0"
    ilk.click()
    expect(gun.locator("tr.secili")).to_have_count(1)
    expect(ilk).to_have_class(re.compile(r"\bsecili\b"))


def _excel(sayfa):
    with sayfa.expect_response("**/api/belge") as yanit:
        sayfa.get_by_role("button", name="Excel dosyası", exact=True).click()
    (yol,) = yanit.value.json()["dosyalar"]
    return yol, openpyxl.load_workbook(yol)


def test_plan_exceli_kimligini_yazar_ve_oncekini_ezmez(sayfa):
    """Günlük planda da aynı dosya; içindeki sayılar hesabın sonucudur."""
    ekrana_git(sayfa, "plan", "takvim")
    sayfa.get_by_role("button", name="Günlük", exact=True).click()
    expect(sayfa.locator("#gun-tablosu tbody tr")).to_have_count(24, timeout=60_000)
    expect(sayfa.locator("#calisma-tablosu")).to_have_count(0)
    v, santral = sayfa.evaluate(
        """async () => { const u = (await import('./uygulama.js')).ortak;
        return [(await import('./takvim.js')).sonPlan(), u.proje().santraller[u.secili()].ad]; }"""
    )
    guc, tarih = v["sonuc"]["santraller"][0]["guc"], v["gunler"][0]["tarih"]
    yol, kitap = _excel(sayfa)
    assert santral in yol and tarih in yol
    kunye = {a.value: b.value for a, b in kitap["Kapak"].iter_rows(min_row=3, max_col=2)}
    assert kunye["Santral"] == santral and kunye["Fiyat kaynağı"] and kunye["Su kaynağı"]
    assert kunye["Dönem"].startswith(tarih) and kunye["Zaman adımı"] == "60 dakika"
    satirlar = [
        x for x in kitap["Güç MW"].iter_rows(min_row=4, max_col=2, values_only=True) if x[0]
    ]
    assert [x[1] for x in satirlar] == pytest.approx(guc, abs=1e-3) and len(satirlar) == 24
    adimlar = list(kitap["Adım adım"].iter_rows(min_row=3, values_only=True))
    k = adimlar[0].index("Üretim MWh")
    assert sum(x[k] for x in adimlar[1:] if x[0]) == pytest.approx(sum(guc), abs=0.01)
    eski = Path(yol).read_bytes()
    yol2, _ = _excel(sayfa)
    assert yol2 != yol and Path(yol).read_bytes() == eski
    # Aynı tarihli başka senaryo: debi yarıya iner, dosyanın adı, kapağı ve sayıları kendisinindir
    sayfa.evaluate(
        """async () => { const u = (await import('./uygulama.js')).ortak;
        u.degistir((p) => { p.senaryolar.find((x) => x.id === p.senaryo).ad = "Kurak";
          const s = p.santraller[u.secili()]; s.ad = "Öbür santral"; s.santral.turbin_maks_m3s /= 2; }); await u.ciz(); }"""
    )
    kadar(
        sayfa,
        "() => document.querySelector('#gun-tablosu') && !document.querySelector('.bilgi.suruyor')",
    )
    yeni = sayfa.evaluate(
        "async () => (await import('./takvim.js')).sonPlan().sonuc.santraller[0].guc"
    )
    assert max(yeni) < 0.75 * max(guc)
    yol3, kitap = _excel(sayfa)
    kunye = {a.value: b.value for a, b in kitap["Kapak"].iter_rows(min_row=3, max_col=2)}
    assert (kunye["Santral"], kunye["Senaryo"]) == ("Öbür santral", "Kurak")
    assert "Öbür santral" in yol3 and "Kurak" in yol3 and Path(yol).read_bytes() == eski
    satirlar = [
        x for x in kitap["Güç MW"].iter_rows(min_row=4, max_col=2, values_only=True) if x[0]
    ]
    assert [x[1] for x in satirlar] == pytest.approx(yeni, abs=1e-3)


def test_calisma_tablosu_saatten_kisa_adimlari_toplar(sayfa):
    """15 dakika 10 MW ve 20 m³/s, PTF 1000, açılış 200 TL; gece yarısını aşan çalışma tek açılıştır."""
    r = sayfa.evaluate(
        """async () => {
        const { hazirla, araliklarYaz, gunTablosu, gunOzeti, calismaTablosu } = await import('./plantablo.js');
        const adim = (zaman, c, acilis = 0) => ({ zaman, ptf: 1000, gelen_m3s: 4, savak_m3s: 1, can_m3s: 0.5, turbin_m3s: c ? 20 : 0, mw: c ? 10 : 0,
          gelir_tl: (c ? 2500 : 0) - 200 * acilis, gider_tl: 200 * acilis, acilis, hacim_hm3: 5, uniteler_mw: [c ? 10 : 0] });
        const z = (d, s, k) => `2026-01-0${d}T${String(s).padStart(2, "0")}:${String(15 * k).padStart(2, "0")}`, l = [];
        for (const d of [1, 2]) for (let s = 0; s < 24; s++) for (let k = 0; k < 4; k++) {
          const gece = d === 1 ? s === 23 && k > 1 : s === 0 && k < 1;  // 23:30 - 00:15
          l.push(adim(z(d, s, k), gece || (d === 1 && s === 5 && k === 0), +((d === 1 && s === 5 && k === 0) || (d === 1 && s === 23 && k === 2))));
        }
        const p = hazirla({ saat: 0.25, ilk_hacim: 5, adlar: ["U1"], adimlar: l }), kisa = ({ adimlar, ...x }) => x;
        document.querySelector("main").append(gunTablosu(p, 0, "dene-gun"), gunTablosu(p, 0, "dene-adim", { adim: true }), gunOzeti(p, "dene-ozet"), calismaTablosu(p, "dene-hafta"));
        return { saat: kisa(p.saatler.get("2026-01-01T05")), gunler: p.gunler.map(kisa), toplam: p.toplam, yazi: p.gunler.map((g) => araliklarYaz(g.araliklar)) };
        }"""
    )
    s = r["saat"]
    assert (s["mw"], s["mwh"], s["calisma_saat"]) == pytest.approx((2.5, 2.5, 0.25))
    assert s["su_hm3"] == pytest.approx(0.018)
    assert (s["brut_tl"], s["gelir_tl"], s["satis_ptf"]) == pytest.approx((2500, 2300, 1000))
    assert [g["acilis"] for g in r["gunler"]] == [2, 0]
    assert r["yazi"] == ["05-05:15, 23:30-24", "00-00:15"]
    assert r["toplam"]["mwh"] == pytest.approx(10)  # 4 çeyrek saat x 10 MW
    assert r["toplam"]["brut_tl"] - r["toplam"]["gider_tl"] == pytest.approx(9600)
    assert r["toplam"]["gelen_hm3"] == pytest.approx(4 * 48 * 0.0036)
    expect(sayfa.locator("#dene-gun tbody tr")).to_have_count(24)
    expect(sayfa.locator("#dene-adim tbody tr")).to_have_count(96)
    expect(sayfa.locator("#dene-hafta tbody tr").nth(5).locator("td").first).to_contain_text(
        "15 dk"
    )
    expect(sayfa.locator("#dene-ozet tfoot")).to_contain_text("9.600")


def test_duran_saatin_gideri_ve_su_kalemleri_gorunur(sayfa):
    """1. saat 10 MW, 2. saatte durdurma 50 TL; gelen 20, türbin 10, savak 3, ayrı can suyu 2 m³/s."""
    r = sayfa.evaluate(
        """async () => {
        const { hazirla, gunOzeti, calismaTablosu } = await import('./plantablo.js');
        const x = { ptf: 1000, gelen_m3s: 20, savak_m3s: 3, can_m3s: 2, turbin_m3s: 10, mw: 10, gelir_tl: 10000, gider_tl: 0, acilis: 0, hacim_hm3: 5.018 };
        const p = hazirla({ saat: 1, ilk_hacim: 5, adlar: null, adimlar: [{ ...x, zaman: "2026-01-01T00:00" },
          { ...x, zaman: "2026-01-01T01:00", gelen_m3s: 0, savak_m3s: 0, can_m3s: 0, turbin_m3s: 0, mw: 0, gelir_tl: -50, gider_tl: 50 }] });
        document.querySelector("main").append(calismaTablosu(p, "dene-hafta"), gunOzeti(p, "dene-ozet"));
        const { gunler, saatler, adimlar, ...y } = p; return y.toplam; }"""
    )
    assert (r["brut_tl"], r["gider_tl"], r["gelir_tl"]) == (10000, 50, 9950)
    su = [r[k] for k in ("gelen_hm3", "su_hm3", "savak_hm3", "can_hm3", "hacim_farki")]
    assert su == pytest.approx([0.072, 0.036, 0.0108, 0.0072, 0.018])
    sayfa.get_by_role("group", name="Tabloda ne görünsün?").last.get_by_role(
        "button", name="Gelir"
    ).click()
    hucreler = sayfa.locator("#dene-hafta tbody td")
    expect(hucreler.nth(0)).to_have_text("10.000")
    expect(hucreler.nth(1)).to_have_text(re.compile(r"[-−]50"))
    expect(hucreler.nth(1)).to_have_class("durur")
    expect(hucreler.nth(2)).to_have_text("–")  # planda olmayan saat


def test_adimdaki_su_kalemleri_ve_kismi_saat(sayfa):
    """23:30'da başlayan yarım saatlik adım: gelen 20, türbin 10, savak 3, ayrı can suyu 2 m³/s."""
    sayfa.evaluate(
        """async () => {
        const { hazirla, gunTablosu, calismaTablosu, excelDugmesi } = await import('./plantablo.js');
        const x = { ptf: 1000, gelen_m3s: 20, savak_m3s: 3, can_m3s: 2, turbin_m3s: 10, mw: 10, gelir_tl: 5000, gider_tl: 0, acilis: 0, uniteler_mw: [10], uniteler_m3s: [10] };
        const p = hazirla({ saat: 0.5, ilk_hacim: 5, adlar: ["U1"], dosya: "deneme", kunye: [["Santral", "A"]],
          adimlar: [{ ...x, zaman: "2026-01-01T23:30", hacim_hm3: 5.009 }, { ...x, zaman: "2026-01-02T00:00", hacim_hm3: 5.018 }] });
        document.querySelector("main").replaceChildren(calismaTablosu(p, "dene-hafta"), gunTablosu(p, 0, "dene-adim", { adim: true })); }"""
    )
    # Adımın kapsadığı süre hücrede yazar: 10 MW tam saatin değil 30 dakikanın gücüdür
    hucre = sayfa.locator("#dene-hafta tbody tr").last.locator("td").first
    expect(hucre).to_contain_text("30 dk")
    expect(hucre).to_have_attribute("title", re.compile("23:30-24:00 arasını kapsar"))
    expect(sayfa.locator("#dene-adim thead")).to_contain_text("Savak")
    _, kitap = _excel(sayfa)
    bas, ilk = [
        x for x in kitap["Adım adım"].iter_rows(min_row=3, max_row=4, values_only=True) if x[0]
    ]
    a = dict(zip(bas, ilk, strict=True))
    su = [a[f"{k} m³/s"] for k in ("Gelen su", "Türbin debisi", "Savak", "Ayrı bırakılan can suyu")]
    assert su == [20, 10, 3, 2]
    assert a["Göl hm³"] == pytest.approx(5 + (20 - 10 - 3 - 2) * 1800 / 1e6)  # 5,009
    bas, *gunler = kitap["Gün gün"].iter_rows(min_row=3, max_row=4, values_only=True)
    g = dict(zip(bas, gunler[0], strict=True))
    assert g["Göl değişimi hm³"] == pytest.approx(0.009)
    assert g["Ayrı bırakılan can suyu hm³"] == pytest.approx(0.0036)


@pytest.mark.parametrize(("en", "boy", "acik"), [(1920, 1080, True), (1280, 720, False)])
def test_sag_panel_ekrana_uyar(sayfa, en, boy, acik):
    sayfa.set_viewport_size({"width": en, "height": boy})
    panel, dugme, main = (sayfa.locator(x) for x in ("#panel", "#panel-dugme", "main"))
    expect(panel).to_be_visible(visible=acik)
    ilk_en = main.bounding_box()["width"]
    dugme.click()
    expect(panel).to_be_visible(visible=not acik)
    if acik:
        assert main.bounding_box()["width"] > ilk_en
        dugme.click()
        kulp = sayfa.locator("#panel-kulp")
        once = panel.bounding_box()["width"]
        kulp.press("ArrowLeft")
        assert panel.bounding_box()["width"] == pytest.approx(once + 20, abs=1)
    else:
        assert main.bounding_box()["width"] == ilk_en  # çekmece ortadaki alanı daraltmaz
        sayfa.keyboard.press("Escape")
        expect(panel).to_be_hidden()
        expect(dugme).to_be_focused()
    tasma = "document.documentElement.scrollWidth - document.documentElement.clientWidth"
    assert sayfa.evaluate(tasma) <= 0


def test_proje_kaydedilip_acilir(sayfa):
    sayfa.locator("#proje-adi").fill("Deneme projesi")
    sayfa.keyboard.press("Tab")
    ekrana_git(sayfa, "model", "turbin")
    debi = sayfa.locator("main").get_by_label("En büyük türbin debisi")
    debi.fill("33")
    debi.press("Tab")
    sayfa.get_by_role("button", name="Kaydet", exact=True).click()
    expect(sayfa.locator("footer")).to_contain_text("Kaydedildi")
    debi.fill("22")
    debi.press("Tab")
    sayfa.get_by_role("button", name="Aç", exact=True).click()
    sayfa.get_by_role("dialog").get_by_role("button", name="Deneme projesi").click()
    sayfa.get_by_role("button", name="Kaydetmeden devam et").click()
    expect(yaprak(sayfa, "genel")).to_have_attribute("aria-current", "page")
    ekrana_git(sayfa, "model", "turbin")
    expect(debi).to_have_value("33")


def test_eski_planin_veri_kaynagi_degismez(sayfa):
    ekrana_git(sayfa, "plan", "takvim")
    durum, listeler = sayfa.locator("#sonuc-durumu"), sayfa.locator("#panel .veri-kaynagi")
    expect(durum).to_have_text("Güncel", timeout=60_000)
    sayfa.get_by_role(
        "button", name="Aylık", exact=True
    ).click()  # aylık plan kendiliğinden çözülmez
    sayfa.locator("#calistir").click()
    expect(sayfa.locator("#panel")).to_contain_text("30 günlük plan", timeout=60_000)
    expect(durum).to_have_text("Güncel", timeout=60_000)
    expect(listeler).to_have_count(1)
    expect(listeler).not_to_contain_text("Bugünkü akış")
    akis = sayfa.locator("main").get_by_label("Ölçülen akış")
    akis.fill("12")
    akis.press("Tab")
    expect(durum).to_have_text("Güncelliğini yitirdi")
    expect(listeler).to_have_count(2)
    expect(listeler.first).not_to_contain_text("Bugünkü akış")
    expect(listeler.last).to_contain_text("Bugünkü akış")
    sayfa.locator("#calistir").click()
    expect(durum).to_have_text("Güncel", timeout=60_000)
    expect(listeler).to_have_count(1)
    expect(listeler).to_contain_text("Bugünkü akış")


def test_iki_yol_korunur(sayfa):
    sayfa.locator("#yol-sec").select_option(label="Yeni santral")
    expect(sayfa.locator("#hesap-sec option:checked")).to_have_text("Kârlılık (yatırım)")
    sayfa.locator("#yol-sec").select_option(label="Santralimi işlet")
    expect(sayfa.locator("#hesap-sec option:checked")).to_have_text("Günlük plan")


def verim_yaz(p, deger):
    ekrana_git(p, "model", "turbin")
    kutu = p.locator("main").get_by_label("En yüksek verim")
    kutu.fill(deger)
    kutu.press("Tab")


def senaryo_kopyala(p, ad):
    ekrana_git(p, "senaryo", "senaryolar")
    p.get_by_role("button", name="Açık senaryoyu kopyala").click()
    p.locator("dialog").get_by_label("Ad", exact=True).fill(ad)
    p.get_by_role("button", name="Kopyala ve aç").click()
    expect(p.locator("#senaryo-sec option:checked")).to_have_text(ad)


def senaryo_satiri(p, ad):
    return p.locator(f'tr[data-senaryo="{ad}"]')


def test_gec_biten_cizim_kaydedildi_yazisini_silmez(sayfa):
    """Ekran çizilirken Kaydet'e basılır: çizim sonradan bitince de bildirim kalır."""
    ekrana_git(sayfa, "model", "dinamik")
    ekrana_git(sayfa, "model", "turbin")
    bekleyen, birak = [], []
    sayfa.route("**/api/kurulu_guc", lambda yol: yol.continue_() if birak else bekleyen.append(yol))
    verim_yaz(sayfa, "71")
    yaprak(sayfa, "dinamik").click()
    sayfa.get_by_role("button", name="Kaydet", exact=True).click()
    expect(sayfa.locator("footer")).to_contain_text("Kaydedildi")
    assert bekleyen
    birak.append(True)
    for yol in bekleyen:
        yol.continue_()
    expect(sayfa.locator("main")).to_contain_text("Atalet süresi Tm")
    expect(sayfa.locator("footer")).to_contain_text("Kaydedildi")


def test_senaryolar_birbirini_degistirmez(sayfa):
    main = sayfa.locator("main")
    senaryo_kopyala(sayfa, "Düşük verim")
    verim_yaz(sayfa, "70")
    ekrana_git(sayfa, "senaryo", "senaryolar")
    fark = sayfa.locator("#farklar tbody tr").filter(has_text="1. santral")
    expect(fark).to_have_count(1)
    expect(fark.locator("td")).to_have_text(["1. santral", "En yüksek verim", "90", "70", "%"])
    sayfa.locator("#senaryo-sec").select_option(label="Baz senaryo")
    ekrana_git(sayfa, "model", "turbin")
    expect(main.get_by_label("En yüksek verim")).to_have_value("90")
    # Geri al, yalnız açık senaryonun değişikliklerini geri alır
    verim_yaz(sayfa, "85")
    sayfa.get_by_role("button", name="Geri al").click()
    expect(main.get_by_label("En yüksek verim")).to_have_value("90")
    sayfa.locator("#senaryo-sec").select_option(label="Düşük verim")
    expect(main.get_by_label("En yüksek verim")).to_have_value("70")
    # Kaydedip açınca iki senaryo da aynı kalır
    sayfa.get_by_role("button", name="Kaydet", exact=True).click()
    expect(sayfa.locator("footer")).to_contain_text("Kaydedildi")
    sayfa.get_by_role("button", name="Aç", exact=True).click()
    sayfa.locator("dialog .liste button").first.click()
    expect(sayfa.locator("dialog")).to_be_hidden()
    # Pencere, proje okunmadan kapanır; durum yazısı değişince yeni proje ekrandadır
    expect(sayfa.locator("footer")).not_to_contain_text("Kaydedildi")
    expect(sayfa.locator("#senaryo-sec option:checked")).to_have_text("Düşük verim")
    ekrana_git(sayfa, "model", "turbin")
    expect(main.get_by_label("En yüksek verim")).to_have_value("70")
    sayfa.locator("#senaryo-sec").select_option(label="Baz senaryo")
    expect(main.get_by_label("En yüksek verim")).to_have_value("90")


def test_toplu_cozum_hata_ve_kiyas(sayfa):
    senaryo_kopyala(sayfa, "Düşük verim")
    verim_yaz(sayfa, "70")
    ekrana_git(sayfa, "senaryo", "senaryolar")
    sayfa.get_by_role("button", name="Seçilenleri çöz").click()
    for ad in ("Baz senaryo", "Düşük verim"):
        expect(senaryo_satiri(sayfa, ad)).to_contain_text("Güncel", timeout=60_000)
    expect(sayfa.locator("footer")).to_contain_text("2 senaryo çözüldü")
    # Çözülemeyen değişiklik yeni bir sonuç gibi görünmez, eskisi silinmez
    ekrana_git(sayfa, "plan", "veri")
    sayfa.locator('.veri [data-i="0"][data-j="2"]').fill("900")  # sudan çok can suyu
    sayfa.keyboard.press("Tab")
    ekrana_git(sayfa, "senaryo", "senaryolar")
    expect(senaryo_satiri(sayfa, "Düşük verim")).to_contain_text("Eski sonuç: girdiler değişti")
    sayfa.get_by_role("button", name="Seçilenleri çöz").click()
    expect(senaryo_satiri(sayfa, "Düşük verim")).to_contain_text("Çözülemedi", timeout=60_000)
    expect(sayfa.locator("footer")).to_contain_text("1 senaryo çözülemedi")
    ekrana_git(sayfa, "senaryo", "kiyas")
    tablo = sayfa.locator("#kiyas-tablosu")
    expect(tablo.locator("thead th")).to_have_text(
        ["Sonuç", "Baz senaryo, Simülasyon 1", "Düşük verim, Simülasyon 2"]
    )
    expect(tablo.locator("tr", has_text="Enerji (MWh)")).to_contain_text("−%")
    expect(sayfa.locator("main .bilgi")).to_contain_text(
        ["Güncel olmayan sonuç: Düşük verim, Simülasyon 2"]
    )
    sayfa.get_by_role("button", name="Excel dosyası (CSV)").click()
    expect(sayfa.locator("footer")).to_contain_text("senaryo-karsilastirma.csv")
    dosya = Path(sayfa.locator("#durum").inner_text().split(": ", 1)[1])
    metin = dosya.read_text(encoding="utf-8-sig")
    assert "Enerji" in metin and "Hesap motoru" in metin and "NaN" not in metin
    # Silinen senaryonun sonucu da gider
    ekrana_git(sayfa, "senaryo", "senaryolar")
    senaryo_satiri(sayfa, "Düşük verim").get_by_role("button", name="Sil").click()
    sayfa.get_by_role("button", name="Senaryoyu sil").click()
    expect(sayfa.locator(".senaryolar tbody tr")).to_have_count(1)
    expect(yaprak(sayfa, "kiyas")).to_be_disabled()


def test_farkli_donem_uyarisi(sayfa):
    senaryo_kopyala(sayfa, "Kısa")
    ekrana_git(sayfa, "plan", "veri")
    sayfa.get_by_role("button", name="Dönemi değiştir").click()
    sayfa.get_by_label("Adım sayısı").fill("12")
    sayfa.get_by_role("button", name="Uygula").click()
    ekrana_git(sayfa, "senaryo", "senaryolar")
    sayfa.get_by_role("button", name="Seçilenleri çöz").click()
    expect(sayfa.locator("footer")).to_contain_text("2 senaryo çözüldü", timeout=60_000)
    ekrana_git(sayfa, "senaryo", "kiyas")
    expect(sayfa.locator("main .bilgi").first).to_contain_text("Dönem aynı değil")


def test_suren_hesap_durdurulur(sayfa, monkeypatch):
    birak, durdurulan = threading.Event(), []
    asil = sunucu_modulu.ISLEMLER["calistir"]

    def yavas(istek):
        birak.wait(10)
        return asil(istek)

    monkeypatch.setitem(sunucu_modulu.ISLEMLER, "calistir", yavas)
    monkeypatch.setitem(sunucu_modulu.ISLEMLER, "iptal", lambda i: durdurulan.append(i["is"]))
    ekrana_git(sayfa, "plan", "veri")
    sayfa.locator("#calistir").click()
    sayfa.get_by_role("button", name="Durdur").click()
    expect(sayfa.locator("footer")).to_contain_text("Hesap durduruldu")
    expect(sayfa.locator("#durdur")).to_be_hidden()
    birak.set()
    sayfa.wait_for_timeout(500)
    expect(yaprak(sayfa, "sonuc")).to_be_disabled()  # geciken yanıt sonuç olmaz
    assert len(durdurulan) == 1
    saatlik_coz(sayfa)


def son_istekler(p, ad):
    """Toplu veya tekli çözümde motora giden projeler, sırasıyla."""
    giden = []
    p.on(
        "request",
        lambda i: giden.append(i.post_data_json) if i.url.endswith("/api/" + ad) else None,
    )
    return giden


@pytest.mark.parametrize("acik", ["Baz senaryo", "Sabit düşü"])
def test_pasif_senaryo_acik_olandan_alan_almaz(sayfa, acik):
    # Tesis ayrıntısı ve hesap ayarı bazda hiç yazılmamıştır; kopyada düşü sabitlenir
    senaryo_kopyala(sayfa, "Sabit düşü")
    ekrana_git(sayfa, "proje", "ayarlar")
    sayfa.get_by_label("Düşü göl seviyesine göre değişsin").uncheck()
    ekrana_git(sayfa, "senaryo", "senaryolar")
    fark = sayfa.locator("#farklar tbody tr")
    expect(fark).to_have_count(1)
    expect(fark).to_contain_text("Hesap ayarları")
    sayfa.locator("#senaryo-sec").select_option(label=acik)
    expect(sayfa.locator(".senaryolar tr.secili")).to_contain_text(acik)
    giden = son_istekler(sayfa, "calistir")
    sayfa.get_by_role("button", name="Seçilenleri çöz").click()
    expect(sayfa.locator("footer")).to_contain_text("2 senaryo çözüldü", timeout=60_000)
    egriler = [g["proje"]["santraller"][0]["rezervuar"].get("dusu_egrisi") for g in giden]
    assert len(egriler[0]) == 31 and egriler[1] is None
    # Aynı senaryo açıkken tek başına çözülünce de aynı model kurulur: kayıt güncel sayılır
    for ad in ("Baz senaryo", "Sabit düşü"):
        sayfa.locator("#senaryo-sec").select_option(label=ad)
        expect(senaryo_satiri(sayfa, ad)).to_contain_text("Güncel")


def test_eski_girdiye_donunce_guncel_sonuc_gosterilir(sayfa):
    for verim in ("80", "90"):  # örnek proje 90 ile başlar: S1 = 90, S2 = 80, sonra yine 90
        saatlik_coz(sayfa)
        verim_yaz(sayfa, verim)
    ekrana_git(sayfa, "senaryo", "senaryolar")
    satir = senaryo_satiri(sayfa, "Baz senaryo")
    expect(satir).to_contain_text("Güncel")
    expect(sayfa.locator("#senaryo-sec option:checked")).to_have_text("Baz senaryo")
    gelir = satir.locator("td").nth(3).inner_text()
    sayfa.get_by_role("button", name="Seçilenleri çöz").click()
    expect(sayfa.locator("footer")).to_contain_text("sonuçları güncel")
    ekrana_git(sayfa, "senaryo", "kiyas")
    ilk = sayfa.locator("#kiyas-tablosu tbody tr").first.locator("td")
    expect(ilk.nth(1)).to_have_text(gelir)
    ekrana_git(sayfa, "plan", "sonuc")
    expect(sayfa.get_by_label("Çalışma adı")).to_have_value("Simülasyon 1")
    sayfa.get_by_label("Gösterilen simülasyon").select_option(label="Simülasyon 2 (eski)")
    expect(sayfa.get_by_label("Çalışma adı")).to_have_value("Simülasyon 2")


def model_raporu(p):
    p.evaluate("document.querySelector('[data-is=rapor], #rapor').click()")
    p.get_by_role("button", name="Yalnız saatlik model raporu").click()


def rapor_al(p):
    """Rapor düğmesine basar; yeniden çözülen kaydı, künyeyi, formül CSV'sini ve klasörü verir."""
    with p.expect_response(lambda c: c.url.endswith("/api/calistir"), timeout=60_000) as cevap:
        model_raporu(p)
    expect(p.locator("footer")).to_contain_text("Rapor ve Excel dosyaları yazıldı", timeout=60_000)
    klasor = Path(p.locator("#durum").inner_text().split(": ", 1)[1])
    metin = (klasor / "rapor.html").read_text(encoding="utf-8")
    with (klasor / "formuller.csv").open(encoding="utf-8-sig", newline="") as d:
        satirlar = list(csv.DictReader(d, delimiter=";"))
    return cevap.value.json(), metin[metin.index("Hesabın künyesi") :], satirlar, klasor


def test_kayitli_yatirim_sonucu_sonradan_degismez(sayfa):
    ekrana_git(sayfa, "ekonomi", "ekonomi")
    sayfa.get_by_role("button", name="Ekonomik analiz ekle").click()
    sayfa.get_by_text("Bir yıldan kısa dönemin sonucunu").click()
    saatlik_coz(sayfa)
    npv = sayfa.locator("#kiyas-tablosu tr", has_text="NPV").locator("td")

    def yatirim_yaz(deger):
        ekrana_git(sayfa, "ekonomi", "ekonomi")
        kutu = sayfa.get_by_label("Yatırım, 0. yıl")
        kutu.fill(deger)
        kutu.press("Tab")

    yatirim_yaz("10")
    saatlik_coz(sayfa)  # plan aynı kalsa da yeni ekonomiyle yeni kayıt olur
    ekrana_git(sayfa, "senaryo", "kiyas")
    ilk = npv.all_inner_texts()
    assert len(set(ilk[1:])) == 2
    yatirim_yaz("20")
    ekrana_git(sayfa, "senaryo", "kiyas")
    expect(npv).to_have_text(ilk)
    expect(sayfa.locator("main .bilgi")).to_contain_text(["Çözümden sonra değişti, ekonomi"])
    saatlik_coz(sayfa)
    ekrana_git(sayfa, "senaryo", "kiyas")
    assert npv.all_inner_texts()[1:3] == ilk[1:] and npv.count() == 4
    # Yalnız yatırım değişti: rapor eski kaydın künyesiyle yeni ekonomiyi karıştırmaz, yeni kayıt alır
    yatirim_yaz("30")
    kayit, kunye, satirlar, klasor = rapor_al(sayfa)
    assert kayit["ekonomi"]["girdi"]["yatirim_tl"][0] == 30e6
    assert kayit["kunye"]["ozet"] in kunye and "Simülasyon 4" in kunye and "Uyarı" not in kunye
    npv_csv = {
        x["simge"]: float(x["deger"].replace(",", "."))
        for x in satirlar
        if x["formul"] == "EKO-NPV-01"
    }
    assert npv_csv["NPV"] == pytest.approx(kayit["ekonomi"]["npv_tl"], rel=1e-9)
    assert 30e6 in npv_csv.values()
    ekonomi = re.sub(r"<[^>]+>|\s+", " ", (klasor / "ekonomi.html").read_text(encoding="utf-8"))
    assert re.search(r"Birikim +0 +30,0 +0,0 ", ekonomi)  # nakit akışı, 0. yıl, milyon TL


def test_baska_motorun_kaydi_ayrica_yazilir(sayfa):
    def eski_motor(yol):
        cevap = yol.fetch()
        veri = cevap.json()
        veri["kunye"]["motor"]["parmak_izi"] = "eski"
        yol.fulfill(response=cevap, json=veri)

    sayfa.route("**/api/calistir", eski_motor)
    saatlik_coz(sayfa)
    sayfa.get_by_role("tab", name="Formüller").click()
    expect(sayfa.locator("#formul-motor")).to_contain_text("orijinal hesabın izi değildir")
    sayfa.unroute("**/api/calistir")
    kayit, kunye, _, _ = rapor_al(sayfa)  # rapor mevcut motorla yeniden çözülen kayda dayanır
    assert kayit["kunye"]["motor"]["parmak_izi"] in kunye and "Simülasyon 2" in kunye
    expect(sayfa.locator("#formul-motor")).to_have_count(0)


def test_ayni_seri_baska_kaynaktan_gelince_yeni_kayit_olur(sayfa):
    giden = son_istekler(sayfa, "calistir")
    cozum = functools.partial(
        sayfa.expect_response, lambda c: c.url.endswith("/api/calistir"), timeout=60_000
    )
    with cozum() as cevap:
        saatlik_coz(sayfa)
    model, ilk = giden[0]["proje"], cevap.value.json()
    s = model["santraller"][0]
    baslangic = datetime.fromisoformat(model["baslangic"])
    satirlar = ["zaman;giris_m3s;can_suyu_m3s;fiyat_tl_mwh"]
    for i, d in enumerate(
        zip(s["giris_m3s"], s["can_suyu_m3s"], model["fiyat_tl_mwh"], strict=True)
    ):
        zaman = baslangic + timedelta(hours=i * model["adim_saat"])
        satirlar.append(";".join([zaman.isoformat(timespec="minutes"), *map(repr, d)]))
    ekrana_git(sayfa, "plan", "veri")
    dosya = {"name": "seri.csv", "mimeType": "text/csv", "buffer": "\n".join(satirlar).encode()}
    sayfa.locator("input[type=file][accept*=csv]").set_input_files(dosya)
    sayfa.locator("dialog").get_by_role("button", name="Birinci").click()
    expect(sayfa.locator("footer")).to_contain_text("adım okundu")
    ekrana_git(sayfa, "senaryo", "senaryolar")
    expect(senaryo_satiri(sayfa, "Baz senaryo")).to_contain_text("değişen: veri kaynağı")
    with cozum() as cevap:
        sayfa.get_by_role("button", name="Seçilenleri çöz").click()
    expect(senaryo_satiri(sayfa, "Baz senaryo")).to_contain_text("Güncel", timeout=60_000)
    ekrana_git(sayfa, "senaryo", "kiyas")
    expect(sayfa.locator("#kiyas-tablosu")).to_contain_text("Simülasyon 2")
    ikinci = cevap.value.json()
    assert "CSV dosyası" not in str(ilk["kunye"]["kaynaklar"])
    assert "CSV dosyası" in str(ikinci["kunye"]["kaynaklar"])
    assert ilk["kunye"]["ozet"] != ikinci["kunye"]["ozet"] and ilk["ozet"] == ikinci["ozet"]
    # Kaynak da aynıysa yeniden çözülmez
    saatlik_coz(sayfa)
    ekrana_git(sayfa, "senaryo", "senaryolar")
    sayfa.get_by_role("button", name="Seçilenleri çöz").click()
    expect(sayfa.locator("footer")).to_contain_text("sonuçları güncel")
    assert len(giden) == 2
    # Yalnız kaynak değişti (aynı seri bu kez öbür santrale yüklendi): rapor da yeni kaydı anlatır
    ekrana_git(sayfa, "plan", "veri")
    sayfa.locator("input[type=file][accept*=csv]").set_input_files(dosya)
    sayfa.locator("dialog").get_by_role("button", name="İkinci").click()
    expect(sayfa.locator("footer")).to_contain_text("adım okundu")
    kayit, kunye, _, _ = rapor_al(sayfa)
    assert kayit["kunye"]["ozet"] in kunye and "Simülasyon 3" in kunye
    assert "CSV dosyası (İkinci)" in kunye and "Uyarı" not in kunye


def test_tarama_ve_belirsizlik(sayfa):
    ekrana_git(sayfa, "proje", "ayarlar")  # sabit düşüde her deneme bir kez çözülür
    sayfa.get_by_label("Düşü göl seviyesine göre değişsin").uncheck()
    ekrana_git(sayfa, "senaryo", "tarama")
    coz = sayfa.get_by_role("button", name="Denemeleri çöz")
    satir = sayfa.locator("#tr-tablo tbody tr")

    def yaz(ad, deger):
        kutu = sayfa.get_by_label(ad)
        kutu.fill(deger)
        kutu.press("Tab")
        expect(sayfa.get_by_label(ad)).to_have_value(deger)

    yaz("Nokta sayısı", "3")
    coz.click()
    expect(satir).to_have_count(3, timeout=60_000)
    expect(satir.nth(1)).to_contain_text("%100")
    sayfa.get_by_role("button", name="Hassasiyet").click()
    coz.click()
    expect(satir.first).to_contain_text("Bugünkü değerler", timeout=60_000)
    sayfa.get_by_role("button", name="Belirsizlik", exact=True).click()
    yaz("Deneme sayısı", "10")
    with sayfa.expect_response("**/api/tarama_dagilim", timeout=60_000):
        coz.click()
    expect(satir).to_have_count(2)
    # Dağılımın ekseni bin TL: uçlardaki kutuların ortası P90 ile P10'u içine alır
    p90, p10 = (
        float(satir.first.locator("td").nth(i).inner_text().replace(".", "")) for i in (3, 5)
    )
    eksen = [
        float(x.replace(".", "").replace(",", "."))
        for x in sayfa.get_by_role("img", name="Gelirin dağılımı")
        .locator("text")
        .evaluate_all("l => l.filter((e) => +e.getAttribute('y') > 195).map((e) => e.textContent)")
    ]
    assert eksen == sorted(eksen) and eksen[0] < p90 / 1000 < p10 / 1000 < 1.2 * eksen[-1]
    ilk = satir.first.inner_text()
    yaz("Tohum", "2")
    expect(satir).to_have_count(0)  # başka tohumun sonucu gösterilmez
    yaz("Tohum", "1")
    expect(satir.first).to_have_text(ilk, use_inner_text=True)
    sayfa.get_by_role("button", name="Excel dosyası (CSV)").click()
    expect(sayfa.locator("footer")).to_contain_text("belirsizlik-1-")
    metin = Path(sayfa.locator("#durum").inner_text().split(": ", 1)[1]).read_text("utf-8-sig")
    assert '"Tohum";1' in metin and metin.count('"çözüldü"') == 10
    # Tarama ayarları projeyi değiştirmez
    sayfa.get_by_role("button", name="Geri al").click()
    ekrana_git(sayfa, "proje", "ayarlar")
    expect(sayfa.get_by_label("Düşü göl seviyesine göre değişsin")).to_be_checked()


def test_taramanin_sonucsuz_denemeleri_ve_kunyesi(sayfa):
    """Hiç çözüm yokken de CSV yazılır; hata türleri ayrıdır; ad ve model hesabın başındakilerdir."""
    ekrana_git(sayfa, "proje", "ayarlar")
    sayfa.get_by_label("Düşü göl seviyesine göre değişsin").uncheck()
    ekrana_git(sayfa, "senaryo", "tarama")

    def yaz(ad, deger):
        kutu = sayfa.get_by_label(ad)
        kutu.fill(deger)
        kutu.press("Tab")
        expect(sayfa.get_by_label(ad)).to_have_value(deger)

    def csv_yaz():
        sayfa.locator("#durum").evaluate("e => { e.textContent = ''; }")
        sayfa.get_by_role("button", name="Excel dosyası (CSV)").click()
        expect(sayfa.locator("footer")).to_contain_text(".csv")
        yol = Path(sayfa.locator("#durum").inner_text().split(": ", 1)[1])
        return yol, yol.read_text("utf-8-sig").splitlines()

    coz = sayfa.get_by_role("button", name="Denemeleri çöz")
    sayfa.get_by_label("Değişen girdi").select_option("verim")  # %90 verimin %120-130'u 1'i aşar
    yaz("Taramanın başı", "120")
    yaz("Taramanın sonu", "130")
    yaz("Nokta sayısı", "3")
    coz.click()
    expect(sayfa.locator("main")).to_contain_text("3 geçersiz girdi", timeout=60_000)
    yol, satirlar = csv_yaz()
    assert sum('"geçersiz girdi"' in x for x in satirlar) == 3
    assert not any('"çözüldü"' in x or "plan yok" in x for x in satirlar)
    temel = json.loads(yol.with_name(f"{yol.stem}-model.json").read_text("utf-8"))
    assert temel["santraller"][0]["santral"]["verim"] == 0.9

    # Sunucu hatası çözümsüzlük sayılmaz
    sayfa.route("**/api/deneme", lambda r: r.fulfill(status=500, json={"hata": "deneme hatası"}))
    sayfa.get_by_label("Değişen girdi").select_option("akis")
    coz.click()
    expect(sayfa.locator("main")).to_contain_text("3 teknik hata", timeout=60_000)
    sayfa.unroute("**/api/deneme")

    # Hesap sürerken başka senaryoya geçilir; kısmi sonuç başladığı santralin adını taşır
    ad = sayfa.locator("#santral-sec option:checked").inner_text().split(". ", 1)[1]
    birak = threading.Event()
    yaz("Taramanın başı", "90")
    senaryo_kopyala(sayfa, "Öbür")
    ekrana_git(sayfa, "proje", "genel")
    kutu = sayfa.locator("#g-ad")
    kutu.fill("B HES")
    kutu.press("Tab")
    sayfa.locator("#senaryo-sec").select_option(label="Baz senaryo")
    ekrana_git(sayfa, "senaryo", "tarama")
    asil = sunucu_modulu.ISLEMLER["deneme"]

    def bekle(istek):
        birak.wait(20)
        return asil(istek)

    sunucu_modulu.ISLEMLER["deneme"] = bekle
    try:
        with sayfa.expect_request("**/api/deneme"):
            coz.click()
        sayfa.locator("#senaryo-sec").select_option(label="Öbür")
        birak.set()
        ekrana_git(sayfa, "senaryo", "tarama")
        expect(coz).to_be_enabled(timeout=60_000)
    finally:
        sunucu_modulu.ISLEMLER["deneme"] = asil
    sayfa.locator("#senaryo-sec").select_option(label="Baz senaryo")
    ekrana_git(sayfa, "senaryo", "tarama")
    expect(sayfa.locator("main")).to_contain_text("3 denemeden 1 tanesi bitti")
    _, satirlar = csv_yaz()
    assert f'"Santral";"{ad}"' in satirlar
    assert '"Senaryo";"Baz senaryo"' in satirlar

    # Aynı adlı iki santral dosyada sırasıyla ayrılır
    ekrana_git(sayfa, "proje", "genel")
    sayfa.locator("#santral-sec").select_option("1")
    kutu = sayfa.locator("#g-ad")
    kutu.fill(ad)
    kutu.press("Tab")
    ekrana_git(sayfa, "senaryo", "tarama")
    sayfa.get_by_label("Değişen girdi").select_option("verim")
    yaz("Taramanın başı", "120")
    dosyalar = []
    for sira in ("0", "1"):
        sayfa.locator("#santral-sec").select_option(sira)
        coz.click()
        expect(sayfa.locator("main")).to_contain_text("3 geçersiz girdi", timeout=60_000)
        yol, satirlar = csv_yaz()
        assert f'"Santral";"{ad}"' in satirlar
        assert f'"Santralin temel modeldeki sırası";{int(sira) + 1}' in satirlar
        dosyalar.append(yol)
    assert dosyalar[0] != dosyalar[1] and all(x.exists() for x in dosyalar)


def test_formul_kartlari_plandaki_sayilari_gosterir(sayfa):
    kart = sayfa.locator("#f-HES-GUC-02")
    sayfa.locator("#santral-sec").select_option(index=1)
    ekrana_git(sayfa, "plan", "veri")
    sayfa.get_by_role("tab", name="Formüller").click()
    expect(kart).to_contain_text("P = min(Ph, Ps)")
    expect(kart.locator("table")).to_have_count(0)  # plan yokken sayı yazılmaz
    with sayfa.expect_response(lambda c: c.url.endswith("/api/calistir"), timeout=60_000) as cevap:
        saatlik_coz(sayfa)
    seri = cevap.value.json()["santraller"][1]
    sayfa.get_by_role("slider", name="Zaman").fill("20")  # sonuç ekranındaki saat panele de geçer
    expect(sayfa.locator("#formul-saat")).to_have_value("20")
    beklenen = f"{seri['guc'][20]:.3f}".rstrip("0").rstrip(".").replace(".", ",")
    expect(kart.locator("summary")).to_contain_text(f"P = {beklenen} MW")
    expect(kart).to_contain_text("Sayılar yerine konunca aynısı çıkıyor")
    kaskat = sayfa.locator("#f-HES-KASKAT-01")
    kaskat.locator("summary").click()
    expect(kaskat.locator("table")).to_be_visible()
    sayfa.locator("#formul-saat").fill("5")
    expect(kaskat.locator("table")).to_be_visible()  # açılan kart saat değişince açık kalır
    kart.locator("summary").click()
    expect(kart.locator("code")).to_be_hidden()
    sayfa.get_by_role("tab", name="Denetim").click()
    expect(sayfa.locator("#kunye")).to_contain_text("Hesap motoru")
    # Rapor: aynı formüller, künye ve Excel dosyası; yazdırırken kartlar açılır
    model_raporu(sayfa)
    expect(sayfa.locator("footer")).to_contain_text(
        "Rapor ve Excel dosyaları yazıldı", timeout=60_000
    )
    klasor = Path(sayfa.locator("#durum").inner_text().split(": ", 1)[1])
    assert (klasor / "formuller.csv").exists()
    rapor = sayfa.context.browser.new_page()
    rapor.goto((klasor / "rapor.html").as_uri())
    expect(rapor.locator(".kunye")).to_contain_text("Simülasyon 1")
    assert rapor.locator("details.formul[open]").count() == 0
    rapor.evaluate("dispatchEvent(new Event('beforeprint'))")
    assert rapor.locator("details.formul:not([open])").count() == 0
    rapor.close()


def test_farkli_uniteler_girilir_ve_saat_saat_gorunur(sayfa):
    ekrana_git(sayfa, "model", "turbin")
    kart = sayfa.locator("#farkli-uniteler")
    sayfa.get_by_role("button", name="Üniteleri tek tek yaz").click()
    expect(kart.locator(".unite")).to_have_count(2)
    ikinci = kart.locator(".unite").nth(1)
    ikinci.locator("summary").click()
    debi = ikinci.get_by_label("En çok debi")
    debi.fill("10")
    debi.press("Tab")
    # Santralin debisi ünitelerin toplamıdır: 20 + 10
    ekrana_git(sayfa, "proje", "genel")
    expect(sayfa.locator("#veri-durumu")).to_contain_text("türbin debisi 30,0 m³/s")
    ekrana_git(sayfa, "model", "turbin")
    yasak = ikinci.get_by_label("Yasak debiler, m³/s")
    yasak.fill("3,5-9")
    yasak.press("Tab")
    expect(kart).to_contain_text("yasak bölge en az ve en çok debinin arasında kalmalı")
    ikinci.get_by_label("Yasak debiler, m³/s").fill("6-7,5")
    ikinci.get_by_label("Yasak debiler, m³/s").press("Tab")
    expect(kart).not_to_contain_text("arasında kalmalı")
    ekrana_git(sayfa, "plan", "veri")
    sayfa.locator("#calistir").click()
    tablo = sayfa.locator("table.uniteler")
    expect(tablo.locator("tbody tr")).to_have_count(3, timeout=60_000)
    # İlk açılan saat en kazançlı saattir: iki ünitenin gücü toplamı santralin gücüdür
    guc = [float(x.replace(",", ".")) for x in tablo.locator("td:nth-child(4)").all_inner_texts()]
    assert guc[0] > guc[1] > 0
    assert abs(guc[0] + guc[1] - guc[2]) < 0.011
    # Bakıma alınan ünite plana girmez
    ekrana_git(sayfa, "model", "turbin")
    ikinci.get_by_label("Durum").select_option("bakim")
    ekrana_git(sayfa, "plan", "veri")
    sayfa.locator("#calistir").click()
    expect(tablo.locator("tbody tr").nth(1)).to_contain_text("Duruyor", timeout=60_000)


def test_farkli_unitelerle_oteki_hesaplar(sayfa):
    main = sayfa.locator("main")
    ekrana_git(sayfa, "model", "turbin")
    sayfa.get_by_role("button", name="Üniteleri tek tek yaz").click()
    ikinci = main.locator("#farkli-uniteler .unite").nth(1)
    ikinci.locator("summary").click()
    ikinci.get_by_label("En çok debi").fill("10")
    ikinci.get_by_label("En çok debi").press("Tab")
    # Gün içi: çalışan üniteler işaretlenir, tabloda adları yazar
    ekrana_git(sayfa, "plan", "gunici")
    kutular = main.get_by_role("group", name="Çalışan üniteler").get_by_role("checkbox")
    expect(kutular).to_have_count(2)
    kutular.first.check()
    main.get_by_role("button", name="Şu andan planla").click()
    expect(main).to_contain_text("Bu debiyi hangi üniteler geçirmeli?", timeout=60_000)
    expect(main.locator("th", has_text="U2").first).to_be_visible()
    ekrana_git(sayfa, "model", "turbinici")
    main.get_by_label("İncelenen ünite").select_option("U2")
    expect(main.locator(".olculer").first).to_contain_text("Bir ünitenin gücü")
    ekrana_git(sayfa, "model", "dinamik")
    expect(main.get_by_label("İncelenen ünite")).to_have_value("U2")
    expect(main).to_contain_text("Atalet süresi Tm")
    ekrana_git(sayfa, "piyasa", "gip")
    expect(kutular.first).to_be_checked()
    ekrana_git(sayfa, "isletme", "bakim")
    main.get_by_label("Bakıma girecek ünite").select_option("U2")
    expect(main).to_contain_text("U2 ünitesi durur", timeout=120_000)
    ekrana_git(sayfa, "ekonomi", "fizibilite")
    expect(main).to_contain_text("NPV", timeout=60_000)


def test_debi_degisim_hizi_ve_kuyruksuyu(sayfa):
    ekrana_git(sayfa, "model", "turbin")
    main = sayfa.locator("main")
    expect(main).to_contain_text("kuyruksuyunun yükselmesi 0,")
    kutu = main.get_by_label("Debi saatte en çok ne kadar değişsin")
    kutu.fill("3")
    kutu.press("Tab")
    ekrana_git(sayfa, "plan", "veri")
    sayfa.locator("#calistir").click()
    expect(sayfa.locator("body")).to_contain_text("Debi değişim hızı", timeout=60_000)
    # Ayarda düşü sabitlenince kuyruksuyu da sayılmaz
    ekrana_git(sayfa, "proje", "ayarlar")
    main.get_by_label("Düşü göl seviyesine göre değişsin").uncheck()
    ekrana_git(sayfa, "model", "turbin")
    expect(main).to_contain_text("kuyruksuyunun yükselmesi 0,00 m")


def test_gun_sonunda_paranin_kalemleri(sayfa):
    """Satılan 24 x 5, GİP'te 1 MWh alış; tutarlar elle: PTF 2000, sistem açık, SMF 2500."""
    ekrana_git(sayfa, "plan", "takvim")
    sayfa.get_by_role("button", name="Günlük", exact=True).click()
    sayfa.get_by_role("button", name="gününü onayla").click(timeout=60_000)
    ekrana_git(sayfa, "piyasa", "takip")
    sayfa.locator("#k-islemler summary").click()

    def yaz(kutu, deger):
        sayfa.locator(f"#k-{kutu}").fill(" ".join([deger] * 24))

    for kutu, deger in (
        ("gercek", "3"),
        ("ptf", "2000"),
        ("smf", "2500"),
        ("gop_mwh", "5"),
        ("gip_mwh", "-1"),
        ("gip_fiyat", "2100"),
        ("kgup_mwh", "4"),
    ):
        yaz(kutu, deger)
    sayfa.locator("#k-ariza").fill("30")
    sayfa.get_by_role("button", name="Karşılaştır").click()
    tablo = sayfa.locator("#uzlastirma")
    # 120 x 2000; -24 x 2100; eksik 24 MWh x 2500 x 1,06; sapma (1 - 0,2) x 24 x 2500 x 0,08 (30 arıza)
    for tutar in ("240.000", "-50.400", "-63.600", "-3.840", "122.160"):
        expect(tablo).to_contain_text(tutar)
    expect(sayfa.locator("#k-gip_mwh")).to_be_visible()  # yazılan işlemler açık kalır
    sayfa.locator("#piyasa-kurallari summary").click()
    expect(sayfa.locator("#piyasa-kurallari")).to_contain_text("14030 sayılı karar")
    ekrana_git(sayfa, "ekonomi", "finans")
    sayfa.locator("#finans-kurallari summary").click(timeout=60_000)
    expect(sayfa.locator("#finans-kurallari")).to_contain_text("YEKDEM")


def test_yalniz_gip_verisi_varken_kalite_tablosu(sayfa):
    """GİP miktarının zamanı, fiyat ve hacimden eski olanın zamanıdır."""
    gun = datetime.now(epias.TR).date().isoformat()
    epias._yaz(
        {
            "gip": {gun: [2000.0] * 24},
            "gip_tl": {gun: [10_000.0] * 20 + [None] * 4},
            "alindi": {"gip": "2026-01-03T10:00+03:00", "gip_tl": "2026-01-02T09:30+03:00"},
            "denendi": {"gip": "2026-01-03T10:00+03:00", "gip_tl": "2026-01-02T09:30+03:00"},
        }
    )
    ekrana_git(sayfa, "piyasa", "piyasa")
    sayfa.locator("#piyasa-donem > summary").click()
    sayfa.get_by_role("button", name="3 gün").click()
    sayfa.locator("#piyasa-kalite summary").click()
    satir = sayfa.locator("#piyasa-kalite tr", has_text="GİP miktarı")
    expect(satir).to_contain_text("MWh")
    expect(satir).to_contain_text("2026-01-02 09:30")
    expect(satir.locator("td").nth(3)).to_have_text("52")  # iki boş gün ve bugünün dört saati
    expect(satir.locator("td").nth(4)).to_have_text("0")


def test_yagmur_ve_kar_ekrani(sayfa, monkeypatch):
    istekler = []

    def yok(i):
        raise SenaryoHatasi("bağlantı yok")

    def model(i):
        istekler.append(i)
        bas, n = date.fromisoformat(i["baslangic"]), i["gun"]
        sabit = {
            "yagmur_mm": 3.0,
            "kar_mm": 1.0,
            "erime_mm": 2.0,
            "kar_deposu_mm": 80.0,
            "kar_normali_mm": 100.0,
            "sicaklik": 4.0,
            "oran": 1.5,
            "oran_az": 0.5,
            "oran_cok": 2.0,
        }
        return {ad: [x] * n for ad, x in sabit.items()} | {
            "tarih": [(bas + timedelta(days=k)).isoformat() for k in range(n)],
            "kaynak": ["kayit"] * 5 + ["gecmis_yillar"] * (n - 5),
            "kayit_sonu": (bas + timedelta(days=4)).isoformat(),
            "yil": 10,
            "havza_kot_m": 1200,
            "yaz_kari_mm": 0.0,
        }

    for ad, f in (("hava", yok), ("nehir", yok), ("yagmur_kar", model)):
        monkeypatch.setitem(sunucu_modulu.ISLEMLER, ad, f)
    ekrana_git(sayfa, "su", "yagmur")
    main = sayfa.locator("main")
    expect(main.locator("#yagmur-nasil li")).to_have_count(6)  # tahmin yokken de anlatılır
    ekrana_git(sayfa, "plan", "takvim")
    sayfa.get_by_text("Hava ve akarsu tahmini", exact=True).click()
    enlem = main.get_by_label("Enlem")
    enlem.fill("38,5")
    enlem.press("Tab")
    ekrana_git(sayfa, "su", "yagmur")
    main.get_by_role("button", name="Tahmini al").click()
    expect(main).to_contain_text("Hava tahmini alınamadığı için")
    # Üstteki haftalık yağış kartının da göstergeleri var
    kar = main.locator(".kpi", has_text="Dağda bekleyen kar")
    expect(kar).to_contain_text("Olağanın %80 kadarı (100 mm)")
    expect(kar).to_contain_text("21")  # 7 gün x 3 mm yağmur
    expect(kar).to_contain_text("Mevsim normalinin %150 kadarı")
    assert istekler[0]["hava"] is None and istekler[0]["enlem"] == 38.5
    satirlar = main.locator("#yagmur-tablo tbody tr")
    expect(satirlar).to_have_count(istekler[0]["gun"])
    expect(main.locator("#yagmur-tablo tr.secili")).to_contain_text("bugün")
    expect(satirlar.first).to_contain_text("Uydu ve istasyon kaydı")
    expect(satirlar.last).to_contain_text("Geçmiş yılların ortalaması")
    # Üretim planı aynı tahmini kullanır; tablo elle yazılınca model o havayla yeniden kurulur
    ekrana_git(sayfa, "plan", "takvim")
    expect(sayfa.locator(".kaynak", has_text="Su:")).to_contain_text("yağmur ve kar modeli")
    if not main.get_by_role("button", name="Kendim yazacağım").is_visible():
        sayfa.get_by_text("Hava ve akarsu tahmini", exact=True).click()
    main.get_by_role("button", name="Kendim yazacağım").click()
    expect(main.locator(".tablo.hava")).to_be_visible()
    expect(sayfa.locator(".kaynak", has_text="Su:")).to_contain_text("yağmur ve kar modeli")
    assert istekler[-1]["hava"]["kaynak"] == "elle" and all(istekler[-1]["hava"]["elle"])
    # Ekrandaki debi, yalnız bu modelle yapılan planınkiyle aynıdır
    ekrana_git(sayfa, "su", "yagmur")
    akis = sayfa.evaluate("async () => (await import('./ekranlar.js')).hesapGirdisi().akis_m3s")
    m = {k: [1.5] for k in ("oran", "oran_az", "oran_cok")}
    bugun = date.fromisoformat(istekler[0]["baslangic"]) + timedelta(days=7)
    plan = isletme.su_tahmini(
        {"akis_m3s": akis, "yagis_modeli": m | {"tarih": [bugun.isoformat()]}}, [bugun]
    )
    debi = main.locator("#yagmur-tablo tr.secili td").nth(8).inner_text()
    assert float(debi.replace(".", "").replace(",", ".")) == pytest.approx(
        plan["orta"][0], rel=0.02
    )
    # Aynı yerde bütün kaynaklar hata verirse eski tahmin kalmaz, elle yazılan hava kalır
    monkeypatch.setitem(sunucu_modulu.ISLEMLER, "yagmur_kar", yok)
    main.get_by_role("button", name="Tahmini yenile").click()
    expect(main.locator("#yagmur-tablo")).to_have_count(0)
    monkeypatch.setitem(sunucu_modulu.ISLEMLER, "yagmur_kar", model)
    ekrana_git(sayfa, "plan", "takvim")
    if not main.get_by_label("Enlem").is_visible():
        sayfa.get_by_text("Hava ve akarsu tahmini", exact=True).click()
    expect(main.locator(".tablo.hava")).to_be_visible()
    # Bir günü elle düzeltilmiş tahminden yalnız o gün kalır
    kalan = sayfa.evaluate(
        """async () => { const { elleKalan } = await import('./takvim.js');
        const h = { tarih: ["2026-01-01", "2026-01-02", "2026-01-03"], yagis_mm: [20, 10, 10],
          yagis_az_mm: [null, 5, 5], sicaklik: [4, 5, 6], kot_m: 900, kaynak: "Open-Meteo" };
        return [elleKalan({ ...h, elle: [true, false, false] }), elleKalan(h), elleKalan(null)]; }"""
    )
    assert kalan[1:] == [None, None]
    assert kalan[0] == {
        "tarih": ["2026-01-01"], "yagis_mm": [20], "yagis_az_mm": [None], "sicaklik": [4],
        "kot_m": 900, "elle": [True], "kaynak": "elle",
    }  # fmt: skip
    # Yer değişince eski yerin havası, kotu ve modeli hesaba girmez
    main.get_by_label("Enlem").fill("37")
    main.get_by_label("Enlem").press("Tab")
    expect(sayfa.locator(".kaynak", has_text="Su:")).to_contain_text("mevsim normali")
    expect(main.locator(".tablo.hava")).to_have_count(0)


def test_akis_modeli_dosyadan_ayarlanir(sayfa, monkeypatch):
    v = yagis_akis_verisi(5)
    satirlar = ["Tarih;Yağış mm;Sıcaklık °C;Debi m³/s"]
    for i, d in enumerate(zip(v["yagis_mm"], v["sicaklik"], v["debi_m3s"], strict=True)):
        gun = date.fromisoformat(v["ilk_gun"]) + timedelta(days=i)
        satirlar.append(";".join([f"{gun:%d.%m.%Y}", *(str(x).replace(".", ",") for x in d)]))
    ekrana_git(sayfa, "su", "yagisakis")
    dosya = {"name": "olcum.csv", "mimeType": "text/csv", "buffer": "\n".join(satirlar).encode()}
    sayfa.locator("main input[type=file]").set_input_files(dosya)
    expect(sayfa.locator("main")).to_contain_text("1.825 gün")
    alan = sayfa.get_by_label("Yağış alanı")
    alan.fill("100")
    alan.press("Tab")
    sayfa.get_by_role("button", name="Modeli ayarla").click()
    expect(sayfa.locator("#ya-karar")).to_have_text("Bu havzada kullanılabilir", timeout=90_000)
    expect(sayfa.locator("#ya-kiyas tbody tr")).to_have_count(3)
    expect(sayfa.locator("#ya-kurak tbody tr")).to_have_count(5)
    sayfa.get_by_role("button", name="Bu aylık akışı santralde kullan").click()
    aylik = np.array(v["debi_m3s"][365:])
    ay = np.array([(date(2011, 1, 1) + timedelta(days=i)).month for i in range(len(aylik))])
    ekrana_git(sayfa, "su", "hidroloji")
    ocak = f"{float(f'{aylik[ay == 1].mean():.4g}'):g}".replace(".", ",")
    expect(sayfa.locator("main input").first).to_be_visible()
    degerler = sayfa.locator("main input").evaluate_all("l => l.map((e) => e.value)")
    assert ocak in degerler

    # Üretim planı artık suyu bu modelden alır; hava ve GloFAS alınamasa da
    def yok(i):
        raise SenaryoHatasi("bağlantı yok")

    istekler = []

    def tahmin(i):
        istekler.append(i)
        bas = date.fromisoformat(i["baslangic"])
        gunler = [(bas + timedelta(days=k)).isoformat() for k in range(i["gun"])]
        n = len(gunler)
        return {
            "tarih": gunler,
            "orta": [21.0] * n,
            "az": [17.0] * n,
            "cok": [26.0] * n,
            "uye": 25,
            "duzeltildi": False,
        }

    for ad, f in (("hava", yok), ("nehir", yok), ("akis_tahmin", tahmin)):
        monkeypatch.setitem(sunucu_modulu.ISLEMLER, ad, f)
    ekrana_git(sayfa, "plan", "takvim")
    sayfa.get_by_text("Hava ve akarsu tahmini", exact=True).click()
    enlem = sayfa.locator("main").get_by_label("Enlem")
    enlem.fill("38,5")
    enlem.press("Tab")
    sayfa.get_by_role("button", name="Tahmini al").click()
    su = sayfa.locator(".kaynak", has_text="Su:")
    expect(su).to_contain_text("ölçüme göre ayarlanmış akış modeli")
    expect(sayfa.locator("main")).to_contain_text("25 yılın havası")
    assert istekler[0]["modeli"]["hata"]["siniflar"] and istekler[0]["enlem"] == 38.5
    assert istekler[0]["gun"] >= 31 and istekler[0]["hava"] is None
    sayfa.locator("#calistir").click()
    expect(sayfa.locator("#sonuc-durumu")).to_have_text("Güncel", timeout=60_000)
    expect(sayfa.locator("#panel .veri-kaynagi").first).to_contain_text("ayarlanmış akış modeli")

    # Takvim modelin son gününü aşınca kalan günlerin kaynağı ayrı yazılır
    son = date.fromisoformat(istekler[0]["baslangic"]) + timedelta(days=istekler[0]["gun"] - 1)
    # Başka yere taşınınca A havzasının ayarı B'de kendiliğinden kullanılmaz; geri dönünce kullanılır
    for yeni, beklenen in (("37,5", "mevsim normali"), ("38,5", "ayarlanmış akış modeli")):
        enlem.fill(yeni)
        enlem.press("Tab")
        expect(su).to_contain_text("mevsim normali")
        once = len(istekler)
        sayfa.get_by_role("button", name="Tahmini al").click()
        expect(su).to_contain_text(beklenen)
        sayfa.wait_for_timeout(500)
        assert (len(istekler) > once) == (beklenen != "mevsim normali")
    ilk_gun = sayfa.locator("#t-bas")
    ilk_gun.fill((son - timedelta(days=1)).isoformat())
    ilk_gun.press("Tab")
    expect(su).to_contain_text("akış modeli (2 gün), mevsim normali (5 gün)")
    # Model cevabı beklenirken geri alınırsa eski cevap projeye yazılmaz
    birak, bekleyen = geciken(monkeypatch, "akis_tahmin")
    sayfa.get_by_role("button", name="Tahmini yenile").click()
    assert bekleyen.wait(10)
    sayfa.locator("[data-is=geri]").click()
    geri_alinan = ilk_gun.input_value()
    birak.set()
    expect(sayfa.locator("footer")).to_contain_text("hiçbir şey değişmedi")
    expect(ilk_gun).to_have_value(geri_alinan)
    expect(su).not_to_contain_text("mevsim normali")


def test_konumsuz_yeni_santral_adim_adim(sayfa):
    sayfa.get_by_role("button", name="HES Planlayıcı").click()
    sayfa.get_by_role("button", name="Konum olmadan, değerlerle başla").click()
    sayfa.get_by_role("button", name="Kaydetmeden devam et").click()
    # Santral yokken ona bağlı ekranlar ve hesap kapalıdır, uydurma santral görünmez
    expect(yaprak(sayfa, "temel")).to_have_attribute("aria-current", "page")
    expect(yaprak(sayfa, "turbin")).to_be_disabled()
    expect(yaprak(sayfa, "genel")).to_be_disabled()
    kur = sayfa.get_by_role("button", name="Modeli kur")
    expect(kur).to_be_disabled()
    main = sayfa.locator("main")
    main.get_by_label("Kurulu güç").fill("12")
    main.get_by_label("Düşü").fill("50")
    sayfa.keyboard.press("Tab")
    # Q = 12000 / (9,81 x 50 x 0,9) = 27,18; ortalama akış 27,18 / 1,5
    expect(main.locator("[data-alan=debi_m3s] input")).to_have_attribute("placeholder", "27,18")
    expect(main.locator("[data-alan=akis_m3s] input")).to_have_attribute("placeholder", "18,12")
    expect(main.locator("[data-alan=akis_m3s]")).to_contain_text("Tahmin")
    kur.click()
    expect(yaprak(sayfa, "turbin")).to_be_enabled()
    expect(main.locator("[data-alan=akis_m3s]")).to_contain_text("Tahmin")
    # Boru kaybından sonra da istenen güç çıkar
    expect(sayfa.locator("[data-grup=model]")).to_contain_text("12 MW")
    # Alttaki düğme veri ekranlarını birer birer, menüdeki sırayla açar
    sirali = ("hidroloji", "baraj", "suyolu", "turbin", "sebeke", "piyasa", "izin")
    for no, ekran in enumerate(sirali, start=2):
        sayfa.locator(".adim-cubugu .ana").click()
        expect(yaprak(sayfa, ekran)).to_have_attribute("aria-current", "page")
        # Ağaç, sayfadan önce yenilenir; eski sayfanın düğmesine basılmasın
        expect(sayfa.locator(".adim-cubugu")).to_contain_text(f"{no} / 8")
    sayfa.locator(".adim-cubugu .ana").click()
    expect(yaprak(sayfa, "genel")).to_have_attribute("aria-current", "page")
    # Tahmin edilen değer elle değişince artık tahmin sayılmaz
    ekrana_git(sayfa, "su", "hidroloji")
    expect(main.locator(".oneri")).to_contain_text("uygulamanın tahmini")
    main.get_by_label("Yıllık ortalama akış").fill("20")
    sayfa.keyboard.press("Tab")
    expect(main.locator(".oneri")).not_to_contain_text("uygulamanın tahmini")
    main.get_by_role("button", name="Kontrol ettim").click()
    expect(yaprak(sayfa, "hidroloji")).to_have_attribute("data-durum", "tamam")
    sayfa.locator("#calistir").click()
    expect(main.locator(".karar")).to_be_visible(timeout=60_000)


def test_uygulama_eksikleri_doldurur(sayfa):
    ekrana_git(sayfa, "model", "turbin")
    sayfa.locator("#turbin-tipi").select_option("")
    expect(yaprak(sayfa, "turbin")).to_have_attribute("data-durum", "eksik")
    ekrana_git(sayfa, "proje", "genel")
    satir = sayfa.locator("#veri-durumu tr[data-ekran=turbin]")
    expect(satir).to_contain_text("Eksik")
    sayfa.get_by_role("button", name="Eksikleri uygulama doldursun").click()
    expect(satir).to_contain_text("2 ünite, Francis")  # 50 m düşü
    expect(satir).to_contain_text("Kontrol edin")
    satir.get_by_role("button").click()
    expect(sayfa.locator("#turbin-tipi")).to_have_value("francis")


def test_secilen_hesap_calisir(sayfa):
    ekrana_git(sayfa, "model", "turbin")
    sayfa.locator("#hesap-sec").select_option(label="3 günlük plan")
    sayfa.locator("#calistir").click()
    expect(yaprak(sayfa, "takvim")).to_have_attribute("aria-current", "page")
    expect(sayfa.locator("#panel")).to_contain_text("3 günlük plan", timeout=60_000)
    # Plan ekranında başka süre seçilirse kutu da onu gösterir
    sayfa.get_by_role("button", name="Günlük", exact=True).click()
    expect(sayfa.locator("#hesap-sec option:checked")).to_have_text("Günlük plan")


def test_sifir_akis_ortalama_yazilinca_duz_dagilir(sayfa):
    ekrana_git(sayfa, "su", "hidroloji")
    main = sayfa.locator("main")
    for k in range(12):
        ay = main.locator(f"[id='ay-akış-{k}']")
        ay.fill("0")
        ay.press("Tab")
    main.get_by_label("Yıllık ortalama akış").fill("10")
    sayfa.keyboard.press("Tab")
    for k in range(12):
        expect(main.locator(f"[id='ay-akış-{k}']")).to_have_value("10")


def test_beklerken_senaryo_degisirse_oneri_yazilmaz(sayfa, monkeypatch):
    senaryo_kopyala(sayfa, "Öbür")
    ekrana_git(sayfa, "model", "turbin")
    gider = sayfa.locator("main").get_by_label("Bir açılışın gideri")
    onceki = gider.input_value()
    sayfa.locator("#turbin-tipi").select_option("")
    birak = threading.Event()
    asil = sunucu_modulu.ISLEMLER["tamamla"]

    def yavas(istek):
        birak.wait(20)
        return asil(istek)

    monkeypatch.setitem(sunucu_modulu.ISLEMLER, "tamamla", yavas)
    with sayfa.expect_request("**/api/tamamla"):
        sayfa.get_by_role("button", name="Türbini öner").click()
    sayfa.locator("#senaryo-sec").select_option(label="Baz senaryo")
    expect(gider).to_have_value(onceki)
    with sayfa.expect_response("**/api/tamamla"):
        birak.set()
    expect(sayfa.locator("footer")).to_contain_text("hiçbir şey değişmedi")
    expect(gider).to_have_value(onceki)
    sayfa.locator("#senaryo-sec").select_option(label="Öbür")
    expect(sayfa.locator("#turbin-tipi")).to_have_value("")


def test_yeni_baraj_yandaki_kaydin_yuksekligini_almaz(sayfa):
    bul = """async ([secili, enlem]) => {
        const { kayitliBaraj } = await import('/harita.js');
        const liste = [["Yakın", 38, 28, "baraj", null, 120], ["HES", 38, 28, "hes", 50, null]];
        return kayitliBaraj(liste, secili ? [liste[0]] : null, enlem, 28)?.[0] ?? null; }"""
    # Bir derece enlem 111 km: 0,008 derece yaklaşık 900 m, 0,001 derece 111 m
    assert sayfa.evaluate(bul, [False, 38.008]) is None
    assert sayfa.evaluate(bul, [True, 38.008]) == "Yakın"
    assert sayfa.evaluate(bul, [False, 38.001]) == "Yakın"
    assert sayfa.evaluate(bul, [True, 38.05]) is None


# ---- Uzun süren işler ve taslak ----
def vadi_karosu(z, x, y):
    """Sentetik arazi: 39. enlemde batıya inen vadi, yanları %30 eğimli. Terrarium renkleriyle PNG."""
    n = 256 * 2**z
    boylam = (x * 256 + np.arange(256) + 0.5) / n * 360 - 180
    enlem = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * (y * 256 + np.arange(256) + 0.5) / n))))
    kot = 500 + 300 * (boylam[None, :] - 35) + 0.3 * 111_000 * np.abs(enlem[:, None] - 39)
    v = np.round((np.clip(kot, 0, 8000) + 32768) * 256).astype(np.uint32)
    renk = np.stack([v >> 16, v >> 8 & 255, v & 255], axis=2).astype(np.uint8)
    ham = b"".join(b"\0" + satir.tobytes() for satir in renk)

    def parca(ad, veri):
        return struct.pack(">I", len(veri)) + ad + veri + struct.pack(">I", zlib.crc32(ad + veri))

    baslik = struct.pack(">IIBBBBB", 256, 256, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + parca(b"IHDR", baslik)
        + parca(b"IDAT", zlib.compress(ham, 1))
        + parca(b"IEND", b"")
    )


def harita_baraji(ad, boylam, alan_km2, **ek):
    dere = 500 + 300 * (boylam - 35)
    return {
        "ad": ad,
        "enlem": 39.0,
        "boylam": boylam,
        "dere_kotu_m": dere,
        "alan_km2": alan_km2,
        "ortalama_kot_m": dere + 200,
        "en_az_oran": 0.6,
        "santral": None,
        "yukseklik_m": 30,
        "egri": [[dere + 10, 0.1, 0.02], [dere + 20, 0.8, 0.1], [dere + 30, 2.5, 0.3]],
        "gol_tasti": False,
        "kret_m": 200,
        "eksen": None,
        "iklim": {
            "yagis_mm": [50] * 12,
            "sicaklik": [10] * 12,
            "kot_m": dere,
            "kaynak": "elle",
        },
        "akis": {
            "debi_m3s": [alan_km2 / 100] * 12,
            "akis_mm": [26] * 12,
            "yagis_mm": 600,
            "akis_yil_mm": 315,
        },
    } | ek


def ornegi_ac(sayfa):
    sayfa.get_by_role("button", name="HES Planlayıcı").click()
    sayfa.get_by_text("Örnek projeyle dene").click()
    sayfa.get_by_role("button", name="Tek santral, 24 saat").click()
    sayfa.get_by_role("button", name="Kaydetmeden devam et").click()
    expect(yaprak(sayfa, "genel")).to_have_attribute("aria-current", "page")


def test_haritadan_aktarim_baska_senaryoya_yazmaz(sayfa, monkeypatch):
    birak = threading.Event()
    birak.set()

    def karo(z, x, y):
        birak.wait(30)
        return vadi_karosu(z, x, y)

    monkeypatch.setattr(cevrim_ici, "karo", karo)
    barajlar = [harita_baraji("Üst", 35.1, 300), harita_baraji("Alt", 35.0, 500)]
    monkeypatch.setitem(
        sunucu_modulu.ISLEMLER, "ornek", lambda i: proje() | {"harita": {"barajlar": barajlar}}
    )
    ornegi_ac(sayfa)
    senaryo_kopyala(sayfa, "Öbür")
    ekrana_git(sayfa, "model", "harita")
    aktar = sayfa.get_by_role("button", name="Modele aktar")
    kur = sayfa.locator("dialog").get_by_role("button", name="Modeli kur")
    footer, santraller = sayfa.locator("footer"), sayfa.locator("[data-grup=model]")
    # Ekran açılınca seçili barajın arazisi kendiliğinden yüklenir; düğme ondan önce de bir an açıktır
    expect(footer).to_contain_text("Hazır.", timeout=60_000)
    expect(aktar).to_be_enabled()
    birak.clear()  # öbür barajın çevresi daha yüklenmedi
    aktar.click()
    expect(sayfa.locator("main")).to_contain_text("Model hazırlanıyor")
    sayfa.locator("#senaryo-sec").select_option(label="Baz senaryo")
    birak.set()
    expect(footer).to_contain_text("hiçbir şey değişmedi", timeout=60_000)
    expect(kur).to_be_hidden()
    expect(santraller).not_to_contain_text("Üst")

    # Aynı senaryoda haritadaki değer değişirse eski liste yazılmaz
    sayfa.locator("#senaryo-sec").select_option(label="Öbür")
    gider, asil = threading.Event(), sunucu_modulu.ISLEMLER["start_gideri"]

    def yavas(istek):
        gider.wait(20)
        return asil(istek)

    monkeypatch.setitem(sunucu_modulu.ISLEMLER, "start_gideri", yavas)
    aktar.click()
    with sayfa.expect_request("**/api/start_gideri"):
        kur.click(timeout=60_000)
    ad = sayfa.locator("#h-ad")
    ad.fill("Yeni ad")
    ad.press("Tab")
    gider.set()
    expect(footer).to_contain_text("bu sırada değişti")
    expect(santraller).not_to_contain_text("Yeni ad")

    # Araya bir şey girmeyince aynı barajlar aktarılır
    aktar.click()
    kur.click(timeout=60_000)
    expect(yaprak(sayfa, "genel")).to_have_attribute("aria-current", "page")
    main = sayfa.locator("main")
    expect(main).to_contain_text("Yeni ad")

    # Aktarılan akış santralin yerindeki toplamdır: üstüne eklenen kolun suyu ondan ayrılır, iki kez sayılmaz
    def kendi_suyu():
        satir = main.locator(".ag-parcalar li", has_text="Kendi havzasından").locator("span")
        return float(satir.inner_text().split()[1].replace(".", "").replace(",", "."))

    sayfa.locator("#santral-sec").select_option(index=1)
    ekrana_git(sayfa, "model", "ag")
    once = kendi_suyu()
    main.get_by_role("button", name="Üstüne yan kol ekle").click()
    expect(main.locator(".ag [data-dugum]")).to_have_count(3)
    ekrana_git(sayfa, "model", "hidroloji")
    akis = main.get_by_label("Yıllık ortalama akış")
    akis.fill(f"{once / 2:.2f}".replace(".", ","))
    akis.press("Tab")
    ekrana_git(sayfa, "model", "ag")
    yan = kendi_suyu()
    main.locator(".ag [data-dugum]").nth(1).click(position={"x": 20, "y": 8})
    expect(main.get_by_role("heading", name="Alt", exact=True)).to_be_visible()
    assert yan > 0 and kendi_suyu() == pytest.approx(max(0, once - yan), rel=0.02)


@pytest.mark.parametrize(
    ("sorun", "metin"),
    [({"gol_tasti": True}, "dışına taşıyor"), ({"kret_m": None}, "kapanmıyor")],
)
def test_araziye_uymayan_baraj_modele_aktarilmaz(sayfa, monkeypatch, sorun, metin):
    monkeypatch.setattr(cevrim_ici, "karo", vadi_karosu)
    p = proje() | {"harita": {"barajlar": [harita_baraji("Taşan", 35.0, 500, **sorun)]}}
    monkeypatch.setitem(sunucu_modulu.ISLEMLER, "ornek", lambda i: p)
    ornegi_ac(sayfa)
    ekrana_git(sayfa, "model", "harita")
    sayfa.get_by_role("button", name="Modele aktar").click()
    expect(sayfa.locator("footer")).to_contain_text(metin)
    expect(sayfa.locator("dialog")).to_be_hidden()
    expect(yaprak(sayfa, "harita")).to_have_attribute("aria-current", "page")


def test_golun_seviyesi_dolmasi_ve_buharlasmasi(sayfa, monkeypatch):
    monkeypatch.setattr(cevrim_ici, "karo", vadi_karosu)
    p = proje() | {"harita": {"barajlar": [harita_baraji("Tek", 35.0, 500)]}}
    monkeypatch.setitem(sunucu_modulu.ISLEMLER, "ornek", lambda i: p)
    ornegi_ac(sayfa)
    ekrana_git(sayfa, "model", "harita")
    kart = sayfa.locator("#gol-karti")
    expect(kart.locator("#gol-dolum tbody tr")).to_have_count(3)
    expect(kart.locator("#gol-seviye")).to_contain_text("30,0 m su: 2,5 hm³")
    # 5 m3/s'den can suyu 0,5 çıkınca ekimde günde 0,389 hm3 gelir; 2,5 hm3 yedinci günde dolar
    expect(kart.locator("#gol-dolum tbody tr").nth(1)).to_contain_text("7 gün")
    # Su yarıya inince hacim eğriden okunur, haritadaki göl küçülür (dere kotu 500 m, 15 m su)
    kart.get_by_label("Göldeki su seviyesi").evaluate(
        "(e) => { e.value = 50; e.dispatchEvent(new Event('input')); }"
    )
    expect(kart.locator("#gol-seviye")).to_contain_text("15,0 m su: 0,45 hm³")
    kart.get_by_label("Su tutmaya başlanan ay").select_option(label="Temmuz")
    expect(kart).to_contain_text("Kapaklar temmuz başında kapanır")
    # Aktarımda gölün net kaybı akıştan düşülür
    sayfa.get_by_role("button", name="Modele aktar").click()
    sayfa.locator("dialog").get_by_role("button", name="Modeli kur").click()
    expect(yaprak(sayfa, "genel")).to_have_attribute("aria-current", "page")
    t = sayfa.evaluate("async () => (await import('./ekranlar.js')).tesis()")
    assert any(t["gol_kaybi_m3s"])
    assert t["akis_m3s"] == pytest.approx([5 - k for k in t["gol_kaybi_m3s"]], rel=1e-3)
    ekrana_git(sayfa, "su", "hidroloji")
    expect(sayfa.locator("#akis-nasil")).to_contain_text("Gölün kaybını düşer")


def degerlerle_basla(sayfa):
    sayfa.get_by_role("button", name="HES Planlayıcı").click()
    sayfa.get_by_role("button", name="Konum olmadan, değerlerle başla").click()
    sayfa.get_by_role("button", name="Kaydetmeden devam et").click()
    return sayfa.locator("main")


def test_model_ekrandaki_son_degerle_kurulur(sayfa, monkeypatch):
    main = degerlerle_basla(sayfa)
    main.get_by_label("Düşü").fill("50")
    main.get_by_label("Kurulu güç").fill("12")
    sayfa.keyboard.press("Tab")
    expect(main.locator("[data-alan=debi_m3s] input")).to_have_attribute("placeholder", "27,18")
    birak, asil = threading.Event(), sunucu_modulu.ISLEMLER["tamamla"]

    def yavas(istek):
        birak.wait(20)
        return asil(istek)

    monkeypatch.setitem(sunucu_modulu.ISLEMLER, "tamamla", yavas)
    main.get_by_label("Kurulu güç").fill("24")
    with sayfa.expect_request("**/api/tamamla"):  # ekranda hâlâ 12 MW'ın önerisi var
        sayfa.get_by_role("button", name="Modeli kur").click()
    birak.set()
    expect(yaprak(sayfa, "turbin")).to_be_enabled()
    expect(sayfa.locator("[data-grup=model]")).to_contain_text("24 MW")
    # Geçersiz son değerle kurulmaz
    main = degerlerle_basla(sayfa)
    main.get_by_label("Kurulu güç").fill("12")
    sayfa.keyboard.press("Tab")
    expect(sayfa.get_by_role("button", name="Modeli kur")).to_be_enabled()
    main.get_by_label("Kurulu güç").fill("on iki")
    sayfa.get_by_role("button", name="Modeli kur").click()
    expect(sayfa.locator("footer")).to_contain_text("Kırmızı kutulardaki")
    expect(yaprak(sayfa, "turbin")).to_be_disabled()


def test_kurulum_surerken_acilan_proje_degismez(sayfa, monkeypatch):
    birak, asil = threading.Event(), sunucu_modulu.ISLEMLER["kurulu_guc"]
    bekleyen = threading.Event()

    def yavas(istek):
        if abs(istek["santral"]["turbin_maks_m3s"] - 27.18) < 0.01:
            bekleyen.set()
            birak.wait(20)
        return asil(istek)

    main = degerlerle_basla(sayfa)
    main.get_by_label("Düşü").fill("50")
    main.get_by_label("Kurulu güç").fill("12")
    sayfa.keyboard.press("Tab")
    expect(main.locator("[data-alan=debi_m3s] input")).to_have_attribute("placeholder", "27,18")
    monkeypatch.setitem(sunucu_modulu.ISLEMLER, "kurulu_guc", yavas)
    with sayfa.expect_request("**/api/kurulu_guc"):
        sayfa.get_by_role("button", name="Modeli kur").click()
    assert bekleyen.wait(10)
    ornegi_ac(sayfa)
    with sayfa.expect_response("**/api/kurulu_guc"):
        birak.set()
    expect(sayfa.locator("footer")).to_contain_text("hiçbir şey değişmedi")
    ekrana_git(sayfa, "model", "turbin")
    debi = main.get_by_label("En büyük türbin debisi")
    assert debi.input_value() == f"{proje()['santraller'][0]['santral']['turbin_maks_m3s']:g}"


def test_taslakta_rapor_ornek_santrali_cozmez(sayfa, monkeypatch):
    cagrilan = []
    for ad in ("calistir", "disa_aktar", "takvim", "fizibilite"):
        monkeypatch.setitem(sunucu_modulu.ISLEMLER, ad, lambda i, ad=ad: cagrilan.append(ad))
    sayfa.get_by_role("button", name="HES Planlayıcı").click()
    sayfa.get_by_role("button", name="Santral bilgilerimi gir").click()
    sayfa.get_by_role("button", name="Kaydetmeden devam et").click()
    expect(yaprak(sayfa, "temel")).to_have_attribute("aria-current", "page")
    sayfa.locator("[data-is=rapor]").click()
    expect(sayfa.locator("footer")).to_contain_text("Santral henüz yok")
    sayfa.wait_for_timeout(300)
    assert cagrilan == []


def test_tahminden_tureyen_deger_tahmin_kalir(sayfa):
    main = degerlerle_basla(sayfa)
    main.get_by_label("Ortalama akış").fill("4")
    sayfa.keyboard.press("Tab")
    sayfa.get_by_role("button", name="Modeli kur").click()
    etiket = lambda alan: main.locator(f"[data-alan={alan}] .etiket")
    expect(yaprak(sayfa, "turbin")).to_be_enabled()
    expect(etiket("akis_m3s")).to_have_text("Yazıldı")
    for alan in ("mw", "dusu_m", "debi_m3s", "baraj_m", "hacim_hm3"):
        expect(etiket(alan)).to_have_text("Tahmin")
    # Baraj yüksekliği yazılınca yalnız o yazılmış sayılır; ondan çıkanlar tahmin kalır
    baraj = main.get_by_label("Baraj yüksekliği")
    baraj.fill("30")
    baraj.press("Tab")
    expect(etiket("baraj_m")).to_have_text("Yazıldı")
    for alan in ("mw", "dusu_m", "debi_m3s", "hacim_hm3"):
        expect(etiket(alan)).to_have_text("Tahmin")
    expect(main.locator("[data-alan=hacim_hm3]")).to_contain_text("V biçimli vadi")
    expect(main.locator("[data-alan=mw]")).to_contain_text("tahmindir")
    # Düşü ve debi de yazılınca güç artık yalnız hesaptır
    for ad, x in (("Düşü", "80"), ("Türbin debisi", "8,5")):
        kutu = main.get_by_label(ad)
        kutu.fill(x)
        kutu.press("Tab")
        expect(main.get_by_label(ad)).to_have_value(x)
    expect(etiket("mw")).to_have_text("Hesaplandı")


def geciken(monkeypatch, islem, tut=lambda istek: True):
    """İşlemin cevabını `birak` verilene kadar bekletir."""
    birak, bekleyen, asil = threading.Event(), threading.Event(), sunucu_modulu.ISLEMLER[islem]

    def yavas(istek):
        if tut(istek):
            bekleyen.set()
            birak.wait(20)
        return asil(istek)

    monkeypatch.setitem(sunucu_modulu.ISLEMLER, islem, yavas)
    return birak, bekleyen


def guc_yaz(sayfa, mw):
    kutu = sayfa.locator("main").get_by_label("Kurulu güç")
    kutu.fill(mw)
    with sayfa.expect_response("**/api/tamamla"):
        kutu.press("Tab")
    return kutu


def test_kurulum_surerken_geri_alinan_taslak_korunur(sayfa, monkeypatch):
    degerlerle_basla(sayfa)
    guc_yaz(sayfa, "12")
    guc = guc_yaz(sayfa, "24")
    birak, bekleyen = geciken(monkeypatch, "tamamla", lambda i: i["yazilan"]["mw"] == 24)
    sayfa.get_by_role("button", name="Modeli kur").click()
    assert bekleyen.wait(10)
    sayfa.locator("[data-is=geri]").click()
    expect(guc).to_have_value("12")
    birak.set()
    expect(sayfa.locator("footer")).to_contain_text("hiçbir şey değişmedi")
    expect(guc).to_have_value("12")
    expect(yaprak(sayfa, "turbin")).to_be_disabled()


def test_senaryoya_geri_donunce_eski_is_surmez(sayfa, monkeypatch):
    senaryo_kopyala(sayfa, "Öbür")
    ekrana_git(sayfa, "model", "turbin")
    tip = sayfa.locator("#turbin-tipi")
    tip.select_option("")
    birak, bekleyen = geciken(monkeypatch, "tamamla")
    sayfa.get_by_role("button", name="Türbini öner").click()
    assert bekleyen.wait(10)
    for ad in ("Baz senaryo", "Öbür"):
        sayfa.locator("#senaryo-sec").select_option(label=ad)
    birak.set()
    expect(sayfa.locator("footer")).to_contain_text("hiçbir şey değişmedi")
    expect(tip).to_have_value("")


def test_kurulum_surerken_yazilan_dusu_debiyi_degistirmez(sayfa, monkeypatch):
    main = degerlerle_basla(sayfa)
    main.get_by_label("Düşü").fill("50")
    guc_yaz(sayfa, "12")
    # Boru kaybı yüzünden debi 27,18'den büyütülür; ikinci güç isteği bekletilir
    istenen = []

    def ikinci(istek):
        s = istek["santral"]
        if s["net_dusu_m"] != 50 or s["turbin_maks_m3s"] < 27.2:
            return False
        istenen.append(s["turbin_maks_m3s"])
        return True

    birak, bekleyen = geciken(monkeypatch, "kurulu_guc", ikinci)
    sayfa.get_by_role("button", name="Modeli kur").click()
    assert bekleyen.wait(10)
    expect(yaprak(sayfa, "turbin")).to_be_enabled()  # model ekranı çizildi, güç isteği sürüyor
    dusu = main.get_by_label("Düşü")
    dusu.fill("100")
    dusu.press("Tab")
    birak.set()
    expect(sayfa.locator("footer")).to_contain_text("kuruldu")
    expect(dusu).to_have_value("100")
    expect(main.get_by_label("Türbin debisi")).to_have_value(f"{istenen[0]:g}".replace(".", ","))
    expect(main.locator("[data-alan=dusu_m] .etiket")).to_have_text("Yazıldı")
    expect(main.locator("[data-alan=debi_m3s] .etiket")).not_to_have_text("Yazıldı")


def test_baska_ekranda_yazilan_deger_tahmin_kalmaz(sayfa):
    main = degerlerle_basla(sayfa)
    main.get_by_label("Kurulu güç").fill("5")
    sayfa.keyboard.press("Tab")
    sayfa.get_by_role("button", name="Modeli kur").click()
    expect(yaprak(sayfa, "turbin")).to_be_enabled()
    etiket = lambda alan: main.locator(f"[data-alan={alan}] .etiket")
    alanlar = {
        "akis_m3s": ("hidroloji", "Yıllık ortalama akış"),
        "hacim_hm3": ("baraj", "Göl hacmi (dolu)"),
        "debi_m3s": ("turbin", "En büyük türbin debisi"),
        "baraj_m": ("baraj", "Baraj yüksekliği"),
    }
    for alan in alanlar:
        expect(etiket(alan)).not_to_have_text("Yazıldı")
    for alan, (ekran, ad) in alanlar.items():
        ekrana_git(sayfa, "model", ekran)
        kutu = main.get_by_label(ad)
        eski = kutu.input_value()
        for x in (f"{2 * float(eski.replace(',', '.')):g}".replace(".", ","), eski):
            kutu.fill(x)
            kutu.press("Tab")
            expect(kutu).to_have_value(x)
        ekrana_git(sayfa, "model", "temel")
        expect(etiket(alan)).to_have_text("Yazıldı")
        expect(etiket("dusu_m")).to_have_text("Tahmin")


def test_paket_denemesinin_komutlari_calisir(sayfa):
    """Kurulum dosyasının kendini denemesi menüde olmayan bir ekranı aramasın."""
    sayfa.evaluate(pencere.BAS)
    expect(sayfa.locator("#sonuc-durumu")).to_have_text("Güncel", timeout=60_000)
    sayfa.evaluate(pencere.SAATLIK_SEC)
    sayfa.evaluate(pencere.BAS)
    expect(yaprak(sayfa, "sonuc")).to_have_attribute("aria-current", "page", timeout=60_000)


def surukle(p, bas, son):
    """Bir öğenin ortasından öbürünün ortasına fareyle sürükler."""
    son.scroll_into_view_if_needed()
    (a, b), (c, d) = (
        (k["x"] + k["width"] / 2, k["y"] + k["height"] / 2)
        for k in (bas.bounding_box(), son.bounding_box())
    )
    p.mouse.move(a, b)
    p.mouse.down()
    p.mouse.move((a + c) / 2, (b + d) / 2, steps=4)
    p.mouse.move(c, d, steps=4)
    p.mouse.up()


def test_santral_agi_cizilerek_kurulur(sayfa):
    """Tek koldan (Birinci, İkinci) iki kola geçer: çizimdeki bağlantı hesabın girdisidir."""
    ornegi_ac(sayfa)
    ekrana_git(sayfa, "model", "ag")
    main, footer = sayfa.locator("main"), sayfa.locator("footer")
    dugum, yol = main.locator(".ag [data-dugum]"), main.locator(".ag [data-bag]")
    hedef = main.get_by_label("Suyunu nereye bırakıyor?")
    expect(dugum).to_have_count(2)
    expect(yol).to_have_count(1)
    expect(hedef.locator("option:checked")).to_have_text("İkinci")

    # Alttaki santralin suyu üsttekine bağlanamaz: listede yoktur, sürüklenince nedeni yazılır
    dugum.nth(1).click(position={"x": 20, "y": 8})
    expect(hedef.locator("option")).to_have_text(["Akarsuya, modelin dışına"])
    surukle(sayfa, main.locator("[data-cikis='1']"), dugum.nth(0))
    expect(footer).to_contain_text("su kendi üstüne dönerdi")
    expect(yol).to_have_count(1)

    main.get_by_role("button", name="Üstüne yan kol ekle").click()
    expect(dugum).to_have_count(3)
    expect(yol).to_have_count(2)
    expect(hedef.locator("option:checked")).to_have_text("İkinci")
    sure = main.get_by_label("Suyun ulaşım süresi")
    sure.fill("2")
    sure.press("Tab")
    expect(main.locator("[data-bag='2']")).to_contain_text("2 saat")
    once = main.get_by_label("Dönemden önce bırakılan")
    once.fill("6")
    once.press("Tab")

    # Sürükleyerek Birinci'ye bağlanır, geri alınca yeniden İkinci'ye akar
    surukle(sayfa, main.locator("[data-cikis='2']"), dugum.nth(0))
    expect(main).to_contain_text("Santral 3 suyunu Birinci gölüne bırakıyor.")
    sayfa.get_by_role("button", name="Geri al").click()
    expect(main.locator("[data-bag='2']")).to_contain_text("2 saat")

    # Kaydedilip açılınca ağ aynıdır
    sayfa.get_by_role("button", name="Kaydet", exact=True).click()
    expect(footer).to_contain_text("Kaydedildi")
    sayfa.get_by_role("button", name="Aç", exact=True).click()
    sayfa.locator("dialog .liste button").first.click()
    expect(footer).not_to_contain_text("Kaydedildi")
    ekrana_git(sayfa, "model", "ag")
    expect(yol).to_have_count(2)

    with sayfa.expect_response("**/api/calistir", timeout=60_000) as yanit:
        saatlik_coz(sayfa)
    girdi = yanit.value.request.post_data_json
    s = girdi.get("proje", girdi)["santraller"]
    assert [x["bosaltim"] and x["bosaltim"]["hedef"] for x in s] == ["s2", None, "s2"]
    assert (s[2]["bosaltim"]["ulasim_saat"], s[2]["bosaltim"]["gecmis_birakilan_m3s"]) == (2, 6)
    # İkinci'ye gelen: Birinci'nin o saatte, yan kolun iki saat önce bıraktığı su; ilk iki saat 6 m3/s
    birinci, ikinci, yan = yanit.value.json()["santraller"]
    birak = lambda x, i: np.add(np.add(x["turbin"], x["savak"]), s[i]["can_suyu_m3s"])
    gelen = birak(birinci, 0) + np.concatenate([[6, 6], birak(yan, 2)[:-2]])
    assert ikinci["ustten"] == pytest.approx(gelen, abs=1e-3)
    expect(main.locator(".ag-sonuc [data-dugum]")).to_have_count(3)
    expect(main.locator(".ag-sonuc [data-bag]")).to_have_count(2)

    # Birinci silinince yan kol yerinde kalır
    ekrana_git(sayfa, "model", "ag")
    dugum.nth(0).click(position={"x": 20, "y": 8})
    main.get_by_role("button", name="Santrali sil").click()
    sayfa.locator("dialog").get_by_role("button", name="Santrali sil").click()
    expect(dugum).to_have_count(2)
    expect(yol).to_have_count(1)


def test_kollu_akista_kendi_suyu_ustteki_kollardan_ayrilir(sayfa, monkeypatch):
    monkeypatch.setitem(sunucu_modulu.ISLEMLER, "ornek", lambda i: depo.ornek_ac("havza"))
    ornegi_ac(sayfa)
    ekrana_git(sayfa, "model", "ag")
    main = sayfa.locator("main")
    dugum = main.locator(".ag [data-dugum]")
    # Taşımak yeri değiştirir, bağlantıyı değiştirmez
    once = dugum.nth(3).get_attribute("transform")
    surukle(sayfa, dugum.nth(3).locator(".ad"), dugum.nth(1).locator(".ad"))
    expect(dugum.nth(3)).not_to_have_attribute("transform", once)
    expect(main.locator(".ag [data-bag]")).to_have_count(3)
    main.get_by_role("button", name="Kendiliğinden diz").click()
    expect(dugum.nth(3)).to_have_attribute("transform", once)
    # Birleşim'in toplam akışı 100 yazılınca kendi suyu 100 - kuzey ortalaması - güney ortalamasıdır
    sayfa.locator("#santral-sec").select_option(label="3. Birleşim")
    ekrana_git(sayfa, "model", "hidroloji")
    akis = main.get_by_label("Yıllık ortalama akış")
    akis.fill("100")
    akis.press("Tab")
    with sayfa.expect_response("**/api/calistir", timeout=60_000) as yanit:
        saatlik_coz(sayfa)
    girdi = yanit.value.request.post_data_json
    s = girdi.get("proje", girdi)["santraller"]
    kendi, kuzey, guney = (np.mean(s[i]["giris_m3s"]) for i in (2, 0, 1))
    assert kendi == pytest.approx(100 - kuzey - guney, rel=1e-3)
    # Ova'nın kendi suyu en alttaki toplamdan gelir; yukarısı artınca sıfırın altına inmez
    assert min(s[3]["giris_m3s"]) >= 0


TOPOLOJI = """async ([p, i]) => {
  const t = await import('/topoloji.js'); t.sil(p, i);
  return [p, t.baglar(p)];
}"""


@pytest.mark.parametrize("kollu", [False, True])
def test_aradaki_santral_silinince_sureler_toplanir(sayfa, kollu):
    """A 2 saatte B'ye, B 3 saatte C'ye ulaşıyorsa B silinince A'nın suyu C'ye 5 saatte ulaşır."""
    p = model.yeni_proje()
    ilk = p["santraller"][0]
    del ilk["santral"]["makine"]
    p["santraller"] = [copy.deepcopy(ilk) | {"ad": ad} for ad in "ABC"]
    a, b, c = p["santraller"]
    ab = {"ulasim_saat": 2, "gecmis_birakilan_m3s": [4, 6]}
    bc = {"ulasim_saat": 3, "gecmis_birakilan_m3s": 9}
    if kollu:
        a |= {"kimlik": "a", "bosaltim": {"hedef": "b"} | ab}
        b |= {"kimlik": "b", "bosaltim": {"hedef": "c"} | bc}
        c |= {"kimlik": "c", "bosaltim": None}
    else:
        b |= ab
        c |= bc
    yeni, baglar = sayfa.evaluate(TOPOLOJI, [p, 1])
    assert baglar == [{"ust": 0, "alt": 1, "ulasim_saat": 5, "gecmis_birakilan_m3s": 6}]
    # A'nın ilk saatte bıraktığı fazladan su C'de altıncı saatte görünür; önceki beş saat 6 m3/s gelir
    kaskat = model.kaskata_cevir(yeni)
    duz = [([1.0 if t else 11.0 for t in range(24)], [0.0] * 24), ([0.0] * 24, [0.0] * 24)]
    can = kaskat.santraller[0].can_suyu_m3s[0]
    gelen = simule_kaskat(kaskat, duz).ustten_gelen_m3s[1]
    assert gelen[:7] == pytest.approx([6, 6, 6, 6, 6, 11 + can, 1 + can])
    # En üstteki silinince alttakinin üstünde yol kalmaz
    kalan, baglar = sayfa.evaluate(TOPOLOJI, [yeni, 0])
    assert baglar == [] and len(model.kaskata_cevir(kalan).santraller) == 1


def test_csv_serisi_baglanti_degisince_ezilmez(sayfa):
    """Gelen suyu aynı, can suyu farklı CSV: aylık akıştan yazılmış izi taşımaz."""
    ornegi_ac(sayfa)
    main = sayfa.locator("main")
    sayfa.locator("#santral-sec").select_option(index=1)
    ekrana_git(sayfa, "model", "hidroloji")
    akis = main.get_by_label("Yıllık ortalama akış")
    akis.fill("100")
    akis.press("Tab")

    def seriler():
        with sayfa.expect_response("**/api/calistir", timeout=60_000) as yanit:
            saatlik_coz(sayfa)
        g = yanit.value.request.post_data_json
        g = g.get("proje", g)
        return g, g["santraller"][1]

    g, once = seriler()
    satirlar = ["zaman,giris_m3s,can_suyu_m3s,fiyat_tl_mwh"]
    bas = datetime.fromisoformat(g["baslangic"])
    for t, (q, f) in enumerate(zip(once["giris_m3s"], g["fiyat_tl_mwh"], strict=True)):
        satirlar.append(f"{(bas + timedelta(hours=t)).isoformat()},{q!r},4.25,{f!r}")
    ekrana_git(sayfa, "plan", "veri")
    sayfa.locator("input[type=file][accept*=csv]").first.set_input_files(
        {"name": "su.csv", "mimeType": "text/csv", "buffer": "\n".join(satirlar).encode()}
    )
    sayfa.locator("dialog").get_by_role("button", name="İkinci").click()
    expect(sayfa.locator("footer")).to_contain_text("adım okundu")
    ekrana_git(sayfa, "model", "ag")
    sayfa.locator("#santral-sec").select_option(index=0)
    main.get_by_label("Suyunu nereye bırakıyor?").select_option(label="Akarsuya, modelin dışına")
    expect(main.locator(".ag [data-bag]")).to_have_count(0)
    _, sonra = seriler()
    assert sonra["giris_m3s"] == once["giris_m3s"]
    assert sonra["can_suyu_m3s"] == [4.25] * len(once["giris_m3s"])


def test_karlilik_bolgenin_gunluk_akisini_kullanir(sayfa):
    main, uretim = sayfa.locator("main"), {}
    for bolge in ("duz", "guneydogu"):
        ekrana_git(sayfa, "model", "hidroloji")
        main.get_by_label("Aylara dağılım").select_option(bolge)
        ekrana_git(sayfa, "ekonomi", "fizibilite")
        expect(main).to_contain_text(
            {"duz": "Akış yıl boyunca aynı kabul edildi", "guneydogu": "bölgedeki akarsulardan"}[
                bolge
            ],
            timeout=60_000,
        )
        uretim[bolge] = main.locator(".olculer").first.inner_text()
    assert uretim["duz"] != uretim["guneydogu"]
    ekrana_git(sayfa, "model", "hidroloji")
    expect(main.get_by_label("Aylara dağılım")).to_have_value("guneydogu")


def test_ptf_verisiz_hafta_ornegi_yalniz_gorunum(sayfa):
    """Geçmiş yokken 168 sentetik hücre görünür; fiyat verisine veya modele yazılmaz."""
    oku = """async () => { const p = (await import("./uygulama.js")).ortak.proje();
        return [p.ptf ?? null, p.fiyat_tl_mwh, p.seri_kaynagi ?? null]; }"""
    sayfa.evaluate("""async () => { const u = (await import("./uygulama.js")).ortak;
        u.degistir((p) => { delete p.ptf; }); }""")
    once = sayfa.evaluate(oku)
    ekrana_git(sayfa, "piyasa", "ptf")
    ornek = sayfa.locator("#ptf-ornek-hafta")
    expect(ornek).to_be_visible()
    expect(ornek.locator("thead th")).to_have_count(8)
    expect(ornek.locator("tbody tr")).to_have_count(24)
    expect(ornek.locator("tbody td")).to_have_count(168)
    assert ornek.locator("tbody td small").all_inner_texts() == ["Örnek veri"] * 168
    expect(sayfa.locator("main")).to_contain_text("gerçek PTF veya tahmin değildir")
    expect(sayfa.locator("#ptf-hafta-kullan")).to_have_count(0)
    expect(ornek.locator("button")).to_have_count(0)
    assert sayfa.evaluate(oku) == once


def test_ptf_tahmini_tablosu(sayfa):
    ekrana_git(sayfa, "piyasa", "ptf")
    main = sayfa.locator("main")
    expect(main.locator("#ptf-nasil")).to_contain_text("EPİAŞ")  # geçmiş yokken de anlatılır
    if main.get_by_role("button", name="Denemek için uydurma geçmiş kullan").is_visible():
        main.get_by_role("button", name="Denemek için uydurma geçmiş kullan").click()
    tablo = main.locator("#ptf-tablo")
    expect(tablo.locator("tbody tr")).to_have_count(24, timeout=60_000)
    expect(main).to_contain_text("uydurma geçmişten gelir, gerçek PTF tahmini değildir")
    # Uydurma geçmişten gelen fiyata kesin veya ilk fiyat denmez
    hafta = main.locator("#ptf-hafta")
    tur = hafta.locator("tfoot tr", has_text="Fiyat türü").locator("td").all_inner_texts()
    assert tur == ["Uydurma"] * 7
    expect(hafta).not_to_contain_text("kesin")
    satirlar = [s.split("\t") for s in tablo.locator("tbody").inner_text().splitlines() if s]
    assert satirlar[0][0] == "00-01"
    assert satirlar[-1][0] == "23-24"
    sayilar = [[float(x.replace(".", "")) for x in s[1:4]] for s in satirlar]
    assert all(az <= orta <= cok for orta, az, cok in sayilar)
    # Pahalı işareti, tahmini en yüksek sekiz saattedir
    pahali = [t[0] for t, s in zip(sayilar, satirlar, strict=True) if "●" in s[-1]]
    assert sorted(pahali) == sorted(t[0] for t in sayilar)[-8:]
    expect(main.locator("#ptf-nasil")).to_contain_text("ortalama")
    expect(tablo.locator("thead")).to_contain_text("P10")
    main.get_by_label("Tahmin süresi").select_option("3")
    expect(tablo.locator("thead th")).to_have_count(4, timeout=60_000)
    expect(tablo.locator("tbody tr")).to_have_count(27)
    main.get_by_label("Tahmin süresi").select_option("7")
    expect(tablo.locator("thead th")).to_have_count(8, timeout=60_000)
    expect(tablo.locator("tbody tr")).to_have_count(27)  # 24 saat, ortalama, en ucuz, en pahalı
    main.get_by_label("Tahmin süresi").select_option("30")
    expect(tablo.locator("tbody tr")).to_have_count(30, timeout=60_000)


def test_ptf_sayfasi_ile_piyasa_ayni_tabloyu_gosterir(sayfa):
    """İki ekranda 168 saatin sayısı, eminliği ve türü aynıdır; tür EPİAŞ kaydından gelir."""
    bugun = datetime.now(epias.TR).date()
    gunler = [bugun - timedelta(days=98 - i) for i in range(100)]  # son gün yarın
    ptf = {
        d.isoformat(): [1500.0 + 50 * h + (13 * i) % 90 for h in range(24)]
        for i, d in enumerate(gunler[:-1])
    }
    yarin = gunler[-1].isoformat()

    def oku(ekran):
        ekrana_git(sayfa, "piyasa", ekran)
        tablo = sayfa.locator("#ptf-hafta")
        expect(tablo).to_be_visible(timeout=60_000)
        turler = tablo.locator("tfoot tr", has_text="Fiyat türü").locator("td")
        return tablo.locator("tbody td").all_inner_texts(), turler.all_inner_texts()

    kayitlar = (
        ({"ptf": ptf, "on_ptf": {yarin: [1000.0] * 24}}, "İlk fiyat", "1.000ön fiyat"),
        ({"ptf": ptf | {yarin: [1300.0] * 24}}, "Kesin PTF", "1.300kesin"),
    )
    for kayit, tur, ilk_hucre in kayitlar:
        epias._yaz(kayit)
        sayfa.evaluate(
            """async () => { const u = (await import("./uygulama.js")).ortak, v = await u.istek("epias_ptf");
            u.degistir((p) => { p.santraller.length = 1; p.ptf = { ayar: { tavan_tl_mwh: 4500 }, ...v }; }); await u.ciz(); }"""
        )
        hucreler, turler = oku("piyasa")
        assert len(hucreler) == 7 * 24
        assert hucreler[0].replace("\n", "") == ilk_hucre
        assert turler == [tur] + ["Tahmin"] * 6
        assert oku("ptf") == (hucreler, turler)
        expect(sayfa.locator("#ptf-ornek-hafta")).to_have_count(0)
        # Karışık serinin kaynağı modelde tahmindir; dağılımı künyeye yazılır
        sayfa.locator("#ptf-hafta-kullan").click()
        expect(sayfa.locator("#durum")).to_contain_text("Haftanın fiyatı modele yazıldı")
        kaynak = sayfa.evaluate(
            """async () => (await import("./uygulama.js")).ortak.proje().seri_kaynagi.fiyat"""
        )
        acik = {"İlk fiyat": "ilk fiyat", "Kesin PTF": "kesin PTF"}[tur]
        assert kaynak["tur"] == "tahmin"
        assert kaynak["ad"] == f"7 günlük PTF: 24 saat {acik}, 144 saat tahmin"
    ekrana_git(sayfa, "piyasa", "ptf")
    # Tablo, altındaki konulardan önce gelir ve 7 günün fiyatı modele yazılır
    sayfa.get_by_role("button", name="Fiyatı ne oynatıyor?").click(timeout=60_000)
    expect(sayfa.locator("#ptf-hafta-saat")).to_be_visible()
    expect(sayfa.locator("#ptf-tablo")).to_be_hidden()
    sayfa.locator("#ptf-hafta-kullan").click()
    fiyat = sayfa.evaluate(
        """async () => { const p = (await import("./uygulama.js")).ortak.proje(); return [p.baslangic.slice(0, 10), p.fiyat_tl_mwh]; }"""
    )
    assert fiyat[0] == yarin and len(fiyat[1]) == 168 and fiyat[1][:24] == [1300.0] * 24


def test_rapor_ptf_ayrintisini_bekler(sayfa, tmp_path, monkeypatch):
    """PTF ekranı hiç açılmamışken, tahmin 1,5 s geç gelse de rapora ayrıntının kendisi yazılır."""
    monkeypatch.setattr(depo, "klasoru_goster", lambda k: None)
    asil = sunucu_modulu.ISLEMLER["ptf_tahmin"]
    monkeypatch.setitem(sunucu_modulu.ISLEMLER, "ptf_tahmin", lambda i: time.sleep(1.5) or asil(i))
    ekrana_git(sayfa, "model", "turbin")
    kaynak = sayfa.evaluate(
        """async () => { const u = (await import("./uygulama.js")).ortak, v = await u.istek("ptf_ornek");
        u.degistir((p) => { p.ptf = { ilk_gun: v.ilk_gun, fiyat_tl_mwh: v.fiyat_tl_mwh, sentetik: true }; });
        const { haftaKaynagi } = await import("./ptfhafta.js");
        return haftaKaynagi(u.proje().ptf, { gunler: [{ durum: "kesin" }, { durum: "tahmin" }] }); }"""
    )
    assert kaynak["tur"] == "sentetik" and "kesin" not in kaynak["ad"]
    sayfa.keyboard.press("Control+p")
    pencere_ = sayfa.locator("dialog")
    for kutu in pencere_.locator("fieldset input").all():
        kutu.uncheck()
    pencere_.get_by_label("PTF tahmini").check()
    pencere_.get_by_role("button", name="Raporu yaz").click()
    expect(sayfa.locator("#durum")).to_contain_text("Rapor yazıldı", timeout=90_000)
    [xlsx] = list(tmp_path.rglob("Rapor.xlsx"))
    satirlar = [r for s in openpyxl.load_workbook(xlsx) for r in s.iter_rows(values_only=True)]
    metin = "\n".join(str(x) for r in satirlar for x in r if x is not None)
    assert "hesaplanıyor" not in metin
    assert "Gelecek 7 günün PTF tahmini" in metin
    [bas] = [r for r in satirlar if "Yüksek tahmin (P90)" in r]
    i = satirlar.index(bas)
    assert [r[0] for r in satirlar[i + 1 : i + 25]][::23] == ["00-01", "23-24"]


def test_gelen_su_kaynagi_ve_glofas_hucresi(sayfa, monkeypatch):
    """Haritadan aktarma, tahmin, elle değişiklik ve yeniden tahminde aynı GloFAS hücresi izlenir."""
    monkeypatch.setattr(cevrim_ici, "karo", vadi_karosu)
    akis = {"debi_m3s": [10] * 12, "ortalama_m3s": 10, "akis_mm": 630, "yagis_mm": 600}
    akis |= {"turc_mm": 300, "havza": None, "yagistan_cok": True, "akis_orani": 1.05}
    baraj = harita_baraji("Tek", 35.0, 500, akis=akis, akis_kaynagi="yagis")
    p = proje() | {"harita": {"barajlar": [baraj]}}
    monkeypatch.setitem(sunucu_modulu.ISLEMLER, "ornek", lambda i: p)
    secimler, tahminler = [], []

    def model(i):  # beklenen 13'e kadar ortadaki, sonrası komşu hücre
        secimler.append(i["beklenen_m3s"])
        komsu = i["beklenen_m3s"] > 13
        hucre = {"enlem": 39.05 if komsu else 39.0, "boylam": 35.0, "tasindi": komsu}
        return {"debi_m3s": [30 if komsu else 10] * 12, "ortalama_m3s": 30 if komsu else 10} | {
            "yillar": "2015-2024", "hucre": hucre, "gunluk_degisim": [0.3 if komsu else 0.1] * 12,
        }  # fmt: skip

    def nehir(i):
        tahminler.append(i["hucre"])
        m = model({"beklenen_m3s": i["beklenen_m3s"]})
        bugun = date.today()
        tarih = [(bugun + timedelta(days=k)).isoformat() for k in range(30)]
        oran = {k: [1.0] * 30 for k in ("oran", "oran_az", "oran_cok")}
        return {"tarih": tarih, "hucre": i["hucre"] or m["hucre"]} | oran | {
            "gunluk_degisim": m["gunluk_degisim"]
        }  # fmt: skip

    def yok(i):
        raise SenaryoHatasi("bağlantı yok")

    for ad, is_ in (("model_debisi", model), ("nehir", nehir), ("hava", yok), ("yagmur_kar", yok)):
        monkeypatch.setitem(sunucu_modulu.ISLEMLER, ad, is_)
    monkeypatch.setitem(
        sunucu_modulu.ISLEMLER,
        "iklim",
        lambda i: {k: baraj["iklim"][k] for k in ("yagis_mm", "sicaklik", "kot_m")},
    )
    monkeypatch.setitem(
        sunucu_modulu.ISLEMLER, "akis",
        lambda i: akis | {k: ([10 * i["yagis_mm"][0] / 50] * 12 if k == "debi_m3s" else 10 * i["yagis_mm"][0] / 50) for k in ("debi_m3s", "ortalama_m3s")},
    )  # fmt: skip
    tesis = "async () => (await import('./ekranlar.js')).tesis()"
    ornegi_ac(sayfa)
    ekrana_git(sayfa, "su", "hidroloji")
    # Haritadan gelmeyen akış elle yazılmış sayılır; tahmin sayıları gösterilmez
    expect(sayfa.locator("#akis-kaynak")).to_contain_text("Elle yazıldı")
    expect(sayfa.locator("#akis-nasil")).not_to_contain_text("Burada")

    ekrana_git(sayfa, "model", "harita")
    main = sayfa.locator("main")
    main.get_by_role("button", name="Yağışı yeniden al").click()
    expect(main.locator("#h-kaynak")).to_be_visible()
    assert secimler == [10]
    # Yağış elle üç katına çıkınca hesap 30 olur; 10'a göre seçilen hücre bırakılıp yeniden seçilir
    main.get_by_label("Ocak yağış").fill("150")
    main.get_by_label("Ocak yağış").press("Tab")
    expect(main).to_contain_text("en yakın komşu seçildi")
    assert secimler == [10, 30]
    main.locator("#h-kaynak").select_option("glofas")
    expect(main).to_contain_text("Turc hesabının aralığı")
    main.locator("#h-kaynak").select_option("yagis")
    main.get_by_label("Akış düzeltmesi").fill("300")
    main.get_by_label("Akış düzeltmesi").press("Tab")
    expect(main).to_contain_text("54,0-126")  # Turc payı ±%40: 30 x 3 x (0,6 ve 1,4)
    sayfa.get_by_role("button", name="Modele aktar").click()
    sayfa.locator("dialog").get_by_role("button", name="Modeli kur").click()
    expect(yaprak(sayfa, "genel")).to_have_attribute("aria-current", "page")

    # Düzeltme coğrafi seçimi değiştirmez: takvim haritadaki hücreyi ister
    def tahmin_al():
        ekrana_git(sayfa, "plan", "takvim")
        dugme = main.get_by_role("button", name="Tahmini al")
        if not dugme.is_visible():
            sayfa.get_by_text("Hava ve akarsu tahmini", exact=True).click()
        with sayfa.expect_response("**/api/nehir"):
            dugme.click()
        kadar(sayfa, f"async () => !!(await ({tesis})()).isletme.nehir")

    tahmin_al()
    assert tahminler == [{"enlem": 39.05, "boylam": 35}]
    t = sayfa.evaluate(tesis)
    assert t["glofas_hucresi"]["dayanak_m3s"] == 30 and t["isletme"]["nehir"]["tarih"]
    ekrana_git(sayfa, "su", "hidroloji")
    expect(sayfa.locator("#akis-kaynak")).to_contain_text("yağış ve sıcaklık elle yazıldı, %300")
    # Ortalama elle 90'dan 10'a inince eski hücreden gelen hiçbir şey hesapta kalmaz
    ortalama = main.get_by_label("Yıllık ortalama akış")
    ortalama.fill("10")
    ortalama.press("Tab")
    expect(sayfa.locator("#akis-kaynak")).to_contain_text("Elle yazıldı")
    t = sayfa.evaluate(tesis)
    assert not {"glofas_hucresi", "gunluk_degisim", "sureklilik_m3s"} & t.keys()
    assert "nehir" not in t["isletme"]
    tahmin_al()
    t = sayfa.evaluate(tesis)
    assert tahminler[1] is None and t["glofas_hucresi"]["enlem"] == 39
    assert t["gunluk_degisim"] == [0.1] * 12
    # Hücre kaydı olmayan eski projede yer değişince eski yerin GloFAS verisi kalmaz, aylık akış korunur
    sayfa.evaluate(
        "async () => { const t = (await import('./ekranlar.js')).tesis(); delete t.glofas_hucresi;"
        " t.gunluk_degisim = Array(12).fill(0.5); t.sureklilik_m3s = Array(20).fill(7); }"
    )
    main.get_by_label("Enlem").fill("40")
    main.get_by_label("Enlem").press("Tab")
    kadar(sayfa, f"async () => !(await ({tesis})()).gunluk_degisim")
    yeni = sayfa.evaluate(tesis)
    assert "sureklilik_m3s" not in yeni and yeni["akis_m3s"] == t["akis_m3s"]


def test_gecmis_ve_yedek(sayfa, tmp_path):
    """Kaydet, değiştir, kaydet, farkı gör, eski hâli aç, yedekle ve yedekten geri al."""
    ornegi_ac(sayfa)
    main, footer = sayfa.locator("main"), sayfa.locator("footer")
    ekrana_git(sayfa, "proje", "gecmis")
    expect(sayfa.locator("#gecmis-bos")).to_contain_text("henüz bir ada kaydedilmedi")
    main.get_by_role("button", name="Şimdi kaydet").click()
    expect(sayfa.locator("#gecmis-simdi")).to_contain_text("göl 10,0 hm³")
    tesis = "(await import('./ekranlar.js'))"
    sayfa.evaluate(f"async () => {{ {tesis}.boyutla(0, {{ maks: 12 }}) }}")
    sayfa.locator("header").get_by_role("button", name="Kaydet").click()
    expect(sayfa.locator("#gecmis-simdi")).to_contain_text("göl 17,0 hm³")
    satir = sayfa.locator("#gecmis tbody tr")
    expect(satir).to_have_count(1)
    expect(satir).to_contain_text("göl 10,0 hm³")
    satir.get_by_role("button", name="Farkı gör").click()
    expect(sayfa.locator("#gecmis-fark")).to_contain_text("12")
    satir.get_by_role("textbox").fill("Banka sunumu")
    satir.get_by_role("textbox").press("Tab")
    expect(footer).to_contain_text("işaretlendi")
    main.get_by_role("button", name="Hepsini yedekle").click()
    expect(footer).to_contain_text("1 proje yedeklendi")
    satir.get_by_role("button", name="Bu hâli aç").click()
    expect(footer).to_contain_text("hâli açıldı")
    hacim = f"async () => {tesis}.hesapGirdisi().rezervuar.maks_hm3"
    assert sayfa.evaluate(hacim) == 5
    # Kaydedince 12 hm³ olan kayıt da geçmişe geçer; ikisi de durur
    sayfa.locator("header").get_by_role("button", name="Kaydet").click()
    expect(footer).to_contain_text("Kaydedildi")
    ekrana_git(sayfa, "proje", "gecmis")
    expect(satir).to_have_count(2)
    expect(satir.nth(0)).to_contain_text("göl 17,0 hm³")
    expect(satir.nth(1).get_by_role("textbox")).to_have_value("Banka sunumu")
    sayfa.locator("#yedekler").get_by_role("button").first.click()
    expect(sayfa.locator("#yedek-sonuc")).to_contain_text("adıyla ayrı kaydedildi")
    bozuk = tmp_path / "bozuk.zip"
    bozuk.write_bytes(b"zip degil")
    main.locator("input[type=file]").set_input_files(bozuk)
    expect(footer).to_contain_text("Hiçbir proje değişmedi")


def test_plan_karari_konular_ve_santral_tablosu(sayfa):
    """Planın ilk satırı kararı söyler; uzun ekranlar konulara ayrılır; ağdaki tablo santral seçer."""
    ornegi_ac(sayfa)
    main = sayfa.locator("main")
    ekrana_git(sayfa, "plan", "takvim")
    karar = sayfa.locator("#gunun-karari")
    expect(karar).to_be_visible(timeout=60_000)
    ilk_gun = sayfa.evaluate(
        "async () => { const v = (await import('./takvim.js')).sonPlan(); return [v.gunler[0], v.sonuc.santraller[0].guc.slice(0, 24)]; }"
    )
    uretim = f"{sum(ilk_gun[1]):.1f}".replace(".", ",")
    expect(karar).to_contain_text(f"{uretim} MWh")
    for bas, son in ilk_gun[0]["araliklar"]:
        expect(karar).to_contain_text(f"{bas:02}:00 - {son:02}:00")
    expect(main.get_by_text("Günlük gelir", exact=True)).to_be_hidden()
    main.get_by_role("button", name="Grafikler", exact=True).click()
    expect(main.get_by_text("Günlük gelir", exact=True)).to_be_visible()
    ekrana_git(sayfa, "ekonomi", "fizibilite")
    expect(main.get_by_text("Aylık gelir", exact=True)).to_be_visible(timeout=60_000)
    main.get_by_role("button", name="Su ve üretim").click()
    expect(main.get_by_text("Debi süreklilik eğrisi")).to_be_visible()
    expect(main.get_by_text("Aylık gelir", exact=True)).to_be_hidden()
    ekrana_git(sayfa, "model", "ag")
    satir = sayfa.locator("#ag-tablo tbody tr")
    expect(satir).to_have_count(2)
    satir.nth(1).get_by_role("button").click()
    expect(sayfa.locator("#ag-tablo tr.secili")).to_have_count(1)
    assert sayfa.locator("#santral-sec").input_value() == "1"


def test_elle_yazilan_yagista_yukseklik_duzeltmesi_kullanicinindir(sayfa, monkeypatch):
    """Yerel ölçümde düzeltme yoktur; kullanıcı 'hücre verisi' derse 500 m için e^0,5 kat uygulanır."""
    monkeypatch.setattr(cevrim_ici, "karo", vadi_karosu)
    baraj = harita_baraji("Tek", 35.0, 500, akis_kaynagi="yagis")
    noktalar, kot = [[39.0, 35.0]], havza_verimi.hucre_kotu(39.0, 35.0) + 500
    iklim = {"yagis_mm": [50.0] * 12, "sicaklik": [10.0] * 12, "kot_m": kot, "kaynak": "elle"}
    istek = {"olcum_kotu": kot, "hedef_kot": kot, "enlem": 39.0, "boylam": 35.0, "alan_km2": 500}
    istek |= {"havza_noktalari": noktalar, "hucre_yagisi": False}
    akis = sunucu_modulu.ISLEMLER["akis"](istek | iklim)
    baraj |= {"iklim": iklim, "havza_noktalari": noktalar, "ortalama_kot_m": kot, "akis": akis}
    # Eski hesaba göre seçilmiş GloFAS hücresi: düzeltmeyle hesap 1,3 kattan çok değişince yeniden seçilir
    eski = akis["ortalama_m3s"]
    hucre = {"debi_m3s": [eski] * 12, "ortalama_m3s": eski, "yillar": "2015-2024"}
    hucre["hucre"] = {"enlem": 39.0, "boylam": 35.0, "tasindi": False}
    baraj["glofas"] = hucre | {"dayanak_m3s": eski}
    istenen = []
    monkeypatch.setitem(
        sunucu_modulu.ISLEMLER,
        "model_debisi",
        lambda i: istenen.append(i["beklenen_m3s"]) or hucre,
    )
    p = proje() | {"harita": {"barajlar": [baraj]}}
    monkeypatch.setitem(sunucu_modulu.ISLEMLER, "ornek", lambda i: p)
    ornegi_ac(sayfa)
    ekrana_git(sayfa, "model", "harita")
    kutu = sayfa.locator("#h-hucre")
    expect(kutu).to_be_enabled(timeout=60_000)  # açılışta zemin ve göl hesaplanırken kutu kapalıdır
    expect(kutu).not_to_be_checked()
    expect(sayfa.locator("main")).not_to_contain_text("50 km'lik hücrelerden")
    kutu.check()
    expect(sayfa.locator("main")).to_contain_text("500 m yüksek; bunun için 1,65 ile çarpıldı")
    expect(sayfa.locator("#h-hucre")).to_be_checked()
    kadar(sayfa, "() => !document.querySelector('#h-hucre').disabled")
    assert istenen == [pytest.approx(eski * 1.6487, rel=1e-3)]


def test_menu_araclar_ve_gecmis(sayfa):
    """Menü, araç çubuğu ve kısayollar aynı komutu çalıştırır; geri alınan değişiklik yinelenir."""
    geri, yinele = sayfa.locator("[data-is=geri]"), sayfa.locator("[data-is=yinele]")
    expect(geri).to_be_disabled()
    ekrana_git(sayfa, "model", "turbin")
    kutu = sayfa.locator("main").get_by_label("En yüksek verim")
    ilk = kutu.input_value()
    kutu.fill("50")
    sayfa.keyboard.press("Control+z")  # bitmemiş yazı kutuda geri alınır, modele dokunulmaz
    expect(kutu).to_have_value(ilk)
    expect(geri).to_be_disabled()
    kutu.fill("50")
    kutu.press("Tab")
    expect(geri).to_be_enabled()
    sayfa.locator("main").focus()
    sayfa.keyboard.press("Control+z")
    expect(kutu).to_have_value(ilk)
    expect(yinele).to_be_enabled()
    sayfa.get_by_role("menuitem", name="Düzen").click()
    sayfa.locator("[data-komut=yinele]").click()
    expect(sayfa.locator("#acik-menu")).to_have_count(0)
    expect(kutu).to_have_value("50")
    expect(yinele).to_be_disabled()
    # Yeni bir değişiklik yinelenecekleri siler
    sayfa.keyboard.press("Control+z")
    kutu.fill("60")
    kutu.press("Tab")
    expect(yinele).to_be_disabled()


def test_menu_klavyeyle_gezilir_ve_her_ekrani_acar(sayfa):
    sayfa.get_by_role("menuitem", name="Dosya").focus()
    sayfa.keyboard.press("ArrowRight")
    sayfa.keyboard.press("ArrowDown")
    expect(sayfa.locator("#acik-menu")).to_have_attribute("aria-label", "Düzen")
    sayfa.keyboard.press("Escape")
    expect(sayfa.locator("#acik-menu")).to_have_count(0)
    kodlar = set()
    for ad in ("Dosya", "Düzen", "Görünüm", "Model", "Çalıştır", "Sonuçlar", "Araçlar", "Yardım"):
        sayfa.locator("#menuler > button", has_text=ad).click()
        kodlar |= set(
            sayfa.locator("#acik-menu [data-komut]").evaluate_all(
                "l => l.map(x => x.dataset.komut)"
            )
        )
        sayfa.keyboard.press("Escape")
    ekranlar = {k[2:] for k in kodlar if k.startswith("e-")}
    assert ekranlar == set(ekran_kodlari(sayfa)) - {"baslangic"}


def test_komut_arama_ekrani_bulur(sayfa):
    sayfa.keyboard.press("Control+k")
    kutu = sayfa.get_by_label("Komut ara")
    kutu.fill("denge bac")
    kutu.press("Enter")
    expect(yaprak(sayfa, "denge")).to_have_attribute("aria-current", "page")
    sayfa.keyboard.press("Control+k")
    kutu.fill("govde hesabi")  # Türkçe harf yazmadan da bulunur
    kutu.press("Enter")
    expect(yaprak(sayfa, "govde")).to_have_attribute("aria-current", "page")


def test_f5_hesaplar_gostergeler_ve_gunluk(sayfa):
    with sayfa.expect_response("**/api/takvim", timeout=60_000) as yanit:
        sayfa.keyboard.press("F5")
    expect(yaprak(sayfa, "takvim")).to_have_attribute("aria-current", "page")
    ozet = yanit.value.json()["sonuc"]["ozet"]
    deger = sayfa.locator("[data-gosterge^='Üretim'] b")
    expect(deger).to_have_text(f"{ozet['enerji_mwh']:,.0f} MWh".replace(",", "."))
    gunluk = sayfa.locator("#gunluk")
    expect(gunluk).to_be_hidden()
    sayfa.keyboard.press("Control+j")
    expect(gunluk).to_contain_text("Simülasyon hazır.")
    sayfa.keyboard.press("Control+j")
    expect(gunluk).to_be_hidden()
    # Tercih bu bilgisayarda saklanır
    sayfa.wait_for_function(
        """async () => (await (await import('./uygulama.js')).ortak.istek('tercihler', {})).gunluk === false"""
    )
    sayfa.wait_for_timeout(300)
    assert sunucu_modulu.ISLEMLER["tercihler"]({})["gunluk"] is False
    # Girdi değişince eski üretim gösterge olarak kalmaz
    ekrana_git(sayfa, "model", "turbin")
    kutu = sayfa.locator("main").get_by_label("En yüksek verim")
    kutu.fill("70")
    kutu.press("Tab")
    expect(sayfa.locator("[data-gosterge='Plan üretimi'] b")).to_have_text("–")


def test_tercih_tiklama_sirasiyla_yazilir(sayfa, monkeypatch):
    """İlk istek sunucuda gecikse de son söylenen tercih kalır."""
    yaz, gelen = sunucu_modulu.ISLEMLER["tercih_yaz"], []

    def yavas(i):
        if i["deger"] is True:
            time.sleep(0.6)
        gelen.append(i["deger"])
        return yaz(i)

    monkeypatch.setitem(sunucu_modulu.ISLEMLER, "tercih_yaz", yavas)
    ornegi_ac(sayfa)
    dugme = sayfa.locator("#gunluk-dugme")
    dugme.click()
    dugme.click()
    sayfa.wait_for_timeout(1500)
    assert gelen == [True, False]
    assert sunucu_modulu.ISLEMLER["tercihler"]({})["gunluk"] is False


def test_plan_hesabi_durdurulur(sayfa, monkeypatch):
    birak = threading.Event()

    def yavas(istek):
        birak.wait(10)
        raise SenaryoHatasi("geciken yanıt")

    monkeypatch.setitem(sunucu_modulu.ISLEMLER, "takvim", yavas)
    ekrana_git(sayfa, "plan", "takvim")
    sayfa.keyboard.press("F5")
    expect(sayfa.locator("#ilerleme")).to_contain_text("Üretim planı")
    sayfa.keyboard.press("Shift+F5")
    expect(sayfa.locator("main .bilgi.hata")).to_contain_text("Hesap durduruldu")
    expect(sayfa.locator("#gunluk")).to_be_hidden()
    sayfa.locator("#gunluk-dugme").click()
    expect(sayfa.locator("#gunluk")).to_contain_text("Hesap durduruldu")
    expect(sayfa.locator("#ilerleme")).to_be_hidden()
    birak.set()
    sayfa.wait_for_timeout(300)
    expect(sayfa.locator("main")).not_to_contain_text("geciken yanıt")


@pytest.mark.parametrize("tema", ["Açık tema", "Koyu tema"])
def test_temada_yazi_okunur(sayfa, tema):
    """Her ekranda yazı ile zemininin karşıtlığı en az 3; tarayıcı renkleri çözülmüş verir."""
    sayfa.locator("#menuler > button", has_text="Görünüm").click()
    sayfa.get_by_role("menuitemcheckbox", name=tema).click()
    olc = """() => {
      const r = (c) => { const m = c.match(/[\\d.]+/g).map(Number); return m.length < 4 ? [...m, 1] : m; };
      const p = (c) => { const [a, b, d] = c.map((x) => { x /= 255; return x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; }); return 0.2126 * a + 0.7152 * b + 0.0722 * d; };
      const zemin = (e) => { for (; e; e = e.parentElement) { const c = r(getComputedStyle(e).backgroundColor); if (c[3] > 0.9) return c; } return [255, 255, 255, 1]; };
      const kotu = [];
      for (const e of document.querySelectorAll("body *")) {
        if (e.closest("svg, canvas, dialog, .harita-kap, .gun") || e.disabled || e.closest(":disabled") || !e.checkVisibility({ opacityProperty: true })) continue;
        if (![...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())) continue;
        const a = p(r(getComputedStyle(e).color)), b = p(zemin(e)), k = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
        if (k < 3) kotu.push(`${e.tagName}.${e.className}: ${e.textContent.trim().slice(0, 30)} ${k.toFixed(1)}`);
      }
      return kotu;
    }"""
    for grup, ekran in [
        ("proje", "genel"),
        ("su", "hidroloji"),
        ("model", "turbin"),
        ("model", "taskin"),
        ("piyasa", "piyasa"),
        ("ekonomi", "izin"),
        ("plan", "takvim"),
        ("plan", "veri"),
    ]:
        ekrana_git(sayfa, grup, ekran)
        sayfa.wait_for_timeout(200)
        assert sayfa.evaluate(olc) == [], ekran


def test_sekmeler_ve_yan_yana_ekran(sayfa):
    ornegi_ac(sayfa)
    ekrana_git(sayfa, "plan", "takvim")
    ekrana_git(sayfa, "su", "hidroloji")
    sekme = sayfa.locator("#sekmeler [role=tab]")
    assert sekme.evaluate_all("l => l.map((e) => e.dataset.sekme)") == [
        "genel",
        "takvim",
        "hidroloji",
    ]
    sayfa.keyboard.press("F6")
    yan = sayfa.locator("#yan")
    expect(yan).to_have_attribute("data-ekran", "takvim")
    # Yandaki ekranın etiketleri kendi kutusunu gösterir, sayfada aynı kimlik iki kez geçmez
    yan.get_by_label("Yandaki ekran", exact=True).select_option("turbin")
    expect(yan).to_have_attribute("data-ekran", "turbin")
    kopya = "() => { const l = [...document.querySelectorAll('[id]')].map((e) => e.id); return l.filter((x, i) => l.indexOf(x) !== i); }"
    assert sayfa.evaluate(kopya) == []
    # Yandaki ekran ana ekrana alınınca eskisi yana geçer; harita yana açılmaz
    ekrana_git(sayfa, "model", "turbin")
    expect(yan).to_have_attribute("data-ekran", "hidroloji")
    assert "harita" not in yan.locator("select").first.evaluate(
        "e => [...e.options].map((o) => o.value)"
    )
    sayfa.keyboard.press("F6")
    expect(yan).to_have_count(0)
    sayfa.get_by_role("button", name="sekmesini kapat").last.click()
    expect(sekme).to_have_count(3)


def test_calistirma_gecmisi_girdilere_doner(sayfa):
    ornegi_ac(sayfa)

    def kos():  # günlük plan, ekranı açılınca kendiliğinden hesaplanır
        with sayfa.expect_response("**/api/takvim", timeout=60_000):
            ekrana_git(sayfa, "plan", "takvim")

    tesis = "async () => (await import('./ekranlar.js')).tesis().can_orani"
    kos()
    once = sayfa.evaluate(tesis)
    ekrana_git(sayfa, "su", "hidroloji")
    can = sayfa.locator("main").get_by_label("Can suyu, ortalamanın")
    can.fill("30")
    can.press("Tab")
    assert sayfa.evaluate(tesis) == pytest.approx(0.3)
    kos()
    ekrana_git(sayfa, "senaryo", "kosular")
    satir = sayfa.locator("#kosular tbody tr")
    expect(satir).to_have_count(2)
    for k in range(2):
        satir.nth(k).get_by_role("checkbox").check()
    sayfa.get_by_role("button", name="Seçilen ikisini karşılaştır").click()
    expect(sayfa.locator("#kosu-kiyas")).to_contain_text("Farklı girdiler")
    satir.last.get_by_role("button", name="Girdilerine dön").click()
    kadar(sayfa, f"async () => await ({tesis})() === {once}")
    expect(satir).to_have_count(2)  # geçmiş geri alınmaz
    sayfa.keyboard.press("Control+z")
    kadar(sayfa, f"async () => await ({tesis})() === 0.3")
    expect(satir).to_have_count(2)


def test_sablondan_baslanir(sayfa):
    sayfa.get_by_role("button", name="HES Planlayıcı").click()
    sayfa.get_by_role("button", name="Yüksek düşü").click()
    devam = sayfa.get_by_role("button", name="Kaydetmeden devam et")
    if devam.is_visible():
        devam.click()
    expect(sayfa.locator("main").get_by_label("Düşü", exact=True)).to_have_value("420")
    sayfa.get_by_role("button", name="Modeli kur").click()
    expect(sayfa.locator("#durum")).to_contain_text("kuruldu")
    expect(sayfa.locator("#gostergeler")).to_contain_text("25,0 MW")


def test_tasarim_denetimi_bozulan_boruyu_yakalar_ve_duzeltir(sayfa):
    sayfa.get_by_role("button", name="HES Planlayıcı").click()
    sayfa.get_by_role("button", name="Küçük HES").click()
    devam = sayfa.get_by_role("button", name="Kaydetmeden devam et")
    if devam.is_visible():
        devam.click()
    sayfa.get_by_role("button", name="Modeli kur").click()
    expect(sayfa.locator("#durum")).to_contain_text("kuruldu", timeout=30_000)
    ekrana_git(sayfa, "proje", "genel")
    satir = sayfa.locator("#tasarim-denetimi tbody tr")
    expect(satir).to_have_count(7, timeout=20_000)
    expect(sayfa.locator("#tasarim-denetimi tr[data-tamam=true]")).to_have_count(7)
    ekrana_git(sayfa, "model", "suyolu")
    sayfa.get_by_label("Boru çapı").first.fill("1")
    sayfa.keyboard.press("Tab")
    ekrana_git(sayfa, "proje", "genel")
    # 3 MW, 55 m: yaklaşık 6,6 m3/s 1 m boruda 8 m/s'yi geçer
    expect(satir.filter(has_text="Borudaki su hızı")).to_contain_text("Uygun değil")
    sayfa.get_by_role("button", name="Uygunsuzları düzelt").click()
    expect(sayfa.locator("#tasarim-denetimi tr[data-tamam=true]")).to_have_count(7, timeout=20_000)


def test_paylasilan_dosya_suruklenince_acilir(sayfa, tmp_path, monkeypatch):
    monkeypatch.setattr(depo, "klasoru_goster", lambda k: None)
    ornegi_ac(sayfa)
    sayfa.get_by_role("menuitem", name="Dosya").click()
    sayfa.get_by_role("menuitem", name="Projeyi tek dosya olarak paylaş").click()
    sayfa.get_by_role("button", name="Dosyayı yaz").click()
    expect(sayfa.locator("#durum")).to_contain_text("Paylaşılacak dosya yazıldı")
    [yol] = (tmp_path / "p" / depo.PAYLASILAN).iterdir()
    metin = json.dumps(json.loads(yol.read_text(encoding="utf-8")) | {"ad": "Gelen proje"})
    birak = """(metin) => { const d = new DataTransfer(); d.items.add(new File([metin], 'a.hes.json'));
      document.querySelector('main').dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer: d })); }"""
    sayfa.evaluate(birak, metin)
    devam = sayfa.get_by_role("button", name="Kaydetmeden devam et")
    sayfa.wait_for_timeout(300)
    if devam.is_visible():
        devam.click()
    expect(sayfa.locator("#proje-adi")).to_have_value("Gelen proje")


def test_rapor_bolumleri_pdf_ve_excele_yazilir(sayfa, tmp_path, monkeypatch):
    monkeypatch.setattr(depo, "klasoru_goster", lambda k: None)
    ornegi_ac(sayfa)
    ekrana_git(sayfa, "model", "turbin")
    dusu = sayfa.locator("main").get_by_label("Düşü (boru kaybından önce)").input_value()
    sayfa.keyboard.press("Control+p")
    pencere_ = sayfa.locator("dialog")
    for kutu in pencere_.locator("fieldset input").all():
        kutu.uncheck()
    pencere_.get_by_role("button", name="Raporu yaz").click()
    expect(sayfa.locator("#durum")).to_contain_text("en az bir bölüm")
    sayfa.keyboard.press("Control+p")
    for kutu in pencere_.locator("fieldset input").all():
        kutu.uncheck()
    pencere_.get_by_label("Türbin ve jeneratör").check()
    pencere_.get_by_label("Hazırlayan (isteğe bağlı)").fill("Deneme Kişisi")
    pencere_.get_by_role("button", name="Raporu yaz").click()
    expect(sayfa.locator("#durum")).to_contain_text("Rapor yazıldı", timeout=40_000)
    expect(sayfa.locator(".rapor-kap")).to_have_count(0)  # geçici sayfa silinir
    [xlsx], [pdf] = list(tmp_path.rglob("Rapor.xlsx")), list(tmp_path.rglob("Rapor.pdf"))
    assert pdf.read_bytes().startswith(b"%PDF")
    kitap = openpyxl.load_workbook(xlsx)
    satirlar = [r for s in kitap for r in s.iter_rows(values_only=True)]
    [okunan] = [r for r in satirlar if "Düşü (boru kaybından önce)" in r]
    assert float(dusu.replace(",", ".")) in okunan  # metin değil sayı
    assert any("Deneme Kişisi" in r for r in satirlar)
    assert any(s._charts for s in kitap)  # grafikler Excel'in kendi grafiği


def test_grafik_yakinlasir_ve_disa_aktarilir(sayfa, tmp_path, monkeypatch):
    monkeypatch.setattr(depo, "klasoru_goster", lambda k: None)
    ornegi_ac(sayfa)
    ekrana_git(sayfa, "su", "hidroloji")
    grafik = sayfa.locator("main .grafik").filter(has_text="Debi süreklilik eğrisi")
    grafik.scroll_into_view_if_needed()
    eksen = lambda: grafik.locator("svg text").all_text_contents()
    once, k = eksen(), grafik.locator("svg").bounding_box()
    sayfa.mouse.move(k["x"] + k["width"] * 0.4, k["y"] + k["height"] * 0.5)
    sayfa.mouse.down()
    sayfa.mouse.move(k["x"] + k["width"] * 0.6, k["y"] + k["height"] * 0.5, steps=5)
    sayfa.mouse.up()
    expect(grafik.locator("svg")).not_to_contain_text("100")
    assert eksen() != once
    grafik.locator("svg").dblclick()
    expect(grafik.locator("svg text")).to_have_text(once)
    for ad, bas in (
        ("Resim olarak kaydet (PNG)", b"\x89PNG"),
        ("Çizim olarak kaydet (SVG)", b"<svg"),
    ):
        grafik.get_by_role("button", name="Grafik araçları").click()
        sayfa.get_by_role("button", name=ad).click()
        expect(sayfa.locator("#durum")).to_contain_text(f".{ad[-4:-1].lower()}")
        [yol] = tmp_path.rglob(f"*.{ad[-4:-1].lower()}")
        assert yol.read_bytes().startswith(bas)
    svg = yol.read_text(encoding="utf-8")
    assert "var(--" not in svg and "class=" not in svg  # uygulama dışında da aynı görünür
    grafik.get_by_role("button", name="Grafik araçları").click()
    sayfa.get_by_role("button", name="Büyüt").click()
    expect(sayfa.locator("dialog .buyuk-grafik svg")).to_be_visible()
    sayfa.keyboard.press("Escape")
    expect(grafik).to_have_count(1)


def test_sonuc_grafikleri_iki_eksen(sayfa):
    ornegi_ac(sayfa)
    planlar = []
    sayfa.on("response", lambda c: c.url.endswith("/api/takvim") and planlar.append(c))
    ekrana_git(sayfa, "plan", "takvim")
    sayfa.get_by_role("button", name="Hesabı başlat").click()
    ekrana_git(sayfa, "plan", "grafikler")
    satir = sayfa.locator("#cizelge-okuma tbody tr").filter(has_text="Güç (MW)")
    expect(satir).to_have_count(1, timeout=60_000)
    guc = planlar[-1].json()["sonuc"]["santraller"][0]["guc"]
    yaz = lambda x: f"{x:.2f}".replace(".", ",")
    expect(satir.locator("td").nth(2)).to_have_text(yaz(min(guc)))
    expect(satir.locator("td").nth(3)).to_have_text(yaz(sum(guc) / len(guc)))
    expect(satir.locator("td").nth(4)).to_have_text(yaz(max(guc)))
    # Sağ eksende tek birim durur: gelir (bin TL) gelince güç (MW) çıkar
    sayfa.get_by_label("Gelir ekseni", exact=True).select_option("sag")
    expect(sayfa.get_by_label("Güç ekseni")).to_have_value("")
    expect(satir).to_have_count(0)


def test_excelden_aylik_akis_alinir(sayfa, tmp_path):
    kitap = openpyxl.Workbook()
    kitap.active.append(["Ay", "Akış (L/s)"])
    for k in range(12):
        kitap.active.append([f"{k + 1}. ay", 1000 * (k + 1)])
    dosya = tmp_path / "akis.xlsx"
    kitap.save(dosya)
    ornegi_ac(sayfa)
    sayfa.get_by_role("menuitem", name="Dosya").click()
    sayfa.get_by_role("menuitem", name="Excel veya CSV'den veri al").click()
    sayfa.locator("#v-dosya").set_input_files(dosya)
    expect(sayfa.locator(".onizleme tr")).to_have_count(8)
    sayfa.get_by_label("Akış birimi").select_option(label="L/s")
    sayfa.locator("dialog").get_by_role("button", name="Al", exact=True).click()
    akis = "async () => (await import('./ekranlar.js')).tesis().akis_m3s"
    kadar(sayfa, f"async () => (await ({akis})())[11] === 12")
    assert sayfa.evaluate(akis) == pytest.approx(list(range(1, 13)))
    sayfa.keyboard.press("Control+z")
    kadar(sayfa, f"async () => (await ({akis})())[11] !== 12")
    # Eksik ay: dosya kapanmaz, nedeni yazar, model değişmez
    kitap.active.delete_rows(13)
    kitap.save(dosya)
    sayfa.get_by_role("menuitem", name="Dosya").click()
    sayfa.get_by_role("menuitem", name="Excel veya CSV'den veri al").click()
    sayfa.locator("#v-dosya").set_input_files(dosya)
    sayfa.locator("dialog").get_by_role("button", name="Al", exact=True).click()
    expect(sayfa.locator("dialog")).to_contain_text("dosyada 11 sayı var")


def test_verim_egrisi_tablosuna_yapistirilir(sayfa):
    ornegi_ac(sayfa)
    ekrana_git(sayfa, "model", "turbin")
    sayfa.locator("main").get_by_label("Türbin tipi").select_option("ozel")
    kutu = sayfa.get_by_label("1. satır Yük")
    expect(kutu).to_be_visible()  # tablo seçimden sonra yeniden çizilir
    yapistir = """(e, m) => { const d = new DataTransfer(); d.setData('text/plain', m);
      e.dispatchEvent(new ClipboardEvent('paste', { bubbles: true, cancelable: true, clipboardData: d })); }"""
    satir = sayfa.locator(".izgara-tablo tbody tr").count()
    metin = "\n".join(f"{20 + 10 * k}\t{70 + k},5" for k in range(satir + 1))
    kutu.evaluate(yapistir, metin)
    expect(sayfa.locator(".izgara-tablo tbody tr")).to_have_count(satir + 1)
    expect(sayfa.get_by_label(f"{satir + 1}. satır Verim")).to_have_value(f"{70 + satir},5")
    kutu.evaluate(yapistir, "10\tabc")
    expect(sayfa.locator("#durum")).to_contain_text("bir sayı değil")
    expect(kutu).to_have_value("20")


def test_tablo_siralanir_ve_suzulur(sayfa):
    ornegi_ac(sayfa)
    sayfa.evaluate("""() => { const t = document.createElement('div'); t.className = 'tablo';
      t.innerHTML = '<table id=dene><thead><tr><th>Ad</th><th>MWh</th></tr></thead><tbody>' + [['Çay', '1.234'], ['Ada', '95,5'], ['Bor', '-'], ['Dik', '1.200,5'], ['Eğe', '-3'], ['Toplam', '2.527']].map((r) => `<tr><td>${r[0]}</td><td>${r[1]}</td></tr>`).join('') + '</tbody></table>';
      document.querySelector('main').append(t); }""")
    tablo = sayfa.locator("#dene")
    adlar = tablo.locator("tbody tr:visible td:first-child")
    tablo.get_by_role("button", name="MWh").click()
    expect(adlar).to_have_text(["Eğe", "Ada", "Dik", "Çay", "Bor", "Toplam"])
    tablo.get_by_role("button", name="MWh").click()
    expect(adlar).to_have_text(["Çay", "Dik", "Ada", "Eğe", "Bor", "Toplam"])
    tablo.get_by_role("button", name="MWh").click()
    expect(adlar).to_have_text(["Çay", "Ada", "Bor", "Dik", "Eğe", "Toplam"])
    sayfa.get_by_role("button", name="Tablo araçları").last.click()
    sayfa.get_by_role("button", name="Süz", exact=True).click()
    sayfa.get_by_label("Tabloyu süz").last.fill("bor")
    expect(adlar).to_have_text(["Bor"])


def test_model_denetimi_hatayi_bulur_ve_ekranina_goturur(sayfa):
    ornegi_ac(sayfa)
    ekrana_git(sayfa, "proje", "denetci")
    liste = sayfa.locator("#denetim-listesi tbody tr")
    expect(liste.and_(sayfa.locator("[data-derece=hata]"))).to_have_count(0)
    # Başlangıç hacmi gölün alabildiğinden çok: hata, ekranına giden düğmeyle
    ekrana_git(sayfa, "model", "baraj")
    kutu = sayfa.locator("main").get_by_label("Başlangıç hacmi")
    en_cok = float(
        sayfa.locator("main").get_by_label("En çok hacim").input_value().replace(",", ".")
    )
    kutu.fill(str(en_cok * 2).replace(".", ","))
    kutu.press("Tab")
    ekrana_git(sayfa, "proje", "denetci")
    hata = sayfa.locator("#denetim-listesi [data-derece=hata]").first
    expect(hata).to_contain_text("Başlangıç hacmi")
    hata.get_by_role("button", name="Ekrana git").click()
    expect(sayfa.locator("main h1")).to_have_text("Baraj ve göl")


def test_soru_isareti_ve_alisilmis_aralik(sayfa):
    ornegi_ac(sayfa)
    ekrana_git(sayfa, "model", "turbin")
    alan = sayfa.locator("main .alan").filter(has_text="En yüksek verim")
    expect(alan.locator(".aralik")).to_be_empty()
    alan.get_by_role("button", name="?").click()
    expect(alan.get_by_role("note")).to_contain_text("Alışılmış aralık: 75 - 94 %")
    sayfa.keyboard.press("Escape")
    expect(alan.get_by_role("note")).to_have_count(0)
    alan.locator("input").fill("97")
    alan.locator("input").press("Tab")
    # Aralık dışı değer yazılır ama uyarılır; hata gibi hesabı durdurmaz
    expect(alan.locator(".aralik")).to_contain_text("Alışılmış aralığın dışında")
    expect(sayfa.locator("#calistir")).to_be_enabled()


def test_kilavuz_her_ekrani_anlatir_ve_aranir(sayfa):
    ornegi_ac(sayfa)
    assert sayfa.evaluate("async () => (await import('./kilavuz.js')).eksikEkranlar()") == []
    ekrana_git(sayfa, "model", "suyolu")
    sayfa.keyboard.press("F1")
    madde = sayfa.locator("[data-madde=suyolu]")
    expect(madde).to_have_attribute("open", "")
    expect(madde).to_be_in_viewport()
    ara = sayfa.get_by_label("Kılavuzda ara")
    ara.fill("colebrook")
    expect(sayfa.locator(".kilavuz-govde h2").first).to_have_text("Hesap nasıl yapılır?")
    ara.fill("yokboylebirsey")
    expect(sayfa.locator(".kilavuz-govde")).to_contain_text("Sonuç yok")


def test_harita_katmanlari_ve_olcum(sayfa):
    ornegi_ac(sayfa)
    ekrana_git(sayfa, "proje", "harita")
    tuval = sayfa.locator(".harita-kap > canvas")

    def bak():
        """Çizim durulunca resmi verir."""
        son = None
        for _ in range(30):
            sayfa.wait_for_timeout(200)
            yeni = tuval.evaluate("t => t.toDataURL()")
            if yeni == son:
                return yeni
            son = yeni
        raise AssertionError("Harita durulmadı")

    sayfa.wait_for_load_state("networkidle")
    once = bak()
    sayfa.get_by_role("button", name="Katmanlar").click()
    sayfa.get_by_label("Enlem ve boylam ağı").check()
    agli = bak()
    assert agli != once
    sayfa.get_by_label("Enlem ve boylam ağı").uncheck()
    assert bak() == once
    sayfa.get_by_role("button", name="Katmanlar").click()
    olc = sayfa.get_by_role("button", name="Ölç", exact=True)
    olc.click()
    tuval.click(position={"x": 100, "y": 200})
    tuval.click(position={"x": 300, "y": 200})
    assert bak() != once
    olc.click()
    assert bak() == once


def test_esyukselti_dogru_yerden_gecer(sayfa):
    # Düzlem z = 10 x: 100 m eğrisi x = 10'dan, 200 m x = 20'den düşey geçer; beşincisi (500 m) kalındır
    r = sayfa.evaluate(
        """async () => { const { esyukselti } = await import('./katman.js'), n = 61, z = new Float32Array(n * n);
          for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) z[y * n + x] = 10 * x + 0.001;
          return esyukselti(z, n, 100); }"""
    )
    assert {round(x) for x in r["ince"][::2]} == {10, 20, 30, 40, 60}
    assert {round(x) for x in r["kalin"][::2]} == {50}


def test_senaryolar_grafikte_kiyaslanir(sayfa):
    senaryo_kopyala(sayfa, "Düşük verim")
    verim_yaz(sayfa, "70")
    ekrana_git(sayfa, "senaryo", "senaryolar")
    expect(sayfa.locator("main")).to_contain_text("Sonuçları burada yan yana görünür")
    sayfa.get_by_role("button", name="Seçilenleri çöz").click()
    expect(sayfa.locator("footer")).to_contain_text("2 senaryo çözüldü", timeout=60_000)
    ekrana_git(sayfa, "senaryo", "kiyas")
    grafik = sayfa.locator("#kiyas-grafik")
    expect(grafik.locator("svg polyline")).to_have_count(2)
    grafik.get_by_label("Yalnız farkı çiz").check()
    expect(grafik.locator("svg polyline")).to_have_count(1)
    grafik.get_by_label("Çizilen seri").select_option("birikim")
    expect(grafik.locator(".baslik").first).to_contain_text("Birikimli gelir")


def veri_al(p, dosya, hedef):
    p.get_by_role("menuitem", name="Dosya").click()
    p.get_by_role("menuitem", name="Excel veya CSV'den veri al").click()
    p.locator("#v-hedef").select_option(hedef)
    p.locator("#v-dosya").set_input_files(dosya)
    expect(p.locator(".onizleme tr").first).to_be_visible()
    p.locator("dialog").get_by_role("button", name="Al", exact=True).click()


SERILER = """async () => { const p = (await import('./uygulama.js')).ortak.proje();
  return [p.fiyat_tl_mwh, ...p.santraller.flatMap((s) => [s.giris_m3s, s.can_suyu_m3s]), p.seri_kaynagi]; }"""


@pytest.mark.parametrize("adim", [48, 12])
def test_tek_sutun_alinca_obur_seriler_onaysiz_degismez(sayfa, tmp_path, adim):
    ornegi_ac(sayfa)
    once = sayfa.evaluate(SERILER)
    n = len(once[0])
    assert n != adim
    dosya = tmp_path / "fiyat.csv"
    dosya.write_text("Fiyat (TL/MWh)\n" + "\n".join(str(1000 + k) for k in range(adim)))
    veri_al(sayfa, dosya, "saatlik")
    pencere_ = sayfa.locator("dialog")
    expect(pencere_).to_contain_text("Dosyanın dönemi modelden farklı")
    expect(pencere_).to_contain_text("gelen su")
    pencere_.get_by_role("button", name="Vazgeç").click()
    assert sayfa.evaluate(SERILER) == once
    veri_al(sayfa, dosya, "saatlik")
    pencere_.get_by_role("button", name="Dönemi değiştir").click()
    kadar(sayfa, f"async () => (await ({SERILER})())[0].length === {adim}")
    sonra = sayfa.evaluate(SERILER)
    assert sonra[0] == [1000 + k for k in range(adim)]
    for a, b in zip(once[1:-1], sonra[1:-1], strict=True):
        assert b == (a + [a[-1]] * adim)[:adim] if adim > n else b == a[:adim]


def test_gunluk_olcumde_tekrar_ve_olmayan_gun_reddedilir(sayfa, tmp_path):
    ornegi_ac(sayfa)
    akis = "async () => (await import('./ekranlar.js')).tesis().akis_m3s"
    once = sayfa.evaluate(akis)
    gunler = [date(2025, 1, 1) + timedelta(days=k) for k in range(365)]
    dosya, bas = tmp_path / "gunluk.csv", "Tarih;Debi (m³/s)\n"
    tekrar = [f"2025-{ay:02d}-01;5" for ay in range(1, 13) for _ in range(31)]
    duzgun = [f"{g.isoformat()};{g.month}" for g in gunler]
    hata = sayfa.locator("dialog .hata")
    for satirlar, beklenen in (
        (tekrar, "iki kez"),
        ([*duzgun[:59], "2025-02-30;2", *duzgun[59:]], "okunamadı"),
    ):
        dosya.write_text(bas + "\n".join(satirlar), encoding="utf-8")
        veri_al(sayfa, dosya, "gunluk")
        expect(hata).to_contain_text(beklenen)
        sayfa.keyboard.press("Escape")
    assert sayfa.evaluate(akis) == once
    dosya.write_text(bas + "\n".join(duzgun), encoding="utf-8")
    veri_al(sayfa, dosya, "gunluk")
    kadar(sayfa, f"async () => (await ({akis})())[11] === 12")
    assert sayfa.evaluate(akis) == pytest.approx(list(range(1, 13)))
    expect(sayfa.locator("#durum")).to_contain_text("eksik gün yok")
    egri = sayfa.evaluate("async () => (await import('./ekranlar.js')).tesis().sureklilik_m3s")
    assert egri[0] == 12 and egri[100] == 1 and egri == sorted(egri, reverse=True)
    # 1 Ağustos-31 Aralık 153 gün: akışın 8 ve üstünde olduğu sürenin payı
    assert sum(q >= 8 for q in egri) == pytest.approx(100 * 153 / 365, abs=1)


def test_suren_hesap_basladigi_santral_ve_senaryoya_yazilir(sayfa):
    ornegi_ac(sayfa)
    adlar = """async () => { const u = (await import('./uygulama.js')).ortak, p = u.proje();
      return [p.santraller[u.secili()].ad, p.senaryolar.find((s) => s.id === p.senaryo).ad]; }"""
    santral, ilk = sayfa.evaluate(adlar)
    senaryo_kopyala(sayfa, "İkinci")
    ikinci = sayfa.evaluate(adlar)[1]
    assert ikinci != ilk
    bekleyen = []
    sayfa.route("**/api/takvim", lambda yol: bekleyen.append(yol))
    ekrana_git(sayfa, "plan", "takvim")  # hesap ekran açılınca başlar
    for _ in range(100):
        if bekleyen:
            break
        sayfa.wait_for_timeout(50)
    sayfa.evaluate(
        """async () => { const u = (await import('./uygulama.js')).ortak, p = u.proje();
        u.senaryoyaGec(p.senaryolar.find((s) => s.id !== p.senaryo).id); }"""
    )
    assert sayfa.evaluate(adlar)[1] == ilk
    bekleyen[0].continue_()
    kosu = "async () => (await import('./uygulama.js')).ortak.proje().kosular ?? []"
    kadar(sayfa, f"async () => (await ({kosu})()).length === 1")
    [k] = sayfa.evaluate(kosu)
    assert (k["santral"], k["senaryo"]) == (santral, ikinci)


def test_farkli_donemlerin_orani_yazilmaz(sayfa):
    ornegi_ac(sayfa)
    # 1 MW sabit üretim: 24 saatte 24 MWh, 7 günde 168 MWh. Günlük üretim aynıdır.
    sayfa.evaluate("""async () => { const p = (await import('./uygulama.js')).ortak.proje();
      const k = (id, gun, gunu, enerji, tur = 'takvim') => ({ id, zaman: `2026-01-0${id}T10:00:00Z`, tur, santral: 'A', senaryo: 'S', sure_s: 1, not: '',
        gun, donem: tur === 'takvim' ? { baslangic: `2026-01-${gunu}T00:00`, saat: 24 * gun } : { yillik: true }, olcu: { enerji_mwh: enerji } });
      p.kosular = [k('1', 1, '01', 24), k('2', 7, '01', 168), k('3', 1, '05', 30), k('4', 1, '01', 36), k('5', 0, '', 8760, 'fizibilite')]; }""")
    ekrana_git(sayfa, "senaryo", "kosular")
    satir = sayfa.locator("#kosular tbody tr")  # yeniden eskiye: 5 4 3 2 1
    for no, uyari in ((2, "uzunluğu"), (3, "başlangıçları"), (4, None), (5, "uzunluğu")):
        for k in range(5):
            satir.nth(k).get_by_role("checkbox").set_checked(5 - k in (1, no))
        sayfa.get_by_role("button", name="Seçilen ikisini karşılaştır").click()
        kutu = sayfa.locator("#kosu-kiyas")
        uretim = kutu.locator("tr").filter(has_text="Üretim (MWh)").locator("td")
        if uyari:
            expect(kutu).to_contain_text(uyari)
            expect(uretim.nth(4)).to_have_text("–")
            gunluk = kutu.locator("tr").filter(has_text="günlük ortalama").locator("td")
            expect(gunluk.nth(1)).to_have_text("24,0")
            expect(gunluk.nth(2)).to_have_text("30,0" if no == 3 else "24,0")
        else:
            expect(uretim.nth(3)).to_have_text("+12")
            expect(uretim.nth(4)).to_have_text("%50,0")


def test_rapor_hazirlanirken_girdi_degisirse_dosya_yazilmaz(sayfa, tmp_path, monkeypatch):
    monkeypatch.setattr(depo, "klasoru_goster", lambda k: None)
    ornegi_ac(sayfa)
    sayfa.keyboard.press("Control+p")
    pencere_ = sayfa.locator("dialog")
    for kutu in pencere_.locator("fieldset input").all():
        kutu.uncheck()
    pencere_.get_by_label("Türbin ve jeneratör").check()
    pencere_.get_by_role("button", name="Raporu yaz").click()
    sayfa.locator(".rapor-kap").wait_for(state="attached")
    sayfa.evaluate("""async () => { const u = (await import('./uygulama.js')).ortak;
      u.degistir(() => { u.proje().santraller[0].santral.turbin_maks_m3s *= 2; }); }""")
    expect(sayfa.locator("#durum")).to_contain_text("Rapor yazılmadı", timeout=60_000)
    assert not list(tmp_path.rglob("Rapor.*"))


def test_birim_secimi_yalniz_gosterimi_degistirir(sayfa):
    ornegi_ac(sayfa)
    model = """async () => { const p = (await import('./uygulama.js')).ortak.proje();
      return JSON.stringify([p.santraller, p.fiyat_tl_mwh, p.tesisler?.[0]?.baraj, p.tesisler?.[0]?.akis_m3s]); }"""
    ekrana_git(sayfa, "ekonomi", "fizibilite")
    npv = lambda: sayfa.locator("main .olculer div").filter(has_text="NPV").first.locator("b")
    expect(npv()).to_be_visible(timeout=40_000)
    sayi = lambda m: float(m.replace(".", "").replace(",", "."))
    ekrana_git(sayfa, "model", "turbin")
    kutu = sayfa.locator("main").get_by_label("En büyük türbin debisi")
    m3s, girdi = sayi(kutu.input_value()), sayfa.evaluate(model)
    guc = sayfa.locator("main .olculer div").filter(has_text="Hesaplanan en büyük güç").locator("b")
    mw = sayi(guc.inner_text())
    ekrana_git(sayfa, "ekonomi", "fizibilite")
    mn_tl = sayi(npv().inner_text())
    kur = sayi(sayfa.locator("main").get_by_label("Dolar kuru").input_value())

    sayfa.get_by_role("menuitem", name="Görünüm").click()
    sayfa.get_by_role("menuitem", name="Birimler").click()
    for ad, deger in (("Debi", "ls"), ("Güç", "kw"), ("Para", "usd")):
        sayfa.locator("dialog").get_by_label(ad, exact=True).select_option(deger)
    sayfa.get_by_role("button", name="Uygula").click()
    kutu_npv = sayfa.locator("main .olculer div").filter(has_text="NPV").first
    expect(kutu_npv).to_contain_text("milyon USD")
    assert sayi(npv().inner_text()) == pytest.approx(mn_tl / kur, abs=0.51 / kur + 0.006)
    assert sayi(sayfa.locator("main").get_by_label("Dolar kuru").input_value()) == kur
    ekrana_git(sayfa, "model", "turbin")
    assert sayi(guc.inner_text()) == pytest.approx(1000 * mw, abs=51)
    assert sayi(kutu.input_value()) == pytest.approx(1000 * m3s, rel=1e-5)
    assert sayfa.evaluate(model) == girdi  # birim değişince model değişmez
    # L/s yazılan debi modele m³/s olarak geçer
    kutu.fill("25000")
    kutu.press("Tab")
    debi = "async () => (await import('./uygulama.js')).ortak.proje().santraller[0].santral.turbin_maks_m3s"
    kadar(sayfa, f"async () => await ({debi})() === 25")


def test_ingilizce_gorunum_ve_donus(sayfa):
    ornegi_ac(sayfa)
    ekrana_git(sayfa, "model", "turbin")
    baslik_ = sayfa.locator("main h1, main h2").first
    kutu = sayfa.locator("main").get_by_label("En büyük türbin debisi")
    once, deger = baslik_.inner_text(), kutu.input_value()

    def dil(menu, ad, etiket, deger_, uygula):
        sayfa.get_by_role("menuitem", name=menu, exact=True).click()
        sayfa.get_by_role("menuitem", name=ad).click()
        sayfa.locator("dialog").get_by_label(etiket, exact=True).select_option(deger_)
        sayfa.locator("dialog").get_by_role("button", name=uygula).click()

    dil("Görünüm", "Birimler ve dil", "Dil", "en", "Uygula")
    expect(sayfa.get_by_role("menuitem", name="File", exact=True)).to_be_visible()
    expect(sayfa.locator("main").get_by_label("Maximum turbine discharge")).to_have_value(deger)
    expect(baslik_).to_have_text("Turbine and generator")
    dil("View", "Units and language", "Language", "tr", "Apply")
    expect(sayfa.get_by_role("menuitem", name="Dosya", exact=True)).to_be_visible()
    expect(baslik_).to_have_text(once)
    dil("Görünüm", "Birimler ve dil", "Dil", "en", "Uygula")
    # Dil, tercih dosyaya yazıldıktan sonra değişir; hemen yenilemek yazma isteğini keser
    expect(sayfa.get_by_role("menuitem", name="File", exact=True)).to_be_visible()
    sayfa.reload()
    sayfa.wait_for_selector("body[data-hazir]")
    expect(
        sayfa.get_by_role("menuitem", name="File", exact=True)
    ).to_be_visible()  # tercih saklanır


def test_cizimlerde_bozuk_yazi_yok(sayfa):
    """İç içe dizi veya koşul, sayfaya "[object …]", "false" veya "undefined" diye yazılmaz."""
    ornegi_ac(sayfa)
    for grup, ekran in (("model", "baraj"), ("model", "suyolu"), ("model", "turbin")):
        ekrana_git(sayfa, grup, ekran)
        expect(sayfa.locator("main svg").first).to_be_visible()
        metin = sayfa.locator("body").evaluate("(e) => e.textContent")
        assert "[object" not in metin and "undefined" not in metin
        yazilar = sayfa.locator("svg.kesit").evaluate_all(
            "(l) => l.flatMap((s) => [...s.childNodes].filter((n) => n.nodeType === 3).map((n) => n.data))"
        )
        assert yazilar == []


@pytest.mark.parametrize(
    ("ilk", "dakika", "beklenen"),
    [("2031-03-02 00:00", 60, "Başlangıç"), ("2026-01-01 00:00", 30, "Adım")],
)
def test_ayni_uzunlukta_farkli_baslangic_veya_adim_onay_ister(
    sayfa, tmp_path, ilk, dakika, beklenen
):
    ornegi_ac(sayfa)
    donem = """async () => { const p = (await import('./uygulama.js')).ortak.proje();
      return [p.baslangic, p.adim_saat]; }"""
    once, onceki = sayfa.evaluate(SERILER), sayfa.evaluate(donem)
    assert onceki[1] == 1
    n, bas = len(once[0]), datetime.fromisoformat(ilk)
    dosya = tmp_path / "fiyat.csv"
    dosya.write_text(
        "Zaman;Fiyat (TL/MWh)\n"
        + "\n".join(
            f"{bas + timedelta(minutes=dakika * k):%Y-%m-%d %H:%M};{1000 + k}" for k in range(n)
        )
    )
    veri_al(sayfa, dosya, "saatlik")
    pencere_ = sayfa.locator("dialog")
    expect(pencere_).to_contain_text(beklenen)
    pencere_.get_by_role("button", name="Vazgeç").click()
    assert sayfa.evaluate(SERILER) == once and sayfa.evaluate(donem) == onceki
    veri_al(sayfa, dosya, "saatlik")
    pencere_.get_by_role("button", name="Dönemi değiştir").click()
    kadar(sayfa, f"async () => (await ({SERILER})())[0][0] === 1000")
    sonra = sayfa.evaluate(SERILER)
    assert sonra[1:-1] == once[1:-1]
    assert sayfa.evaluate(donem) == [f"{bas:%Y-%m-%dT%H:%M}+03:00", dakika / 60]


def test_sirada_bekleyen_hesap_kendi_girdisiyle_kaydedilir(sayfa):
    ornegi_ac(sayfa)
    senaryo_kopyala(sayfa, "Bekleyen")
    fiyat = "async () => (await import('./uygulama.js')).ortak.proje().fiyat_tl_mwh[0]"
    eski = sayfa.evaluate(fiyat)
    istekler = []
    sayfa.route("**/api/calistir", lambda yol: istekler.append(yol))
    sayfa.evaluate(
        """async () => { const u = (await import('./uygulama.js')).ortak;
        u.topluCoz(u.proje().senaryolar.toSorted((a, b) => (a.ad === 'Bekleyen') - (b.ad === 'Bekleyen'))); }"""
    )

    def bekle(adet):
        for _ in range(200):
            if len(istekler) >= adet:
                return
            sayfa.wait_for_timeout(50)
        raise AssertionError("istek gelmedi")

    bekle(1)
    sayfa.evaluate("""async () => { const u = (await import('./uygulama.js')).ortak;
      u.degistir(() => { u.proje().fiyat_tl_mwh = u.proje().fiyat_tl_mwh.map((x) => x + 5000); }); }""")
    istekler[0].continue_()
    bekle(2)
    gonderilen = istekler[1].request.post_data_json["proje"]["fiyat_tl_mwh"][0]
    istekler[1].continue_()
    kadar(
        sayfa,
        "async () => (await import('./uygulama.js')).ortak.proje().kosular?.length === 2",
    )
    assert sayfa.evaluate(fiyat) == eski + 5000 and gonderilen == eski
    ekrana_git(sayfa, "senaryo", "kosular")
    satir = sayfa.locator("#kosular tbody tr").filter(has_text="Bekleyen")
    satir.get_by_role("button", name="Girdilerine dön").click()
    kadar(sayfa, f"async () => (await ({fiyat})()) === {eski}")


def test_ayni_gunun_farkli_saati_ayri_donemdir(sayfa):
    ornegi_ac(sayfa)
    fark = """async ([a, b]) => { const k = (t) => ({ tur: 'calistir', donem: { baslangic: t, saat: 24 } });
      return (await import('./kosular.js')).donemFarki(k(a), k(b)); }"""
    for a, b, ayni in (
        ("2026-01-01T00:00+03:00", "2026-01-01T12:00+03:00", False),
        ("2026-01-01T00:00+03:00", "2026-01-01T00:00Z", False),
        ("2026-01-01T00:00+03:00", "2025-12-31T21:00Z", True),
        ("2026-01-01", "2026-01-01T00:00:00+03:00", True),
    ):
        assert (sayfa.evaluate(fark, [a, b]) == "") is ayni, (a, b)


def test_yerel_akis_sifirken_depolu_veya_bagli_santral_uretebilir(sayfa):
    ornegi_ac(sayfa)
    # Yerel akış sıfır; göldeki kullanılabilir su, üst santral ve ikisinin de olmadığı durum
    bulgu = """async ([dolu, bagli]) => { const u = (await import('./uygulama.js')).ortak, p = u.proje();
      const { denetle } = await import('./denetci.js'), { tesis } = await import('./ekranlar.js');
      p.santraller.length = 1;
      if (bagli) p.santraller.push({ ...structuredClone(p.santraller[0]), ad: 'Alt', ulasim_saat: 1, gecmis_birakilan_m3s: 0 });
      const i = p.santraller.length - 1, r = p.santraller[i].rezervuar;
      r.min_hm3 = 1; r.maks_hm3 = 10; r.baslangic_hm3 = dolu ? 6 : 1;
      tesis(i).akis_m3s = Array(12).fill(0);
      return (await denetle()).filter((x) => x.santral === i && x.ekran === 'hidroloji' && /elen su sıfır/.test(x.metin)).map((x) => x.derece); }"""
    assert sayfa.evaluate(bulgu, [False, False]) == ["hata"]
    assert sayfa.evaluate(bulgu, [True, False]) == ["uyari"]
    assert sayfa.evaluate(bulgu, [False, True]) == ["uyari"]


def test_santrale_gidip_donmek_raporu_durdurur(sayfa):
    ornegi_ac(sayfa)
    no = """async () => { const u = (await import('./uygulama.js')).ortak, a = u.baglamNo(), i = u.secili();
      u.santralSec(i); return [a, u.baglamNo()]; }"""
    once, sonra = sayfa.evaluate(no)
    assert once != sonra


def test_elle_kontrol_formulu_her_birimde_tutar(sayfa):
    """Ekranda yazan çarpma elle yapılır; sonuç hem ana birimde hem seçili birimde tutmalıdır."""
    saatlik_coz(sayfa)
    kutu = sayfa.locator("section").filter(has_text="Seçili saati elle kontrol edin")
    once = kutu.locator("div", has_text=re.compile("^Güç:")).first.inner_text()
    sayfa.evaluate(
        """async () => { const u = (await import('./uygulama.js')).ortak;
        for (const [k, v] of [['guc', 'kw'], ['para', 'usd'], ['hacim', 'binm3'], ['debi', 'ls']]) await u.tercihYaz(k, v);
        await u.ciz(); }"""
    )
    kur = sayfa.evaluate("async () => (await import('./olcu.js')).carpani('TL')")

    def satir(ad):
        metin = kutu.locator("div", has_text=re.compile(f"^{ad}:")).first.inner_text()
        return metin, [
            float(x.replace(".", "").replace(",", "."))
            for x in re.findall(r"\d[\d.]*(?:,\d+)?", metin.replace("0,0036", "").split(":", 1)[1])
        ]

    metin, (g, q, dusu, verim, bin_, mw, kw, *_) = satir("Güç")
    assert metin.startswith(once.split("=")[0]) and "MW (" in metin and "kW)" in metin
    assert (g, bin_) == (9.81, 1000)
    assert g * q * dusu * verim / bin_ == pytest.approx(mw, abs=0.05)
    assert kw == pytest.approx(1000 * mw, abs=5.1)
    metin, (mw, saat, fiyat, *_, tl, usd) = satir("Gelir")
    assert "TL/MWh" in metin and "USD)" in metin
    assert mw * saat * fiyat == pytest.approx(tl, abs=0.006 * fiyat + 1)
    assert usd == pytest.approx(tl * kur, abs=0.51)
    metin, (ilk, saat, giren, turbin, savak, *_, hm3, bin_m3) = satir("Hacim")
    can = _[0] if _ else 0
    assert ilk + 0.0036 * saat * (giren - turbin - savak - can) == pytest.approx(hm3, abs=2e-4)
    assert bin_m3 == pytest.approx(1000 * hm3, abs=0.06)


def test_turbin_secimi_ekrani(sayfa):
    ornegi_ac(sayfa)
    ekrana_git(sayfa, "model", "turbinsecim")
    satir = sayfa.locator("#turbin-secenekleri tbody tr")
    expect(satir.first).to_be_visible()
    expect(sayfa.locator("#turbin-secenekleri")).to_contain_text("Önerilen")
    expect(sayfa.get_by_role("img", name="Türbin tiplerinin çalışma alanı")).to_be_visible()
    sayfa.locator("[data-secenek=francis-4]").get_by_role("button", name="Seç").click()
    expect(sayfa.locator("[data-secenek=francis-4]")).to_contain_text("Şimdiki")
    makine = (
        "async () => (await import('./uygulama.js')).ortak.proje().santraller[0].santral.makine"
    )
    m = sayfa.evaluate(makine)
    assert (m["turbin_tipi"], m["unite_sayisi"]) == ("francis", 4)
    expect(sayfa.get_by_role("img", name="Verim tepesi")).to_be_visible()
    sayfa.get_by_label("Planlarda verim düşüye göre de değişsin").check()
    kadar(sayfa, f"async () => (await ({makine})()).dusuye_gore_verim === true")
    with sayfa.expect_response("**/api/takvim", timeout=60_000) as yanit:
        ekrana_git(sayfa, "plan", "takvim")
    assert yanit.value.ok


def test_olculmus_taskin_ve_kapakli_savak(sayfa, tmp_path):
    ornegi_ac(sayfa)
    dosya = tmp_path / "pik.csv"
    pik = [84, 132, 61, 210, 95, 120, 73, 158, 102, 88, 176, 140]
    dosya.write_text(
        "Yıl;En büyük debi (m³/s)\n" + "\n".join(f"{2010 + i};{q}" for i, q in enumerate(pik)),
        encoding="utf-8",
    )
    ekrana_git(sayfa, "model", "taskin")
    veri_al(sayfa, dosya, "taskin")
    tablo = sayfa.locator("#taskin-dagilimlari")
    expect(tablo).to_be_visible()
    # Gumbel elle: ortalama 119,92, sapma 44,80; Q100 = 119,92 + 3,1367 x 44,80 = 260
    s = np.std(pik, ddof=1)
    beklenen = np.mean(pik) + 3.1367 * s
    gumbel = tablo.locator("tr").filter(has_text="Gumbel").locator("td").nth(2)
    assert float(gumbel.inner_text().replace(".", "").replace(",", ".")) == pytest.approx(
        beklenen, abs=0.6
    )
    expect(tablo).to_contain_text("Kullanılan")
    expect(sayfa.locator("main")).to_contain_text("Kayıt 12 yıl")
    sayfa.locator("main").get_by_label("Savak tipi").select_option(label="Kapaklı")
    expect(sayfa.locator("main").get_by_label("Kapak yüksekliği")).to_have_value("6")
    sayfa.locator("main").get_by_label("Açılmayan kapak").select_option(label="Biri arızalı")
    # 20 m x 2/3, izin verilen 3 m: 2 x 13,33 x 9^1,5 = 720 m3/s
    expect(sayfa.locator("main .olculer").first).to_contain_text("720")
    sayfa.locator("main").get_by_label("Hesapta kullanılan taşkın").select_option(label="Yağıştan")
    expect(sayfa.locator("main .olculer").first).to_contain_text("24 saatlik yağış")


def test_taskin_sonucu_yapisal_guvenlik_onayi_vermez(sayfa):
    ornegi_ac(sayfa)
    ekrana_git(sayfa, "model", "taskin")
    ana, kart = sayfa.locator("main"), sayfa.locator("main .karar")
    for tepe, hava, baslik in (
        ("50", "1", "hava payı yeterli"),
        ("50", "49,9", "hava payı yetmez"),
        ("0,1", "0", "barajın üstünden aşar"),
    ):
        for ad, x in (("En az hava payı", "0"), ("Dolu göl ile baraj tepesi", tepe)):
            ana.get_by_label(ad).fill(x)
            ana.get_by_label(ad).press("Tab")
        ana.get_by_label("En az hava payı").fill(hava)
        ana.get_by_label("En az hava payı").press("Tab")
        expect(kart.locator("h2")).to_contain_text(baslik)
        expect(kart).to_contain_text("yapısal güvenliği bu sonuca girmez")
        assert "dayanır" not in ana.inner_text().lower()


def test_fiyat_riski_ekrani(sayfa):
    ornegi_ac(sayfa)
    ekrana_git(sayfa, "plan", "fiyatriski")
    expect(sayfa.locator("main")).to_contain_text("Önce fiyat geçmişi gerekir")
    sayfa.evaluate(
        """async () => { const u = (await import("./uygulama.js")).ortak, r = await u.istek("ptf_ornek");
        u.degistir(() => { u.proje().ptf = r; }); await u.ciz(); }"""
    )
    sayfa.locator("main").get_by_role("button", name="Hesapla", exact=True).click()
    tablo = sayfa.locator("#fiyat-riski")
    expect(tablo).to_be_visible(timeout=150_000)  # yedi günlük plan sekiz kez çözülür
    expect(tablo).to_contain_text("Sağlam")
    expect(sayfa.locator("main")).to_contain_text("Fiyat geçmişi uydurma")
    # Girdi değişince eski sonuç gösterilmez
    sayfa.evaluate(
        """async () => { const u = (await import("./uygulama.js")).ortak;
        u.degistir(() => { u.proje().santraller[0].santral.turbin_maks_m3s *= 0.9; }); await u.ciz(); }"""
    )
    expect(tablo).to_have_count(0)


def test_mevsim_tahmini_ekrani(sayfa):
    """Tahmin, modelin normaline oranla projenin aylık akışına taşınır."""
    ornegi_ac(sayfa)
    aylar = [
        {"ilk": f"2027-{a:02d}-01", "son": f"2027-{a:02d}-30", "normal_m3s": 100, "p10_m3s": 40}
        | {"p50_m3s": 60, "p90_m3s": 120, "beceri": b, "kapsama": 0.8, "yil": 28}
        for a, b in ((1, 0.5), (3, 0.2), (5, 0.0))
    ]
    yanit = {"bugun": "2026-12-31", "son_30_gun_m3s": 50, "son_30_gun_orani": 0.5, "aylar": aylar}
    yanit |= {"ortalama_m3s": 90, "hucre": None, "kayit_ilk": "1997-01-01"}
    istekler = []

    def cevap(yol):
        istekler.append(yol.request.post_data_json)
        yol.fulfill(json=yanit)

    sayfa.route("**/api/mevsim_tahmini", cevap)
    ekrana_git(sayfa, "su", "mevsim")
    expect(sayfa.locator("main")).to_contain_text("Önce santralin yeri gerekli")
    sayfa.evaluate(
        """async () => { const u = (await import("./uygulama.js")).ortak, e = await import("./ekranlar.js");
        u.degistir(() => { const t = e.tesis(); t.konum = { enlem: 38.7, boylam: 39.9 }; t.akis_m3s = Array(12).fill(20); });
        await u.ciz(); }"""
    )
    sayfa.locator("main").get_by_role("button", name="Tahmini al").click()
    satir = sayfa.locator("#mevsim-tablo tbody tr")
    expect(satir).to_have_count(3)
    # Projenin normali 20 m3/s: 20 x 60 / 100 = 12, aralık 8-24; 30 günde 12 x 2,592 = 31,1 hm3
    hucre = satir.first.locator("td").all_inner_texts()
    assert hucre[1:7] == ["20,0", "8,00", "12,0", "24,0", "%60", "31,1"]
    assert [satir.nth(k).locator("td").last.inner_text() for k in range(3)] == [
        "İyi",
        "Orta",
        "Yok, normal kullanıldı",
    ]
    assert istekler[0]["enlem"] == 38.7 and istekler[0]["beklenen_m3s"] == 20
    # GloFAS kuru gösterirse: proje akışlıysa oran tanımsız, proje de kuruysa su sıfır
    aylar[0] |= {"normal_m3s": 0, "p10_m3s": 0, "p50_m3s": 0, "p90_m3s": 0, "beceri": 0}
    yanit["son_30_gun_orani"] = None
    for akis, beklenen in ((20, ["20,0", *["–"] * 5]), (0, ["0", "0", "0", "0", "–", "0,0"])):
        sayfa.evaluate(
            """async (q) => { const u = (await import("./uygulama.js")).ortak, e = await import("./ekranlar.js");
            u.degistir(() => { e.tesis().akis_m3s = Array(12).fill(q); }); await u.ciz(); }""",
            akis,
        )
        sayfa.locator("main").get_by_role("button", name="Tahmini yenile").click()
        expect(satir.first.locator("td").nth(1)).to_have_text(beklenen[0])
        expect(satir.first.locator("td").nth(3)).to_have_text(beklenen[2])
        assert satir.first.locator("td").all_inner_texts()[1:7] == beklenen
        ana = sayfa.locator("main")
        expect(ana).to_contain_text("Hesaplanamadı: bu mevsimde akarsu kuru")
        expect(ana.get_by_text("O dönemlerin tahmini hesaplanamadı")).to_have_count(int(akis > 0))
        for kotu in ("NaN", "Infinity", "∞", "undefined"):
            assert kotu not in ana.inner_html()


def sahte_saatlik_hava(gun):
    """`gun` gününün 06:00'sında 12 mm yağan 15 gün."""
    saatler = [
        datetime.fromisoformat(f"{gun}T00:00") + timedelta(hours=i - 168) for i in range(360)
    ]
    zaman = [z.isoformat(timespec="minutes") for z in saatler]
    yagis = [12.0 if z == f"{gun}T06:00" else 0.0 for z in zaman]
    return {"zaman": zaman, "yagis_mm": yagis, "sicaklik": [9.0] * 360}


def test_yer_belliyse_haftalik_saatlik_yagis_kendiliginden_gelir(sayfa, monkeypatch):
    def yok(i):
        raise SenaryoHatasi("bağlantı yok")

    bugun, istekler = isletme.bugun(), []

    def saatlik(i):
        istekler.append(i)
        return sahte_saatlik_hava(bugun)

    for ad, f in (("hava", yok), ("nehir", yok), ("yagmur_kar", yok), ("hava_saatlik", saatlik)):
        monkeypatch.setitem(sunucu_modulu.ISLEMLER, ad, f)
    sayfa.evaluate(
        """async () => { const u = (await import("./uygulama.js")).ortak;
        u.acilis().otomatik_hava = true;
        u.degistir((p) => { p.tesisler[0].konum = { enlem: 38.5, boylam: 35 }; }); await u.ciz(); }"""
    )
    ekrana_git(sayfa, "su", "yagmur")
    main = sayfa.locator("main")
    satir = main.locator("#yagis-gunler tr.secili")
    expect(satir).to_contain_text("06:00 (12,0 mm)")
    expect(main.locator("#yagis-gunler tbody tr")).to_have_count(
        10
    )  # iki eski gün, bugün, yedi gün
    expect(main.locator("#gecikme-adim li")).to_have_count(4)
    assert len(istekler) == 1  # günde bir kez istenir
    main.locator("#yagis-hafta > summary").click()  # kart kapanır ve kapalı kalır
    expect(main.locator("#yagis-gunler")).to_be_hidden()
    ekrana_git(sayfa, "su", "hidroloji")
    ekrana_git(sayfa, "su", "yagmur")
    expect(main.locator("#yagis-gunler")).to_be_hidden()


def test_savak_kapasitesi_anlatilir_ve_plana_yazilir(sayfa):
    ekrana_git(sayfa, "model", "taskin")
    kart = sayfa.locator("#savak-karti")
    # C 2, genişlik 20 m, izin verilen 4 - 1 = 3 m: 2 x 20 x 3^1,5 = 207,8 m3/s
    expect(kart.locator(".olculer")).to_contain_text("208")
    expect(kart.locator("#savak-tablo tbody tr").first).to_contain_text("0")
    kart.get_by_role("button", name="Bu kapasiteyi planda kullan").click()
    expect(kart).to_contain_text("Üretim planında kullanılan sınır: 208")


def test_piyasa_dun_bugun_yarin(sayfa):
    bugun = datetime.now(epias.TR).date()
    gun = {d: (bugun + timedelta(days=d)).isoformat() for d in (-1, 0, 1)}
    epias._yaz(
        {"ptf": {gun[-1]: [1000.0] * 24, gun[0]: [2000.0] * 24, gun[1]: [3000.0] * 23 + [3500.0]}}
    )
    ekrana_git(sayfa, "piyasa", "piyasa")
    kart = sayfa.locator("#ptf-gunler")
    kart.locator("summary").first.click()
    expect(kart).to_contain_text("Yarın açıklandı")
    kart.locator("summary", has_text="Saat saat tablo").click()
    son = kart.locator("#ptf-gun-tablo tbody tr").last
    expect(son).to_have_text("23:001.0002.0003.500")
    kart.get_by_role("button", name="Dün", exact=True).click()  # seri kapanır
    sayfa.locator("#ptf-gunler summary", has_text="Saat saat tablo").click()
    expect(sayfa.locator("#ptf-gun-tablo tbody tr").last).to_have_text("23:002.0003.500")
    expect(sayfa.locator("#piyasa-saatleri li")).to_have_count(5)
    expect(sayfa.locator("#piyasa-saatleri li.su-an")).to_have_count(1)


def test_optimizasyon_ariza_ve_turle_calisir(sayfa):
    ekrana_git(sayfa, "plan", "optimizasyon")
    sayfa.evaluate(
        """async () => {
          const u = (await import("./uygulama.js")).ortak;
          u.degistir((p) => { p.santraller[0].santral.makine = { turbin_tipi: "francis", unite_sayisi: 2 }; });
          u.ciz();
        }"""
    )
    expect(sayfa.locator(".opt-unite")).to_have_count(2)
    sayfa.get_by_role("button", name="Yarın 00:00 (teklif için)").click()
    sayfa.get_by_role("group", name="Zaman adımı").get_by_role("button", name="30 dk").click()
    sayfa.get_by_role("group", name="Kaç gün?").get_by_role("button", name="1", exact=True).click()
    sayfa.locator("#opt-kullan-1").uncheck()  # U2 arızalı
    expect(sayfa.locator("#opt-ozet")).to_contain_text("Bu planda çalışmaz.")
    sayfa.locator("label.tur", has_text="Koruyucu").click()
    expect(sayfa.locator("#opt-ozet")).to_contain_text("Günde en çok 1 kez açılır.")
    expect(sayfa.locator("#opt-ozet")).to_contain_text("48 adım sürer")
    sayfa.locator("#opt-calistir").click()
    program = sayfa.locator("#opt-program li")
    expect(program).to_have_count(2, timeout=60_000)
    expect(program.nth(0)).to_contain_text("başla")
    expect(program.nth(1)).to_contain_text("Bu planda hiç çalışmaz")
    expect(sayfa.locator("#opt-saatler tbody tr")).to_have_count(24)
    sayfa.locator("#opt-adim-ac summary").click()
    expect(sayfa.locator("#opt-adimlar tbody tr")).to_have_count(48)

    # Yarım saatlik adımların toplamı, saatlik satırların ve günün toplamıdır; Excel düğmesi günlük planda da vardır
    def uretim(tablo):
        return [_tam(x) for x in sayfa.locator(f"{tablo} td[data-k=mwh]").all_inner_texts()]

    assert sum(uretim("#opt-adimlar")) == pytest.approx(sum(uretim("#opt-saatler")), abs=0.4)
    kpi = sayfa.locator("#opt-sonuc .kpi > div", has_text="Üretim").locator("b").inner_text()
    assert sum(uretim("#opt-saatler")) == pytest.approx(_tam(kpi.split()[0]), abs=0.2)
    # Günlük planda da su dengesi görünür: gelen - türbin - savak - ayrı can suyu = göl değişimi
    gelen, giden, savak, can, fark = (
        _tam(x) for x in sayfa.locator("#opt-gunler tfoot td").all_inner_texts()[4:9]
    )
    assert gelen - giden - savak - can == pytest.approx(fark, abs=2.1e-3)
    expect(sayfa.locator("#opt-sonuc").get_by_role("button", name="Excel dosyası")).to_be_visible()
    # Ünite kuralı kaydedilir ve öbür üniteye de uygulanır
    sayfa.locator("#opt-kurallar > summary").click()
    kutu = sayfa.locator("#ok0-Aralıksız-en-çok-çalışma")
    kutu.fill("5")
    kutu.press("Tab")
    expect(sayfa.locator("#opt-ozet")).to_contain_text("Aralıksız en çok 5 saat çalışır.")
    sayfa.get_by_role("button", name="U1 kurallarını bütün ünitelere uygula").click()
    expect(sayfa.locator("#ok1-Aralıksız-en-çok-çalışma")).to_have_value("5")
    # Çalıştır düğmesi bu ekranda optimizasyonu yeniden çözer
    expect(sayfa.locator("#hesap-sec")).to_have_value("optimizasyon")


def test_saatlik_yagis_degisince_eski_plan_gosterilmez(sayfa):
    """Aynı günün saatlik yağışı veya toplanma süresi değişirse plan yeniden istenir."""
    ekrana_git(sayfa, "plan", "optimizasyon")
    kur = """async ([mm, tc]) => {
      const u = (await import("./uygulama.js")).ortak, plan = await import("./takvim.js"), alan = await import("./taskin.js");
      u.degistir(() => {
        const a = plan.varsayilan(), gun = u.acilis().bugun, bas = Date.parse(gun + "T00:00Z") - 864e5;
        const zaman = Array.from({ length: 96 }, (_, i) => new Date(bas + i * 36e5).toISOString().slice(0, 16));
        a.bugunku_akis = 20;
        a.hava_saatlik = { gun, zaman, yagis_mm: zaman.map((_, i) => i === 50 ? mm : 0), sicaklik: zaman.map(() => 12) };
        alan.yagisAlani().toplanma_saat = tc;
      });
      u.ciz();
    }"""
    sayfa.evaluate(kur, [5, 2])
    sayfa.get_by_role("button", name="Yarın 00:00 (teklif için)").click()
    sayfa.get_by_role("group", name="Zaman adımı").get_by_role("button", name="1 saat").click()
    sayfa.get_by_role("group", name="Kaç gün?").get_by_role("button", name="1", exact=True).click()
    eski = sayfa.get_by_text("Girdiler değişti. Planı yeniden bulun.")
    program = sayfa.locator("#opt-program")
    for yeni in ([20, 2], [20, 12]):  # önce yağış, sonra yalnız toplanma süresi değişir
        sayfa.locator("#opt-calistir").click()
        expect(program).to_be_visible(timeout=60_000)
        expect(eski).to_have_count(0)
        sayfa.evaluate(kur, yeni)
        expect(eski).to_be_visible()
        expect(program).to_have_count(0)


def test_piyasa_haftalik_tahmin_ve_plan(sayfa):
    """Tablo yarından başlar; açıklanan yarın gerçek fiyattır; plan aynı düzende çıkar."""
    bugun = datetime.now(epias.TR).date()
    gunler = [bugun - timedelta(days=98 - i) for i in range(100)]  # son gün yarın
    fiyat = {
        d.isoformat(): [1500.0 + 50 * h + (13 * i) % 90 for h in range(24)]
        for i, d in enumerate(gunler)
    }
    epias._yaz({"ptf": fiyat, "smf": {bugun.isoformat(): [2200.0] * 24}})
    ekrana_git(sayfa, "piyasa", "piyasa")
    sayfa.evaluate(
        """async () => { const u = (await import("./uygulama.js")).ortak, v = await u.istek("epias_ptf");
        u.degistir((p) => { p.santraller.length = 1; p.ptf = { ayar: { tavan_tl_mwh: 4500 }, ...v }; }); await u.ciz(); }"""
    )
    tablo = sayfa.locator("#ptf-hafta")
    basliklar = tablo.locator("thead th")
    expect(basliklar).to_have_count(8)
    for i in (1, 7):
        expect(basliklar.nth(i)).to_contain_text(f"{bugun + timedelta(days=i):%d.%m}")
    expect(tablo.locator("tbody tr")).to_have_count(24)
    # Yarın 23:00: 1500 + 1150 + (13 x 99) mod 90 = 2.677; açıklandığı için kesindir
    son = tablo.locator("tbody tr").last.locator("td")
    expect(son.first).to_have_text("2.677kesin")
    expect(son.nth(1)).to_contain_text("%")
    expect(sayfa.locator("main")).to_contain_text("Türkiye fiyatlarıyla sınanmadı")
    expect(sayfa.locator("#gerceklesen tr", has_text="SMF")).to_contain_text("2.200")
    sayfa.get_by_role("group", name="Tablonun rengi").get_by_role(
        "button", name="Ucuz ve pahalı"
    ).click()
    expect(sayfa.locator("main")).to_contain_text("Mavi ucuz, turuncu pahalı saattir.")
    expect(tablo).not_to_contain_text("%")  # yüzde, yalnız ne olduğu yazılıyken görünür
    sayfa.get_by_role("group", name="Zaman adımı").get_by_role("button", name="1 saat").click()
    sayfa.locator("#hafta-calistir").click()
    plan = sayfa.locator("#plan-hafta")
    expect(plan.locator("thead th")).to_have_count(9, timeout=60_000)  # saat, 7 gün, toplam
    expect(sayfa.locator("#plan-ozellik")).to_contain_text("60 dakika")

    # Gün gelirlerinin toplamı, santral satırındaki gelirdir
    def tam(metin):
        return int(metin.replace(".", ""))

    gelirler = plan.locator("tfoot tr", has_text="Gelir").locator("td").all_inner_texts()
    toplam = sayfa.locator("#hafta-santral tbody td").nth(1).inner_text()
    assert sum(map(tam, gelirler[:7])) == pytest.approx(tam(toplam), abs=4) and tam(toplam) > 0
    assert tam(gelirler[7]) == pytest.approx(tam(toplam), abs=1)  # toplam sütunu
    # Göldeki su değişince eski plan gösterilmez
    kutu = sayfa.get_by_label("Plan başında göldeki su")
    kutu.fill("4,5")
    kutu.press("Tab")
    expect(sayfa.get_by_text("Girdiler değişti. Haftayı yeniden optimize edin.")).to_be_visible()
    expect(plan).to_have_count(0)


def test_piyasa_bagli_olmayan_santraller_ayri_planlanir(sayfa):
    sayfa.evaluate(
        """async () => { const u = (await import("./uygulama.js")).ortak, v = await u.istek("ptf_ornek");
        u.degistir((p) => { p.ptf = { ilk_gun: v.ilk_gun, fiyat_tl_mwh: v.fiyat_tl_mwh, sentetik: true }; }); }"""
    )
    ekrana_git(sayfa, "piyasa", "piyasa")
    ekran = sayfa.locator("main")
    expect(ekran).to_contain_text("uydurma geçmişten gelir", timeout=60_000)
    # Fikstürün iki santrali aynı akarsudadır: nedeni ve çıkış yolu yazar (birlikte planlanırlar, 0062)
    expect(ekran).to_contain_text("aynı akarsuda birbirine bağlı")
    expect(ekran).to_contain_text("birlikte planlanırlar")
    expect(sayfa.locator("#hafta-calistir")).to_be_enabled()
    sayfa.evaluate(
        """async () => { const u = (await import("./uygulama.js")).ortak, t = await import("./topoloji.js");
        u.degistir((p) => t.bagla(p, 0, null)); await u.ciz(); }"""
    )
    sayfa.locator("#hafta-calistir").click()
    satirlar = sayfa.locator("#hafta-santral tbody tr")
    expect(satirlar).to_have_count(3, timeout=120_000)  # iki santral ve toplam
    gelir = [
        int(satirlar.nth(i).locator("td").nth(1).inner_text().replace(".", "")) for i in range(3)
    ]
    assert gelir[2] == pytest.approx(gelir[0] + gelir[1], abs=1)
    satirlar.nth(1).get_by_role("button", name="İkinci").click()
    expect(sayfa.locator("#hafta-plan h3").first).to_have_text("İkinci")
    # İkinci santralin 3. günü: 24 saat, 48 yarım saat; toplamları o santralin o günüdür
    sayfa.locator("#plan-hafta thead button").nth(2).click()
    expect(sayfa.locator("#plan-gunler tbody tr").nth(2)).to_have_class("secili")
    gun = (datetime.now(epias.TR).date() + timedelta(days=3)).strftime("%d.%m")
    expect(sayfa.locator("#plan-gun h3")).to_contain_text(gun)
    sayfa.locator("#plan-adim-ac summary").click()
    ozet = sayfa.locator("#plan-gunler")
    k = ozet.locator("thead th").all_inner_texts().index("Üretim MWh")
    beklenen = _tam(ozet.locator("tbody tr").nth(2).locator("td").nth(k).inner_text())
    for tablo, adet, pay in (("#plan-saatler", 24, 0.2), ("#plan-adimlar", 48, 0.4)):
        mwh = sayfa.locator(f"{tablo} td[data-k=mwh]").all_inner_texts()
        assert len(mwh) == adet and sum(map(_tam, mwh)) == pytest.approx(beklenen, abs=pay)
    satir = satirlar.nth(1).locator("td").all_inner_texts()  # haftanın toplamı da İkinci'nindir
    assert _tam(ozet.locator("tfoot td").nth(k).inner_text()) == pytest.approx(
        _tam(satir[2]), abs=0.11
    )


def test_piyasa_ayni_akarsudaki_santraller_birlikte_planlanir(sayfa):
    sayfa.evaluate(
        """async () => { const u = (await import("./uygulama.js")).ortak, v = await u.istek("ptf_ornek");
        u.degistir((p) => { p.ptf = { ilk_gun: v.ilk_gun, fiyat_tl_mwh: v.fiyat_tl_mwh }; }); }"""
    )
    ekrana_git(sayfa, "piyasa", "piyasa")
    sayfa.get_by_role("group", name="Zaman adımı").get_by_role("button", name="1 saat").click()
    # Yalnız bir santral seçilse de bağlı olanla birlikte planlanır
    secim = sayfa.get_by_role("group", name="Hangi santraller?")
    secim.get_by_role("button").nth(1).click()
    sayfa.locator("#hafta-calistir").click()
    satirlar = sayfa.locator("#hafta-santral tbody tr")
    expect(satirlar).to_have_count(3, timeout=170_000)
    gelir = [
        int(satirlar.nth(i).locator("td").nth(1).inner_text().replace(".", "")) for i in range(3)
    ]
    ortak = sayfa.locator("[data-ortak]")
    expect(ortak).to_contain_text("birlikte planlandı")
    yazan = int(re.search(r"planlandı: ([\d.]+)", ortak.inner_text())[1].replace(".", ""))
    assert gelir[2] == pytest.approx(gelir[0] + gelir[1], abs=1) == pytest.approx(yazan, abs=1)
    # Alttaki santralin suyunda üsttekinin planı da var; iki plan da kendi karnesinde saklanır
    ust, alt = (satirlar.nth(i).get_by_role("button").inner_text() for i in range(2))
    satirlar.nth(1).get_by_role("button", name=alt).click()
    expect(sayfa.locator("#plan-ozellik")).to_contain_text(
        f"{ust} planında bırakılan su da eklendi"
    )
    kayit = sayfa.evaluate(
        """async () => (await import("./uygulama.js")).ortak.proje().haftalar.map((x) => x.kayit.ustten?.[0] ?? null)"""
    )
    assert kayit == [None, ust]


def test_piyasa_ileri_veri_ise_yaradiysa_soylenir(sayfa):
    """Fiyat rüzgârın tersine gider; rüzgâr yedi gün önceden bilinir (sentetik)."""
    gun, bugun = 150, datetime.now(epias.TR).date()
    ilk = f"{bugun - timedelta(days=gun - 1)}T00:00+03:00"
    ruzgar = [float(2000 + (i * 7919) % 9000) for i in range(gun + 7)]
    saatlik = [[x] * 24 for x in ruzgar]
    ptf = {
        "ilk_gun": ilk,
        "fiyat_tl_mwh": [3000 - 0.2 * x + 10 * h for x in ruzgar[:gun] for h in range(24)],
        "saatlik": {
            "ruzgar": {
                "ilk_gun": ilk,
                "degerler": functools.reduce(operator.iadd, saatlik[: gun + 1], []),
                "erken": {
                    "ilk_gun": ilk,
                    "arsiv_gun": gun + 1,
                    "degerler": [functools.reduce(operator.iadd, saatlik, [])] * 7,
                },
            }
        },
    }
    sayfa.evaluate(
        """async (v) => { const u = (await import("./uygulama.js")).ortak; u.degistir((p) => { p.ptf = v; }); }""",
        ptf,
    )
    ekrana_git(sayfa, "piyasa", "piyasa")
    sayfa.locator("#ptf-hafta-nasil summary").click()
    nasil = sayfa.locator("#ptf-hafta-nasil")
    expect(nasil).to_contain_text("bilindiği kadar sonraki günler için de kullanıldı")
    once, sonra = re.search(
        r"hatayı ([\d.]+) TL/MWh yerine ([\d.]+) TL/MWh yaptı", nasil.inner_text()
    ).groups()
    assert int(sonra.replace(".", "")) < int(once.replace(".", "")) / 2
    expect(nasil).not_to_contain_text("en az 42 gün gerekli")
    # Eski tahminlerin arşivi yoksa uzak günler kullanılmaz ve bu söylenir
    ptf["saatlik"]["ruzgar"]["erken"]["degerler"] = [[None] * (24 * len(saatlik))] * 7
    ptf["saatlik"]["ruzgar"]["erken"]["arsiv_gun"] = 0
    sayfa.evaluate(
        """async (v) => { const u = (await import("./uygulama.js")).ortak; u.degistir((p) => { p.ptf = v; }); await u.ciz(); }""",
        ptf,
    )
    expect(nasil).to_contain_text("eski tahminlerden en az 42 gün gerekli")


def test_piyasa_ilk_fiyat_kesin_diye_gosterilmez(sayfa, tmp_path):
    bugun = datetime.now(epias.TR).date()
    ptf = {(bugun - timedelta(days=i)).isoformat(): [2000.0 + 7 * i] * 24 for i in range(60)}
    epias._yaz({"ptf": ptf, "on_ptf": {(bugun + timedelta(days=1)).isoformat(): [1000.0] * 24}})
    sayfa.evaluate(
        """async () => { const u = (await import("./uygulama.js")).ortak, v = await u.istek("epias_ptf");
        u.degistir((p) => { p.ptf = { ayar: { tavan_tl_mwh: 4500 }, ...v }; }); }"""
    )
    ekrana_git(sayfa, "piyasa", "piyasa")
    expect(sayfa.locator("#ptf-hafta tbody td").first).to_have_text("1.000ön fiyat")
    expect(sayfa.locator("#ptf-hafta")).not_to_contain_text("kesin")
    expect(sayfa.locator("main")).to_contain_text("itiraz süresi bitene kadar değişebilir")

    def yukle(saat):
        yarin = bugun + timedelta(days=1)
        satir = [f"{yarin:%d.%m.%Y};{h:02d}:00;1300,00" for h in range(saat)]
        dosya = tmp_path / f"ptf{saat}.csv"
        dosya.write_text("\n".join(["Tarih;Saat;PTF (TL/MWh)", *satir]), encoding="utf-8")
        sayfa.locator("input[type=file][accept*=csv]").first.set_input_files(dosya)

    sayfa.locator("main summary", has_text="Verinin kaynağı").first.click()
    yukle(1)
    ilk = sayfa.locator("#ptf-hafta tbody tr")
    expect(ilk.nth(0).locator("td").first).to_have_text("1.300ön fiyat")
    expect(ilk.nth(1).locator("td").first).to_have_text("1.000ön fiyat")
    yukle(24)
    expect(ilk.nth(1).locator("td").first).to_have_text("1.300kesin")
    expect(sayfa.locator("main")).not_to_contain_text("itiraz süresi bitene kadar değişebilir")
    # Aynı sayfadaki gün kartı da ön fiyatı değil, projedeki kesin fiyatı gösterir
    gunler = sayfa.locator("#ptf-gunler")
    gunler.locator("summary").first.click()
    expect(gunler).to_contain_text("Yarın açıklandı")
    expect(gunler).not_to_contain_text("itiraz süresi bitmedi")
    expect(gunler.locator(".gun-ozet", has_text="Yarın,")).to_contain_text("1.300")


def test_piyasa_projedeki_eski_on_fiyat_bildirilir(sayfa):
    """EPİAŞ kaydı kesinleşmiş, projede ön fiyat kalmış: fark yazılır, düğmeyle giderilir."""
    bugun = datetime.now(epias.TR).date()
    yarin = (bugun + timedelta(days=1)).isoformat()
    ptf = {(bugun - timedelta(days=i)).isoformat(): [2000.0 + 7 * i] * 24 for i in range(60)}
    epias._yaz({"ptf": ptf, "on_ptf": {yarin: [1000.0] * 24}})
    sayfa.evaluate(
        """async () => { const u = (await import("./uygulama.js")).ortak, v = await u.istek("epias_ptf");
        u.degistir((p) => { p.ptf = { ayar: { tavan_tl_mwh: 4500 }, ...v }; }); }"""
    )
    epias._yaz({"ptf": ptf | {yarin: [1300.0] * 24}})
    ekrana_git(sayfa, "piyasa", "piyasa")
    ilk = sayfa.locator("#ptf-hafta tbody td").first
    expect(ilk).to_have_text("1.000ön fiyat")
    expect(sayfa.locator("#ptf-eski")).to_contain_text("yarının kesin fiyatı var")
    sayfa.get_by_role("button", name="EPİAŞ fiyatını projeye al").click()
    expect(ilk).to_have_text("1.300kesin")
    expect(sayfa.locator("#ptf-eski")).to_have_count(0)


@pytest.mark.parametrize("olay", ["durdur", "gecis"])
def test_haftalik_hesap_birakilinca_oteki_santrale_gecmez(sayfa, monkeypatch, olay):
    """İlk santral çözülürken durdurulan veya başka projeye geçilen hesap ikinciyi hiç istemez."""
    gelen, birak = [], threading.Event()

    def yavas(i):
        gelen.append(i)
        birak.wait(20)
        raise SenaryoHatasi("bu cevap kullanılmamalı")

    monkeypatch.setitem(sunucu_modulu.ISLEMLER, "optimizasyon", yavas)
    monkeypatch.setitem(sunucu_modulu.ISLEMLER, "iptal", lambda i: birak.set())
    sayfa.evaluate(
        """async () => { const u = (await import("./uygulama.js")).ortak, v = await u.istek("ptf_ornek"), t = await import("./topoloji.js");
        u.degistir((p) => { t.bagla(p, 0, null); p.ptf = { ilk_gun: v.ilk_gun, fiyat_tl_mwh: v.fiyat_tl_mwh, sentetik: true }; }); }"""
    )
    ekrana_git(sayfa, "piyasa", "piyasa")
    sayfa.locator("#hafta-calistir").click()
    expect(sayfa.locator("main")).to_contain_text("(1 / 2)")
    if olay == "durdur":
        sayfa.locator("#durdur").click()
        expect(sayfa.locator("footer")).to_contain_text("Hesap durduruldu")
    else:  # geri alma da senaryo değişimi gibi eski işi geçersiz kılar
        sayfa.keyboard.press("Control+z")
        birak.set()
    expect(sayfa.locator("main")).not_to_contain_text("(1 / 2)")
    sayfa.wait_for_timeout(500)
    assert len(gelen) == 1
    sayfa.locator("#gunluk-dugme").click()
    expect(sayfa.locator("#gunluk")).to_be_visible()
    expect(sayfa.locator("#gunluk")).not_to_contain_text("Haftalık plan hazır")


def test_haftalik_planin_karnesi(sayfa):
    """Geçmiş haftanın saklanan planı gerçek fiyatla karşılaştırılır; sayılar tablodaki fiyatlardan elle bulunur."""
    bugun = datetime.now(epias.TR).date()
    ilk = bugun - timedelta(days=9)
    # Karnenin haftasında gece pahalı, öncesinde akşam pahalıdır: plan yanlış saatleri seçer
    onceki = [[1000.0 + 50 * h for h in range(24)]] * 60
    hafta = [[3000.0 - 50 * h for h in range(24)]] * 7
    kur = """async ([ilk, bas, once, hepsi]) => {
      const u = (await import("./uygulama.js")).ortak, o = await import("./optimizasyon.js"), k = await import("./haftakarne.js");
      const yaz = (d) => u.degistir((p) => { p.santraller.length = 1; p.ptf = { ayar: { tavan_tl_mwh: 4500 }, ilk_gun: bas + "T00:00+03:00", fiyat_tl_mwh: d.flat() }; });
      yaz(once); await u.ciz();
      const g = await o.haftaGirdisi(0, { zaman: ilk + "T00:00", adim_dk: 60, gun: 7 });
      const r = await u.istek("optimizasyon", { ...g, optimizasyon: { ...g.optimizasyon, sakla: true } });
      k.sakla(0, r.karne_kaydi); yaz(hepsi); return r.ozet.gelir_tl;
    }"""
    bas = (ilk - timedelta(days=60)).isoformat()
    ekrana_git(sayfa, "piyasa", "piyasa")
    beklenen = sayfa.evaluate(kur, [ilk.isoformat(), bas, onceki, onceki + hafta])
    ekrana_git(sayfa, "piyasa", "karne")
    gelir = sayfa.locator("#hafta-karne-gelir")
    expect(gelir).to_be_visible(timeout=90_000)
    expect(gelir).to_contain_text(f"{beklenen:,.0f}".replace(",", "."))
    satirlar = sayfa.locator("#hafta-karne-gun tbody tr")
    expect(satirlar).to_have_count(7)
    # Tahmin 1.000 + 50s, gerçek 3.000 - 50s: ortalamalar 1.575 ve 2.425
    expect(satirlar.first).to_contain_text("2.425")
    expect(satirlar.first).to_contain_text(f"{ilk:%d.%m}")

    def sayi(ad):
        kutu = gelir.locator("div", has_text=ad).last.locator("b").inner_text()
        return int(kutu.replace(".", ""))

    planin, en_iyi = sayi("gerçek fiyatla"), sayi("önceden bilinseydi")
    assert en_iyi > planin
    assert abs(sayi("Kaçan gelir") - (en_iyi - planin)) <= 1
    # Son günün fiyatı ön fiyat olunca hafta bitmiş sayılmaz
    sayfa.evaluate(
        """async (g) => { const u = (await import("./uygulama.js")).ortak; u.degistir((p) => { p.ptf.on_gun = g; }); await u.ciz(); }""",
        (ilk + timedelta(days=6)).isoformat(),
    )
    expect(sayfa.locator("main")).to_contain_text("7 günün 1 gününde kesin fiyat yok")
    expect(gelir).to_have_count(0)


def test_haftalik_plan_senaryosuna_ve_santraline_baglidir(sayfa):
    """Aynı hafta iki senaryoda ayrı planlanır; her senaryoda kendi planı görünür, ad değişince plan kaybolmaz."""
    ekrana_git(sayfa, "isletme", "bugun")
    r = sayfa.evaluate(
        """async () => { const u = (await import("./uygulama.js")).ortak, b = await import("./bugun.js"), k = await import("./haftakarne.js"), bugun = u.acilis().bugun;
        const kayit = (mw) => ({ bas: bugun + "T00:00", adim_dk: 60, guc_mw: Array(168).fill(mw), fiyat_tl_mwh: Array(168).fill(2000), hacim_hm3: Array(168).fill(5) });
        const gun = () => b.gunPlani(0, bugun)?.mw[0] ?? null, p = u.proje(), baz = p.senaryo, r = [];
        k.sakla(0, kayit(10));
        p.senaryolar.push({ id: "b", ad: "B", ust: baz, zaman: "", aciklama: "", girdi: JSON.parse(JSON.stringify(Object.fromEntries(["santraller", "tesisler", "fiyat_tl_mwh", "baslangic", "adim_saat"].map((x) => [x, p[x]])))) });
        u.senaryoyaGec("b"); r.push(gun()); k.sakla(0, kayit(20)); r.push(gun());
        u.senaryoyaGec(baz); r.push(gun(), u.proje().haftalar.length);
        const eski = u.proje().santraller[0].ad; u.degistir((p) => { p.santraller[0].ad = "Yeni ad"; }); r.push(gun());
        u.degistir((p) => { p.tesisler[0].kimlik = "baska"; p.santraller[0].ad = eski; }); r.push(gun());
        return r; }"""
    )
    # Baz 10 MW, B 20 MW; son satırda aynı adlı ama başka bir santral var: plan ona bağlanmaz
    assert r == [None, 20, 10, 2, 10, None]


def test_ayni_adli_yeni_santral_eski_haftalik_plani_almaz(sayfa):
    """Aynı adla eklenen veya silinip yeniden eklenen santral, öbürünün planını göstermez; geri al planı kaybettirmez."""
    ekrana_git(sayfa, "isletme", "bugun")
    r = sayfa.evaluate(
        """async () => { const u = (await import("./uygulama.js")).ortak, b = await import("./bugun.js"), k = await import("./haftakarne.js"), t = await import("./topoloji.js"), bugun = u.acilis().bugun;
        const kayit = (mw) => ({ bas: bugun + "T00:00", adim_dk: 60, guc_mw: Array(168).fill(mw), fiyat_tl_mwh: Array(168).fill(2000), hacim_hm3: Array(168).fill(5) });
        const gun = () => u.proje().santraller.map((_, i) => b.gunPlani(i, bugun)?.mw[0] ?? null), r = [], ad = u.proje().santraller[0].ad;
        const ekle = async () => { await u.santralEkle(); u.degistir((p) => { p.santraller.at(-1).ad = ad; }); };
        u.degistir((p) => { p.santraller.length = 1; p.tesisler = []; p.santraller[0].giris_m3s[0] += 1; });
        k.sakla(0, kayit(10)); r.push(gun());
        await ekle(); r.push(gun());
        k.sakla(1, kayit(20)); r.push(gun(), u.proje().haftalar.length);
        u.santralSec(0); u.degistir((p) => t.sil(p, 1)); await ekle(); r.push(gun());
        return r; }"""
    )
    assert r == [[10], [10, None], [10, 20], 2, [10, None]]
    # İlk plan saklanmadan önceki değişiklikler geri alınınca plan yerinde kalır
    r = sayfa.evaluate(
        """async () => { const u = (await import("./uygulama.js")).ortak, b = await import("./bugun.js"), k = await import("./haftakarne.js"), bugun = u.acilis().bugun;
        u.degistir((p) => { p.santraller.length = 1; p.tesisler = []; }); u.degistir((p) => { p.santraller[0].ad = "Yeni ad"; });
        k.sakla(0, { bas: bugun + "T00:00", adim_dk: 60, guc_mw: Array(168).fill(30), fiyat_tl_mwh: Array(168).fill(2000), hacim_hm3: Array(168).fill(5) });
        return b.gunPlani(0, bugun).mw[0]; }"""
    )
    assert r == 30
    sayfa.keyboard.press("Control+z")
    r = sayfa.evaluate(
        """async () => { const u = (await import("./uygulama.js")).ortak, b = await import("./bugun.js"); return [u.proje().santraller[0].ad, b.gunPlani(0, u.acilis().bugun)?.mw[0] ?? null]; }"""
    )
    assert r[0] != "Yeni ad" and r[1] == 30


def test_yarim_saatlik_plan_ve_bitmeyen_hafta(sayfa):
    """Bugün ekranı yarım saatlik planı kendi adımıyla yazar; fiyatı tam ama süren haftada karne çıkmaz."""
    ekrana_git(sayfa, "isletme", "bugun")
    ilk = (datetime.now(epias.TR).date() - timedelta(days=5)).isoformat()
    r = sayfa.evaluate(
        """async (ilk) => { const u = (await import("./uygulama.js")).ortak, b = await import("./bugun.js"), k = await import("./haftakarne.js"), s = await import("./senaryo.js");
        const guc = Array(336).fill(0); guc[5 * 48 + 17] = 10; guc[5 * 48 + 18] = 10;
        u.degistir((p) => { p.santraller.length = 1; p.ptf = { ayar: { tavan_tl_mwh: 4500 }, ilk_gun: ilk + "T00:00+03:00", fiyat_tl_mwh: Array(168).fill(2000) }; });
        k.sakla(0, { bas: ilk + "T00:00", adim_dk: 30, guc_mw: guc, fiyat_tl_mwh: Array(336).fill(2000), hacim_hm3: Array(336).fill(5) });
        const plan = b.gunPlani(0, u.acilis().bugun);
        return [b.araliklar(plan.adimlar), plan.mw.reduce((x, y) => x + y), k.bitenHaftalar().length, "haftalar" in s.ustGirdi(u.proje())]; }""",
        ilk,
    )
    # 08:30-09:30 arası 10 MW: 10 MWh; hafta yarın gece biter; hafta arşivi senaryo girdisi değildir
    assert r == ["08:30-09:30", 10, 0, False]


def test_bugun_ekrani_plani_ve_eksikleri_gosterir(sayfa):
    """Onaylanan günün üretimi ve satışı elle hesaplanır; planı olmayan gün ve eksik işler söylenir."""
    ekrana_git(sayfa, "isletme", "bugun")
    isler = sayfa.locator("#bugun-isler")
    expect(isler).to_contain_text("Fiyatlar örnektir.")
    expect(isler).to_contain_text("yarın için plan yok")
    sayfa.evaluate(
        """async () => { const u = (await import("./uygulama.js")).ortak, b = u.acilis().bugun;
        (await import("./takvim.js")).varsayilan();
        const dun = new Date(Date.parse(b + "T00:00Z") - 864e5).toISOString().slice(0, 10), plan = Array.from({ length: 24 }, (_, s) => s >= 18 && s < 22 || s === 8 ? 10 : 0);
        u.degistir((p) => { p.santraller.length = 1; const g = { plan_mw: plan, plan_fiyat: plan.map(() => 2000), son_hacim_hm3: p.santraller[0].rezervuar.maks_hm3 };
          p.tesisler[0].isletme.gunluk = [{ tarih: dun, ...g }, { tarih: b, ...g }]; }); await u.ciz(); }"""
    )
    satir = sayfa.locator("main table[data-gun] tbody tr").first
    expect(satir).to_contain_text("08:00-09:00, 18:00-22:00")
    # 5 saat x 10 MW = 50 MWh; 50 x 2.000 = 100.000 TL
    expect(satir.locator("td").nth(2)).to_have_text("50,0")
    expect(satir.locator("td").nth(3)).to_have_text("100.000")
    expect(isler).to_contain_text("1 günün gerçekleşen üretimi yazılmadı")
    isler.get_by_role("button", name="Üretimi yaz").click()
    expect(sayfa.locator("h1")).to_have_text("Plan ve gerçek")


def test_boru_onerisi_secenekleri_ve_eskiyen_oneri(sayfa):
    """Boru seçeneği modele yazılır; debi sonradan değişince öneri eskir ve yenilenebilir."""
    ekrana_git(sayfa, "model", "suyolu")
    sayfa.locator("#boru-ara").click(timeout=60_000)
    tablo = sayfa.locator("#boru-secenek tbody tr")
    expect(tablo.first).to_be_visible(timeout=60_000)
    expect(sayfa.locator("#boru-oneri")).to_contain_text("m arasında oynar")
    iki = tablo.filter(has=sayfa.locator("td:first-child", has_text="2")).first
    cap = float(iki.locator("td").nth(1).inner_text().replace(",", "."))
    iki.get_by_role("button", name="Kullan").click()
    oku = """async () => { const p = (await import("./uygulama.js")).ortak.proje(), m = p.santraller[0].santral.makine; return [m.boru_adedi, m.boru_capi_m]; }"""
    assert sayfa.evaluate(oku) == [2, cap]
    eski = """async () => (await import("./ekranlar.js")).eskiBoruOnerisi(0) !== null"""
    assert sayfa.evaluate(eski) is False
    sayfa.evaluate(
        """async () => { const u = (await import("./uygulama.js")).ortak; u.degistir((p) => { p.santraller[0].santral.turbin_maks_m3s *= 1.3; }); await u.ciz(); }"""
    )
    assert sayfa.evaluate(eski) is True
    sayfa.get_by_role("button", name="Öneriyi yenile").first.click()
    sayfa.wait_for_function(
        """async () => (await import("./ekranlar.js")).eskiBoruOnerisi(0) === null""",
        timeout=60_000,
    )


def test_kar_etmeyen_projede_debi_onerilmez(sayfa):
    """Fiyat çok düşükken debi değişmez ve Tasarım ekranı yapmamanın daha iyi olduğunu söyler."""
    r = sayfa.evaluate(
        """async () => { const u = (await import("./uygulama.js")).ortak, e = await import("./ekranlar.js");
        u.degistir((p) => { p.santraller.length = 1; }); e.tesis(0);
        u.degistir((p) => { (p.tesisler[0].fizibilite ??= {}).ortalama_fiyat_tl_mwh = 100; });
        const q = u.proje().santraller[0].santral.turbin_maks_m3s, r = await e.debiOner(0);
        return [r.debi_m3s, u.proje().santraller[0].santral.turbin_maks_m3s === q]; }"""
    )
    assert r == [None, True]


def test_ornek_fiyatla_karlilik_acikca_soylenir(sayfa):
    ekrana_git(sayfa, "ekonomi", "fizibilite")
    uyari = sayfa.locator("#ornek-fiyat")
    expect(uyari).to_contain_text("örnek fiyata dayanıyor")
    kutu = uyari.locator("input")
    kutu.fill("2500")
    kutu.press("Tab")
    expect(uyari).to_have_count(0)
    expect(sayfa.locator("main").get_by_label("Ortalama satış fiyatı").first).to_have_value("2500")


@pytest.mark.parametrize(
    ("sonuc", "yazi", "iyi"),
    [
        ([True, None], "1 satır hesaplanamadı", False),
        ([None], "1 satır hesaplanamadı", False),
        ([True, True], "sınırın içinde", True),
    ],
)
def test_hesaplanamayan_satir_yesil_gosterilmez(sayfa, monkeypatch, sonuc, yazi, iyi):
    satir = {"ekran": "dinamik", "deger": "-", "sinir": "", "neden": "Neden yazısı"}
    satirlar = [satir | {"ad": f"Satır {k}", "tamam": x} for k, x in enumerate(sonuc)]
    monkeypatch.setitem(
        sunucu_modulu.ISLEMLER, "tasarim_denetimi", lambda i: {"satirlar": satirlar}
    )
    main = degerlerle_basla(sayfa)
    main.get_by_label("Düşü").fill("50")
    guc_yaz(sayfa, "12")
    sayfa.get_by_role("button", name="Modeli kur").click()
    expect(sayfa.locator("footer")).to_contain_text("kuruldu", timeout=30_000)
    ekrana_git(sayfa, "proje", "genel")
    kart = sayfa.locator("section.kart", has=sayfa.locator("#tasarim-denetimi"))
    expect(kart.locator(".bilgi")).to_contain_text(yazi)
    expect(kart.locator(".bilgi.iyi")).to_have_count(1 if iyi else 0)
    ekrana_git(sayfa, "proje", "denetci")
    expect(sayfa.locator("#denetim-listesi", has_text="hesaplanamadı")).to_have_count(
        0 if iyi else 1
    )


def test_olculu_kesitler_ve_gizlenen_aciklama(sayfa):
    """Kesitteki sayılar girdiden elle bulunan değerlerdir; açıklamalar menüden gizlenir."""
    main = degerlerle_basla(sayfa)
    main.get_by_label("Düşü").fill("50")
    guc_yaz(sayfa, "12")
    sayfa.get_by_role("button", name="Modeli kur").click()
    expect(sayfa.locator("footer")).to_contain_text("kuruldu", timeout=30_000)
    ekrana_git(sayfa, "model", "suyolu")
    cizim = sayfa.locator(".teknik svg")
    expect(cizim).to_have_attribute("aria-label", "Su yolunun ölçülü boy kesiti")
    metin = cizim.text_content()
    s = sayfa.evaluate(
        "async () => (await import('./uygulama.js')).ortak.proje().santraller[0].santral"
    )
    m = s["makine"]
    brut = f"{s['net_dusu_m']:.1f}".replace(".", ",")
    hiz = s["turbin_maks_m3s"] / m.get("boru_adedi", 1) / (math.pi * m["boru_capi_m"] ** 2 / 4)
    assert f"Brüt düşü {brut} m" in metin
    assert f"V = {hiz:.1f} m/s".replace(".", ",") in metin
    ekrana_git(sayfa, "model", "govde")
    expect(cizim).to_have_attribute("aria-label", re.compile("gövdenin ölçülü en kesiti"))
    aciklama = sayfa.locator("main p.not").first
    expect(aciklama).to_be_visible()
    for gorunur in (False, True):
        sayfa.get_by_role("menuitem", name="Görünüm").click()
        sayfa.get_by_role("menuitemcheckbox", name="Açıklama yazıları").click()
        expect(aciklama).to_be_visible(visible=gorunur)


KESIT = {
    "tip": "beton",
    "yukseklik_m": 50,
    "ek_dusu_m": 60,
    "en_az_m": 30,
    "seviye_m": 40,
    "dusu_m": 100,
    "boru_boyu_m": 100,
    "boru_capi_m": 2,
    "mw": 8,
    "surtunme_m": 0.6,
    "yerel_m": 0.7,
    "tunel_kaybi_m": 0.3,
    "tunel_boyu_m": 500,
    "tunel_capi_m": 4,
    "hiz_m_s": 10 / math.pi,  # 10 m3/s, 2 m boru
    "tunel_hiz_m_s": 10 / (4 * math.pi),  # 10 m3/s, 4 m tünel
    "adet": 1,
}


def _kesit(sayfa, d):
    """Çizimin yolları, ekrandaki ölçülerden (ölçek çubuğu ve brüt düşü oku) bulunan ölçekle metreye çevrilir."""
    r = sayfa.evaluate(
        """async (d) => {
        const e = (await import('./teknikcizim.js')).yolKesiti(d);
        const yol = (x) => [...x.getAttribute('d').matchAll(/(-?[\\d.]+) (-?[\\d.]+)/g)].map((m) => [+m[1], +m[2]]);
        const g = [...e.querySelectorAll('g.olculu')], kutu = [...e.querySelectorAll('g.olculu rect')];
        return { yazi: e.textContent, eksen: yol(e.querySelector('path.eksen')), enerji: yol(e.querySelector('path.enerji')),
          basinc: yol(e.querySelector('path.basinc')), brut: yol(g.find((x) => x.textContent.startsWith('Brüt')).querySelector('path')),
          cubuk: kutu.length ? [2 * kutu[0].getAttribute('width'), parseFloat(kutu[0].parentNode.lastChild.textContent)] : null };
        }""",
        d,
    )
    dusey = (r["brut"][1][1] - r["brut"][0][1]) / d["dusu_m"]
    yatay = r["cubuk"][0] / r["cubuk"][1] if r["cubuk"] else None
    return r, yatay, dusey


@pytest.mark.parametrize("tip", ["beton", "dolgu"])
@pytest.mark.parametrize("tunel", [500, None])
def test_boy_kesitinde_boru_ve_tunel_kendi_boyunda(sayfa, tip, tunel):
    r, yatay, dusey = _kesit(sayfa, KESIT | {"tip": tip, "tunel_boyu_m": tunel, "boru_boyu_m": 150})
    e = r["eksen"]
    boylar = [
        math.hypot((b[0] - a[0]) / yatay, (b[1] - a[1]) / dusey) for a, b in itertools.pairwise(e)
    ]
    if tunel:
        assert boylar == pytest.approx([500, 150], rel=0.01)
    else:
        assert sum(boylar) == pytest.approx(150, rel=0.01)


def test_boy_kesitinde_kisa_dik_boru_ve_kot_farkindan_kisa_boru(sayfa):
    r, yatay, dusey = _kesit(sayfa, KESIT)
    (a, b, c) = r["eksen"]
    assert math.hypot((b[0] - a[0]) / yatay, (b[1] - a[1]) / dusey) == pytest.approx(500, rel=0.01)
    assert math.hypot((c[0] - b[0]) / yatay, (c[1] - b[1]) / dusey) == pytest.approx(100, rel=0.01)
    r, yatay, _ = _kesit(sayfa, KESIT | {"boru_boyu_m": 60})
    assert yatay is None  # ölçek çubuğu çizilmez
    assert "Yatay uzunluklar temsilidir" in r["yazi"]
    assert "NaN" not in r["yazi"]


def test_basinc_cizgisi_her_kesitin_kendi_hizini_kullanir(sayfa):
    """10 m3/s: 4 m tünelde V²/2g = 0,032 m, 2 m boruda 0,516 m."""
    r, _, dusey = _kesit(sayfa, KESIT)
    enerji, basinc = r["enerji"], r["basinc"]
    # Enerji çizgisi göl seviyesinden başlar: göl, ağız, tünel sonu, santral
    agiz, tunel_sonu, santral = enerji[-3:]
    fark = [
        (y - x) / dusey
        for x, y in (
            (agiz[1], basinc[0][1]),
            (tunel_sonu[1], basinc[1][1]),
            (tunel_sonu[1], basinc[2][1]),
            (santral[1], basinc[3][1]),
        )
    ]
    assert fark == pytest.approx([0.0323, 0.0323, 0.5164, 0.5164], abs=0.01)


def test_aciklama_gizliyken_hiz_uyarisi_kalir(sayfa):
    """25 m3/s, tek 2 m boru: V = 7,96 m/s, 7 m/s sınırının üstünde."""
    ornegi_ac(sayfa)
    sayfa.evaluate(
        """async () => {
        const u = (await import('./uygulama.js')).ortak;
        u.degistir(() => { const s = u.proje().santraller[u.secili()].santral; s.turbin_maks_m3s = 25;
          Object.assign(s.makine, { boru_capi_m: 2, boru_boyu_m: 400, boru_adedi: 1 }); });
        }"""
    )
    ekrana_git(sayfa, "model", "suyolu")
    uyari = sayfa.locator("main .bilgi", has_text="Hız 7 m/s üstünde")
    aciklama = sayfa.locator("main p.not", has_text="Boyutlar ölçülüdür")
    expect(uyari).to_be_visible()
    expect(aciklama).to_be_visible()
    sayfa.get_by_role("menuitem", name="Görünüm").click()
    sayfa.get_by_role("menuitemcheckbox", name="Açıklama yazıları").click()
    expect(aciklama).to_be_hidden()
    expect(uyari).to_be_visible()
    sayfa.reload()
    sayfa.wait_for_selector("body[data-hazir]")
    expect(sayfa.locator("html")).to_have_attribute("data-aciklamasiz", re.compile(".*"))


@pytest.mark.parametrize("tip", ["francis", "kaplan", "pelton", "capraz"])
def test_turbin_kesiti_her_tipte_cizilir(sayfa, tip):
    ornegi_ac(sayfa)
    ekrana_git(sayfa, "model", "turbin")
    sayfa.locator("#turbin-tipi").select_option(tip)
    ekrana_git(sayfa, "model", "turbinici")
    cizim = sayfa.locator(".teknik svg")
    expect(cizim).to_contain_text("Çark çapı")
    assert "NaN" not in cizim.evaluate("(e) => e.outerHTML")


def test_plan_ana_grafik_ve_genis_calisma_alani(sayfa):
    sayfa.set_viewport_size({"width": 1366, "height": 768})
    ekrana_git(sayfa, "plan", "takvim")
    grafik = sayfa.locator("#plan-ana-grafik")
    expect(grafik.locator("svg[role=img]")).to_have_count(3, timeout=60_000)
    expect(sayfa.locator("#gunluk")).to_be_hidden()
    k = grafik.bounding_box()
    assert k is not None and k["y"] >= 0 and k["y"] + k["height"] <= 768
    veri = sayfa.evaluate(
        """async () => {
        const t = await import('./takvim.js');
        const { planGrafikVerisi } = await import('./plantablo.js');
        const v = t.sonPlan(), p = t.tabloPlani(v);
        const g = planGrafikVerisi(p);
        const cizilen = [...document.querySelectorAll('#plan-ana-grafik .grafik')]
          .map(e => e.veri.tablo().satirlar.map(r => r[1]));
        return { g, cizilen, fiyat: v.sonuc.fiyat, guc: v.sonuc.santraller[0].guc };
        }"""
    )
    assert veri["g"]["ptf"] == pytest.approx(veri["fiyat"])
    assert veri["g"]["guc"] == pytest.approx(veri["guc"])
    for i, k in enumerate(("ptf", "guc", "gol")):
        assert veri["cizilen"][i] == pytest.approx(veri["g"][k])
    sayfa.set_viewport_size({"width": 1440, "height": 768})
    expect(sayfa.locator("#panel")).to_be_visible()
    tablo = sayfa.locator("#calisma-tablosu")
    expect(tablo.locator("thead .toplam")).to_be_visible()
    tablo.scroll_into_view_if_needed()
    assert tablo.evaluate(
        """e => {
        e.scrollLeft = e.scrollWidth;
        const a = e.getBoundingClientRect(), b = e.querySelector('thead .toplam').getBoundingClientRect();
        return b.right <= a.right + 1 && b.left >= a.left - 1;
        }"""
    )


def test_plan_gol_ekseni_veriye_gore_daralir(sayfa):
    """Barajlı örneğin 75–76 m düzeyindeki değişimi sıfır ekseninde ezilmez."""
    ekrana_git(sayfa, "plan", "takvim")
    grafik = sayfa.locator("#plan-ana-grafik")
    expect(grafik).to_be_visible(timeout=60_000)
    expect(grafik).to_contain_text("Göl ekseni veri aralığına göre ölçeklenir")
    # Gerçek plan grafiği, sıfırdan başlatılmayan eksenle aynı işaretleri üretir.
    sonuc = sayfa.evaluate(
        """async () => {
        const { zamanGrafikleri } = await import('./grafik.js');
        const g = document.querySelector('#plan-ana-grafik svg[aria-label="Göl seviyesi"]');
        const kutu = g.closest('.grafik');
        const veri = kutu.veri.tablo().satirlar;
        const isaretler = e => [...e.querySelectorAll('text[text-anchor="end"]')]
          .filter(t => +t.getAttribute('x') < 100).map(t => t.textContent);
        const c = zamanGrafikleri(veri.map(r => r[0]), [{ ad: 'Göl seviyesi', birim: 'm',
          boy: 100, sinirlar: [], seriler: [{ ad: 'Göl seviyesi', veri: veri.map(r => r[1]) }] }]);
        const sentetik = zamanGrafikleri(['1', '2'], [{ ad: 'Göl seviyesi', birim: 'm',
          boy: 100, sinirlar: [], seriler: [{ ad: 'Göl seviyesi', veri: [75, 76] }] }]);
        return { gercek: isaretler(g), beklenen: isaretler(c.el.querySelector('svg')),
          sentetik: isaretler(sentetik.el.querySelector('svg')) };
        }"""
    )
    assert sonuc["gercek"] == sonuc["beklenen"]
    assert sonuc["sentetik"] and min(float(x.replace(",", ".")) for x in sonuc["sentetik"]) > 0
