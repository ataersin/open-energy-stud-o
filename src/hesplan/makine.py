"""Türbin tipi, ünite sayısı, verim eğrisi ve boru kaybı.

Kurallar ve kaynaklar: docs/kararlar/0005-makine.md
"""

import math
from dataclasses import dataclass, fields, replace
from functools import lru_cache
from itertools import pairwise

from hesplan.denetim import SenaryoHatasi, _alanlar, _sayi
from hesplan.fizik import guc_mw
from hesplan.su_yolu import kayiplar

# tip: (ekrandaki ad, en az debi oranı, önerilen düşü aralığı m)
TIPLER = {
    "francis": ("Francis", 0.40, (25, 350)),
    "kaplan": ("Kaplan", 0.15, (2, 40)),
    "uskur": ("Sabit kanatlı pervane", 0.75, (2, 40)),
    "pelton": ("Pelton", 0.10, (50, 1300)),
    "capraz": ("Çapraz akışlı (Banki)", 0.15, (5, 200)),
    "ozel": ("Kendi eğrim", 0.40, None),
    "sabit": ("Sabit verim", 0.0, None),
}


@dataclass(frozen=True)
class Makine:
    """Bir santraldeki eş üniteler ve ortak cebri boru.

    Santralin `turbin_maks_m3s` değeri bütün ünitelerin toplamıdır, `verim` ise en yüksek toplam
    verimdir. Boru kaybı yazılırsa `net_dusu_m` boru kaybından önceki düşüdür.
    """

    turbin_tipi: str = "francis"
    unite_sayisi: int = 1
    en_az_debi_orani: float | None = None  # bir ünitenin tam debisine oran; yoksa tipin değeri
    en_az_calisma_saat: float = 3
    en_az_durus_saat: float = 1
    start_gideri_tl: float = 0
    bastaki_unite: int = 0  # dönem başlarken çalışan ünite
    jet_sayisi: int = 2  # yalnız Pelton
    verim_egrisi: tuple[tuple[float, float], ...] | None = (
        None  # yalnız "ozel": (debi oranı, verim)
    )
    boru_kaybi_m: float = 0  # tam debide
    boru_capi_m: float | None = None  # çap ve boy yazılırsa kayıp bunlardan hesaplanır
    boru_boyu_m: float | None = None
    boru_puruzlulugu_mm: float = 0.1
    yerel_kayip_k: float = 0  # ağız, dirsek ve vananın toplam kayıp katsayısı
    su_sicakligi_c: float = 15
    asinma_kaybi_orani: float = 0  # kumun en iyi noktadaki verimden götürdüğü pay
    su_agirligi_orani: float = 1  # suyun gerçek ağırlığının 1000 x 9,81 N/m3 değerine oranı

    @classmethod
    def sozlukten(cls, veri: dict) -> "Makine":
        _alanlar(veri, "makine", set(), {f.name for f in fields(cls)})
        return cls(**veri)

    def __post_init__(self):
        if self.turbin_tipi not in TIPLER:
            raise SenaryoHatasi(
                f"turbin_tipi şunlardan biri olmalı: {', '.join(TIPLER)}. "
                f"Bulunan: {self.turbin_tipi!r}"
            )
        for ad, en_az in (("unite_sayisi", 1), ("bastaki_unite", 0), ("jet_sayisi", 1)):
            deger = getattr(self, ad)
            _sayi(ad, deger)
            if deger != int(deger) or deger < en_az:
                raise SenaryoHatasi(f"{ad} en az {en_az} olan bir tam sayı olmalı: {deger}")
            object.__setattr__(self, ad, int(deger))
        if self.unite_sayisi > 12:
            raise SenaryoHatasi(f"unite_sayisi en çok 12 olabilir: {self.unite_sayisi}")
        if self.bastaki_unite > self.unite_sayisi:
            raise SenaryoHatasi("bastaki_unite, unite_sayisi değerinden büyük olamaz")
        if self.en_az_debi_orani is None:
            oran = 0.30 if self.turbin_tipi == "pelton" and self.jet_sayisi == 1 else None
            object.__setattr__(self, "en_az_debi_orani", oran or TIPLER[self.turbin_tipi][1])
        for ad in (
            "en_az_debi_orani",
            "en_az_calisma_saat",
            "en_az_durus_saat",
            "start_gideri_tl",
            "boru_kaybi_m",
            "yerel_kayip_k",
            "su_sicakligi_c",
            "asinma_kaybi_orani",
            "su_agirligi_orani",
        ):
            _sayi(ad, getattr(self, ad))
            if getattr(self, ad) < 0:
                raise SenaryoHatasi(f"{ad} negatif olamaz: {getattr(self, ad)}")
        if self.en_az_debi_orani > 1:
            raise SenaryoHatasi(f"en_az_debi_orani en çok 1 olabilir: {self.en_az_debi_orani}")
        if self.asinma_kaybi_orani > 0.3:
            raise SenaryoHatasi(
                f"asinma_kaybi_orani en çok 0.3 olabilir: {self.asinma_kaybi_orani}"
            )
        if not 0.9 <= self.su_agirligi_orani <= 1.1:
            raise SenaryoHatasi(
                f"su_agirligi_orani 0.9 ile 1.1 arasında olmalı: {self.su_agirligi_orani}"
            )
        if self.su_sicakligi_c > 40:
            raise SenaryoHatasi(f"su_sicakligi_c en çok 40 olabilir: {self.su_sicakligi_c}")
        if (self.boru_capi_m is None) != (self.boru_boyu_m is None):
            raise SenaryoHatasi("boru_capi_m ve boru_boyu_m birlikte yazılmalı")
        for ad in ("boru_capi_m", "boru_boyu_m", "boru_puruzlulugu_mm"):
            if getattr(self, ad) is not None:
                _sayi(ad, getattr(self, ad))
                if getattr(self, ad) <= 0:
                    raise SenaryoHatasi(f"{ad} pozitif olmalı: {getattr(self, ad)}")
        if self.turbin_tipi == "ozel":
            object.__setattr__(self, "verim_egrisi", _egri_denetle(self.verim_egrisi))

    def boru_kaybi(self, debi_m3s: float, tam_debi_m3s: float | None = None) -> float:
        """Borudan geçen debide kayıp (m). Elle yazılan kayıp tam debidedir, debinin karesiyle azalır."""
        if self.boru_capi_m is None:
            return self.boru_kaybi_m * (debi_m3s / (tam_debi_m3s or debi_m3s)) ** 2
        return boru_kaybi_m(
            debi_m3s,
            self.boru_capi_m,
            self.boru_boyu_m,
            self.boru_puruzlulugu_mm,
            self.yerel_kayip_k,
            self.su_sicakligi_c,
        )

    def goreli_verim(self, oran: float, dusu_m: float) -> float:
        """Ünite debisinin tam debiye oranı için verimin en yüksek verime oranı."""
        oran = min(1.0, oran)
        # Aşınmış kanat kısmi yükte daha çok kaybettirir: %25 yükte tam yüktekinin iki katı
        asinma = self.asinma_kaybi_orani * (1 + (1 - oran) / 0.75)
        return _goreli_verim(self, oran, dusu_m) * (1 - asinma)

    def adim_sayisi(self, saat: float, adim_saat: float) -> int:
        """En az sürenin adım karşılığı; adıma sığmazsa yukarı yuvarlanır."""
        return max(1, math.ceil(saat / adim_saat - 1e-9))


def _egri_denetle(egri) -> tuple[tuple[float, float], ...]:
    if not isinstance(egri, (list, tuple)) or len(egri) < 2:
        raise SenaryoHatasi("verim_egrisi en az iki [debi oranı, verim] noktası içermeli")
    noktalar = []
    for nokta in egri:
        if not isinstance(nokta, (list, tuple)) or len(nokta) != 2:
            raise SenaryoHatasi("verim_egrisi [[debi oranı, verim], ...] biçiminde olmalı")
        for x in nokta:
            _sayi("verim_egrisi", x)
            if not 0 <= x <= 1:
                raise SenaryoHatasi(f"verim_egrisi değerleri 0 ile 1 arasında olmalı: {x}")
        noktalar.append(tuple(nokta))
    if any(b[0] <= a[0] for a, b in pairwise(noktalar)):
        raise SenaryoHatasi("verim_egrisi debi oranına göre artarak sıralanmalı")
    if max(v for _, v in noktalar) <= 0:
        raise SenaryoHatasi("verim_egrisi içinde pozitif verim olmalı")
    return tuple(noktalar)


def _goreli_verim(makine: Makine, x: float, dusu_m: float) -> float:
    tip = makine.turbin_tipi
    if tip == "sabit":
        return 1.0
    if tip == "ozel":
        return _ara_deger(makine.verim_egrisi, x) / max(v for _, v in makine.verim_egrisi)
    if tip == "francis":
        # Özgül hız bağıntısı önerilen düşü aralığının dışında anlamını yitirir.
        alt, ust = TIPLER["francis"][2]
        nq = 600 / math.sqrt(min(ust, max(alt, dusu_m)))
        tepe = 0.65 * nq**0.05
        if x < tepe:
            eta = 1 - 1.25 * ((tepe - x) / tepe) ** (3.94 - 0.0195 * nq)
        else:
            eta = 1 - ((x - tepe) / (1 - tepe)) ** 2 * 0.0072 * nq**0.4
    elif tip == "kaplan":
        eta = 1 - 3.5 * ((0.75 - x) / 0.75) ** 6
    elif tip == "uskur":
        eta = 1 - 1.25 * (1 - x) ** 1.13
    elif tip == "pelton":
        j = makine.jet_sayisi
        tepe = 0.662 + 0.001 * j
        eta = 1 - (1.31 + 0.025 * j) * abs((tepe - x) / tepe) ** (5.6 + 0.4 * j)
    else:  # çapraz akışlı; bağıntı mutlak verim verir, en yükseği 0,79
        eta = (0.79 - 0.15 * (1 - x) - 1.37 * (1 - x) ** 14) / 0.79
    return max(0.0, eta)


def _ara_deger(noktalar, x: float) -> float:
    if x <= noktalar[0][0]:
        return noktalar[0][1]
    for (x0, y0), (x1, y1) in pairwise(noktalar):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return noktalar[-1][1]


def boru_kaybi_m(
    debi_m3s: float,
    cap_m: float,
    boy_m: float,
    puruzluluk_mm: float,
    yerel_k: float = 0.0,
    sicaklik_c: float = 15.0,
) -> float:
    """Sürtünme (Darcy-Weisbach, Colebrook-White) ve yerel kayıpların toplamı (m)."""
    k = kayiplar(debi_m3s, cap_m, boy_m, puruzluluk_mm, yerel_k, sicaklik_c)
    return k["surtunme_m"] + k["yerel_m"]


def santral_gucu_mw(santral, debi_m3s: float, unite: int, dusu_m: float | None = None) -> float:
    """Santralin gücü (MW). Çalışan üniteler debiyi eşit paylaşır, boru ortaktır.

    `dusu_m`: göl seviyesinden gelen düşü, boru kaybından önce; yoksa net_dusu_m. Güç, çalışan
    ünitelerin net_dusu_m düşüsünde ve tam debideki gücünü geçmez (jeneratör sınırı)."""
    if santral.makine and (unite <= 0 or debi_m3s <= 0):
        return 0.0
    dusu, verim = dusu_ve_verim(santral, debi_m3s, unite, dusu_m)
    guc = guc_mw(debi_m3s, dusu, verim) if dusu > 0 and verim > 0 else 0.0
    if dusu_m is None or dusu_m <= santral.net_dusu_m:
        return guc
    return min(guc, guc_siniri_mw(santral, unite))


def guc_siniri_mw(santral, unite: int = 1) -> float:
    """Çalışan ünitelerin jeneratör sınırı (MW): anma düşüsünde ulaşılabilen en büyük güçteki payları.

    Verim tepesi tam yükün altında olabilir, bu yüzden tam yükteki güce bakılmaz."""
    pay = unite / santral.makine.unite_sayisi if santral.makine else 1
    return pay * _anma_gucu(santral)


@lru_cache(maxsize=64)
def _anma_gucu(santral) -> float:
    n = santral.makine.unite_sayisi if santral.makine else 1
    q = santral.turbin_maks_m3s
    return max(santral_gucu_mw(santral, q * k / 50, n) for k in range(25, 51))


def kurulu_guc_mw(santral) -> float:
    """Santralin net_dusu_m düşüsünde üretebileceği en büyük güç (MW), iletim kaybından önce."""
    return _anma_gucu(replace(santral, iletim_kaybi_orani=0.0))


def net_guc_mw(santral) -> float:
    """Santralin net_dusu_m düşüsünde satış noktasına verebileceği en büyük güç (MW)."""
    return _anma_gucu(santral)


def dusu_ve_verim(
    santral, debi_m3s: float, unite: int, dusu_m: float | None = None
) -> tuple[float, float]:
    """Boru kaybı düşülmüş düşü (m) ve o yükteki toplam verim (iletim kaybı dahil). `unite` en az 1 olmalı."""
    makine = santral.makine
    brut = santral.net_dusu_m if dusu_m is None else dusu_m
    if makine is None:
        return brut, santral.satis_verimi
    tam = santral.turbin_maks_m3s
    dusu = brut - (makine.boru_kaybi(debi_m3s, tam) if debi_m3s > 0 else 0.0)
    oran = debi_m3s / unite / (tam / makine.unite_sayisi)
    verim = santral.satis_verimi * makine.goreli_verim(oran, santral.net_dusu_m)
    return dusu, min(1.0, verim * makine.su_agirligi_orani)
