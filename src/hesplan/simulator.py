"""Verilen işletme planını adım adım uygular.

Planlayıcıdan bağımsızdır: hacmi, enerjiyi ve geliri plandaki debilerden yeniden hesaplar.
Kurallar: docs/kararlar/0001-hesap-kurallari.md
"""

import math
from collections import Counter
from dataclasses import dataclass
from datetime import timedelta
from itertools import pairwise

import numpy as np

from hesplan.makine import Makine, santral_gucu_mw
from hesplan.senaryo import Senaryo
from hesplan.uniteler import (
    DUSU_TOLERANSI_M,
    debileri_dagit,
    gruplar,
    guc_egrileri,
    net_dusu,
    paylasimi_yenile,
    unite_gucleri_mw,
)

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
    start_gideri_tl: float = 0.0  # gelirden düşülmüştür; farklı ünitelerde durdurma gideri dahil
    unite_debisi_m3s: tuple[tuple[float, ...], ...] | None = None  # yalnız farklı ünitelerde
    unite_gucu_mw: tuple[tuple[float, ...], ...] | None = None  # satış noktasında
    # Adım adım: açılan ünite sayısı ve gelirden düşülen açma kapama gideri
    start_adim: tuple[int, ...] = ()
    gider_adim_tl: tuple[float, ...] = ()

    @property
    def son_hacim_hm3(self) -> float:
        return self.hacim_hm3[-1]

    @property
    def plan(self) -> tuple:
        """`simule_et` işlevine geri verilebilecek seriler."""
        unite = self.unite if self.unite_debisi_m3s is None else self.unite_debisi_m3s
        return (self.turbin_m3s, self.savak_m3s, *(() if unite is None else (unite,)))


def simule_et(senaryo: Senaryo, turbin_m3s, savak_m3s, unite=None) -> Sonuc:
    """Planı uygular. Sınır aşılırsa planı düzeltmez, aşımı `ihlaller` içinde bildirir.

    `unite`: her adımda çalışan ünite sayısı; yalnız santralde makine tanımlıysa ve o zaman zorunlu.
    Farklı ünitelerde sayının yerine her ünitenin debisi (m3/s) yazılır; 0 ise ünite duruyordur.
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
    debiler = gucler = None
    if makine and makine.uniteler:
        debiler = _unite_debileri(makine, unite)
        unite = tuple(sum(q > 0 for q in satir) for satir in debiler)
        gucler = []
    unite = tuple(map(int, unite)) if makine else (1,) * senaryo.adim_sayisi
    startlar = (0,) * senaryo.adim_sayisi
    ihlaller = []

    def denetle(tur, adim, asim, tolerans, birim):
        if asim > tolerans:
            ihlaller.append(Ihlal(tur, adim, asim, birim))

    giderler = [0.0] * senaryo.adim_sayisi
    if debiler:
        startlar, giderler, sure_ihlalleri = _farkli_unite_sureleri(
            makine, debiler, senaryo.adim_saat, senaryo.baslangic
        )
        ihlaller += sure_ihlalleri
    elif makine:
        startlar, sure_ihlalleri = _unite_sureleri(makine, unite, senaryo.adim_saat)
        giderler = [k * makine.start_gideri_tl for k in startlar]
        ihlaller += sure_ihlalleri
        unite_debisi = santral.turbin_maks_m3s / makine.unite_sayisi
    v = rezervuar.baslangic_hm3
    hacim, guc, gelir = [], [], []
    onceki_ustu = 0.0
    for t in range(senaryo.adim_sayisi):
        can_suyu = senaryo.can_suyu_m3s[t]
        birakilan = turbin[t] + savak[t] + (can_suyu if baypas else 0.0)
        v += senaryo.hm3_carpani * (senaryo.giris_m3s[t] - birakilan)
        onceki = hacim[-1] if hacim else rezervuar.baslangic_hm3
        brut = rezervuar.dusu((onceki + v) / 2)
        if debiler:
            gucler.append(unite_gucleri_mw(santral, debiler[t], brut))
            p = math.fsum(gucler[-1])
        else:
            p = santral_gucu_mw(santral, turbin[t], unite[t], brut)
        hacim.append(v)
        guc.append(p)
        gelir.append(p * senaryo.adim_saat * senaryo.fiyat_tl_mwh[t] - giderler[t])

        hm3, m3s = (HACIM_TOLERANSI_HM3, "hm3"), (DEBI_TOLERANSI_M3S, "m3/s")
        denetle("en az hacmin altında", t, rezervuar.min_hm3 - v, *hm3)
        denetle("en çok hacmin üstünde", t, v - rezervuar.maks_hm3, *hm3)
        denetle("türbin kapasitesi aşıldı", t, turbin[t] - santral.turbin_maks_m3s, *m3s)
        if debiler:
            fark = abs(math.fsum(debiler[t]) - turbin[t])
            denetle("ünite debilerinin toplamı türbin debisini tutmuyor", t, fark, *m3s)
            net = net_dusu(santral, turbin[t], brut)
            for u, q in zip(makine.uniteler, debiler[t], strict=True):
                for tur, asim, tolerans, birim in _unite_asimlari(u, q, net):
                    denetle(f"{tur} ({u.kimlik})", t, asim, tolerans, birim)
        elif makine:
            en_az = unite[t] * unite_debisi * makine.en_az_debi_orani
            denetle("ünite en az debinin altında", t, en_az - turbin[t], *m3s)
            denetle("ünite kapasitesi aşıldı", t, turbin[t] - unite[t] * unite_debisi, *m3s)
        if makine and makine.rampa_m3s_saat is not None:
            ustu = makine.en_az_ustu(
                turbin[t], santral.turbin_maks_m3s, debiler[t] if debiler else unite[t]
            )
            if t:
                asim = abs(ustu - onceki_ustu) - makine.rampa_m3s_saat * senaryo.adim_saat
                denetle("debi izin verilenden hızlı değişti", t, asim, *m3s)
            onceki_ustu = ustu
        if debiler:
            acilan = [
                u.baslatma_su_m3
                for i, u in enumerate(makine.uniteler)
                if debiler[t][i] > 0
                and not (debiler[t - 1][i] > 0 if t else u.baslangicta_calisiyor)
            ]
            su = math.fsum(acilan) / (3600 * senaryo.adim_saat)
            denetle("açılış suyu geçmedi", t, su - savak[t], *m3s)
        if makine and makine.en_cok_unite:
            denetle("çok ünite birlikte çalışıyor", t, unite[t] - makine.en_cok_unite, 0, "ünite")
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
        start_gideri_tl=math.fsum(giderler),
        unite_debisi_m3s=debiler,
        unite_gucu_mw=tuple(gucler) if debiler else None,
        start_adim=tuple(startlar),
        gider_adim_tl=tuple(giderler),
    )


def _unite_debileri(makine: Makine, unite) -> tuple[tuple[float, ...], ...]:
    satirlar = []
    for t, satir in enumerate(unite):
        try:
            debiler = tuple(map(float, satir))
        except TypeError:
            raise ValueError(
                "Farklı ünitelerde her adım için ünitelerin debisi yazılmalı"
            ) from None
        if len(debiler) != len(makine.uniteler) or not all(0 <= q < math.inf for q in debiler):
            raise ValueError(f"{t + 1}. adımda ünite debileri geçersiz: {debiler}")
        satirlar.append(debiler)
    return tuple(satirlar)


def _unite_asimlari(u, debi: float, net: float) -> list[tuple[str, float, float, str]]:
    """Çalışan bir ünitenin kendi sınırları: (tür, aşım, tolerans, birim)."""
    if debi <= 0:
        return []
    m3s, m = (DEBI_TOLERANSI_M3S, "m3/s"), (DUSU_TOLERANSI_M, "m")
    sonuc = [
        ("ünite en az debinin altında", u.debi_min_m3s - debi, *m3s),
        ("ünite kapasitesi aşıldı", debi - (u.isletme_maks_m3s or u.debi_maks_m3s), *m3s),
        ("ünite en az düşünün altında", (u.dusu_min_m or 0.0) - net, *m),
        ("ünite en çok düşünün üstünde", net - (u.dusu_maks_m or math.inf), *m),
    ]
    for alt, ust in u.yasak_bolgeler:
        sonuc.append(("ünite yasak bölgede", min(debi - alt, ust - debi), *m3s))
    if u.performans:
        alt, ust = u.performans.dusu_m[0], u.performans.dusu_m[-1]
        sonuc.append(("düşü performans tablosunun dışında", max(alt - net, net - ust), *m))
    if u.durum != "hazir":
        sonuc.append(("çalışamayacak ünite çalışıyor", debi, *m3s))
    return sonuc


def _farkli_unite_sureleri(makine: Makine, debiler, adim_saat: float, baslangic):
    """Her ünitenin açılış sayısı, açma kapama gideri (TL) ve süre ihlalleri."""
    n = len(debiler)
    startlar, giderler, ihlaller = [0] * n, [0.0] * n, []
    for i, u in enumerate(makine.uniteler):
        calisiyor, basi = u.baslangicta_calisiyor, -math.inf
        for t in range(n):
            if (debiler[t][i] > 0) == calisiyor:
                continue
            en_az = u.en_az_calisma_saat if calisiyor else u.en_az_durus_saat
            eksik = makine.adim_sayisi(en_az, adim_saat) - (t - basi)
            if basi == -math.inf and u.bastaki_sure_saat is not None:  # adıma yuvarlanmaz
                eksik = (en_az - u.bastaki_sure_saat) / adim_saat - t
            zorunlu = calisiyor and u.kapali_mi(t, adim_saat)  # arıza en az süreyi beklemez
            if eksik > 1e-9 and not zorunlu:
                tur = "ünite erken durdu" if calisiyor else "ünite erken açıldı"
                ihlaller.append(Ihlal(f"{tur} ({u.kimlik})", t, eksik * adim_saat, "saat"))
            giderler[t] += u.durdurma_gideri_tl if calisiyor else u.start_gideri_tl
            startlar[t] += not calisiyor
            calisiyor, basi = not calisiyor, t
        if u.tek_izlenir and u.durum == "hazir":
            ihlaller += _kural_ihlalleri(u, [d[i] > 0 for d in debiler], baslangic, adim_saat)
    return startlar, giderler, ihlaller


def _kural_ihlalleri(u, acik: list[bool], baslangic, adim_saat: float) -> list[Ihlal]:
    """Tek ünitenin en çok süreleri, günlük açılış sayısı ve kapalı saatleri; plandan bağımsız sayılır."""
    ihlaller, onceki = [], u.baslangicta_calisiyor
    sure = u.bastaki_sure_saat or 0.0
    acilis: Counter = Counter()
    for t, simdi in enumerate(acik):
        kapali = u.kapali_mi(t, adim_saat)
        if simdi and kapali:
            ihlaller.append(Ihlal(f"kapalı saatte çalışıyor ({u.kimlik})", t, adim_saat, "saat"))
        if simdi and not onceki:
            gun = (baslangic + timedelta(hours=t * adim_saat)).date()
            acilis[gun] += 1
            if u.en_cok_baslatma is not None and acilis[gun] == u.en_cok_baslatma + 1:
                ihlaller.append(Ihlal(f"günlük açılış sınırı aşıldı ({u.kimlik})", t, 1, "açılış"))
        sure = adim_saat if simdi != onceki else sure + adim_saat
        if not simdi and kapali:
            sure = 0.0
        sinir = u.en_cok_calisma_saat if simdi else u.en_cok_durus_saat
        if sinir is not None and sure > sinir + 1e-9:
            ne = "çalıştı" if simdi else "durdu"
            ihlaller.append(Ihlal(f"ünite çok uzun {ne} ({u.kimlik})", t, sure - sinir, "saat"))
        onceki = simdi
    return ihlaller


def paylasimi_duzelt(senaryo: Senaryo, sonuc: Sonuc) -> Sonuc:
    """Plan sabit düşüyle paylaştırılmışsa, ünite debilerini göl seviyesinin verdiği düşüyle
    yeniden böler. Toplam debi ve çalışan üniteler aynı kaldığından göl hacmi değişmez."""
    rez = senaryo.rezervuar
    if sonuc.unite_debisi_m3s is None or not rez.dusu_egrisi:
        return sonuc
    hacim = (rez.baslangic_hm3, *sonuc.hacim_hm3)
    brut = [rez.dusu((a + b) / 2) for a, b in pairwise(hacim)]
    acik = [tuple(i for i, q in enumerate(d) if q > 0) for d in sonuc.unite_debisi_m3s]
    debiler = paylasimi_yenile(senaryo.santral, acik, sonuc.turbin_m3s, brut, senaryo.fiyat_tl_mwh)
    return simule_et(senaryo, sonuc.turbin_m3s, sonuc.savak_m3s, debiler)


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
    makine = senaryo.santral.makine
    if makine:
        return (_duz_plan_farkli if makine.uniteler else _duz_plan_uniteli)(senaryo)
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


def _duz_plan_farkli(senaryo: Senaryo) -> tuple[list[float], list[float], list[tuple]]:
    """`_duz_plan_uniteli` kuralının farklı ünitelerdeki karşılığı: gelen suya en çok gücü veren
    çalışma durumu seçilir."""
    santral, rez = senaryo.santral, senaryo.rezervuar
    uniteler = santral.makine.uniteler
    grup, dt = gruplar(uniteler), senaryo.adim_saat
    calisma, durus = (
        [santral.makine.adim_sayisi(getattr(uniteler[g[0]], ad), dt) for g in grup]
        for ad in ("en_az_calisma_saat", "en_az_durus_saat")
    )
    # (çalışan sayıları, debi, güç); ilk eğri bütün ünitelerin durmasıdır
    egriler = [((0,) * len(grup), [0.0], [0.0]), *guc_egrileri(santral)]
    onceki = [sum(uniteler[i].baslangicta_calisiyor for i in g) for g in grup]
    acilan = [[0] * senaryo.adim_sayisi for _ in grup]
    duran = [[0] * senaryo.adim_sayisi for _ in grup]
    turbin, savak, durumlar = [], [], []
    biriken, bos_yer = 0.0, (rez.maks_hm3 - rez.baslangic_hm3) / senaryo.hm3_carpani
    for t, su in enumerate(_turbinlenecek_su(senaryo)):
        alt = [
            min(k, sum(a[max(0, t - c + 1) : t]))
            for k, a, c in zip(onceki, acilan, calisma, strict=True)
        ]
        ust = [
            len(g) - sum(d[max(0, t - s + 1) : t])
            for g, d, s in zip(grup, duran, durus, strict=True)
        ]
        istek, en_iyi = su + biriken, None
        for durum, q, p in egriler:
            if not all(a <= k <= u for a, k, u in zip(alt, durum, ust, strict=True)):
                continue
            uzun = max((c for c, k in zip(calisma, durum, strict=True) if k), default=1)
            zorunlu = durum == tuple(alt)
            if not zorunlu and biriken + uzun * su < uzun * q[0] - 1e-9:
                continue
            x = min(q[-1], max(q[0], istek))
            # Suyu yetmeyen zorunlu durumda en az su harcayan aralık seçilir
            sira = (-max(0.0, x - istek), float(np.interp(x, q, p)))
            if en_iyi is None or sira > en_iyi[0]:
                en_iyi = (sira, float(x), durum)
        _, q, durum = en_iyi
        for k, sayi in enumerate(durum):
            acilan[k][t], duran[k][t] = max(0, sayi - onceki[k]), max(0, onceki[k] - sayi)
        onceki = list(durum)
        kalan = istek - q
        fazla = max(0.0, su - santral.turbin_maks_m3s, kalan - bos_yer)
        if santral.can_suyu_yolu == "turbin":
            fazla = max(fazla, senaryo.can_suyu_m3s[t] - q)
        biriken = kalan - fazla
        turbin.append(q)
        savak.append(fazla)
        durumlar.append(durum)
    return turbin, savak, debileri_dagit(santral, durumlar, turbin)


def duz_isletme(senaryo: Senaryo) -> Sonuc:
    return simule_et(senaryo, *duz_plan(senaryo))
