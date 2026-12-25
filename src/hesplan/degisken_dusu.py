"""Düşünün göl seviyesiyle değiştiği plan.

Doğrusal planlayıcı düşüyü sabit alır. Burada aynı planlayıcı birkaç kez, her seferinde düzeltilmiş
fiyatla çalıştırılır. Kurallar ve sınama: docs/kararlar/0010-degisken-dusu.md
"""

import time
from collections.abc import Callable
from dataclasses import replace

import numpy as np

from hesplan.denetim import PlanBulunamadi
from hesplan.kaskat import Kaskat, KaskatSonucu, yurut
from hesplan.makine import guc_siniri_mw, santral_gucu_mw
from hesplan.simulator import paylasimi_duzelt, simule_et

EN_AZ_FIYAT_ORANI = 0.05  # düzeltilmiş fiyat bunun altına inmez; yoksa plan boşa su bırakabilir
UZUN_DONEM_ADIM = 240
TUR_BUTCESI_S = 12  # ünite planı zor çözülen santralde bu süreden sonra yeni tur açılmaz


def _farkli(s) -> bool:
    """Düşüsü göl seviyesiyle değişen, üniteleri farklı santral."""
    m = s.santral.makine
    return bool(m and m.uniteler and s.rezervuar.dusu_egrisi)


def _yuvarla(dusu: float) -> float:
    """Yakın düşülerde aynı güç eğrisi yeniden kullanılsın diye santimetreye yuvarlanır."""
    return round(dusu, 2)


def _debi_tavani(santral, dusu: np.ndarray) -> np.ndarray:
    """Jeneratör sınırına ulaşılan debi (m3/s). Fazlası güç vermez; geçmesi zorunluysa geçebilir."""
    q_maks, m = santral.turbin_maks_m3s, santral.makine
    if m is None:
        return q_maks * np.minimum(1, santral.net_dusu_m / dusu)
    if m.dusuye_gore_verim:  # açık kanattan geçen su düşünün kareköküyle azalır
        q_az = q_maks * np.sqrt(np.minimum(1, dusu / santral.net_dusu_m))
    else:
        q_az = np.full(len(dusu), q_maks)
    if dusu.max() <= santral.net_dusu_m:
        return q_az
    sinir, oranlar = guc_siniri_mw(santral, m.unite_sayisi), np.linspace(m.en_az_debi_orani, 1, 201)
    dusuler, tavan = np.linspace(santral.net_dusu_m, dusu.max(), 25), []
    for h in dusuler:
        yeten = (
            x for x in oranlar if santral_gucu_mw(santral, q_maks * x, m.unite_sayisi, h) >= sinir
        )
        tavan.append(q_maks * next(yeten, 1.0))
    return np.minimum(q_az, np.interp(dusu, dusuler, tavan))


def _verimli_egim(santral, v, h, ust, alt, dusu):
    """Düşü ile verim çarpanının birlikte hacme göre eğimi, düşü cinsinden; ve çarpanın kendisi."""

    def carpan(x):
        return np.maximum(0.05, santral.makine.dusu_carpani(x, santral.net_dusu_m))

    h_ust, h_alt, c = np.interp(ust, v, h), np.interp(alt, v, h), carpan(dusu)
    egim = (h_ust * carpan(h_ust) - h_alt * carpan(h_alt)) / np.maximum(ust - alt, 1e-12)
    return egim / c, c


def planla_degisken(
    kaskat: Kaskat, planla: Callable[[Kaskat], KaskatSonucu], tur: int | None = None
) -> KaskatSonucu:
    """Rezervuarında düşü eğrisi olan santrallerle en iyi plan. Gelir, simülatörün gerçek geliridir.

    Suyun bir hm3'ü iki iş görür: türbinden geçince enerji verir, gölde durunca sonraki saatlerin
    düşüsünü artırır. İkincisinin değeri fiyattan düşülür. Bırakılan su alttaki göle gidiyorsa oradaki
    düşüyü artırmasının değeri eklenir. Düşük seviyeli saatin fiyatı düşü oranında azalır. Fiyat her
    turda eskisiyle ortalanır ve gerçek geliri en yüksek plan seçilir."""
    s = kaskat.santraller
    n, dt, m = s[0].adim_sayisi, s[0].adim_saat, len(s)
    if tur is None:  # uzun dönemde her tur saniyeler sürer; kazancın çoğu ilk iki turda gelir
        tur = 2 if n > UZUN_DONEM_ADIM else 4
    p = np.array(s[0].fiyat_tl_mwh, float)
    sabit = replace(
        kaskat,
        santraller=tuple(replace(x, rezervuar=replace(x.rezervuar, dusu_egrisi=None)) for x in s),
    )

    if any(map(_farkli, s)):
        sabit = replace(
            sabit, plan_egrisi=tuple(x.rezervuar.dusu_egrisi if _farkli(x) else None for x in s)
        )

    def gercek(plan: KaskatSonucu) -> KaskatSonucu:
        # Farklı ünitelerde debi paylaşımı, göl seviyesinin verdiği düşüyle yeniden yapılır
        return yurut(
            kaskat,
            lambda i, x: paylasimi_duzelt(x, simule_et(x, *plan.santraller[i].plan)).plan,
        )

    def iyi_mi(yeni: KaskatSonucu, eski: KaskatSonucu) -> bool:
        """Göl seviyesi düşüyü ünitenin sınırı dışına çıkarabilir; sınıra uyan plan önce gelir."""
        ihlal = [sum(len(r.ihlaller) for r in k.santraller) for k in (yeni, eski)]
        return (-ihlal[0], yeni.gelir_tl) > (-ihlal[1], eski.gelir_tl)

    # Farklı ünitelerin eğrisi, düşü sınırları ve performans tablosu planın kendi düşüsünden okunur:
    # önce başlangıç seviyesi, sonra bir önceki turun ortalaması. Hangi ünitenin hangi adımda
    # çalışabileceğini göl hacmi belirler; anma düşüsünde çalışamayan ünite plandan düşmez.
    plan_dusu = [
        _yuvarla(x.rezervuar.dusu(x.rezervuar.baslangic_hm3)) if _farkli(x) else None for x in s
    ]
    basla = time.monotonic()
    ilk = en_iyi = son = gercek(planla(replace(sabit, plan_dusu_m=tuple(plan_dusu))))
    fiyat = np.tile(p, (m, 1))
    for _ in range(tur):
        if time.monotonic() - basla > TUR_BUTCESI_S:
            break
        yeni, su_degeri, tavanlar = [None] * m, np.zeros((m, n)), []
        oranlar = np.ones((m, n))
        for i, (x, r) in enumerate(zip(s, son.santraller, strict=True)):
            q_maks = x.santral.turbin_maks_m3s
            if x.rezervuar.dusu_egrisi is None:
                tavanlar.append((q_maks,) * n)
                continue
            v, h = np.array(x.rezervuar.dusu_egrisi).T
            hacim = np.r_[x.rezervuar.baslangic_hm3, r.hacim_hm3]
            orta = (hacim[:-1] + hacim[1:]) / 2
            dusu = np.interp(orta, v, h)
            fark = 1e-3 * (v[-1] - v[0])
            ust, alt = np.minimum(orta + fark, v[-1]), np.maximum(orta - fark, v[0])
            egim = (np.interp(ust, v, h) - np.interp(alt, v, h)) / np.maximum(ust - alt, 1e-12)
            carpan = 1.0
            if (
                x.santral.makine and x.santral.makine.dusuye_gore_verim
            ):  # seviye verimi de değiştirir
                egim, carpan = _verimli_egim(x.santral, v, h, ust, alt, dusu)
            # Adım boyunca ortalama hacim 1 hm3 fazla olsaydı artacak gelir, TL
            deger = p * np.array(r.guc_mw) * dt * egim / dusu
            su_degeri[i] = np.cumsum(deger[::-1])[::-1] - deger / 2  # TL/hm3
            oranlar[i] = dusu * carpan / x.santral.net_dusu_m
            if _farkli(x):  # güç sınırı ünite paylaşımında uygulanır
                plan_dusu[i] = _yuvarla(float(dusu.mean()))
                oranlar[i] = dusu / plan_dusu[i]
                tavanlar.append((q_maks,) * n)
                continue
            # Anma düşüsünün üstünde jeneratör sınırı suyu kısar
            tavanlar.append(tuple(_debi_tavani(x.santral, dusu).tolist()))
        for i, x in enumerate(s):
            alttaki = np.zeros(n)
            for b in kaskat.baglantilar:
                if b.ust == i:
                    k = len(b.gecmis_birakilan_m3s)
                    # Yol dönemden uzunsa bırakılan su alttakine dönem içinde ulaşmaz
                    ulasan = su_degeri[b.alt][k:]
                    alttaki[: len(ulasan)] = ulasan
            mwh_hm3 = 9.81 * (plan_dusu[i] or x.santral.net_dusu_m) * x.santral.satis_verimi / 3.6
            aday = p * oranlar[i] - (su_degeri[i] - alttaki) / mwh_hm3
            yeni[i] = np.maximum(aday, np.where(p > 0, EN_AZ_FIYAT_ORANI * p, p))
        fiyat = (fiyat + np.array(yeni)) / 2
        aday = replace(
            sabit,
            plan_fiyati=tuple(map(tuple, fiyat.tolist())),
            turbin_tavani_m3s=tuple(tavanlar),
            plan_dusu_m=tuple(plan_dusu),
        )
        # Tavan yalnız kazanç içindir; geçmesi zorunlu su varsa kaldırılır
        for deneme in (aday, replace(aday, turbin_tavani_m3s=None)):
            try:
                plan = planla(deneme)
                break
            except PlanBulunamadi:
                plan = None
        if plan is None:  # önceki turların planı geçerlidir
            break
        son = gercek(plan)
        if iyi_mi(son, en_iyi):
            en_iyi = son
    return replace(en_iyi, sabit_dusu_plani_tl=ilk.gelir_tl)
