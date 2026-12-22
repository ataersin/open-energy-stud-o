"""Geliri en yüksek yapan üretim planını doğrusal programlama (HiGHS) ile bulur.

Kurallar: docs/kararlar/0001-hesap-kurallari.md
"""

from dataclasses import dataclass

import numpy as np
import scipy.sparse as sp
from scipy.optimize import linprog

from hesplan.fizik import guc_mw
from hesplan.senaryo import Senaryo
from hesplan.simulator import Sonuc, simule_et

# Bir amaç sabitlenip sonrakine geçilirken bırakılan göreli pay
ESITLIK_PAYI = 1e-9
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
        if self.son_hacim_eksik_hm3 > 1e-6:
            mesajlar.append(f"Son hacim hedefi {self.son_hacim_eksik_hm3:.4f} hm3 eksik kalıyor.")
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
    def __init__(self, tani: Tani):
        self.tani = tani
        super().__init__("Bu sınırlarla plan yapılamıyor. " + " ".join(tani.mesajlar))


def planla(senaryo: Senaryo) -> Sonuc:
    """En iyi planı bulur ve ayrı simülatörde doğrulayıp sonucunu verir."""
    n = senaryo.adim_sayisi
    model = _Model(senaryo)
    fiyat = np.array(senaryo.fiyat_tl_mwh)
    mw = guc_mw(1.0, senaryo.santral.net_dusu_m, senaryo.santral.verim)
    # Fiyat en büyük değere bölünür; TL büyüklüğü çözücünün toleransını etkilemesin.
    olcek = max(1.0, float(np.abs(fiyat).max()))

    maliyet = np.zeros((3, model.boyut))
    maliyet[0, model.turbin] = -fiyat / olcek
    maliyet[1, model.savak] = 1
    maliyet[2, model.hacim.stop - 1] = -1
    x = model.sirayla_coz(maliyet)
    if x is None:
        tani = tani_koy(senaryo)
        if not tani.mesajlar:
            raise RuntimeError("Çözücü plan bulamadı ama eksik bir sınır da saptanamadı")
        raise CozumYok(tani)

    sonuc = simule_et(senaryo, x[model.turbin], x[model.savak])
    if sonuc.ihlaller:
        raise RuntimeError(f"Plan simülatör denetiminden geçmedi: {sonuc.ihlaller[0]}")
    beklenen = float(fiyat @ x[:n]) * mw * senaryo.adim_saat
    if abs(sonuc.gelir_tl - beklenen) > 1e-6 * max(1.0, abs(beklenen)):
        raise RuntimeError(f"Gelir tutmuyor: plan {beklenen}, simülatör {sonuc.gelir_tl}")
    return sonuc


def tani_koy(senaryo: Senaryo) -> Tani:
    """Sınırları gevşetip en az ihlali bulur: önce son hacim, sonra can suyu ve savak."""
    model = _Model(senaryo, gevsek=True)
    maliyet = np.zeros((3, model.boyut))
    maliyet[0, model.can_eksik] = maliyet[0, model.savak_asim] = 1
    maliyet[1, model.son_eksik] = 1
    maliyet[2, model.en_buyuk_eksik] = 1
    x = model.sirayla_coz(maliyet)
    if x is None:
        raise RuntimeError("Tanı modeli çözülemedi")
    return Tani(
        can_suyu_eksik_m3s=tuple(x[model.can_eksik].tolist()),
        savak_asimi_m3s=tuple(x[model.savak_asim].tolist()),
        son_hacim_eksik_hm3=float(x[model.son_eksik]),
    )


class _Model:
    """Değişkenler: türbin debisi, savak debisi, hacim farkı; `gevsek` ise ayrıca eksikler.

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
        self.son_eksik, self.en_buyuk_eksik = 5 * n, 5 * n + 1
        self.boyut = 5 * n + 2 if gevsek else 3 * n

        birim = sp.eye_array(n, format="csr")
        sifir = sp.csr_array((n, n))
        fark = birim - sp.eye_array(n, k=-1, format="csr")  # V[t] - V[t-1]
        bosluk = [sp.csr_array((n, 2))]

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
            en_buyuk = sp.csr_array(np.column_stack([np.zeros(n), -np.ones(n)]))
            satirlar.append(sp.hstack([sifir, sifir, sifir, birim, sifir, en_buyuk]))
            sag.append(np.zeros(n))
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
            self.sinirlar += [(0, x) for x in can_suyu] + [(0, np.inf)] * (n + 2)
        else:
            self.sinirlar[-1] = (rez.son_min_hm3 - rez.baslangic_hm3, ust)

    def sirayla_coz(self, maliyetler: np.ndarray) -> np.ndarray | None:
        """Amaçları önem sırasıyla en küçükler. Çözüm yoksa None verir."""
        A_ub, b_ub, x = self.A_ub, self.b_ub, None
        for i, maliyet in enumerate(maliyetler):
            r = linprog(
                maliyet,
                A_ub=A_ub,
                b_ub=b_ub,
                A_eq=self.A_eq,
                b_eq=self.b_eq,
                bounds=self.sinirlar,
                method="highs",
                options=COZUCU_AYARLARI,
            )
            if r.status == 2 and i == 0:
                return None
            if r.status != 0:
                raise RuntimeError(f"Çözücü sonuç veremedi ({i + 1}. amaç): {r.message}")
            x = r.x
            satir = sp.csr_array(maliyet.reshape(1, -1))
            pay = ESITLIK_PAYI * max(1.0, abs(r.fun))
            A_ub = satir if A_ub is None else sp.vstack([A_ub, satir], format="csr")
            b_ub = np.append([] if b_ub is None else b_ub, r.fun + pay)
        return x
