"""Girdi denetiminin ortak parçaları."""

import math


class SenaryoHatasi(ValueError):
    """Kullanıcının düzeltebileceği girdi hatası."""


def _sayi(ad: str, deger) -> None:
    if isinstance(deger, bool) or not isinstance(deger, (int, float)) or not math.isfinite(deger):
        raise SenaryoHatasi(f"{ad} bir sayı olmalı: {deger!r}")


def _alanlar(veri, yer: str, zorunlu: set[str], istege_bagli: set[str] = frozenset()) -> None:
    if not isinstance(veri, dict):
        raise SenaryoHatasi(f"{yer} bölümü {{...}} biçiminde olmalı")
    if eksik := zorunlu - veri.keys():
        raise SenaryoHatasi(f"{yer} bölümünde eksik alan: {', '.join(sorted(eksik))}")
    if fazla := veri.keys() - zorunlu - istege_bagli:
        raise SenaryoHatasi(
            f"{yer} bölümünde bilinmeyen alan: {', '.join(sorted(fazla))}. "
            "Alan adındaki birimi de kontrol edin"
        )


class PlanBulunamadi(Exception):
    """Planlayıcının modeli bu sınırlarla çözülemiyor."""


class SureBitti(PlanBulunamadi):
    """Çözücü süre sınırında hiç plan bulamadı; plan olmadığı kanıtlanmadı."""


SURE_BITTI = (
    "Süre içinde plan bulunamadı. Daha uzun zaman adımıyla veya daha az kuralla yeniden deneyin"
)
