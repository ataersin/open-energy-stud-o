"""Yazıyla gelen sayılarda nokta ve virgülün anlamı. Kural: docs/kararlar/0027-guven-duzeltmeleri.md

Ekrandaki karşılığı web/sayioku.js'tir; ikisi tests/test_sayi.py'deki aynı örneklerle sınanır.
"""

import math
import re

from hesplan.denetim import SenaryoHatasi

_TEK_NOKTA = re.compile(r"-?[1-9]\d{0,2}\.\d{3}")
_US = r"(?:[eE][-+]?\d+)?"


def _kalip(ondalik: str) -> re.Pattern:
    """Ondalık ayırıcısı bilinen sayı; öbür ayırıcı yalnız doğru yerdeyse binliktir."""
    o, b = re.escape(ondalik), re.escape("," if ondalik == "." else ".")
    return re.compile(rf"-?(?:(?:\d+|[1-9]\d{{0,2}}(?:{b}\d{{3}})+)(?:{o}\d*)?|{o}\d+){_US}")


_KALIP = {x: _kalip(x) for x in ".,"}


def temizle(metin: str) -> str:
    return re.sub(r"\s", "", metin).replace("−", "-")


def belirsiz(metin: str) -> bool:
    """12.345 hem on iki bin üç yüz kırk beş hem 12,345 olabilir."""
    return bool(_TEK_NOKTA.fullmatch(temizle(metin)))


def belirsiz_yazisi(metin: str) -> str:
    return (
        f"{metin} iki türlü okunabilir. {metin.replace('.', '')} veya "
        f"{metin.replace('.', ',')} yazın"
    )


def uygun_ondaliklar(metin: str) -> set[str]:
    """Yazının, hangi ondalık ayırıcıyla kurallı bir sayı olduğu."""
    m = temizle(metin)
    return {x for x, kalip in _KALIP.items() if kalip.fullmatch(m)}


def oku(metin: str, ondalik: str | None = None) -> float | None:
    """Kurallı ve sonlu sayı, değilse None. `ondalik` bilinmiyorsa belirsiz yazı hata verir."""
    m = temizle(metin)
    uygun = uygun_ondaliklar(m)
    if ondalik is None:
        if belirsiz(m):
            raise SenaryoHatasi(belirsiz_yazisi(m))
        ondalik = "," if "," in uygun else "."  # tek virgül ondalıktır: 12,345
    if ondalik not in uygun:
        return None
    x = float(m.replace("," if ondalik == "." else ".", "").replace(ondalik, "."))
    return x if math.isfinite(x) else None
