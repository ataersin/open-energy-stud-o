"""Kullanıcının Excel veya CSV dosyasını, sütunlarını ekranda seçebilsin diye tablo olarak okur."""

import csv
import io
import zipfile
from datetime import date, datetime, time

from hesplan.denetim import SenaryoHatasi
from hesplan.fiyat import EN_BUYUK_SAYFA, dosya_metni

EN_COK_SATIR, EN_COK_SUTUN, EN_COK_SAYFA = 60_000, 40, 30


def oku(ad: str, veri: bytes) -> list[dict]:
    """[{ad, satirlar}] döndürür. Boş satırlar atılır; hücre sayı, ISO tarih, metin veya None'dır."""
    sayfalar = _excel(ad, veri) if veri[:2] == b"PK" else [{"ad": ad, "satirlar": _csv(ad, veri)}]
    sayfalar = [s for s in sayfalar if s["satirlar"]]
    if not sayfalar:
        raise SenaryoHatasi(f"{ad}: dosyada veri yok")
    return sayfalar


def _duzelt(satirlar, ad: str) -> list[list]:
    sonuc = []
    for r in satirlar:
        r = [_hucre(x) for x in r[:EN_COK_SUTUN]]
        while r and r[-1] is None:
            r.pop()
        if r:
            sonuc.append(r)
        if len(sonuc) > EN_COK_SATIR:
            raise SenaryoHatasi(f"{ad}: en çok {EN_COK_SATIR} satır okunur")
    return sonuc


def _hucre(x):
    if isinstance(x, datetime):
        return x.isoformat(sep=" ", timespec="minutes")
    if isinstance(x, (date, time)):
        return x.isoformat()
    if isinstance(x, bool) or (isinstance(x, str) and not x.strip()):
        return None
    return x.strip() if isinstance(x, str) else x


def _excel(ad: str, veri: bytes) -> list[dict]:
    from openpyxl import load_workbook
    from openpyxl.utils.exceptions import InvalidFileException

    try:
        with zipfile.ZipFile(io.BytesIO(veri)) as z:
            if sum(x.file_size for x in z.infolist()) > EN_BUYUK_SAYFA:
                raise SenaryoHatasi(f"{ad}: dosya çok büyük")
            # Excel belge türü tanımı yazmaz; varsa iç içe açılan tanımlarla bellek doldurabilir
            for x in z.namelist():
                if x.endswith((".xml", ".rels")) and b"<!DOCTYPE" in z.open(x).read(2000):
                    raise ValueError
        kitap = load_workbook(io.BytesIO(veri), read_only=True, data_only=True)
        return [
            {"ad": s.title, "satirlar": _duzelt(s.iter_rows(values_only=True), ad)}
            for s in kitap.worksheets[:EN_COK_SAYFA]
        ]
    except SenaryoHatasi:
        raise
    except (zipfile.BadZipFile, InvalidFileException, KeyError, ValueError, SyntaxError):
        raise SenaryoHatasi(f"{ad}: Excel dosyası okunamadı") from None


def _csv(ad: str, veri: bytes) -> list[list]:
    metin = dosya_metni(ad, veri)
    ilk = "\n".join(metin.splitlines()[:20])
    # Ondalık virgül yüzünden virgül en son denenir
    ayirac = max(("\t", ";", ","), key=lambda a: (ilk.count(a) > 0, a != ",", ilk.count(a)))
    try:
        return _duzelt(csv.reader(io.StringIO(metin), delimiter=ayirac), ad)
    except csv.Error:
        raise SenaryoHatasi(f"{ad}: dosya okunamadı") from None
