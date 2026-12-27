"""Düşünün göl seviyesiyle değiştiği plan.

Doğrusal planlayıcı düşüyü sabit alır. Burada aynı planlayıcı birkaç kez, her seferinde düzeltilmiş
fiyatla çalıştırılır. Kurallar ve sınama: docs/kararlar/0010-degisken-dusu.md
"""

import time
from collections.abc import Callable
from dataclasses import replace

import numpy as np

from hesplan.denetim import PlanBulunamadi, SureBitti
from hesplan.fizik import guc_mw
from hesplan.kaskat import Kaskat, KaskatSonucu, yurut
from hesplan.makine import guc_siniri_mw, santral_gucu_mw
from hesplan.simulator import paylasimi_duzelt, simule_et
from hesplan.unite import zarf_plani

EN_AZ_FIYAT_ORANI = 0.05  # düzeltilmiş fiyat bunun altına inmez; yoksa plan boşa su bırakabilir
UZUN_DONEM_ADIM = 240
TUR_BUTCESI_S = 12  # ünite planı zor çözülen santralde bu süreden sonra yeni tur açılmaz
# Haftalık ünite planının hızlı yolu (0065). Yalnız bu uzunluklarda ölçüldü; daha kısa ve daha uzun plan ile
# işletme kurallı üniteler bütün turlarda ünite kararı verir.
HIZLI_EN_AZ_ADIM = 97
ZARF_TURU = 3  # düzeltilmiş fiyat bu turlarda, ünite kararı olmadan bulunur
SON_TUR = 2  # sonra ünite kararı verilir; fiyat oturmadıysa bir kez daha
FIYAT_ESIGI = 5e-4  # fiyat ortalamada bundan az değişiyorsa oturmuştur
ILK_AYAR = (2e-3, 8.0)  # kabul edilen göreli uzaklık, tek çözümün süre sınırı (s)
SON_AYAR = (2e-4, 8.0)
BUTCE_S = 20.0  # bütün çözümlerin ortak süresi


def _farkli(s) -> bool:
    """Düşüsü göl seviyesiyle değişen, üniteleri farklı santral."""
    m = s.santral.makine
    return bool(m and m.uniteler and s.rezervuar.dusu_egrisi)


def _kuralli(kaskat: Kaskat) -> bool:
    """İşletme kurallı ünite: planı pencereye bölünmez ve çözümü uzun sürer."""
    return any(
        u.tek_izlenir
        for s in kaskat.santraller
        for u in (s.santral.makine and s.santral.makine.uniteler) or ()
    )


def _durum(plan: KaskatSonucu) -> list[tuple[np.ndarray, np.ndarray]]:
    """Santral başına (hacim hm3, güç MW): sonraki turun fiyatı bunlardan bulunur."""
    return [(np.array(r.hacim_hm3), np.array(r.guc_mw)) for r in plan.santraller]


def _zarf_turu(kaskat: Kaskat, aday: Kaskat) -> list[tuple[np.ndarray, np.ndarray]] | None:
    """Ünite kararı olmayan planın hacmi ve yaklaşık gücü; yalnız fiyatı düzeltmek içindir."""
    plan = zarf_plani(aday) or zarf_plani(replace(aday, turbin_tavani_m3s=None))
    if plan is None:
        return None
    sonuc = []
    for s, (q, v) in zip(kaskat.santraller, plan, strict=True):
        hacim = np.r_[s.rezervuar.baslangic_hm3, v]
        orta = (hacim[:-1] + hacim[1:]) / 2
        egri = s.rezervuar.dusu_egrisi
        dusu = np.interp(orta, *np.array(egri).T) if egri else s.santral.net_dusu_m
        guc = [guc_mw(*x, s.santral.satis_verimi) for x in np.broadcast(q, dusu)]
        sonuc.append((v, np.array(guc)))
    return sonuc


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
    düşüyü artırmasının değeri eklenir. Düşük seviyeli saatin fiyatı düşü oranında azalır. Gerçek
    geliri en yüksek plan seçilir."""
    s = kaskat.santraller
    n, dt, m = s[0].adim_sayisi, s[0].adim_saat, len(s)
    uniteli = any(x.santral.makine for x in s)
    hizli = tur is None and uniteli and HIZLI_EN_AZ_ADIM <= n <= UZUN_DONEM_ADIM
    hizli = hizli and not _kuralli(kaskat)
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
    ilk_aday, son_ayar, plan = replace(sabit, plan_dusu_m=tuple(plan_dusu)), None, None
    sure_doldu = False  # herhangi bir arama yarım kaldıysa sonuç yaklaşıktır
    if hizli:
        son_ayar = (*SON_AYAR, basla + BUTCE_S)
        try:
            plan = planla(replace(ilk_aday, plan_ayari=(*ILK_AYAR, basla + BUTCE_S)))
        except SureBitti:  # kısa sürede hiç plan çıkmadı: eski yol, kendi süresiyle baştan
            hizli, son_ayar, sure_doldu, basla = False, None, True, time.monotonic()
    plan = plan or planla(ilk_aday)
    if hizli:
        tur = ZARF_TURU + SON_TUR
    ilk = en_iyi = gercek(plan)
    sure_doldu |= plan.sure_doldu
    durum = _durum(ilk)
    fiyat = np.tile(p, (m, 1))
    for no in range(tur):
        if not hizli and time.monotonic() - basla > TUR_BUTCESI_S:
            break
        yeni, su_degeri, tavanlar = [None] * m, np.zeros((m, n)), []
        oranlar = np.ones((m, n))
        for i, (x, (v_son, guc)) in enumerate(zip(s, durum, strict=True)):
            q_maks = x.santral.turbin_maks_m3s
            if x.rezervuar.dusu_egrisi is None:
                tavanlar.append((q_maks,) * n)
                continue
            v, h = np.array(x.rezervuar.dusu_egrisi).T
            hacim = np.r_[x.rezervuar.baslangic_hm3, v_son]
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
            deger = p * guc * dt * egim / dusu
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
        # İlk turda eldeki fiyat düzeltilmemiştir; ünite kararsız turlarda onunla ortalanmaz
        yeni = np.array(yeni)
        if hizli and no > ZARF_TURU:
            if np.abs(yeni - fiyat).mean() <= FIYAT_ESIGI * np.abs(p).mean():
                break
            if time.monotonic() >= basla + BUTCE_S:
                sure_doldu = True
                break
        fiyat = yeni if hizli and no == 0 else (fiyat + yeni) / 2
        aday = replace(
            sabit,
            plan_fiyati=tuple(map(tuple, fiyat.tolist())),
            turbin_tavani_m3s=tuple(tavanlar),
            plan_dusu_m=tuple(plan_dusu),
            plan_ayari=son_ayar,
        )
        if hizli and no < ZARF_TURU:
            try:
                zarf = _zarf_turu(kaskat, aday)
            except SureBitti:  # eldeki plan geçerlidir
                sure_doldu = True
                break
            if zarf is not None:
                durum = zarf
                continue
        # Tavan yalnız kazanç içindir; geçmesi zorunlu su varsa kaldırılır
        for deneme in (aday, replace(aday, turbin_tavani_m3s=None)):
            try:
                plan = planla(deneme)
                break
            except PlanBulunamadi as hata:
                plan = None
                sure_doldu |= isinstance(hata, SureBitti)
        if plan is None:  # önceki turların planı geçerlidir
            break
        son = gercek(plan)
        sure_doldu |= plan.sure_doldu
        durum = _durum(son)
        if iyi_mi(son, en_iyi):
            en_iyi = son
    return replace(en_iyi, sabit_dusu_plani_tl=ilk.gelir_tl, sure_doldu=sure_doldu)
