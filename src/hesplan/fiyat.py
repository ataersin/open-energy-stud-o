"""Geçmiş saatlik PTF'den gelecek günlerin fiyat tahmini ve tahminin hata payı.

Kurallar: docs/kararlar/0006-fiyat-tahmini.md
"""

import re
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone

import numpy as np

from hesplan import tatil
from hesplan.denetim import SenaryoHatasi
from hesplan.kaskat import Kaskat, simule_kaskat
from hesplan.planlayici import CozumYok, planla_kaskat

TR = timezone(timedelta(hours=3))
EN_AZ_GUN = 14
RIDGE_EN_AZ_GUN = 42
RIDGE_UFUK_GUN = 31
AZAMI_FIYAT_TL_MWH = 4500  # EPDK kararı 14459, 4 Nisan 2026'dan beri; kullanıcı değiştirir
PENCERELER = (56, 119, 371)  # kapsamlı modelin öğrendiği son gün sayıları; tahminleri ortalanır
# Etken %1 artınca fiyatın yüzde kaç değiştiği. Varsayım; veri yapıştırılırsa ondan ölçülür
ESNEKLIK = {"gaz": 0.35, "talep": 1.0, "su": -0.2, "kur": 0.3}
ETKEN_ADI = {
    "gaz": "Doğal gaz fiyatı",
    "talep": "Elektrik talebi",
    "su": "Barajlardaki su",
    "kur": "Dolar kuru",
}
EN_UZUN_BOSLUK = 3  # saat; bundan kısa boşluk komşu değerlerle doldurulur


@dataclass(frozen=True)
class Gecmis:
    """Tam günlerden oluşan saatlik fiyatlar: gün x 24, TL/MWh."""

    ilk_gun: datetime
    fiyat: np.ndarray
    etken: dict[str, np.ndarray] = field(
        default_factory=dict
    )  # günlük değerler, geçmişle aynı boyda
    ayar: dict = field(default_factory=dict)

    @property
    def son(self) -> datetime:
        """Geçmişin bittiği, tahminin başladığı gece yarısı."""
        return self.ilk_gun + timedelta(days=len(self.fiyat))


# ---- Okuma ----
_TARIH = re.compile(r"\b(\d{1,2})[./](\d{1,2})[./](\d{4})\b|\b(\d{4})-(\d{2})-(\d{2})(?!\d)")
_SAAT = re.compile(r"(?<!\d)(\d{1,2}):(\d{2})(?::\d{2})?(?:[+-]\d{2}:?\d{2})?")
_SAYI = re.compile(r"[-−]?\d[\d.,]*")


def metinden(metin: str, baslangic: str | None = None) -> dict:
    """Yapıştırılan metni okur: tarih, saat ve fiyat sütunları veya yalnız fiyat sütunu.

    Yalnız fiyat varsa `baslangic` ilk saatin zamanıdır.
    """
    kayitlar, notlar = {}, []
    satirlar = [x for x in metin.lstrip("\ufeff").splitlines() if x.strip()]
    tarihsiz = []
    for no, satir in enumerate(satirlar, 1):
        tarih = _TARIH.search(satir)
        kalan = _TARIH.sub(" ", satir, count=1) if tarih else satir
        saat = _SAAT.search(kalan) if tarih else None
        kalan = _SAAT.sub(" ", kalan) if tarih else kalan
        sayilar = _SAYI.findall(kalan)
        if not sayilar:
            if no == 1:
                continue  # başlık
            raise SenaryoHatasi(f"{no}. satırda fiyat bulunamadı: {satir.strip()[:60]!r}")
        if tarih is None and no == 1 and re.search(r"[A-Za-zÇĞİÖŞÜçğıöşü]{3}", satir):
            continue  # içinde sayı geçen başlık
        deger = _sayi_oku(sayilar[0], no)
        if tarih is None:
            tarihsiz.append(deger)
            continue
        if saat is None:
            raise SenaryoHatasi(f"{no}. satırda saat bulunamadı: {satir.strip()[:60]!r}")
        g, a, y, y2, a2, g2 = tarih.groups()
        try:
            zaman = datetime(int(y or y2), int(a or a2), int(g or g2), int(saat[1]), tzinfo=TR)
        except ValueError:
            raise SenaryoHatasi(f"{no}. satırdaki tarih geçersiz") from None
        if saat[2] != "00":
            raise SenaryoHatasi(f"{no}. satır: fiyatlar saat başı olmalı")
        if zaman in kayitlar:
            raise SenaryoHatasi(f"{zaman:%d.%m.%Y %H:%M} iki kez geçiyor")
        kayitlar[zaman] = deger
    if tarihsiz and kayitlar:
        raise SenaryoHatasi("Bazı satırlarda tarih var, bazılarında yok")
    if tarihsiz:
        if not baslangic:
            raise SenaryoHatasi("Yalnız fiyat yapıştırdınız; ilk fiyatın tarihini yazın")
        ilk = _gece_yarisi(baslangic)
        kayitlar = {ilk + timedelta(hours=i): x for i, x in enumerate(tarihsiz)}
    if not kayitlar:
        raise SenaryoHatasi("Yapıştırılan metinde fiyat yok")

    ilk, son = min(kayitlar), max(kayitlar)
    adet = int((son - ilk) / timedelta(hours=1)) + 1
    seri = np.full(adet, np.nan)
    for zaman, x in kayitlar.items():
        seri[int((zaman - ilk) / timedelta(hours=1))] = x
    bos = np.isnan(seri)
    if bos.any():
        uzunluk = 0
        for i, b in enumerate(bos):
            uzunluk = uzunluk + 1 if b else 0
            if uzunluk > EN_UZUN_BOSLUK:
                raise SenaryoHatasi(
                    f"{ilk + timedelta(hours=i - uzunluk + 1):%d.%m.%Y %H:%M} sonrasında "
                    f"{EN_UZUN_BOSLUK} saatten uzun boşluk var"
                )
        seri[bos] = np.interp(np.flatnonzero(bos), np.flatnonzero(~bos), seri[~bos])
        notlar.append(f"{int(bos.sum())} eksik saat, komşu saatlerin ortalamasıyla dolduruldu.")
    if ilk.hour:
        seri = seri[24 - ilk.hour :]
        ilk += timedelta(hours=24 - ilk.hour)
        notlar.append("İlk gün eksik saatli olduğu için alınmadı.")
    if len(seri) % 24:
        seri = seri[: len(seri) - len(seri) % 24]
        notlar.append("Son gün eksik saatli olduğu için alınmadı.")
    if not len(seri):
        raise SenaryoHatasi("En az bir tam gün, 24 saatlik fiyat gerekli")
    return {
        "ilk_gun": ilk.isoformat(timespec="minutes"),
        "fiyat_tl_mwh": seri.tolist(),
        "notlar": notlar,
    }


def _gece_yarisi(metin: str) -> datetime:
    try:
        zaman = datetime.fromisoformat(metin)
    except (TypeError, ValueError):
        raise SenaryoHatasi(f"Tarih okunamadı: {metin!r}") from None
    return zaman.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=TR)


def _sayi_oku(metin: str, no: int) -> float:
    m = metin.replace("−", "-").rstrip(".,")
    if "," in m and "." in m:  # sondaki ayraç ondalıktır: 1.234,56 veya 1,234.56
        binlik = "." if m.rfind(",") > m.rfind(".") else ","
        m = m.replace(binlik, "")
    if re.fullmatch(r"-?[1-9]\d{0,2}(\.\d{3})+", m):
        m = m.replace(".", "")
    try:
        return float(m.replace(",", "."))
    except ValueError:
        raise SenaryoHatasi(f"{no}. satırdaki {metin!r} sayı değil") from None


def gecmis_kur(veri: dict) -> Gecmis:
    seri = np.asarray(veri["fiyat_tl_mwh"], float)
    if seri.ndim != 1 or not len(seri) or len(seri) % 24 or not np.isfinite(seri).all():
        raise SenaryoHatasi("Fiyat geçmişi tam günlerden ve sayılardan oluşmalı")
    ilk, gun = _gece_yarisi(veri["ilk_gun"]), len(seri) // 24
    return Gecmis(ilk, seri.reshape(-1, 24), _etken_hizala(veri, ilk, gun), veri.get("ayar") or {})


def _etken_hizala(veri: dict, ilk: datetime, gun: int) -> dict[str, np.ndarray]:
    e = veri.get("etken") or {}
    if not e:
        return {}
    kayma = (_gece_yarisi(e["ilk_gun"]) - ilk).days
    sonuc = {}
    for ad, dizi in e["degerler"].items():
        if ad not in ESNEKLIK:
            raise SenaryoHatasi(f"Bilinmeyen etken: {ad}")
        x = np.asarray(dizi, float)
        # Günün etkeni bilinmiyorsa en yakın bilinen değer kullanılır
        sonuc[ad] = np.interp(np.arange(gun), np.arange(len(x)) + kayma, x)
    return sonuc


def etken_oku(metin: str) -> dict:
    """Başlıklı tablo: ilk sütun tarih, öbürleri gaz, talep, su (doluluk) ve kur. Aynı güne düşen
    satırların ortalaması alınır, aradaki eksik günler doldurulur."""
    satirlar = [x.strip() for x in metin.lstrip("\ufeff").splitlines() if x.strip()]
    if len(satirlar) < 2:
        raise SenaryoHatasi("Başlık satırı ve en az bir gün gerekli")
    ayrac = next((a for a in "\t;" if a in satirlar[0]), None)
    if ayrac is None:
        raise SenaryoHatasi("Sütunlar sekme veya noktalı virgülle ayrılmalı")
    ipucu = {
        "gaz": "gaz",
        "talep": "talep|tüketim|yük",
        "su": "su|dolul|baraj",
        "kur": "kur|dolar|usd",
    }
    basliklar = [b.strip().lower() for b in satirlar[0].split(ayrac)]
    sutun = {}
    for i, b in enumerate(basliklar[1:], 1):
        ad = next((k for k, x in ipucu.items() if re.search(x, b)), None)
        if ad:
            sutun.setdefault(ad, i)
    if not sutun:
        raise SenaryoHatasi("Başlıkta gaz, talep, su veya kur sütunu bulunamadı")
    gunler: dict[datetime, list] = {}
    for no, satir in enumerate(satirlar[1:], 2):
        tarih, huc = _TARIH.search(satir), satir.split(ayrac)
        if not tarih or len(huc) <= max(sutun.values()):
            raise SenaryoHatasi(f"{no}. satır okunamadı: {satir[:60]!r}")
        g, a, y, y2, a2, g2 = tarih.groups()
        try:
            gun = datetime(int(y or y2), int(a or a2), int(g or g2), tzinfo=TR)
        except ValueError:
            raise SenaryoHatasi(f"{no}. satırdaki tarih geçersiz") from None
        degerler = [_sayi_oku(huc[i].strip().strip("%"), no) for i in sutun.values()]
        if min(degerler) <= 0:
            raise SenaryoHatasi(f"{no}. satır: değerler sıfırdan büyük olmalı")
        gunler.setdefault(gun, []).append(degerler)
    ilk = min(gunler)
    yer = np.array([(g - ilk).days for g in sorted(gunler)])
    deger = np.array([np.mean(gunler[g], axis=0) for g in sorted(gunler)])
    tum = np.arange(yer[-1] + 1)
    return {
        "ilk_gun": ilk.isoformat(timespec="minutes"),
        "degerler": {ad: np.interp(tum, yer, deger[:, i]).tolist() for i, ad in enumerate(sutun)},
    }


# ---- Yöntemler ----
# Hepsi (geçmiş, gün sayısı) alır, gün x 24 fiyat verir. Yalnız geçmişe bakarlar.


def _gun_tipi(ilk: datetime, adet: int) -> np.ndarray:
    """0 hafta içi, 1 cumartesi veya arife, 2 pazar veya tatil."""
    return np.maximum(0, _etkin_gunler(ilk, adet) - 4)


def _etkin_gunler(ilk: datetime, adet: int) -> np.ndarray:
    gun = ilk.date()
    return np.array([tatil.etkin_gun(gun + timedelta(days=i)) for i in range(adet)])


def benzer_gun(g: Gecmis, gun: int) -> np.ndarray:
    """Salı-cuma bir önceki gün, öbür günler geçen haftanın aynı günü."""
    fiyat = list(g.fiyat)
    for i in range(gun):
        hafta_gunu = (g.son.weekday() + i) % 7
        fiyat.append(fiyat[-1] if 1 <= hafta_gunu <= 4 else fiyat[-7])
    return np.array(fiyat[-gun:])


def haftalarin_ortalamasi(g: Gecmis, gun: int) -> np.ndarray:
    """Son dört haftanın aynı gününün ortalaması."""
    hafta = min(4, len(g.fiyat) // 7)
    tipik = g.fiyat[-7 * hafta :].reshape(hafta, 7, 24).mean(axis=0)
    return tipik[np.arange(gun) % 7]


def mevsim_profili(g: Gecmis, gun: int) -> np.ndarray:
    """Gün tipi ve saate göre ortalama. Bir yıldan uzun geçmişte geçen yılın aynı ayının
    ortalaması, son sekiz haftanın düzeyine göre ölçeklenir."""
    n = len(g.fiyat)
    tip, gelecek_tip = _gun_tipi(g.ilk_gun, n), _gun_tipi(g.son, gun)
    son = np.arange(n) >= n - 56

    def profil(secim):
        genel = g.fiyat[secim].mean(axis=0)
        return np.array(
            [
                g.fiyat[secim & (tip == k)].mean(axis=0) if (secim & (tip == k)).any() else genel
                for k in range(3)
            ]
        )

    if n < 365:
        return profil(son)[gelecek_tip]
    duzey = 1.0
    if n >= 365 + 56:
        eski = g.fiyat[n - 364 - 56 : n - 364].mean()
        duzey = g.fiyat[son].mean() / eski if eski > 1 else 1.0
    aylar = np.array([(g.ilk_gun + timedelta(days=i)).month for i in range(n)])
    son_yil = np.arange(n) >= n - 365
    sonuc = np.empty((gun, 24))
    onbellek = {}
    for i in range(gun):
        ay = (g.son + timedelta(days=i)).month
        if ay not in onbellek:
            onbellek[ay] = profil(son_yil & (aylar == ay))
        sonuc[i] = onbellek[ay][gelecek_tip[i]] * duzey
    return sonuc


def regresyon(g: Gecmis, gun: int) -> np.ndarray:
    """Her saat için ayrı ridge regresyonu; çok günlük tahmin kendi tahminine dayanarak ilerler."""
    fiyat = g.fiyat[-(365 + 7) :]
    ilk_gun = g.son - timedelta(days=len(fiyat))
    haftanin_gunu = (ilk_gun.weekday() + np.arange(len(fiyat) + gun)) % 7
    seri = np.vstack([fiyat, np.empty((gun, 24))])

    def ozellik(gunler):
        dun = seri[gunler - 1]
        ortak = np.column_stack(
            [dun.mean(axis=1), dun.min(axis=1), dun.max(axis=1), dun[:, 23]]
            + [haftanin_gunu[gunler] == k for k in range(7)]
        )
        gecikme = np.stack([seri[gunler - k] for k in (1, 2, 3, 7)], axis=2)  # gün x saat x 4
        return ortak, gecikme

    n = len(fiyat)
    ortak, gecikme = ozellik(np.arange(7, n))
    modeller = []
    for saat in range(24):
        x = np.column_stack([ortak, gecikme[:, saat]])
        y = seri[7:n, saat]
        ort, sapma = x.mean(axis=0), x.std(axis=0)
        sapma[sapma < 1e-9] = 1
        z = (x - ort) / sapma
        # Ceza gözlem sayısıyla büyür; gecikmeli fiyatlar birbirine çok benzer
        katsayi = np.linalg.solve(
            z.T @ z + 0.05 * len(y) * np.eye(z.shape[1]), z.T @ (y - y.mean())
        )
        modeller.append((ort, sapma, katsayi, y.mean()))
    alt, ust = fiyat.min(), fiyat.max()
    for i in range(n, n + gun):
        ortak, gecikme = ozellik(np.array([i]))
        for saat, (ort, sapma, katsayi, y_ort) in enumerate(modeller):
            x = np.concatenate([ortak[0], gecikme[0, saat]])
            seri[i, saat] = np.clip(y_ort + (x - ort) / sapma @ katsayi, alt, ust)
    return seri[n:]


OZELLIK_GRUBU = (
    "Son günlerin fiyatı",
    "Hafta günü",
    "Tatil ve bayram",
    "Mevsim",
    "Gaz, talep, su, kur",
)


def kapsamli(g: Gecmis, gun: int, aciklama: list | None = None) -> np.ndarray:
    """Son fiyatlar, hafta günü, tatiller, mevsim ve etkenlerle saat başına ridge regresyonu.

    Üç ayrı geçmiş uzunluğuyla öğrenilen tahminlerin ortalamasıdır. `aciklama` verilirse ilk günün
    tahminini ortalamadan ayıran TL/MWh katkıları gruplarıyla eklenir."""
    sinir = (g.fiyat.min(), max(g.fiyat.max(), 1e-9))
    sonuclar, katkilar, onceki = [], [], 0
    for pencere in PENCERELER:
        if sonuclar and len(g.fiyat) <= onceki:
            break  # daha uzun geçmiş yok
        onceki = pencere
        fiyat = g.fiyat[-pencere:]
        n, ilk = len(fiyat), g.son - timedelta(days=len(fiyat))
        tarihler = [ilk.date() + timedelta(days=i) for i in range(n + gun)]
        etkin = _etkin_gunler(ilk, n + gun)
        tur = np.array([tatil.gun_turu(t) for t in tarihler])
        yil = 2 * np.pi * np.array([t.timetuple().tm_yday for t in tarihler]) / 365.25
        etken = [_etken_uzat(ad, x[-n:], gun, ilk) for ad, x in g.etken.items()]
        seri = np.vstack([fiyat, np.empty((gun, 24))])
        # Bir yıldan kısa pencerede mevsim terimi eğilimi taklit edip savrulur
        mevsim = [np.sin(yil), np.cos(yil), np.sin(2 * yil), np.cos(2 * yil)] if n > 350 else []
        takvim = [(etkin == k).astype(float) for k in range(7)]
        tatiller = [tur == tatil.DINI_BAYRAM, tur == tatil.ARIFE, np.r_[False, etkin[:-1] >= 6]]
        sabit = np.column_stack(
            [*takvim, *tatiller, *mevsim, *[np.r_[x[0], x[:-1]] for x in etken]]
        )
        grup = np.repeat([1, 2, 3, 4], [7, 3, len(mevsim), len(etken)])
        grup = np.concatenate([np.zeros(8, int), grup])

        def ozellik(gunler, seri=seri, sabit=sabit):
            dun = seri[gunler - 1]
            ortak = np.column_stack(
                [dun.mean(1), dun.min(1), dun.max(1), dun[:, 23], sabit[gunler]]
            )
            gecikme = np.stack([seri[gunler - k].T for k in (1, 2, 3, 7)], axis=2)
            return np.concatenate([gecikme, np.broadcast_to(ortak, (24, *ortak.shape))], axis=2)

        x, y = ozellik(np.arange(7, n)), fiyat[7:].T  # saat x gün x özellik
        ort, sapma = x.mean(axis=1, keepdims=True), x.std(axis=1, keepdims=True)
        sapma[sapma < 1e-9] = np.inf
        z, y_ort = (x - ort) / sapma, y.mean(axis=1)
        zt = z.transpose(0, 2, 1)
        ceza = 0.05 * z.shape[1] * np.eye(z.shape[2])
        katsayi = np.linalg.solve(zt @ z + ceza, zt @ (y - y_ort[:, None])[:, :, None])[:, :, 0]
        for i in range(n, n + gun):
            pay = (ozellik(np.array([i]))[:, 0] - ort[:, 0]) / sapma[:, 0] * katsayi
            seri[i] = np.clip(y_ort + pay.sum(axis=1), *sinir)
            if i == n:
                katkilar.append(
                    [y_ort.mean(), *(pay[:, grup == k].sum(1).mean() for k in range(5))]
                )
        sonuclar.append(seri[n:])
    if aciklama is not None:
        aciklama.extend(np.mean(katkilar, axis=0).tolist())
    return np.mean(sonuclar, axis=0)


def _etken_uzat(ad: str, x: np.ndarray, gun: int, ilk: datetime) -> np.ndarray:
    """Gelecek günlerde talep geçen haftanın aynı günü, öbür etkenler son bilinen değer sayılır."""
    uzun = list(x)
    for _ in range(gun):
        uzun.append(uzun[-7] if ad == "talep" and len(uzun) >= 7 else uzun[-1])
    return np.array(uzun)


def birlesim(g: Gecmis, gun: int) -> np.ndarray:
    """Kapsamlı model, regresyon ve dört hafta ortalamasının ortalaması; tek yöntemin hatasını yumuşatır."""
    return (kapsamli(g, gun) + regresyon(g, gun) + haftalarin_ortalamasi(g, gun)) / 3


YONTEMLER = {
    "kapsamli": ("Kapsamlı (fiyat, tatil, mevsim, etkenler)", kapsamli),
    "birlesim": ("Birleşim (üç yöntemin ortalaması)", birlesim),
    "benzer_gun": ("Benzer gün (dün veya geçen hafta)", benzer_gun),
    "haftalar": ("Son dört haftanın ortalaması", haftalarin_ortalamasi),
    "profil": ("Mevsim ve gün tipi ortalaması", mevsim_profili),
    "regresyon": ("Regresyon (son günler, hafta günü)", regresyon),
}


def _uygun_yontemler(gun_sayisi: int, ufuk: int) -> list[str]:
    adlar = ["benzer_gun", "haftalar", "profil"]
    if gun_sayisi >= RIDGE_EN_AZ_GUN and ufuk <= RIDGE_UFUK_GUN:
        adlar += ["regresyon", "kapsamli", "birlesim"]
    return adlar


# ---- Tahmin ve geriye dönük deneme ----
def _kesimler(n: int, ufuk: int, en_az: int, adet: int) -> list[int]:
    """Denemede tahminin yapıldığı günler: yalnız öncesi görülür, sonrası karşılaştırılır."""
    ilk = max(en_az, n - ufuk - 120)
    son = n - ufuk
    if son < ilk:
        return []
    return sorted({round(x) for x in np.linspace(ilk, son, min(adet, son - ilk + 1))})


def _kes(g: Gecmis, n: int) -> Gecmis:
    return replace(g, fiyat=g.fiyat[:n], etken={ad: x[:n] for ad, x in g.etken.items()})


def tahmin_et(g: Gecmis, ufuk_gun: int) -> dict:
    """Yöntemleri geçmişte dener, ortalama hatası en küçük olanla tahmin yapar."""
    n = len(g.fiyat)
    if n < EN_AZ_GUN:
        raise SenaryoHatasi(f"Tahmin için en az {EN_AZ_GUN} günlük geçmiş gerekli, bulunan {n} gün")
    if not 1 <= ufuk_gun <= 366:
        raise SenaryoHatasi("Tahmin 1 ile 366 gün arasında olmalı")
    kesimler = _kesimler(n, ufuk_gun, EN_AZ_GUN, 40 if ufuk_gun <= RIDGE_UFUK_GUN else 12)
    hatalar = {}
    if len(kesimler) >= 3:
        # Bütün yöntemler aynı günlerde karşılaştırılır
        yontemler = _uygun_yontemler(n, ufuk_gun)
        if "regresyon" in yontemler:
            uzun = [k for k in kesimler if k >= RIDGE_EN_AZ_GUN]
            if len(uzun) >= 3:
                kesimler = uzun
            else:
                yontemler = yontemler[:3]
        for ad in yontemler:
            hatalar[ad] = np.array(
                [
                    g.fiyat[k : k + ufuk_gun] - YONTEMLER[ad][1](_kes(g, k), ufuk_gun)
                    for k in kesimler
                ]
            )
    mae = {ad: float(np.abs(h).mean()) for ad, h in hatalar.items()}
    istenen = g.ayar.get("yontem")
    if istenen in YONTEMLER and istenen in _uygun_yontemler(n, ufuk_gun):
        secilen = istenen
    elif ufuk_gun > 62:  # aylar sonrası için son günlerin değil, mevsimin ortalaması anlamlıdır
        secilen = "profil"
    else:
        secilen = min(mae, key=mae.get) if mae else "haftalar"
    katki = []
    ham = (
        kapsamli(g, ufuk_gun, katki)
        if secilen == "kapsamli"
        else YONTEMLER[secilen][1](g, ufuk_gun)
    )
    carpan, etkiler = _senaryo(g)
    # Tavan yazılmadıysa fiyat geçmişte görülen aralığın dışına taşırılmaz
    tavan = g.ayar.get("tavan_tl_mwh") or max(g.fiyat.max(), g.fiyat.max() * carpan)
    taban = (
        min(0.0, g.fiyat.min()) if g.ayar.get("tavan_tl_mwh") else g.fiyat.min() * min(1, carpan)
    )
    tahmin = np.clip(ham * carpan, taban, tavan)
    sonuc = {
        "baslangic": g.son.isoformat(timespec="minutes"),
        "tahmin": tahmin.ravel().tolist(),
        "yontem": YONTEMLER[secilen][0],
        "yontemler": sorted(([YONTEMLER[ad][0], x] for ad, x in mae.items()), key=lambda x: x[1]),
        "deneme_sayisi": len(kesimler) if mae else 0,
        "mae": mae.get(secilen),
        "mae_orani": None,
        "basit_mae": mae.get("benzer_gun"),
        "p10": None,
        "p90": None,
        "kapsama": None,
        "deneme": None,
        "neden": [["Ortalama gün", katki[0]], *zip(OZELLIK_GRUBU, katki[1:], strict=True)]
        if katki
        else None,
        "senaryo": {"carpan": carpan, "etkiler": etkiler},
        "gunler": [
            tatil.ADLAR[tatil.gun_turu((g.son + timedelta(days=i)).date())] for i in range(ufuk_gun)
        ],
        "ortalamalar": _ortalamalar(g.son, tahmin),
    }
    if secilen in hatalar:
        h = hatalar[secilen]
        gercek = np.array([g.fiyat[k : k + ufuk_gun] for k in kesimler])
        ortalama = float(np.abs(gercek).mean())
        sonuc["mae_orani"] = mae[secilen] / ortalama if ortalama > 0 else None
        alt, ust = _hata_bandi(h)
        sonuc["p10"] = (
            np.minimum(tahmin, np.clip(tahmin + alt * carpan, taban, tavan)).ravel().tolist()
        )
        sonuc["p90"] = (
            np.maximum(tahmin, np.clip(tahmin + ust * carpan, taban, tavan)).ravel().tolist()
        )
        if len(h) >= 10:  # bandın gerçek başarısı: yarısından kurulur, öbür yarısında sayılır
            icinde = []
            for bir, iki in ((h[::2], h[1::2]), (h[1::2], h[::2])):
                a, b = _hata_bandi(bir)
                icinde.append(((iki >= a - 1e-9) & (iki <= b + 1e-9)).mean())
            sonuc["kapsama"] = float(np.mean(icinde))
        sonuc["deneme"] = {
            "gunler": [(g.ilk_gun + timedelta(days=k)).strftime("%d.%m") for k in kesimler],
            "gercek": gercek.mean(axis=(1, 2)).tolist(),
            "tahmin": (gercek - h).mean(axis=(1, 2)).tolist(),
            "saat_mae": np.abs(h).mean(axis=(0, 1)).tolist(),
        }
    return sonuc


def _hata_bandi(hata: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Saat başına %10 ve %90 hata; örnek az olduğu için komşu iki saatin hataları da sayılır."""
    saatlik = hata.reshape(-1, 24)
    komsu = np.concatenate([np.roll(saatlik, k, axis=1) for k in (-1, 0, 1)])
    return tuple(np.percentile(komsu, [10, 90], axis=0))


def _senaryo(g: Gecmis) -> tuple[float, list]:
    """ "Ya gaz pahalanırsa?" Etken değişimleri fiyatı esneklik üssüyle çarpar."""
    carpan, etkiler = 1.0, []
    olculen = esneklik_olc(g)
    for ad, degisim in (g.ayar.get("senaryo") or {}).items():
        if ad not in ESNEKLIK or not degisim:
            continue
        if not -0.9 <= degisim <= 5:
            raise SenaryoHatasi(f"{ETKEN_ADI[ad]} değişimi %-90 ile %500 arasında olmalı")
        e = (g.ayar.get("esneklik") or {}).get(ad, olculen.get(ad, ESNEKLIK[ad]))
        c = (1 + degisim) ** e
        carpan *= c
        etkiler.append([ETKEN_ADI[ad], degisim, e, c - 1])
    return carpan, etkiler


def esneklik_olc(g: Gecmis) -> dict[str, float]:
    """Yapıştırılan etkenlerin haftalık ortalama fiyata etkisi: logaritmaların ridge regresyonu.

    İşareti beklenenin tersi çıkan etken ölçülemedi sayılır."""
    hafta = len(g.fiyat) // 7
    if not g.etken or hafta < 26:
        return {}
    gun = 7 * hafta
    y = np.log(np.maximum(g.fiyat[-gun:].mean(axis=1).reshape(hafta, 7).mean(axis=1), 1))
    x = np.column_stack([np.log(v[-gun:].reshape(hafta, 7).mean(axis=1)) for v in g.etken.values()])
    ort, sapma = x.mean(axis=0), x.std(axis=0)
    sonuc = {}
    if (sapma > 1e-6).any():
        sapma[sapma <= 1e-6] = np.inf
        z = (x - ort) / sapma
        b = (
            np.linalg.solve(z.T @ z + 0.02 * hafta * np.eye(z.shape[1]), z.T @ (y - y.mean()))
            / sapma
        )
        for ad, e in zip(g.etken, b, strict=True):
            if e * ESNEKLIK[ad] > 0:
                sonuc[ad] = float(np.clip(e, -3, 3))
    return sonuc


def cozumle(g: Gecmis) -> dict:
    """Geçmişin yapısı: hafta günü x saat, aylar, tatiller, saatlik fark ve sıfıra yakın saatler."""
    n = len(g.fiyat)
    son = g.fiyat[-min(n, 364) :]
    ilk = g.son - timedelta(days=len(son))
    gun = (ilk.weekday() + np.arange(len(son))) % 7
    turler = np.array([tatil.gun_turu((ilk + timedelta(days=i)).date()) for i in range(len(son))])
    normal = (turler == tatil.NORMAL) & (gun < 5)
    ortalama = son.mean(axis=1)
    aylik = {}
    for i in range(n):
        aylik.setdefault((g.ilk_gun + timedelta(days=i)).strftime("%m.%y"), []).append(
            g.fiyat[i].mean()
        )
    hafta_saat = [
        son[(gun == k) & (turler == 0)].mean(axis=0).tolist()
        if ((gun == k) & (turler == 0)).any()
        else None
        for k in range(7)
    ]
    temel = ortalama[normal].mean() if normal.any() else None
    return {
        "hafta_saat": hafta_saat,
        "aylar": [[ad, float(np.mean(x))] for ad, x in aylik.items()][-24:],
        "tatiller": [
            [
                tatil.ADLAR[t],
                int((turler == t).sum()),
                float(ortalama[turler == t].mean() / temel - 1),
            ]
            for t in range(1, 5)
            if temel and (turler == t).any()
        ],
        "gun_ici_fark": float((son.max(axis=1) - son.min(axis=1)).mean()),
        "dusuk_saat_orani": float((son < 0.1 * son.mean()).mean()),
        "tavan": float(g.fiyat.max()),
        "tavanda_saat_orani": float((son >= g.fiyat.max() - 0.5).mean()),
        "esneklik": ESNEKLIK | esneklik_olc(g),
        "olculen": list(esneklik_olc(g)),
    }


def _ortalamalar(ilk: datetime, tahmin: np.ndarray) -> dict:
    """Ölçek büyüdükçe daha uzun ortalamalar: gün, hafta, ay."""
    gun = len(tahmin)
    birim = "Gün" if gun <= 14 else "Hafta" if gun <= 62 else "Ay"
    gruplar = {}
    for i, fiyat in enumerate(tahmin):
        tarih = ilk + timedelta(days=i)
        if birim == "Ay":
            ad = f"{tarih:%m.%Y}"
        elif birim == "Hafta":
            ad = f"{ilk + timedelta(days=i - i % 7):%d.%m.%Y} haftası"
        else:
            ad = f"{tarih:%d.%m.%Y}"
        gruplar.setdefault(ad, []).append(fiyat)
    satirlar = []
    for ad, gunler in gruplar.items():
        g = np.array(gunler)
        tipik = g.mean(axis=0)
        satirlar.append([ad, float(g.mean()), float(tipik.min()), float(tipik.max())])
    return {"birim": birim, "satirlar": satirlar}


def gerceklesme_orani(g: Gecmis, kaskat: Kaskat, deneme: int = 14) -> dict:
    """Bir gün önceki tahminle yapılan plan, fiyatı bilen planın gelirinin ne kadarını getirirdi?

    Son `deneme` günün her biri için, modelin ilk 24 saatindeki su ile iki plan yapılır; ikisi de
    gerçekleşen fiyatla satılır.
    """
    ilk = kaskat.santraller[0]
    if ilk.adim_saat != 1 or ilk.adim_sayisi < 24:
        raise SenaryoHatasi("Bu deneme için model saatlik ve en az 24 adım olmalı")
    n = len(g.fiyat)
    kesimler = [k for k in range(n - deneme, n) if k >= EN_AZ_GUN]
    if len(kesimler) < 5:
        raise SenaryoHatasi(f"Bu deneme için en az {EN_AZ_GUN + 5} günlük fiyat geçmişi gerekli")

    def bir_gun(fiyat):
        return replace(
            kaskat,
            santraller=tuple(
                replace(
                    s,
                    giris_m3s=s.giris_m3s[:24],
                    can_suyu_m3s=s.can_suyu_m3s[:24],
                    fiyat_tl_mwh=tuple(fiyat.tolist()),
                    rezervuar=replace(s.rezervuar, son_min_hm3=s.rezervuar.baslangic_hm3),
                )
                for s in kaskat.santraller
            ),
        )

    # Yöntem, denenen günlerden önceki verilerle seçilir
    on_secim = tahmin_et(_kes(g, kesimler[0]), 1)["yontem"]
    yontem = next(f for ad, f in YONTEMLER.values() if ad == on_secim)
    bilen, tahminli = 0.0, 0.0
    try:
        for k in kesimler:
            gercek = bir_gun(g.fiyat[k])
            bilen += planla_kaskat(gercek).gelir_tl
            plan = planla_kaskat(bir_gun(yontem(_kes(g, k), 1)[0]))
            seriler = [
                (s.turbin_m3s, s.savak_m3s) + ((s.unite,) if s.unite else ())
                for s in plan.santraller
            ]
            tahminli += simule_kaskat(gercek, seriler).gelir_tl
    except CozumYok as hata:
        raise SenaryoHatasi(f"Modelin ilk günü tek başına planlanamıyor. {hata}") from None
    if bilen <= 0:
        raise SenaryoHatasi("Denenen günlerde gelir yok, oran hesaplanamıyor")
    return {
        "oran": max(0.0, min(1.0, tahminli / bilen)),
        "gun": len(kesimler),
        "yontem": on_secim,
        "bilen_tl": bilen,
        "tahminli_tl": tahminli,
    }


def sentetik_gecmis(gun: int = 400) -> dict:
    """Uygulamayı denemek için uydurma fiyat geçmişi; gerçek piyasa verisi değildir."""
    rng = np.random.default_rng(7)
    ilk = datetime(2025, 1, 1, tzinfo=TR)
    saat = np.arange(24)
    bicim = 0.55 * np.exp(-((saat - 20) ** 2) / 12) + 0.3 * np.exp(-((saat - 9) ** 2) / 8)
    bicim -= 0.45 * np.exp(-((saat - 13) ** 2) / 9) + 0.15 * np.exp(-((saat - 4) ** 2) / 10)
    fiyat, sapma = np.empty((gun, 24)), 0.0
    etken = {"gaz": np.empty(gun), "talep": np.empty(gun), "su": np.empty(gun)}
    gaz = 1.0
    for d in range(gun):
        yil = 2 * np.pi * d / 365
        sapma = 0.8 * sapma + rng.normal(0, 130)
        tarih = ilk + timedelta(days=d)
        pazar, dini = tatil.etkin_gun(tarih.date()) == 6, tatil.gun_turu(tarih.date()) == 2
        gaz = np.clip(gaz * (1 + rng.normal(0, 0.01)), 0.6, 1.6)
        su = 0.55 + 0.25 * np.sin(yil - 0.9)
        talep = 900 + 90 * np.cos(2 * yil - 0.6) - 120 * pazar - 110 * dini + rng.normal(0, 15)
        etken["gaz"][d], etken["su"][d], etken["talep"][d] = 14000 * gaz, 100 * su, talep
        duzey = 2300 + 250 * np.cos(yil * 2 - 0.6) + 0.5 * sapma - 350 * pazar - 450 * dini
        duzey += 700 * (gaz - 1) - 500 * (su - 0.55)
        gunes = 1 + 0.5 * np.sin(yil - np.pi / 2)
        fiyat[d] = duzey * (1 + bicim * gunes * 0.8) + rng.normal(0, 90, 24)
    return {
        "ilk_gun": ilk.isoformat(timespec="minutes"),
        "fiyat_tl_mwh": np.round(np.clip(fiyat, 0, 3400), 2).ravel().tolist(),
        "etken": {
            "ilk_gun": ilk.isoformat(timespec="minutes"),
            "degerler": {ad: np.round(x, 2).tolist() for ad, x in etken.items()},
        },
        "notlar": ["Bu geçmiş uydurmadır; gerçek PTF değildir."],
        "sentetik": True,
    }
