"""Komut satırı: hesplan senaryo.json"""

import argparse
import sys
from pathlib import Path

from hesplan.planlayici import CozumYok, planla
from hesplan.rapor import sayi, yaz
from hesplan.senaryo import SenaryoHatasi, senaryo_oku
from hesplan.simulator import duz_isletme


def main(argumanlar: list[str] | None = None) -> int:
    for akis in (sys.stdout, sys.stderr):  # eski Windows konsolunda Türkçe harf hatası olmasın
        if hasattr(akis, "reconfigure"):
            akis.reconfigure(errors="replace")
    ayristirici = argparse.ArgumentParser(
        prog="hesplan", description="Bir HES için saatlik üretim planı çıkarır ve rapor yazar."
    )
    ayristirici.add_argument("senaryo", type=Path, help="senaryo dosyası (.json)")
    ayristirici.add_argument(
        "--cikti", type=Path, default=Path("sonuclar"), help="sonuç klasörü (varsayılan: sonuclar)"
    )
    secim = ayristirici.parse_args(argumanlar)
    try:
        senaryo = senaryo_oku(secim.senaryo)
        plan = planla(senaryo)
        rapor = yaz(
            senaryo, plan, duz_isletme(senaryo), secim.senaryo, secim.cikti / secim.senaryo.stem
        )
    except (SenaryoHatasi, CozumYok, OSError) as hata:
        print(f"Hata: {hata}", file=sys.stderr)
        return 1
    print(f"Gelir: {sayi(plan.gelir_tl)} TL, enerji: {sayi(plan.enerji_mwh, 1)} MWh")
    print(f"Rapor: {rapor.resolve()}")
    return 0
