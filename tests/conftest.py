from dataclasses import replace
from pathlib import Path

import pytest

from hesplan.senaryo import senaryo_oku

ORNEK = Path(__file__).parent.parent / "ornekler" / "tek_santral.json"


@pytest.fixture
def ornek():
    """Örnek senaryoyu, istenen değerleri değiştirerek verir. Sabit debi tek sayı yazılabilir."""

    def kur(santral=None, rezervuar=None, **alanlar):
        s = senaryo_oku(ORNEK)
        for ad in ("giris_m3s", "can_suyu_m3s", "fiyat_tl_mwh"):
            if isinstance(alanlar.get(ad), (int, float)):
                alanlar[ad] = (alanlar[ad],) * s.adim_sayisi
        if rezervuar:
            rezervuar = {"son_min_hm3": None} | rezervuar
        return replace(
            s,
            santral=replace(s.santral, **(santral or {})),
            rezervuar=replace(s.rezervuar, **(rezervuar or {})),
            **alanlar,
        )

    return kur
