"""SCADA'dan ölçüm okur: Modbus TCP veya SCADA'nın yazdığı CSV dosyası. Yalnız okur, hiç yazmaz.

Kurallar: docs/kararlar/0026-scada.md
"""

import csv
import math
import socket
import struct
import time
from pathlib import Path

from hesplan.denetim import SenaryoHatasi
from hesplan.sayi import belirsiz, belirsiz_yazisi

SURE_S = 3.0
SON_BAYT = 200_000
BICIM = {"int16": "h", "uint16": "H", "int32": "i", "uint32": "I", "float32": "f"}
ISLEV = {"holding": 3, "input": 4}  # yalnız okuma işlevleri
HATA = {1: "işlev desteklenmiyor", 2: "kayıt numarası yok", 3: "istek geçersiz", 4: "cihaz arızası"}


def istek(sira: int, birim: int, islev: int, ilk: int, adet: int) -> bytes:
    """Modbus TCP okuma isteği."""
    if islev not in ISLEV.values():
        raise SenaryoHatasi("Yalnız okuma işlevleri kullanılabilir")
    return struct.pack(">HHHBBHH", sira, 0, 6, birim, islev, ilk, adet)


def _al(s: socket.socket, n: int) -> bytes:
    veri = b""
    while len(veri) < n:
        parca = s.recv(n - len(veri))
        if not parca:
            raise SenaryoHatasi("Cihaz bağlantıyı kapattı")
        veri += parca
    return veri


def coz(kelimeler: bytes, bicim: str, ters: bool = False) -> float:
    """Kayıtların ham baytlarından sayı. ters: 32 bitte önce düşük kelime gelir."""
    if ters and len(kelimeler) == 4:
        kelimeler = kelimeler[2:] + kelimeler[:2]
    return float(struct.unpack(">" + BICIM[bicim], kelimeler)[0])


def _tam(ad, x, alt, ust) -> int:
    if type(x) is not int or not alt <= x <= ust:
        raise SenaryoHatasi(f"{ad} {alt} ile {ust} arasında tam sayı olmalı")
    return x


def modbus(g: dict) -> dict:
    """Her sinyalin ham değeri; okunamayan sinyalin yerine hata yazısı gelir."""
    adres = str(g.get("adres") or "").strip()
    if not adres:
        raise SenaryoHatasi("Cihazın ağ adresini yazın, örneğin 192.168.1.10")
    port = _tam("Port", g.get("port", 502), 1, 65535)
    birim = _tam("Cihaz numarası", g.get("birim", 1), 0, 255)
    deger, hata = {}, {}
    try:
        with socket.create_connection((adres, port), SURE_S) as s:
            s.settimeout(SURE_S)
            for i, (ad, k) in enumerate(g["sinyaller"].items(), 1):
                bicim, tur = k.get("bicim", "float32"), k.get("tur", "holding")
                if bicim not in BICIM or tur not in ISLEV:
                    raise SenaryoHatasi("Kayıt türü veya sayı biçimi tanınmadı")
                adet = 2 if bicim.endswith("32") else 1
                no = _tam("Kayıt numarası", k.get("no"), 0, 65536 - adet)
                s.sendall(istek(i, birim, ISLEV[tur], no, adet))
                sira, _, boy, _, islev = struct.unpack(">HHHBB", _al(s, 8))
                if not 3 <= boy <= 260:
                    raise SenaryoHatasi("Cihazın yanıtı Modbus TCP biçiminde değil")
                govde = _al(s, boy - 2)
                if sira != i:
                    raise SenaryoHatasi("Cihazın yanıtı istekle eşleşmiyor")
                if islev & 0x80:
                    hata[ad] = HATA.get(govde[0], f"cihaz hatası {govde[0]}")
                elif islev != ISLEV[tur] or govde[0] != 2 * adet or len(govde) != 1 + 2 * adet:
                    raise SenaryoHatasi("Cihazın yanıtı beklenen uzunlukta değil")
                else:
                    deger[ad] = coz(govde[1:], bicim, bool(k.get("ters")))
    except TimeoutError:
        raise SenaryoHatasi(f"{adres}:{port} {SURE_S:g} saniyede yanıt vermedi") from None
    except OSError as e:
        raise SenaryoHatasi(f"{adres}:{port} adresine bağlanılamadı: {e.strerror or e}") from None
    return {"deger": deger, "hata": hata, "zaman": time.time()}


def _temiz(metin: str) -> str:
    return metin.strip().replace("\u00a0", "").replace(" ", "")


def ondalik_bul(metinler) -> str | None:
    """Sütundaki öbür değerlerden ondalık ayırıcı. Kanıt yoksa veya çelişiyorsa None."""
    kanit = set()
    for m in map(_temiz, metinler):
        if "," in m:
            kanit.add("." if m.rfind(".") > m.rfind(",") else ",")
        elif m.count(".") > 1:
            kanit.add(",")
        elif "." in m and not belirsiz(m):
            kanit.add(".")
    return kanit.pop() if len(kanit) == 1 else None


def sayi(metin: str, ondalik: str | None = None) -> float | None:
    """1.234,5 ve 1234.5 biçimleri. `ondalik` bilinmiyorsa 12.345 gibi belirsiz yazı hata verir."""
    m = _temiz(metin)
    if ondalik is None:
        if belirsiz(m):
            raise SenaryoHatasi(belirsiz_yazisi(m))
        ondalik = "," if m.rfind(",") > m.rfind(".") or m.count(".") > 1 else "."
    m = m.replace("." if ondalik == "," else ",", "").replace(ondalik, ".")
    try:
        x = float(m)
    except ValueError:
        return None
    return x if math.isfinite(x) else None


def dosya(g: dict) -> dict:
    """CSV'nin son dolu satırı. Sinyal, sütun başlığıyla eşlenir."""
    yol = Path(str(g.get("dosya") or "").strip().strip('"'))
    if yol.suffix.lower() not in (".csv", ".txt"):
        raise SenaryoHatasi("Dosya .csv veya .txt olmalı")
    try:
        with yol.open("rb") as d:
            bas = d.readline(20_000)
            son = d.seek(0, 2)
            basla = max(len(bas), son - SON_BAYT)
            d.seek(basla)
            kuyruk = d.read()
        zaman = yol.stat().st_mtime
    except OSError as e:
        raise SenaryoHatasi(f"Dosya okunamadı: {e.strerror or e}") from None
    if basla > len(bas):  # ortadan başlayan ilk satır yarım olabilir
        kuyruk = kuyruk.partition(b"\n")[2]

    def ac(b):
        try:
            return b.decode("utf-8-sig")
        except UnicodeDecodeError:
            return b.decode("cp1254", "replace")

    baslik = ac(bas).strip()
    ayrac = max(";\t,", key=baslik.count)
    sutun = [x.strip() for x in next(csv.reader([baslik], delimiter=ayrac), [])]
    # Yazımı süren son satır alınmaz: yalnız satır sonu gelmiş satırlar
    tam = ac(kuyruk[: kuyruk.rfind(b"\n") + 1])
    satirlar = [r for r in csv.reader(tam.splitlines(), delimiter=ayrac) if any(map(str.strip, r))]
    satirlar = [r for r in satirlar if len(r) == len(sutun)]
    if not satirlar:
        raise SenaryoHatasi("Dosyada başlığın altında tamamlanmış satır yok")
    secilen = {"nokta": ".", "virgul": ","}.get(g.get("ondalik"))
    if ayrac == ",":
        secilen = "."  # virgül sütun ayırıcıysa ondalık noktadır
    deger, hata = {}, {}
    for ad, k in g["sinyaller"].items():
        s = str(k.get("sutun") or "").strip()
        if s not in sutun:
            hata[ad] = "bu adda sütun yok"
            continue
        i = sutun.index(s)
        try:
            x = sayi(satirlar[-1][i], secilen or ondalik_bul(r[i] for r in satirlar))
        except SenaryoHatasi as e:
            hata[ad] = f"{e} veya dosyanın ondalık ayırıcısını seçin"
            continue
        if x is None:
            hata[ad] = "değer sayı değil"
        else:
            deger[ad] = x
    return {"deger": deger, "hata": hata, "zaman": zaman, "sutunlar": sutun}


def oku(g: dict) -> dict:
    """Ham değer x çarpan + eklenen."""
    if not g.get("sinyaller"):
        raise SenaryoHatasi("En az bir ölçüm tanımlayın")
    kaynak = {"modbus": modbus, "dosya": dosya}.get(g.get("kaynak"))
    if kaynak is None:
        raise SenaryoHatasi("Kaynak modbus veya dosya olmalı")
    r = kaynak(g)
    for ad, x in r["deger"].items():
        k = g["sinyaller"][ad]
        r["deger"][ad] = x * k.get("carpan", 1.0) + k.get("ekle", 0.0)
    bozuk = [ad for ad, x in r["deger"].items() if not math.isfinite(x)]
    for ad in bozuk:
        del r["deger"][ad]
        r["hata"][ad] = "değer sayı değil; sayı biçimini denetleyin"
    return r
