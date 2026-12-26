"""Projeleri kullanıcının klasöründe saklar ve raporları oraya yazar."""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from hesplan import plan_denetimi
from hesplan.ekonomi import degerlendir
from hesplan.ekonomi_rapor import ekonomi_html
from hesplan.iz_rapor import TURLER, formul_csv, izler, kunye_tablosu
from hesplan.kaskat import Kaskat, kaskat_oku
from hesplan.kaskat_rapor import kaskat_html
from hesplan.rapor import html, plan_csv, sayi
from hesplan.senaryo import SenaryoHatasi, senaryo_oku
from hesplan.uygulama import gecmis, senaryolar
from hesplan.uygulama.model import (
    coz,
    ekonomi_girdisi,
    ekonomi_kaydi,
    gelenli_senaryo,
    kaskata_cevir,
    projeye_cevir,
)

UZANTI, PAYLASILAN = ".hes.json", "Paylasilan"
DURUMLAR = {"gecti": "Geçti", "kaldi": "Kaldı", "belirsiz": "Belirsiz", "bilgi": "Bilgi"}
OTOMATIK, ONCEKI_OTOMATIK = "otomatik-kayit.json", "otomatik-kayit.onceki.json"
WINDOWS_ADLARI = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"{a}{i}" for a in ("COM", "LPT") for i in range(10)),
}
ORNEKLER = {
    "tek": "Tek santral, 24 saat",
    "kaskat": "İki santralli kaskat, 48 saat",
    "havza": "İki kolu birleşen dört santral, 48 saat",
    "yatirim": "Yatırım analizi, bir yıl",
}


def ana_klasor() -> Path:
    ozel = os.environ.get("HESPLAN_KLASOR")
    return Path(ozel) if ozel else Path.home() / "HES Planlayici"


def dosya(ad: str) -> Path:
    temiz = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", ad if isinstance(ad, str) else "").strip(" .")[
        :80
    ]
    if not temiz:
        raise SenaryoHatasi("Projeye bir ad verin")
    if temiz.split(".")[0].upper() in WINDOWS_ADLARI:
        temiz += "-proje"
    return ana_klasor() / (temiz + UZANTI)


def listele() -> list[dict]:
    dosyalar = sorted(
        ana_klasor().glob("*" + UZANTI), key=lambda y: y.stat().st_mtime, reverse=True
    )
    return [{"ad": y.name.removesuffix(UZANTI), "zaman": y.stat().st_mtime} for y in dosyalar]


def kaydet(proje: dict, uzerine_yaz: bool, acilan_iz: str | None = None) -> dict:
    """Var olan başka bir projenin üzerine ancak `uzerine_yaz` ile yazar.

    acilan_iz: projenin açıldığı andaki dosya izi. Dosya o zamandan beri başka bir pencerede veya bilgisayarda
    değiştiyse yazmaz, bildirir. Üzerine yazılan kayıt her durumda geçmişe kopyalanır."""
    yol = dosya(proje.get("ad"))
    if yol.exists() and not uzerine_yaz:
        return {"var": True, "ad": yol.name.removesuffix(UZANTI)}
    veri = _metin(proje)
    if yol.exists():
        eski = yol.read_bytes()
        if acilan_iz and eski != veri and gecmis.iz(eski) != acilan_iz:
            return {"var": True, "degisti": True, "ad": yol.name.removesuffix(UZANTI)}
        _eskiyi_sakla(yol)
        if eski != veri:
            gecmis.sakla(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    yaz(yol, veri)
    ad = yol.name.removesuffix(UZANTI)
    return {"var": False, "ad": ad, "yol": str(yol), "iz": gecmis.iz(veri)}


def paylas(proje: dict, sonuclar: bool, fiyatlar: bool) -> dict:
    """Projenin başkasına verilecek kopyasını tek dosya olarak yazar. Açık proje değişmez.

    SCADA cihaz adresleri hiçbir zaman, sonuçlar ve yüklenen fiyat geçmişi ancak istenirse girer."""
    kopya = json.loads(_metin(proje))
    denetle(kopya)
    if not sonuclar:
        kopya["calismalar"], kopya["kosular"] = [], []
    for girdi in (kopya, *(s["girdi"] for s in kopya["senaryolar"] if "girdi" in s)):
        if not fiyatlar:
            girdi.pop("ptf", None)
        if not (sonuclar and fiyatlar):  # saklanan haftalık planda ikisi de vardır
            girdi.pop("haftalar", None)
        for t in girdi.get("tesisler") or []:
            t.pop("scada", None)
    yol = ana_klasor() / PAYLASILAN / dosya(proje.get("ad")).name
    yaz(yol, _metin(kopya))
    klasoru_goster(yol.parent)
    return {"yol": str(yol), "bayt": yol.stat().st_size}


def _eskiyi_sakla(yol: Path) -> None:
    """Eski sürümle yazılmış dosyanın ilk hâli, üzerine yazılmadan önce bir kez kopyalanır."""
    yedek = yol.with_name(yol.name.removesuffix(UZANTI) + ".surum1.json")
    if not yol.exists() or yedek.exists():
        return
    try:
        eski = json.loads(yol.read_text(encoding="utf-8-sig")).get("surum") == 1
    except (ValueError, AttributeError):
        return
    if eski:
        shutil.copy2(yol, yedek)


def ac(ad: str) -> dict:
    return ac_izli(ad)["proje"]


def ac_izli(ad: str) -> dict:
    try:
        veri = dosya(ad).read_bytes()
    except FileNotFoundError:
        raise SenaryoHatasi(f"Proje bulunamadı: {ad}") from None
    return {"proje": coz_metin(veri, dosya(ad).name), "iz": gecmis.iz(veri)}


def oku(yol: Path) -> dict:
    return coz_metin(yol.read_bytes(), yol.name)


def coz_metin(veri: bytes, ad: str) -> dict:
    try:
        return denetle(json.loads(veri.decode("utf-8-sig")))
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise SenaryoHatasi(
            f"{ad} okunamadı, dosya bozulmuş olabilir. Geçmiş ve yedek ekranında eski hâllerine bakın."
        ) from None


def denetle(proje) -> dict:
    """Dışarıdan gelen proje dosyasının ekranda açılabileceğini denetler."""
    try:
        kaskata_cevir(proje)
    except (TypeError, AttributeError, KeyError):  # alan var ama türü yanlış
        raise SenaryoHatasi(
            "Proje dosyasındaki alanlar okunamadı, dosya bozulmuş olabilir"
        ) from None
    proje.setdefault("ekonomi", None)
    try:
        senaryolar.yukselt(proje)
        senaryolar.denetle(proje)
        for s in proje["senaryolar"]:
            if "girdi" in s:
                kaskata_cevir({**s["girdi"], "ad": proje["ad"]})
    except (TypeError, AttributeError, KeyError):
        raise SenaryoHatasi("Proje dosyasındaki senaryolar okunamadı") from None
    return proje


def otomatik_kaydet(proje: dict) -> None:
    """Pencere kapansa da son hâl kaybolmasın diye ayrı bir dosyaya yazar."""
    ana_klasor().mkdir(parents=True, exist_ok=True)
    yaz(ana_klasor() / OTOMATIK, _metin(proje))


def otomatik_ac() -> dict | None:
    """Son çalışma. Dosya bozuksa bir önceki açılıştaki hâli, o da yoksa None (yeni projeyle açılır)."""
    yol, onceki = ana_klasor() / OTOMATIK, ana_klasor() / ONCEKI_OTOMATIK
    for y in (yol, onceki):
        try:
            veri = y.read_bytes()
            proje = coz_metin(veri, y.name)
        except (OSError, ValueError):
            continue
        if y == yol:
            yaz(onceki, veri)
        return proje
    return None


def _metin(proje: dict) -> bytes:
    return json.dumps(proje, ensure_ascii=False).encode()


def yaz(yol: Path, veri: bytes) -> None:
    yol.parent.mkdir(parents=True, exist_ok=True)
    gecici = yol.with_name(yol.name + ".yeni")  # yarıda kalan yazma eski dosyayı bozmasın
    with gecici.open("wb") as f:
        f.write(veri)
        f.flush()
        os.fsync(f.fileno())  # elektrik kesilirse adı değişen dosya boş kalmasın
    gecici.replace(yol)


def _ornek_klasoru() -> Path:
    paket = Path(__file__).resolve().parents[1] / "ornekler"
    return paket if paket.is_dir() else Path(__file__).resolve().parents[3] / "ornekler"


def ornek_ac(ad: str) -> dict:
    klasor = _ornek_klasoru()
    if ad == "tek":
        s = senaryo_oku(klasor / "tek_santral.json")
        return projeye_cevir(Kaskat(s.ad, (s,)))
    if ad == "kaskat":
        return projeye_cevir(kaskat_oku(klasor / "kaskat.json"))
    if ad == "havza":  # uygulamanın kendi proje biçimi; komut satırı tek kol okur
        proje = json.loads((klasor / "havza.json").read_text(encoding="utf-8"))
        return projeye_cevir(kaskata_cevir(proje))
    if ad == "yatirim":
        veri = json.loads((klasor / "yatirim.json").read_text(encoding="utf-8"))
        uretim = veri.pop("uretim")
        s = senaryo_oku(klasor / uretim["senaryo_dosyasi"])
        baslik = veri.pop("ad")
        veri["gelir_gerceklesme_orani"] = uretim["gelir_gerceklesme_orani"]
        return projeye_cevir(Kaskat(baslik, (s,)), veri)
    raise SenaryoHatasi(f"Örnek bulunamadı: {ad}")


def disa_aktar(proje: dict, kayit: dict | None = None) -> Path:
    """HTML raporu, santral başına Excel CSV'sini, formüllerin CSV'sini ve varsa ekonomi raporunu yazar.

    kayit: ekrandaki simülasyonun ad, senaryo, zaman, gelir_tl, kaynaklar ve künyesi."""
    kaskat, plan, ayri, duz = coz(proje)
    klasor = ana_klasor() / (dosya(proje.get("ad")).name.removesuffix(UZANTI) + " - rapor")
    klasor.mkdir(parents=True, exist_ok=True)
    # Aynı adlı önceki rapordan kalan yatırım ve santral dosyası yeni raporun parçası sanılmasın
    # Yalnız uygulamanın yazdığı tam adlar silinir; plan_1_notlar.csv gibi dosyalar kullanıcınındır
    for eski in klasor.iterdir():
        if re.fullmatch(r"ekonomi\.html|plan_[1-9][0-9]?\.csv", eski.name) and eski.is_file():
            eski.unlink()
    kayit = kayit or {}
    ekonomi = proje.get("ekonomi") and ekonomi_kaydi(proje, proje["ekonomi"])
    adimlar = izler(kaskat, plan.santraller, plan.ustten_gelen_m3s, ekonomi)
    ek = (adimlar, kunye_tablosu(_kunye(proje, kaskat, plan, kayit)))
    if len(kaskat.santraller) == 1:
        metin = html(kaskat.santraller[0], plan.santraller[0], duz.santraller[0], *ek)
    else:
        metin = kaskat_html(kaskat, plan, ayri, duz, *ek)
    formul_csv(adimlar, kayit.get("kaynaklar", []), klasor / "formuller.csv")
    (klasor / "rapor.html").write_text(metin, encoding="utf-8")
    for i, sonuc in enumerate(plan.santraller):
        plan_csv(gelenli_senaryo(kaskat, plan, i), sonuc, klasor / f"plan_{i + 1}.csv")
    if proje.get("ekonomi"):
        girdi = ekonomi_girdisi(proje)
        ana, d = degerlendir(girdi.ana), degerlendir(girdi.duz) if girdi.duz else None
        (klasor / "ekonomi.html").write_text(ekonomi_html(girdi, ana, d), encoding="utf-8")
    return klasor


def _kunye(proje: dict, kaskat, plan, kayit: dict) -> list[tuple[str, str]]:
    kunye, denetim = kayit.get("kunye") or {}, plan_denetimi.denetle(kaskat, plan)
    motor = kunye.get("motor") or senaryolar.MOTOR
    satirlar = [
        ("Proje", proje["ad"]),
        ("Senaryo", kayit.get("senaryo") or "yazılmadı"),
        (
            "Simülasyon",
            f"{kayit['ad']}, {kayit['zaman']}" if kayit.get("zaman") else "kaydedilmemiş plan",
        ),
        (
            "Hesap motoru",
            f"Sürüm {motor['surum']}, {motor['cozucu']}, kod izi {motor['parmak_izi']}",
        ),
        ("Çözüm yöntemi", denetim["yontem"]),
    ]
    if motor["parmak_izi"] != senaryolar.MOTOR["parmak_izi"]:
        fark = f"formüllerin sayıları bu raporu yazan motorla ({senaryolar.MOTOR['parmak_izi']}) bulundu"
        satirlar.append(
            ("Uyarı", f"Kayıt başka bir motorla çözülmüş; {fark}, orijinal iz değildir.")
        )
    if kunye.get("ozet"):
        satirlar.append(("Kaydın parmak izi", kunye["ozet"]))
    for m in denetim["maddeler"]:
        satirlar.append((f"Denetim: {m['ad']}", f"{DURUMLAR[m['durum']]}. {m['aciklama']}"))
    for tur, ad, metin in kayit.get("kaynaklar", []):
        satirlar.append((f"Veri: {ad}", f"{TURLER[tur]}. {metin}"))
    gelir = kayit.get("gelir_tl")
    if gelir is not None and abs(gelir - plan.gelir_tl) > 1e-6 * max(1.0, abs(gelir)):
        fark = f"{sayi(gelir)} TL kayıtta, {sayi(plan.gelir_tl)} TL bu raporda"
        satirlar.append(("Uyarı", f"Rapor için yeniden çözülen plan kayıtla aynı değil: {fark}."))
    return satirlar


def rapor_klasoru(proje_adi: str) -> Path:
    klasor = ana_klasor() / (dosya(proje_adi).name.removesuffix(UZANTI) + " - rapor")
    klasor.mkdir(parents=True, exist_ok=True)
    return klasor


def dosya_adi(ad: str) -> str:
    """Kullanıcının yazdığı başlıktan, her işletim sisteminde geçerli dosya adı."""
    temiz = re.sub(r"[^\w .,()%-]+", " ", ad).strip(" .")[:100]
    return re.sub(r" +", " ", temiz) or "dosya"


def cizim_yaz(proje_adi: str, ad: str, uzanti: str, veri: bytes) -> Path:
    """Grafiğin resmini rapor klasörüne yazar."""
    if uzanti not in ("png", "svg"):
        raise SenaryoHatasi("Dosya türü geçersiz")
    yol = rapor_klasoru(proje_adi) / f"{dosya_adi(ad)}.{uzanti}"
    yol.write_bytes(veri)
    return yol


def belge_yaz(proje_adi: str, ad: str, metin: str) -> Path:
    """Tek dosyayı rapor klasörüne yazar. Uzantı yalnız html, csv veya json olabilir."""
    if Path(ad).name != ad or Path(ad).suffix not in (".html", ".csv", ".json") or "\\" in ad:
        raise SenaryoHatasi("Dosya adı geçersiz")
    klasor = rapor_klasoru(proje_adi)
    # Excel Türkçe harfleri tanısın diye CSV'nin başına BOM konur
    kod = "utf-8-sig" if ad.endswith(".csv") else "utf-8"
    (klasor / ad).write_text(metin, encoding=kod, newline="")
    return klasor / ad


def klasoru_goster(klasor: Path) -> None:
    klasor.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(klasor)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(klasor)])
