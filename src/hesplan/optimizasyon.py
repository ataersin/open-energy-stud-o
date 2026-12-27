"""İşletme optimizasyonu: 15, 20, 30 veya 60 dakikalık adımlarla, günün herhangi bir saatinden başlayan plan.

Her ünitenin kendi işletme kuralları (en az ve en çok debi, süreler, açılış kayıpları), o günün arızaları ve
işletme türü (koruyucu, dengeli, agresif) plana birlikte girer. Plan karma tam sayılı programla bulunur, ayrı
simülatörde aynı kurallarla denetlenir. Kurallar: docs/kararlar/0057-optimizasyon.md
"""

import itertools
import math
from collections import defaultdict
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta, timezone

import numpy as np

from hesplan import iptal, isletme
from hesplan.denetim import SenaryoHatasi, SureBitti, _sayi
from hesplan.kaskat import Baglanti, Kaskat, yurut
from hesplan.makine import Makine
from hesplan.planlayici import CozumYok, PlanBulunamadi, planla_kaskat
from hesplan.senaryo import HM3_CARPANI, Rezervuar, Santral, Senaryo
from hesplan.simulator import simule_et
from hesplan.uniteler import (
    Unite,
    anma_gucleri,
    ortalama_verim,
    toplam_debi_m3s,
    unite_satirlari,
)

TURKIYE = timezone(timedelta(hours=3))
EN_COK_GUN = {15: 2, 20: 3, 30: 7, 60: 7}  # adım (dk) → bir kerede çözülebilen gün
BOLGE_ADIMI = 201


@dataclass(frozen=True)
class Mod:
    """İşletme türü. Süreler kayıtlı kurallardan kısaysa kural geçerlidir."""

    ad: str
    baslatma: int  # bir ünitenin günde en çok açılışı
    en_az_calisma_saat: float
    en_az_durus_saat: float
    verim_payi: float | None  # yalnız en iyi verimin bu payından iyi yükler
    gider_kati: float  # açılış giderinin karardaki ağırlığı; gelir gerçek giderle hesaplanır


MODLAR = {
    "koruyucu": Mod("Koruyucu", 1, 4, 2, 0.95, 2),
    "dengeli": Mod("Dengeli", 2, 0, 0, None, 1),
    "agresif": Mod("Agresif", 4, 0, 0, None, 1),
}

# Kayıtlı ünite kuralı → Unite alanı
KURAL_ALANLARI = (
    "en_az_calisma_saat",
    "en_az_durus_saat",
    "en_cok_calisma_saat",
    "en_cok_durus_saat",
    "start_gideri_tl",
    "durdurma_gideri_tl",
    "baslatma_su_m3",
)


def tek_tek(santral: Santral) -> Santral:
    """Eş üniteleri aynı değerlerle tek tek yazılmış ünitelere çevirir; güç ve verim değişmez."""
    m = santral.makine or Makine()
    if m.uniteler:
        return santral
    n, q = m.unite_sayisi, santral.turbin_maks_m3s / m.unite_sayisi
    uniteler = tuple(
        Unite(
            f"U{i + 1}",
            q,
            santral.verim,
            m.turbin_tipi,
            debi_min_m3s=q * m.en_az_debi_orani if m.en_az_debi_orani else None,
            verim_egrisi=m.verim_egrisi,
            jet_sayisi=m.jet_sayisi,
            en_az_calisma_saat=m.en_az_calisma_saat,
            en_az_durus_saat=m.en_az_durus_saat,
            start_gideri_tl=m.start_gideri_tl,
            baslangicta_calisiyor=i < m.bastaki_unite,
        )
        for i in range(n)
    )
    return _uniteli(santral, m, uniteler)


def _uniteli(santral: Santral, m: Makine, uniteler, **ek) -> Santral:
    makine = replace(m, uniteler=tuple(uniteler), dusuye_gore_verim=False, **ek)
    return replace(
        santral,
        turbin_maks_m3s=toplam_debi_m3s(uniteler),
        verim=ortalama_verim(uniteler),
        makine=makine,
    )


def bolge(santral: Santral, i: int, pay: float = 0.95) -> dict:
    """Ünite tek başına çalışırken debi, güç, verim eğrisi ve en iyi verimin `pay`ından iyi yükler."""
    u = santral.makine.uniteler[i]
    q = np.linspace(u.debi_min_m3s, u.debi_maks_m3s, BOLGE_ADIMI)
    n = len(santral.makine.uniteler)
    satir = [
        unite_satirlari(santral, [float(x) if k == i else 0.0 for k in range(n)])[i] for x in q
    ]
    verim = np.array([v for v, _, _ in satir])
    mw = np.array([g if s is None else min(g, s) for _, g, s in satir])
    # Boru kaybı da sayılsın diye 1 m3/s'nin verdiği güce bakılır
    birim = mw / q
    en_iyi = int(np.argmax(birim))
    iyi = birim >= pay * birim[en_iyi]
    alt = ust = en_iyi
    while alt > 0 and iyi[alt - 1]:
        alt -= 1
    while ust < len(q) - 1 and iyi[ust + 1]:
        ust += 1
    sec = slice(None, None, 5)
    return {
        "debi_m3s": q[sec].tolist(),
        "mw": mw[sec].tolist(),
        "verim": verim[sec].tolist(),
        "en_iyi_m3s": float(q[en_iyi]),
        "en_iyi_mw": float(mw[en_iyi]),
        "alt_m3s": float(q[alt]),
        "ust_m3s": float(q[ust]),
        "alt_mw": float(mw[alt]),
        "ust_mw": float(mw[ust]),
    }


def uniteler(santral: dict) -> dict:
    """Ünite kuralları kartının verisi: her ünitenin eğrisi, önerilen bölgesi ve bugünkü değerleri."""
    s = tek_tek(Santral(**santral) if isinstance(santral, dict) else santral)
    guc = anma_gucleri(s)
    return {
        "uniteler": [
            {
                "ad": u.kimlik,
                "hazir": u.durum == "hazir",
                "debi_min_m3s": u.debi_min_m3s,
                "debi_maks_m3s": u.debi_maks_m3s,
                "etiket_mw": guc[i],
                **{k: getattr(u, k) for k in KURAL_ALANLARI},
                "bolge": bolge(s, i),
            }
            for i, u in enumerate(s.makine.uniteler)
        ],
        "modlar": {k: {"ad": m.ad, "baslatma": m.baslatma} for k, m in MODLAR.items()},
        "en_cok_gun": EN_COK_GUN,
    }


def _an(metin: str, ne: str) -> datetime:
    try:
        z = datetime.fromisoformat(metin)
    except (TypeError, ValueError):
        raise SenaryoHatasi(f"{ne} okunamadı: {metin}") from None
    return z.replace(tzinfo=TURKIYE) if z.tzinfo is None else z.astimezone(TURKIYE)


def _parcalar(u: Unite, alt: float, ust: float) -> list[tuple[float, float]]:
    """Ünitenin izinli debi aralıklarının [alt, ust] içinde kalan parçaları, m3/s."""
    kesisim = [(max(a, alt), min(b, ust)) for a, b in u.araliklar]
    genis = [(a, b) for a, b in kesisim if b - a > 1e-9]
    return genis or [(a, max(a, b)) for a, b in kesisim if b - a > -1e-9][:1]


def _kurallari_uygula(u: Unite, kural: dict, gun: dict, mod: Mod, baslatma, bas, bolgesi) -> Unite:
    """Kayıtlı kural, o günün durumu ve işletme türü birlikte. Kayıtlı en az süre kısaltılmaz."""
    deger = {k: kural[k] for k in KURAL_ALANLARI if kural.get(k) is not None}
    alt = kural.get("min_m3s") or u.debi_min_m3s
    ust = kural.get("maks_m3s") or u.debi_maks_m3s
    for ad, x in (("en az debi", alt), ("en çok debi", ust)):
        _sayi(f"{u.kimlik} {ad}", x)
    if not u.debi_min_m3s - 1e-9 <= alt <= ust <= u.debi_maks_m3s + 1e-9:
        raise SenaryoHatasi(
            f"{u.kimlik}: çalışma aralığı {u.debi_min_m3s:.2f} ile {u.debi_maks_m3s:.2f} m³/s "
            "içinde olmalı ve en az debi en çoktan büyük olmamalı"
        )
    if mod.verim_payi and bolgesi:
        dar = max(alt, bolgesi["alt_m3s"]), min(ust, bolgesi["ust_m3s"])
        if _parcalar(u, *dar):
            alt, ust = dar
    parcalar = _parcalar(u, alt, ust)
    if not parcalar:
        raise SenaryoHatasi(
            f"{u.kimlik}: {alt:g} ile {ust:g} m³/s arasının tamamı yasak bölgede. Aralığı genişletin"
        )
    calisma = max(deger.get("en_az_calisma_saat", u.en_az_calisma_saat), mod.en_az_calisma_saat)
    durus = max(deger.get("en_az_durus_saat", u.en_az_durus_saat), mod.en_az_durus_saat)
    # Tür uzatması kayıtlı en çok süreyi aşamaz
    en_cok = deger.get("en_cok_calisma_saat"), deger.get("en_cok_durus_saat")
    kayitli = (
        deger.get("en_az_calisma_saat", u.en_az_calisma_saat),
        deger.get("en_az_durus_saat", u.en_az_durus_saat),
    )
    calisma = max(kayitli[0], min(calisma, en_cok[0] or math.inf))
    durus = max(kayitli[1], min(durus, en_cok[1] or math.inf))
    kapali = []
    for a, b in gun.get("kapali") or ():
        x, y = _an(a, "Arıza başlangıcı"), _an(b, "Arıza bitişi")
        if y <= x:
            raise SenaryoHatasi(f"{u.kimlik}: arızanın bitişi başlangıcından sonra olmalı")
        x, y = ((z - bas) / timedelta(hours=1) for z in (x, y))
        if y > 0:
            kapali.append((max(0.0, x), y))
    calisiyor = gun.get("calisiyor", u.baslangicta_calisiyor) is True
    kullan = gun.get("kullan", True) is not False and u.durum == "hazir"
    return replace(
        u,
        **deger
        | {
            "debi_min_m3s": parcalar[0][0],
            "isletme_maks_m3s": parcalar[-1][1],
            "yasak_bolgeler": tuple((a[1], b[0]) for a, b in itertools.pairwise(parcalar)),
            "en_az_calisma_saat": calisma,
            "en_az_durus_saat": durus,
            "en_cok_baslatma": baslatma,
            "kapali_saatler": tuple(kapali),
            "bastaki_sure_saat": gun.get("sure_saat"),
            "baslangicta_calisiyor": calisiyor and kullan,
            "durum": "hazir" if kullan else ("bakim" if u.durum == "hazir" else u.durum),
        },
    )


@dataclass(frozen=True)
class _Is:
    senaryo: Senaryo
    mod: Mod
    adim_dk: int
    bas: datetime
    bilgi: dict
    can_hedefi_m3s: float | None = None  # az suda azaltılmamış can suyu


def _hazirla(g: dict, ustten: bool = False) -> _Is:
    """`ustten`: ortak planda üstteki santralden su alır. Dönem sonu hedefine ulaşılıp ulaşılamayacağı kendi
    akışından bilinemez; ortak çözüme bırakılır."""
    o = g["optimizasyon"]
    dk = o.get("adim_dk", 60)
    if dk not in EN_COK_GUN:
        raise SenaryoHatasi("Adım 15, 20, 30 veya 60 dakika olabilir")
    gun = o.get("gun", 1)
    if gun not in range(1, EN_COK_GUN[dk] + 1):
        raise SenaryoHatasi(f"{dk} dakikalık adımla en çok {EN_COK_GUN[dk]} gün planlanabilir")
    if o.get("mod", "dengeli") not in MODLAR:
        raise SenaryoHatasi("İşletme türü koruyucu, dengeli veya agresif olmalı")
    mod = MODLAR[o.get("mod", "dengeli")]
    baslatma = mod.baslatma if o.get("baslatma") is None else o["baslatma"]
    istenen = _an(o["zaman"], "Başlangıç saati")
    gece = istenen.replace(hour=0, minute=0, second=0, microsecond=0)
    bas = gece + timedelta(minutes=dk * math.ceil((istenen - gece) / timedelta(minutes=dk)))
    if bas.date() != gece.date():
        raise SenaryoHatasi("Günün son adımı da geçti; başlangıcı ertesi güne alın")
    son = gece + timedelta(days=gun)
    n = round((son - bas) / timedelta(minutes=dk))
    saat = dk / 60

    gunler = [gece.date() + timedelta(days=i) for i in range(gun)]
    fiyat = isletme.fiyat_tahmini(g.get("ptf"), g.get("ortalama_fiyat_tl_mwh"), gunler[0], gun)
    kayit, su, son_hm3, can_m3s, _ = isletme._santral_kaydi(g, gunler)
    zaman = [bas + timedelta(minutes=dk * k) for k in range(n)]
    sira = [((z - gece) // timedelta(days=1), z.hour) for z in zaman]
    ptf = [float(fiyat["fiyat"][i][s]) for i, s in sira]
    saatlik = o.get("saatlik") or {}
    olcek = dict(zip(saatlik.get("zaman", ()), saatlik.get("gelen_m3s", ()), strict=True))
    giris = [
        float(olcek.get(z.strftime("%Y-%m-%dT%H:00"), su["orta"][i]))
        for z, (i, _) in zip(zaman, sira, strict=True)
    ]
    can = [min(q, can_m3s) for q in giris]
    santral = tek_tek(Santral(**kayit["santral"]))
    m = santral.makine
    kurallar, bugun = o.get("kurallar") or [], o.get("bugun") or []
    uniteleri = [
        _kurallari_uygula(
            u,
            (kurallar[i] if i < len(kurallar) else None) or {},
            (bugun[i] if i < len(bugun) else None) or {},
            mod,
            baslatma,
            bas,
            bolge(santral, i, mod.verim_payi) if mod.verim_payi and u.durum == "hazir" else None,
        )
        for i, u in enumerate(m.uniteler)
    ]
    if not any(u.durum == "hazir" for u in uniteleri):
        raise SenaryoHatasi("Çalışacak en az bir ünite seçin")
    birlikte = o.get("en_cok_unite")
    santral = _uniteli(santral, m, uniteleri, en_cok_unite=birlikte)
    rez = kayit["rezervuar"]
    v = rez["baslangic_hm3"]
    for q, c in zip(giris, can, strict=True):  # gün ortasından başlayınca gelen su da azdır
        v = min(rez["maks_hm3"], v + (q - c) * HM3_CARPANI * saat)
    elle = g.get("son_hacim_hm3")
    if ustten and elle is not None:
        v = rez["maks_hm3"]
    if elle is not None and elle > v + 1e-6:  # kullanıcının şartı sessizce gevşetilmez
        raise SenaryoHatasi(
            f"Plan bitince gölde {_sayi_tr(elle, 4)} hm³ kalamaz: hiç üretim yapılmasa da en çok "
            f"{_sayi_tr(v, 4)} hm³ olur, {_sayi_tr(elle - v, 4)} hm³ eksik kalır. Hedefi düşürün"
        )
    hedef = max(rez["min_hm3"], min(son_hm3, v - 1e-9))
    son_uyari = None
    if elle is None and son_hm3 - hedef > 1e-6:
        son_uyari = (
            f"Mevsime göre plan sonunda gölde {_sayi_tr(son_hm3, 4)} hm³ kalmalıydı; gelen su yetmediği "
            f"için {_sayi_tr(hedef, 4)} hm³ hedeflendi."
        )
    senaryo = Senaryo(
        g.get("ad") or "Santral",
        bas,
        saat,
        santral,
        Rezervuar(**rez | {"son_min_hm3": hedef}),
        tuple(giris),
        tuple(can),
        tuple(ptf),
    )
    return _Is(
        senaryo,
        mod,
        dk,
        bas,
        {
            "fiyat_kaynagi": fiyat["kaynak"],
            "uyari": fiyat["uyari"],
            "su_kaynagi": su["kaynak"] + (", saatlik yağışla dağıtılmış" if olcek else ""),
            "yuvarlandi": bas != istenen,
            "birlikte": birlikte,
            "son_uyari": son_uyari,
        },
        can_m3s,
    )


def _saat(x: float) -> str:
    return f"{x:g}".replace(".", ",") + " saat"


def _sayi_tr(x: float, basamak: int = 0) -> str:
    return f"{x:,.{basamak}f}".translate(str.maketrans(",.", ".,"))


def kurallar_metni(i: _Is) -> list[dict]:
    """Plana giren kurallar, ünite ünite; ekranda çalıştırmadan önce de görünür."""
    adim = i.adim_dk / 60
    sonuc = []
    for u in i.senaryo.santral.makine.uniteler:
        if u.durum != "hazir":
            sonuc.append({"ad": u.kimlik, "kapali": True, "maddeler": ["Bu planda çalışmaz."]})
            continue
        ust = u.isletme_maks_m3s or u.debi_maks_m3s
        m = [
            f"Çalışırken {_sayi_tr(u.debi_min_m3s, 1)} ile {_sayi_tr(ust, 1)} m³/s arası su geçirir.",
            f"Günde en çok {u.en_cok_baslatma} kez açılır.",
            f"Açılınca en az {_saat(u.en_az_calisma_saat)} çalışır.",
            f"Durunca en az {_saat(u.en_az_durus_saat)} bekler.",
        ]
        if u.en_cok_calisma_saat is not None:
            m.append(f"Aralıksız en çok {_saat(u.en_cok_calisma_saat)} çalışır.")
            if u.en_cok_calisma_saat < adim:
                m.append(
                    f"Bu süre {i.adim_dk} dakikalık adımdan kısa: ünite çalışamaz, adımı küçültün."
                )
        if u.en_cok_durus_saat is not None:
            m.append(f"Aralıksız en çok {_saat(u.en_cok_durus_saat)} durur.")
            if u.en_cok_durus_saat < adim:
                m.append(
                    f"Bu süre {i.adim_dk} dakikalık adımdan kısa: ünite hiç duramaz, adımı küçültün."
                )
        kayip = []
        if u.start_gideri_tl or u.durdurma_gideri_tl:
            kayip.append(
                f"açılış {_sayi_tr(u.start_gideri_tl)} TL, durdurma {_sayi_tr(u.durdurma_gideri_tl)} TL"
            )
        if u.baslatma_su_m3:
            kayip.append(f"her açılışta {_sayi_tr(u.baslatma_su_m3)} m³ su")
        if kayip:
            m.append(f"Kayıplar: {', '.join(kayip)}.")
        for a, b in u.kapali_saatler:
            x, y = (i.bas + timedelta(hours=k) for k in (a, b))
            m.append(f"{x:%d.%m %H:%M} - {y:%d.%m %H:%M} arası kapalı.")
        sonuc.append({"ad": u.kimlik, "kapali": False, "maddeler": m})
    return sonuc


def kurallar(g: dict) -> dict:
    """Çalıştırmadan önce gösterilen kurallar; plan çözülmez."""
    i = _hazirla(g)
    return {
        "bas": i.bas.isoformat(timespec="minutes"),
        "adim_sayisi": i.senaryo.adim_sayisi,
        "uniteler": kurallar_metni(i),
        **i.bilgi,
    }


# Plan çıkmayınca sırayla kaldırılıp denenen kurallar
_GEVSETME = (
    ("aralıksız en çok duruş süresi", {"en_cok_durus_saat": None}),
    ("aralıksız en çok çalışma süresi", {"en_cok_calisma_saat": None}),
    ("günlük açılış sınırı", {"en_cok_baslatma": None}),
    ("en az çalışma ve bekleme süreleri", {"en_az_calisma_saat": 0, "en_az_durus_saat": 0}),
)


def _unitelerle(s: Senaryo, uniteleri) -> Senaryo:
    m = replace(s.santral.makine, uniteler=tuple(uniteleri))
    return replace(s, santral=replace(s.santral, makine=m))


def _neden(k: Kaskat) -> str:
    """Hangi kural kaldırılınca plan çıktığını arar."""
    for ad, degisen in _GEVSETME:
        uniteleri = [u for s in k.santraller for u in s.santral.makine.uniteler]
        if all(getattr(u, a) == v for u in uniteleri for a, v in degisen.items()):
            continue
        yeni = tuple(
            _unitelerle(s, [replace(u, **degisen) for u in s.santral.makine.uniteler])
            for s in k.santraller
        )
        try:
            planla_kaskat(replace(k, santraller=yeni))
        except PlanBulunamadi:
            continue
        return f"Bu kurallarla plan çıkmıyor. Engel olan kural: {ad}. Bu kuralı gevşetince plan bulunuyor."
    return ""


def _karar(i: _Is) -> Senaryo:
    """Kararın verildiği senaryo: koruyucu tür açılış giderini büyük sayar."""
    s, kat = i.senaryo, i.mod.gider_kati
    if kat == 1:
        return s
    return _unitelerle(
        s,
        [
            replace(
                u,
                start_gideri_tl=kat * u.start_gideri_tl,
                durdurma_gideri_tl=kat * u.durdurma_gideri_tl,
            )
            for u in s.santral.makine.uniteler
        ],
    )


def _planla(k: Kaskat):
    try:
        return planla_kaskat(k)
    except CozumYok:
        if neden := _neden(k):
            raise SenaryoHatasi(neden) from None
        raise


def _coz(i: _Is):
    """Kararı veren plan ve gerçek giderlerle geliri."""
    s = i.senaryo
    plan = _planla(Kaskat(s.ad, (_karar(i),)))
    r = simule_et(s, *plan.santraller[0].plan)
    if r.ihlaller:
        raise RuntimeError(f"Plan işletme kuralını bozuyor: {r.ihlaller[0]}")
    # Düşü göl seviyesiyle değişiyorsa veya üçten çok ünite varsa üst sınır kanıtlı değildir
    kanitli = s.rezervuar.dusu_egrisi is None and len(s.santral.makine.uniteler) <= 2
    fark = None
    if kanitli and plan.ust_sinir_tl is not None and plan.gelir_tl > 0:
        fark = max(0.0, plan.ust_sinir_tl - plan.gelir_tl) / plan.gelir_tl
    return r, fark


def _olaylar(s: Senaryo, debiler, bas: datetime, dk: int) -> list[dict]:
    sonuc = []
    for k, u in enumerate(s.santral.makine.uniteler):
        onceki, basi = u.baslangicta_calisiyor, 0
        for t, q in enumerate([d[k] for d in debiler]):
            if (q > 0) != onceki:
                sonuc.append(
                    {
                        "unite": u.kimlik,
                        "zaman": (bas + timedelta(minutes=dk * t)).isoformat(timespec="minutes"),
                        "tur": "basla" if q > 0 else "dur",
                        "sure_saat": (t - basi) * dk / 60,  # önceki durum bu planda ne kadar sürdü
                    }
                )
                onceki, basi = q > 0, t
    return sorted(sonuc, key=lambda x: x["zaman"])


def _topla(satirlar: list[dict], saat: float) -> dict:
    """Bir saatin veya günün toplamı."""
    enerji = math.fsum(x["mwh"] for x in satirlar)
    ciro = math.fsum(x["mwh"] * x["ptf"] for x in satirlar)
    n = len(satirlar)
    return {
        "zaman": satirlar[0]["zaman"],
        "ptf": math.fsum(x["ptf"] for x in satirlar) / n,
        "gelen_m3s": math.fsum(x["gelen_m3s"] for x in satirlar) / n,
        "turbin_m3s": math.fsum(x["turbin_m3s"] for x in satirlar) / n,
        "savak_m3s": math.fsum(x["savak_m3s"] for x in satirlar) / n,
        "su_hm3": math.fsum(x["turbin_m3s"] for x in satirlar) * HM3_CARPANI * saat,
        "mw": enerji / (n * saat),
        "mwh": enerji,
        "gelir_tl": math.fsum(x["gelir_tl"] for x in satirlar),
        "satis_ptf": ciro / enerji if enerji > 0 else None,
        "calisma_saat": sum(x["turbin_m3s"] > 0 for x in satirlar) * saat,
        "hacim_hm3": satirlar[-1]["hacim_hm3"],
    }


def _karne_kaydi(i: _Is, r) -> dict:
    """Planın hafta bitince aynen kurulmasına yeten hâli (hafta_karnesi.py)."""
    s = i.senaryo
    return {
        "bas": i.bas.isoformat(timespec="minutes"),
        "adim_dk": i.adim_dk,
        "mod": next(k for k, m in MODLAR.items() if m == i.mod),
        "ad": s.ad,
        "santral": asdict(s.santral),
        "rezervuar": asdict(replace(s.rezervuar, son_min_hm3=r.hacim_hm3[-1])),
        "giris_m3s": list(s.giris_m3s),
        "can_suyu_m3s": list(s.can_suyu_m3s),
        "fiyat_tl_mwh": list(s.fiyat_tl_mwh),
        "turbin_m3s": list(r.turbin_m3s),
        "unite_debisi_m3s": [list(x) for x in r.unite_debisi_m3s],
        "savak_m3s": list(r.savak_m3s),
        "guc_mw": list(r.guc_mw),
        "hacim_hm3": list(r.hacim_hm3),
        "gelir_tl": r.gelir_tl,
        "ustten": i.bilgi.get("ustten"),  # giriş, bu santrallerin planladığı suyu da içerir
    }


def calistir(g: dict) -> dict:
    """Planı bulur ve adım adım, saat saat, gün gün yazar."""
    i = _hazirla(g)
    return _sonuc(i, *_coz(i), g["optimizasyon"].get("sakla"))


def _sonuc(i: _Is, r, fark: float | None, sakla) -> dict:
    s = i.senaryo
    debiler = r.unite_debisi_m3s
    saat = i.adim_dk / 60
    can = s.can_suyu_m3s if s.santral.can_suyu_yolu == "baypas" else [0.0] * s.adim_sayisi
    satirlar = [
        {
            "zaman": (i.bas + timedelta(minutes=i.adim_dk * t)).isoformat(timespec="minutes"),
            "ptf": s.fiyat_tl_mwh[t],
            "gelen_m3s": s.giris_m3s[t],
            "turbin_m3s": r.turbin_m3s[t],
            "savak_m3s": r.savak_m3s[t],
            "can_m3s": can[t],
            "uniteler_m3s": list(debiler[t]),
            "uniteler_mw": list(r.unite_gucu_mw[t]),
            "mw": r.guc_mw[t],
            "mwh": r.guc_mw[t] * saat,
            "gelir_tl": r.gelir_adim_tl[t],  # açma kapama gideri düşülmüş
            "gider_tl": r.gider_adim_tl[t],
            "acilis": r.start_adim[t],
            "hacim_hm3": r.hacim_hm3[t],
        }
        for t in range(s.adim_sayisi)
    ]
    gunler, saatler = defaultdict(list), defaultdict(list)
    for x in satirlar:
        gunler[x["zaman"][:10]].append(x)
        saatler[x["zaman"][:13]].append(x)
    olaylar = _olaylar(s, debiler, i.bas, i.adim_dk)
    acilis = defaultdict(int)
    for x in olaylar:
        acilis[x["unite"]] += x["tur"] == "basla"
    kayip_su = math.fsum(u.baslatma_su_m3 * acilis[u.kimlik] for u in s.santral.makine.uniteler)
    toplam = _topla(satirlar, saat)
    duz_ptf = toplam["ptf"]
    return {
        "bas": i.bas.isoformat(timespec="minutes"),
        "adim_dk": i.adim_dk,
        "mod": i.mod.ad,
        "unite_adlari": [u.kimlik for u in s.santral.makine.uniteler],
        "adimlar": satirlar,
        "saatler": [_topla(x, saat) for x in saatler.values()],
        "gunler": [{"tarih": d} | _topla(x, saat) for d, x in gunler.items()],
        "olaylar": olaylar,
        "kurallar": kurallar_metni(i),
        "ozet": toplam
        | {
            "ilk_hacim_hm3": s.rezervuar.baslangic_hm3,
            "savak_hm3": r.savak_hm3,
            "baslatma": sum(acilis.values()),
            "ac_kapa_gideri_tl": r.start_gideri_tl,
            "baslatma_su_m3": kayip_su,
            "fiyat_ustunlugu": (toplam["satis_ptf"] / duz_ptf - 1)
            if toplam["satis_ptf"] and duz_ptf > 0
            else None,
            "cozum_farki": fark,
        },
        **({"karne_kaydi": _karne_kaydi(i, r)} if sakla else {}),
        **i.bilgi,
    }


def _ortak_hazirla(g: dict) -> tuple[list[_Is], Kaskat]:
    """Her santralin kendi kuralları ve aralarındaki su yolu. Alttaki santralin yazılan akışı üsttekini de
    içerir; modele yalnız aradaki fark girer, üstten bırakılan su yolculuk süresi sonunda eklenir."""
    girdiler, baglar = g["santraller"], g["baglantilar"]
    if len(girdiler) < 2:
        raise SenaryoHatasi("Ortak plan için en az iki santral gerekir")
    altlar = {b["alt"] for b in baglar}
    isler = [_hazirla(x, i in altlar) for i, x in enumerate(girdiler)]
    ilk = isler[0]
    if any((x.bas, x.adim_dk) != (ilk.bas, ilk.adim_dk) for x in isler):
        raise SenaryoHatasi("Ortak planda bütün santraller aynı saatten aynı adımla başlamalı")
    dogal = [np.array(x.senaryo.giris_m3s) for x in isler]
    yollar = []
    for b in baglar:
        gecikme = round(b["ulasim_saat"] * 60 / ilk.adim_dk)  # en yakın adıma yuvarlanır
        # Yolda, plandan önce bırakılmış su vardır: üstteki santralin doğal akışı kadar sayılır
        yolda = (float(dogal[b["ust"]][0]),) * gecikme
        yollar.append(Baglanti(gecikme * ilk.adim_dk / 60, yolda, b["ust"], b["alt"]))
    kaskat = Kaskat("Ortak plan", tuple(x.senaryo for x in isler), tuple(yollar), kollu=True)
    for i in kaskat.sira:
        ustler = [b.ust for b in yollar if b.alt == i]
        if not ustler:
            continue
        s, rez = isler[i].senaryo, isler[i].senaryo.rezervuar
        ara = np.maximum(0.0, dogal[i] - sum(dogal[k] for k in ustler))
        can = s.can_suyu_m3s
        if (can_hedefi := isler[i].can_hedefi_m3s) is not None:
            # Santral olmasaydı buraya varacak su: ara havza ve üstten yol süresi kadar önce geçen doğal akış
            varan = ara
            for b in (b for b in yollar if b.alt == i):
                varan = varan + np.r_[b.gecmis_birakilan_m3s, dogal[b.ust]][: len(varan)]
            can = tuple(np.minimum(can_hedefi, varan).tolist())
        bilgi = isler[i].bilgi
        if (
            girdiler[i].get("son_hacim_hm3") is None
        ):  # üstteki göl dolarken alttaki de dolamayabilir
            hedef = min(rez.son_min_hm3, rez.baslangic_hm3)
            rez, bilgi = replace(rez, son_min_hm3=hedef), bilgi | {"son_uyari": None}
        isler[i] = replace(
            isler[i],
            senaryo=replace(
                s,
                giris_m3s=tuple(ara.tolist()),
                can_suyu_m3s=can,
                rezervuar=rez,
            ),
            bilgi=bilgi
            | {"ustten": [girdiler[k].get("ad") or f"{k + 1}. santral" for k in ustler]},
        )
    return isler, replace(kaskat, santraller=tuple(x.senaryo for x in isler))


def _tek_tek_coz(isler: list[_Is], kaskat: Kaskat):
    """Karşılaştırma: her santral, altındakini düşünmeden yalnız kendi gelirini yükseltir. Üstten gelen suya
    göre plan çıkmazsa None; süre yetmediyse `SureBitti`."""

    def sec(k, senaryo):
        iptal.denetle()
        karar = _karar(replace(isler[k], senaryo=senaryo))
        return planla_kaskat(Kaskat(senaryo.ad, (karar,))).santraller[0].plan

    try:
        r = yurut(kaskat, sec)
    except SureBitti:
        raise
    except PlanBulunamadi:
        return None
    return None if any(s.ihlaller for s in r.santraller) else r


def _karar_puani(isler: list[_Is], r) -> float:
    """Planların karşılaştırıldığı gelir: her santralin açma kapama gideri kendi işletme türünün katıyla."""
    return math.fsum(
        s.gelir_tl - (x.mod.gider_kati - 1) * s.start_gideri_tl
        for x, s in zip(isler, r.santraller, strict=True)
    )


def ortak(g: dict) -> dict:
    """Aynı akarsudaki santrallerin birlikte planı. `santraller`: her biri `calistir`in girdisi;
    `baglantilar`: ust, alt (sıraları) ve ulasim_saat. Kurallar: docs/kararlar/0062-ortak-haftalik-plan.md"""
    isler, kaskat = _ortak_hazirla(g)
    plan = r = ayri = sure = None
    try:
        plan = _planla(replace(kaskat, santraller=tuple(_karar(x) for x in isler)))
        r = yurut(kaskat, lambda k, _: plan.santraller[k].plan)  # gerçek giderlerle
    except SureBitti as e:  # olanaksız olduğu kanıtlanmadı: tek tek plan varsa kullanılabilir
        sure = e
    ayri_sure = False
    try:
        ayri = _tek_tek_coz(isler, kaskat)
    except SureBitti:
        ayri_sure = True
    if r is None and ayri is None:
        raise sure
    ayri_tl = None if ayri is None else ayri.gelir_tl
    # Çözücü süre sınırında durabilir: tek tek planlama, işletme türlerinin ölçüsüyle daha iyiyse o kullanılır
    ayri_secildi = r is None or (
        ayri is not None and _karar_puani(isler, ayri) > _karar_puani(isler, r)
    )
    if ayri_secildi:
        r = ayri
    if ihlal := next((s.ihlaller[0] for s in r.santraller if s.ihlaller), None):
        raise RuntimeError(f"Plan işletme kuralını bozuyor: {ihlal}")
    kanitli = all(
        x.senaryo.rezervuar.dusu_egrisi is None and len(x.senaryo.santral.makine.uniteler) <= 2
        for x in isler
    ) and all(x.mod.gider_kati == 1 for x in isler)
    fark = None
    if kanitli and plan and plan.ust_sinir_tl is not None and r.gelir_tl > 0:
        fark = max(0.0, plan.ust_sinir_tl - r.gelir_tl) / r.gelir_tl
    santraller = []
    for x, s, gelen, girdi in zip(
        isler, r.santraller, r.ustten_gelen_m3s, g["santraller"], strict=True
    ):
        toplam = tuple(a + b for a, b in zip(x.senaryo.giris_m3s, gelen, strict=True))
        tam = replace(x, senaryo=replace(x.senaryo, giris_m3s=toplam))
        y = _sonuc(tam, s, None, girdi["optimizasyon"].get("sakla"))
        santraller.append(y | {"ustten_m3s": list(gelen)})
    return {
        "santraller": santraller,
        "gelir_tl": r.gelir_tl,
        "ayri_tl": ayri_tl,
        "ayri_secildi": ayri_secildi,
        "ayri_sure_bitti": ayri_sure,
        "cozum_farki": fark,
        "yolda_ilk_hm3": list(r.yolda_ilk_hm3),
        "yolda_son_hm3": list(r.yolda_son_hm3),
    }


def turleri_kiyasla(g: dict) -> dict:
    """Aynı gün, aynı su ve fiyatla üç işletme türü."""
    sonuc = []
    for k, m in MODLAR.items():
        iptal.denetle()
        try:
            r = calistir(g | {"optimizasyon": g["optimizasyon"] | {"mod": k, "baslatma": None}})
        except (SenaryoHatasi, PlanBulunamadi) as e:
            sonuc.append({"mod": k, "ad": m.ad, "hata": str(e)})
            continue
        sonuc.append(
            {"mod": k, "ad": m.ad, "hata": None}
            | {
                a: r["ozet"][a]
                for a in ("gelir_tl", "mwh", "su_hm3", "baslatma", "satis_ptf", "hacim_hm3")
            }
        )
    return {"turler": sonuc}
