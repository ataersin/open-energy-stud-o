"""Doğal suyun özellikleri ve üretime etkisi: sıcaklık, kum, çözünmüş gaz, buz.

Kurallar, kaynaklar ve kabuller: docs/kararlar/0015-su-ozellikleri.md
"""

import math

import numpy as np

from hesplan.denetim import SenaryoHatasi, _sayi
from hesplan.fizibilite import AY, ay_serisi
from hesplan.risk import tutma_orani
from hesplan.senaryo import Santral
from hesplan.su_yolu import SU_KG_M3, G, kayiplar, viskozite

AY_SAAT = np.bincount(AY) * 24.0
KUM_KG_M3 = 2650.0
# Dere sıcaklığının hava sıcaklığına bağlanması (Mohseni biçimi): en az, en çok, orta, diklik
DERE = (0.8, 26.2, 13.3, 0.18)
DERIN_AGIZ = 0.4  # derin su alma ağzında mevsim salınımının kalan payı
# Aşınmanın ölçek noktası: Jhimruk HES, bir ünitede 6.900 ton kum, en iyi noktada %4 verim kaybı
OLCEK_KAYIP, OLCEK_TON, OLCEK_DEBI = 0.04, 6900.0, 7.05 / 3
OLCEK_YUK = OLCEK_TON * 1000 / (OLCEK_DEBI * 3600)  # kg saat / m3
OLCEK_DUSU, OLCEK_TANE_MM, OLCEK_SERT = 205.0, 0.1, 0.83
DUSU_USSU = 1.7  # aşınma hızın 3,4. kuvvetiyle, hız düşünün kareköküyle artar
EN_COK_KAYIP = 0.25
EN_UZUN_ARALIK = 15
KAPLAMA = {"celik": ("Kaplamasız paslanmaz çelik", 1.0), "kaplama": ("Sert kaplama", 0.2)}


def yogunluk(sicaklik_c):
    """Saf suyun yoğunluğu, kg/m3 (Kell; 0-40 derece, hava basıncında)."""
    t = np.asarray(sicaklik_c, float)
    pay = (
        999.83952
        + 16.945176 * t
        - 7.9870401e-3 * t**2
        - 46.170461e-6 * t**3
        + 105.56302e-9 * t**4
        - 280.54253e-12 * t**5
    )
    return pay / (1 + 16.879850e-3 * t)


def karisim_yogunlugu(su_kg_m3: float, kum_kg_m3: float) -> float:
    """Bir metreküpünde kum_kg_m3 kum taşıyan suyun yoğunluğu, kg/m3."""
    return su_kg_m3 + kum_kg_m3 * (1 - su_kg_m3 / KUM_KG_M3)


def yercekimi(enlem: float, kot_m: float) -> float:
    """Yerçekimi, m/s2 (GRS80 enlem formülü ve kot düzeltmesi)."""
    s = math.sin(math.radians(enlem)) ** 2
    g0 = 9.7803267715 * (1 + 0.001931851353 * s) / math.sqrt(1 - 0.0066943800229 * s)
    return g0 - 3.086e-6 * kot_m


def buhar_basinci_pa(sicaklik_c: float) -> float:
    return 610.94 * math.exp(17.625 * sicaklik_c / (sicaklik_c + 243.04))


def hava_basinci_pa(kot_m: float) -> float:
    return 101325 * (1 - 2.25577e-5 * kot_m) ** 5.25588


def oksijen_mg_l(sicaklik_c: float, kot_m: float = 0.0) -> float:
    """Havayla dengedeki suyun çözünmüş oksijeni, mg/L (Benson-Krause)."""
    t = sicaklik_c + 273.15
    ln = -139.34411 + 1.575701e5 / t - 6.642308e7 / t**2 + 1.2438e10 / t**3 - 8.621949e11 / t**4
    return math.exp(ln) * hava_basinci_pa(kot_m) / 101325


def dere_sicakligi(hava_c, derin: bool = False) -> np.ndarray:
    """Aylık hava sıcaklığından su sıcaklığı. Derin ağızda salınım küçülür."""
    en_az, en_cok, orta, dik = DERE
    t = en_az + (en_cok - en_az) / (1 + np.exp(dik * (orta - np.asarray(hava_c, float))))
    return t.mean() + DERIN_AGIZ * (t - t.mean()) if derin else t


def en_yuksek_kurulum_m(tip: str, dusu_m: float, sicaklik_c: float, kot_m: float) -> float | None:
    """Kavitasyon olmadan türbinin kuyruk suyundan ne kadar yukarı konabileceği, m. Eksi ise altta."""
    if tip == "francis":
        sigma = 1.2715 * (1.924 / dusu_m**0.512) ** 1.41
    elif tip in ("kaplan", "uskur"):
        sigma = 1.5241 * (2.294 / dusu_m**0.486) ** 1.46
    else:
        return None  # Pelton ve çapraz akışlı türbin havada döner
    ro = float(yogunluk(sicaklik_c))
    return (hava_basinci_pa(kot_m) - buhar_basinci_pa(sicaklik_c)) / (ro * G) - sigma * dusu_m


def asinma(yuk_kg_saat_m3, dusu_m: float, tane_mm: float, sert: float, malzeme: float = 1.0):
    """Taşınan kumun en iyi noktadaki verimden götürdüğü pay. Yük: derişim x çalışma saati."""
    oran = yuk_kg_saat_m3 / OLCEK_YUK * tane_mm / OLCEK_TANE_MM * sert / OLCEK_SERT
    return OLCEK_KAYIP * oran * (dusu_m / OLCEK_DUSU) ** DUSU_USSU * malzeme


def onarim_plani(yillik_kayip: float, gelir_tl: float, onarim_tl: float) -> dict:
    """Aşınma her yıl aynı hızda büyürse, kaç yılda bir onarmak en ucuz?"""
    yillar = list(range(1, EN_UZUN_ARALIK + 1))
    kayip = [gelir_tl * _ortalama_kayip(yillik_kayip, n) for n in yillar]
    onarim = [onarim_tl / n for n in yillar]
    en_iyi = int(np.argmin(np.add(kayip, onarim)))
    return {"yil": yillar, "kayip_tl": kayip, "onarim_tl": onarim, "en_iyi_yil": yillar[en_iyi]}


def _ortalama_kayip(yillik: float, n: int) -> float:
    """n yılda bir sıfırlanan kaybın ortalaması; kayıp EN_COK_KAYIP'ta durur."""
    son = yillik * n
    if son <= EN_COK_KAYIP:
        return son / 2
    return EN_COK_KAYIP * (1 - EN_COK_KAYIP / (2 * son))


SINIRLAR = {
    "kot_m": ("Santralin kotu", 0, 5000),
    "enlem": ("Enlem", -90, 90),
    "kum_mg_l": ("Akarsudaki kum ve mil", 0, 100_000),
    "tane_mm": ("Ortanca tane boyu", 0.001, 5),
    "sert_oran": ("Sert mineral payı", 0, 1),
    "cokeltim_orani": ("Çökeltim havuzunun tuttuğu pay", 0, 1),
    "buz_gun": ("Buz yüzünden durulan gün", 0, 120),
    "onarim_tl": ("Bir onarımın gideri", 0, 1e12),
    "olcek": ("Aşınma düzeltme çarpanı", 0, 20),
}


def incele(g: dict) -> dict:
    """Su özellikleri ekranının bütün sonuçları."""
    for ad, (yazi, alt, ust) in SINIRLAR.items():
        _sayi(yazi, g[ad])
        if not alt <= g[ad] <= ust:
            raise SenaryoHatasi(f"{yazi} {alt:g} ile {ust:g} arasında olmalı")
    santral = Santral(**g["santral"])
    makine, tam, dusu = santral.makine, santral.turbin_maks_m3s, santral.net_dusu_m
    akis = np.array(g["akis_m3s"], float)
    ay_serisi(akis)  # biçim denetimi
    if g.get("su_c"):
        su_c = np.array(g["su_c"], float)
    else:
        su_c = dere_sicakligi(g["hava_c"], g.get("derin") is True)
    if su_c.shape != (12,) or not (np.isfinite(su_c) & (su_c >= 0) & (su_c <= 40)).all():
        raise SenaryoHatasi("Aylık su sıcaklığı 0 ile 40 derece arasında 12 sayı olmalı")

    # Ay ortalaması akışla üretim; fazla su savaktan gider
    ort = float(np.average(akis, weights=AY_SAAT))
    q = np.clip(akis - np.minimum(akis, g.get("can_suyu_orani", 0.1) * ort), 0, tam)
    saat = q / tam * AY_SAAT  # tam yüke çevrilmiş çalışma
    if saat.sum() <= 0:
        raise SenaryoHatasi("Türbine su kalmıyor. Aylık akışı denetleyin")
    boru = makine is not None and makine.boru_capi_m is not None

    def boru_akisi(t):
        if not boru:
            return None
        return kayiplar(
            tam / makine.boru_adedi,
            makine.boru_capi_m,
            makine.boru_boyu_m,
            makine.boru_puruzlulugu_mm,
            makine.yerel_kayip_k,
            float(t),
        )

    temel = boru_akisi(15.0)
    kayip15 = temel["surtunme_m"] + temel["yerel_m"] + makine.isale_kaybi(tam) if boru else 0.0
    net = dusu - (kayip15 if boru else makine.boru_kaybi_m if makine else 0.0)
    if net <= 0:
        raise SenaryoHatasi("Boru kaybı düşünün tamamını alıyor")
    mw = SU_KG_M3 * G * tam * net * santral.satis_verimi / 1e6
    enerji = mw * saat
    toplam = float(enerji.sum())

    # Kum: derişim debiyle orantılı; önce göl, sonra çökeltim havuzu tutar
    hacim = g["rezervuar"]["maks_hm3"]
    tutma = tutma_orani(hacim / (ort * 31.536)) if ort > 0 else 0.0
    gecen = (1 - tutma) * (1 - g["cokeltim_orani"])
    ham = g["kum_mg_l"] * akis * (akis @ AY_SAAT) / (akis**2 @ AY_SAAT)  # debi ağırlıklı ortalama
    kum = ham * gecen / 1000  # kg/m3, türbinde
    tane = max(0.002, g["tane_mm"] * gecen)
    yuk = float(kum @ saat)
    malzeme = KAPLAMA[g.get("kaplama", "celik")][1] * g["olcek"]
    birim = float(asinma(1.0, dusu, tane, g["sert_oran"], malzeme))
    yillik = birim * yuk
    fiyat = g["ortalama_fiyat_tl_mwh"]
    gelir = toplam * fiyat
    onarim = onarim_plani(yillik, gelir, g["onarim_tl"])
    aralik = g.get("onarim_yil") or onarim["en_iyi_yil"]
    asinma_ort = _ortalama_kayip(yillik, aralik)

    ro = yogunluk(su_c)
    agirlik = enerji / toplam
    yer = yercekimi(g["enlem"], g["kot_m"])
    aylar = []
    for ay in range(12):
        t = float(su_c[ay])
        b = boru_akisi(t)
        aylar.append(
            {
                "su_c": t,
                "yogunluk_kg_m3": float(ro[ay]),
                "viskozite_mm2_s": 1e6 * viskozite(t),
                "oksijen_mg_l": oksijen_mg_l(t, g["kot_m"]),
                "kum_mg_l": float(ham[ay]),
                "turbin_kum_mg_l": float(1000 * kum[ay]),
                "kurulum_m": en_yuksek_kurulum_m(
                    makine.turbin_tipi if makine else "", net, t, g["kot_m"]
                ),
                "reynolds": b and b["reynolds"],
                "f": b and b["f"],
                "kayip_m": b and b["surtunme_m"] + b["yerel_m"],
                "enerji_mwh": float(enerji[ay]),
            }
        )
    surtunme = 0.0
    if boru:
        surtunme = float(agirlik @ np.array([(kayip15 - a["kayip_m"]) / net for a in aylar]))
    buz = _buz_payi(su_c, enerji, g["buz_gun"])
    etkiler = [
        ("Kum: çark ve kanat aşınması", -asinma_ort),
        ("Buz: su alma ağzının tıkanması", -buz),
        ("Yerçekiminin 9,81'den farkı", yer / G - 1),
        ("Sıcaklık: suyun yoğunluğu", float(agirlik @ (ro / SU_KG_M3 - 1))),
        ("Sıcaklık: boru sürtünmesi", surtunme),
        ("Kum: suyun ağırlaşması", float(agirlik @ kum) * (1 - SU_KG_M3 / KUM_KG_M3) / SU_KG_M3),
    ]
    ortalama_ro = float(agirlik @ [karisim_yogunlugu(r, k) for r, k in zip(ro, kum, strict=True)])
    # Kirli suda bir saat çalışmanın bedeli: onarıma kadar taşınacak verim kaybı
    durma = None
    if birim > 0 and gelir > 0:
        durma = mw * fiyat / (birim * gelir * aralik / 2) * 1000
    return {
        "aylar": aylar,
        "enerji_mwh": toplam,
        "gelir_tl": gelir,
        "etkiler": [
            {"ad": ad, "oran": o, "enerji_mwh": o * toplam, "gelir_tl": o * gelir}
            for ad, o in etkiler
        ],
        "yillik_asinma": yillik,
        "ortalama_asinma": asinma_ort,
        "tutma": tutma,
        "turbin_kum_ton_yil": float((kum * q * AY_SAAT).sum() * 3.6),
        "turbin_tane_mm": tane,
        "onarim": onarim,
        "onarim_yil": aralik,
        "durma_mg_l": durma,
        "hiz_m_s": temel["hiz_m_s"] if boru else None,
        "boru_kaybi_15_m": kayip15 if boru else None,
        "buz_aylari": [i for i in range(12) if (g.get("hava_c") or [9] * 12)[i] < 0],
        "model": {
            "su_sicakligi_c": round(float(agirlik @ su_c), 1),
            "asinma_kaybi_orani": round(min(0.3, asinma_ort), 5),
            "su_agirligi_orani": round(ortalama_ro * yer / (SU_KG_M3 * G), 5),
        },
    }


def _buz_payi(su_c, enerji, gun: float) -> float:
    """Durulan günler en soğuk aylardan başlayarak dağıtılır; kaybolan üretimin yıla oranı."""
    kalan, kayip = float(gun), 0.0
    for ay in np.argsort(su_c, kind="stable"):
        gunler = AY_SAAT[ay] / 24
        n = min(kalan, gunler)
        kayip += enerji[ay] * n / gunler
        kalan -= n
    return kayip / float(np.sum(enerji))
