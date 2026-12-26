"""Birbirinden farklı üniteler: tanım, güç ve toplam debinin çalışan ünitelere paylaşımı.

Kurallar ve varsayımlar: docs/kararlar/0033-farkli-uniteler.md
"""

import math
from collections import Counter
from dataclasses import dataclass, fields, replace
from functools import lru_cache
from itertools import combinations, pairwise, product

import numpy as np

from hesplan.denetim import SenaryoHatasi, _alanlar, _sayi
from hesplan.fizik import guc_mw
from hesplan.verim import TIPLER, egri_denetle, goreli_verim

DURUMLAR = {"hazir": "Çalışabilir", "bakim": "Bakımda", "ariza": "Arızalı"}
EN_COK_DURUM = 64  # birlikte çalışma seçeneği (eş üniteler tek sayılır)
DEBI_PAYI = 1e-6  # m3/s; çözücünün yuvarlama payı
DUSU_TOLERANSI_M = 1e-4  # 0,1 mm: göl hacminin çözücü yuvarlaması düşü sınırında ihlal sayılmaz
_EGRI_NOKTASI = 4001
_ADAY = 65
_KAFES = 40


@dataclass(frozen=True)
class PerformansTablosu:
    """Türbin verimi: satırlar düşüye (m), sütunlar debiye (m3/s) göre."""

    debi_m3s: tuple[float, ...]
    dusu_m: tuple[float, ...]
    verim: tuple[tuple[float, ...], ...]

    def __post_init__(self):
        for ad in ("debi_m3s", "dusu_m"):
            seri = getattr(self, ad)
            if not isinstance(seri, (list, tuple)) or len(seri) < 2:
                raise SenaryoHatasi(f"Performans tablosunda {ad} en az iki değer içermeli")
            for x in seri:
                _sayi(ad, x)
            if seri[0] <= 0 or any(b <= a for a, b in pairwise(seri)):
                raise SenaryoHatasi(f"Performans tablosunda {ad} pozitif ve artan sırada olmalı")
            object.__setattr__(self, ad, tuple(map(float, seri)))
        if not isinstance(self.verim, (list, tuple)) or len(self.verim) != len(self.dusu_m):
            raise SenaryoHatasi("Performans tablosunda her düşü için bir verim satırı olmalı")
        satirlar = []
        for satir in self.verim:
            if not isinstance(satir, (list, tuple)) or len(satir) != len(self.debi_m3s):
                raise SenaryoHatasi("Performans tablosunda her debi için bir verim olmalı")
            for x in satir:
                _sayi("verim", x)
                if not 0 < x <= 1:
                    raise SenaryoHatasi(f"Tablodaki verim 0 ile 1 arasında olmalı: {x}")
            satirlar.append(tuple(map(float, satir)))
        object.__setattr__(self, "verim", tuple(satirlar))

    def oku(self, debi, dusu):
        """Dört komşu nokta arasında doğrusal. Tablonun dışında en yakın kenarın değeri."""
        x, y, z = np.array(self.debi_m3s), np.array(self.dusu_m), np.array(self.verim)
        q, h = np.clip(debi, x[0], x[-1]), np.clip(dusu, y[0], y[-1])
        i = np.clip(np.searchsorted(x, q, "right") - 1, 0, len(x) - 2)
        j = np.clip(np.searchsorted(y, h, "right") - 1, 0, len(y) - 2)
        a, b = (q - x[i]) / (x[i + 1] - x[i]), (h - y[j]) / (y[j + 1] - y[j])
        return (1 - b) * ((1 - a) * z[j, i] + a * z[j, i + 1]) + b * (
            (1 - a) * z[j + 1, i] + a * z[j + 1, i + 1]
        )


@dataclass(frozen=True)
class Unite:
    """Tek ünite. Debiler m3/s, düşüler boru kaybından sonraki net düşüdür (m)."""

    kimlik: str
    debi_maks_m3s: float
    verim: float | None = None  # türbinin en yüksek verimi; performans tablosu varsa yazılmaz
    turbin_tipi: str = "francis"
    debi_min_m3s: float | None = None  # yoksa türbin tipinin en az yükü
    dusu_min_m: float | None = None
    dusu_maks_m: float | None = None
    etiket_mw: float | None = None  # jeneratör çıkışı; yoksa anma düşüsünde ulaşılan en büyük güç
    jenerator_verimi: float = 1.0  # `verim` jeneratörü de kapsıyorsa 1
    iletim_kaybi_orani: float | None = None  # yoksa santralin değeri
    durum: str = "hazir"
    yasak_bolgeler: tuple[tuple[float, float], ...] = ()  # sürekli çalışılmayan debiler, m3/s
    en_az_calisma_saat: float = 3
    en_az_durus_saat: float = 1
    start_gideri_tl: float = 0
    durdurma_gideri_tl: float = 0
    baslangicta_calisiyor: bool = False
    # İşletme kuralları (docs/kararlar/0057); boş olan kural uygulanmaz
    isletme_maks_m3s: float | None = None  # bu debinin üstüne çıkılmaz; verim eğrisi değişmez
    en_cok_calisma_saat: float | None = None  # aralıksız
    en_cok_durus_saat: float | None = None  # aralıksız; kapalı saatlerde aranmaz
    en_cok_baslatma: int | None = None  # bir takvim gününde
    baslatma_su_m3: float = 0  # her açılışta türbinden güç üretmeden geçen su
    bastaki_sure_saat: float | None = None  # dönem başındaki durumun ne zamandır sürdüğü
    kapali_saatler: tuple[tuple[float, float], ...] = ()  # planın başından saat; arıza, bakım
    jet_sayisi: int = 2
    verim_egrisi: tuple[tuple[float, float], ...] | None = None
    performans: PerformansTablosu | None = None

    @classmethod
    def sozlukten(cls, veri: dict) -> "Unite":
        _alanlar(veri, "ünite", {"kimlik", "debi_maks_m3s"}, {f.name for f in fields(cls)})
        return cls(**veri)

    def __post_init__(self):
        if not isinstance(self.kimlik, str) or not self.kimlik.strip():
            raise SenaryoHatasi("Her ünitenin bir kimliği olmalı (örneğin U1)")
        try:
            self._denetle()
        except SenaryoHatasi as e:
            raise SenaryoHatasi(f"{self.kimlik} ünitesi: {e}") from None

    def _denetle(self):
        if self.turbin_tipi not in TIPLER:
            raise SenaryoHatasi(f"turbin_tipi şunlardan biri olmalı: {', '.join(TIPLER)}")
        if self.durum not in DURUMLAR:
            raise SenaryoHatasi(f"durum şunlardan biri olmalı: {', '.join(DURUMLAR)}")
        if not isinstance(self.baslangicta_calisiyor, bool):
            raise SenaryoHatasi("baslangicta_calisiyor doğru veya yanlış olmalı")
        _sayi("jet_sayisi", self.jet_sayisi)
        if self.jet_sayisi != int(self.jet_sayisi) or self.jet_sayisi < 1:
            raise SenaryoHatasi(f"jet_sayisi en az 1 olan bir tam sayı olmalı: {self.jet_sayisi}")
        if isinstance(self.performans, dict):
            _alanlar(self.performans, "performans", {"debi_m3s", "dusu_m", "verim"})
            object.__setattr__(self, "performans", PerformansTablosu(**self.performans))
        if self.performans:
            en_iyi = max(max(s) for s in self.performans.verim)
            if self.verim is not None and abs(self.verim - en_iyi) > 1e-9:
                raise SenaryoHatasi("performans tablosu varken verim ayrıca yazılmaz")
            object.__setattr__(self, "verim", en_iyi)
        if self.verim is None:
            raise SenaryoHatasi("verim veya performans tablosu yazılmalı")
        _sayi("debi_maks_m3s", self.debi_maks_m3s)
        if self.debi_maks_m3s <= 0:
            raise SenaryoHatasi(f"debi_maks_m3s pozitif olmalı: {self.debi_maks_m3s}")
        if self.debi_min_m3s is None:
            oran = 0.30 if self.turbin_tipi == "pelton" and self.jet_sayisi == 1 else None
            oran = oran or TIPLER[self.turbin_tipi][1] or 0.05
            object.__setattr__(self, "debi_min_m3s", oran * self.debi_maks_m3s)
        _sayi("debi_min_m3s", self.debi_min_m3s)
        if not 0 < self.debi_min_m3s <= self.debi_maks_m3s:
            raise SenaryoHatasi(
                "debi_min_m3s sıfırdan büyük olmalı, debi_maks_m3s değerini geçmemeli: "
                f"{self.debi_min_m3s}"
            )
        for ad in ("verim", "jenerator_verimi"):
            _sayi(ad, getattr(self, ad))
            if not 0 < getattr(self, ad) <= 1:
                raise SenaryoHatasi(f"{ad} 0 ile 1 arasında olmalı: {getattr(self, ad)}")
        for ad in ("dusu_min_m", "dusu_maks_m", "etiket_mw"):
            if getattr(self, ad) is not None:
                _sayi(ad, getattr(self, ad))
                if getattr(self, ad) <= 0:
                    raise SenaryoHatasi(f"{ad} pozitif olmalı: {getattr(self, ad)}")
        if (self.dusu_min_m or 0) >= (self.dusu_maks_m or math.inf):
            raise SenaryoHatasi("dusu_min_m, dusu_maks_m değerinden küçük olmalı")
        if self.iletim_kaybi_orani is not None:
            _sayi("iletim_kaybi_orani", self.iletim_kaybi_orani)
            if not 0 <= self.iletim_kaybi_orani < 1:
                raise SenaryoHatasi("iletim_kaybi_orani 0 ile 1 arasında olmalı")
        for ad in (
            "en_az_calisma_saat",
            "en_az_durus_saat",
            "start_gideri_tl",
            "durdurma_gideri_tl",
        ):
            _sayi(ad, getattr(self, ad))
            if getattr(self, ad) < 0:
                raise SenaryoHatasi(f"{ad} negatif olamaz: {getattr(self, ad)}")
        self._kurallari_denetle()
        if self.turbin_tipi == "ozel" and not self.performans:
            object.__setattr__(self, "verim_egrisi", egri_denetle(self.verim_egrisi))
        elif self.verim_egrisi is not None:
            raise SenaryoHatasi('verim_egrisi yalnız "ozel" türbin tipinde yazılır')
        t = self.performans
        if t and not (t.debi_m3s[0] <= self.debi_min_m3s and self.debi_maks_m3s <= t.debi_m3s[-1]):
            raise SenaryoHatasi("performans tablosu ünitenin bütün debi aralığını kapsamalı")
        self._bolgeleri_denetle()

    def _kurallari_denetle(self):
        if self.isletme_maks_m3s is not None:
            _sayi("isletme_maks_m3s", self.isletme_maks_m3s)
            if not self.debi_min_m3s <= self.isletme_maks_m3s <= self.debi_maks_m3s:
                raise SenaryoHatasi(
                    f"işletmede en çok debi {self.debi_min_m3s:g} ile {self.debi_maks_m3s:g} m3/s "
                    f"arasında olmalı: {self.isletme_maks_m3s:g}"
                )
        for ad in ("en_cok_calisma_saat", "en_cok_durus_saat", "bastaki_sure_saat"):
            if getattr(self, ad) is not None:
                _sayi(ad, getattr(self, ad))
                if getattr(self, ad) < 0:
                    raise SenaryoHatasi(f"{ad} negatif olamaz: {getattr(self, ad)}")
        for en_cok, en_az, ne in (
            (self.en_cok_calisma_saat, self.en_az_calisma_saat, "çalışma"),
            (self.en_cok_durus_saat, self.en_az_durus_saat, "duruş"),
        ):
            if en_cok is not None and (en_cok < en_az or en_cok == 0):
                raise SenaryoHatasi(
                    f"en çok {ne} süresi en az süreden kısa olamaz: {en_cok:g} < {en_az:g} saat"
                )
        if self.en_cok_baslatma is not None:
            _sayi("en_cok_baslatma", self.en_cok_baslatma)
            if self.en_cok_baslatma < 0 or self.en_cok_baslatma != int(self.en_cok_baslatma):
                raise SenaryoHatasi("günde en çok başlatma sıfır veya pozitif tam sayı olmalı")
        _sayi("baslatma_su_m3", self.baslatma_su_m3)
        if self.baslatma_su_m3 < 0:
            raise SenaryoHatasi(f"baslatma_su_m3 negatif olamaz: {self.baslatma_su_m3}")
        saatler = []
        for aralik in self.kapali_saatler:
            if not isinstance(aralik, (list, tuple)) or len(aralik) != 2:
                raise SenaryoHatasi("kapali_saatler [[baş, son], ...] biçiminde olmalı")
            for x in aralik:
                _sayi("kapali_saatler", x)
            if not 0 <= aralik[0] < aralik[1]:
                raise SenaryoHatasi("kapalı saatlerin sonu başından büyük olmalı")
            saatler.append((float(aralik[0]), float(aralik[1])))
        object.__setattr__(self, "kapali_saatler", tuple(sorted(saatler)))

    @property
    def tek_izlenir(self) -> bool:
        """Kural ünitenin kendisine bağlıysa eş ünitelerle bir arada sayılamaz."""
        return bool(
            self.en_cok_calisma_saat is not None
            or self.en_cok_durus_saat is not None
            or self.en_cok_baslatma is not None
            or self.baslatma_su_m3
            or self.bastaki_sure_saat is not None
            or self.kapali_saatler
        )

    def kapali_mi(self, adim: int, adim_saat: float) -> bool:
        """Adımın bir bölümünde bile kapalı olan ünite o adımda çalışmaz."""
        bas, son = adim * adim_saat, (adim + 1) * adim_saat
        return any(a < son - 1e-9 and b > bas + 1e-9 for a, b in self.kapali_saatler)

    def _bolgeleri_denetle(self):
        if not isinstance(self.yasak_bolgeler, (list, tuple)):
            raise SenaryoHatasi("yasak_bolgeler [[alt, üst], ...] biçiminde olmalı")
        bolgeler = []
        for b in self.yasak_bolgeler:
            if not isinstance(b, (list, tuple)) or len(b) != 2:
                raise SenaryoHatasi("yasak_bolgeler [[alt, üst], ...] biçiminde olmalı")
            for x in b:
                _sayi("yasak_bolgeler", x)
            if not self.debi_min_m3s < b[0] < b[1] < self.debi_maks_m3s:
                raise SenaryoHatasi(
                    "yasak bölge en az ve en çok debinin arasında kalmalı; kenardaysa o sınırı "
                    f"değiştirin: {b[0]:g}-{b[1]:g} m3/s"
                )
            bolgeler.append((float(b[0]), float(b[1])))
        bolgeler.sort()
        if any(sonra[0] <= once[1] for once, sonra in pairwise(bolgeler)):
            raise SenaryoHatasi("yasak bölgeler üst üste binmemeli")
        object.__setattr__(self, "yasak_bolgeler", tuple(bolgeler))

    @property
    def araliklar(self) -> tuple[tuple[float, float], ...]:
        """Sürekli çalışılabilen debi aralıkları, m3/s. Yasak bölgenin iki ucu serbesttir."""
        uclar = [self.debi_min_m3s, *(x for b in self.yasak_bolgeler for x in b)]
        uclar.append(self.debi_maks_m3s)
        tavan = self.isletme_maks_m3s or self.debi_maks_m3s
        araliklar = zip(uclar[::2], uclar[1::2], strict=True)
        return tuple((a, min(b, tavan)) for a, b in araliklar if a <= tavan)


def uniteleri_denetle(uniteler) -> tuple[Unite, ...]:
    if not isinstance(uniteler, (list, tuple)) or not uniteler:
        raise SenaryoHatasi("uniteler en az bir ünite içeren bir liste olmalı")
    sonuc = tuple(u if isinstance(u, Unite) else Unite.sozlukten(u) for u in uniteler)
    if len(sonuc) > 12:
        raise SenaryoHatasi(f"En çok 12 ünite yazılabilir: {len(sonuc)}")
    tekrar = [k for k, n in Counter(u.kimlik for u in sonuc).items() if n > 1]
    if tekrar:
        raise SenaryoHatasi(f"Ünite kimlikleri farklı olmalı: {', '.join(tekrar)}")
    if any(u.baslangicta_calisiyor and u.durum != "hazir" for u in sonuc):
        raise SenaryoHatasi("Bakımdaki veya arızalı ünite dönem başında çalışıyor olamaz")
    if len(calisma_durumlari(sonuc)) > EN_COK_DURUM:
        raise SenaryoHatasi(
            f"Bu ünitelerin {len(calisma_durumlari(sonuc))} ayrı birlikte çalışma seçeneği var; "
            f"en çok {EN_COK_DURUM} olabilir. Birbirinin aynısı ünitelere aynı değerleri yazın"
        )
    return sonuc


def toplam_debi_m3s(uniteler) -> float:
    return math.fsum(u.debi_maks_m3s for u in uniteler)


def ortalama_verim(uniteler) -> float:
    """Jeneratör dahil en yüksek verimlerin, en büyük debiyle ağırlıklı ortalaması."""
    return math.fsum(
        u.debi_maks_m3s * u.verim * u.jenerator_verimi for u in uniteler
    ) / toplam_debi_m3s(uniteler)


def olceklenmis(uniteler, debi_m3s: float) -> tuple[Unite, ...]:
    """Toplam en çok debisi `debi_m3s` olan benzer üniteler: aralarındaki oran ve verim eğrileri aynı."""
    k = debi_m3s / toplam_debi_m3s(uniteler)
    if abs(k - 1) < 1e-9:
        return tuple(uniteler)
    return tuple(
        replace(
            u,
            debi_maks_m3s=k * u.debi_maks_m3s,
            debi_min_m3s=k * u.debi_min_m3s,
            isletme_maks_m3s=u.isletme_maks_m3s and k * u.isletme_maks_m3s,
            etiket_mw=u.etiket_mw and k * u.etiket_mw,
            yasak_bolgeler=tuple((k * a, k * b) for a, b in u.yasak_bolgeler),
            performans=u.performans
            and replace(u.performans, debi_m3s=tuple(k * q for q in u.performans.debi_m3s)),
        )
        for u in uniteler
    )


def gruplar(uniteler) -> list[tuple[int, ...]]:
    """Çalışabilir üniteler; kimliği ve baştaki durumu dışında aynı olanlar bir arada."""
    sonuc = {}
    for i, u in enumerate(uniteler):
        if u.durum == "hazir":
            es = u if u.tek_izlenir else replace(u, kimlik="-", baslangicta_calisiyor=False)
            sonuc.setdefault(es, []).append(i)
    return [tuple(g) for g in sonuc.values()]


def calisma_durumlari(uniteler) -> list[tuple[int, ...]]:
    """Her gruptan kaç ünitenin çalıştığı; ilk durum hepsinin durmasıdır."""
    return list(product(*(range(len(g) + 1) for g in gruplar(uniteler))))


# ---------------------------------------------------------------- güç


def _verim(santral, u: Unite, debi: float, net: float) -> float:
    """Suyun ağırlığı ve bütün kayıplar dahil verim, iletimden sonra."""
    m = santral.makine
    if u.performans:
        eta = float(u.performans.oku(debi, net))
    else:
        oran = min(1.0, debi / u.debi_maks_m3s)
        eta = u.verim * goreli_verim(u, oran, santral.net_dusu_m)
    oran = min(1.0, debi / u.debi_maks_m3s)
    eta *= 1 - m.asinma_kaybi_orani * (1 + (1 - oran) / 0.75)
    return min(1.0, eta * u.jenerator_verimi * (1 - _iletim(santral, u)) * m.su_agirligi_orani)


def _iletim(santral, u: Unite) -> float:
    return santral.iletim_kaybi_orani if u.iletim_kaybi_orani is None else u.iletim_kaybi_orani


def net_dusu(santral, toplam_debi: float, brut: float | None) -> float:
    """Ortak borunun kaybı ve kuyruksuyunun yükselmesi düşülmüş düşü, m."""
    brut = santral.net_dusu_m if brut is None else brut
    if toplam_debi <= 0:
        return brut
    return brut - santral.makine.dusu_kaybi(toplam_debi, santral.turbin_maks_m3s)


def en_buyuk_guc(guc, en_az: float, koseler=()) -> float:
    """`guc(yük)` işlevinin en_az ile 1 arasındaki en büyük değeri. Eğri köşeler arasında düzgündür:
    köşeler ve %1'lik adımlardan sonra en iyi noktanın çevresi iki kez daha sık aranır."""
    yukler = {en_az, 1.0, *(k / 100 for k in range(math.ceil(100 * en_az), 100))}
    yukler |= {x for x in koseler if en_az <= x <= 1}
    en_iyi, en_cok, adim = 1.0, -math.inf, 0.01
    for _ in range(3):
        for x in sorted(yukler):
            p = guc(x)
            if p > en_cok:
                en_iyi, en_cok = x, p
        yukler = {min(1.0, max(en_az, en_iyi + adim * k / 20)) for k in range(-20, 21)}
        adim /= 20
    return max(0.0, en_cok)


@lru_cache(maxsize=256)
def anma_gucleri(santral) -> tuple[float, ...]:
    """Ünitelerin jeneratör çıkışındaki en büyük gücü (MW): etiket, yoksa ünitenin anma düşüsünde
    ulaştığı en büyük güç.

    Ortak borudan yalnız o ünitenin suyu geçerken kayıp en azdır. Performans tablosunda daha düşük
    düşünün verimi daha yüksek olabilir; o yüzden öbür ünitelerin de çalıştığı düşülere bakılır."""
    sonuc = []
    en_dusuk = net_dusu(santral, santral.turbin_maks_m3s, None)
    for u in santral.makine.uniteler:
        if u.etiket_mw is not None:
            sonuc.append(u.etiket_mw)
            continue

        def guc(x, u=u):
            q = u.debi_maks_m3s * x
            net = net_dusu(santral, q, None)
            dusuler = [net]
            if u.performans:
                ara = (en_dusuk + (net - en_dusuk) * k / 20 for k in range(20))
                dusuler += [h for h in (*ara, *u.performans.dusu_m) if en_dusuk <= h <= net]
            return max(guc_mw(q, h, _verim(santral, u, q, h)) if h > 0 else 0.0 for h in dusuler)

        if u.performans:
            koseler = [q / u.debi_maks_m3s for q in u.performans.debi_m3s]
        else:
            koseler = [x for x, _ in u.verim_egrisi or ()]
        en_cok = en_buyuk_guc(guc, u.debi_min_m3s / u.debi_maks_m3s, koseler)
        sonuc.append(en_cok / (1 - _iletim(santral, u)))
    return tuple(sonuc)


def unite_satirlari(santral, debiler, brut: float | None = None) -> list[tuple]:
    """Ünite başına (toplam verim, sınırdan önceki güç MW, güç sınırı MW veya None)."""
    net = net_dusu(santral, math.fsum(debiler), brut)
    sinirli = brut is not None and brut > santral.net_dusu_m
    satirlar = []
    for i, (u, q) in enumerate(zip(santral.makine.uniteler, debiler, strict=True)):
        verim = _verim(santral, u, q, net) if q > 0 and net > 0 else 0.0
        guc = guc_mw(q, net, verim) if verim > 0 else 0.0
        sinir = None
        if u.etiket_mw is not None or sinirli:
            sinir = anma_gucleri(santral)[i] * (1 - _iletim(santral, u))
        satirlar.append((verim, guc, sinir))
    return satirlar


def unite_gucleri_mw(santral, debiler, brut: float | None = None) -> tuple[float, ...]:
    """Her ünitenin satış noktasındaki gücü (MW). Debisi 0 olan ünite duruyordur."""
    return tuple(
        guc if sinir is None else min(guc, sinir)
        for _, guc, sinir in unite_satirlari(santral, debiler, brut)
    )


@lru_cache(maxsize=256)
def _verim_tablosu(santral, i: int) -> tuple[np.ndarray, np.ndarray]:
    u = santral.makine.uniteler[i]
    q = np.linspace(u.debi_min_m3s, u.debi_maks_m3s, _EGRI_NOKTASI)
    if u.verim_egrisi:  # en iyi paylaşım çoğu kez eğrinin köşesindedir
        kose = np.array([x * u.debi_maks_m3s for x, _ in u.verim_egrisi])
        q = np.union1d(q, kose[(kose > q[0]) & (kose < q[-1])])
    return q, np.array([_verim(santral, u, float(x), santral.net_dusu_m) for x in q])


def _guc_dizi(santral, i: int, q: np.ndarray, net: np.ndarray, sinirli: np.ndarray) -> np.ndarray:
    """Paylaşım araması için toplu güç. İzinli düşünün dışında -sonsuz."""
    u, m = santral.makine.uniteler[i], santral.makine
    if u.performans:
        oran = np.minimum(1.0, q / u.debi_maks_m3s)
        eta = u.performans.oku(q, net) * (1 - m.asinma_kaybi_orani * (1 + (1 - oran) / 0.75))
        eta *= u.jenerator_verimi * (1 - _iletim(santral, u)) * m.su_agirligi_orani
        eta = np.minimum(1.0, eta)
        alt, ust = u.performans.dusu_m[0], u.performans.dusu_m[-1]
    else:
        eta = np.interp(q, *_verim_tablosu(santral, i))
        alt, ust = 0.0, math.inf
    guc = guc_mw(1.0, 1.0, 1.0) * q * net * eta
    sinir = anma_gucleri(santral)[i] * (1 - _iletim(santral, u))
    guc = np.where(sinirli | (u.etiket_mw is not None), np.minimum(guc, sinir), guc)
    alt, ust = max(alt, u.dusu_min_m or 0.0), min(ust, u.dusu_maks_m or math.inf)
    izinli = (net >= alt - DUSU_TOLERANSI_M) & (net <= ust + DUSU_TOLERANSI_M)
    return np.where((net > 0) & izinli, guc, -np.inf)


# ---------------------------------------------------------------- paylaşım


def paylastir(
    santral, acik: tuple[int, ...], debi, brut=None, en_az_guc: bool = False
) -> tuple[np.ndarray, np.ndarray]:
    """Toplam debiyi `acik` ünitelere en çok gücü verecek biçimde böler. `en_az_guc`: fiyat eksiyken
    geçmesi zorunlu su en az güçle geçirilir.

    `debi` ve `brut` aynı boyda dizilerdir. (satır, açık ünite) debileri ve toplam gücü verir;
    paylaşım yoksa güç -sonsuzdur. Boru ortak olduğundan toplam debi verilince düşü de bellidir."""
    debi = np.atleast_1d(np.asarray(debi, float))
    brut = np.full(len(debi), santral.net_dusu_m) if brut is None else np.asarray(brut, float)
    net = np.array([net_dusu(santral, float(q), float(b)) for q, b in zip(debi, brut, strict=True)])
    en_iyi, en_cok = np.zeros((len(debi), len(acik))), np.full(len(debi), -np.inf)
    for secim in _aralik_secimleri(santral, acik):
        q, p = _secimde_paylastir(
            santral, acik, secim, debi, net, brut > santral.net_dusu_m, en_az_guc
        )
        iyi = np.isfinite(p) & (~np.isfinite(en_cok) | (p < en_cok if en_az_guc else p > en_cok))
        en_iyi[iyi], en_cok[iyi] = q[iyi], p[iyi]
    return en_iyi, en_cok


@lru_cache(maxsize=512)
def _aralik_secimleri(santral, acik: tuple[int, ...]) -> tuple:
    """Yasak bölgeler üniteyi ayrı aralıklara böler; ünitelerin birer aralığından her seçim.

    Eş ünitelerin yer değiştirmesi aynı seçimdir."""
    uniteler = santral.makine.uniteler
    grup = {i: k for k, g in enumerate(gruplar(uniteler)) for i in g}
    gorulen, sonuc = set(), []
    for secim in product(*(uniteler[i].araliklar for i in acik)):
        anahtar = tuple(sorted((grup.get(i, -1 - i), a) for i, a in zip(acik, secim, strict=True)))
        if anahtar not in gorulen:
            gorulen.add(anahtar)
            sonuc.append(secim)
    return tuple(sonuc)


def uygun_debi(santral, acik: tuple[int, ...], istenen: float) -> float | None:
    """`acik` ünitelerin birlikte geçirebileceği, `istenen`i aşmayan en büyük debi, m3/s."""
    en_iyi = None
    for secim in _aralik_secimleri(santral, acik):
        alt, ust = (math.fsum(x[k] for x in secim) for k in (0, 1))
        if istenen >= alt - DEBI_PAYI:
            en_iyi = max(en_iyi or 0.0, min(ust, max(alt, istenen)))
    return en_iyi


def _secimde_paylastir(santral, acik, secim, debi, net, sinirli, en_az_guc=False, kaba=False):
    """Her ünitenin aralığı belliyken paylaşım. `kaba`: planlayıcı eğrisi için hızlı arama."""
    alt, ust = np.array(secim).T
    gen = ust - alt
    uygun = (debi >= alt.sum() - DEBI_PAYI) & (debi <= ust.sum() + DEBI_PAYI)
    p = np.full(len(debi), -np.inf)
    q = np.zeros((len(debi), len(acik)))
    if not uygun.any():
        return q, p
    net, sinirli = net[uygun, None], sinirli[uygun, None]
    artan = np.clip(debi[uygun] - alt.sum(), 0, gen.sum())

    def guc(k, x):
        p = _guc_dizi(santral, acik[k], alt[k] + x, net, sinirli)
        return np.where(np.isfinite(p), -p, p) if en_az_guc else p

    m = len(acik)
    baslar = [gen * (artan / (gen.sum() or 1.0))[:, None]]
    if m > 2:
        for kafes in (_KAFES,) if kaba else (_KAFES, 2 * _KAFES - 7):
            baslar += [_kafes(guc, gen, artan, kafes, t) for t in (False, True)]
    if kaba:  # yalnız en iyi başlangıçtan ilerlenir
        degerler = [sum(guc(k, x[:, [k]])[:, 0] for k in range(m)) for x in baslar]
        baslar = [np.array(baslar)[np.argmax(degerler, axis=0), np.arange(len(artan))]]
    en_x, en_p = baslar[0], np.full(len(artan), -np.inf)
    for x in baslar:
        x, toplam = _ikili_gelistir(guc, gen, x.copy())
        iyi = toplam > en_p
        en_x, en_p = np.where(iyi[:, None], x, en_x), np.where(iyi, toplam, en_p)
    if en_az_guc:
        en_p = np.where(np.isfinite(en_p), -en_p, en_p)
    q[uygun], p[uygun] = alt + en_x, en_p
    return q, p


def _ikili_gelistir(guc, gen, x) -> tuple[np.ndarray, np.ndarray]:
    """Başlangıç paylaşımını, debiyi ikişer ünite arasında kaydırarak iyileştirir."""
    m = len(gen)
    toplam = sum(guc(k, x[:, [k]])[:, 0] for k in range(m))
    for _ in range(1 if m <= 2 else 8):
        onceki = toplam
        for i, j in combinations(range(m), 2):
            _ikili(guc, gen, x, i, j)
        toplam = sum(guc(k, x[:, [k]])[:, 0] for k in range(m))
        with np.errstate(invalid="ignore"):
            if not np.any(toplam - onceki > 1e-7 * np.abs(toplam)):
                break
    return x, toplam


def _ikili(guc, gen, x, i, j) -> None:
    """İki ünitenin toplam debisi sabitken aralarındaki en iyi bölüşüm; `x` yerinde değişir."""
    toplam = x[:, i] + x[:, j]
    alt, ust = np.maximum(0, toplam - gen[j]), np.minimum(gen[i], toplam)
    ust = np.maximum(alt, ust)
    a, b, orta, r = alt, ust, x[:, i], np.arange(len(x))
    en_p = (guc(i, x[:, [i]]) + guc(j, x[:, [j]]))[:, 0]
    for _ in range(4):
        aday = a[:, None] + (b - a)[:, None] * np.linspace(0, 1, _ADAY)
        p = guc(i, aday) + guc(j, np.maximum(0, toplam[:, None] - aday))
        k = np.argmax(p, axis=1)
        iyi = p[r, k] > en_p
        orta, en_p = np.where(iyi, aday[r, k], orta), np.where(iyi, p[r, k], en_p)
        adim = (b - a) / (_ADAY - 1)
        a, b = np.maximum(alt, orta - adim), np.minimum(ust, orta + adim)
    x[:, i], x[:, j] = orta, np.maximum(0, toplam - orta)


def _kafes(guc, gen, artan, nokta, tersten) -> np.ndarray:
    """Eşit adımlı kafeste dinamik programlamayla başlangıç noktası. `tersten`: tam yükten
    ne kadar inileceği paylaştırılır; tam yüke yakın debilerde kafes ancak böyle tutar."""
    m, satir = len(gen), len(artan)
    pay = gen.sum() - artan if tersten else artan
    kat = pay[:, None] * np.linspace(0, 1, nokta + 1)  # (satır, kafes noktası)
    fark = np.arange(nokta + 1)[:, None] - np.arange(nokta + 1)  # toplam - bu ünitenin payı
    en_iyi, kararlar = None, []
    for k in range(m):
        x = gen[k] - kat if tersten else kat
        izinli = (x >= -1e-12) & (x <= gen[k] + 1e-12)
        p = np.where(izinli, guc(k, np.clip(x, 0, gen[k])), -np.inf)
        if en_iyi is None:
            en_iyi = p
            continue
        aday = np.where(fark >= 0, en_iyi[:, np.maximum(fark, 0)] + p[:, None, :], -np.inf)
        kararlar.append(np.argmax(aday, axis=2))
        en_iyi = np.max(aday, axis=2)
    x, r, kalan = np.zeros((satir, m)), np.arange(satir), np.full(satir, nokta)
    for k in range(m - 1, 0, -1):
        sec = kararlar[k - 1][r, kalan]
        x[:, k] = kat[r, sec]
        kalan = kalan - sec
    x[:, 0] = kat[r, kalan]
    if tersten:
        x = gen - x
    # Kafeste çözüm çıkmayan satırlar orantılı paylaşımla başlar
    yedek = gen * (artan / (gen.sum() or 1.0))[:, None]
    return np.where(np.isfinite(en_iyi[:, -1])[:, None], np.clip(x, 0, gen), yedek)


# ---------------------------------------------------------------- plan


def durum_uniteleri(santral, durum: tuple[int, ...]) -> tuple[int, ...]:
    """Durumdaki sayıların her grubun ilk üniteleriyle karşılığı; güç için hangileri olduğu fark etmez."""
    secilen = zip(gruplar(santral.makine.uniteler), durum, strict=True)
    return tuple(sorted(i for g, n in secilen for i in g[:n]))


def dusu_penceresi(santral, acik) -> tuple[float, float]:
    """Açık ünitelerin hepsinin çalışabildiği en az ve en çok net düşü, m."""
    alt, ust = 0.0, math.inf
    for i in acik:
        u = santral.makine.uniteler[i]
        alt, ust = max(alt, u.dusu_min_m or 0.0), min(ust, u.dusu_maks_m or math.inf)
        if u.performans:
            alt, ust = max(alt, u.performans.dusu_m[0]), min(ust, u.performans.dusu_m[-1])
    return alt, ust


def guc_egrileri(
    santral, brut: float | None = None, en_az_guc: bool = False, nokta: int | None = None
) -> list[tuple[tuple[int, ...], np.ndarray, np.ndarray]]:
    """(durum, toplam debi, en çok güç): `brut` düşüsünde (yoksa anma düşüsünde), her aralık seçimi
    için `nokta` noktalı kesintisiz eğri. `en_az_guc`: aynı debide en az gücün eğrisi; tek ünitede ikisi aynıdır.

    `brut` verilirse, o düşüde çalışamayan durumun eğrisi izinli en yakın düşüyle çizilir; hangi
    adımda çalışabileceğini planlayıcının göl kısıtı belirler."""
    sinirli = brut is not None and brut > santral.net_dusu_m
    sonuc = []
    for durum in calisma_durumlari(santral.makine.uniteler):
        acik = durum_uniteleri(santral, durum)
        if not acik or (en_az_guc and len(acik) == 1):
            continue
        for secim in _aralik_secimleri(santral, acik):
            alt, ust = np.array(secim).T
            adet = nokta or (401 if len(acik) <= 2 else 101)
            q = np.linspace(alt.sum(), ust.sum(), adet if ust.sum() > alt.sum() else 1)
            net = np.array([net_dusu(santral, float(x), brut) for x in q])
            if brut is not None:
                pencere = dusu_penceresi(santral, acik)
                if pencere[0] > pencere[1]:
                    continue
                net = np.clip(net, *pencere)
            _, p = _secimde_paylastir(
                santral, acik, secim, q, net, np.full(len(q), sinirli), en_az_guc, kaba=True
            )
            # Düşü sınırı eğriyi kesebilir; kalan her parça ayrı eğridir
            iyi = np.flatnonzero(np.isfinite(p))
            for parca in np.split(iyi, np.flatnonzero(np.diff(iyi) > 1) + 1):
                if len(parca):
                    sonuc.append((durum, q[parca], p[parca]))
    return sonuc


def debileri_dagit(santral, durumlar, turbin, brut=None, fiyat=None) -> list[tuple[float, ...]]:
    """Grup sayılarından her adımda her ünitenin debisi. En uzun çalışan önce durur, en uzun
    duran önce açılır; en az süreler böylece sayılarla sağlanıyorsa ünitelerle de sağlanır."""
    uniteler = santral.makine.uniteler
    n = len(turbin)
    acik = [[] for _ in range(n)]
    for k, g in enumerate(gruplar(uniteler)):
        calisan = [i for i in g if uniteler[i].baslangicta_calisiyor]
        duran = [i for i in g if not uniteler[i].baslangicta_calisiyor]
        for t in range(n):
            while len(calisan) > durumlar[t][k]:
                duran.append(calisan.pop(0))
            while len(calisan) < durumlar[t][k]:
                calisan.append(duran.pop(0))
            acik[t] += calisan
    return paylasimi_yenile(santral, [tuple(sorted(a)) for a in acik], turbin, brut, fiyat)


def paylasimi_yenile(santral, acik, turbin, brut=None, fiyat=None) -> list[tuple[float, ...]]:
    """Açık üniteler verilmişken debileri yeniden paylaştırır. Fiyatın eksi olduğu adımlarda aynı
    suyla en az güç üretilir."""
    n, adet = len(turbin), len(santral.makine.uniteler)
    sonuc = np.zeros((n, adet))
    turbin = np.asarray(turbin, float)
    eksi = [False] * n if fiyat is None else [x < 0 for x in fiyat]
    for grup, en_az_guc in set(zip(acik, eksi, strict=True)):
        if not grup:
            continue
        satir = np.array([t for t in range(n) if (acik[t], eksi[t]) == (grup, en_az_guc)])
        h = None if brut is None else np.asarray(brut, float)[satir]
        q, p = paylastir(santral, grup, turbin[satir], h, en_az_guc)
        if not np.isfinite(p).all():  # izinli düşünün dışı: orantılı bölünür, simülatör bildirir
            u = [santral.makine.uniteler[i] for i in grup]
            alt = np.array([x.debi_min_m3s for x in u])
            gen = np.array([x.debi_maks_m3s for x in u]) - alt
            pay = (turbin[satir] - alt.sum()) / (gen.sum() or 1.0)
            q = np.where(np.isfinite(p)[:, None], q, alt + gen * np.clip(pay, 0, 1)[:, None])
        sonuc[np.ix_(satir, np.array(grup))] = q
    return [tuple(x) for x in sonuc.tolist()]
