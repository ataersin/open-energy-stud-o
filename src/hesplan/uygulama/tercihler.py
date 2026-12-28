"""Pencerenin görünüm tercihleri. Projeye değil, bu bilgisayara aittir."""

import json
import threading

from hesplan.denetim import SenaryoHatasi
from hesplan.uygulama import depo

DOSYA = "tercihler.json"
_KILIT = threading.Lock()
SECENEKLER = {
    "tema": ("sistem", "acik", "koyu"),
    "gunluk": (False, True),
    "aciklama": (True, False),  # ekranlardaki açıklama paragrafları
    "guncelleme": (True, False),  # açılışta yeni sürüme bakılsın mı
    # Gösterim birimleri; hesap ve proje dosyası bunlardan etkilenmez
    "debi": ("m3s", "ls"),
    "hacim": ("hm3", "binm3"),
    "guc": ("mw", "kw"),
    "para": ("tl", "usd"),
    "dil": ("tr", "en"),
}


def oku() -> dict:
    """Bozuk veya eski dosyadaki tanınmayan değerler yok sayılır, varsayılan ilk seçenektir."""
    try:
        d = json.loads((depo.ana_klasor() / DOSYA).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    return {ad: d[ad] if d.get(ad) in s else s[0] for ad, s in SECENEKLER.items()}


def yaz(ad: str, deger) -> dict:
    if deger not in SECENEKLER.get(ad, ()):
        raise SenaryoHatasi("Bilinmeyen tercih")
    with _KILIT:  # sunucu isteklere aynı anda bakar; okuma ile yazma arasına başka tercih girmesin
        yeni = oku() | {ad: deger}
        depo.yaz(depo.ana_klasor() / DOSYA, json.dumps(yeni, ensure_ascii=False).encode())
    return yeni
