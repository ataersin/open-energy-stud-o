"""Geçmiş saatlik PTF'den gelecek günlerin fiyat tahmini ve tahminin hata payı.

Kurallar: docs/kararlar/0006-fiyat-tahmini.md
"""

import csv
import io
import re
import zipfile
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from xml.etree import ElementTree

import numpy as np

from hesplan import sayi, tatil
from hesplan.denetim import SenaryoHatasi
from hesplan.kaskat import Kaskat, simule_kaskat
from hesplan.planlayici import CozumYok, planla_kaskat

TR = timezone(timedelta(hours=3))
EN_AZ_GUN = 14
RIDGE_EN_AZ_GUN = 42
RIDGE_UFUK_GUN = 31
AZAMI_FIYAT_TL_MWH = 4500  # EPDK kararı 14459, 4 Nisan 2026'dan beri; kullanıcı değiştirir
# Bütün saatler modelinin (gün, ceza) çiftleri; seçimi docs/kararlar/0055'te
GENIS_PENCERELER = ((56, 0.3), (84, 0.3), (180, 0.1), (364, 0.05), (500, 0.03))
ILERI_GUN = 7  # rüzgâr ve güneş en çok bu kadar gün ilerisi için alınır
UZAK_AYAR_GUN = (42, 140)  # uzak günün tahminini ayarlamak için en az ve en çok ortak gün
ILERI_GELIR_PAYI = 0.005  # ileri veri, pahalı saatlerin gelirini bundan çok düşürüyorsa kullanılmaz
EK_GECIKME = (0, 1, 7)  # yük, rüzgâr ve güneş tahmininin o günkü, dünkü ve geçen haftaki değeri
SAATLIK_ADI = {"yuk": "Yük tahmini", "ruzgar": "Rüzgâr tahmini", "gunes": "Güneş tahmini"}
PENCERELER = (56, 119, 371)  # kapsamlı modelin öğrendiği son gün sayıları; tahminleri ortalanır
# Etken %1 artınca fiyatın yüzde kaç değiştiği. Varsayım; veri yapıştırılırsa ondan ölçülür
ESNEKLIK = {"gaz": 0.35, "talep": 1.0, "su": -0.2, "kur": 0.3}
ETKEN_ADI = {
    "gaz": "Doğal gaz fiyatı",
    "talep": "Elektrik talebi",
    "su": "Barajlardaki su",
    "kur": "Dolar kuru",
}
EN_UZUN_BOSLUK = 3  # saat; bundan kısa boşluk komşu değerlerle doldurulur


@dataclass(frozen=True)
class Gecmis:
    """Tam günlerden oluşan saatlik fiyatlar: gün x 24, TL/MWh."""

    ilk_gun: datetime
    fiyat: np.ndarray
    etken: dict[str, np.ndarray] = field(
        default_factory=dict
    )  # günlük değerler, geçmişle aynı boyda
    ayar: dict = field(default_factory=dict)
    # Saatlik yük, rüzgâr ve güneş tahminleri: gün x 24. Geçmişten uzundur; fazlası gelecek günlerdir.
    # Bilinmeyen gün nan'dır.
    saatlik: dict[str, np.ndarray] = field(default_factory=dict)
    # Aynı verilerin daha erken yapılmış tahminleri: k x gün x 24. k. sıra, tahminin k. gününü (sıfırdan)
    # tahminin yapıldığı gün bilinen hâliyle, ham olarak verir. Geçmişteki deneme de ileri günleri buradan okur.
    erken: dict[str, np.ndarray] = field(default_factory=dict)

    @property
    def bilinen_gun(self) -> int:
        """Saatlik tahminleri elde olan gelecek gün sayısı."""
        n = len(self.fiyat)
        return max((len(x) for x in self.saatlik.values()), default=n) - n

    @property
    def son(self) -> datetime:
        """Geçmişin bittiği, tahminin başladığı gece yarısı."""
        return self.ilk_gun + timedelta(days=len(self.fiyat))


# ---- Okuma ----
_TARIH = re.compile(r"\b(\d{1,2})[./](\d{1,2})[./](\d{4})\b|\b(\d{4})-(\d{2})-(\d{2})(?!\d)")
_SAAT = re.compile(r"(?<!\d)(\d{1,2}):(\d{2})(?::\d{2})?(?:[+-]\d{2}:?\d{2})?")
_PARA = re.compile(r"^(?:₺|TL)|(?:₺|TL(?:/MWh)?)$", re.IGNORECASE)
_BINLIK_BOSLUK = re.compile(r"(?<=\d)[\u00a0\u202f](?=\d{3})")
_DEGER_YOK = {"nan", "inf", "infinity", "null", "none", "yok", "na", "n/a"}


def _fiyat_hucresi(kalan: str, no: int) -> str:
    """Satırın tarih ve saatten sonraki ilk alanı. Alan yeriyle bulunur, sayıya benzemesiyle değil:
    fiyat boş veya bozuksa yandaki sütun fiyat sanılmasın."""
    kalan = _BINLIK_BOSLUK.sub("", kalan)
    sutunlu = re.search(r"[;|\t]", kalan)
    if sutunlu:
        kalan = re.sub(r"(?<=\d) (?=\d{3}(?!\d))", "", re.split(r"[;|\t]", kalan)[0])
    parcalar = [x for x in (_PARA.sub("", x) for x in re.split(r"[\s\"']+", kalan)) if x]
    if not sutunlu and re.match(r"[-−]?\d{1,3} \d{3}(?:[.,]\d+)?(?: |$)", " ".join(parcalar[:2])):
        raise SenaryoHatasi(
            f"{no}. satır: {' '.join(parcalar[:2])!r} tek sayı mı iki sütun mu belli değil. "
            "Binlik boşluğu silin veya sütunları noktalı virgülle ayırın"
        )
    return parcalar[0] if parcalar else ""


def metinden(metin: str, baslangic: str | None = None) -> dict:
    """Yapıştırılan metni okur: tarih, saat ve fiyat sütunları veya yalnız fiyat sütunu.

    Yalnız fiyat varsa `baslangic` ilk saatin zamanıdır.
    """
    tablo = saatlik_tablo(metin)
    if tablo.get("ptf"):
        return _seri_kur(tablo["ptf"], [])
    kayitlar, notlar = {}, []
    satirlar = [x for x in metin.lstrip("\ufeff").splitlines() if x.strip()]
    tarihsiz = []
    for no, satir in enumerate(satirlar, 1):
        tarih = _TARIH.search(satir)
        saat = (
            _SAAT.search(satir[: tarih.start()] + " " * len(tarih[0]) + satir[tarih.end() :])
            if tarih
            else None
        )
        kalan = satir
        if tarih:
            # Tarihe ve saate bitişik virgül sütun ayırıcıdır; ayrı duran ",5" ise sayıdır
            kalan = satir[max(tarih.end(), saat.end() if saat else 0) :]
            kalan = re.sub(r"""^["']?(?:,|[^\S\t]*[;|\t])?""", "", kalan)
        hucre = _fiyat_hucresi(kalan, no)
        bozuk = hucre.lstrip("+-−").lower() in _DEGER_YOK
        if tarih is None and no == 1 and not bozuk and re.match(r"$|[^\W\d_]|\(", hucre):
            continue  # başlık
        if not hucre:
            raise SenaryoHatasi(f"{no}. satırda fiyat bulunamadı: {satir.strip()[:60]!r}")
        deger = _sayi_oku(hucre, no)
        if tarih is None:
            tarihsiz.append(deger)
            continue
        if saat is None:
            raise SenaryoHatasi(f"{no}. satırda saat bulunamadı: {satir.strip()[:60]!r}")
        g, a, y, y2, a2, g2 = tarih.groups()
        try:
            zaman = datetime(int(y or y2), int(a or a2), int(g or g2), int(saat[1]), tzinfo=TR)
        except ValueError:
            raise SenaryoHatasi(f"{no}. satırdaki tarih geçersiz") from None
        if saat[2] != "00":
            raise SenaryoHatasi(f"{no}. satır: fiyatlar saat başı olmalı")
        if zaman in kayitlar:
            raise SenaryoHatasi(f"{zaman:%d.%m.%Y %H:%M} iki kez geçiyor")
        kayitlar[zaman] = deger
    if tarihsiz and kayitlar:
        raise SenaryoHatasi("Bazı satırlarda tarih var, bazılarında yok")
    if tarihsiz:
        if not baslangic:
            raise SenaryoHatasi("Yalnız fiyat yapıştırdınız; ilk fiyatın tarihini yazın")
        ilk = _gece_yarisi(baslangic)
        kayitlar = {ilk + timedelta(hours=i): x for i, x in enumerate(tarihsiz)}
    if not kayitlar:
        raise SenaryoHatasi("Yapıştırılan metinde fiyat yok")

    return _seri_kur(kayitlar, notlar)


def _seri_kur(kayitlar: dict, notlar: list) -> dict:
    """Saat saat kayıtlardan tam günlerden oluşan geçmiş; kısa boşluklar doldurulur."""
    ilk, son = min(kayitlar), max(kayitlar)
    adet = int((son - ilk) / timedelta(hours=1)) + 1
    seri = np.full(adet, np.nan)
    for zaman, x in kayitlar.items():
        seri[int((zaman - ilk) / timedelta(hours=1))] = x
    bos = np.isnan(seri)
    if bos.any():
        uzunluk = 0
        for i, b in enumerate(bos):
            uzunluk = uzunluk + 1 if b else 0
            if uzunluk > EN_UZUN_BOSLUK:
                raise SenaryoHatasi(
                    f"{ilk + timedelta(hours=i - uzunluk + 1):%d.%m.%Y %H:%M} sonrasında "
                    f"{EN_UZUN_BOSLUK} saatten uzun boşluk var"
                )
        seri[bos] = np.interp(np.flatnonzero(bos), np.flatnonzero(~bos), seri[~bos])
        notlar.append(f"{int(bos.sum())} eksik saat, komşu saatlerin ortalamasıyla dolduruldu.")
    if ilk.hour:
        seri = seri[24 - ilk.hour :]
        ilk += timedelta(hours=24 - ilk.hour)
        notlar.append("İlk gün eksik saatli olduğu için alınmadı.")
    if len(seri) % 24:
        seri = seri[: len(seri) - len(seri) % 24]
        notlar.append("Son gün eksik saatli olduğu için alınmadı.")
    if not len(seri):
        raise SenaryoHatasi("En az bir tam gün, 24 saatlik fiyat gerekli")
    return {
        "ilk_gun": ilk.isoformat(timespec="minutes"),
        "fiyat_tl_mwh": seri.tolist(),
        "notlar": notlar,
    }


# Başlıktan sütun tanıma; para birimi TL olmayan fiyat sütunu alınmaz
_SUTUN = {
    "ptf": r"ptf|piyasa takas|mcp|fiyat",
    "yuk": r"yük|load|\blep\b|talep tahmin",
    "ruzgar": r"rüzg|ruzg|wind",
    "gunes": r"güneş|gunes|solar",
}


def saatlik_tablo(metin: str) -> dict[str, dict[datetime, float]]:
    """Başlığı olan saatlik tablodaki PTF, yük, rüzgâr ve güneş sütunları; tanınmıyorsa boş sözlük."""
    satirlar = [x for x in metin.lstrip("\ufeff").splitlines() if x.strip()]
    if len(satirlar) < 2:
        return {}
    bas = next(
        (i for i, x in enumerate(satirlar[:15]) if re.search(r"tarih|date", x, re.IGNORECASE)), None
    )
    if bas is None:
        return {}
    ayrac = next((a for a in "\t;," if a in satirlar[bas]), None)
    if ayrac is None:
        return {}
    tablo = list(csv.reader(satirlar[bas:], delimiter=ayrac))
    basliklar = [b.strip().replace("İ", "i").lower() for b in tablo[0]]
    sutun = {}
    for i, b in enumerate(basliklar):
        if re.search(r"usd|eur|dolar|avro|tarih|date|saat", b):
            continue
        ad = next((k for k, x in _SUTUN.items() if re.search(x, b)), None)
        if ad:
            sutun.setdefault(ad, i)
    sonuc = {ad: {} for ad in sutun}
    zaman_sutunu = [i for i, b in enumerate(basliklar) if re.search(r"tarih|date|saat|hour", b)]
    for no, satir in enumerate(tablo[1:], bas + 2):
        yazi = " ".join(satir[i] for i in zaman_sutunu if i < len(satir))
        tarih = _TARIH.search(yazi)
        if not tarih:  # toplam veya açıklama satırı
            continue
        kalan = _TARIH.sub(" ", yazi, count=1).replace("T", " ")
        saat = _SAAT.search(kalan) or re.search(r"\b(\d{1,2})()\b", kalan)
        g, a, y, y2, a2, g2 = tarih.groups()
        if saat is None and not kalan.strip():  # Excel gece yarısını yalnız tarih gösterir
            saat = _SAAT.search("00:00")
        if not saat or saat[2] not in ("00", ""):
            raise SenaryoHatasi(f"{no}. satırda saat okunamadı; tablo saatlik olmalı")
        try:
            zaman = datetime(int(y or y2), int(a or a2), int(g or g2), int(saat[1]), tzinfo=TR)
        except ValueError:
            raise SenaryoHatasi(f"{no}. satırdaki tarih veya saat geçersiz") from None
        for ad, i in sutun.items():
            hucre = satir[i].strip() if i < len(satir) else ""
            if hucre in ("", "-", "null"):
                continue
            if zaman in sonuc[ad]:
                raise SenaryoHatasi(f"{zaman:%d.%m.%Y %H:%M} iki kez geçiyor")
            sonuc[ad][zaman] = _sayi_oku(hucre, no, binlik=ad != "ptf")
    return {ad: x for ad, x in sonuc.items() if x}


def dosya_metni(ad: str, veri: bytes) -> str:
    """CSV veya Excel (.xlsx) dosyasının ilk sayfası, sekmeyle ayrılmış metin olarak."""
    if veri[:2] == b"PK":
        return _xlsx_metni(ad, veri)
    if veri[:4] == b"\xd0\xcf\x11\xe0":
        raise SenaryoHatasi(f"{ad}: eski .xls biçimi okunamıyor. Excel'de .xlsx olarak kaydedin")
    if veri[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return veri.decode("utf-16", "replace")
    try:
        return veri.decode("utf-8-sig")
    except UnicodeDecodeError:
        return veri.decode("cp1254", "replace")


EN_BUYUK_SAYFA = 200_000_000


def _xlsx_metni(ad: str, veri: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(veri)) as z:
            adlar = z.namelist()
            sayfa = min(
                (x for x in adlar if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", x)),
                key=lambda x: int(re.sub(r"\D", "", x)),
            )
            gerekli = [x for x in ("xl/sharedStrings.xml", sayfa) if x in adlar]
            if sum(z.getinfo(x).file_size for x in gerekli) > EN_BUYUK_SAYFA:
                raise SenaryoHatasi(f"{ad}: dosya çok büyük")
            ham = {x: z.read(x) for x in gerekli}
        if any(b"<!DOCTYPE" in x[:2000] for x in ham.values()):
            raise ValueError
        ortak = []
        if "xl/sharedStrings.xml" in ham:
            for si in ElementTree.fromstring(ham["xl/sharedStrings.xml"]):
                ortak.append("".join(t.text or "" for t in si.iter() if t.tag.endswith("}t")))
        satirlar = []
        for satir in ElementTree.fromstring(ham[sayfa]).iter():
            if not satir.tag.endswith("}row"):
                continue
            hucreler = {}
            for sira, h in enumerate(satir):
                harf = re.match(r"[A-Z]+", h.get("r") or "")
                yer = sira
                if harf:
                    yer = 0
                    for c in harf[0]:
                        yer = 26 * yer + ord(c) - 64
                    yer -= 1
                tur, deger = h.get("t"), next((x.text for x in h if x.tag.endswith("}v")), None)
                if tur == "s" and deger is not None:
                    deger = ortak[int(deger)]
                elif tur == "inlineStr":
                    deger = "".join(t.text or "" for t in h.iter() if t.tag.endswith("}t"))
                elif deger is not None and tur in (None, "n"):
                    deger = _Sayi(deger)
                hucreler[yer] = "" if deger is None else deger
            if hucreler:
                satirlar.append([hucreler.get(i, "") for i in range(max(hucreler) + 1)])
    except (zipfile.BadZipFile, ElementTree.ParseError, ValueError, IndexError, KeyError):
        raise SenaryoHatasi(f"{ad}: Excel dosyası okunamadı") from None
    basliklar = next(
        (
            x
            for x in satirlar[:15]
            if any(re.search("tarih|date", str(h), re.IGNORECASE) for h in x)
        ),
        [],
    )
    zaman = {
        i
        for i, b in enumerate(basliklar)
        if re.search("tarih|date|saat|hour", str(b), re.IGNORECASE)
    }
    return "\n".join(
        "\t".join(
            (_excel_zamani(h) if i in zaman else repr(float(h)).replace(".", ","))
            if isinstance(h, _Sayi)
            else re.sub(r"[\t\r\n]+", " ", h)
            for i, h in enumerate(satir)
        )
        for satir in satirlar
    )


class _Sayi(str):
    """Excel'de sayı olarak duran hücre."""


def _excel_zamani(h: str) -> str:
    """Excel gün sayısı: 46357,5 = 01.12.2026 12:00; 1'den küçükse yalnız saat."""
    x = float(h)
    if 1 <= x < 25 and x == int(x):  # saat sütununda düz sayı
        return f"{int(x)}:00"
    zaman = datetime(1899, 12, 30) + timedelta(minutes=round(x * 1440))
    if x < 1:
        return f"{zaman:%H:%M}"
    return f"{zaman:%d.%m.%Y}" if x == int(x) else f"{zaman:%d.%m.%Y %H:%M}"


def dosyalardan(dosyalar: list[tuple[str, bytes]], eski: dict | None = None) -> dict:
    """Bir veya daha çok EPİAŞ dosyasını okur, varsa eldeki geçmişe ekler. Yeni değer eskisinin yerine geçer.

    Dönen sözlükte `ptf` (fiyat gelmediyse eskisi) ve bulunduysa `saatlik` yük, rüzgâr, güneş vardır."""
    gelen: dict[str, dict] = {}
    for ad, veri in dosyalar:
        metin = dosya_metni(ad, veri)
        tablo = saatlik_tablo(metin)
        if not tablo:
            tek = metinden(metin)
            ilk = datetime.fromisoformat(tek["ilk_gun"])
            tablo = {
                "ptf": {ilk + timedelta(hours=i): x for i, x in enumerate(tek["fiyat_tl_mwh"])}
            }
        for k, x in tablo.items():
            gelen.setdefault(k, {}).update(x)
    eski = eski if eski and not eski.get("sentetik") else {}
    sonuc, notlar = {}, []
    if "ptf" in gelen:
        kayit = _acik(eski.get("ilk_gun"), eski.get("fiyat_tl_mwh")) | gelen["ptf"]
        fiyat = _seri_kur(kayit, notlar)
        yeni = len(fiyat["fiyat_tl_mwh"]) - len(eski.get("fiyat_tl_mwh") or [])
        if eski:
            notlar.insert(0, f"Eldeki geçmişe {max(0, yeni) // 24} gün eklendi.")
        sonuc |= {k: fiyat[k] for k in ("ilk_gun", "fiyat_tl_mwh")}
        if on_gun := eski.get("on_gun"):  # ilk fiyat, dosyada o günün 24 saati de varsa kesinleşir
            saat = sum(
                t.date().isoformat() == on_gun and x is not None for t, x in gelen["ptf"].items()
            )
            sonuc["on_gun"] = on_gun if saat < 24 else None
    elif not eski:
        raise SenaryoHatasi("Önce PTF dosyasını alın; yük, rüzgâr ve güneş onun üstüne eklenir")
    saatlik = dict(eski.get("saatlik") or {})
    for k, ad in SAATLIK_ADI.items():
        if k in gelen:
            onceki = saatlik.get(k) or {}
            saatlik[k] = _tam_gunler(
                _acik(onceki.get("ilk_gun"), onceki.get("degerler")) | gelen[k]
            )
            notlar.append(f"{ad} alındı.")
    if saatlik:
        sonuc["saatlik"] = saatlik
    return sonuc | {"notlar": notlar}


def _acik(ilk: str | None, dizi: list | None) -> dict:
    if not ilk or not dizi:
        return {}
    t = _gece_yarisi(ilk)
    return {t + timedelta(hours=i): x for i, x in enumerate(dizi) if x is not None}


def _tam_gunler(kayitlar: dict) -> dict:
    """Saatlik veriyi gün gün dizer. 3 saate kadar boşluk doldurulur, daha eksik gün boş kalır."""
    ilk = min(kayitlar).replace(hour=0)
    gun = (max(kayitlar) - ilk).days + 1
    x = np.full(24 * gun, np.nan)
    for t, v in kayitlar.items():
        x[int((t - ilk) / timedelta(hours=1))] = v
    x = x.reshape(gun, 24)
    for satir in x:
        bos = np.isnan(satir)
        if 0 < bos.sum() <= EN_UZUN_BOSLUK:
            satir[bos] = np.interp(np.flatnonzero(bos), np.flatnonzero(~bos), satir[~bos])
        elif bos.any():
            satir[:] = np.nan
    return {
        "ilk_gun": ilk.isoformat(timespec="minutes"),
        "degerler": [None if np.isnan(v) else float(v) for v in x.ravel()],
    }


def _gece_yarisi(metin: str) -> datetime:
    try:
        zaman = datetime.fromisoformat(metin)
    except (TypeError, ValueError):
        raise SenaryoHatasi(f"Tarih okunamadı: {metin!r}") from None
    return zaman.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=TR)


def _sayi_oku(metin: str, no: int, binlik: bool = False) -> float:
    """`binlik`: 14.000 on dört bindir (gaz fiyatı ve MW gibi hep büyük olan değerler)."""
    m = sayi.temizle(metin).rstrip(".,")
    try:
        x = sayi.oku(m, "," if binlik and sayi.belirsiz(m) else None)
    except SenaryoHatasi as e:
        raise SenaryoHatasi(f"{no}. satır: {e}") from None
    if x is None:
        raise SenaryoHatasi(f"{no}. satırdaki {metin!r} sayı değil")
    return x


def gecmis_kur(veri: dict) -> Gecmis:
    seri = np.asarray(veri["fiyat_tl_mwh"], float)
    if seri.ndim != 1 or not len(seri) or len(seri) % 24 or not np.isfinite(seri).all():
        raise SenaryoHatasi("Fiyat geçmişi tam günlerden ve sayılardan oluşmalı")
    ilk, gun = _gece_yarisi(veri["ilk_gun"]), len(seri) // 24
    return Gecmis(
        ilk,
        seri.reshape(-1, 24),
        _etken_hizala(veri, ilk, gun),
        veri.get("ayar") or {},
        _saatlik_hizala(veri, ilk, gun),
        _erken_hizala(veri, ilk, gun),
    )


def _saatlik_hizala(veri: dict, ilk: datetime, gun: int) -> dict[str, np.ndarray]:
    """Bütün saatlik verilerin birlikte bulunduğu günler geçmişle hizalanır."""
    e = veri.get("saatlik") or {}
    if not e:
        return {}
    diziler, son = {}, gun + RIDGE_UFUK_GUN
    for ad, d in e.items():
        if ad not in SAATLIK_ADI:
            raise SenaryoHatasi(f"Bilinmeyen saatlik veri: {ad}")
        x = np.array([np.nan if v is None else v for v in d["degerler"]], float)
        if not len(x) or len(x) % 24:
            raise SenaryoHatasi(f"{SAATLIK_ADI[ad]} tam günlerden oluşmalı")
        x, kayma = x.reshape(-1, 24), (_gece_yarisi(d["ilk_gun"]) - ilk).days
        tum = np.full((son, 24), np.nan)
        bas, bit = max(0, kayma), min(son, kayma + len(x))
        if bit > bas:
            tum[bas:bit] = x[bas - kayma : bit - kayma]
        diziler[ad] = tum
    # Yarını bilinen veri varken yarını gelmemiş olan modeli susturmasın
    yarini = {ad: x for ad, x in diziler.items() if np.isfinite(x[gun]).all()}
    diziler = yarini or diziler
    tam = np.all([np.isfinite(x).all(axis=1) for x in diziler.values()], axis=0)
    bilinen = 0
    while bilinen < RIDGE_UFUK_GUN and tam[gun + bilinen]:
        bilinen += 1
    for x in diziler.values():
        x[~tam] = np.nan
    if tam[:gun].sum() < RIDGE_EN_AZ_GUN:
        return {}
    return {ad: x[: gun + bilinen] for ad, x in diziler.items()}


def _erken_hizala(veri: dict, ilk: datetime, gun: int) -> dict[str, np.ndarray]:
    """Rüzgâr ve güneşin daha erken yapılmış tahminleri, geçmişle hizalı."""
    sonuc, son = {}, gun + ILERI_GUN
    for ad, d in (veri.get("saatlik") or {}).items():
        if not (e := d.get("erken")):
            continue
        kayma = (_gece_yarisi(e["ilk_gun"]) - ilk).days
        tum = np.full((len(e["degerler"]), son, 24), np.nan)
        for k, satir in enumerate(e["degerler"]):
            x = np.array([np.nan if v is None else v for v in satir], float)
            if len(x) % 24:
                raise SenaryoHatasi(f"{SAATLIK_ADI[ad]} tam günlerden oluşmalı")
            x = x.reshape(-1, 24)
            bas, bit = max(0, kayma), min(son, kayma + len(x))
            if bit > bas:
                tum[k, bas:bit] = x[bas - kayma : bit - kayma]
        sonuc[ad] = tum
    return sonuc


def _etken_hizala(veri: dict, ilk: datetime, gun: int) -> dict[str, np.ndarray]:
    e = veri.get("etken") or {}
    if not e:
        return {}
    kayma = (_gece_yarisi(e["ilk_gun"]) - ilk).days
    sonuc = {}
    for ad, dizi in e["degerler"].items():
        if ad not in ESNEKLIK:
            raise SenaryoHatasi(f"Bilinmeyen etken: {ad}")
        x = np.asarray(dizi, float)
        # Günün etkeni bilinmiyorsa en yakın bilinen değer kullanılır
        sonuc[ad] = np.interp(np.arange(gun), np.arange(len(x)) + kayma, x)
    return sonuc


def etken_oku(metin: str) -> dict:
    """Başlıklı tablo: ilk sütun tarih, öbürleri gaz, talep, su (doluluk) ve kur. Aynı güne düşen
    satırların ortalaması alınır, aradaki eksik günler doldurulur."""
    satirlar = [x.strip() for x in metin.lstrip("\ufeff").splitlines() if x.strip()]
    if len(satirlar) < 2:
        raise SenaryoHatasi("Başlık satırı ve en az bir gün gerekli")
    ayrac = next((a for a in "\t;" if a in satirlar[0]), None)
    if ayrac is None:
        raise SenaryoHatasi("Sütunlar sekme veya noktalı virgülle ayrılmalı")
    ipucu = {
        "gaz": "gaz",
        "talep": "talep|tüketim|yük",
        "su": "su|dolul|baraj",
        "kur": "kur|dolar|usd",
    }
    basliklar = [b.strip().lower() for b in satirlar[0].split(ayrac)]
    sutun = {}
    for i, b in enumerate(basliklar[1:], 1):
        ad = next((k for k, x in ipucu.items() if re.search(x, b)), None)
        if ad:
            sutun.setdefault(ad, i)
    if not sutun:
        raise SenaryoHatasi("Başlıkta gaz, talep, su veya kur sütunu bulunamadı")
    gunler: dict[datetime, list] = {}
    for no, satir in enumerate(satirlar[1:], 2):
        tarih, huc = _TARIH.search(satir), satir.split(ayrac)
        if not tarih or len(huc) <= max(sutun.values()):
            raise SenaryoHatasi(f"{no}. satır okunamadı: {satir[:60]!r}")
        g, a, y, y2, a2, g2 = tarih.groups()
        try:
            gun = datetime(int(y or y2), int(a or a2), int(g or g2), tzinfo=TR)
        except ValueError:
            raise SenaryoHatasi(f"{no}. satırdaki tarih geçersiz") from None
        degerler = [
            _sayi_oku(huc[i].strip().strip("%"), no, binlik=k in ("gaz", "talep"))
            for k, i in sutun.items()
        ]
        if min(degerler) <= 0:
            raise SenaryoHatasi(f"{no}. satır: değerler sıfırdan büyük olmalı")
        gunler.setdefault(gun, []).append(degerler)
    ilk = min(gunler)
    yer = np.array([(g - ilk).days for g in sorted(gunler)])
    deger = np.array([np.mean(gunler[g], axis=0) for g in sorted(gunler)])
    tum = np.arange(yer[-1] + 1)
    return {
        "ilk_gun": ilk.isoformat(timespec="minutes"),
        "degerler": {ad: np.interp(tum, yer, deger[:, i]).tolist() for i, ad in enumerate(sutun)},
    }


# ---- Yöntemler ----
# Hepsi (geçmiş, gün sayısı) alır, gün x 24 fiyat verir. Yalnız geçmişe bakarlar.


def _gun_tipi(ilk: datetime, adet: int) -> np.ndarray:
    """0 hafta içi, 1 cumartesi veya arife, 2 pazar veya tatil."""
    return np.maximum(0, _etkin_gunler(ilk, adet) - 4)


def _etkin_gunler(ilk: datetime, adet: int) -> np.ndarray:
    gun = ilk.date()
    return np.array([tatil.etkin_gun(gun + timedelta(days=i)) for i in range(adet)])


def benzer_gun(g: Gecmis, gun: int) -> np.ndarray:
    """Salı-cuma bir önceki gün, öbür günler geçen haftanın aynı günü."""
    fiyat = list(g.fiyat)
    for i in range(gun):
        hafta_gunu = (g.son.weekday() + i) % 7
        fiyat.append(fiyat[-1] if 1 <= hafta_gunu <= 4 else fiyat[-7])
    return np.array(fiyat[-gun:])


def haftalarin_ortalamasi(g: Gecmis, gun: int) -> np.ndarray:
    """Son dört haftanın aynı gününün ortalaması."""
    hafta = min(4, len(g.fiyat) // 7)
    tipik = g.fiyat[-7 * hafta :].reshape(hafta, 7, 24).mean(axis=0)
    return tipik[np.arange(gun) % 7]


def mevsim_profili(g: Gecmis, gun: int) -> np.ndarray:
    """Gün tipi ve saate göre ortalama. Bir yıldan uzun geçmişte geçen yılın aynı ayının
    ortalaması, son sekiz haftanın düzeyine göre ölçeklenir."""
    n = len(g.fiyat)
    tip, gelecek_tip = _gun_tipi(g.ilk_gun, n), _gun_tipi(g.son, gun)
    son = np.arange(n) >= n - 56

    def profil(secim):
        genel = g.fiyat[secim].mean(axis=0)
        return np.array(
            [
                g.fiyat[secim & (tip == k)].mean(axis=0) if (secim & (tip == k)).any() else genel
                for k in range(3)
            ]
        )

    if n < 365:
        return profil(son)[gelecek_tip]
    duzey = 1.0
    if n >= 365 + 56:
        eski = g.fiyat[n - 364 - 56 : n - 364].mean()
        duzey = g.fiyat[son].mean() / eski if eski > 1 else 1.0
    aylar = np.array([(g.ilk_gun + timedelta(days=i)).month for i in range(n)])
    son_yil = np.arange(n) >= n - 365
    sonuc = np.empty((gun, 24))
    onbellek = {}
    for i in range(gun):
        ay = (g.son + timedelta(days=i)).month
        if ay not in onbellek:
            onbellek[ay] = profil(son_yil & (aylar == ay))
        sonuc[i] = onbellek[ay][gelecek_tip[i]] * duzey
    return sonuc


def regresyon(g: Gecmis, gun: int) -> np.ndarray:
    """Her saat için ayrı ridge regresyonu; çok günlük tahmin kendi tahminine dayanarak ilerler."""
    fiyat = g.fiyat[-(365 + 7) :]
    ilk_gun = g.son - timedelta(days=len(fiyat))
    haftanin_gunu = (ilk_gun.weekday() + np.arange(len(fiyat) + gun)) % 7
    seri = np.vstack([fiyat, np.empty((gun, 24))])

    def ozellik(gunler):
        dun = seri[gunler - 1]
        ortak = np.column_stack(
            [dun.mean(axis=1), dun.min(axis=1), dun.max(axis=1), dun[:, 23]]
            + [haftanin_gunu[gunler] == k for k in range(7)]
        )
        gecikme = np.stack([seri[gunler - k] for k in (1, 2, 3, 7)], axis=2)  # gün x saat x 4
        return ortak, gecikme

    n = len(fiyat)
    ortak, gecikme = ozellik(np.arange(7, n))
    modeller = []
    for saat in range(24):
        x = np.column_stack([ortak, gecikme[:, saat]])
        y = seri[7:n, saat]
        ort, sapma = x.mean(axis=0), x.std(axis=0)
        sapma[sapma < 1e-9] = 1
        z = (x - ort) / sapma
        # Ceza gözlem sayısıyla büyür; gecikmeli fiyatlar birbirine çok benzer
        katsayi = np.linalg.solve(
            z.T @ z + 0.05 * len(y) * np.eye(z.shape[1]), z.T @ (y - y.mean())
        )
        modeller.append((ort, sapma, katsayi, y.mean()))
    alt, ust = fiyat.min(), fiyat.max()
    for i in range(n, n + gun):
        ortak, gecikme = ozellik(np.array([i]))
        for saat, (ort, sapma, katsayi, y_ort) in enumerate(modeller):
            x = np.concatenate([ortak[0], gecikme[0, saat]])
            seri[i, saat] = np.clip(y_ort + (x - ort) / sapma @ katsayi, alt, ust)
    return seri[n:]


OZELLIK_GRUBU = (
    "Son günlerin fiyatı",
    "Hafta günü",
    "Tatil ve bayram",
    "Mevsim",
    "Gaz, talep, su, kur",
    "Yük, rüzgâr, güneş",
)


def _saatlik_dizi(g: Gecmis, n: int, gun: int, gecikme=(0,)) -> tuple[np.ndarray, np.ndarray]:
    """Son n gün ve gelecek günlerin saatlik verileri (tür x gün x 24) ile hangi verinin hangi gün
    kullanılabildiği (tür x gün): o günkü ve `gecikme` gün önceki değeri bilinmeli."""
    x = np.full((len(g.saatlik), n + gun, 24), np.nan)
    for k, dizi in enumerate(g.saatlik.values()):
        son = dizi[len(g.fiyat) - n :][: n + gun]
        x[k, : len(son)] = son
    var = np.isfinite(x).all(axis=2)
    var = np.all([np.pad(var, ((0, 0), (k, 0)))[:, : n + gun] for k in gecikme], axis=0)
    return x, var


def _kullanilabilen(var: np.ndarray, n: int, gun: int) -> tuple[int, ...]:
    """Tahmin edilen günde bilinen ve birlikte öğrenmeye yetecek kadar geçmişi olan veriler."""
    turler = tuple(np.flatnonzero(var[:, gun]).tolist())
    if turler and var[list(turler), 7:n].all(axis=0).sum() < RIDGE_EN_AZ_GUN - 7:
        return ()
    return turler


def kapsamli(g: Gecmis, gun: int, aciklama: list | None = None) -> np.ndarray:
    """Son fiyatlar, hafta günü, tatiller, mevsim ve etkenlerle saat başına ridge regresyonu.

    Üç ayrı geçmiş uzunluğuyla öğrenilen tahminlerin ortalamasıdır. Saatlik yük, rüzgâr ve güneş
    tahmini olan günler, bunları da gören ikinci bir modelle tahmin edilir. `aciklama` verilirse ilk
    günün tahminini ortalamadan ayıran TL/MWh katkıları gruplarıyla eklenir."""
    sinir = (g.fiyat.min(), max(g.fiyat.max(), 1e-9))
    sonuclar, katkilar, onceki = [], [], 0
    for pencere in PENCERELER:
        if sonuclar and len(g.fiyat) <= onceki:
            break  # daha uzun geçmiş yok
        onceki = pencere
        fiyat = g.fiyat[-pencere:]
        n, ilk = len(fiyat), g.son - timedelta(days=len(fiyat))
        tarihler = [ilk.date() + timedelta(days=i) for i in range(n + gun)]
        etkin = _etkin_gunler(ilk, n + gun)
        tur = np.array([tatil.gun_turu(t) for t in tarihler])
        yil = 2 * np.pi * np.array([t.timetuple().tm_yday for t in tarihler]) / 365.25
        etken = [_etken_uzat(ad, x[-n:], gun, ilk) for ad, x in g.etken.items()]
        seri = np.vstack([fiyat, np.empty((gun, 24))])
        # Bir yıldan kısa pencerede mevsim terimi eğilimi taklit edip savrulur
        mevsim = [np.sin(yil), np.cos(yil), np.sin(2 * yil), np.cos(2 * yil)] if n > 350 else []
        takvim = [(etkin == k).astype(float) for k in range(7)]
        tatiller = [tur == tatil.DINI_BAYRAM, tur == tatil.ARIFE, np.r_[False, etkin[:-1] >= 6]]
        sabit = np.column_stack(
            [*takvim, *tatiller, *mevsim, *[np.r_[x[0], x[:-1]] for x in etken]]
        )
        saatlik, bilinen = _saatlik_dizi(g, n, gun)
        grup = np.repeat([1, 2, 3, 4], [7, 3, len(mevsim), len(etken)])
        grup = np.concatenate([np.zeros(8, int), grup])

        def ozellik(gunler, ek, seri=seri, sabit=sabit, saatlik=saatlik):
            dun = seri[gunler - 1]
            ortak = np.column_stack(
                [dun.mean(1), dun.min(1), dun.max(1), dun[:, 23], sabit[gunler]]
            )
            gecikme = np.stack([seri[gunler - k].T for k in (1, 2, 3, 7)], axis=2)
            parcalar = [gecikme, np.broadcast_to(ortak, (24, *ortak.shape))]
            if ek:  # o saatin değeri ve günün ortalaması
                x = saatlik[np.ix_(ek, gunler)]
                ortalama = np.broadcast_to(x.mean(axis=2, keepdims=True), x.shape)
                parcalar += [x.transpose(2, 1, 0), ortalama.transpose(2, 1, 0)]
            return np.concatenate(parcalar, axis=2)

        def ogren(ek, ozellik=ozellik, fiyat=fiyat, n=n, bilinen=bilinen):
            gunler = np.arange(7, n)
            if ek:
                gunler = gunler[bilinen[list(ek), 7:n].all(axis=0)]
            x, y = ozellik(gunler, ek), fiyat[gunler].T  # saat x gün x özellik
            ort, sapma = x.mean(axis=1, keepdims=True), x.std(axis=1, keepdims=True)
            sapma[sapma < 1e-9] = np.inf
            z, y_ort = (x - ort) / sapma, y.mean(axis=1)
            zt = z.transpose(0, 2, 1)
            ceza = 0.05 * z.shape[1] * np.eye(z.shape[2])
            katsayi = np.linalg.solve(zt @ z + ceza, zt @ (y - y_ort[:, None])[:, :, None])
            return ort[:, 0], sapma[:, 0], katsayi[:, :, 0], y_ort

        modeller = {}
        for i in range(n, n + gun):
            ek = _kullanilabilen(bilinen, n, i)
            if ek not in modeller:
                modeller[ek] = ogren(ek)
            ort, sapma, katsayi, y_ort = modeller[ek]
            pay = (ozellik(np.array([i]), ek)[:, 0] - ort) / sapma * katsayi
            seri[i] = np.clip(y_ort + pay.sum(axis=1), *sinir)
            if i == n:
                gruplar = np.concatenate([grup, np.full(pay.shape[1] - len(grup), 5)])
                katkilar.append(
                    [y_ort.mean(), *(pay[:, gruplar == k].sum(1).mean() for k in range(6))]
                )
        sonuclar.append(seri[n:])
    if aciklama is not None:
        aciklama.extend(np.mean(katkilar, axis=0).tolist())
    return np.mean(sonuclar, axis=0)


def butun_saatler(g: Gecmis, gun: int) -> np.ndarray:
    """Her saat, son 1, 2, 3 ve 7 günün bütün saatlerinden birlikte öğrenilir (LEAR'a benzer ridge).

    Yük, rüzgâr ve güneş tahmini varsa o günün, dünün ve geçen haftanın bütün saatleri de katılır:
    fiyatı değiştiren, tahminin düne göre ne kadar farklı olduğudur. Fiyat, ortancası ve yayılımıyla
    ölçeklenip arcsinh'ten geçirilir: tavandaki ve sıfıra yakın saatler öğrenmeyi bozmaz. Beş ayrı
    geçmiş uzunluğunun ortalamasıdır; kısa geçmişte uzun pencereler atlanır."""
    sinir = (g.fiyat.min(), g.fiyat.max())
    sonuclar, onceki = [], 0
    for pencere, ceza in GENIS_PENCERELER:
        if sonuclar and len(g.fiyat) <= onceki:
            break  # daha uzun geçmiş yok
        onceki = pencere + 7
        fiyat = g.fiyat[-(pencere + 7) :]
        n, ilk = len(fiyat), g.son - timedelta(days=len(fiyat))
        orta = np.median(fiyat)
        yayilim = np.median(np.abs(fiyat - orta)) / 0.6745
        if yayilim < 1e-6 * max(1, abs(orta)):
            yayilim = max(fiyat.std(), 1.0)
        z = np.vstack([np.arcsinh((fiyat - orta) / yayilim), np.empty((gun, 24))])
        gun_no = _etkin_gunler(ilk, n + gun)
        takvim = (gun_no[:, None] == np.arange(7)).astype(float)
        saatlik, bilinen = _saatlik_dizi(g, n, gun, EK_GECIKME)

        def ozellik(gunler, ek, z=z, takvim=takvim, saatlik=saatlik):
            parcalar = [*(z[gunler - k] for k in (1, 2, 3, 7)), takvim[gunler]]
            if ek:
                parcalar += [saatlik[a][gunler - k] for a in ek for k in EK_GECIKME]
            return np.hstack(parcalar)

        def ogren(ek, ozellik=ozellik, z=z, n=n, bilinen=bilinen, ceza=ceza):
            gunler = np.arange(7, n)
            if ek:
                gunler = gunler[bilinen[list(ek), 7:n].all(axis=0)]
            x, y = ozellik(gunler, ek), z[gunler]
            ort, sapma, y_ort = x.mean(axis=0), x.std(axis=0), y.mean(axis=0)
            sapma[sapma < 1e-9] = np.inf
            a, m = (x - ort) / sapma, len(gunler)
            if m < a.shape[1]:  # aynı çözüm; gün sayısı kadar denklemle daha hızlı
                katsayi = a.T @ np.linalg.solve(a @ a.T + ceza * m * np.eye(m), y - y_ort)
            else:
                katsayi = np.linalg.solve(
                    a.T @ a + ceza * m * np.eye(a.shape[1]), a.T @ (y - y_ort)
                )
            return ort, sapma, katsayi, y_ort

        modeller, tahmin = {}, np.empty((gun, 24))
        for i in range(n, n + gun):
            ek = _kullanilabilen(bilinen, n, i)
            if ek not in modeller:
                modeller[ek] = ogren(ek)
            ort, sapma, katsayi, y_ort = modeller[ek]
            y = y_ort + ((ozellik(np.array([i]), ek)[0] - ort) / sapma) @ katsayi
            tahmin[i - n] = np.clip(np.sinh(np.clip(y, -20, 20)) * yayilim + orta, *sinir)
            z[i] = np.arcsinh((tahmin[i - n] - orta) / yayilim)
        sonuclar.append(tahmin)
    return np.mean(sonuclar, axis=0)


def _etken_uzat(ad: str, x: np.ndarray, gun: int, ilk: datetime) -> np.ndarray:
    """Gelecek günlerde talep geçen haftanın aynı günü, öbür etkenler son bilinen değer sayılır."""
    uzun = list(x)
    for _ in range(gun):
        uzun.append(uzun[-7] if ad == "talep" and len(uzun) >= 7 else uzun[-1])
    return np.array(uzun)


def birlesim(g: Gecmis, gun: int) -> np.ndarray:
    """Birbirine az benzeyen modellerin ortalaması; tek yöntemin hatasını yumuşatır.

    Ağırlıklar: bütün saatler 1/2, kapsamlı ve regresyon 1/4. Regresyon saatlik yük, rüzgâr ve güneşi
    göremez; bunların bilindiği günlerde onun payı bütün saatlere geçer."""
    genis, kapsam = butun_saatler(g, gun), kapsamli(g, gun)
    ucuncu = genis.copy()
    bilinen = _saatlik_dizi(g, len(g.fiyat), gun)[1][:, len(g.fiyat) :].any(axis=0)
    if not bilinen.all():
        ucuncu[~bilinen] = regresyon(g, gun)[~bilinen]
    return genis / 2 + (kapsam + ucuncu) / 4


def _yuk_uzat(x: np.ndarray, ilk: datetime, son: int) -> np.ndarray:
    """Yük tahmini yalnız yarını kapsar. Sonraki günler: geçen haftanın aynı günü x son haftanın bir önceki
    haftaya oranı. Kendisi veya dayandığı gün tatilse bilinmiyor sayılır."""
    n, sonuc = len(x), np.full((son, 24), np.nan)
    sonuc[: min(n, son)] = x[:son]
    if n < 14 or not np.isfinite(x[-14:]).all():
        return sonuc
    oran = np.median(x[-7:].mean(axis=1) / np.maximum(x[-14:-7].mean(axis=1), 1e-9))
    for i in range(n, min(son, n + 7)):
        gunler = [(ilk + timedelta(days=j)).date() for j in (i, i - 7)]
        if all(tatil.gun_turu(d) == tatil.NORMAL for d in gunler):
            sonuc[i] = sonuc[i - 7] * oran
    return sonuc


def _uzak_ayar(hedef: np.ndarray, erken: np.ndarray):
    """Uzak günün ham tahminini modelin öğrendiği seriye çeviren doğru: (tahmin ort., hedef ort., eğim).

    Uzak günün tahmini daha az tutar; olduğu gibi kullanılsa model ona yarınınki kadar güvenir. Eğim, saat
    ortalamasından sapmanın geçmişte ne kadar tuttuğudur (en küçük kareler). `hedef` tahminin yapıldığı gün
    bilinen günlerde biter; sonraki günlere bakılmaz. Ortak gün yetmiyorsa None."""
    m = min(len(hedef), len(erken))
    ortak = np.flatnonzero(np.isfinite(hedef[:m] + erken[:m]).all(axis=1))[-UZAK_AYAR_GUN[1] :]
    if len(ortak) < UZAK_AYAR_GUN[0]:
        return None
    a, y = erken[ortak], hedef[ortak]
    a_ort, y_ort = a.mean(axis=0), y.mean(axis=0)
    egim = ((a - a_ort) * (y - y_ort)).sum() / max(((a - a_ort) ** 2).sum(), 1e-12)
    return a_ort, y_ort, max(0.0, float(egim))


def _arsiv_eksik(g: Gecmis, gun: int) -> list[str]:
    """Uzak günlerin tahmini, geçmişte ne kadar tuttuğu ölçülemediği için kullanılamayan veriler."""
    n = len(g.fiyat)
    return [
        ad
        for ad, e in g.erken.items()
        if (x := g.saatlik.get(ad)) is not None
        and any(_uzak_ayar(x, e[k]) is None for k in range(max(0, len(x) - n), min(gun, len(e))))
    ]


def _ileri_veri(g: Gecmis, gun: int) -> dict[str, np.ndarray]:
    """Saatlik verilerin tahmin günlerine uzatılmış hâli. Yalnız o gün bilinenler kullanılır."""
    n, sonuc = len(g.fiyat), {}
    for ad, x in g.saatlik.items():
        if ad == "yuk":
            sonuc[ad] = _yuk_uzat(x, g.ilk_gun, n + gun)
            continue
        uzun = np.full((n + gun, 24), np.nan)
        uzun[: len(x)] = x[: n + gun]
        if ad in g.erken:
            for i in range(max(n, len(x)), n + min(gun, len(g.erken[ad]))):
                e = g.erken[ad][i - n]
                if i < len(e) and (ayar := _uzak_ayar(x, e)):
                    a_ort, y_ort, egim = ayar
                    uzun[i] = np.maximum(0, y_ort + egim * (e[i] - a_ort))
        sonuc[ad] = uzun
    return sonuc


def ileri_birlesim(g: Gecmis, gun: int) -> np.ndarray:
    """`birlesim`, yük, rüzgâr ve güneşi yalnız yarın için değil, bilindiği kadar ileri günler için de görür."""
    return birlesim(replace(g, saatlik=_ileri_veri(g, gun)), gun)


YONTEMLER = {
    "ileri": ("Birleşim, 7 günlük yük, rüzgâr ve güneşle", ileri_birlesim),
    "kapsamli": ("Kapsamlı (fiyat, tatil, mevsim, etkenler)", kapsamli),
    "birlesim": ("Birleşim (üç modelin ortalaması)", birlesim),
    "butun_saatler": ("Bütün saatler (dünün 24 saati birlikte)", butun_saatler),
    "benzer_gun": ("Benzer gün (dün veya geçen hafta)", benzer_gun),
    "haftalar": ("Son dört haftanın ortalaması", haftalarin_ortalamasi),
    "profil": ("Mevsim ve gün tipi ortalaması", mevsim_profili),
    "regresyon": ("Regresyon (son günler, hafta günü)", regresyon),
}


def _uygun_yontemler(gun_sayisi: int, ufuk: int) -> list[str]:
    adlar = ["benzer_gun", "haftalar", "profil"]
    if gun_sayisi >= RIDGE_EN_AZ_GUN and ufuk <= RIDGE_UFUK_GUN:
        adlar += ["regresyon", "kapsamli", "butun_saatler", "birlesim"]
    return adlar


# ---- Tahmin ve geriye dönük deneme ----
def _kesimler(n: int, ufuk: int, en_az: int, adet: int) -> list[int]:
    """Denemede tahminin yapıldığı günler: yalnız öncesi görülür, sonrası karşılaştırılır."""
    ilk = max(en_az, n - ufuk - 120)
    son = n - ufuk
    if son < ilk:
        return []
    return sorted({round(x) for x in np.linspace(ilk, son, min(adet, son - ilk + 1))})


def _kes(g: Gecmis, n: int) -> Gecmis:
    """Geçmişi n. günde keser. Saatlik tahminlerden de bugün kaç gün ilerisi biliniyorsa o kadarı kalır."""
    return replace(
        g,
        fiyat=g.fiyat[:n],
        etken={ad: x[:n] for ad, x in g.etken.items()},
        saatlik={ad: x[: n + max(0, len(x) - len(g.fiyat))] for ad, x in g.saatlik.items()},
    )


def _pahali_gelir(gercek: np.ndarray, hata: np.ndarray) -> float | None:
    """Her gün 8 saatlik suyu, o günün tahminde en pahalı saatlerinde satanın geliri / fiyatı bilenin geliri.

    Su günden güne aktarılmaz: karnedeki ölçüyle aynıdır."""
    y, t = gercek.reshape(-1, 24), (gercek - hata).reshape(-1, 24)
    en_iyi = float(np.sort(y, axis=1)[:, -KARNE_SAAT:].sum())
    alinan = float(np.take_along_axis(y, np.argsort(t, axis=1)[:, -KARNE_SAAT:], axis=1).sum())
    return alinan / en_iyi if en_iyi > 0 else None


def _ileri_var(g: Gecmis, gun: int) -> bool:
    """İleri günlerde, `birlesim`in zaten gördüklerinden fazlası biliniyor mu?"""
    n = len(g.fiyat)
    once = _saatlik_dizi(g, n, gun)[1][:, n:]
    sonra = _saatlik_dizi(replace(g, saatlik=_ileri_veri(g, gun)), n, gun)[1][:, n:]
    return bool((sonra & ~once).any())


def _kullanilan_ek(g: Gecmis, yontem: str, gun: int) -> list[str]:
    """Seçilen yöntemin bu tahminde gerçekten kullandığı ek veriler; yüklenmiş olması yetmez."""
    if yontem == "ileri":
        g, yontem = replace(g, saatlik=_ileri_veri(g, gun)), "birlesim"
    etkenler = list(g.etken) if yontem in ("kapsamli", "birlesim") else []
    pencereler = {
        "kapsamli": list(PENCERELER),
        "butun_saatler": [p + 7 for p, _ in GENIS_PENCERELER],
    }
    pencereler["birlesim"] = pencereler["kapsamli"] + pencereler["butun_saatler"]
    n = len(g.fiyat)
    turler = set()
    for m in {min(n, p) for p in pencereler.get(yontem, [])}:
        var = _saatlik_dizi(g, m, gun)[1]
        for i in range(m, m + gun):
            turler.update(_kullanilabilen(var, m, i))
    return etkenler + [ad for k, ad in enumerate(g.saatlik) if k in turler]


def tahmin_et(g: Gecmis, ufuk_gun: int, yollar: list | None = None) -> dict:
    """Yöntemleri geçmişte dener, ortalama hatası en küçük olanla tahmin yapar.

    `yollar` verilirse her denemenin saatlik hatası tahmine eklenerek olası fiyat yolları (gün x 24)
    listeye konur. Hata bütün olarak taşındığı için saatler ve günler arasındaki bağ korunur."""
    n = len(g.fiyat)
    if n < EN_AZ_GUN:
        raise SenaryoHatasi(f"Tahmin için en az {EN_AZ_GUN} günlük geçmiş gerekli, bulunan {n} gün")
    if not 1 <= ufuk_gun <= 366:
        raise SenaryoHatasi("Tahmin 1 ile 366 gün arasında olmalı")
    kesimler = _kesimler(n, ufuk_gun, EN_AZ_GUN, 40 if ufuk_gun <= RIDGE_UFUK_GUN else 12)
    hatalar = {}
    if len(kesimler) >= 3:
        # Bütün yöntemler aynı günlerde karşılaştırılır
        yontemler = _uygun_yontemler(n, ufuk_gun)
        if "regresyon" in yontemler:
            uzun = [k for k in kesimler if k >= RIDGE_EN_AZ_GUN]
            if len(uzun) >= 3:
                kesimler = uzun
            else:
                yontemler = yontemler[:3]
        if "birlesim" in yontemler and _ileri_var(g, ufuk_gun):
            yontemler.append("ileri")
        for ad in yontemler:
            hatalar[ad] = np.array(
                [
                    g.fiyat[k : k + ufuk_gun] - YONTEMLER[ad][1](_kes(g, k), ufuk_gun)
                    for k in kesimler
                ]
            )
    mae = {ad: float(np.abs(h).mean()) for ad, h in hatalar.items()}
    ileri = None
    if "ileri" in hatalar:
        gercek = np.array([g.fiyat[k : k + ufuk_gun] for k in kesimler])
        gelir = {ad: _pahali_gelir(gercek, hatalar[ad]) for ad in ("ileri", "birlesim")}
        secilebilir = (
            None in gelir.values() or gelir["ileri"] >= gelir["birlesim"] - ILERI_GELIR_PAYI
        )
        ileri = {
            "mae": mae["ileri"],
            "onsuz": mae["birlesim"],
            "gelir": gelir["ileri"],
            "gelir_onsuz": gelir["birlesim"],
            # Rüzgâr veya güneşin uzak günleri, o tarihte ölçülemediği için kullanılmadan yapılan denemeler
            "eksik_deneme": sum(bool(_arsiv_eksik(_kes(g, k), ufuk_gun)) for k in kesimler),
        }
        if not secilebilir:  # ortalamada yakın ama pahalı saatleri kaçırıyor: planı kötüleştirir
            del mae["ileri"], hatalar["ileri"]
    istenen = g.ayar.get("yontem")
    if istenen in YONTEMLER and istenen in _uygun_yontemler(n, ufuk_gun):
        secilen, secim = istenen, "istenen"
    elif ufuk_gun > 62:  # aylar sonrası için son günlerin değil, mevsimin ortalaması anlamlıdır
        secilen, secim = "profil", "uzun_donem"
    elif mae:
        secilen, secim = min(mae, key=mae.get), "deneme"
    else:
        secilen, secim = "haftalar", "kisa_gecmis"
    katki = []
    ham = YONTEMLER[secilen][1](g, ufuk_gun)
    if secilen in ("kapsamli", "birlesim", "ileri"):  # açıklama, kapsamlı modelin katkılarıdır
        kapsamli(g, 1, katki)
    carpan, etkiler, veriden = _senaryo(g)
    # Tavan yazılmadıysa fiyat geçmişte görülen aralığın dışına taşırılmaz
    tavan = g.ayar.get("tavan_tl_mwh") or max(g.fiyat.max(), g.fiyat.max() * carpan)
    taban = (
        min(0.0, g.fiyat.min()) if g.ayar.get("tavan_tl_mwh") else g.fiyat.min() * min(1, carpan)
    )
    tahmin = np.clip(ham * carpan, taban, tavan)
    sonuc = {
        "baslangic": g.son.isoformat(timespec="minutes"),
        "tahmin": tahmin.ravel().tolist(),
        "yontem": YONTEMLER[secilen][0],
        "secim": secim,
        # Kullanıcının seçtiği ama bu geçmiş ve süreye uymayan yöntem
        "uymayan_yontem": YONTEMLER[istenen][0]
        if istenen in YONTEMLER and secim != "istenen"
        else None,
        "kullanilan_ek": _kullanilan_ek(g, secilen, ufuk_gun),
        "yontemler": sorted(([YONTEMLER[ad][0], x] for ad, x in mae.items()), key=lambda x: x[1]),
        "deneme_sayisi": len(kesimler) if mae else 0,
        "mae": mae.get(secilen),
        "mae_orani": None,
        "basit_mae": mae.get("benzer_gun"),
        # 7 günlük yük, rüzgâr ve güneş aynı yönteme ne kazandırdı? Kazandırmıyorsa seçilmez
        "ileri": ileri and ileri | {"secildi": secilen == "ileri"},
        "ileri_eksik": _arsiv_eksik(g, ufuk_gun),
        "p10": None,
        "p90": None,
        "kapsama": None,
        "eminlik": None,
        "deneme": None,
        "neden": [["Ortalama gün", katki[0]], *zip(OZELLIK_GRUBU, katki[1:], strict=True)]
        if katki
        else None,
        "senaryo": {"carpan": carpan, "etkiler": etkiler, "veriden": veriden},
        "gunler": [
            tatil.ADLAR[tatil.gun_turu((g.son + timedelta(days=i)).date())] for i in range(ufuk_gun)
        ],
        "ortalamalar": _ortalamalar(g.son, tahmin),
    }
    if secilen in hatalar:
        h = hatalar[secilen]
        if yollar is not None:
            yollar.extend(np.clip(tahmin + h * carpan, taban, tavan))
        gercek = np.array([g.fiyat[k : k + ufuk_gun] for k in kesimler])
        ortalama = float(np.abs(gercek).mean())
        sonuc["mae_orani"] = mae[secilen] / ortalama if ortalama > 0 else None
        alt, ust = _hata_bandi(h)
        sonuc["p10"] = (
            np.minimum(tahmin, np.clip(tahmin + alt * carpan, taban, tavan)).ravel().tolist()
        )
        sonuc["p90"] = (
            np.maximum(tahmin, np.clip(tahmin + ust * carpan, taban, tavan)).ravel().tolist()
        )
        yas = kesimler[-1] - np.array(kesimler)
        # Tahminin gerçeğe şu kadar TL'den yakın çıkma oranı: gün x saat, sıfır ile bir arası
        sonuc["eminlik"] = {str(tl): _yakinlik(h * carpan, yas, tl).tolist() for tl in YAKINLIK_TL}
        if len(h) >= 10:  # bandın gerçek başarısı: yarısından kurulur, öbür yarısında sayılır
            icinde = []
            for bir, iki in ((h[::2], h[1::2]), (h[1::2], h[::2])):
                a, b = _hata_bandi(bir)
                icinde.append(((iki >= a - 1e-9) & (iki <= b + 1e-9)).mean())
            sonuc["kapsama"] = float(np.mean(icinde))
        sonuc["deneme"] = {
            "gunler": [(g.ilk_gun + timedelta(days=k)).strftime("%d.%m") for k in kesimler],
            "gercek": gercek.mean(axis=(1, 2)).tolist(),
            "tahmin": (gercek - h).mean(axis=(1, 2)).tolist(),
            "saat_mae": np.abs(h).mean(axis=(0, 1)).tolist(),
            "gun_mae": np.abs(h).mean(axis=(0, 2)).tolist(),
            "gun_mae_basit": np.abs(hatalar["benzer_gun"]).mean(axis=(0, 2)).tolist(),
            "olculer": _olculer(gercek, h, hatalar["benzer_gun"]),
            "sacilim": _sacilim(gercek, h),
        }
    return sonuc


YAKINLIK_TL = (100, 200, 300, 500)  # eminlik için seçilebilen yanılma payları, TL/MWh
# Seçimi ve ölçümü docs/kararlar/0058'de
EMINLIK_YARI_OMRU_GUN = 20
YENI_HAFTA_PAYI = 1.25
KARNE_SAAT = 8  # günde bu kadar saatlik suyu olan santral: planı pahalı saatlerin sırası belirler


def karne(g: Gecmis, gun: int = 60) -> dict:
    """Son günlerin her biri, bir gün önceki bilgiyle yeniden tahmin edilir ve gerçekle karşılaştırılır.

    Yöntem, karne günlerinden önceki verilerle seçilir; karne günleri seçimi etkilemez."""
    n = len(g.fiyat)
    kesimler = [k for k in range(n - gun, n) if k >= EN_AZ_GUN + 5]
    if len(kesimler) < 7:
        raise SenaryoHatasi(f"Karne için en az {EN_AZ_GUN + 12} günlük fiyat geçmişi gerekli")
    on = tahmin_et(_kes(g, kesimler[0]), 1)["yontem"]
    yontem = next(f for ad, f in YONTEMLER.values() if ad == on)
    gercek = g.fiyat[kesimler]
    tahmin = np.array([yontem(_kes(g, k), 1)[0] for k in kesimler])
    if g.ayar.get("tavan_tl_mwh"):
        tahmin = np.clip(tahmin, 0, g.ayar["tavan_tl_mwh"])
    dun = np.array([benzer_gun(_kes(g, k), 1)[0] for k in kesimler])

    def yakalanan(t):
        """Seçilen saatlerin geliri, en iyi saatlerin gelirine oranla."""
        sec = np.argsort(-t, axis=1, kind="stable")[:, :KARNE_SAAT]
        iyi = np.sort(gercek, axis=1)[:, -KARNE_SAAT:].sum(axis=1)
        return np.take_along_axis(gercek, sec, 1).sum(axis=1), iyi

    gelir, iyi = yakalanan(tahmin)
    gelir_dun, _ = yakalanan(dun)
    toplam = float(iyi.sum())
    ufuklar = []
    for u in (1, 3, 7, 30):
        if n < EN_AZ_GUN + 3 * u:
            continue
        r = tahmin_et(replace(g, ayar=g.ayar | {"yontem": None, "senaryo": None}), u)
        if r["mae"] is not None:
            ufuklar.append(
                {"gun": u, "mae": r["mae"], "oran": r["mae_orani"], "kopya_mae": r["basit_mae"]}
            )
    return {
        "yontem": on,
        "gunler": [(g.ilk_gun + timedelta(days=k)).date().isoformat() for k in kesimler],
        "gercek": gercek.tolist(),
        "tahmin": tahmin.tolist(),
        "gun_mae": np.abs(gercek - tahmin).mean(axis=1).tolist(),
        "yakalanan": np.divide(gelir, iyi, out=np.ones(len(iyi)), where=iyi > 0).tolist(),
        "gelir_orani": float(gelir.sum()) / toplam if toplam > 0 else None,
        "kopya_orani": float(gelir_dun.sum()) / toplam if toplam > 0 else None,
        "olculer": _olculer(gercek[:, None], (gercek - tahmin)[:, None], (gercek - dun)[:, None]),
        "ufuklar": ufuklar,
    }


def _olculer(gercek: np.ndarray, hata: np.ndarray, basit: np.ndarray) -> dict:
    """Tahminin doğruluk ölçüleri; hata = gerçek - tahmin, denemeler x gün x saat."""
    mutlak = np.abs(hata)
    buyuk = gercek > 0.1 * np.abs(gercek).mean()  # sıfıra yakın saatte yüzde hata anlamsız büyür
    basit_mae = np.abs(basit).mean()
    # Yön: günün pahalı 8 saatinden kaçı doğru bilindi? Planı belirleyen budur
    tahmin = gercek - hata
    pahali = [np.argsort(x.reshape(-1, 24), axis=1)[:, -8:] for x in (gercek, tahmin)]
    ortak = [len(set(a) & set(b)) / 8 for a, b in zip(*pahali, strict=True)]
    return {
        "mae": float(mutlak.mean()),
        "rmse": float(np.sqrt((hata**2).mean())),
        "mape": float((mutlak[buyuk] / gercek[buyuk]).mean()) if buyuk.any() else None,
        "sapma": float(-hata.mean()),  # artı: tahmin yüksek kalıyor
        "goreli": float(mutlak.mean() / basit_mae) if basit_mae > 0 else None,
        "pahali_saat": float(np.mean(ortak)),
    }


def _sacilim(gercek: np.ndarray, hata: np.ndarray, en_cok: int = 400) -> list:
    """Grafik için eşit aralıklı seçilmiş (gerçek, tahmin) çiftleri."""
    g, t = gercek.ravel(), (gercek - hata).ravel()
    sec = np.unique(np.linspace(0, len(g) - 1, min(en_cok, len(g))).round().astype(int))
    return np.round(np.column_stack([g[sec], t[sec]]), 1).tolist()


def _hata_bandi(hata: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Saat başına %10 ve %90 hata; örnek az olduğu için komşu iki saatin hataları da sayılır.

    Uzak günün hatası büyüktür: hatalar önce o günün ortalama hatasına bölünür, sonra geri çarpılır."""
    gun = np.maximum(np.abs(hata).mean(axis=(0, 2)), 1e-9)[:, None]
    hata = hata / gun
    saatlik = hata.reshape(-1, 24)
    komsu = np.concatenate([np.roll(saatlik, k, axis=1) for k in (-1, 0, 1)])
    return tuple(gun * x for x in np.percentile(komsu, [10, 90], axis=0))


def _yakinlik(hata: np.ndarray, yas_gun: np.ndarray, tl: float) -> np.ndarray:
    """Gerçek fiyatın tahmine `tl`den yakın çıkma olasılığı, gün x saat.

    Denemelerde hatanın `tl`yi aşmadığı paydır. Yeni denemeler daha çok sayılır ve hatalar YENI_HAFTA_PAYI
    kadar büyütülür: yöntem aynı denemelerde seçildiği için yeni haftada biraz daha çok yanılır."""
    agirlik = 0.5 ** (yas_gun / EMINLIK_YARI_OMRU_GUN)
    agirlik = agirlik / agirlik.sum()
    mutlak = np.abs(hata)
    gun = np.maximum(np.tensordot(agirlik, mutlak.mean(axis=2), 1), 1e-9)
    komsu = np.stack([np.roll(mutlak, k, axis=2) for k in (-1, 0, 1)]) / gun[:, None]
    sinir = (tl / (YENI_HAFTA_PAYI * gun))[:, None, None, None, None]
    return np.einsum("k,gjkds->gs", agirlik, komsu <= sinir) / (3 * len(gun))


def _senaryo(g: Gecmis) -> tuple[float, list, list[str]]:
    """ "Ya gaz pahalanırsa?" Etken değişimleri fiyatı esneklik üssüyle çarpar.

    Son değer, esnekliği yüklenen geçmişten ölçülen etkenlerdir."""
    carpan, etkiler, veriden = 1.0, [], []
    olculen = esneklik_olc(g)
    for ad, degisim in (g.ayar.get("senaryo") or {}).items():
        if ad not in ESNEKLIK or not degisim:
            continue
        if not -0.9 <= degisim <= 5:
            raise SenaryoHatasi(f"{ETKEN_ADI[ad]} değişimi %-90 ile %500 arasında olmalı")
        yazilan = g.ayar.get("esneklik") or {}
        e = yazilan.get(ad, olculen.get(ad, ESNEKLIK[ad]))
        if ad not in yazilan and ad in olculen:
            veriden.append(ad)
        c = (1 + degisim) ** e
        carpan *= c
        etkiler.append([ETKEN_ADI[ad], degisim, e, c - 1])
    return carpan, etkiler, veriden


def esneklik_olc(g: Gecmis) -> dict[str, float]:
    """Yapıştırılan etkenlerin haftalık ortalama fiyata etkisi: logaritmaların ridge regresyonu.

    İşareti beklenenin tersi çıkan etken ölçülemedi sayılır."""
    hafta = len(g.fiyat) // 7
    if not g.etken or hafta < 26:
        return {}
    gun = 7 * hafta
    y = np.log(np.maximum(g.fiyat[-gun:].mean(axis=1).reshape(hafta, 7).mean(axis=1), 1))
    x = np.column_stack([np.log(v[-gun:].reshape(hafta, 7).mean(axis=1)) for v in g.etken.values()])
    ort, sapma = x.mean(axis=0), x.std(axis=0)
    sonuc = {}
    if (sapma > 1e-6).any():
        sapma[sapma <= 1e-6] = np.inf
        z = (x - ort) / sapma
        b = (
            np.linalg.solve(z.T @ z + 0.02 * hafta * np.eye(z.shape[1]), z.T @ (y - y.mean()))
            / sapma
        )
        for ad, e in zip(g.etken, b, strict=True):
            if e * ESNEKLIK[ad] > 0:
                sonuc[ad] = float(np.clip(e, -3, 3))
    return sonuc


def cozumle(g: Gecmis) -> dict:
    """Geçmişin yapısı: hafta günü x saat, aylar, tatiller, saatlik fark ve sıfıra yakın saatler."""
    n = len(g.fiyat)
    son = g.fiyat[-min(n, 364) :]
    ilk = g.son - timedelta(days=len(son))
    gun = (ilk.weekday() + np.arange(len(son))) % 7
    turler = np.array([tatil.gun_turu((ilk + timedelta(days=i)).date()) for i in range(len(son))])
    normal = (turler == tatil.NORMAL) & (gun < 5)
    ortalama = son.mean(axis=1)
    aylik = {}
    for i in range(n):
        aylik.setdefault((g.ilk_gun + timedelta(days=i)).strftime("%m.%y"), []).append(
            g.fiyat[i].mean()
        )
    hafta_saat = [
        son[(gun == k) & (turler == 0)].mean(axis=0).tolist()
        if ((gun == k) & (turler == 0)).any()
        else None
        for k in range(7)
    ]
    temel = ortalama[normal].mean() if normal.any() else None
    return {
        "hafta_saat": hafta_saat,
        "aylar": [[ad, float(np.mean(x))] for ad, x in aylik.items()][-24:],
        "tatiller": [
            [
                tatil.ADLAR[t],
                int((turler == t).sum()),
                float(ortalama[turler == t].mean() / temel - 1),
            ]
            for t in range(1, 5)
            if temel and (turler == t).any()
        ],
        "gun_ici_fark": float((son.max(axis=1) - son.min(axis=1)).mean()),
        "dusuk_saat_orani": float((son < 0.1 * son.mean()).mean()),
        "tavan": float(g.fiyat.max()),
        "tavanda_saat_orani": float((son >= g.fiyat.max() - 0.5).mean()),
        "esneklik": ESNEKLIK | esneklik_olc(g),
        "olculen": list(esneklik_olc(g)),
    }


def _ortalamalar(ilk: datetime, tahmin: np.ndarray) -> dict:
    """Ölçek büyüdükçe daha uzun ortalamalar: gün, hafta, ay."""
    gun = len(tahmin)
    birim = "Gün" if gun <= 14 else "Hafta" if gun <= 62 else "Ay"
    gruplar = {}
    for i, fiyat in enumerate(tahmin):
        tarih = ilk + timedelta(days=i)
        if birim == "Ay":
            ad = f"{tarih:%m.%Y}"
        elif birim == "Hafta":
            ad = f"{ilk + timedelta(days=i - i % 7):%d.%m.%Y} haftası"
        else:
            ad = f"{tarih:%d.%m.%Y}"
        gruplar.setdefault(ad, []).append(fiyat)
    satirlar = []
    for ad, gunler in gruplar.items():
        g = np.array(gunler)
        tipik = g.mean(axis=0)
        satirlar.append([ad, float(g.mean()), float(tipik.min()), float(tipik.max())])
    return {"birim": birim, "satirlar": satirlar}


def gerceklesme_orani(g: Gecmis, kaskat: Kaskat, deneme: int = 14) -> dict:
    """Bir gün önceki tahminle yapılan plan, fiyatı bilen planın gelirinin ne kadarını getirirdi?

    Son `deneme` günün her biri için, modelin ilk 24 saatindeki su ile iki plan yapılır; ikisi de
    gerçekleşen fiyatla satılır.
    """
    ilk = kaskat.santraller[0]
    if ilk.adim_saat != 1 or ilk.adim_sayisi < 24:
        raise SenaryoHatasi("Bu deneme için model saatlik ve en az 24 adım olmalı")
    n = len(g.fiyat)
    kesimler = [k for k in range(n - deneme, n) if k >= EN_AZ_GUN]
    if len(kesimler) < 5:
        raise SenaryoHatasi(f"Bu deneme için en az {EN_AZ_GUN + 5} günlük fiyat geçmişi gerekli")

    def bir_gun(fiyat):
        return replace(
            kaskat,
            santraller=tuple(
                replace(
                    s,
                    giris_m3s=s.giris_m3s[:24],
                    can_suyu_m3s=s.can_suyu_m3s[:24],
                    fiyat_tl_mwh=tuple(fiyat.tolist()),
                    rezervuar=replace(s.rezervuar, son_min_hm3=s.rezervuar.baslangic_hm3),
                )
                for s in kaskat.santraller
            ),
        )

    # Yöntem, denenen günlerden önceki verilerle seçilir
    on_secim = tahmin_et(_kes(g, kesimler[0]), 1)["yontem"]
    yontem = next(f for ad, f in YONTEMLER.values() if ad == on_secim)
    bilen, tahminli, basit = 0.0, 0.0, 0.0
    try:
        for k in kesimler:
            gercek = bir_gun(g.fiyat[k])
            bilen += planla_kaskat(gercek).gelir_tl
            onceki, gelirler = _kes(g, k), []
            for f in (yontem, benzer_gun):
                plan = planla_kaskat(bir_gun(f(onceki, 1)[0]))
                seriler = [s.plan for s in plan.santraller]
                gelirler.append(simule_kaskat(gercek, seriler).gelir_tl)
            tahminli += gelirler[0]
            basit += gelirler[1]
    except CozumYok as hata:
        raise SenaryoHatasi(f"Modelin ilk günü tek başına planlanamıyor. {hata}") from None
    if bilen <= 0:
        raise SenaryoHatasi("Denenen günlerde gelir yok, oran hesaplanamıyor")
    return {
        "oran": max(0.0, min(1.0, tahminli / bilen)),
        "gun": len(kesimler),
        "yontem": on_secim,
        "bilen_tl": bilen,
        "tahminli_tl": tahminli,
        "basit_tl": basit,
    }


def sentetik_gecmis(gun: int = 400) -> dict:
    """Uygulamayı denemek için uydurma fiyat geçmişi; gerçek piyasa verisi değildir."""
    rng = np.random.default_rng(7)
    ilk = datetime(2025, 1, 1, tzinfo=TR)
    saat = np.arange(24)
    bicim = 0.55 * np.exp(-((saat - 20) ** 2) / 12) + 0.3 * np.exp(-((saat - 9) ** 2) / 8)
    bicim -= 0.45 * np.exp(-((saat - 13) ** 2) / 9) + 0.15 * np.exp(-((saat - 4) ** 2) / 10)
    fiyat, sapma = np.empty((gun, 24)), 0.0
    etken = {"gaz": np.empty(gun), "talep": np.empty(gun), "su": np.empty(gun)}
    gaz = 1.0
    for d in range(gun):
        yil = 2 * np.pi * d / 365
        sapma = 0.8 * sapma + rng.normal(0, 130)
        tarih = ilk + timedelta(days=d)
        pazar, dini = tatil.etkin_gun(tarih.date()) == 6, tatil.gun_turu(tarih.date()) == 2
        gaz = np.clip(gaz * (1 + rng.normal(0, 0.01)), 0.6, 1.6)
        su = 0.55 + 0.25 * np.sin(yil - 0.9)
        talep = 900 + 90 * np.cos(2 * yil - 0.6) - 120 * pazar - 110 * dini + rng.normal(0, 15)
        etken["gaz"][d], etken["su"][d], etken["talep"][d] = 14000 * gaz, 100 * su, talep
        duzey = 2300 + 250 * np.cos(yil * 2 - 0.6) + 0.5 * sapma - 350 * pazar - 450 * dini
        duzey += 700 * (gaz - 1) - 500 * (su - 0.55)
        gunes = 1 + 0.5 * np.sin(yil - np.pi / 2)
        fiyat[d] = duzey * (1 + bicim * gunes * 0.8) + rng.normal(0, 90, 24)
    return {
        "ilk_gun": ilk.isoformat(timespec="minutes"),
        "fiyat_tl_mwh": np.round(np.clip(fiyat, 0, 3400), 2).ravel().tolist(),
        "etken": {
            "ilk_gun": ilk.isoformat(timespec="minutes"),
            "degerler": {ad: np.round(x, 2).tolist() for ad, x in etken.items()},
        },
        "notlar": ["Bu geçmiş uydurmadır; gerçek PTF değildir."],
        "sentetik": True,
    }
