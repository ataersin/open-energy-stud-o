"""Haftalık planın karnesi: plan ne bekledi, gerçek fiyat ne getirdi, ne kadar gelir kaçtı?

Bütün karşılaştırmalarda gelen su, ilk göl hacmi ve ünite kuralları aynıdır; dönem sonunda gölde en az
kullanıcının planındaki kadar su kalır. Yalnız fiyat değişir. Kurallar: docs/kararlar/0060-haftalik-karne.md"""

import math
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import numpy as np

from hesplan import iptal, optimizasyon
from hesplan.denetim import SenaryoHatasi
from hesplan.planlayici import PlanBulunamadi
from hesplan.senaryo import Rezervuar, Santral, Senaryo
from hesplan.simulator import simule_et

TR = timezone(timedelta(hours=3))
PAHALI_SAAT = 8  # günün en pahalı kaç saatine bakılır


def _senaryo(k: dict) -> Senaryo:
    return Senaryo(
        k["ad"],
        datetime.fromisoformat(k["bas"]),
        k["adim_dk"] / 60,
        Santral(**k["santral"]),
        Rezervuar(**k["rezervuar"]),
        tuple(k["giris_m3s"]),
        tuple(k["can_suyu_m3s"]),
        tuple(k["fiyat_tl_mwh"]),
    )


def _gunluk(x, k: dict) -> np.ndarray:
    """Adım serisinin gün x 24 saatlik hâli; plan gece yarısı başlar."""
    return np.reshape(x, (-1, 24, 60 // k["adim_dk"])).mean(axis=2)


def _saatlik_fiyat(fiyat: list, k: dict) -> tuple[float, ...]:
    return tuple(np.repeat(np.ravel(fiyat), 60 // k["adim_dk"]).tolist())


def _denetle_gun(ad: str, gunler: list, n: int) -> None:
    if len(gunler) != n:
        raise SenaryoHatasi(f"{ad}: {n} gün gerekli, {len(gunler)} gün var")
    for d in gunler:
        if d is not None and (
            len(d) != 24
            or any(isinstance(x, bool) or not isinstance(x, int | float) for x in d)
            or not all(map(math.isfinite, d))
        ):
            raise SenaryoHatasi(f"{ad}: her günde 24 sayı olmalı")


def karne(g: dict, simdi: datetime | None = None) -> dict:
    """`kayit`: saklanan plan; `ptf`: gün başına 24 gerçek fiyat veya None; `onceki_ptf`: plandan önceki hafta
    (varsa); `uretim_mw`: gün başına 24 gerçek üretim veya None (varsa). `simdi`: Türkiye saati; son günün
    fiyatı bir gün önceden açıklandığı için haftanın bittiğine fiyatla değil saatle karar verilir."""
    k = g["kayit"]
    s = _senaryo(k)
    tahmin = _gunluk(s.fiyat_tl_mwh, k)
    n = len(tahmin)
    ptf, uretim = g["ptf"], g.get("uretim_mw") or [None] * n
    _denetle_gun("Gerçekleşen PTF", ptf, n)
    _denetle_gun("Gerçekleşen üretim", uretim, n)
    plan = k["turbin_m3s"], k["savak_m3s"], k["unite_debisi_m3s"]
    beklenen = simule_et(s, *plan)
    if beklenen.ihlaller:
        raise SenaryoHatasi("Saklanan plan okunamadı; dosya değişmiş olabilir")
    ilk = date.fromisoformat(k["bas"][:10])
    plan_mw = _gunluk(beklenen.guc_mw, k)
    gunler = []
    for i in range(n):
        x = {
            "tarih": (ilk + timedelta(days=i)).isoformat(),
            "tahmin": tahmin[i].tolist(),
            "gercek": ptf[i],
            "plan_mwh": float(plan_mw[i].sum()),
            "plan_tl": float(plan_mw[i] @ tahmin[i]),
        }
        x |= dict.fromkeys(("mae", "sapma", "pahali", "gercek_tl", "uretim_mwh", "uretim_tl"))
        if ptf[i] is not None:
            p = np.array(ptf[i], float)
            pahali = [set(np.argsort(-a, kind="stable")[:PAHALI_SAAT]) for a in (p, tahmin[i])]
            x |= {
                "mae": float(np.abs(tahmin[i] - p).mean()),
                "sapma": float((tahmin[i] - p).mean()),
                "pahali": len(pahali[0] & pahali[1]),
                "gercek_tl": float(plan_mw[i] @ p),
            }
            if uretim[i] is not None:
                x |= {"uretim_mwh": math.fsum(uretim[i]), "uretim_tl": float(np.dot(uretim[i], p))}
        gunler.append(x)
    dolu = [x for x in gunler if x["mae"] is not None]
    bitis = datetime.combine(ilk + timedelta(days=n), datetime.min.time(), TR)
    bitti = (simdi or datetime.now(TR)) >= bitis
    sonuc = {
        "gunler": gunler,
        "bitti": bitti,
        "ozet": {
            "gun": len(dolu),
            "mae": float(np.mean([x["mae"] for x in dolu])) if dolu else None,
            "sapma": float(np.mean([x["sapma"] for x in dolu])) if dolu else None,
            "pahali": float(np.mean([x["pahali"] for x in dolu])) if dolu else None,
        },
        "gelir": None,
    }
    if (
        len(dolu) < n or not bitti
    ):  # hafta bitmeden kaçan gelir bilinmez: kalan su başka güne kayabilir
        return sonuc
    gercek = replace(s, fiyat_tl_mwh=_saatlik_fiyat(ptf, k))

    def degeri(p) -> float:
        return simule_et(gercek, *p).gelir_tl

    def planla(fiyatlar, mod):
        iptal.denetle()
        i = optimizasyon._Is(
            replace(s, fiyat_tl_mwh=fiyatlar),
            mod,
            k["adim_dk"],
            s.baslangic,
            {},
        )
        r, aralik = optimizasyon._coz(i)
        return (r.turbin_m3s, r.savak_m3s, r.unite_debisi_m3s), r.hacim_hm3[-1], aralik

    mod = optimizasyon.MODLAR[k["mod"]]
    planin = degeri(plan)
    kopya = kopya_son = None
    if g.get("onceki_ptf"):
        _denetle_gun("Önceki haftanın PTF'si", g["onceki_ptf"], n)
        if None not in g["onceki_ptf"]:
            try:
                p, kopya_son, _ = planla(_saatlik_fiyat(g["onceki_ptf"], k), mod)
                kopya = degeri(p)
            except PlanBulunamadi:
                pass
    en_iyi_ad = en_iyi = aralik = fazla_su = None
    try:
        # Türün açılış sınırı kalır, ama gider katı fiyatı bilmeyene göredir: burada gerçek gider kullanılır
        p, son_hacim, aralik = planla(gercek.fiyat_tl_mwh, replace(mod, gider_kati=1))
        # Çözücü süre sınırında durabilir: bilinen en iyi plandan kötüsü "en iyi" sayılmaz. Eşitlikte önce
        # kullanıcının planı, sonra kopya seçilir.
        plan_son = beklenen.hacim_hm3[-1]
        adaylar = [("plan", planin, plan_son), ("kopya", kopya, kopya_son)]
        adaylar.append(("bilinen", degeri(p), son_hacim))
        en_iyi_ad, en_iyi, son = max((a for a in adaylar if a[1] is not None), key=lambda a: a[1])
        fazla_su = max(0.0, son - plan_son)
        if en_iyi_ad != "bilinen":
            aralik = None  # sınır, gösterilen plan için değildir
    except PlanBulunamadi:
        pass  # karşı plan yoksa kaçan gelir bilinmez; sıfır yazılmaz
    tam_uretim = all(x["uretim_tl"] is not None for x in gunler)
    sonuc["gelir"] = {
        "beklenen_tl": beklenen.gelir_tl,
        "plan_tl": planin,
        "en_iyi_tl": en_iyi,
        "en_iyi": en_iyi_ad,  # plan, kopya veya bilinen (gerçek fiyatla çözülen)
        "kacan_tl": None if en_iyi is None else en_iyi - planin,
        "yakalanan": planin / en_iyi if en_iyi and en_iyi > 0 else None,
        "aralik": aralik,  # kanıtlı üst sınırın en iyiye uzaklığı, oran; kanıt yoksa None
        "fazla_su_hm3": fazla_su,  # en iyi plan gölde bu kadar fazla su bırakır
        "kopya_tl": kopya,
        "uretim_tl": math.fsum(x["uretim_tl"] for x in gunler) if tam_uretim else None,
    }
    return sonuc
