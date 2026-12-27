"""Ünite aç kapa kararıyla en iyi plan: karma tam sayılı programlama (HiGHS).

Kurallar: docs/kararlar/0005-makine.md

Güç eğrisi, seçilmiş noktaların arasında doğrusal alınır. İç bükey olmayan eğri (düşük yükte verimin
hızla düştüğü yerler) parçalara bölünür; yoksa model, eğrinin üstünde olmayan bir gücü var sayardı. Önce hangi ünitenin ne zaman çalışacağı
bulunur, sonra bu karar sabitken debiler daha sık noktalarla yeniden hesaplanır.
"""

import time
from dataclasses import dataclass, replace
from datetime import timedelta
from functools import lru_cache

import numpy as np
import scipy.sparse as sp
from scipy.optimize import Bounds, LinearConstraint

from hesplan import iptal
from hesplan.cozucu import milp
from hesplan.denetim import SenaryoHatasi, SureBitti
from hesplan.dogrusal_model import _KaskatModeli, _kaydir
from hesplan.fizik import guc_mw
from hesplan.kaskat import Kaskat
from hesplan.makine import santral_gucu_mw
from hesplan.senaryo import Santral
from hesplan.uniteler import (
    DUSU_TOLERANSI_M,
    Unite,
    debileri_dagit,
    durum_uniteleri,
    dusu_penceresi,
    gruplar,
    guc_egrileri,
)

TEK_SEFERDE_ADIM = 240  # daha uzun dönem pencerelere bölünür
KURALLI_EN_COK_ADIM = 336  # ünite kuralları pencereye bölünmeden çözülür: 30 dakikayla 7 gün
PENCERE_ADIM, BINDIRME_ADIM = 120, 48
KABA_NOKTA, SIK_NOKTA = 17, 65
PARCA_PAYI = 1e-3  # bir parçada modelin gerçek gücü aşabileceği en büyük pay
GORELI_ARALIK = 1e-5  # en iyi çözümden kabul edilen göreli uzaklık; uzun dönemde 10 katı
SURE_SINIRI_S = 20


@dataclass(frozen=True)
class UnitePlani:
    turbin_m3s: list[np.ndarray]
    savak_m3s: list[np.ndarray]
    unite: list  # eş ünitede çalışan sayısı, farklı ünitelerde her ünitenin debisi; yoksa None
    ust_sinir_tl: float  # hiçbir plan bu gelirin üstüne çıkamaz
    sure_doldu: bool = False  # çözücü istenen aralığa süre sınırından önce inemedi


@dataclass(frozen=True)
class _Durum:
    """Bir pencerenin başında bir grup eş ünitenin durumu. Geçmiş, en eskiden yeniye adım adım."""

    unite: int
    acilan: tuple[int, ...]
    duran: tuple[int, ...]


def en_iyi_plan(
    kaskat: Kaskat, durum: list[list[_Durum]] | None = None, ayar: dict | None = None
) -> UnitePlani | None:
    """En yüksek geliri veren planı bulur. Sınırlar sağlanamıyorsa None verir.

    `durum`: ünitelerin son saatleri; yoksa baştaki ünitelerin uzun süredir çalıştığı kabul edilir.
    `ayar`: çözücünün süre ve hassasiyet ayarı."""
    n = kaskat.santraller[0].adim_sayisi
    kuralli = any(
        u.tek_izlenir
        for s in kaskat.santraller
        for u in (s.santral.makine and s.santral.makine.uniteler) or ()
    )
    if kuralli and n > KURALLI_EN_COK_ADIM:
        raise SenaryoHatasi(
            f"Ünite işletme kuralları en çok {KURALLI_EN_COK_ADIM} adımda uygulanır"
        )
    if n <= TEK_SEFERDE_ADIM or kuralli:
        durum = durum or [_ilk_durum(s.santral) for s in kaskat.santraller]
        cozum = _unite_sec(kaskat, durum, None, ayar)
        if cozum is None:
            return None
        secim, ust_sinir, sure_doldu = cozum.secim, cozum.ust_sinir_tl, cozum.sure_doldu
    else:
        zarf = _Model(kaskat, "zarf", 33 if n <= 2000 else 17)
        x = zarf.sirayla_coz(zarf.gelir_maliyeti()[None])
        if x is None:
            return None
        ust_sinir = -float(zarf.gelir_maliyeti() @ x) * zarf.olcek + zarf.egri_payi_tl()
        secim, sure_doldu = _pencerelerle_sec(
            kaskat, [x[_kaydir(b.hacim, bas)] for b, bas in zarf.yerler]
        )
    son = _Model(kaskat, secim, SIK_NOKTA if n <= TEK_SEFERDE_ADIM else 17)
    x = son.sirayla_coz(np.vstack([son.gelir_maliyeti(), *son.ikincil_maliyetler()]))
    if x is None:
        return None
    turbin = [x[_kaydir(b.turbin, bas)] for b, bas in son.yerler]
    return UnitePlani(
        turbin_m3s=turbin,
        savak_m3s=[x[_kaydir(b.savak, bas)] for b, bas in son.yerler],
        unite=[
            None
            if k is None
            else _unite_serisi(
                s,
                _sayilar(s.santral, *_egri_ayari(kaskat, i))[k],
                q,
                _adim_dususu(kaskat, i, x[_kaydir(son.yerler[i][0].hacim, son.yerler[i][1])]),
            )
            for i, (s, k, q) in enumerate(zip(kaskat.santraller, secim, turbin, strict=True))
        ],
        ust_sinir_tl=ust_sinir,
        sure_doldu=sure_doldu,
    )


def zarf_plani(kaskat: Kaskat) -> list[tuple[np.ndarray, np.ndarray]] | None:
    """Ünite aç kapa kararı olmadan hızlı plan: santral başına (türbin debisi m3/s, hacim hm3)."""
    model = _Model(kaskat, "zarf", KABA_NOKTA)
    # İkincil amaçlar gereksiz savağı önler; yoksa göl olduğundan boş görünür ve fiyat yanlış düzeltilir
    x = model.sirayla_coz(np.vstack([model.gelir_maliyeti(), *model.ikincil_maliyetler()]))
    if x is None:
        return None
    return [
        (
            np.maximum(0, x[_kaydir(b.turbin, bas)]),
            s.rezervuar.baslangic_hm3 + x[_kaydir(b.hacim, bas)],
        )
        for s, (b, bas) in zip(kaskat.santraller, model.yerler, strict=True)
    ]


def _unite_serisi(s, sayilar: np.ndarray, turbin: np.ndarray, brut: np.ndarray | None):
    if s.santral.makine.uniteler:
        return debileri_dagit(s.santral, sayilar.tolist(), turbin, brut, s.fiyat_tl_mwh)
    return sayilar[:, 0]


def _plan_dusu(kaskat: Kaskat, i: int) -> float | None:
    return kaskat.plan_dusu_m and kaskat.plan_dusu_m[i]


def _adim_dususu(kaskat: Kaskat, i: int, hacim_farki_hm3: np.ndarray) -> np.ndarray | None:
    """Her adımın brüt düşüsü, m: göl seviyesi düşüyü değiştiriyorsa planın kendi hacminden."""
    if not (kaskat.plan_egrisi and kaskat.plan_egrisi[i]):
        dusu = _plan_dusu(kaskat, i)
        return None if dusu is None else np.full(len(hacim_farki_hm3), dusu)
    hacim = kaskat.santraller[i].rezervuar.baslangic_hm3 + np.r_[0, hacim_farki_hm3]
    return np.interp((hacim[:-1] + hacim[1:]) / 2, *np.array(kaskat.plan_egrisi[i]).T)


def _egri_ayari(kaskat: Kaskat, i: int) -> tuple[float, float | None, bool]:
    """Güç eğrisinin payı, düşüsü ve en az güç eğrilerinin de gerekip gerekmediği.

    Fiyat eksiyken geçmesi zorunlu su en az güçle geçirilir; farklı ünitelerde bu, paylaşımı da
    değiştirir. En az güç eğrileri listenin sonuna eklendiğinden, eksi fiyat olmayan pencerenin
    parça numaraları bütün dönemde de aynı parçayı gösterir."""
    s = kaskat.santraller[i]
    eksi = min(s.fiyat_tl_mwh) < 0 or (
        kaskat.plan_fiyati is not None and min(kaskat.plan_fiyati[i]) < 0
    )
    farkli = bool(s.santral.makine and s.santral.makine.uniteler)
    return kaskat.egri_hatasi, _plan_dusu(kaskat, i) if farkli else None, eksi and farkli


def _bastaki_sayilar(santral: Santral) -> list[int]:
    """Dönem başında her eş ünite grubundan kaç ünitenin çalıştığı."""
    m = santral.makine
    if m is None:
        return []
    if m.uniteler:
        return [sum(m.uniteler[i].baslangicta_calisiyor for i in g) for g in gruplar(m.uniteler)]
    return [m.bastaki_unite]


def _ilk_durum(santral: Santral) -> list[_Durum]:
    """Dönem başı. Durumun ne zamandır sürdüğü yazılmışsa (`bastaki_sure_saat`) onu `_ac_kapa` sayar."""
    return [_Durum(k, (), ()) for k in _bastaki_sayilar(santral)]


@dataclass(frozen=True)
class _Grup:
    """Bir grup eş ünitenin sayısı, açma kapama giderleri ve en az süreleri."""

    adet: int
    en_az_calisma_saat: float
    en_az_durus_saat: float
    start_gideri_tl: float
    durdurma_gideri_tl: float
    kural: Unite | None = None  # tek izlenen ünitenin kendisi


def _grup_en_az(santral: Santral) -> np.ndarray:
    """Her gruptaki bir ünitenin en az debisi, m3/s."""
    m = santral.makine
    if m.uniteler:
        return np.array([m.uniteler[g[0]].debi_min_m3s for g in gruplar(m.uniteler)])
    return np.array([m.en_az_debi_orani * santral.turbin_maks_m3s / m.unite_sayisi])


def _unite_gruplari(makine) -> list[_Grup]:
    if not makine.uniteler:
        return [
            _Grup(
                makine.unite_sayisi,
                makine.en_az_calisma_saat,
                makine.en_az_durus_saat,
                makine.start_gideri_tl,
                0.0,
            )
        ]
    sonuc = []
    for g in gruplar(makine.uniteler):
        u = makine.uniteler[g[0]]
        sonuc.append(
            _Grup(
                len(g),
                u.en_az_calisma_saat,
                u.en_az_durus_saat,
                u.start_gideri_tl,
                u.durdurma_gideri_tl,
                u if u.tek_izlenir else None,
            )
        )
    return sonuc


def _pencerelerle_sec(
    kaskat: Kaskat, hedef_hacim: list[np.ndarray]
) -> tuple[list[np.ndarray | None], bool]:
    """Uzun dönemi sırayla çözer. Her pencerenin sonunda, ünite kararı olmadan çözülen bütün
    dönem planının hacmine (`hedef_hacim`, başlangıca göre fark) ulaşması istenir.
    İkinci değer: bir pencerede süre doldu mu."""
    n = kaskat.santraller[0].adim_sayisi
    basta = [_bastaki_sayilar(s.santral) for s in kaskat.santraller]
    unite = [np.zeros((n, len(b)), int) if b else None for b in basta]
    secim = [np.zeros(n, int) if b else None for b in basta]
    birakilan = [np.zeros(n) for _ in kaskat.santraller]
    ustu = list(kaskat.onceki_ustu_m3s or [None] * len(kaskat.santraller))
    hacim = [s.rezervuar.baslangic_hm3 for s in kaskat.santraller]
    sure_doldu = False
    for bas in range(0, n, PENCERE_ADIM):
        son = min(n, bas + PENCERE_ADIM + BINDIRME_ADIM)
        cekirdek = min(n, bas + PENCERE_ADIM)
        parcalar = []
        for i, s in enumerate(kaskat.santraller):
            rez = s.rezervuar
            v = min(rez.maks_hm3, max(rez.min_hm3, hacim[i]))
            parcalar.append(
                replace(
                    s,
                    giris_m3s=s.giris_m3s[bas:son],
                    can_suyu_m3s=s.can_suyu_m3s[bas:son],
                    fiyat_tl_mwh=s.fiyat_tl_mwh[bas:son],
                    rezervuar=replace(rez, baslangic_hm3=v, son_min_hm3=rez.min_hm3),
                )
            )
        baglantilar = []
        for b in kaskat.baglantilar:
            akan = np.concatenate([b.gecmis_birakilan_m3s, birakilan[b.ust][:bas]])
            gecikme = len(b.gecmis_birakilan_m3s)
            baglantilar.append(
                replace(b, gecmis_birakilan_m3s=tuple(akan[len(akan) - gecikme :].tolist()))
            )
        durum = []
        for ilk, u in zip(basta, unite, strict=True):
            durum.append([])
            for k, sayi in enumerate(ilk):
                gecmis = np.concatenate([[sayi], u[:bas, k]])
                fark = np.diff(gecmis)
                durum[-1].append(
                    _Durum(
                        int(gecmis[-1]),
                        tuple(np.maximum(0, fark).tolist()),
                        tuple(np.maximum(0, -fark).tolist()),
                    )
                )
        hedef = [
            s.rezervuar.baslangic_hm3 + float(h[son - 1])
            for s, h in zip(kaskat.santraller, hedef_hacim, strict=True)
        ]
        parca = Kaskat(
            kaskat.ad,
            tuple(parcalar),
            tuple(baglantilar),
            *(
                x and tuple(y[bas:son] for y in x)
                for x in (kaskat.plan_fiyati, kaskat.turbin_tavani_m3s)
            ),
            plan_dusu_m=kaskat.plan_dusu_m,
            plan_egrisi=kaskat.plan_egrisi,
            onceki_ustu_m3s=tuple(ustu),
            kollu=kaskat.kollu,
        )
        cozum = _unite_sec(parca, durum, hedef)
        if cozum is None:
            raise RuntimeError(f"{bas + 1}. adımdan başlayan pencerede plan bulunamadı")
        sure_doldu |= cozum.sure_doldu
        adet = cekirdek - bas
        for i, s in enumerate(kaskat.santraller):
            if unite[i] is not None:
                secim[i][bas:cekirdek] = cozum.secim[i][:adet]
                unite[i][bas:cekirdek] = _sayilar(s.santral, *_egri_ayari(kaskat, i))[
                    secim[i][bas:cekirdek]
                ]
                en_az = float(unite[i][cekirdek - 1] @ _grup_en_az(s.santral))
                ustu[i] = float(cozum.turbin_m3s[i][adet - 1]) - en_az
            baypas = s.santral.can_suyu_yolu == "baypas"
            can_suyu = np.array(s.can_suyu_m3s[bas:cekirdek]) if baypas else 0.0
            q = cozum.turbin_m3s[i][:adet] + cozum.savak_m3s[i][:adet]
            birakilan[i][bas:cekirdek] = np.maximum(0, q) + can_suyu
            hacim[i] = parcalar[i].rezervuar.baslangic_hm3 + float(cozum.hacim_farki[i][adet - 1])
    return secim, sure_doldu


@dataclass(frozen=True)
class _Secim:
    turbin_m3s: list[np.ndarray]
    savak_m3s: list[np.ndarray]
    secim: list[np.ndarray | None]  # her adımda eğri parçası; 0 ise bütün üniteler kapalı
    ust_sinir_tl: float
    hacim_farki: list[np.ndarray]
    sure_doldu: bool = False


def _unite_sec(
    kaskat: Kaskat, durum: list[list[_Durum]], hedef: list[float] | None, ek_ayar=None
) -> _Secim | None:
    model = _Model(kaskat, "secim", KABA_NOKTA, durum, hedef)
    alt, ust = np.array([(a, np.inf if u is None else u) for a, u in model.sinirlar]).T
    sinirlar = [LinearConstraint(model.A_eq, model.b_eq, model.b_eq)]
    if model.A_ub.shape[0]:
        sinirlar.append(LinearConstraint(model.A_ub, -np.inf, model.b_ub))
    ayar = {
        "mip_rel_gap": 5e-4 if hedef else GORELI_ARALIK * (1 if len(model.fiyat) <= 48 else 10),
        "time_limit": SURE_SINIRI_S / 2 if hedef else SURE_SINIRI_S,
    }
    son_an = np.inf
    if kaskat.plan_ayari and not hedef:
        ayar["mip_rel_gap"], ayar["time_limit"], son_an = kaskat.plan_ayari
    ayar |= ek_ayar or {}
    sinir, sonuc = ayar["time_limit"], None
    iptal.denetle()
    for on_cozum in (True, False):  # HiGHS ön çözümü bazı modellerde hata veriyor
        kalan = son_an - time.monotonic()
        if kalan <= 0:
            continue
        ayar["time_limit"] = min(sinir, kalan)
        sonuc = milp(
            model.gelir_maliyeti(),
            integrality=model.tam_sayi,
            bounds=Bounds(alt, ust),
            constraints=sinirlar,
            options=ayar | {"presolve": on_cozum},
        )
        if sonuc.status == 2:
            return None
        if sonuc.x is not None:
            break
    else:
        if (
            sonuc is None or sonuc.status == 1
        ):  # süre doldu; kuralların olanaksız olduğu kanıtlanmadı
            raise SureBitti(
                "Süre içinde plan bulunamadı. Daha uzun zaman adımıyla veya daha az kuralla yeniden deneyin"
            )
        raise RuntimeError(f"Çözücü plan bulamadı: {sonuc.message}")
    x = sonuc.x
    return _Secim(
        turbin_m3s=[x[_kaydir(b.turbin, bas)] for b, bas in model.yerler],
        savak_m3s=[x[_kaydir(b.savak, bas)] for b, bas in model.yerler],
        secim=model.secim_oku(x),
        ust_sinir_tl=-float(sonuc.mip_dual_bound) * model.olcek + model.egri_payi_tl(),
        hacim_farki=[x[_kaydir(b.hacim, bas)] for b, bas in model.yerler],
        sure_doldu=sonuc.status == 1,
    )


class _Model(_KaskatModeli):
    """Su dengesi modeline güç eğrisini ve ünite kararını ekler.

    `kip`: "secim" ise ünite sayısı karar değişkenidir, "zarf" ise ünite sınırları yok sayılıp
    gücün üst zarfı kullanılır, liste ise her adımın eğri parçası verilmiştir (0: kapalı).
    """

    def __init__(self, kaskat, kip, nokta_sayisi, durum=None, hedef=None):
        super().__init__(kaskat)
        self.yerler = list(zip(self.bloklar, self.baslar, strict=True))
        self.kaskat = kaskat
        n = kaskat.santraller[0].adim_sayisi
        self.fiyat = np.array(kaskat.santraller[0].fiyat_tl_mwh)
        fiyatlar = np.array(kaskat.plan_fiyati or [self.fiyat] * len(kaskat.santraller))
        self.adim_saat = kaskat.santraller[0].adim_saat
        self.mw = [
            guc_mw(1.0, s.santral.net_dusu_m, s.santral.satis_verimi) for s in kaskat.santraller
        ]
        self.olcek = max(1.0, float(np.abs(self.fiyat).max())) * max(self.mw) * self.adim_saat
        temel = self.boyut
        self._maliyet = [np.zeros(temel)]
        self._tam_sayi = [np.zeros(temel)]
        self._z = []
        self._egri_payi_mw = 0.0
        self._sutun = temel
        esit, esit_sag, kucuk, kucuk_sag = [], [], [], []  # satırlar: (satır, sütun, değer, adet)

        for i, (s, (blok, bas)) in enumerate(zip(kaskat.santraller, self.yerler, strict=True)):
            santral = s.santral
            if santral.makine is None:
                self._maliyet[0][_kaydir(blok.turbin, bas)] = (
                    -fiyatlar[i] * self.mw[i] * self.adim_saat / self.olcek
                )
                self._z.append(None)
                continue
            sayilar, tablolar, pay = _egriler(
                santral, nokta_sayisi, kip == "zarf", *_egri_ayari(kaskat, i)
            )
            self._egri_payi_mw += pay
            # Gruplar: bir adımda, bir ünite sayısı için eğri noktalarının ağırlıkları
            if kip == "zarf":
                adim, tablo_no = np.arange(n), np.zeros(n, int)
            elif kip == "secim":
                adim = np.repeat(np.arange(n), len(tablolar))
                tablo_no = np.tile(np.arange(len(tablolar)), n)
            else:
                adim = np.flatnonzero(kip[i])
                tablo_no = np.asarray(kip[i])[adim] - 1
            boylar = np.array([len(q) for q, _ in tablolar])
            grup = np.repeat(np.arange(len(adim)), boylar[tablo_no])
            q = np.concatenate([tablolar[k][0] for k in tablo_no]) if len(adim) else np.zeros(0)
            p = np.concatenate([tablolar[k][1] for k in tablo_no]) if len(adim) else np.zeros(0)
            agirlik = self._ekle(
                len(q), -fiyatlar[i][adim[grup]] * p * self.adim_saat / self.olcek, (0, 1)
            )
            t = np.arange(n)
            esit.append(
                (
                    np.concatenate([t, adim[grup]]),
                    np.concatenate([bas + blok.turbin.start + t, agirlik]),
                    np.concatenate([np.ones(n), -q]),
                    n,
                )
            )
            esit_sag.append(np.zeros(n))
            if kip != "zarf" and kaskat.plan_egrisi and kaskat.plan_egrisi[i]:
                noktalar = [
                    _hacim_penceresi(s, kaskat.plan_egrisi[i], sayi, q)
                    for sayi, (q, _) in zip(sayilar, tablolar, strict=True)
                ]
                self._dusu_siniri_ekle(
                    s,
                    kaskat.plan_egrisi[i],
                    bas + blok.hacim.start,
                    adim[grup],
                    agirlik,
                    noktalar,
                    tablo_no,
                    kucuk,
                    kucuk_sag,
                )
            if kaskat.satilan_mw is not None and i == 0:
                self._sapma_ekle(kaskat, adim[grup], agirlik, p, esit, esit_sag)
            if kip != "zarf" and santral.makine.rampa_m3s_saat is not None:
                en_az = sayilar @ _grup_en_az(santral)
                if kip == "secim":  # aday satırların ağırlıkları, seçilen durumda 1'e toplanır
                    ustu = q - en_az[tablo_no[grup]]
                else:
                    ustu = q - en_az[tablo_no][grup]
                self._rampa_ekle(kaskat, i, adim[grup], agirlik, ustu, kucuk, kucuk_sag, n)
            self._baslatma_suyu = []  # (adım, sütun, m3/s): açılışta savaktan geçecek su
            if kip not in ("secim", "zarf"):
                self._sabit_baslatma_suyu(kaskat, i, kip[i], bas + blok.savak.start)
            if kip != "secim":
                esit.append((grup, agirlik, np.ones(len(grup)), len(adim)))
                esit_sag.append(np.ones(len(adim)))
                self._z.append(None)
                continue
            self._unite_kararlari(
                santral.makine,
                sayilar,
                durum[i],
                grup,
                agirlik,
                esit,
                esit_sag,
                kucuk,
                kucuk_sag,
                n,
                s.baslangic,
            )
            if self._baslatma_suyu:
                satir, sutun, deger = map(np.concatenate, zip(*self._baslatma_suyu, strict=True))
                t = np.arange(n)
                kucuk.append(
                    (
                        np.r_[satir, t],
                        np.r_[sutun, bas + blok.savak.start + t],
                        np.r_[deger, -np.ones(n)],
                        n,
                    )
                )
                kucuk_sag.append(np.zeros(n))
        if hedef is not None:
            self._hedef_ekle(hedef, kucuk, kucuk_sag)

        self.boyut = self._sutun
        self.A_eq = self._birlestir(self.A_eq, esit)
        self.b_eq = np.concatenate([self.b_eq, *esit_sag])
        self.A_ub = self._birlestir(self.A_ub, kucuk)
        self.b_ub = np.concatenate([self.b_ub, *kucuk_sag])
        self.tam_sayi = np.concatenate(self._tam_sayi)
        self._gelir = np.concatenate(self._maliyet)

    def _sabit_baslatma_suyu(self, kaskat, i, secim, savak_bas) -> None:
        """Ünite kararı belliyken açılış suyu, savağın alt sınırıdır."""
        s = kaskat.santraller[i]
        sayilar = _sayilar(s.santral, *_egri_ayari(kaskat, i))[secim]
        basta = _bastaki_sayilar(s.santral)
        for k, g in enumerate(_unite_gruplari(s.santral.makine)):
            if g.kural is None or not g.kural.baslatma_su_m3:
                continue
            acilan = np.maximum(0, np.diff(np.r_[basta[k], sayilar[:, k]]))
            su = g.kural.baslatma_su_m3 / (3600 * self.adim_saat)
            for t in np.flatnonzero(acilan):
                alt, ust = self.sinirlar[savak_bas + t]
                self.sinirlar[savak_bas + t] = (alt + su, ust)

    def _rampa_ekle(self, kaskat, i, adim, agirlik, ustu, kucuk, kucuk_sag, n) -> None:
        """En az debilerin üstündeki su, bir adımda en çok rampa kadar artar veya azalır. Böylece açılan
        ünite en az debisine, duracak ünite en az debisinden sıfıra hemen geçebilir."""
        rampa = kaskat.santraller[i].santral.makine.rampa_m3s_saat * self.adim_saat
        serbest = rampa + 2 * kaskat.santraller[i].santral.turbin_maks_m3s  # ilk adım bağlanmaz
        basta = kaskat.onceki_ustu_m3s and kaskat.onceki_ustu_m3s[i]
        sonraki = adim < n - 1
        satir = np.concatenate([adim, adim[sonraki] + 1])
        sutun = np.concatenate([agirlik, agirlik[sonraki]])
        deger = np.concatenate([ustu, -ustu[sonraki]])
        for isaret in (1, -1):
            sag = np.full(n, float(rampa))
            sag[0] = serbest if basta is None else rampa + isaret * basta
            kucuk.append((satir, sutun, isaret * deger, n))
            kucuk_sag.append(sag)

    def _dusu_siniri_ekle(
        self, s, egri, hacim_bas, adim, agirlik, noktalar, tablo_no, kucuk, kucuk_sag
    ) -> None:
        """Adımın ortalama göl hacmi, çalışan ünitelerin düşü sınırlarının istediği aralıkta kalır.

        Ağırlıkların toplamı ünite çalışırken 1, dururken 0'dır; duran üniteler sınır koymaz."""
        if not len(agirlik):
            return
        rez, n = s.rezervuar, s.adim_sayisi
        en_az = np.concatenate([noktalar[k][0] for k in tablo_no])
        en_cok = np.concatenate([noktalar[k][1] for k in tablo_no])
        t = np.arange(n)
        satir = np.concatenate([t, t[1:], adim])
        sutun = np.concatenate([hacim_bas + t, hacim_bas + t[:-1], agirlik])
        # Satırlar metreye çevrilir: çözücünün toleransı dik eğride de düşü toleransının altında kalır
        v, h = np.array(egri).T
        carpan = max(1.0, float(np.max(np.diff(h) / np.diff(v), initial=0.0)))
        en_az, en_cok = carpan * (en_az - rez.min_hm3), carpan * (rez.maks_hm3 - en_cok)
        yarim = np.full(2 * n - 1, 0.5 * carpan)
        bas = rez.baslangic_hm3
        kucuk.append((satir, sutun, np.concatenate([-yarim, en_az]), n))
        kucuk_sag.append(np.full(n, carpan * (bas - rez.min_hm3)))
        kucuk.append((satir, sutun, np.concatenate([yarim, en_cok]), n))
        kucuk_sag.append(np.full(n, carpan * (rez.maks_hm3 - bas)))

    def _sapma_ekle(self, kaskat, adim, agirlik, p, esit, esit_sag) -> None:
        """Üretim - satılan = fazla - eksik. İkisi de fiyatın `sapma_orani` kadarına mal olur."""
        satilan = np.array(kaskat.satilan_mw, float)
        k = len(satilan)
        bedel = (
            np.asarray(kaskat.sapma_orani) * np.abs(self.fiyat[:k]) * self.adim_saat / self.olcek
        )
        fazla, eksik = self._ekle(k, bedel, (0, np.inf)), self._ekle(k, bedel, (0, np.inf))
        t, sec = np.arange(k), adim < k
        esit.append(
            (
                np.concatenate([adim[sec], t, t]),
                np.concatenate([agirlik[sec], fazla, eksik]),
                np.concatenate([p[sec], -np.ones(k), np.ones(k)]),
                k,
            )
        )
        esit_sag.append(satilan)

    def _ekle(self, adet, maliyet, sinir, tam_sayi=0) -> np.ndarray:
        sutunlar = np.arange(self._sutun, self._sutun + adet)
        self._sutun += adet
        self._maliyet.append(np.broadcast_to(np.asarray(maliyet, float), adet))
        self._tam_sayi.append(np.full(adet, tam_sayi))
        self.sinirlar += [sinir] * adet
        return sutunlar

    def _birlestir(self, taban, satirlar):
        parcalar = [
            sp.csr_array((taban.data, taban.indices, taban.indptr), (taban.shape[0], self.boyut))
        ]
        for r, c, v, adet in satirlar:
            parcalar.append(sp.csr_array((v, (r, c)), (adet, self.boyut)))
        return sp.vstack(parcalar, format="csr")

    def _unite_kararlari(
        self,
        makine,
        parca_sayilari,
        durum,
        grup,
        agirlik,
        esit,
        esit_sag,
        kucuk,
        kucuk_sag,
        n,
        baslangic,
    ) -> None:
        K = len(parca_sayilari)  # bütün çalışma durumlarındaki eğri parçaları
        z = self._ekle(n * K, 0, (0, 1), tam_sayi=1).reshape(n, K)
        self._z.append(z)
        satir_z = np.repeat(np.arange(n), K)
        # Eğri ağırlıkları, seçilen ünite sayısında 1'e toplanır
        z_duz = z.ravel()
        esit.append(
            (
                np.concatenate([grup, np.arange(n * K)]),
                np.concatenate([agirlik, z_duz]),
                np.concatenate([np.ones(len(grup)), -np.ones(n * K)]),
                n * K,
            )
        )
        esit_sag.append(np.zeros(n * K))
        kucuk.append((satir_z, z_duz, np.ones(n * K), n))
        kucuk_sag.append(np.ones(n))
        for g, d, sayilar in zip(_unite_gruplari(makine), durum, parca_sayilari.T, strict=True):
            self._ac_kapa(
                g,
                makine,
                np.tile(sayilar, n),
                d,
                z_duz,
                satir_z,
                esit,
                esit_sag,
                kucuk,
                kucuk_sag,
                n,
                baslangic,
            )

    def _ac_kapa(
        self,
        g,
        makine,
        sayilar,
        durum,
        z_duz,
        satir_z,
        esit,
        esit_sag,
        kucuk,
        kucuk_sag,
        n,
        baslangic,
    ) -> None:
        """Bir grup eş ünitenin açılıp durması ve en az süreleri."""
        N, t, bir = g.adet, np.arange(n), np.ones(n)
        ac = self._ekle(n, g.start_gideri_tl / self.olcek, (0, N))
        dur = self._ekle(n, g.durdurma_gideri_tl / self.olcek, (0, N))
        # Ünite sayısındaki değişim = açılan - duran
        sonraki = satir_z < n - 1
        esit.append(
            (
                np.concatenate([satir_z, satir_z[sonraki] + 1, t, t]),
                np.concatenate([z_duz, z_duz[sonraki], ac, dur]),
                np.concatenate([sayilar, -sayilar[sonraki], -bir, bir]),
                n,
            )
        )
        esit_sag.append(np.concatenate([[durum.unite], np.zeros(n - 1)]))
        # Son U adımda açılanlar hâlâ çalışıyor, son D adımda duranlar hâlâ duruyor olmalı
        for degisim, gecmis, saat, isaret, taban in (
            (ac, durum.acilan, g.en_az_calisma_saat, -1, 0),
            (dur, durum.duran, g.en_az_durus_saat, 1, N),
        ):
            pencere = makine.adim_sayisi(saat, self.adim_saat)
            kaydirma = np.arange(pencere)
            r = np.repeat(t, pencere)
            c = r - np.tile(kaydirma, n)
            icerde = c >= 0
            u = g.kural
            if u is not None and isaret < 0 and u.kapali_saatler:
                # Arıza en az çalışma süresini bitirir: öncesindeki açılış sonrasını bağlamaz
                kapali = np.array([u.kapali_mi(k, self.adim_saat) for k in range(n)])
                son_kapali = np.maximum.accumulate(np.where(kapali, t, -1))
                icerde &= c > son_kapali[r]
            onceki = np.array([*([0] * pencere), *gecmis], float)[-pencere:]
            kalan = np.array([onceki[k:].sum() for k in range(1, pencere)])[:n]
            sag = np.full(n, float(taban))
            sag[: len(kalan)] -= kalan
            if (
                u is not None
                and u.bastaki_sure_saat is not None
                and bool(durum.unite) == (isaret < 0)
            ):
                eksik = (saat - u.bastaki_sure_saat) / self.adim_saat
                bagli = t < int(np.ceil(eksik - 1e-9))
                if isaret < 0 and u.kapali_saatler:
                    bagli &= son_kapali < 0
                sag[bagli] -= 1
            kucuk.append(
                (
                    np.concatenate([r[icerde], satir_z]),
                    np.concatenate([degisim[c[icerde]], z_duz]),
                    np.concatenate([np.ones(int(icerde.sum())), isaret * sayilar]),
                    n,
                )
            )
            kucuk_sag.append(sag)

        if g.kural is not None:
            self._kural_ekle(
                g.kural, sayilar, durum, ac, dur, z_duz, satir_z, kucuk, kucuk_sag, baslangic
            )

    def _kural_ekle(
        self, u, sayilar, durum, ac, dur, z_duz, satir_z, kucuk, kucuk_sag, baslangic
    ) -> None:
        """Tek ünitenin en çok süreleri, günlük açılış sınırı, açılış suyu ve kapalı saatleri."""
        n, dt = len(ac), self.adim_saat
        kapali = np.array([u.kapali_mi(t, dt) for t in range(n)])
        for sutun in z_duz[(sayilar > 0) & kapali[satir_z]]:
            self.sinirlar[sutun] = (0, 0)
        gecen = u.bastaki_sure_saat or 0
        # Çalışıyorsa son R adımda açılmış, duruyorsa son D adımda durmuş olmalı
        for saat, degisim, basta, isaret, sabit in (
            (u.en_cok_calisma_saat, ac, bool(durum.unite), 1, 0),
            (u.en_cok_durus_saat, dur, not durum.unite, -1, -1),
        ):
            if saat is None:
                continue
            # Adımdan kısa süre 0 adımdır: ünite hiç çalışamaz (veya hiç duramaz)
            pencere = int(saat / dt + 1e-9)
            t = np.arange(n)
            if basta:
                t = t[t >= int(np.floor((saat - gecen) / dt + 1e-9))]
            if isaret < 0 and kapali.any():  # kapalı ünite açılamaz; süre kapanma bitince başlar
                uzak = [not kapali[max(0, k - pencere) : k + 1].any() for k in t]
                t = t[np.array(uzak, bool)]
            else:
                t = t[t >= pencere] if not basta else t
            if not len(t):
                continue
            yer = np.full(n, -1)
            yer[t] = np.arange(len(t))
            r = np.repeat(np.arange(len(t)), pencere)
            c = np.repeat(t, pencere) - np.tile(np.arange(pencere), len(t))
            r, c = r[c >= 0], c[c >= 0]
            sec = yer[satir_z] >= 0
            kucuk.append(
                (
                    np.r_[r, yer[satir_z][sec]],
                    np.r_[degisim[c], z_duz[sec]],
                    np.r_[-np.ones(len(r)), isaret * sayilar[sec]],
                    len(t),
                )
            )
            kucuk_sag.append(np.full(len(t), float(sabit)))
        if u.en_cok_baslatma is not None:
            gunler = [(baslangic + timedelta(hours=k * dt)).date() for k in range(n)]
            no = np.unique(np.array([g.toordinal() for g in gunler]), return_inverse=True)[1]
            kucuk.append((no, ac, np.ones(n), int(no.max()) + 1))
            kucuk_sag.append(np.full(int(no.max()) + 1, float(u.en_cok_baslatma)))
        if u.baslatma_su_m3:
            self._baslatma_suyu.append(
                (np.arange(n), ac, np.full(n, u.baslatma_su_m3 / (3600 * dt)))
            )

    def _yol_mw(self, i: int) -> float:
        """i. santralin gölündeki suyun, altındakilerle birlikte vereceği güç (m3/s başına MW)."""
        return sum(self.mw[j] for j in self.kaskat.su_yolu(i))

    def _hedef_ekle(self, hedef, kucuk, kucuk_sag) -> None:
        """Pencere sonu hacmi. Eksik kalan su, üreteceği enerjinin en yüksek fiyatından pahalıdır."""
        fiyat = max(1.0, float(np.abs(self.fiyat).max()))
        for i, (s, (blok, bas)) in enumerate(zip(self.kaskat.santraller, self.yerler, strict=True)):
            deger = 3 * fiyat * self._yol_mw(i) / 0.0036 / self.olcek  # TL/hm3
            eksik = self._ekle(1, deger, (0, np.inf))
            son = bas + blok.hacim.stop - 1
            kucuk.append((np.zeros(2, int), np.array([son, eksik[0]]), -np.ones(2), 1))
            kucuk_sag.append(np.array([s.rezervuar.baslangic_hm3 - hedef[i]]))

    def gelir_maliyeti(self) -> np.ndarray:
        """Start gideri düşülmüş gelirin eksisi, `olcek` TL biriminde."""
        return self._gelir

    def ikincil_maliyetler(self) -> tuple[np.ndarray, np.ndarray]:
        savak, enerji = np.zeros(self.boyut), np.zeros(self.boyut)
        for i, (blok, bas) in enumerate(self.yerler):
            savak[_kaydir(blok.savak, bas)] = 1
            enerji[bas + blok.hacim.stop - 1] = -self._yol_mw(i) / sum(self.mw)
        return savak, enerji

    def egri_payi_tl(self) -> float:
        """Eğri noktaları arasında gözden kaçabilecek en büyük gelir."""
        return self._egri_payi_mw * float(np.abs(self.fiyat).sum()) * self.adim_saat

    def secim_oku(self, x) -> list[np.ndarray | None]:
        return [
            None if z is None else np.rint(x[z] @ np.arange(1, z.shape[1] + 1)).astype(int)
            for z in self._z
        ]


@lru_cache(maxsize=64)
def _parcalar(
    santral: Santral, hata: float = PARCA_PAYI, brut: float | None = None, eksi_fiyat: bool = False
) -> list[tuple[tuple[int, ...], np.ndarray, np.ndarray]]:
    """(her gruptan çalışan sayısı, debi, güç): iç bükey sayılabilecek parçalara bölünmüş eğriler."""
    makine = santral.makine
    if makine.uniteler:
        egriler = guc_egrileri(santral, brut)
        if eksi_fiyat:
            egriler += guc_egrileri(santral, brut, en_az_guc=True)
        if makine.en_cok_unite:
            egriler = [e for e in egriler if sum(e[0]) <= makine.en_cok_unite]
        if not egriler:  # bakım, arıza veya düşü yüzünden hiçbiri çalışamaz: su yalnız savaklanır
            return [((0,) * len(gruplar(makine.uniteler)), np.zeros(1), np.zeros(1))]
    else:
        birim = santral.turbin_maks_m3s / makine.unite_sayisi
        egriler = []
        for m in range(1, makine.unite_sayisi + 1):
            q = np.linspace(m * birim * makine.en_az_debi_orani, m * birim, 401)
            egriler.append(((m,), q, np.array([santral_gucu_mw(santral, float(x), m) for x in q])))
    parcalar = []
    for m, q, p in egriler:
        bekleyen = [(0, len(q))]
        while bekleyen:
            a, b = bekleyen.pop()
            kabuk = _dis_kabuk(q[a:b], p[a:b])
            fazla = np.interp(q[a:b], q[a:b][kabuk], p[a:b][kabuk]) - p[a:b]
            k = a + int(np.argmax(fazla))
            if fazla[k - a] <= hata * p.max():
                parcalar.append((m, q[a:b], p[a:b]))
            else:
                bekleyen += [(k, b), (a, k + 1)]
    return parcalar


def _sayilar(santral: Santral, *egri_ayari) -> np.ndarray:
    """Eğri parçası numarasının (0: kapalı) her gruptan çalışan ünite sayısı."""
    parcalar = _parcalar(santral, *egri_ayari)
    return np.array([(0,) * len(parcalar[0][0]), *(m for m, _, _ in parcalar)])


@lru_cache(maxsize=64)
def _egriler(santral: Santral, nokta_sayisi: int, zarf: bool, *egri_ayari):
    """Parçaların ünite sayısı, seçilmiş (debi, güç) noktaları ve en büyük eksik (MW)."""
    parcalar = _parcalar(santral, *egri_ayari)
    if zarf:
        q = np.concatenate([[0.0], *(q for _, q, _ in parcalar)])
        p = np.concatenate([[0.0], *(p for _, _, p in parcalar)])
        sira = np.lexsort((p, q))
        q, p = q[sira], p[sira]
        secilen, pay = _nokta_sec(q, p, nokta_sayisi)
        alttan = _dis_kabuk(q, -p)  # eksi fiyatta güç küçük tutulmak istenir
        secilen = np.union1d(secilen, alttan)
        return np.zeros((1, 1), int), [(q[secilen], p[secilen])], pay
    tablolar, en_buyuk = [], 0.0
    for _, q, p in parcalar:
        secilen, pay = _nokta_sec(q, p, nokta_sayisi)
        tablolar.append((q[secilen], p[secilen]))
        en_buyuk = max(en_buyuk, pay)
    return _sayilar(santral, *egri_ayari)[1:], tablolar, en_buyuk


def _hacim_penceresi(s, egri, sayilar, debi) -> tuple[np.ndarray, np.ndarray]:
    """Bir çalışma durumunda, her debi için adımın ortalama göl hacminin izinli aralığı (hm3)."""
    santral, rez = s.santral, s.rezervuar
    alt, ust = dusu_penceresi(santral, durum_uniteleri(santral, tuple(sayilar)))
    v, h = np.array(egri).T
    v = np.clip(np.union1d(v, [rez.min_hm3, rez.maks_hm3]), rez.min_hm3, rez.maks_hm3)
    h = np.interp(v, *np.array(egri).T)
    kayip = np.array([santral.makine.dusu_kaybi(float(q), santral.turbin_maks_m3s) for q in debi])
    genislik = rez.maks_hm3 - rez.min_hm3 + 1.0
    # Sınırın kendisi izinlidir; toleransın yarısı düz eğride yuvarlama yüzünden uç kaybettirmez
    en_az, en_cok = alt + kayip - DUSU_TOLERANSI_M / 2, ust + kayip + DUSU_TOLERANSI_M / 2
    # Gölün hiç veremediği düşü, ulaşılamayan bir hacim ister
    return (
        np.where(
            en_az <= h[0],
            v[0],
            np.where(en_az > h[-1], v[-1] + genislik, np.interp(en_az, h, v)),
        ),
        np.where(
            en_cok >= h[-1],
            v[-1],
            np.where(en_cok < h[0], v[0] - genislik, np.interp(en_cok, h, v)),
        ),
    )


def _dis_kabuk(q, p) -> np.ndarray:
    """Noktaların üst dış bükey kabuğunun sıra numaraları."""
    kabuk = []
    for i in range(len(q)):
        if kabuk and q[i] == q[kabuk[-1]]:
            if p[i] <= p[kabuk[-1]]:
                continue
            kabuk.pop()
        while len(kabuk) > 1:
            a, b = kabuk[-2], kabuk[-1]
            if (p[b] - p[a]) * (q[i] - q[a]) > (p[i] - p[a]) * (q[b] - q[a]):
                break
            kabuk.pop()
        kabuk.append(i)
    return np.array(kabuk)


def _nokta_sec(q, p, adet) -> tuple[np.ndarray, float]:
    """Üst kabuktan, eğriden en çok ayrılan yeri ekleyerek `adet` nokta seçer."""
    kabuk = _dis_kabuk(q, p)
    hedef = np.interp(q, q[kabuk], p[kabuk])
    secilen = [kabuk[0], kabuk[-1]]
    while True:
        secilen.sort()
        eksik = hedef - np.interp(q, q[secilen], p[secilen])
        k = kabuk[int(np.argmax(eksik[kabuk]))]
        if len(secilen) >= adet or eksik[k] <= 1e-6 * max(p.max(), 1e-9):
            return np.array(secilen), max(0.0, float(eksik.max()))
        secilen.append(k)
