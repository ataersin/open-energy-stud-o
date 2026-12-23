"""Proje ekonomisi: nakit akışı, NPV, IRR, LCOE, geri ödeme, duyarlılık.

Kurallar: docs/kararlar/0002-ekonomik-analiz.md
"""

import math
from dataclasses import dataclass, fields, replace

from hesplan.senaryo import SenaryoHatasi

IRR_ALT, IRR_UST, IRR_NOKTA = -0.99, 10.0, 4000


@dataclass(frozen=True)
class Proje:
    ad: str
    yatirim_tl: tuple[float, ...]  # yatırım yıllarına göre, ilki 0. yıl
    omur_yil: int
    yillik_enerji_mwh: float
    ortalama_fiyat_tl_mwh: float
    iskonto_orani: float
    sabit_gider_tl_yil: float
    degisken_gider_tl_mwh: float = 0.0
    vergi_orani: float = 0.0
    amortisman_yil: int | None = None  # yazılmazsa ömür
    zarar_devir_yil: int = 5
    hurda_tl: float = 0.0
    yenileme_tl: tuple[tuple[int, float], ...] = ()  # (işletme yılı, tutar)

    def __post_init__(self):
        if self.amortisman_yil is None:
            object.__setattr__(self, "amortisman_yil", self.omur_yil)
        for ad in ("omur_yil", "amortisman_yil", "zarar_devir_yil"):
            alt = 0 if ad == "zarar_devir_yil" else 1
            deger = getattr(self, ad)
            if type(deger) is not int or not alt <= deger <= 200:
                raise SenaryoHatasi(f"{ad} {alt} ile 200 arasında tam sayı olmalı: {deger!r}")
        if not self.yatirim_tl:
            raise SenaryoHatasi("yatirim_tl en az bir yıl içermeli")
        for i, x in enumerate(self.yatirim_tl):
            _negatif_olmayan(f"yatirim_tl, {i}. yıl", x)
        for ad in (
            "yillik_enerji_mwh",
            "sabit_gider_tl_yil",
            "degisken_gider_tl_mwh",
            "hurda_tl",
            "vergi_orani",
        ):
            _negatif_olmayan(ad, getattr(self, ad))
        _sayi("ortalama_fiyat_tl_mwh", self.ortalama_fiyat_tl_mwh)
        _sayi("iskonto_orani", self.iskonto_orani)
        for ad in ("iskonto_orani", "vergi_orani"):
            if not -1 < getattr(self, ad) < 1:
                raise SenaryoHatasi(f"{ad} oran olmalı: {getattr(self, ad)} (yüzde 8 için 0.08)")
        for yil, tutar in self.yenileme_tl:
            if type(yil) is not int or not 1 <= yil <= self.omur_yil:
                raise SenaryoHatasi(f"yenileme yılı 1 ile {self.omur_yil} arasında olmalı: {yil!r}")
            _negatif_olmayan(f"yenileme, {yil}. yıl", tutar)


@dataclass(frozen=True)
class Yil:
    yil: int
    yatirim_tl: float
    enerji_mwh: float
    gelir_tl: float
    isletme_tl: float
    yenileme_tl: float
    hurda_tl: float
    vergi_tl: float

    @property
    def net_tl(self) -> float:
        giren = self.gelir_tl + self.hurda_tl
        return giren - self.isletme_tl - self.yenileme_tl - self.vergi_tl - self.yatirim_tl


@dataclass(frozen=True)
class EkonomiSonucu:
    yillar: tuple[Yil, ...]
    npv_tl: float
    irr: float | None
    irr_notu: str
    lcoe_tl_mwh: float | None
    geri_odeme_yil: float | None
    iskontolu_geri_odeme_yil: float | None


def nakit_akisi(p: Proje) -> tuple[Yil, ...]:
    yatirim = math.fsum(p.yatirim_tl)
    gelir = p.yillik_enerji_mwh * p.ortalama_fiyat_tl_mwh
    isletme = p.sabit_gider_tl_yil + p.yillik_enerji_mwh * p.degisken_gider_tl_mwh
    yillar = [Yil(i, x, 0, 0, 0, 0, 0, 0) for i, x in enumerate(p.yatirim_tl)]
    zararlar: list[list[float]] = []  # [oluştuğu işletme yılı, kalan zarar]
    for n in range(1, p.omur_yil + 1):
        yenileme = math.fsum(tutar for yil, tutar in p.yenileme_tl if yil == n)
        amortisman = yatirim / p.amortisman_yil if n <= p.amortisman_yil else 0.0
        matrah = gelir - isletme - yenileme - amortisman
        hurda = 0.0
        if n == p.omur_yil:
            hurda = p.hurda_tl
            matrah += hurda - yatirim * max(0, 1 - n / p.amortisman_yil)
        zararlar = [z for z in zararlar if n - z[0] <= p.zarar_devir_yil]
        if matrah < 0:
            zararlar.append([n, -matrah])
            matrah = 0.0
        for z in zararlar:
            dusulen = min(matrah, z[1])
            z[1] -= dusulen
            matrah -= dusulen
        yillar.append(
            Yil(
                yil=len(p.yatirim_tl) + n - 1,
                yatirim_tl=0.0,
                enerji_mwh=p.yillik_enerji_mwh,
                gelir_tl=gelir,
                isletme_tl=isletme,
                yenileme_tl=yenileme,
                hurda_tl=hurda,
                vergi_tl=matrah * p.vergi_orani,
            )
        )
    return tuple(yillar)


def npv(akis, oran: float) -> float:
    return math.fsum(x / (1 + oran) ** t for t, x in enumerate(akis))


def irr(akis) -> tuple[float | None, str]:
    """Tek bir iç verim oranı varsa onu, yoksa None ile nedenini verir."""
    # Taramada (1+r) eşit oranlı büyütülür; düşük oranlar daha sık denenir.
    son = len(akis) - 1

    def f(oran):  # NPV ile aynı işaret; negatif oranda taşmasın diye son yıla taşınır
        if oran < 0:
            return math.fsum(x * (1 + oran) ** (son - t) for t, x in enumerate(akis))
        return npv(akis, oran)

    kat = ((1 + IRR_UST) / (1 + IRR_ALT)) ** (1 / IRR_NOKTA)
    oranlar = [(1 + IRR_ALT) * kat**i - 1 for i in range(IRR_NOKTA + 1)]
    isaret = [f(r) > 0 for r in oranlar]
    kokler = []
    for i in range(IRR_NOKTA):
        if isaret[i] == isaret[i + 1]:
            continue
        alt, ust = oranlar[i], oranlar[i + 1]
        for _ in range(80):
            orta = (alt + ust) / 2
            if (f(orta) > 0) == isaret[i]:
                alt = orta
            else:
                ust = orta
        kokler.append((alt + ust) / 2)
    if not any(x < 0 for x in akis) or not any(x > 0 for x in akis):
        return None, "Nakit akışı hiç işaret değiştirmediği için IRR yok."
    if not kokler:
        return None, "Aranan aralıkta NPV'yi sıfır yapan oran yok."
    if len(kokler) > 1:
        liste = ", ".join(f"%{100 * k:.1f}".replace(".", ",") for k in kokler)
        return None, f"Birden çok IRR var ({liste}); karar için NPV kullanın."
    return kokler[0], ""


def geri_odeme(akis) -> float | None:
    birikim, onceki, sonuc = 0.0, 0.0, None
    for t, x in enumerate(akis):
        onceki, birikim = birikim, birikim + x
        if birikim < 0:
            sonuc = None
        elif onceki < 0:
            sonuc = t - 1 + -onceki / x
    return sonuc


def degerlendir(p: Proje) -> EkonomiSonucu:
    yillar = nakit_akisi(p)
    akis = [y.net_tl for y in yillar]
    r = p.iskonto_orani
    oran, notu = irr(akis)
    maliyet = [y.yatirim_tl + y.isletme_tl + y.yenileme_tl - y.hurda_tl for y in yillar]
    enerji = npv([y.enerji_mwh for y in yillar], r)
    return EkonomiSonucu(
        yillar=yillar,
        npv_tl=npv(akis, r),
        irr=oran,
        irr_notu=notu,
        lcoe_tl_mwh=npv(maliyet, r) / enerji if enerji > 0 else None,
        geri_odeme_yil=geri_odeme(akis),
        iskontolu_geri_odeme_yil=geri_odeme([x / (1 + r) ** t for t, x in enumerate(akis)]),
    )


def duyarlilik(p: Proje, pay: float = 0.2) -> list[tuple[str, float, float]]:
    """Her girdi tek başına ±pay değişince NPV: (ad, düşük girdide, yüksek girdide)."""

    def olcekle(k: float) -> dict[str, dict]:
        return {
            "Elektrik fiyatı": {"ortalama_fiyat_tl_mwh": p.ortalama_fiyat_tl_mwh * k},
            "Üretim (su)": {"yillik_enerji_mwh": p.yillik_enerji_mwh * k},
            "Yatırım": {"yatirim_tl": tuple(x * k for x in p.yatirim_tl)},
            "İşletme gideri": {
                "sabit_gider_tl_yil": p.sabit_gider_tl_yil * k,
                "degisken_gider_tl_mwh": p.degisken_gider_tl_mwh * k,
            },
            "İskonto oranı": {"iskonto_orani": p.iskonto_orani * k},
        }

    def hesap(k):
        return {ad: degerlendir_npv(replace(p, **d)) for ad, d in olcekle(k).items()}

    dusuk, yuksek = hesap(1 - pay), hesap(1 + pay)
    satirlar = [(ad, dusuk[ad], yuksek[ad]) for ad in dusuk]
    return sorted(satirlar, key=lambda s: -abs(s[2] - s[1]))


def _kok(f, alt: float, ust: float) -> float | None:
    """Tekdüze f'nin [alt, ust] içindeki sıfırı; işaret değişmiyorsa None."""
    a, b = f(alt) > 0, f(ust) > 0
    if a == b:
        return None
    for _ in range(100):
        orta = (alt + ust) / 2
        alt, ust = (orta, ust) if (f(orta) > 0) == a else (alt, orta)
    return (alt + ust) / 2


def karlilik(p: Proje) -> dict:
    """Başabaş noktaları, iskontolu MWh başına kârın bileşenleri ve NPV'nin iskonto oranına tepkisi.

    Yatırım değişince yıllık sabit gider aynı kalır."""
    yillar, r = nakit_akisi(p), p.iskonto_orani
    enerji = npv([y.enerji_mwh for y in yillar], r)
    yatirim = npv([y.yatirim_tl for y in yillar], r)
    bas = {"fiyat_tl_mwh": None, "yatirim_kati": None, "uretim_kati": None}
    if enerji > 0 and yatirim > 0:
        ust = 1000 * max(1.0, abs(p.ortalama_fiyat_tl_mwh))
        bas["fiyat_tl_mwh"] = _kok(
            lambda x: degerlendir_npv(replace(p, ortalama_fiyat_tl_mwh=x)), 0.0, ust
        )
        bas["yatirim_kati"] = _kok(
            lambda x: degerlendir_npv(replace(p, yatirim_tl=tuple(x * y for y in p.yatirim_tl))),
            0.0,
            1000.0,
        )
        bas["uretim_kati"] = _kok(
            lambda x: degerlendir_npv(replace(p, yillik_enerji_mwh=x * p.yillik_enerji_mwh)),
            0.0,
            1000.0,
        )
    pay = None
    if enerji > 0:
        kalem = {
            "satis": [y.gelir_tl for y in yillar],
            "isletme": [y.isletme_tl for y in yillar],
            "yatirim": [y.yatirim_tl + y.yenileme_tl - y.hurda_tl for y in yillar],
            "vergi": [y.vergi_tl for y in yillar],
        }
        pay = {k: npv(v, r) / enerji for k, v in kalem.items()}
        pay["kar"] = pay["satis"] - pay["isletme"] - pay["yatirim"] - pay["vergi"]
    akis = [y.net_tl for y in yillar]
    return {
        "basabas": bas,
        "mwh_tl": pay,
        "karlilik_endeksi": npv(akis, r) / yatirim if yatirim > 0 else None,
        "yillik_es_kar_tl": npv(akis, r) / npv([0.0] + [1.0] * p.omur_yil, r),
        "iskonto_egrisi": [[x / 100, npv(akis, x / 100)] for x in range(21)],
    }


def degerlendir_npv(p: Proje) -> float:
    return npv([y.net_tl for y in nakit_akisi(p)], p.iskonto_orani)


def _sayi(ad: str, x) -> None:
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        raise SenaryoHatasi(f"{ad} bir sayı olmalı: {x!r}")


def _negatif_olmayan(ad: str, x) -> None:
    _sayi(ad, x)
    if x < 0:
        raise SenaryoHatasi(f"{ad} negatif olamaz: {x}")


PROJE_ALANLARI = frozenset(f.name for f in fields(Proje))
