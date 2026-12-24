"""Yazıyla gelen sayılarda nokta ve virgülün anlamı. Kural: docs/kararlar/0027-guven-duzeltmeleri.md"""

import re

_TEK_NOKTA = re.compile(r"[-−]?[1-9]\d{0,2}\.\d{3}")


def belirsiz(metin: str) -> bool:
    """12.345 hem on iki bin üç yüz kırk beş hem 12,345 olabilir."""
    return bool(_TEK_NOKTA.fullmatch(metin))


def belirsiz_yazisi(metin: str) -> str:
    return (
        f"{metin} iki türlü okunabilir. {metin.replace('.', '')} veya "
        f"{metin.replace('.', ',')} yazın"
    )
