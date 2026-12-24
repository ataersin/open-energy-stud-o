"""Geliri en yüksek yapan üretim planını bulur (HiGHS) ve ayrı simülatörde doğrular.

Kurallar: docs/kararlar/0001-hesap-kurallari.md, 0003-kaskat.md ve 0005-makine.md
"""

from dataclasses import dataclass, replace

import numpy as np

from hesplan.degisken_dusu import planla_degisken
from hesplan.dogrusal_model import _KaskatModeli, _kaydir
from hesplan.fizik import guc_mw
from hesplan.kaskat import Kaskat, KaskatSonucu, simule_kaskat, yurut
from hesplan.senaryo import Senaryo
from hesplan.simulator import Sonuc
from hesplan.unite import en_iyi_plan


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


UNITE_MESAJI = (
    "Su yetiyor ama ünitelerin en az debisi, en az çalışma ve duruş süreleri sınırlara uymuyor. "
    "Bunları gevşetin, savak kapasitesini artırın veya dönem sonu hacmini düşürün."
)


class CozumYok(Exception):
    def __init__(self, tanilar: dict[str, Tani]):
        self.tanilar = tanilar
        coklu = len(tanilar) > 1
        mesajlar = [
            f"{ad}: {m}" if coklu else m for ad, tani in tanilar.items() for m in tani.mesajlar
        ]
        super().__init__("Bu sınırlarla plan yapılamıyor. " + " ".join(mesajlar or [UNITE_MESAJI]))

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
    if any(s.rezervuar.dusu_egrisi for s in kaskat.santraller):
        return planla_degisken(kaskat, planla_kaskat)
    if any(s.santral.makine for s in kaskat.santraller):
        return _planla_uniteli(kaskat)
    model = _KaskatModeli(kaskat)
    ilk = kaskat.santraller[0]
    fiyat = np.array(ilk.fiyat_tl_mwh)
    fiyatlar = np.array(kaskat.plan_fiyati or [fiyat] * len(kaskat.santraller))
    mw = [guc_mw(1.0, s.santral.net_dusu_m, s.santral.satis_verimi) for s in kaskat.santraller]
    # Fiyat ve güç katsayısı en büyük değere bölünür; TL büyüklüğü toleransı etkilemesin.
    olcek = max(1.0, float(np.abs(fiyat).max())) * max(mw)

    maliyet = np.zeros((3, model.boyut))
    for i, blok in enumerate(model.bloklar):
        bas = model.baslar[i]
        maliyet[0, _kaydir(blok.turbin, bas)] = -fiyatlar[i] * mw[i] / olcek
        maliyet[1, _kaydir(blok.savak, bas)] = 1
        # 1 hm3 suyun bu santralde ve altındakilerde üreteceği enerji
        maliyet[2, bas + blok.hacim.stop - 1] = -sum(mw[i:]) / sum(mw)
    x = model.sirayla_coz(maliyet)
    if x is None:
        hata = _cozum_yok(kaskat)
        if not any(t.mesajlar for t in hata.tanilar.values()):
            raise RuntimeError("Çözücü plan bulamadı ama eksik bir sınır da saptanamadı")
        raise hata

    planlar = [
        (x[_kaydir(b.turbin, bas)], x[_kaydir(b.savak, bas)])
        for b, bas in zip(model.bloklar, model.baslar, strict=True)
    ]
    sonuc = simule_kaskat(kaskat, planlar)
    _denetle(sonuc)
    beklenen = sum(float(fiyat @ q) * k for (q, _), k in zip(planlar, mw, strict=True))
    beklenen *= ilk.adim_saat
    if abs(sonuc.gelir_tl - beklenen) > 1e-6 * max(1.0, abs(beklenen)):
        raise RuntimeError(f"Gelir tutmuyor: plan {beklenen}, simülatör {sonuc.gelir_tl}")
    # Plan başka bir fiyatla (su değeri) seçildiyse bu fiyatın en iyisi olduğu söylenemez
    return replace(sonuc, en_iyi=kaskat.plan_fiyati is None)


def _planla_uniteli(kaskat: Kaskat) -> KaskatSonucu:
    """Makine tanımlı santraller: ünite aç kapa, verim eğrisi ve boru kaybıyla plan."""
    plan = en_iyi_plan(kaskat)
    if plan is None:
        raise _cozum_yok(kaskat)
    planlar = [
        (q, s) if u is None else (q, s, u)
        for q, s, u in zip(plan.turbin_m3s, plan.savak_m3s, plan.unite, strict=True)
    ]
    sonuc = simule_kaskat(_plan_dususuyle(kaskat), planlar)
    _denetle(sonuc)
    return replace(sonuc, ust_sinir_tl=max(plan.ust_sinir_tl, sonuc.gelir_tl))


def _plan_dususuyle(kaskat: Kaskat) -> Kaskat:
    """Güç eğrisi başka bir düşüde çizildiyse simülatör de planı o düşüyle denetler."""
    if kaskat.plan_dusu_m is None:
        return kaskat
    santraller = []
    for s, h in zip(kaskat.santraller, kaskat.plan_dusu_m, strict=True):
        rez = s.rezervuar
        if h is not None:
            rez = replace(rez, dusu_egrisi=((rez.min_hm3, h), (rez.maks_hm3 + 1, h)))
        santraller.append(replace(s, rezervuar=rez))
    return replace(kaskat, santraller=tuple(santraller))


def _denetle(sonuc: KaskatSonucu) -> None:
    for s in sonuc.santraller:
        if s.ihlaller:
            raise RuntimeError(f"Plan simülatör denetiminden geçmedi: {s.ihlaller[0]}")


def _cozum_yok(kaskat: Kaskat) -> CozumYok:
    adlar = [f"{i + 1}. {s.ad}" for i, s in enumerate(kaskat.santraller)]
    return CozumYok(dict(zip(adlar, tani_koy_kaskat(kaskat), strict=True)))


def planla_ayri_ayri(kaskat: Kaskat) -> KaskatSonucu:
    """Karşılaştırma: her santral, altındakini düşünmeden yalnız kendi gelirini en yüksek yapar."""

    def sec(i, senaryo):
        return planla(senaryo).plan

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
