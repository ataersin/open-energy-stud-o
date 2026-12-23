"""Türkiye'nin resmî tatilleri: fiyat tahmininde günün talebini belirler.

Dinî bayramların ilk günleri 2016-2027 için Diyanet takviminden; sonrası hicrî takvim hesabıyla,
bir gün kayabilir.
"""

from datetime import date, timedelta
from functools import lru_cache

_RAMAZAN = "160705 170625 180615 190604 200524 210513 220502 230421 240410 250330 260320 270309"
_KURBAN = "160912 170901 180821 190811 200731 210720 220709 230628 240616 250606 260527 270516"
RESMI = ((1, 1), (4, 23), (5, 1), (5, 19), (7, 15), (8, 30), (10, 29))
NORMAL, RESMI_TATIL, DINI_BAYRAM, ARIFE, KOPRU = range(5)
ADLAR = ("Normal gün", "Resmî tatil", "Dinî bayram", "Arife", "Tatil arası gün")


def _hicri(yil: int, ay: int, gun: int) -> date:
    gun_no = (11 * yil + 3) // 30 + 354 * yil + 30 * ay - (ay - 1) // 2 + gun + 227015 - 385
    return date.fromordinal(gun_no - 1)


@lru_cache(maxsize=1)
def _bayramlar() -> dict[date, int]:
    gunler = {}
    for liste, ay, gun, sure in ((_RAMAZAN, 10, 1, 3), (_KURBAN, 12, 10, 4)):
        ilkler = [date(2000 + int(x[:2]), int(x[2:4]), int(x[4:])) for x in liste.split()]
        ilkler += [_hicri(y, ay, gun) for y in range(1449, 1500)]
        for ilk in ilkler:
            gunler.setdefault(ilk - timedelta(days=1), ARIFE)
            gunler.update({ilk + timedelta(days=k): DINI_BAYRAM for k in range(sure)})
    return gunler


@lru_cache(maxsize=20_000)
def gun_turu(gun: date) -> int:
    """Günün tatil türü. Tatille hafta sonu arasında kalan tek iş günü KOPRU sayılır."""
    tur = _tatil(gun)
    if tur or gun.weekday() >= 5:
        return tur
    once, sonra = gun - timedelta(days=1), gun + timedelta(days=1)

    def bos(g):
        return g.weekday() >= 5 or _tatil(g) in (RESMI_TATIL, DINI_BAYRAM)

    return KOPRU if bos(once) and bos(sonra) else NORMAL


def _tatil(gun: date) -> int:
    if gun in _bayramlar():
        return _bayramlar()[gun]
    return RESMI_TATIL if (gun.month, gun.day) in RESMI else NORMAL


def etkin_gun(gun: date) -> int:
    """Talebi benzeyen hafta günü (0 pazartesi): tatil pazar, arife ve köprü günü cumartesi gibidir."""
    tur = gun_turu(gun)
    if tur in (RESMI_TATIL, DINI_BAYRAM):
        return 6
    return max(5, gun.weekday()) if tur in (ARIFE, KOPRU) else gun.weekday()
