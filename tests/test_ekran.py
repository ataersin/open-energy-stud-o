"""Uygulamanın ekranını gerçek tarayıcıda dener. Tarayıcı yoksa atlanır, GitHub'da atlanmaz."""

import copy
import os
import threading
import time
from datetime import datetime
from pathlib import Path

import pytest
from playwright.sync_api import Error, expect, sync_playwright

from hesplan.makine import kurulu_guc_mw
from hesplan.senaryo import Santral
from hesplan.uygulama import model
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


@pytest.fixture
def sayfa(tarayici, tmp_path, monkeypatch, olcumler):
    monkeypatch.setenv("HESPLAN_KLASOR", str(tmp_path / "p"))
    monkeypatch.setitem(sunucu_modulu.ISLEMLER, "ornek", lambda i: proje())
    s = Sunucu()
    s.baslat()
    p = tarayici.new_page(viewport={"width": 1400, "height": 900}, locale="tr-TR")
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
    expect(p.locator("#santral-sec")).to_have_value("0")
    yield p
    p.close()
    s.shutdown()
    s.server_close()
    assert hatalar == []


def ekrana_git(p, adim, *sekmeler):
    p.locator(".adim", has_text=adim).click()
    for ad in sekmeler:
        p.get_by_role("tab", name=ad, exact=True).click()


def scada_dosyadan(p):
    ekrana_git(p, "Simülasyon", "Takip ve bakım", "SCADA")
    p.get_by_label("Kaynak").select_option(label="SCADA'nın yazdığı CSV dosyası")
    p.get_by_label("Gelen akış sütunu").fill("q")
    p.keyboard.press("Tab")


def olcum(akis, yas_s=0):
    return lambda: {"deger": {"akis": akis}, "hata": {}, "zaman": time.time() - yas_s}


PLANA = "Gün içi plana yaz"


def test_belirsiz_sayi_modele_girmez(sayfa):
    ekrana_git(sayfa, "Santral", "Türbin")
    kutu, uyari = sayfa.get_by_label("En büyük türbin debisi"), sayfa.locator(".uyari:not(:empty)")
    kutu.fill("12.345")
    kutu.press("Tab")
    expect(uyari).to_contain_text("12345 veya 12,345")
    ekrana_git(sayfa, "Santral", "Türbin")  # ekran modeldeki değerle yeniden çizilir
    expect(kutu).to_have_value("40")
    kutu.fill("12,345")
    kutu.press("Tab")
    expect(uyari).to_have_count(0)
    ekrana_git(sayfa, "Santral", "Türbin")
    expect(kutu).to_have_value("12,345")


def test_ekrandaki_guc_motorunki(sayfa):
    # İki ünitenin toplam gücü; 5 m boru kaybı ve verim eğrisi dahil. Q x H x verim 17,7 MW verir.
    mw = kurulu_guc_mw(Santral(**proje()["santraller"][0]["santral"]))
    assert mw < 16.5
    yazi = f"{mw:.1f}".replace(".", ",")
    ozet = sayfa.locator(".adim", has_text="Santral")
    expect(ozet).to_contain_text(f"{mw:.0f} MW")
    ekrana_git(sayfa, "Santral")
    expect(sayfa.locator(".olculer").first).to_contain_text(yazi)
    ekrana_git(sayfa, "Santral", "Türbin")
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
    expect(sayfa.get_by_role("tab", name="SCADA")).to_have_attribute("aria-selected", "true")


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
    zaman = datetime(2026, 3, 31, 23, 58)  # ölçüm gece yarısından önce, düğme sonra
    ani = zaman.timestamp()
    sayfa.clock.set_fixed_time(datetime(2026, 4, 1, 0, 5))
    olcumler[0].append(lambda: {"deger": {"akis": 21.5}, "hata": {}, "zaman": ani})
    scada_dosyadan(sayfa)
    sayfa.get_by_role("button", name="Şimdi oku").click()
    sayfa.get_by_role("button", name=PLANA).click()
    expect(sayfa.get_by_label("Ölçülen akış")).to_have_value("21,5")
    expect(sayfa.locator("#gi-gun")).to_have_value(f"{zaman:%Y-%m-%d}")
    assert sayfa.get_by_label("Saat", exact=True).evaluate("e => e.selectedIndex") == zaman.hour


def test_uydurma_olcum_sorulmadan_yazilmaz(sayfa):
    ekrana_git(sayfa, "Simülasyon", "Takip ve bakım", "SCADA")
    sayfa.get_by_role("button", name="Şimdi oku").click()
    dugme = sayfa.get_by_role("button", name=PLANA)
    dugme.click()
    sayfa.get_by_role("button", name="Vazgeç").click()
    expect(sayfa.get_by_role("tab", name="SCADA")).to_have_attribute("aria-selected", "true")
    dugme.click()
    sayfa.get_by_role("button", name="Uydurma değeri yaz").click()
    expect(sayfa.locator("#gi-gun")).to_be_visible()
