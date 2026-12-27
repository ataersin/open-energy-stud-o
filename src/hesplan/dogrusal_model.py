"""Su dengesi ve sınırların doğrusal programlama (HiGHS) modeli.

Kurallar: docs/kararlar/0001-hesap-kurallari.md ve 0003-kaskat.md
"""

import time

import numpy as np
import scipy.sparse as sp

from hesplan import iptal
from hesplan.cozucu import linprog
from hesplan.denetim import SURE_BITTI, SureBitti
from hesplan.kaskat import Kaskat
from hesplan.senaryo import Senaryo

# Bir amaç sabitlenip sonrakine geçilirken bırakılan göreli pay. Küçük pay çözücünün kendi
# toleransına takılırsa sıradaki denenir; hiçbiri olmazsa önceki amacın planı geçerli kalır.
ESITLIK_PAYLARI = (1e-9, 1e-8, 1e-7)
COZUCU_AYARLARI = {"primal_feasibility_tolerance": 1e-9, "dual_feasibility_tolerance": 1e-9}


def _kaydir(dilim: slice, bas: int) -> slice:
    return slice(dilim.start + bas, dilim.stop + bas)


class _SantralModeli:
    """Tek santralin değişkenleri ve sınırları.

    Değişkenler: türbin debisi, savak debisi, hacim farkı; `gevsek` ise ayrıca eksikler.

    Hacim, başlangıç hacmine göre fark olarak tutulur. Mutlak hacimle kurulan model binlerce
    hm3'lük rezervuarda yuvarlama yüzünden çözülebilir planı reddedebiliyordu.
    """

    def __init__(self, senaryo: Senaryo, gevsek: bool = False):
        n = senaryo.adim_sayisi
        santral, rez = senaryo.santral, senaryo.rezervuar
        baypas = santral.can_suyu_yolu == "baypas"
        can_suyu = np.array(senaryo.can_suyu_m3s)
        c = senaryo.hm3_carpani

        self.turbin, self.savak, self.hacim = slice(0, n), slice(n, 2 * n), slice(2 * n, 3 * n)
        self.can_eksik, self.savak_asim = slice(3 * n, 4 * n), slice(4 * n, 5 * n)
        self.son_eksik, self.en_buyuk_eksik, self.en_buyuk_asim = 5 * n, 5 * n + 1, 5 * n + 2
        self.boyut = 5 * n + 3 if gevsek else 3 * n

        birim = sp.eye_array(n, format="csr")
        sifir = sp.csr_array((n, n))
        fark = birim - sp.eye_array(n, k=-1, format="csr")  # V[t] - V[t-1]
        bosluk = [sp.csr_array((n, 3))]

        # Su dengesi
        denge = [c * birim, c * birim, fark]
        if gevsek:
            denge += [-c * birim if baypas else sifir, sifir, *bosluk]
        self.A_eq = sp.hstack(denge, format="csr")
        self.b_eq = c * (np.array(senaryo.giris_m3s) - (can_suyu if baypas else 0))

        # A_ub x <= b_ub
        satirlar, sag = [], []
        if not baypas:
            satir = [-birim, -birim, sifir]
            if gevsek:
                satir += [-birim, sifir, *bosluk]
            satirlar.append(sp.hstack(satir))
            sag.append(-can_suyu)
        if gevsek:
            if santral.savak_maks_m3s is not None:
                satirlar.append(sp.hstack([sifir, birim, sifir, sifir, -birim, *bosluk]))
                sag.append(np.full(n, santral.savak_maks_m3s))
            en_buyuk = sp.csr_array(np.column_stack([np.zeros(n), -np.ones(n), np.zeros(n)]))
            satirlar.append(sp.hstack([sifir, sifir, sifir, birim, sifir, en_buyuk]))
            en_buyuk = sp.csr_array(np.column_stack([np.zeros((n, 2)), -np.ones(n)]))
            satirlar.append(sp.hstack([sifir, sifir, sifir, sifir, birim, en_buyuk]))
            sag += [np.zeros(n), np.zeros(n)]
            son = sp.lil_array((1, self.boyut))
            son[0, 3 * n - 1] = son[0, self.son_eksik] = -1
            satirlar.append(son)
            sag.append(np.array([rez.baslangic_hm3 - rez.son_min_hm3]))
        self.A_ub = sp.vstack(satirlar, format="csr") if satirlar else None
        self.b_ub = np.concatenate(sag) if satirlar else None

        savak_ust = np.inf if gevsek or santral.savak_maks_m3s is None else santral.savak_maks_m3s
        self.sinirlar = [(0, santral.turbin_maks_m3s)] * n + [(0, savak_ust)] * n
        alt, ust = rez.min_hm3 - rez.baslangic_hm3, rez.maks_hm3 - rez.baslangic_hm3
        self.sinirlar += [(alt, ust)] * n
        if gevsek:
            self.sinirlar += [(0, x) for x in can_suyu] + [(0, np.inf)] * (n + 3)
        else:
            self.sinirlar[-1] = (rez.son_min_hm3 - rez.baslangic_hm3, ust)


class _KaskatModeli:
    """Santral modellerini yan yana koyar ve üstten bırakılan suyu alttaki dengeye bağlar."""

    def __init__(self, kaskat: Kaskat, gevsek: bool = False):
        self.son_an = kaskat.plan_ayari[2] if kaskat.plan_ayari else np.inf
        self.bloklar = [_SantralModeli(s, gevsek) for s in kaskat.santraller]
        for blok, tavan in zip(self.bloklar, kaskat.turbin_tavani_m3s or (), strict=False):
            blok.sinirlar[blok.turbin] = [(0, x) for x in tavan]
        self.baslar = [i * self.bloklar[0].boyut for i in range(len(self.bloklar))]
        self.boyut = sum(b.boyut for b in self.bloklar)
        n = kaskat.santraller[0].adim_sayisi
        c = kaskat.santraller[0].hm3_carpani

        satirlar = [[None] * len(self.bloklar) for _ in self.bloklar]
        for i, blok in enumerate(self.bloklar):
            satirlar[i][i] = blok.A_eq
        for baglanti in kaskat.baglantilar:
            i, j = baglanti.ust, baglanti.alt
            ust, ust_blok, alt_blok = kaskat.santraller[i], self.bloklar[i], self.bloklar[j]
            gecmis = np.array(baglanti.gecmis_birakilan_m3s)
            gecikme = len(gecmis)
            baypas = ust.santral.can_suyu_yolu == "baypas"
            can_suyu = np.array(ust.can_suyu_m3s) if baypas else np.zeros(n)
            alt_blok.b_eq += c * np.concatenate([gecmis, can_suyu])[:n]
            bag = sp.lil_array((n, ust_blok.boyut))
            for t in range(gecikme, n):
                bag[t, ust_blok.turbin.start + t - gecikme] = -c
                bag[t, ust_blok.savak.start + t - gecikme] = -c
                if gevsek and baypas:  # bırakılamayan can suyu alta da ulaşmaz
                    bag[t, ust_blok.can_eksik.start + t - gecikme] = c
            satirlar[j][i] = bag
        self.A_eq = sp.block_array(satirlar, format="csr")
        self.b_eq = np.concatenate([b.b_eq for b in self.bloklar])
        dolgu = [sp.csr_array((0, b.boyut)) if b.A_ub is None else b.A_ub for b in self.bloklar]
        self.A_ub = sp.block_diag(dolgu, format="csr")
        self.b_ub = np.concatenate([[] if b.b_ub is None else b.b_ub for b in self.bloklar])
        self.sinirlar = [s for b in self.bloklar for s in b.sinirlar]

    def sirayla_coz(self, maliyetler: np.ndarray) -> np.ndarray | None:
        """Amaçları önem sırasıyla en küçükler. Çözüm yoksa None verir."""
        ilk = self._coz(maliyetler[0], self.A_ub, self.b_ub)
        if ilk.status == 2:
            return None
        if ilk.status != 0:
            raise RuntimeError(f"Çözücü sonuç veremedi: {ilk.message}")
        x, degerler = ilk.x, [ilk.fun]
        for i in range(1, len(maliyetler)):
            A_ub = sp.vstack([self.A_ub, sp.csr_array(maliyetler[:i])], format="csr")
            f = np.array(degerler)
            for pay in ESITLIK_PAYLARI:
                b_ub = np.concatenate([self.b_ub, f + pay * np.maximum(1, np.abs(f))])
                sonuc = self._coz(maliyetler[i], A_ub, b_ub)
                if sonuc.status == 0:
                    x = sonuc.x
                    break
            degerler.append(float(maliyetler[i] @ x))
        return x

    def _coz(self, maliyet, A_ub, b_ub):
        iptal.denetle()
        ayar = COZUCU_AYARLARI
        if self.son_an < np.inf:
            ayar = ayar | {"time_limit": self.son_an - time.monotonic()}
            if ayar["time_limit"] <= 0:
                raise SureBitti(SURE_BITTI)
        sonuc = linprog(
            maliyet,
            A_ub=A_ub,
            b_ub=b_ub,
            A_eq=self.A_eq,
            b_eq=self.b_eq,
            bounds=self.sinirlar,
            method="highs",
            options=ayar,
        )
        if sonuc.status == 1 and self.son_an < np.inf:
            raise SureBitti(SURE_BITTI)
        return sonuc
