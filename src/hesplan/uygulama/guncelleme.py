"""Yeni sürüm olup olmadığına bakar, kurulum dosyasını indirip denetler ve başlatır.

Kurallar: docs/kararlar/0047-calisma-alani-ve-guncelleme.md
"""

import hashlib
import json
import re
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from importlib.resources import files
from pathlib import Path

from hesplan.denetim import SenaryoHatasi
from hesplan.uygulama.cevrim_ici import _getir

ADRES = "https://api.github.com/repos/ataersin/open-energy-stud-o/releases/tags/deneme"
INDIRME = "https://github.com/ataersin/open-energy-stud-o/releases/download/"
DOSYA = "HES-Planlayici-Kurulum.exe"
EN_BUYUK = 500_000_000  # bayt
PARCA = 1 << 18
_durum = {"asama": "yok", "inen": 0, "toplam": 0, "hata": None}
_kilit = threading.Lock()
_hazir: Path | None = None
kapat = None  # pencere açılınca verilir: kurulum başlayınca uygulamayı kapatır


def yapi() -> dict | None:
    """Kurulum dosyası hazırlanırken yazılan yapı bilgisi; kaynaktan çalışırken yoktur."""
    dosya = files("hesplan") / "surum.json"
    return json.loads(dosya.read_text(encoding="utf-8")) if dosya.is_file() else None


def _surum() -> dict:
    v = json.loads(_getir(ADRES, "Güncelleme"))
    ek = next((x for x in v["assets"] if x["name"] == DOSYA), None)
    ozet = re.fullmatch(r"sha256:([0-9a-f]{64})", (ek or {}).get("digest") or "")
    if ek is None or not ozet or not ek["browser_download_url"].startswith(INDIRME):
        raise SenaryoHatasi("Yayımlanan kurulum dosyası henüz hazır değil, biraz sonra deneyin")
    return {
        "yapi": v["target_commitish"],
        "zaman": v["published_at"],
        "notlar": v["body"] or "",
        "adres": ek["browser_download_url"],
        "ozet": ozet[1],
        "bayt": ek["size"],
    }


def bak() -> dict:
    """Yayımlanan yapı bu yapıdan farklıysa `yeni` doğrudur; geriye dönük sürüm yayımlanmaz."""
    simdiki, s = yapi(), _surum()
    return {
        "yeni": simdiki is not None and simdiki["yapi"] != s["yapi"],
        "simdiki": simdiki,
        "zaman": s["zaman"],
        "notlar": s["notlar"],
        "bayt": s["bayt"],
        "kurulabilir": sys.platform == "win32" and simdiki is not None,
    }


def durum() -> dict:
    return dict(_durum)


def indir() -> dict:
    """İndirmeyi arka planda başlatır; ilerlemesi `durum` ile okunur."""
    with _kilit:
        if _durum["asama"] != "iniyor":
            s = _surum()
            if not 0 < s["bayt"] <= EN_BUYUK:
                raise SenaryoHatasi("Kurulum dosyasının boyutu beklenenden farklı")
            _durum.update(asama="iniyor", inen=0, toplam=s["bayt"], hata=None)
            threading.Thread(target=_indir, args=(s,), daemon=True).start()
    return durum()


def _indir(s: dict) -> None:
    global _hazir
    try:
        yol = Path(tempfile.mkdtemp(prefix="hes-guncelleme-")) / DOSYA
        toplam = hashlib.sha256()
        istek = urllib.request.Request(s["adres"], headers={"User-Agent": "HES-Planlayici/1.0"})
        with urllib.request.urlopen(istek, timeout=60) as yanit, yol.open("wb") as f:
            while parca := yanit.read(PARCA):
                f.write(parca)
                toplam.update(parca)
                _durum["inen"] += len(parca)
                if _durum["inen"] > s["bayt"]:
                    break
        if _durum["inen"] != s["bayt"] or toplam.hexdigest() != s["ozet"]:
            yol.unlink()
            raise SenaryoHatasi("İnen dosya yayımlananla aynı değil, kurulmadı. Yeniden deneyin")
        _hazir = yol
        _durum["asama"] = "hazir"
    except (SenaryoHatasi, urllib.error.URLError, OSError) as hata:
        neden = str(hata) if isinstance(hata, SenaryoHatasi) else f"İndirme yarıda kaldı ({hata})"
        _durum.update(asama="hata", hata=neden)


def kur() -> None:
    """Denetlenmiş kurulumu başlatıp uygulamayı kapatır. Kurulum bitince uygulama yeniden açılır."""
    if _durum["asama"] != "hazir" or _hazir is None or sys.platform != "win32":
        raise SenaryoHatasi("Önce güncellemeyi indirin")
    subprocess.Popen([str(_hazir), "/SILENT", "/SUPPRESSMSGBOXES", "/YENIDENAC=1"])
    if kapat:
        threading.Timer(0.5, kapat).start()
