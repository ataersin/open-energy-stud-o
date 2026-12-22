"""Komut satırı: `hesplan senaryo.json` ve `hesplan ekonomi proje.json`"""

import argparse
import sys
from pathlib import Path

from hesplan.ekonomi_rapor import ekonomi_yaz, yuzde
from hesplan.planlayici import CozumYok, planla
from hesplan.proje import proje_oku
from hesplan.rapor import sayi, yaz
from hesplan.senaryo import SenaryoHatasi, senaryo_oku
from hesplan.simulator import duz_isletme


def main(argumanlar: list[str] | None = None) -> int:
    for akis in (sys.stdout, sys.stderr):  # eski Windows konsolunda Türkçe harf hatası olmasın
        if hasattr(akis, "reconfigure"):
            akis.reconfigure(errors="replace")
    argumanlar = sys.argv[1:] if argumanlar is None else argumanlar
    if argumanlar[:1] == ["ekonomi"]:
        return _ekonomi(argumanlar[1:])
    ayristirici = argparse.ArgumentParser(
        prog="hesplan",
        description="Bir HES için saatlik üretim planı çıkarır ve rapor yazar. "
        "Ekonomik analiz için: hesplan ekonomi proje.json",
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


def _ekonomi(argumanlar: list[str]) -> int:
    ayristirici = argparse.ArgumentParser(
        prog="hesplan ekonomi", description="Bir HES projesinin ekonomik analizini yapar."
    )
    ayristirici.add_argument("proje", type=Path, help="proje dosyası (.json)")
    ayristirici.add_argument("--cikti", type=Path, default=Path("sonuclar"), help="sonuç klasörü")
    secim = ayristirici.parse_args(argumanlar)
    try:
        sonuc, rapor = ekonomi_yaz(proje_oku(secim.proje), secim.cikti / secim.proje.stem)
    except (SenaryoHatasi, CozumYok, OSError) as hata:
        print(f"Hata: {hata}", file=sys.stderr)
        return 1
    print(f"NPV: {sayi(sonuc.npv_tl / 1e6, 1)} milyon TL, IRR: {yuzde(sonuc.irr)}")
    print(f"Rapor: {rapor.resolve()}")
    return 0
