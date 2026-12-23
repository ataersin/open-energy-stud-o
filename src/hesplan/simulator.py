"""Verilen işletme planını adım adım uygular.

Planlayıcıdan bağımsızdır: hacmi, enerjiyi ve geliri plandaki debilerden yeniden hesaplar.
Kurallar: docs/kararlar/0001-hesap-kurallari.md
"""

import math
from dataclasses import dataclass

from hesplan.makine import Makine, santral_gucu_mw
from hesplan.senaryo import Senaryo

HACIM_TOLERANSI_HM3 = 1e-6  # 1 m3
DEBI_TOLERANSI_M3S = 1e-6


@dataclass(frozen=True)
class Ihlal:
    tur: str
    adim: int
    miktar: float
    birim: str


@dataclass(frozen=True)
class Sonuc:
    turbin_m3s: tuple[float, ...]
    savak_m3s: tuple[float, ...]
    hacim_hm3: tuple[float, ...]
    guc_mw: tuple[float, ...]
    gelir_adim_tl: tuple[float, ...]
    enerji_mwh: float
    gelir_tl: float
    savak_hm3: float
    hacim_artigi_m3: float
    ihlaller: tuple[Ihlal, ...]
    unite: tuple[int, ...] | None = None  # çalışan ünite sayısı; makine tanımlı değilse yok
    start_sayisi: int = 0
    start_gideri_tl: float = 0.0  # gelirden düşülmüştür

    @property
    def son_hacim_hm3(self) -> float:
        return self.hacim_hm3[-1]


def simule_et(senaryo: Senaryo, turbin_m3s, savak_m3s, unite=None) -> Sonuc:
    """Planı uygular. Sınır aşılırsa planı düzeltmez, aşımı `ihlaller` içinde bildirir.

    `unite`: her adımda çalışan ünite sayısı; yalnız santralde makine tanımlıysa ve o zaman zorunlu.
    """
    turbin, savak = tuple(map(float, turbin_m3s)), tuple(map(float, savak_m3s))
    if not len(turbin) == len(savak) == senaryo.adim_sayisi:
        raise ValueError(f"Plan {senaryo.adim_sayisi} adım olmalı")
    if not all(math.isfinite(x) and x >= -DEBI_TOLERANSI_M3S for x in turbin + savak):
        raise ValueError("Plandaki debiler negatif veya geçersiz olamaz")
    turbin = tuple(max(0.0, x) for x in turbin)
    savak = tuple(max(0.0, x) for x in savak)

    santral, rezervuar = senaryo.santral, senaryo.rezervuar
    baypas = santral.can_suyu_yolu == "baypas"
    makine = santral.makine
    if (makine is None) != (unite is None) or (
        unite is not None and len(unite) != senaryo.adim_sayisi
    ):
        raise ValueError("Makine tanımlı santralde her adım için ünite sayısı verilmeli")
    unite = tuple(map(int, unite)) if makine else (1,) * senaryo.adim_sayisi
    startlar = (0,) * senaryo.adim_sayisi
    ihlaller = []

    def denetle(tur, adim, asim, tolerans, birim):
        if asim > tolerans:
            ihlaller.append(Ihlal(tur, adim, asim, birim))

    if makine:
        startlar, sure_ihlalleri = _unite_sureleri(makine, unite, senaryo.adim_saat)
        ihlaller += sure_ihlalleri
        unite_debisi = santral.turbin_maks_m3s / makine.unite_sayisi
    v = rezervuar.baslangic_hm3
    hacim, guc, gelir = [], [], []
    for t in range(senaryo.adim_sayisi):
        can_suyu = senaryo.can_suyu_m3s[t]
        birakilan = turbin[t] + savak[t] + (can_suyu if baypas else 0.0)
        v += senaryo.hm3_carpani * (senaryo.giris_m3s[t] - birakilan)
        onceki = hacim[-1] if hacim else rezervuar.baslangic_hm3
        p = santral_gucu_mw(santral, turbin[t], unite[t], rezervuar.dusu((onceki + v) / 2))
        hacim.append(v)
        guc.append(p)
        start_gideri = startlar[t] * makine.start_gideri_tl if makine else 0.0
        gelir.append(p * senaryo.adim_saat * senaryo.fiyat_tl_mwh[t] - start_gideri)

        hm3, m3s = (HACIM_TOLERANSI_HM3, "hm3"), (DEBI_TOLERANSI_M3S, "m3/s")
        denetle("en az hacmin altında", t, rezervuar.min_hm3 - v, *hm3)
        denetle("en çok hacmin üstünde", t, v - rezervuar.maks_hm3, *hm3)
        denetle("türbin kapasitesi aşıldı", t, turbin[t] - santral.turbin_maks_m3s, *m3s)
        if makine:
            en_az = unite[t] * unite_debisi * makine.en_az_debi_orani
            denetle("ünite en az debinin altında", t, en_az - turbin[t], *m3s)
            denetle("ünite kapasitesi aşıldı", t, turbin[t] - unite[t] * unite_debisi, *m3s)
        if santral.savak_maks_m3s is not None:
            denetle("savak kapasitesi aşıldı", t, savak[t] - santral.savak_maks_m3s, *m3s)
        if not baypas:
            denetle("can suyu eksik", t, can_suyu - birakilan, *m3s)
    denetle("son hacim eksik", senaryo.adim_sayisi - 1, rezervuar.son_min_hm3 - v, *hm3)

    # Toplam su dengesi, adım adım biriken hacimden ayrı hesaplanır.
    saniye = 3600 * senaryo.adim_saat
    giren_m3 = math.fsum(q * saniye for q in senaryo.giris_m3s)
    cikan_m3 = math.fsum(q * saniye for q in turbin + savak)
    if baypas:
        cikan_m3 += math.fsum(q * saniye for q in senaryo.can_suyu_m3s)
    artik = (v - rezervuar.baslangic_hm3) * 1e6 - (giren_m3 - cikan_m3)

    return Sonuc(
        turbin_m3s=turbin,
        savak_m3s=savak,
        hacim_hm3=tuple(hacim),
        guc_mw=tuple(guc),
        gelir_adim_tl=tuple(gelir),
        enerji_mwh=math.fsum(p * senaryo.adim_saat for p in guc),
        gelir_tl=math.fsum(gelir),
        savak_hm3=math.fsum(savak) * senaryo.hm3_carpani,
        hacim_artigi_m3=artik,
        ihlaller=tuple(ihlaller),
        unite=unite if makine else None,
        start_sayisi=sum(startlar),
        start_gideri_tl=sum(startlar) * makine.start_gideri_tl if makine else 0.0,
    )


def _unite_sureleri(makine: Makine, unite, adim_saat: float) -> tuple[list[int], list[Ihlal]]:
    """Üniteleri tek tek izler: en uzun çalışan önce durur, en uzun duran önce açılır.

    Dönem başındaki durumun yeterince uzun sürdüğü kabul edilir.
    """
    en_az_calisma = makine.adim_sayisi(makine.en_az_calisma_saat, adim_saat)
    en_az_durus = makine.adim_sayisi(makine.en_az_durus_saat, adim_saat)
    calisan = [-math.inf] * makine.bastaki_unite  # açıldıkları adım, eskiden yeniye
    duran = [-math.inf] * (makine.unite_sayisi - makine.bastaki_unite)
    startlar, ihlaller = [], []
    for t, sayi in enumerate(unite):
        if not 0 <= sayi <= makine.unite_sayisi:
            raise ValueError(f"{t + 1}. adımda ünite sayısı geçersiz: {sayi}")
        fark = sayi - len(calisan)
        startlar.append(max(0, fark))
        for _ in range(-fark):
            sure = t - calisan.pop(0)
            duran.append(t)
            if sure < en_az_calisma:
                eksik = (en_az_calisma - sure) * adim_saat
                ihlaller.append(Ihlal("ünite erken durdu", t, eksik, "saat"))
        for _ in range(fark):
            sure = t - duran.pop(0)
            calisan.append(t)
            if sure < en_az_durus:
                eksik = (en_az_durus - sure) * adim_saat
                ihlaller.append(Ihlal("ünite erken açıldı", t, eksik, "saat"))
    return startlar, ihlaller


def duz_plan(senaryo: Senaryo) -> tuple:
    """Fiyata bakmayan plan: gelen suyu bekletmeden türbinler, fazlasını savaklar.

    Makine tanımlıysa üçüncü seri çalışan ünite sayısıdır.
    """
    if senaryo.santral.makine:
        return _duz_plan_uniteli(senaryo)
    turbin, savak = [], []
    for su in _turbinlenecek_su(senaryo):
        turbin.append(min(su, senaryo.santral.turbin_maks_m3s))
        savak.append(su - turbin[-1])
    return turbin, savak


def _turbinlenecek_su(senaryo: Senaryo) -> list[float]:
    can_suyu_ayri = senaryo.santral.can_suyu_yolu == "baypas"
    return [
        max(0.0, giris - can_suyu) if can_suyu_ayri else max(giris, can_suyu)
        for giris, can_suyu in zip(senaryo.giris_m3s, senaryo.can_suyu_m3s, strict=True)
    ]


def _duz_plan_uniteli(senaryo: Senaryo) -> tuple[list[float], list[float], list[int]]:
    """Gelen su bir üniteye yetmiyorsa, en az çalışma süresine yetecek su birikince ünite açar."""
    santral, makine, rez = senaryo.santral, senaryo.santral.makine, senaryo.rezervuar
    n, carpan = makine.unite_sayisi, senaryo.hm3_carpani
    birim_maks = santral.turbin_maks_m3s / n
    birim_min = birim_maks * makine.en_az_debi_orani
    calisma = makine.adim_sayisi(makine.en_az_calisma_saat, senaryo.adim_saat)
    durus = makine.adim_sayisi(makine.en_az_durus_saat, senaryo.adim_saat)
    turbin, savak, unite = [], [], []
    acilan, duran = [0] * senaryo.adim_sayisi, [0] * senaryo.adim_sayisi
    onceki, biriken = makine.bastaki_unite, 0.0  # biriken: bekletilen su, m3/s x adım
    bos_yer = (rez.maks_hm3 - rez.baslangic_hm3) / carpan
    for t, su in enumerate(_turbinlenecek_su(senaryo)):
        # Yakında açılanlar kapatılamaz, yakında duranlar açılamaz.
        alt = min(onceki, sum(acilan[max(0, t - calisma + 1) : t]))
        ust = n - sum(duran[max(0, t - durus + 1) : t])
        istek = su + biriken
        adaylar = [
            m
            for m in range(alt, ust + 1)
            if m == alt or biriken + calisma * su >= calisma * m * birim_min - 1e-9
        ]
        m = max(
            adaylar,
            key=lambda m: santral_gucu_mw(
                santral, min(m * birim_maks, max(m * birim_min, istek)) if m else 0.0, m
            ),
        )
        q = min(m * birim_maks, max(m * birim_min, istek)) if m else 0.0
        acilan[t], duran[t] = max(0, m - onceki), max(0, onceki - m)
        onceki = m
        kalan = istek - q
        fazla = max(0.0, su - santral.turbin_maks_m3s, kalan - bos_yer)
        if santral.can_suyu_yolu == "turbin":
            fazla = max(fazla, senaryo.can_suyu_m3s[t] - q)
        biriken = kalan - fazla
        turbin.append(q)
        savak.append(fazla)
        unite.append(m)
    return turbin, savak, unite


def duz_isletme(senaryo: Senaryo) -> Sonuc:
    return simule_et(senaryo, *duz_plan(senaryo))
