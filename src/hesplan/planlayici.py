"""Geliri en yüksek yapan üretim planını doğrusal programlama (HiGHS) ile bulur.

Kurallar: docs/kararlar/0001-hesap-kurallari.md ve 0003-kaskat.md
"""

from dataclasses import dataclass

import numpy as np
import scipy.sparse as sp
from scipy.optimize import linprog

from hesplan.fizik import guc_mw
from hesplan.kaskat import Kaskat, KaskatSonucu, simule_kaskat, yurut
from hesplan.senaryo import Senaryo
from hesplan.simulator import Sonuc

# Bir amaç sabitlenip sonrakine geçilirken bırakılan göreli pay. Küçük pay çözücünün kendi
# toleransına takılırsa sıradaki denenir; hiçbiri olmazsa önceki amacın planı geçerli kalır.
ESITLIK_PAYLARI = (1e-9, 1e-8, 1e-7)
COZUCU_AYARLARI = {"primal_feasibility_tolerance": 1e-9, "dual_feasibility_tolerance": 1e-9}


@dataclass(frozen=True)
class Tani:
    """Sınırların hepsi birlikte sağlanamıyorsa en az eksik."""

    can_suyu_eksik_m3s: tuple[float, ...]
    savak_asimi_m3s: tuple[float, ...]
    son_hacim_eksik_hm3: float

    @property
    def mesajlar(self) -> list[str]:
        mesajlar = []
        eksik = self.son_hacim_eksik_hm3
        if eksik > 2e-9:
            miktar = f"{eksik:.4f} hm3" if eksik >= 1e-3 else f"{max(0.01, eksik * 1e6):.2f} m3"
            mesajlar.append(f"Son hacim hedefi {miktar} eksik kalıyor.")
        for ad, seri in (
            ("Can suyu", self.can_suyu_eksik_m3s),
            ("Savak kapasitesi", self.savak_asimi_m3s),
        ):
            adimlar = [i + 1 for i, x in enumerate(seri) if x > 1e-6]
            if adimlar:
                mesajlar.append(
                    f"{ad} {len(adimlar)} adımda yetmiyor (ilki {adimlar[0]}. adım), "
                    f"en büyük eksik {max(seri):.3f} m3/s."
                )
        return mesajlar


class CozumYok(Exception):
    def __init__(self, tanilar: dict[str, Tani]):
        self.tanilar = tanilar
        coklu = len(tanilar) > 1
        mesajlar = [
            f"{ad}: {m}" if coklu else m for ad, tani in tanilar.items() for m in tani.mesajlar
        ]
        super().__init__("Bu sınırlarla plan yapılamıyor. " + " ".join(mesajlar))

    @property
    def tani(self) -> Tani:
        """Tek santralli problemde kolay erişim."""
        (tani,) = self.tanilar.values()
        return tani


def planla(senaryo: Senaryo) -> Sonuc:
    """Tek santralin en iyi planını bulur ve ayrı simülatörde doğrular."""
    return planla_kaskat(Kaskat(senaryo.ad, (senaryo,))).santraller[0]


def planla_kaskat(kaskat: Kaskat) -> KaskatSonucu:
    """Bütün santrallerin ortak en iyi planını bulur ve ayrı simülatörde doğrular."""
    model = _KaskatModeli(kaskat)
    ilk = kaskat.santraller[0]
    fiyat = np.array(ilk.fiyat_tl_mwh)
    mw = [guc_mw(1.0, s.santral.net_dusu_m, s.santral.verim) for s in kaskat.santraller]
    # Fiyat ve güç katsayısı en büyük değere bölünür; TL büyüklüğü toleransı etkilemesin.
    olcek = max(1.0, float(np.abs(fiyat).max())) * max(mw)

    maliyet = np.zeros((3, model.boyut))
    for i, blok in enumerate(model.bloklar):
        bas = model.baslar[i]
        maliyet[0, _kaydir(blok.turbin, bas)] = -fiyat * mw[i] / olcek
        maliyet[1, _kaydir(blok.savak, bas)] = 1
        # 1 hm3 suyun bu santralde ve altındakilerde üreteceği enerji
        maliyet[2, bas + blok.hacim.stop - 1] = -sum(mw[i:]) / sum(mw)
    x = model.sirayla_coz(maliyet)
    if x is None:
        tanilar = tani_koy_kaskat(kaskat)
        if not any(t.mesajlar for t in tanilar):
            raise RuntimeError("Çözücü plan bulamadı ama eksik bir sınır da saptanamadı")
        raise CozumYok(
            {
                f"{i + 1}. {s.ad}": t
                for i, (s, t) in enumerate(zip(kaskat.santraller, tanilar, strict=True))
            }
        )

    planlar = [
        (x[_kaydir(b.turbin, bas)], x[_kaydir(b.savak, bas)])
        for b, bas in zip(model.bloklar, model.baslar, strict=True)
    ]
    sonuc = simule_kaskat(kaskat, planlar)
    for s in sonuc.santraller:
        if s.ihlaller:
            raise RuntimeError(f"Plan simülatör denetiminden geçmedi: {s.ihlaller[0]}")
    beklenen = sum(float(fiyat @ q) * k for (q, _), k in zip(planlar, mw, strict=True))
    beklenen *= ilk.adim_saat
    if abs(sonuc.gelir_tl - beklenen) > 1e-6 * max(1.0, abs(beklenen)):
        raise RuntimeError(f"Gelir tutmuyor: plan {beklenen}, simülatör {sonuc.gelir_tl}")
    return sonuc


def planla_ayri_ayri(kaskat: Kaskat) -> KaskatSonucu:
    """Karşılaştırma: her santral, altındakini düşünmeden yalnız kendi gelirini en yüksek yapar."""

    def sec(i, senaryo):
        plan = planla(senaryo)
        return plan.turbin_m3s, plan.savak_m3s

    return yurut(kaskat, sec)


def tani_koy(senaryo: Senaryo) -> Tani:
    return tani_koy_kaskat(Kaskat(senaryo.ad, (senaryo,)))[0]


def tani_koy_kaskat(kaskat: Kaskat) -> list[Tani]:
    """Sınırları gevşetip en az ihlali bulur: önce son hacim, sonra can suyu ve savak."""
    model = _KaskatModeli(kaskat, gevsek=True)
    maliyet = np.zeros((3, model.boyut))
    for blok, bas in zip(model.bloklar, model.baslar, strict=True):
        maliyet[0, _kaydir(blok.can_eksik, bas)] = maliyet[0, _kaydir(blok.savak_asim, bas)] = 1
        maliyet[1, bas + blok.son_eksik] = 1
        maliyet[2, bas + blok.en_buyuk_eksik] = maliyet[2, bas + blok.en_buyuk_asim] = 1
    x = model.sirayla_coz(maliyet)
    if x is None:
        raise RuntimeError("Tanı modeli çözülemedi")
    return [
        Tani(
            can_suyu_eksik_m3s=tuple(x[_kaydir(b.can_eksik, bas)].tolist()),
            savak_asimi_m3s=tuple(x[_kaydir(b.savak_asim, bas)].tolist()),
            son_hacim_eksik_hm3=float(x[bas + b.son_eksik]),
        )
        for b, bas in zip(model.bloklar, model.baslar, strict=True)
    ]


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
        self.bloklar = [_SantralModeli(s, gevsek) for s in kaskat.santraller]
        self.baslar = [i * self.bloklar[0].boyut for i in range(len(self.bloklar))]
        self.boyut = sum(b.boyut for b in self.bloklar)
        n = kaskat.santraller[0].adim_sayisi
        c = kaskat.santraller[0].hm3_carpani

        satirlar = [[None] * len(self.bloklar) for _ in self.bloklar]
        for i, blok in enumerate(self.bloklar):
            satirlar[i][i] = blok.A_eq
        for i, baglanti in enumerate(kaskat.baglantilar):
            ust, ust_blok, alt_blok = kaskat.santraller[i], self.bloklar[i], self.bloklar[i + 1]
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
            satirlar[i + 1][i] = bag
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
        return linprog(
            maliyet,
            A_ub=A_ub,
            b_ub=b_ub,
            A_eq=self.A_eq,
            b_eq=self.b_eq,
            bounds=self.sinirlar,
            method="highs",
            options=COZUCU_AYARLARI,
        )
