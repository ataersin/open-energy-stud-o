"""Senaryo dosyasını okur ve denetler. Kurallar: docs/kararlar/0001-hesap-kurallari.md"""

import bisect
import csv
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from itertools import pairwise
from pathlib import Path

from hesplan.denetim import SenaryoHatasi, _alanlar, _sayi
from hesplan.makine import Makine, unite_toplami_denetle

HM3_CARPANI = 3600 / 1e6  # 1 m3/s debinin bir saatteki hm3 karşılığı
SUTUNLAR = ("zaman", "giris_m3s", "can_suyu_m3s", "fiyat_tl_mwh")
CAN_SUYU_YOLLARI = ("baypas", "turbin")


@dataclass(frozen=True)
class Santral:
    net_dusu_m: float
    verim: float
    turbin_maks_m3s: float
    savak_maks_m3s: float | None = None
    can_suyu_yolu: str = "baypas"
    makine: Makine | None = None  # yoksa türbin 0 ile en büyük debi arasında serbesttir
    iletim_kaybi_orani: float = 0.0  # satış noktasına kadar kaybolan enerjinin üretime oranı

    def __post_init__(self):
        _sayi("net_dusu_m", self.net_dusu_m)
        _sayi("verim", self.verim)
        _sayi("turbin_maks_m3s", self.turbin_maks_m3s)
        if self.net_dusu_m <= 0:
            raise SenaryoHatasi(f"net_dusu_m pozitif olmalı: {self.net_dusu_m}")
        if not 0 < self.verim <= 1:
            raise SenaryoHatasi(
                f"verim 0 ile 1 arasında olmalı: {self.verim} (yüzde 90 için 0.90 yazın)"
            )
        if self.turbin_maks_m3s <= 0:
            raise SenaryoHatasi(f"turbin_maks_m3s pozitif olmalı: {self.turbin_maks_m3s}")
        _sayi("iletim_kaybi_orani", self.iletim_kaybi_orani)
        if not 0 <= self.iletim_kaybi_orani < 1:
            raise SenaryoHatasi(
                f"iletim_kaybi_orani 0 ile 1 arasında olmalı: {self.iletim_kaybi_orani}"
            )
        if self.savak_maks_m3s is not None:
            _sayi("savak_maks_m3s", self.savak_maks_m3s)
            if self.savak_maks_m3s < 0:
                raise SenaryoHatasi(f"savak_maks_m3s negatif olamaz: {self.savak_maks_m3s}")
        if self.can_suyu_yolu not in CAN_SUYU_YOLLARI:
            raise SenaryoHatasi(
                f"can_suyu_yolu 'baypas' veya 'turbin' olmalı: {self.can_suyu_yolu!r}"
            )
        if isinstance(self.makine, dict):
            object.__setattr__(self, "makine", Makine.sozlukten(self.makine))
        if self.makine and self.makine.uniteler:
            unite_toplami_denetle(self)
        if self.makine and self.makine.boru_kaybi(self.turbin_maks_m3s) >= self.net_dusu_m / 3:
            raise SenaryoHatasi(
                "Boru kaybı tam debide düşünün üçte birinden az olmalı: "
                f"{self.makine.boru_kaybi(self.turbin_maks_m3s):.1f} m kayıp, "
                f"{self.net_dusu_m:g} m düşü. Boru çapını büyütün veya kaybı düzeltin"
            )

        if self.makine and self.makine.dusu_kaybi(self.turbin_maks_m3s) >= self.net_dusu_m / 2:
            raise SenaryoHatasi(
                "Tam debide boru kaybı ve kuyruksuyunun yükselmesi düşünün yarısını geçiyor "
                f"({self.makine.dusu_kaybi(self.turbin_maks_m3s):.1f} m, düşü "
                f"{self.net_dusu_m:g} m). Dere genişliğini ve türbin debisini denetleyin"
            )

    @property
    def satis_verimi(self) -> float:
        """Sudan satış noktasına kadar en yüksek toplam verim."""
        return self.verim * (1 - self.iletim_kaybi_orani)


@dataclass(frozen=True)
class Rezervuar:
    min_hm3: float
    maks_hm3: float
    baslangic_hm3: float
    son_min_hm3: float | None = None  # yazılmazsa başlangıç hacmi
    # [[hacim hm3, düşü m], ...]: göl seviyesine göre boru kaybından önceki düşü; yoksa düşü sabittir
    dusu_egrisi: tuple[tuple[float, float], ...] | None = None

    def __post_init__(self):
        for ad in ("min_hm3", "maks_hm3", "baslangic_hm3"):
            _sayi(ad, getattr(self, ad))
        if self.min_hm3 < 0:
            raise SenaryoHatasi(f"min_hm3 negatif olamaz: {self.min_hm3}")
        if self.min_hm3 > self.maks_hm3:
            raise SenaryoHatasi(
                f"min_hm3 ({self.min_hm3}) maks_hm3 değerinden ({self.maks_hm3}) büyük olamaz"
            )
        if self.son_min_hm3 is None:
            object.__setattr__(self, "son_min_hm3", self.baslangic_hm3)
        _sayi("son_min_hm3", self.son_min_hm3)
        for ad in ("baslangic_hm3", "son_min_hm3"):
            if not self.min_hm3 <= getattr(self, ad) <= self.maks_hm3:
                raise SenaryoHatasi(
                    f"{ad} ({getattr(self, ad)}) en az ve en çok hacim arasında olmalı: "
                    f"{self.min_hm3} - {self.maks_hm3} hm3"
                )
        if self.dusu_egrisi is not None:
            object.__setattr__(self, "dusu_egrisi", _dusu_egrisi(self.dusu_egrisi))

    def dusu(self, hacim_hm3: float) -> float | None:
        """Göl hacmindeki düşü (m); eğri yoksa None. Eğrinin dışında uç değer geçerlidir."""
        e = self.dusu_egrisi
        if e is None:
            return None
        i = bisect.bisect_right(e, hacim_hm3, key=lambda n: n[0])
        if i in (0, len(e)):
            return e[min(i, len(e) - 1)][1]
        (a, x), (b, y) = e[i - 1], e[i]
        return x + (y - x) * (hacim_hm3 - a) / (b - a)


def _dusu_egrisi(egri) -> tuple[tuple[float, float], ...]:
    if not isinstance(egri, (list, tuple)) or len(egri) < 2:
        raise SenaryoHatasi("Düşü eğrisi en az iki [hacim, düşü] noktası içermeli")
    for n in egri:
        if not isinstance(n, (list, tuple)) or len(n) != 2:
            raise SenaryoHatasi("Düşü eğrisi [[hacim, düşü], ...] biçiminde olmalı")
        for x in n:
            _sayi("dusu_egrisi", x)
    if any(b[0] <= a[0] or b[1] < a[1] for a, b in pairwise(egri)) or egri[0][1] <= 0:
        raise SenaryoHatasi("Düşü eğrisinde hacim artmalı, düşü pozitif olmalı ve azalmamalı")
    return tuple((float(a), float(b)) for a, b in egri)


@dataclass(frozen=True)
class Senaryo:
    ad: str
    baslangic: datetime
    adim_saat: float
    santral: Santral
    rezervuar: Rezervuar
    giris_m3s: tuple[float, ...]
    can_suyu_m3s: tuple[float, ...]
    fiyat_tl_mwh: tuple[float, ...]

    def __post_init__(self):
        _sayi("adim_saat", self.adim_saat)
        if self.adim_saat <= 0:
            raise SenaryoHatasi(f"adim_saat pozitif olmalı: {self.adim_saat}")
        if self.baslangic.utcoffset() != timedelta(hours=3):
            raise SenaryoHatasi("baslangic UTC+03:00 ile yazılmalı, örneğin 2026-01-01T00:00+03:00")
        for ad in SUTUNLAR[1:]:
            object.__setattr__(self, ad, tuple(getattr(self, ad)))
        if not self.giris_m3s:
            raise SenaryoHatasi("Seri boş")
        if not len(self.giris_m3s) == len(self.can_suyu_m3s) == len(self.fiyat_tl_mwh):
            raise SenaryoHatasi("Giriş, can suyu ve fiyat serileri aynı uzunlukta olmalı")
        for ad in SUTUNLAR[1:]:
            for i, deger in enumerate(getattr(self, ad)):
                _sayi(f"{ad}, {i + 1}. adım", deger)
                if ad != "fiyat_tl_mwh" and deger < 0:
                    raise SenaryoHatasi(f"{ad}, {i + 1}. adım negatif olamaz: {deger}")

    @property
    def adim_sayisi(self) -> int:
        return len(self.giris_m3s)

    @property
    def hm3_carpani(self) -> float:
        """1 m3/s debinin bir adımdaki hm3 karşılığı."""
        return HM3_CARPANI * self.adim_saat

    @property
    def zamanlar(self) -> list[datetime]:
        adim = timedelta(hours=self.adim_saat)
        return [self.baslangic + i * adim for i in range(self.adim_sayisi)]


def senaryo_oku(yol: str | Path) -> Senaryo:
    """JSON senaryoyu ve içinde adı geçen CSV serisini okur."""
    yol = Path(yol)
    try:
        veri = json.loads(yol.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise SenaryoHatasi(f"Senaryo dosyası bulunamadı: {yol}") from None
    except (json.JSONDecodeError, UnicodeDecodeError) as hata:
        raise SenaryoHatasi(f"{yol.name} geçerli bir JSON değil: {hata}") from None

    _alanlar(
        veri, "senaryo", {"ad", "baslangic", "adim_saat", "santral", "rezervuar", "seri_dosyasi"}
    )
    santral, rezervuar = veri["santral"], veri["rezervuar"]
    _alanlar(
        santral,
        "santral",
        {"net_dusu_m", "verim", "turbin_maks_m3s"},
        {"savak_maks_m3s", "can_suyu_yolu", "makine", "iletim_kaybi_orani"},
    )
    _alanlar(rezervuar, "rezervuar", {"min_hm3", "maks_hm3", "baslangic_hm3"}, {"son_min_hm3"})
    for ad in ("ad", "seri_dosyasi"):
        if not isinstance(veri[ad], str) or not veri[ad]:
            raise SenaryoHatasi(f"{ad} metin olmalı")
    baslangic = _zaman(veri["baslangic"], "baslangic")
    _sayi("adim_saat", veri["adim_saat"])
    if veri["adim_saat"] <= 0:
        raise SenaryoHatasi(f"adim_saat pozitif olmalı: {veri['adim_saat']}")
    seriler = _seri_oku(yol.parent / veri["seri_dosyasi"], baslangic, veri["adim_saat"])
    return Senaryo(
        ad=veri["ad"],
        baslangic=baslangic,
        adim_saat=veri["adim_saat"],
        santral=Santral(**santral),
        rezervuar=Rezervuar(**rezervuar),
        **seriler,
    )


def _seri_oku(yol: Path, baslangic: datetime, adim_saat: float) -> dict[str, tuple[float, ...]]:
    """Virgüllü CSV'yi veya Türkçe Excel'in noktalı virgüllü CSV'sini okur."""
    try:
        metin = yol.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise SenaryoHatasi(f"Seri dosyası bulunamadı: {yol}") from None
    except UnicodeDecodeError:
        raise SenaryoHatasi(f"{yol.name} UTF-8 olarak kaydedilmeli") from None
    return seri_coz(metin, yol.name, baslangic, adim_saat)


def seri_coz(
    metin: str, dosya: str, baslangic: datetime, adim_saat: float
) -> dict[str, tuple[float, ...]]:
    satirlar = metin.splitlines()
    turkce = bool(satirlar) and ";" in satirlar[0]
    okuyucu = csv.DictReader(satirlar, delimiter=";" if turkce else ",")
    if sorted(okuyucu.fieldnames or []) != sorted(SUTUNLAR):
        raise SenaryoHatasi(
            f"{dosya} sütunları şunlar olmalı: {', '.join(SUTUNLAR)}. "
            f"Bulunan: {', '.join(okuyucu.fieldnames or ['yok'])}"
        )
    seriler = {ad: [] for ad in SUTUNLAR[1:]}
    for i, satir in enumerate(okuyucu):
        yer = f"{dosya}, {i + 2}. satır"
        if None in satir or None in satir.values():
            raise SenaryoHatasi(f"{yer}: sütun sayısı başlıktakiyle aynı değil")
        beklenen = baslangic + i * timedelta(hours=adim_saat)
        zaman = _zaman(satir["zaman"], yer)
        if zaman != beklenen:
            raise SenaryoHatasi(
                f"{yer}: beklenen zaman {beklenen.isoformat()}, bulunan {zaman.isoformat()}. "
                "Eksik, tekrarlı veya sırasız saat olabilir"
            )
        for ad, liste in seriler.items():
            liste.append(_csv_sayisi(satir[ad], turkce, f"{yer}, {ad}"))
    return {ad: tuple(liste) for ad, liste in seriler.items()}


def _csv_sayisi(metin: str, turkce: bool, yer: str) -> float:
    metin = metin.strip()
    if turkce:
        if "." in metin:
            raise SenaryoHatasi(
                f"{yer}: {metin!r} belirsiz. Noktalı virgüllü dosyada ondalık için virgül "
                "kullanın, binlik ayırıcı yazmayın"
            )
        metin = metin.replace(",", ".")
    try:
        deger = float(metin)
    except ValueError:
        raise SenaryoHatasi(f"{yer}: sayı bekleniyordu, bulunan {metin!r}") from None
    _sayi(yer, deger)
    return deger


def _zaman(metin, yer: str) -> datetime:
    try:
        zaman = datetime.fromisoformat(metin.strip())
    except (AttributeError, ValueError):
        raise SenaryoHatasi(f"{yer}: zaman okunamadı: {metin!r}") from None
    if zaman.utcoffset() != timedelta(hours=3):
        raise SenaryoHatasi(f"{yer}: zaman +03:00 ile bitmeli: {metin}")
    return zaman
