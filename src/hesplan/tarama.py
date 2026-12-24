"""Parametre taraması, hassasiyet ve tohumlu rastgele denemeler.

Her deneme, modelin bir veya birkaç girdisi bir katsayıyla çarpılıp planın yeniden çözülmesidir.
Kurallar ve sınırlar: docs/kararlar/0031-tarama.md
"""

import copy
import math

import numpy as np

from hesplan.denetim import SenaryoHatasi, _sayi

# Anahtar: (ekrandaki ad, birim, çarpan). Santrale ait olanların değeri santral girdisinden okunur.
PARAMETRELER = {
    "akis": ("Gelen su", "kat", 1),
    "fiyat": ("Fiyat düzeyi", "kat", 1),
    "oynaklik": ("Fiyat oynaklığı", "kat", 1),
    "turbin_maks_m3s": ("En büyük türbin debisi", "m³/s", 1),
    "verim": ("En yüksek verim", "%", 100),
    "start_gideri_tl": ("Bir açılışın gideri", "TL", 1),
}
SANTRAL_GIRDISI = {"turbin_maks_m3s", "verim", "start_gideri_tl"}
RASTGELE = ("akis", "fiyat")
EN_AZ_DENEME, EN_COK_DENEME = 10, 2000


def _yer(model: dict, ad: str, sira: int) -> dict:
    santral = model["santraller"][sira]["santral"]
    if (santral.get("makine") or {}).get("uniteler"):
        raise SenaryoHatasi("Üniteler tek tek yazıldıysa debi, verim ve açılış gideri taranamaz")
    if ad != "start_gideri_tl":
        return santral
    if not santral.get("makine"):
        raise SenaryoHatasi("Açılış gideri için önce türbin tipini seçin")
    return santral["makine"]


def deger(model: dict, ad: str, kat: float, sira: int = 0) -> float:
    """Katsayının ekranda gösterilen karşılığı."""
    if ad not in SANTRAL_GIRDISI:
        return kat
    return _yer(model, ad, sira).get(ad, 0) * kat * PARAMETRELER[ad][2]


def uygula(model: dict, katlar: dict[str, float], sira: int = 0) -> dict:
    """Girdileri katsayılarla çarpılmış yeni model; verilen model değişmez."""
    yeni = copy.deepcopy(model)
    for ad, kat in katlar.items():
        if ad not in PARAMETRELER:
            raise SenaryoHatasi(f"Bilinmeyen parametre: {ad}")
        _sayi(PARAMETRELER[ad][0], kat)
        if kat < 0:
            raise SenaryoHatasi(f"{PARAMETRELER[ad][0]}: katsayı negatif olamaz")
        if ad == "akis":  # dereden bırakılması gereken can suyu yasal miktardır, akışla değişmez
            for s in yeni["santraller"]:
                s["giris_m3s"] = [x * kat for x in s["giris_m3s"]]
        elif ad == "fiyat":
            yeni["fiyat_tl_mwh"] = [x * kat for x in yeni["fiyat_tl_mwh"]]
        elif ad == "oynaklik":  # ortalama fiyat aynı kalır, ondan sapmalar büyür veya küçülür
            p = yeni["fiyat_tl_mwh"]
            ort = math.fsum(p) / len(p)
            yeni["fiyat_tl_mwh"] = [ort + kat * (x - ort) for x in p]
        else:
            yer = _yer(yeni, ad, sira)
            if ad == "start_gideri_tl" and not yer.get(ad):
                raise SenaryoHatasi("Açılış gideri sıfır; katla değişmez. Önce bir değer yazın")
            yer[ad] = yer[ad] * kat
    return yeni


def ornekle(adet: int, tohum: int, sapma: dict[str, float], korelasyon: float) -> list[dict]:
    """Ortalaması 1 olan lognormal akış ve fiyat katsayıları.

    `sapma`: standart sapma / ortalama. `korelasyon`: katsayıların logaritmaları arasındaki
    doğrusal korelasyon. Aynı tohum aynı katsayıları verir; ilk n deneme `adet`ten bağımsızdır."""
    if not isinstance(adet, int) or not EN_AZ_DENEME <= adet <= EN_COK_DENEME:
        raise SenaryoHatasi(f"Deneme sayısı {EN_AZ_DENEME} ile {EN_COK_DENEME} arasında olmalı")
    if not isinstance(tohum, int) or isinstance(tohum, bool) or tohum < 0:
        raise SenaryoHatasi("Tohum sıfır veya daha büyük bir tam sayı olmalı")
    _sayi("Korelasyon", korelasyon)
    if not -1 <= korelasyon <= 1:
        raise SenaryoHatasi("Korelasyon -1 ile 1 arasında olmalı")
    s = []
    for ad in RASTGELE:
        x = sapma[ad]
        _sayi(PARAMETRELER[ad][0], x)
        if not 0 <= x <= 2:
            raise SenaryoHatasi(f"{PARAMETRELER[ad][0]}: belirsizlik %0 ile %200 arasında olmalı")
        s.append(math.sqrt(math.log(1 + x * x)))
    z = np.random.Generator(np.random.PCG64(tohum)).standard_normal((adet, 2))
    z[:, 1] = korelasyon * z[:, 0] + math.sqrt(1 - korelasyon**2) * z[:, 1]
    kat = np.exp(z * s - np.square(s) / 2)
    return [dict(zip(RASTGELE, satir, strict=True)) for satir in kat.tolist()]


def dagilim(degerler: list[float], bolme: int = 20) -> dict:
    """Denemelerin özeti. P90: denemelerin %90'ında aşılan değer."""
    x = np.array(degerler, float)
    if len(x) < 2:
        raise SenaryoHatasi("Dağılım için en az iki çözülmüş deneme gerekir")
    p90, p50, p10 = np.percentile(x, [10, 50, 90])
    sapma = float(x.std(ddof=1))
    adet, sinir = np.histogram(x, bins=bolme if x.max() > x.min() else 1)
    return {
        "adet": len(x),
        "ortalama": float(x.mean()),
        "sapma": sapma,
        "ortalama_hatasi": sapma / math.sqrt(len(x)),
        "p90": float(p90),
        "p50": float(p50),
        "p10": float(p10),
        "sinir": sinir.tolist(),
        "sayi": adet.tolist(),
    }
