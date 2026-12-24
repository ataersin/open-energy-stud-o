"""Düşünün göl seviyesiyle değiştiği plan.

Doğrusal planlayıcı düşüyü sabit alır. Burada aynı planlayıcı birkaç kez, her seferinde düzeltilmiş
fiyatla çalıştırılır. Kurallar ve sınama: docs/kararlar/0010-degisken-dusu.md
"""

import time
from collections.abc import Callable
from dataclasses import replace

import numpy as np

from hesplan.kaskat import Kaskat, KaskatSonucu, yurut
from hesplan.simulator import paylasimi_duzelt, simule_et

EN_AZ_FIYAT_ORANI = 0.05  # düzeltilmiş fiyat bunun altına inmez; yoksa plan boşa su bırakabilir
UZUN_DONEM_ADIM = 240
TUR_BUTCESI_S = 12  # ünite planı zor çözülen santralde bu süreden sonra yeni tur açılmaz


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

    basla = time.monotonic()
    ilk = en_iyi = son = gercek(planla(sabit))
    fiyat = np.tile(p, (m, 1))
    for _ in range(tur):
        if time.monotonic() - basla > TUR_BUTCESI_S:
            break
        yeni, su_degeri, tavanlar = [None] * m, np.zeros((m + 1, n)), []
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
            # Adım boyunca ortalama hacim 1 hm3 fazla olsaydı artacak gelir, TL
            deger = p * np.array(r.guc_mw) * dt * egim / dusu
            su_degeri[i] = np.cumsum(deger[::-1])[::-1] - deger / 2  # TL/hm3
            oranlar[i] = dusu / x.santral.net_dusu_m
            m_i = x.santral.makine
            if m_i and m_i.uniteler:  # güç sınırı ünite paylaşımında uygulanır
                tavanlar.append((q_maks,) * n)
                continue
            en_az = m_i.en_az_debi_orani if m_i else 0.0
            # Anma düşüsünün üstünde jeneratör sınırı suyu kısar
            tavanlar.append(tuple((q_maks * np.clip(1 / oranlar[i], en_az, 1)).tolist()))
        for i, x in enumerate(s):
            alttaki = np.zeros(n)
            if i < m - 1:
                k = len(kaskat.baglantilar[i].gecmis_birakilan_m3s)
                alttaki[: n - k] = su_degeri[i + 1][k:]
            mwh_hm3 = 9.81 * x.santral.net_dusu_m * x.santral.satis_verimi / 3.6
            aday = p * oranlar[i] - (su_degeri[i] - alttaki) / mwh_hm3
            yeni[i] = np.maximum(aday, np.where(p > 0, EN_AZ_FIYAT_ORANI * p, p))
        fiyat = (fiyat + np.array(yeni)) / 2
        plan = planla(
            replace(
                sabit,
                plan_fiyati=tuple(map(tuple, fiyat.tolist())),
                turbin_tavani_m3s=tuple(tavanlar),
            )
        )
        son = gercek(plan)
        if iyi_mi(son, en_iyi):
            en_iyi = son
    return replace(en_iyi, sabit_dusu_plani_tl=ilk.gelir_tl)
