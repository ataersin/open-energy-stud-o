"""Türbin tipi, ünite sayısı, verim eğrisi ve boru kaybı.

Kurallar ve kaynaklar: docs/kararlar/0005-makine.md
"""

import math
from dataclasses import dataclass, fields, replace
from functools import lru_cache

from hesplan.denetim import SenaryoHatasi, _alanlar, _sayi
from hesplan.fizik import guc_mw
from hesplan.kuyruksuyu import Dere
from hesplan.su_yolu import kayiplar
from hesplan.uniteler import (
    Unite,
    anma_gucleri,
    en_buyuk_guc,
    ortalama_verim,
    paylastir,
    toplam_debi_m3s,
    uniteleri_denetle,
)
from hesplan.verim import DUSU_ETKISI, TIPLER, dusulu_verim, egri_denetle, goreli_verim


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
    boru_adedi: int = 1  # yan yana eş boru; çap bir borununkidir, debi eşit bölünür
    boru_puruzlulugu_mm: float = 0.1
    yerel_kayip_k: float = 0  # ağız, dirsek ve vananın toplam kayıp katsayısı
    isale_capi_m: float | None = None  # borunun önündeki basınçlı tünel (0061)
    isale_boyu_m: float | None = None
    isale_puruzlulugu_mm: float = 1.0
    su_sicakligi_c: float = 15
    asinma_kaybi_orani: float = 0  # kumun en iyi noktadaki verimden götürdüğü pay
    su_agirligi_orani: float = 1  # suyun gerçek ağırlığının 1000 x 9,81 N/m3 değerine oranı
    uniteler: tuple[Unite, ...] | None = (
        None  # farklı üniteler; varsa yukarıdaki ünite alanlarının yerine
    )
    en_cok_unite: int | None = None  # aynı anda çalışabilecek ünite; yalnız farklı ünitelerde
    dere: Dere | None = None  # santral çıkışı; varsa kuyruksuyunun yükselmesi düşüden iner
    dusuye_gore_verim: bool = False  # düşü tasarımdan ayrılınca verim değişsin (eş üniteler)
    rampa_m3s_saat: float | None = (
        None  # çalışan ünitelerin en az debisinin üstündeki suyun saatte en çok değişimi
    )

    @classmethod
    def sozlukten(cls, veri: dict) -> "Makine":
        _alanlar(veri, "makine", set(), {f.name for f in fields(cls)})
        return cls(**veri)

    def __post_init__(self):
        if self.uniteler is not None:
            object.__setattr__(self, "uniteler", uniteleri_denetle(self.uniteler))
            object.__setattr__(self, "unite_sayisi", len(self.uniteler))
            baslayan = sum(u.baslangicta_calisiyor for u in self.uniteler)
            object.__setattr__(self, "bastaki_unite", baslayan)
        if self.en_cok_unite is not None:
            _sayi("en_cok_unite", self.en_cok_unite)
            if self.en_cok_unite < 1 or self.en_cok_unite != int(self.en_cok_unite):
                raise SenaryoHatasi("birlikte çalışacak ünite sayısı en az 1 olmalı")
            if not self.uniteler:
                raise SenaryoHatasi("en_cok_unite yalnız tek tek yazılan ünitelerle kullanılır")
        if isinstance(self.dere, dict):
            object.__setattr__(self, "dere", Dere.sozlukten(self.dere))
        if self.rampa_m3s_saat is not None:
            _sayi("rampa_m3s_saat", self.rampa_m3s_saat)
            if self.rampa_m3s_saat <= 0:
                raise SenaryoHatasi(f"rampa_m3s_saat pozitif olmalı: {self.rampa_m3s_saat}")
        if not isinstance(self.dusuye_gore_verim, bool):
            raise SenaryoHatasi("dusuye_gore_verim doğru veya yanlış olmalı")
        if self.turbin_tipi not in TIPLER:
            raise SenaryoHatasi(
                f"turbin_tipi şunlardan biri olmalı: {', '.join(TIPLER)}. "
                f"Bulunan: {self.turbin_tipi!r}"
            )
        for ad, en_az in (
            ("unite_sayisi", 1),
            ("bastaki_unite", 0),
            ("jet_sayisi", 1),
            ("boru_adedi", 1),
        ):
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
        if (self.isale_capi_m is None) != (self.isale_boyu_m is None):
            raise SenaryoHatasi("isale_capi_m ve isale_boyu_m birlikte yazılmalı")
        if self.boru_adedi > 12:
            raise SenaryoHatasi(f"boru_adedi en çok 12 olabilir: {self.boru_adedi}")
        for ad in (
            "boru_capi_m",
            "boru_boyu_m",
            "boru_puruzlulugu_mm",
            "isale_capi_m",
            "isale_boyu_m",
            "isale_puruzlulugu_mm",
        ):
            if getattr(self, ad) is not None:
                _sayi(ad, getattr(self, ad))
                if getattr(self, ad) <= 0:
                    raise SenaryoHatasi(f"{ad} pozitif olmalı: {getattr(self, ad)}")
        if self.turbin_tipi == "ozel":
            object.__setattr__(self, "verim_egrisi", egri_denetle(self.verim_egrisi))

    def boru_kaybi(self, debi_m3s: float, tam_debi_m3s: float | None = None) -> float:
        """Tünel ve borudan geçen debide kayıp (m). Elle yazılan boru kaybı tam debidedir, debinin
        karesiyle azalır."""
        tunel = self.isale_kaybi(debi_m3s)
        if self.boru_capi_m is None:
            return tunel + self.boru_kaybi_m * (debi_m3s / (tam_debi_m3s or debi_m3s)) ** 2
        return tunel + boru_kaybi_m(
            debi_m3s / self.boru_adedi,
            self.boru_capi_m,
            self.boru_boyu_m,
            self.boru_puruzlulugu_mm,
            self.yerel_kayip_k,
            self.su_sicakligi_c,
        )

    def isale_kaybi(self, debi_m3s: float) -> float:
        """Borunun önündeki tünelde sürtünme, m."""
        if self.isale_capi_m is None:
            return 0.0
        return boru_kaybi_m(
            debi_m3s,
            self.isale_capi_m,
            self.isale_boyu_m,
            self.isale_puruzlulugu_mm,
            0.0,
            self.su_sicakligi_c,
        )

    def kuyruk_yukselmesi(self, debi_m3s: float) -> float:
        """Türbinden geçen su dereyi yükseltince azalan düşü, m. Savaklanan su sayılmaz."""
        if self.dere is None or kuyruksuyundan_bagimsiz(self):
            return 0.0
        return self.dere.yukselme(debi_m3s)

    def dusu_kaybi(self, debi_m3s: float, tam_debi_m3s: float | None = None) -> float:
        """Boru kaybı ve kuyruksuyunun yükselmesi, m."""
        return self.boru_kaybi(debi_m3s, tam_debi_m3s) + self.kuyruk_yukselmesi(debi_m3s)

    def en_az_ustu(self, turbin_m3s: float, tam_debi_m3s: float, unite) -> float:
        """Çalışan ünitelerin en az debilerinin toplamının üstünde akan su, m3/s. `unite`: eş ünitede
        sayı, farklı ünitelerde ünitelerin debisi."""
        if self.uniteler:
            en_az = sum(u.debi_min_m3s for u, q in zip(self.uniteler, unite, strict=True) if q > 0)
        else:
            en_az = unite * self.en_az_debi_orani * tam_debi_m3s / self.unite_sayisi
        return turbin_m3s - en_az

    def goreli_verim(self, oran: float, dusu_m: float, gercek_m: float | None = None) -> float:
        """Ünite debisinin tam debiye oranı için verimin en yüksek verime oranı. dusu_m tasarım düşüsü,
        gercek_m o andaki düşüdür (ikisi de boru kaybından önce); yalnız dusuye_gore_verim açıksa kullanılır."""
        oran = min(1.0, oran)
        # Aşınmış kanat kısmi yükte daha çok kaybettirir: %25 yükte tam yüktekinin iki katı
        asinma = self.asinma_kaybi_orani * (1 + (1 - oran) / 0.75)
        if self.dusuye_gore_verim and gercek_m is not None:
            return dusulu_verim(self, oran, gercek_m, dusu_m) * (1 - asinma)
        return goreli_verim(self, oran, dusu_m) * (1 - asinma)

    def dusu_carpani(self, dusu, tasarim_m: float):
        """Düşü tasarımdan ayrılınca en yüksek verimin çarpanı. dusu: sayı veya dizi."""
        k = DUSU_ETKISI.get(self.turbin_tipi, 0) if self.dusuye_gore_verim else 0
        return 1 - k * ((tasarim_m / dusu) ** 0.5 - 1) ** 2

    def adim_sayisi(self, saat: float, adim_saat: float) -> int:
        """En az sürenin adım karşılığı; adıma sığmazsa yukarı yuvarlanır."""
        return max(1, math.ceil(saat / adim_saat - 1e-9))


FARKLI_UNITE_MESAJI = (
    "Bu güç denklemi yalnız eş ünitelerle çalışır; farklı ünitelerde ünite debileri gerekir "
    "(uniteler.unite_gucleri_mw)"
)


def kuyruksuyundan_bagimsiz(makine) -> bool:
    """Bütün üniteler Pelton ise çark kuyruksuyunun üstündedir. `makine`: Makine veya sözlüğü."""

    def oku(x, ad):
        return x.get(ad) if isinstance(x, dict) else getattr(x, ad)

    return all(oku(x, "turbin_tipi") == "pelton" for x in oku(makine, "uniteler") or [makine])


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
    ünitelerin jeneratör sınırını geçmez (`guc_siniri_mw`)."""
    if santral.makine and santral.makine.uniteler:
        raise SenaryoHatasi(FARKLI_UNITE_MESAJI)
    if santral.makine and (unite <= 0 or debi_m3s <= 0):
        return 0.0
    dusu, verim = dusu_ve_verim(santral, debi_m3s, unite, dusu_m)
    guc = guc_mw(debi_m3s, dusu, verim) if dusu > 0 and verim > 0 else 0.0
    if dusu_m is None or dusu_m <= santral.net_dusu_m:
        return guc
    return min(guc, guc_siniri_mw(santral, unite))


def guc_siniri_mw(santral, unite: int = 1) -> float:
    """Çalışan ünitelerin jeneratör sınırı (MW): `unite` x bir ünitenin tek başına anma düşüsünde
    ulaştığı en büyük güç. Tek ünitede ortak borunun kaybı en azdır; bu yüzden anma düşüsündeki
    hiçbir çalışma bu sınırı aşmaz ve düşü anma değerini geçince güç aşağı sıçramaz."""
    return unite * _tek_unite_gucu(santral) if santral.makine else _anma_gucu(santral)


@lru_cache(maxsize=64)
def _tek_unite_gucu(santral) -> float:
    m = santral.makine
    birim = santral.turbin_maks_m3s / m.unite_sayisi
    return en_buyuk_guc(
        lambda x: santral_gucu_mw(santral, birim * x, 1),
        max(m.en_az_debi_orani, 0.01),
        [x for x, _ in m.verim_egrisi or ()],
    )


@lru_cache(maxsize=64)
def _anma_gucu(santral) -> float:
    if santral.makine and santral.makine.uniteler:
        hepsi = tuple(range(len(santral.makine.uniteler)))
        debi = [santral.turbin_maks_m3s * k / 50 for k in range(1, 51)]
        en_cok = max(paylastir(santral, hepsi, debi)[1])
        return float(max(0.0, en_cok))
    n = santral.makine.unite_sayisi if santral.makine else 1
    q = santral.turbin_maks_m3s
    return max(santral_gucu_mw(santral, q * k / 50, n) for k in range(25, 51))


def kurulu_guc_mw(santral) -> float:
    """Santralin net_dusu_m düşüsünde üretebileceği en büyük güç (MW), iletim kaybından önce."""
    m = santral.makine
    if m and m.uniteler:
        m = replace(m, uniteler=tuple(replace(u, iletim_kaybi_orani=None) for u in m.uniteler))
    return _anma_gucu(replace(santral, iletim_kaybi_orani=0.0, makine=m))


def etiket_gucu_mw(santral) -> float:
    """Ünite etiketlerinin toplamı (MW); etiketsiz ünite anma düşüsündeki gücüyle sayılır."""
    if santral.makine and santral.makine.uniteler:
        return math.fsum(anma_gucleri(santral))
    return kurulu_guc_mw(santral)


def unite_toplami_denetle(santral) -> None:
    """Farklı ünitelerde santral debisi ve verimi ünitelerden gelir; ayrı bir değer çelişkidir."""
    uniteler = santral.makine.uniteler
    for ad, ad_tr, deger in (
        ("turbin_maks_m3s", "en çok debilerinin toplamı", toplam_debi_m3s(uniteler)),
        ("verim", "debiyle ağırlıklı verim ortalaması", ortalama_verim(uniteler)),
    ):
        if abs(getattr(santral, ad) - deger) > 1e-6 * deger:
            raise SenaryoHatasi(
                f"{ad}, ünitelerin {ad_tr} olmalı: {deger:.10g} (yazılan {getattr(santral, ad):g})"
            )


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
    dusu = brut - (makine.dusu_kaybi(debi_m3s, tam) if debi_m3s > 0 else 0.0)
    oran = debi_m3s / unite / (tam / makine.unite_sayisi)
    verim = santral.satis_verimi * makine.goreli_verim(oran, santral.net_dusu_m, brut)
    return dusu, min(1.0, verim * makine.su_agirligi_orani)
