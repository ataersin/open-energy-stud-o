"""Ölçümü olmayan bir dere için yağış ve sıcaklıktan yaklaşık aylık akış.

Kurallar ve kaynaklar: docs/kararlar/0007-harita.md
"""

import math

from hesplan import havza_verimi
from hesplan.denetim import SenaryoHatasi, _sayi

AY_GUN = (31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
SICAKLIK_DUSUSU = 6.5 / 1000  # derece/m
ZEMIN_KAPASITESI_MM = 120
KUSAK_FARKI = (-4, -2, 0, 2, 4)  # derece; havzanın yüksek ve alçak kesimleri, yaklaşık +-600 m
YERALTI_PAYI = 0.4  # zeminden taşan suyun yeraltına inen kısmı
YERALTI_BOSALMA = 0.15  # yeraltı deposunun ayda boşalan payı
HIZLI_BOSALMA = 0.7  # hızlı akışın oluştuğu ay dereye ulaşan payı
AY_DILIMI = 10  # zemin nemi ay içinde bu kadar parçada izlenir
BELIRSIZLIK = 0.4  # yıllık akışın kabul edilen göreli belirsizliği


def turc_buharlasma_mm(yagis_mm: float, sicaklik: float) -> float:
    """Yıllık gerçek buharlaşma (Turc): P / sqrt(0,9 + (P/L)^2), L = 300 + 25T + 0,05T^3."""
    if yagis_mm <= 0:
        return 0.0
    t = max(0.0, sicaklik)
    sinir = 300 + 25 * t + 0.05 * t**3
    return min(yagis_mm, yagis_mm / math.sqrt(0.9 + (yagis_mm / sinir) ** 2))


def _thornthwaite_mm(sicaklik: list[float], enlem: float) -> list[float]:
    """Aylık olası buharlaşma; gün uzunluğu ay ortasının güneş açısından."""
    isi = sum((max(0.0, t) / 5) ** 1.514 for t in sicaklik)
    if isi <= 0:
        return [0.0] * 12
    us = 6.75e-7 * isi**3 - 7.71e-5 * isi**2 + 1.792e-2 * isi + 0.49239
    sonuc = []
    for ay, t in enumerate(sicaklik):
        gun = 15 + 30.4 * ay
        egim = 0.409 * math.sin(2 * math.pi * gun / 365 - 1.39)
        aci = math.acos(max(-1.0, min(1.0, -math.tan(math.radians(enlem)) * math.tan(egim))))
        saat = 24 / math.pi * aci
        sonuc.append(16 * (10 * max(0.0, t) / isi) ** us * saat / 12 * AY_GUN[ay] / 30)
    return sonuc


def _kusak_akisi(yagis_mm: list[float], sicaklik: list[float], enlem: float) -> list[float]:
    """Tek yükseklik kuşağının aylık akış biçimi: kar, zemin nemi, hızlı akış ve yeraltı deposu.

    Zemin dolmadan da akış olur: yağışın dereye giden payı, zeminin doluluk oranı kadardır. Bu
    pay olmazsa sonbahar yağmurunun tamamı zeminde kalır ve ekim, kasım gerçeğinden kuru çıkar."""
    pet = _thornthwaite_mm(sicaklik, enlem)
    kar, zemin, hizli, yeralti = 0.0, ZEMIN_KAPASITESI_MM / 2, 0.0, 0.0
    bicim = [0.0] * 12
    for _ in range(30):  # başlangıç koşulu unutulana dek aynı yıl tekrarlanır
        for ay, t in enumerate(sicaklik):
            kar_orani = min(1.0, max(0.0, (3 - t) / 4))  # -1 derecede tamamı, 3 derecede hiçbiri
            kar += yagis_mm[ay] * kar_orani
            erime = kar * min(1.0, max(0.0, t / 6))
            kar -= erime
            su = (yagis_mm[ay] * (1 - kar_orani) + erime) / AY_DILIMI
            fazla = 0.0
            for _ in range(AY_DILIMI):
                akan = su * zemin / ZEMIN_KAPASITESI_MM
                zemin = max(0.0, zemin + su - akan - pet[ay] / AY_DILIMI)
                fazla += akan + max(0.0, zemin - ZEMIN_KAPASITESI_MM)
                zemin = min(zemin, ZEMIN_KAPASITESI_MM)
            hizli += (1 - YERALTI_PAYI) * fazla
            yeralti += YERALTI_PAYI * fazla
            bicim[ay] = HIZLI_BOSALMA * hizli + YERALTI_BOSALMA * yeralti
            hizli *= 1 - HIZLI_BOSALMA
            yeralti *= 1 - YERALTI_BOSALMA
    return bicim


def aylik_akis(
    yagis_mm: list[float],
    sicaklik: list[float],
    enlem: float,
    alan_km2: float,
    boylam: float | None = None,
    noktalar: list[tuple[float, float]] | None = None,
    ortalama_kot_m: float | None = None,
    hucre_yagisi: bool = True,
) -> dict:
    """Aylık ortalama debi (m3/s). Aylara dağılım, kar ve zemin nemini izleyen aylık su bütçesinden gelir.

    Boylam verilirse yıllık toplam, havzanın DSİ'ce yayımlanan ortalama akışından bulunur (0042);
    verilmezse veya yer Türkiye dışındaysa yağıştan (Turc). Hiç yağış yoksa akış da yoktur.
    Yağış alanına yayılmış noktalar ve alanın ortalama kotu da verilirse tek yer yerine bütün alan
    kullanılır (0045); `hucre_yagisi` yağışın 50 km'lik hücre verisi olup olmadığıdır. Havza
    ortalaması yazılan yağıştan çok akış verirse `yagistan_cok` doğrudur: ya yağış düşük yazılmıştır
    ya da havza dışarıdan (kaynak, kar rüzgârı, su aktarımı) besleniyordur."""
    for ad, seri in (("Aylık yağış", yagis_mm), ("Aylık sıcaklık", sicaklik)):
        if len(seri) != 12:
            raise SenaryoHatasi(f"{ad} 12 değer olmalı")
        for x in seri:
            _sayi(ad, x)
    if min(yagis_mm) < 0:
        raise SenaryoHatasi("Aylık yağış negatif olamaz")
    if not alan_km2 > 0:
        raise SenaryoHatasi("Yağış alanı pozitif olmalı")
    yillik = sum(yagis_mm)
    ort = sum(t * g for t, g in zip(sicaklik, AY_GUN, strict=True)) / sum(AY_GUN)
    turc_mm = yillik - turc_buharlasma_mm(yillik, ort)
    havza = None
    if boylam is not None and yillik > 0:
        if noktalar and ortalama_kot_m is not None:
            havza = havza_verimi.havza_akisi(noktalar, turc_mm, ortalama_kot_m, hucre_yagisi)
        else:
            havza = havza_verimi.akis_derinligi(enlem, boylam, turc_mm)
    akis_mm = havza["akis_mm"] if havza else turc_mm
    alt, ust = havza_verimi.ARALIK if havza else (1 - BELIRSIZLIK, 1 + BELIRSIZLIK)

    bicim = [0.0] * 12
    for fark in KUSAK_FARKI:
        for ay, x in enumerate(_kusak_akisi(yagis_mm, [t + fark for t in sicaklik], enlem)):
            bicim[ay] += x
    toplam = sum(bicim)
    paylar = (
        [b / toplam for b in bicim]
        if toplam > 1e-9
        else [p / yillik for p in yagis_mm]
        if (yillik > 0)
        else [1 / 12] * 12
    )
    debi = [
        akis_mm * pay / 1000 * alan_km2 * 1e6 / (gun * 86400)
        for pay, gun in zip(paylar, AY_GUN, strict=True)
    ]
    return {
        "debi_m3s": debi,
        "ortalama_m3s": akis_mm / 1000 * alan_km2 * 1e6 / (sum(AY_GUN) * 86400),
        "yagis_mm": yillik,
        "sicaklik": ort,
        "akis_mm": akis_mm,
        "akis_orani": akis_mm / yillik if yillik > 0 else 0.0,
        "turc_mm": turc_mm,
        "yagistan_cok": akis_mm > yillik,
        "havza": havza,
        "alt_kat": alt,
        "ust_kat": ust,
    }


def sicaklik_tasi(sicaklik: list[float], olcum_kotu: float, hedef_kot: float) -> list[float]:
    """Sıcaklığı havzanın ortalama yüksekliğine taşır: 1000 m'de 6,5 derece."""
    return [t - SICAKLIK_DUSUSU * (hedef_kot - olcum_kotu) for t in sicaklik]


def hat_kaybi(guc_mw: float, uzunluk_km: float, gerilim_kv: float, cos_fi: float = 0.95) -> float:
    """Üç fazlı hatta tam güçteki kaybın güce oranı: 3 I^2 R L / P."""
    direnc = 0.12 if gerilim_kv < 100 else 0.06 if gerilim_kv < 300 else 0.03  # ohm/km, kabul
    akim = guc_mw * 1e6 / (math.sqrt(3) * gerilim_kv * 1e3 * cos_fi)
    return 3 * akim**2 * direnc * uzunluk_km / (guc_mw * 1e6) if guc_mw > 0 else 0.0
