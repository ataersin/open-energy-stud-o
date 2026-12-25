"""Pencerenin görünüm tercihleri. Projeye değil, bu bilgisayara aittir."""

import json

from hesplan.denetim import SenaryoHatasi
from hesplan.uygulama import depo

DOSYA = "tercihler.json"
SECENEKLER = {
    "tema": ("sistem", "acik", "koyu"),
    "gunluk": (True, False),
    "guncelleme": (True, False),  # açılışta yeni sürüme bakılsın mı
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
    yeni = oku() | {ad: deger}
    depo.yaz(depo.ana_klasor() / DOSYA, json.dumps(yeni, ensure_ascii=False).encode())
    return yeni
