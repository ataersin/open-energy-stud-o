"""Aynı havzadaki santraller: dosya okuma ve simülasyon.

Kurallar: docs/kararlar/0003-kaskat.md ve 0039-havza-agi.md
"""

import json
import math
from dataclasses import dataclass, replace
from pathlib import Path

from hesplan.senaryo import Senaryo, SenaryoHatasi, _alanlar, _sayi, senaryo_oku
from hesplan.simulator import Sonuc, duz_plan, simule_et

GECMIS = {"gecmis_birakilan_m3s"}


@dataclass(frozen=True)
class Baglanti:
    """Bir santralden altındakine giden su yolu. Bırakılan bütün su bu yoldan gider."""

    ulasim_saat: float
    gecmis_birakilan_m3s: tuple[float, ...]  # en eskiden yeniye, gecikme adımı kadar
    # Santrallerin listedeki sırası. İkisi de boşsa bağlantı kendi sırasındakini hemen altındakine bağlar.
    ust: int | None = None
    alt: int | None = None


@dataclass(frozen=True)
class Kaskat:
    ad: str
    santraller: tuple[Senaryo, ...]  # bağlantılarda yer yazılmadıysa yukarıdan aşağıya
    baglantilar: tuple[Baglanti, ...] = ()
    # Yalnız planlayıcının iç turları için, santral başına: suyun değeri düşülmüş fiyat ve türbin tavanı
    plan_fiyati: tuple[tuple[float, ...], ...] | None = None
    turbin_tavani_m3s: tuple[tuple[float, ...], ...] | None = None
    # Farklı ünitelerde güç eğrisinin çizildiği düşü (m, boru kaybından önce); None: anma düşüsü
    plan_dusu_m: tuple[float | None, ...] | None = None
    # O santralin düşü eğrisi: ünitelerin düşü sınırları her adımda göl hacmiyle denetlenir
    plan_egrisi: tuple[tuple | None, ...] | None = None
    # Gün içi plan: ilk adımlarda satılmış güç (MW) ve ondan sapmanın fiyata oranla cezası
    satilan_mw: tuple[float, ...] | None = None
    sapma_orani: float | tuple[float, ...] = 0.0  # tek değer veya her satılan adım için
    # Rampa sınırı için, dönemden önceki son adımda en az debilerin üstünde akan su (Makine.en_az_ustu)
    onceki_ustu_m3s: tuple[float | None, ...] | None = None
    # Ünite kararında kabul edilen göreli uzaklık, bir çözümün süre sınırı (s) ve bütün çözümlerin
    # bitmesi gereken an (time.monotonic); None: çözücünün kendi ayarı
    plan_ayari: tuple[float, float, float] | None = None
    egri_hatasi: float = 1e-3  # planın güç eğrisini en çok ne kadar yüksek sanabileceği, orana göre

    kollu: bool = False  # bağlantısı yazılmayan santral suyunu modelin dışına bırakır

    def __post_init__(self):
        if not self.santraller:
            raise SenaryoHatasi("Modelde en az bir santral olmalı")
        if not self.kollu and not (
            self.baglantilar and all(b.ust is not None for b in self.baglantilar)
        ):
            if len(self.baglantilar) != len(self.santraller) - 1:
                raise SenaryoHatasi("Kaskatta her ardışık iki santral için bir bağlantı olmalı")
            sirali = (
                replace(b, ust=i, alt=i + 1) if b.ust is None else b
                for i, b in enumerate(self.baglantilar)
            )
            object.__setattr__(self, "baglantilar", tuple(sirali))
        su_yolu_sirasi([s.ad for s in self.santraller], [(b.ust, b.alt) for b in self.baglantilar])
        ilk = self.santraller[0]
        for s in self.santraller[1:]:
            for ad in ("baslangic", "adim_saat", "adim_sayisi", "fiyat_tl_mwh"):
                if getattr(s, ad) != getattr(ilk, ad):
                    raise SenaryoHatasi(f"{s.ad!r} ile {ilk.ad!r} senaryolarında {ad} aynı olmalı")
        for b in self.baglantilar:
            s = self.santraller[b.alt]
            adim = b.ulasim_saat / ilk.adim_saat
            if adim < 0 or not math.isclose(adim, round(adim), abs_tol=1e-9):
                raise SenaryoHatasi(
                    f"{s.ad!r}: ulasim_saat, adım süresinin ({ilk.adim_saat:g} saat) katı olmalı"
                )
            if len(b.gecmis_birakilan_m3s) != round(adim):
                raise SenaryoHatasi(
                    f"{s.ad!r}: gecmis_birakilan_m3s {round(adim)} adım içermeli, "
                    f"bulunan {len(b.gecmis_birakilan_m3s)}"
                )
            for x in b.gecmis_birakilan_m3s:
                _sayi("gecmis_birakilan_m3s", x)
                if x < 0:
                    raise SenaryoHatasi(f"gecmis_birakilan_m3s negatif olamaz: {x}")

    @property
    def sira(self) -> list[int]:
        """Santraller, suyu önce bırakandan sonra bırakana."""
        return su_yolu_sirasi(
            [s.ad for s in self.santraller], [(b.ust, b.alt) for b in self.baglantilar]
        )

    def alttaki(self, i: int) -> int | None:
        return next((b.alt for b in self.baglantilar if b.ust == i), None)

    def su_yolu(self, i: int) -> list[int]:
        """i. santral ve bıraktığı suyun sırayla geçeceği santraller."""
        yol = [i]
        while (sonraki := self.alttaki(yol[-1])) is not None:
            yol.append(sonraki)
        return yol


def su_yolu_sirasi(adlar: list[str], baglar: list[tuple[int, int]]) -> list[int]:
    """Bağlantıları denetler ve santralleri yukarıdan aşağıya dizer. Desteklenmeyen ağ açık
    hatayla döner: suyun iki yere ayrılması ve kendi üstüne dönen yol çözülmez."""
    alt: dict[int, int] = {}
    for u, a in baglar:
        if not (isinstance(u, int) and isinstance(a, int)) or not (
            0 <= u < len(adlar) and 0 <= a < len(adlar)
        ):
            raise SenaryoHatasi("Bağlantının iki ucunda da modeldeki bir santral olmalı")
        if u == a:
            raise SenaryoHatasi(f"{adlar[u]!r} kendisine bağlanamaz")
        if u in alt:
            raise SenaryoHatasi(
                f"{adlar[u]!r} suyunu tek bir santrale bırakabilir; suyun iki kola ayrılması desteklenmiyor"
            )
        alt[u] = a
    kalan = [sum(a == i for a in alt.values()) for i in range(len(adlar))]
    hazir, sira = [i for i, k in enumerate(kalan) if not k], []
    while hazir:
        i = hazir.pop(0)
        sira.append(i)
        if i in alt:
            kalan[alt[i]] -= 1
            if not kalan[alt[i]]:
                hazir.append(alt[i])
    if len(sira) < len(adlar):
        dongu = [adlar[i] for i, k in enumerate(kalan) if k]
        raise SenaryoHatasi(f"Su kendi üstüne dönüyor: {', '.join(dongu)}. Bağlantıyı kaldırın")
    return sira


@dataclass(frozen=True)
class KaskatSonucu:
    santraller: tuple[Sonuc, ...]
    ustten_gelen_m3s: tuple[tuple[float, ...], ...]  # her santral için; en üstte sıfır
    yolda_ilk_hm3: tuple[float, ...]  # her bağlantı için
    yolda_son_hm3: tuple[float, ...]
    hacim_artigi_m3: float  # bütün sistem
    sabit_dusu_plani_tl: float | None = None  # düşü sabit sanılarak yapılan planın gerçek geliri
    en_iyi: bool = False  # doğrusal modelde en yüksek gelir olduğunu çözücü kanıtladı
    ust_sinir_tl: float | None = None  # ünite kararlı planda hiçbir planın aşamayacağı gelir
    sure_doldu: bool = (
        False  # ünite kararı süre sınırında durdu; plan kurallara uyar ama yaklaşıktır
    )

    @property
    def gelir_tl(self) -> float:
        return math.fsum(s.gelir_tl for s in self.santraller)

    @property
    def enerji_mwh(self) -> float:
        return math.fsum(s.enerji_mwh for s in self.santraller)

    @property
    def ihlal_var(self) -> bool:
        return any(s.ihlaller for s in self.santraller)


def kaskat_oku(yol: str | Path) -> Kaskat:
    yol = Path(yol)
    try:
        veri = json.loads(yol.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise SenaryoHatasi(f"Kaskat dosyası bulunamadı: {yol}") from None
    except (json.JSONDecodeError, UnicodeDecodeError) as hata:
        raise SenaryoHatasi(f"{yol.name} geçerli bir JSON değil: {hata}") from None
    _alanlar(veri, "kaskat", {"ad", "santraller"})
    if not isinstance(veri["ad"], str):
        raise SenaryoHatasi("ad metin olmalı")
    if not isinstance(veri["santraller"], list) or not veri["santraller"]:
        raise SenaryoHatasi("santraller yukarıdan aşağıya bir liste olmalı")
    senaryolar, baglantilar = [], []
    for i, s in enumerate(veri["santraller"]):
        yer = f"{i + 1}. santral"
        _alanlar(
            s, yer, {"senaryo_dosyasi"} | ({"ulasim_saat"} if i else set()), GECMIS if i else set()
        )
        if not isinstance(s["senaryo_dosyasi"], str):
            raise SenaryoHatasi(f"{yer}: senaryo_dosyasi metin olmalı")
        senaryo = senaryo_oku(yol.parent / s["senaryo_dosyasi"])
        senaryolar.append(senaryo)
        if i:
            gecmis = s.get("gecmis_birakilan_m3s")
            baglantilar.append(baglanti_kur(s["ulasim_saat"], gecmis, senaryo.adim_saat, yer))
    return Kaskat(veri["ad"], tuple(senaryolar), tuple(baglantilar))


def baglanti_kur(ulasim_saat, gecmis, adim_saat: float, yer: str) -> Baglanti:
    """`gecmis`: tek sayı, gecikme adımı kadar sayı içeren liste veya gecikme yoksa None."""
    _sayi("ulasim_saat", ulasim_saat)
    adim = max(0, round(ulasim_saat / adim_saat))
    if gecmis is None:
        if adim:
            raise SenaryoHatasi(
                f"{yer}: gecmis_birakilan_m3s yazılmalı. Dönem başlamadan önceki "
                f"{ulasim_saat:g} saatte üst santralin bıraktığı debidir"
            )
        gecmis = []
    gecmis = tuple(gecmis) if isinstance(gecmis, list) else (gecmis,) * adim
    return Baglanti(ulasim_saat, gecmis)


def simule_kaskat(kaskat: Kaskat, planlar) -> KaskatSonucu:
    """Planları yukarıdan aşağıya uygular. `planlar`: her santral için (türbin, savak) debileri."""
    return yurut(kaskat, lambda i, senaryo: planlar[i])


def duz_isletme_kaskat(kaskat: Kaskat) -> KaskatSonucu:
    """Karşılaştırma: her santral kendisine ulaşan suyu bekletmeden türbinler."""
    return yurut(kaskat, lambda i, senaryo: duz_plan(senaryo))


def yurut(kaskat: Kaskat, plan_sec) -> KaskatSonucu:
    """Suyu yukarıdan aşağıya izler. `plan_sec(i, senaryo)`, üstten gelen suyu içeren senaryoya
    bakarak o santralin (türbin, savak) planını verir."""
    n = kaskat.santraller[0].adim_sayisi
    carpan = kaskat.santraller[0].hm3_carpani
    adet = len(kaskat.santraller)
    gelenler, sonuclar = [(0.0,) * n] * adet, [None] * adet
    yolda_ilk, yolda_son = {}, {}
    alttaki = {b.ust: b for b in kaskat.baglantilar}
    for i in kaskat.sira:
        santral, gelen = kaskat.santraller[i], gelenler[i]
        senaryo = replace(
            santral, giris_m3s=tuple(a + b for a, b in zip(santral.giris_m3s, gelen, strict=True))
        )
        sonuc = simule_et(senaryo, *plan_sec(i, senaryo))
        sonuclar[i] = sonuc
        if b := alttaki.get(i):
            gecmis = b.gecmis_birakilan_m3s
            akan = gecmis + birakilan(santral, sonuc)
            gelenler[b.alt] = tuple(x + y for x, y in zip(gelenler[b.alt], akan[:n], strict=True))
            yolda_ilk[i] = math.fsum(gecmis) * carpan
            yolda_son[i] = math.fsum(akan[n:]) * carpan

    # Sistem dengesi: rezervuarlar ve yoldaki su birlikte
    giren = math.fsum(q for s in kaskat.santraller for q in s.giris_m3s) * carpan
    sonlar = [i for i in range(adet) if i not in alttaki]  # suyu modelin dışına bırakanlar
    cikan = (
        math.fsum(q for i in sonlar for q in birakilan(kaskat.santraller[i], sonuclar[i])) * carpan
    )
    ilk = math.fsum([s.rezervuar.baslangic_hm3 for s in kaskat.santraller] + [*yolda_ilk.values()])
    son = math.fsum([s.son_hacim_hm3 for s in sonuclar] + [*yolda_son.values()])
    return KaskatSonucu(
        santraller=tuple(sonuclar),
        ustten_gelen_m3s=tuple(gelenler),
        yolda_ilk_hm3=tuple(yolda_ilk[b.ust] for b in kaskat.baglantilar),
        yolda_son_hm3=tuple(yolda_son[b.ust] for b in kaskat.baglantilar),
        hacim_artigi_m3=(son - ilk - (giren - cikan)) * 1e6,
    )


def birakilan(senaryo: Senaryo, sonuc: Sonuc) -> tuple[float, ...]:
    """Santralin aşağıya verdiği toplam debi (m3/s)."""
    baypas = senaryo.santral.can_suyu_yolu == "baypas"
    return tuple(
        q + s + (c if baypas else 0.0)
        for q, s, c in zip(sonuc.turbin_m3s, sonuc.savak_m3s, senaryo.can_suyu_m3s, strict=True)
    )
