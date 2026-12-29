"""İki aşamalı stokastik HES planı; yöntem: karar 0070."""

import math
import time
from dataclasses import dataclass, replace

import numpy as np
import scipy.sparse as sp
from scipy.optimize import Bounds, LinearConstraint

from hesplan import iptal
from hesplan.cozucu import linprog, milp
from hesplan.denetim import PlanBulunamadi, SenaryoHatasi, SureBitti, _sayi
from hesplan.dogrusal_model import COZUCU_AYARLARI
from hesplan.kaskat import Kaskat, KaskatSonucu, simule_kaskat
from hesplan.planlayici import planla_kaskat
from hesplan.unite import SIK_NOKTA, _ilk_durum, _Model, _sayilar, _egri_ayari, _unite_serisi


@dataclass(frozen=True)
class OlasilikliSenaryo:
    kaskat: Kaskat
    olasilik: float


@dataclass(frozen=True)
class StokastikSonuc:
    planlar: tuple[KaskatSonucu, ...]
    rp_tl: float
    eev_tl: float | None
    ws_tl: float
    sure_s: float
    # Parçalı doğrusal amaç ile bağımsız fizik hesabı ayrı tutulur.
    gercek_rp_tl: float
    gercek_eev_tl: float | None
    gercek_ws_tl: float

    @property
    def vss_tl(self) -> float | None:
        return None if self.eev_tl is None else self.rp_tl - self.eev_tl

    @property
    def evpi_tl(self) -> float:
        return self.ws_tl - self.rp_tl


def _model(k):
    return _Model(k, "secim", SIK_NOKTA, [_ilk_durum(s.santral) for s in k.santraller])


def _prefix(m, n):
    """Ortak değişkenler: türbin, savak, her adımın ünite/eğri kararı."""
    ids = []
    for (b, bas), z in zip(m.yerler, m._z, strict=True):
        for d in (b.turbin, b.savak):
            ids.extend(range(bas + d.start, bas + d.start + n))
        if z is not None:
            ids.extend(z[:n].ravel())
    return np.asarray(ids, dtype=int)


def _maliyet(m, su):
    c = m.gelir_maliyeti() * m.olcek
    for (b, bas), deger in zip(m.yerler, su, strict=True):
        c[bas + b.hacim.stop - 1] -= deger
    return c


def _coz(modeller, p, su, n, son_an, sabit=None):
    """Blok diyagonal fizik ve ortak ilk aşama eşitlikleri."""
    bas = np.cumsum([0] + [m.boyut for m in modeller])
    prefix = [_prefix(m, n) + b for m, b in zip(modeller, bas[:-1], strict=True)]
    if any(len(x) != len(prefix[0]) for x in prefix):
        raise SenaryoHatasi("Senaryolardaki ünite karar uzayları farklı")
    eq = sp.block_diag([m.A_eq for m in modeller], format="csr")
    rhs = np.concatenate([m.b_eq for m in modeller])
    ub = sp.block_diag([m.A_ub for m in modeller], format="csr")
    urhs = np.concatenate([m.b_ub for m in modeller])
    ek = []
    for x in prefix[1:]:
        t = np.arange(len(x))
        ek.append(sp.csr_array((np.r_[np.ones(len(x)), -np.ones(len(x))],
                               (np.r_[t, t], np.r_[x, prefix[0]])),
                              shape=(len(x), bas[-1])))
    if sabit is not None:
        t = np.arange(len(prefix[0]))
        ek.append(sp.csr_array((np.ones(len(t)), (t, prefix[0])),
                              shape=(len(t), bas[-1])))
    if ek:
        eq = sp.vstack([eq, *ek], format="csr")
        rhs = np.r_[rhs, np.zeros((len(prefix) - 1) * len(prefix[0])),
                    [] if sabit is None else sabit]
    maliyet = [_maliyet(m, su) for m in modeller]
    c = np.concatenate([w * a for w, a in zip(p, maliyet, strict=True)])
    olcek = max(1., float(np.max(np.abs(c))))
    alt, ust = np.array([(a, np.inf if u is None else u)
                        for m in modeller for a, u in m.sinirlar]).T
    tam = np.concatenate([m.tam_sayi for m in modeller])
    iptal.denetle()
    kalan = son_an - time.monotonic()
    if kalan <= 0:
        raise SureBitti("Stokastik plan süre sınırında tamamlanmadı.")
    if tam.any():
        sonuc = milp(c / olcek, integrality=tam, bounds=Bounds(alt, ust),
                     constraints=[LinearConstraint(eq, rhs, rhs),
                                  LinearConstraint(ub, -np.inf, urhs)],
                     options={"time_limit": kalan, "mip_rel_gap": 1e-7})
    else:
        sonuc = linprog(c / olcek, A_eq=eq, b_eq=rhs, A_ub=ub, b_ub=urhs,
                        bounds=list(zip(alt, ust, strict=True)), method="highs",
                        options=COZUCU_AYARLARI | {"time_limit": kalan})
    if sonuc.status == 2:
        return None
    if sonuc.status == 1:
        raise SureBitti("Stokastik plan süre sınırında tamamlanmadı.")
    if sonuc.status != 0:
        raise RuntimeError(f"Stokastik çözücü: {sonuc.message}")
    x = sonuc.x
    parcalar = [x[a:b] for a, b in zip(bas[:-1], bas[1:], strict=True)]
    return parcalar, -float(c @ x)


def _simule(m, x, su):
    planlar = []
    for i, ((b, bas), k) in enumerate(zip(m.yerler, m.secim_oku(x), strict=True)):
        q = x[bas + b.turbin.start:bas + b.turbin.stop]
        savak = x[bas + b.savak.start:bas + b.savak.stop]
        s = m.kaskat.santraller[i]
        if k is None:
            planlar.append((q, savak))
        else:
            u = _unite_serisi(s, _sayilar(s.santral, *_egri_ayari(m.kaskat, i))[k], q, None)
            planlar.append((q, savak, u))
    sonuc = simule_kaskat(m.kaskat, planlar)
    if sonuc.ihlal_var or abs(sonuc.hacim_artigi_m3) > 1.0:
        raise RuntimeError("Stokastik plan bağımsız su dengesi/sınır denetiminden geçmedi.")
    return sonuc, _deger(sonuc, m.kaskat, su)


def _deger(sonuc, k, su):
    return sonuc.gelir_tl + math.fsum(
        d * (s.son_hacim_hm3 - veri.rezervuar.baslangic_hm3)
        for s, veri, d in zip(sonuc.santraller, k.santraller, su, strict=True)
    )


def _ortalama(kaskatlar, p):
    ilk = kaskatlar[0]
    santraller = []
    for i, s in enumerate(ilk.santraller):
        alanlar = {}
        for ad in ("giris_m3s", "fiyat_tl_mwh"):
            alanlar[ad] = tuple(np.average([getattr(k.santraller[i], ad) for k in kaskatlar],
                                           axis=0, weights=p).tolist())
        santraller.append(replace(s, **alanlar))
    return replace(ilk, santraller=tuple(santraller))


def planla_stokastik(senaryolar, *, ilk_adim=None, son_su_degeri_tl_hm3=None, sure_s=60.0):
    """En çok 9 senaryo; ilk 24 saat ortak, sonrası her senaryoda ayrı.

    RP/EEV/WS aynı parçalı doğrusal amaçla; gerçek değerler bağımsız simülatörden.
    EEV politikası bir senaryoda uygulanamıyorsa EEV None. Su değeri başlangıca göre
    hacim farkına uygulanır (bütün politikalar için ortak sabit çıkarılmıştır).
    """
    bas_an = time.monotonic()
    senaryolar = tuple(senaryolar)
    if not 1 <= len(senaryolar) <= 9:
        raise SenaryoHatasi("1–9 senaryo gerekli")
    p = tuple(s.olasilik for s in senaryolar)
    for w in p:
        _sayi("olasılık", w)
    if any(w <= 0 for w in p) or not math.isclose(
        math.fsum(p), 1, rel_tol=0, abs_tol=1e-9
    ):
        raise SenaryoHatasi("Olasılıklar pozitif ve toplamı 1 olmalı")
    kaskatlar = tuple(s.kaskat for s in senaryolar)
    k0 = kaskatlar[0]
    s0 = k0.santraller[0]
    if ilk_adim is None:
        adim = 24 / s0.adim_saat
        if not math.isclose(adim, round(adim), abs_tol=1e-9):
            raise SenaryoHatasi("24 saat adım süresinin tam katı olmalı")
        ilk_adim = round(adim)
    if type(ilk_adim) is not int or not 1 <= ilk_adim <= s0.adim_sayisi:
        raise SenaryoHatasi("İlk aşama adım sayısı dönem içinde olmalı")
    su = ((0.0,) * len(k0.santraller) if son_su_degeri_tl_hm3 is None
          else tuple(son_su_degeri_tl_hm3))
    for d in su:
        _sayi("son su değeri", d)
    if len(su) != len(k0.santraller) or any(d < 0 for d in su):
        raise SenaryoHatasi("Her santral için negatif olmayan son su değeri gerekli")
    _sayi("süre sınırı", sure_s)
    if sure_s <= 0:
        raise SenaryoHatasi("Süre sınırı pozitif olmalı")
    for k in kaskatlar:
        if (k.baglantilar != k0.baglantilar or len(k.santraller) != len(k0.santraller)
                or k.egri_hatasi != k0.egri_hatasi or k.kollu != k0.kollu):
            raise SenaryoHatasi("Senaryolar aynı kaskat olmalı")
        if any(getattr(k, a) is not None for a in (
            "plan_fiyati", "turbin_tavani_m3s", "plan_dusu_m", "plan_egrisi",
            "satilan_mw", "onceki_ustu_m3s", "plan_ayari"
        )):
            raise SenaryoHatasi("İç planlayıcı ayarları stokastik girdide desteklenmiyor")
        for s, a in zip(k.santraller, k0.santraller, strict=True):
            if any(getattr(s, alan) != getattr(a, alan) for alan in (
                "ad", "santral", "rezervuar", "baslangic", "adim_saat", "adim_sayisi",
                "can_suyu_m3s"
            )):
                raise SenaryoHatasi("Santral, zaman ve işletme sınırları aynı olmalı")
            if (s.giris_m3s[:ilk_adim] != a.giris_m3s[:ilk_adim]
                    or s.fiyat_tl_mwh[:ilk_adim] != a.fiyat_tl_mwh[:ilk_adim]):
                raise SenaryoHatasi("İlk aşamanın bilinen giriş ve fiyatları aynı olmalı")
            if s.rezervuar.dusu_egrisi or (s.santral.makine and s.santral.makine.uniteler):
                raise SenaryoHatasi("İlk sürüm sabit düşü ve eş ünitelerle sınırlı")
    p = tuple(w / math.fsum(p) for w in p)
    if len(p) == 1 and not any(su):
        sonuc = planla_kaskat(k0)
        d = sonuc.gelir_tl
        return StokastikSonuc((sonuc,), d, d, d, time.monotonic() - bas_an, d, d, d)
    son_an = bas_an + sure_s
    modeller = [_model(k) for k in kaskatlar]
    rp = _coz(modeller, p, su, ilk_adim, son_an)
    if rp is None:
        raise PlanBulunamadi("Tüm senaryolarda ortak uygulanabilir ilk aşama bulunamadı.")
    x, rp_deger = rp
    # Hacim farkı amaçta: her politika için aynı sabit çıkarılır.
    sim = [_simule(m, v, su) for m, v in zip(modeller, x, strict=True)]
    gercek_rp = math.fsum(w * d for w, (_, d) in zip(p, sim, strict=True))
    ort = _model(_ortalama(kaskatlar, p))
    ev = _coz([ort], [1.0], su, ilk_adim, son_an)
    eev_deger = gercek_eev = None
    if ev is not None:
        sabit = ev[0][0][_prefix(ort, ilk_adim)].copy()
        # Tam sayıların çözücü yuvarlama payını sabit eşitliğe taşımayalım.
        tam = ort.tam_sayi[_prefix(ort, ilk_adim)] != 0
        sabit[tam] = np.rint(sabit[tam])
        eev = _coz(modeller, p, su, ilk_adim, son_an, sabit)
        if eev is not None:
            eev_deger = eev[1]
            gercek_eev = math.fsum(w * _simule(m, v, su)[1]
                                   for w, m, v in zip(p, modeller, eev[0], strict=True))
    ws_deger = gercek_ws = 0.0
    for w, m in zip(p, modeller, strict=True):
        ws = _coz([m], [1.0], su, ilk_adim, son_an)
        if ws is None:
            raise RuntimeError("Ortak plan varken tek senaryo çözülemedi.")
        ws_deger += w * ws[1]
        gercek_ws += w * _simule(m, ws[0][0], su)[1]
    tolerans = 1e-5 * max(1., abs(rp_deger), abs(ws_deger), abs(eev_deger or 0))
    if rp_deger > ws_deger + tolerans or (eev_deger is not None
                                           and eev_deger > rp_deger + tolerans):
        raise RuntimeError("Stokastik amaç sıralaması çözücü toleransı dışında.")
    return StokastikSonuc(tuple(s for s, _ in sim), rp_deger, eev_deger, ws_deger,
                           time.monotonic() - bas_an, gercek_rp, gercek_eev, gercek_ws)
