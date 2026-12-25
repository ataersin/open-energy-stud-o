"""Uygulamayı kendi penceresinde, olmazsa tarayıcıda açar."""

import argparse
import logging
import sys
import time
import webbrowser
from pathlib import Path

from hesplan.uygulama import belge, guncelleme, veri_dosyasi
from hesplan.uygulama.depo import ana_klasor, otomatik_ac
from hesplan.uygulama.sunucu import ISLEMLER, Sunucu

gunluk = logging.getLogger(__name__)
BASLIK = "HES Planlayıcı"
SESSIZLIK_S = 300  # tarayıcı sekmesi kapandıktan sonra sunucunun beklediği süre

BAS = "document.querySelector('#calistir').click()"
SAATLIK_SEC = (  # sol alttaki kutuda saatlik modeli seçer
    "(() => { const s = document.querySelector('#hesap-sec'); s.value = 'saatlik';"
    " s.dispatchEvent(new Event('change', { bubbles: true })); })()"
)


def main(argumanlar: list[str] | None = None) -> int:
    ayristirici = argparse.ArgumentParser(prog="hesplan ac", description="Uygulamayı açar.")
    ayristirici.add_argument("--tarayici", action="store_true", help="tarayıcıda aç")
    ayristirici.add_argument("--kendini-dene", metavar="DOSYA", help=argparse.SUPPRESS)
    secim = ayristirici.parse_args(argumanlar)
    _gunluk()
    sunucu = Sunucu()
    sunucu.baslat()
    if secim.kendini_dene:
        return 0 if _pencerede(sunucu, Path(secim.kendini_dene)) else 1
    if secim.tarayici or not _pencerede(sunucu):
        _tarayicida(sunucu)
    sunucu.shutdown()
    return 0


def _gunluk() -> None:
    klasor = ana_klasor()
    klasor.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=klasor / "gunluk.txt", encoding="utf-8", format="%(asctime)s %(message)s"
    )


def _pencerede(sunucu: Sunucu, deneme: Path | None = None) -> bool:
    try:
        import webview
    except ImportError:
        return False
    try:
        pencere = webview.create_window(
            BASLIK, sunucu.adres, width=1320, height=860, min_size=(900, 600), maximized=True
        )
        guncelleme.kapat = pencere.destroy
        # Windows'ta eski Internet Explorer motoruna düşmesin
        is_ = (_kendini_dene, (pencere, deneme)) if deneme else ()
        webview.start(*is_, gui="edgechromium" if sys.platform == "win32" else None)
    except Exception:  # noqa: BLE001 - neden ne olursa olsun tarayıcıyla devam edilir
        gunluk.exception("Pencere açılamadı, tarayıcı kullanılacak")
        return False
    return True


def _kendini_dene(pencere, dosya: Path) -> None:
    """Paket denemesi: gerçek pencerede önce günlük planı, sonra saatlik modeli çözdürür."""

    def bekle(kosul) -> bool:
        son = time.monotonic() + 60
        while time.monotonic() < son:
            if kosul():
                return True
            time.sleep(0.5)
        return False

    calismalar = lambda: (otomatik_ac() or {"calismalar": None})["calismalar"]
    planlar, takvim = [], ISLEMLER["takvim"]

    def izlenen_takvim(istek):
        planlar.append(takvim(istek))
        return planlar[-1]

    ISLEMLER["takvim"] = izlenen_takvim
    durum = "sayfa açılmadı"
    if bekle(lambda: calismalar() is not None):
        pencere.run_js(BAS)
        durum = "günlük plan hesaplanmadı"
        if bekle(lambda: planlar):
            pencere.run_js(SAATLIK_SEC)
            pencere.run_js(BAS)
            durum = "tamam" if bekle(calismalar) else "saatlik plan kaydedilmedi"
    if durum == "tamam":
        durum = _belge_dene()
    dosya.write_text(durum, encoding="utf-8")
    time.sleep(8)  # bu sırada ekran görüntüsü alınır
    pencere.destroy()


def _belge_dene() -> str:
    """Pakete giren PDF ve Excel kitaplıkları gerçekten yazıp okuyabiliyor mu?"""
    parcalar = [{"tur": "tablo", "baslik": ["Güç (MW)"], "satirlar": [["12,5"]]}]
    ornek = {"baslik": "Deneme", "bolumler": [{"ad": "Ölçüm", "parcalar": parcalar}]}
    try:
        if not belge.pdf(ornek).startswith(b"%PDF"):
            return "PDF raporu yazılamadı"
        okunan = veri_dosyasi.oku("deneme.xlsx", belge.xlsx(ornek))
    except Exception as hata:  # noqa: BLE001 - paket denemesi nedeni yazar
        return f"rapor yazılamadı: {hata!r}"
    hucreler = [h for s in okunan for satir in s["satirlar"] for h in satir]
    return "tamam" if 12.5 in hucreler else "Excel dosyası geri okunamadı"


def _tarayicida(sunucu: Sunucu) -> None:
    if sys.stdout:
        print(f"Uygulama tarayıcıda açılıyor: {sunucu.adres}\nKapatmak için Ctrl+C.")
    webbrowser.open(sunucu.adres)
    try:
        while time.monotonic() - sunucu.son_istek < SESSIZLIK_S:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
