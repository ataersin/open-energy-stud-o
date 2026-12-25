"""Projenin eski hâllerini saklar, bütün projeleri tek dosyaya yedekler ve yedekten geri alır.

Kurallar: docs/kararlar/0044-gecmis-ve-yedek.md
"""

import base64
import binascii
import hashlib
import io
import json
import re
import zipfile
from datetime import datetime
from pathlib import Path

from hesplan.denetim import SenaryoHatasi
from hesplan.uygulama import depo, senaryolar

GECMIS, YEDEKLER, DIZIN, LISTE = "Gecmis", "Yedekler", "dizin.json", "yedek.json"
EN_YENI = 30  # hepsi tutulan son hâl sayısı
EN_COK_GUN = 90  # daha eskilerden, her günün son hâli tutulan gün sayısı
EN_BUYUK_YEDEK = 1_000_000_000  # açılmış boyut, bayt
NO = re.compile(r"\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d(_\d+)?")


def iz(veri: bytes) -> str:
    return hashlib.sha256(veri).hexdigest()


def _govde(yol: Path) -> str:
    return yol.name.removesuffix(depo.UZANTI)


def _klasor(ad: str) -> Path:
    return depo.ana_klasor() / GECMIS / _govde(depo.dosya(ad))


def _dizin(klasor: Path) -> dict:
    try:
        d = json.loads((klasor / DIZIN).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):  # dizin yalnız kolaylıktır, dosyalardan yeniden kurulur
        return {}


def ozet(veri: bytes) -> dict | None:
    """Listede gösterilen sayılar; okunamayan dosyada None."""
    try:
        p = json.loads(veri.decode("utf-8-sig"))
        return {
            "santral": len(p["santraller"]),
            "hacim_hm3": sum(s["rezervuar"]["maks_hm3"] for s in p["santraller"]),
            "turbin_m3s": sum(s["santral"]["turbin_maks_m3s"] for s in p["santraller"]),
            "senaryo": len(p.get("senaryolar") or [0]),
            "simulasyon": len(p.get("calismalar") or []),
        }
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def sakla(yol: Path) -> str | None:
    """Üzerine yazılacak kaydı geçmişe kopyalar. Bozuk dosya da saklanır; numarasını döner."""
    veri, klasor = yol.read_bytes(), depo.ana_klasor() / GECMIS / _govde(yol)
    klasor.mkdir(parents=True, exist_ok=True)
    taban = datetime.fromtimestamp(yol.stat().st_mtime).strftime("%Y-%m-%d_%H-%M-%S")
    no, k = taban, 1
    while (hedef := klasor / (no + depo.UZANTI)).exists():
        if hedef.read_bytes() == veri:
            return no
        no, k = f"{taban}_{k}", k + 1
    depo.yaz(hedef, veri)
    dizin = _dizin(klasor)
    dizin[no] = {"ozet": ozet(veri)}
    _buda(klasor, dizin)
    depo.yaz(klasor / DIZIN, json.dumps(dizin, ensure_ascii=False).encode())
    return no


def _sira(no: str) -> tuple[str, int]:
    return no[:19], int(no[20:] or 0)


def _numaralar(klasor: Path) -> list[str]:
    adlar = [_govde(y) for y in klasor.glob("*" + depo.UZANTI)] if klasor.is_dir() else []
    return sorted((a for a in adlar if NO.fullmatch(a)), key=_sira, reverse=True)


def _buda(klasor: Path, dizin: dict) -> None:
    """İşaretliler silinmez. Kalanlardan en yeni EN_YENI hâl ve EN_COK_GUN günün son hâli tutulur."""
    gunler = set()
    adaylar = [n for n in _numaralar(klasor) if not dizin.get(n, {}).get("isaret")]
    for no in adaylar[EN_YENI:]:
        if no[:10] in gunler or len(gunler) >= EN_COK_GUN:
            (klasor / (no + depo.UZANTI)).unlink()
            dizin.pop(no, None)
        gunler.add(no[:10])


def listele(ad: str) -> dict:
    yol, klasor = depo.dosya(ad), _klasor(ad)
    dizin, haller = _dizin(klasor), []
    for no in _numaralar(klasor):
        kayit = dizin.get(no) or {"ozet": ozet((klasor / (no + depo.UZANTI)).read_bytes())}
        haller.append({"no": no, "isaret": kayit.get("isaret", ""), "ozet": kayit.get("ozet")})
    simdi = None
    if yol.exists():
        zaman = datetime.fromtimestamp(yol.stat().st_mtime).strftime("%Y-%m-%d_%H-%M-%S")
        simdi = {"no": zaman, "ozet": ozet(yol.read_bytes())}
    return {"simdi": simdi, "haller": haller, "klasor": str(klasor)}


def _hal(ad: str, no: str) -> Path:
    yol = _klasor(ad) / (str(no) + depo.UZANTI)
    if not NO.fullmatch(str(no)) or not yol.is_file():
        raise SenaryoHatasi("Bu eski hâl bulunamadı. Listeyi yenileyin.")
    return yol


def ac(ad: str, no: str) -> dict:
    return depo.oku(_hal(ad, no))


def isaretle(ad: str, no: str, metin: str) -> dict:
    """Metin verilen hâl budanmaz; boş metin işareti kaldırır."""
    yol = _hal(ad, no)
    dizin = _dizin(yol.parent)
    kayit = dizin.get(no) or {"ozet": ozet(yol.read_bytes())}
    kayit["isaret"] = " ".join(str(metin).split())[:80]
    dizin[no] = kayit
    depo.yaz(yol.parent / DIZIN, json.dumps(dizin, ensure_ascii=False).encode())
    return listele(ad)


def farklar(ad: str, no: str, proje: dict) -> list[dict]:
    """Eski hâlden ekrandaki projeye değişen girdiler."""
    return senaryolar.farklar(ac(ad, no), proje)


# ---- Yedek ----
def _yedeklenecekler(kok: Path) -> list[Path]:
    """Yalnız proje dosyaları. EPİAŞ girişi ve indirilmiş haritalar yedeğe girmez."""
    projeler = [*kok.glob("*" + depo.UZANTI), *kok.glob("*.surum1.json")]
    return sorted([*projeler, *(kok / GECMIS).glob("*/*.json")])


def yedekle() -> dict:
    """Bütün projeleri ve geçmişlerini tek zip dosyasına yazar, sonra dosyayı okuyup denetler."""
    kok = depo.ana_klasor()
    dosyalar = _yedeklenecekler(kok)
    adet = len(depo.listele())
    if not adet:
        raise SenaryoHatasi("Yedeklenecek kayıtlı proje yok. Önce projeyi kaydedin.")
    akis, izler = io.BytesIO(), {}
    with zipfile.ZipFile(akis, "w", zipfile.ZIP_DEFLATED) as z:
        for y in dosyalar:
            veri, ad = y.read_bytes(), y.relative_to(kok).as_posix()
            izler[ad] = iz(veri)
            z.writestr(ad, veri)
        z.writestr(LISTE, json.dumps({"bicim": 1, "izler": izler}, ensure_ascii=False))
    klasor = kok / YEDEKLER
    klasor.mkdir(parents=True, exist_ok=True)
    yol = klasor / f"HES-yedek-{datetime.now():%Y-%m-%d_%H-%M-%S}.zip"
    depo.yaz(yol, akis.getvalue())
    _yedegi_oku(yol.read_bytes())
    return {"yol": str(yol), "ad": yol.name, "proje": adet, "bayt": yol.stat().st_size}


def yedekler() -> list[dict]:
    klasor = depo.ana_klasor() / YEDEKLER
    dosyalar = sorted(klasor.glob("*.zip"), key=lambda y: y.name, reverse=True)
    return [{"ad": y.name, "bayt": y.stat().st_size, "zaman": y.stat().st_mtime} for y in dosyalar]


def _yedegi_oku(veri: bytes) -> dict[str, bytes]:
    """Dosya adı -> içerik. Tek bir dosyanın izi bile tutmazsa yedek reddedilir."""
    try:
        with zipfile.ZipFile(io.BytesIO(veri)) as z:
            if sum(b.file_size for b in z.infolist()) > EN_BUYUK_YEDEK:
                raise SenaryoHatasi("Yedek dosyası çok büyük")
            izler = json.loads(z.read(LISTE))["izler"]
            icerik = {ad: z.read(ad) for ad in izler}
            saglam = all(iz(v) == izler[ad] for ad, v in icerik.items())
    except (zipfile.BadZipFile, KeyError, ValueError, TypeError, AttributeError, OSError):
        raise SenaryoHatasi(
            "Bu dosya HES Planlayıcı yedeği değil veya bozulmuş. Hiçbir proje değişmedi."
        ) from None
    if not saglam:
        raise SenaryoHatasi("Yedek dosyası bozulmuş. Hiçbir proje değişmedi.")
    return icerik


def geri_al(ad: str | None = None, veri_b64: str | None = None) -> list[dict]:
    """Yedekteki projeleri klasöre ekler; var olan kaydın üzerine yazmaz.

    Aynı adda farklı bir proje varsa yedekteki, adına tarih eklenerek ayrı kaydedilir."""
    if veri_b64 is None:
        if Path(str(ad)).name != ad or not ad.endswith(".zip"):
            raise SenaryoHatasi("Yedek dosyasının adı geçersiz")
        yol = depo.ana_klasor() / YEDEKLER / ad
        if not yol.is_file():
            raise SenaryoHatasi(f"Yedek bulunamadı: {ad}")
        veri = yol.read_bytes()
    else:
        try:
            veri = base64.b64decode(veri_b64, validate=True)
        except (binascii.Error, ValueError):
            raise SenaryoHatasi("Yedek dosyası okunamadı") from None
    icerik, sonuc = _yedegi_oku(veri), []
    for dosya_adi, govde in icerik.items():
        if "/" in dosya_adi or "\\" in dosya_adi or not dosya_adi.endswith(depo.UZANTI):
            continue
        ilk = dosya_adi.removesuffix(depo.UZANTI)
        sonuc.append({"ad": ilk, **_projeyi_ekle(ilk, govde, icerik)})
    if not sonuc:
        raise SenaryoHatasi("Yedekte proje yok")
    return sonuc


def _projeyi_ekle(ad: str, govde: bytes, icerik: dict[str, bytes]) -> dict:
    hedef = depo.dosya(ad)
    if hedef.exists() and hedef.read_bytes() == govde:
        return {"durum": "ayni"}
    try:
        proje = depo.coz_metin(govde, ad)
    except SenaryoHatasi:
        return {"durum": "okunamadi"}
    if not hedef.exists():
        depo.yaz(hedef, govde)
        _gecmisi_ekle(ad, icerik)
        return {"durum": "geldi", "yeni_ad": ad}
    k = 1
    while True:  # aynı yedek ikinci kez geri alınırsa kopya çoğalmaz
        yeni = f"{ad[:60]} (yedekten{'' if k == 1 else f' {k}'})"
        hedef = depo.dosya(yeni)
        yazilan = json.dumps(proje | {"ad": yeni}, ensure_ascii=False).encode()
        if not hedef.exists():
            depo.yaz(hedef, yazilan)
            return {"durum": "ayri", "yeni_ad": yeni}
        if hedef.read_bytes() == yazilan:
            return {"durum": "ayni"}
        k += 1


def _gecmisi_ekle(ad: str, icerik: dict[str, bytes]) -> None:
    klasor = _klasor(ad)
    if klasor.exists():
        return
    on_ek = f"{GECMIS}/{ad}/"
    for dosya_adi, govde in icerik.items():
        son = dosya_adi.removeprefix(on_ek)
        if son == dosya_adi or not (son == DIZIN or NO.fullmatch(son.removesuffix(depo.UZANTI))):
            continue
        klasor.mkdir(parents=True, exist_ok=True)
        depo.yaz(klasor / son, govde)
