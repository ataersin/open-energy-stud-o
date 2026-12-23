"""Göl ve kuyruksuyu kotları, karakteristik kotlar ve aylık işletme bandı (kural eğrisi).

Yöntem ve sınırları: docs/kararlar/0021-kotlar-ve-kural-egrisi.md
Hacim hm3, debi m3/s, kot m. 1 m3/s bir günde 0,0864 hm3 eder.
"""

import math

import numpy as np

from hesplan.denetim import SenaryoHatasi, _sayi
from hesplan.fizibilite import AY, ay_serisi
from hesplan.su_yolu import G

HM3_GUN = 0.0864
ALT_ADIM = 6  # benzetim adımı 4 saat
VARSAYILAN = {
    "kurak_orani": 0.6,
    "sulu_orani": 1.5,
    "guvenli_pay": 0.7,
    "manning": 0.035,
    "dere_egimi": 0.005,
}


def kural_egrisi(akis, can, tur_maks, en_az, en_cok, kurak=0.6, sulu=1.5, pay=0.7) -> dict:
    """Yılın her günü için gölün alt ve üst sınırı, hm3.

    Alt sınır: kurak yılda bile güvenli debiyi yıl boyu vermeye yetecek en az su. Güvenli debi,
    gölün kurak yılda sağlayabildiği en büyük sabit debinin `pay` kadarıdır.
    Üst sınır: sulu yılda tam yükle çalışırken gölün taşmaması için bırakılacak boşluk."""
    az, cok = akis * kurak, akis * sulu
    can_az = np.minimum(can, az)

    def alt(debi):
        v = np.full(365, float(en_az))
        for t in range(2 * 365 - 1, -1, -1):  # ikinci tur yılı kapatır
            i = t % 365
            v[i] = max(en_az, v[(i + 1) % 365] + (debi + can_az[i] - az[i]) * HM3_GUN)
        return v

    a, b = 0.0, min(tur_maks, float((az - can_az).mean()))
    if alt(b).max() > en_cok:
        for _ in range(40):
            orta = (a + b) / 2
            a, b = (orta, b) if alt(orta).max() <= en_cok else (a, orta)
        b = a
    guvenli = pay * b
    altlar, ust = alt(guvenli), np.full(365, float(en_cok))
    for t in range(2 * 365 - 1, -1, -1):
        i = t % 365
        bosluk = (cok[i] - can[i] - tur_maks) * HM3_GUN
        ust[i] = min(en_cok, max(en_az, ust[(i + 1) % 365] - bosluk))
    return {
        "alt": altlar,
        "ust": np.maximum(ust, altlar),
        "guvenli_m3s": guvenli,
        "en_cok_guvenli_m3s": b,
    }


def isletme(akis, can, tur_maks, en_az, en_cok, egri, bas) -> dict:
    """Bandı izleyen yıl: üst sınırda tam yük, alt sınırda güvenli debi, arada orantılı."""
    v, saniye = float(bas), 86400 / ALT_ADIM / 1e6
    hacim, turbin, savak = np.zeros(365), np.zeros(365), np.zeros(365)
    guvenli = min(egri["guvenli_m3s"], tur_maks)
    for tur in range(2):  # ilk yıl başlangıcın etkisini siler
        for i in range(365):
            alt, ust = egri["alt"][i], egri["ust"][i]
            hacim[i], topla_t, topla_s = v, 0.0, 0.0
            for _ in range(ALT_ADIM):
                if v >= ust:
                    q = tur_maks
                elif v > alt:
                    q = guvenli + (tur_maks - guvenli) * (v - alt) / (ust - alt)
                else:
                    q = (
                        guvenli * (v - en_az) / (alt - en_az)
                        if alt > en_az
                        else min(guvenli, akis[i])
                    )
                var = (v - en_az) / saniye + akis[i] - min(can[i], akis[i])
                q = min(q, max(0.0, var))
                v = en_az + (var - q) * saniye
                if v > en_cok:
                    topla_s += (v - en_cok) / saniye
                    v = en_cok
                topla_t += q
            turbin[i], savak[i] = topla_t / ALT_ADIM, topla_s / ALT_ADIM
    return {"hacim": hacim, "turbin": turbin, "savak": savak, "can": np.minimum(can, akis)}


def dere_derinligi(debi, genislik_m: float, egim: float, manning: float):
    """Dikdörtgen kesitte düzgün akım derinliği (Manning), m."""
    y = np.r_[0, np.geomspace(1e-3, 60, 1500)]
    alan = genislik_m * y
    q = alan * (alan / (genislik_m + 2 * y)) ** (2 / 3) * math.sqrt(egim) / manning
    return np.interp(debi, q, y)


def batiklik(debi: float, cap: float, simetrik: bool = False) -> float:
    """Su alma ağzında hava emen girdap oluşmaması için ağız üstünde gereken su, m (Gordon)."""
    froude = 4 * debi / math.pi / cap**2 / math.sqrt(G * cap)
    return (1.70 if simetrik else 2.27) * froude * cap


def _egri(g) -> tuple[np.ndarray, np.ndarray]:
    try:
        v, z = np.asarray(g["gol_egrisi"], float).T
    except (ValueError, TypeError, KeyError):
        raise SenaryoHatasi("Göl eğrisi [hacim, seviye] noktalarından oluşmalı") from None
    if len(v) < 2 or (np.diff(v) <= 0).any() or (np.diff(z) <= 0).any():
        raise SenaryoHatasi("Göl eğrisinde hacim ve seviye birlikte artmalı")
    return v, z


def _temel(g: dict):
    akis = ay_serisi(g["akis_m3s"])
    can = np.minimum(g.get("can_suyu_orani", 0.1) * akis.mean(), akis)
    r = g["rezervuar"]
    en_az, en_cok, tur = r["min_hm3"], r["maks_hm3"], g["turbin_maks_m3s"]
    kurak = g.get("kurak_orani", VARSAYILAN["kurak_orani"])
    sulu = g.get("sulu_orani", VARSAYILAN["sulu_orani"])
    pay = g.get("guvenli_pay", VARSAYILAN["guvenli_pay"])
    for ad, x, alt, ust in (
        ("Güvenli debi payı", pay, 0, 1),
        ("Kurak yılın ortalamaya oranı", kurak, 0.05, 1),
        ("Sulu yılın ortalamaya oranı", sulu, 1, 5),
        ("Türbin debisi", tur, 1e-3, 1e5),
        ("En çok hacim", en_cok, 0, 1e6),
    ):
        _sayi(ad, x)
        if not alt <= x <= ust:
            raise SenaryoHatasi(f"{ad} {alt:g} ile {ust:g} arasında olmalı")
    if not 0 <= en_az <= en_cok:
        raise SenaryoHatasi("En az hacim, en çok hacmi geçemez")
    return akis, can, tur, en_az, en_cok, kurak, sulu, pay


def bant(g: dict) -> dict:
    """Yalnız kural eğrisi: üretim planı bu bandı kullanır."""
    akis, can, tur, en_az, en_cok, kurak, sulu, pay = _temel(g)
    return kural_egrisi(akis, can, tur, en_az, en_cok, kurak, sulu, pay)


def kotlar(g: dict) -> dict:
    akis, can, tur, en_az, en_cok, kurak, sulu, pay = _temel(g)
    v, z = _egri(g)
    taban = g.get("dere_kotu_m") or 0.0

    def kot(hacim):
        return taban + np.interp(hacim, v, z)

    egri = kural_egrisi(akis, can, tur, en_az, en_cok, kurak, sulu, pay)
    # Kuyruksuyu: modeldeki düşü, ortalama akıştaki su yüzeyine göredir
    gen = g.get("dere_genisligi_m") or round(4.8 * math.sqrt(max(tur, akis.mean())), 1)
    egim, n = (g.get(k) or VARSAYILAN[k] for k in ("dere_egimi", "manning"))
    for ad, x, alt, ust in (
        ("Dere genişliği", gen, 0.5, 5000),
        ("Dere eğimi", egim, 1e-5, 0.5),
        ("Pürüzlülük", n, 0.01, 0.2),
    ):
        _sayi(ad, x)
        if not alt <= x <= ust:
            raise SenaryoHatasi(f"{ad} {alt:g} ile {ust:g} arasında olmalı")
    kuyruk0 = taban - (g.get("ek_dusu_m") or 0.0)
    ort_derin = float(dere_derinligi(akis.mean(), gen, egim, n))

    def kuyruk(debi):
        return kuyruk0 + dere_derinligi(debi, gen, egim, n) - ort_derin

    yillar = {}
    for ad, oran in (("kurak", kurak), ("orta", 1.0), ("sulu", sulu)):
        q = akis * oran
        y = isletme(q, np.minimum(can, q), tur, en_az, en_cok, egri, (en_az + en_cok) / 2)
        giden = y["turbin"] + y["savak"] + y["can"]
        yillar[ad] = {
            "gol": kot(y["hacim"]),
            "gelen": q,
            "giden": giden,
            "savak": y["savak"],
            "kuyruk": kuyruk(giden),
        }
    orta = yillar["orta"]
    kut = np.bincount(AY)
    aylik = [
        {
            "ay": a,
            "alt_m": float(kot(egri["alt"][AY == a][0])),
            "ust_m": float(kot(egri["ust"][AY == a][0])),
            "gol_m": float(orta["gol"][AY == a].mean()),
            "gelen_m3s": float(orta["gelen"][AY == a].sum() / kut[a]),
            "giden_m3s": float(orta["giden"][AY == a].sum() / kut[a]),
        }
        for a in range(12)
    ]

    # Karakteristik kotlar
    cap = g.get("agiz_capi_m") or round(math.sqrt(4 * tur / math.pi / 3), 2)  # ağızda 3 m/s
    olu = g.get("olu_hacim_hm3") or 0.0
    olu_kot = float(kot(min(olu, v[-1])))
    batik = batiklik(tur, cap)
    en_az_oneri = olu_kot + 1.0 + cap + batik
    yukselme, hava = g.get("taskin_yukselme_m"), g.get("hava_payi_m") or 1.0
    dolu = float(kot(en_cok))
    liste = [
        ("kret", "Baraj tepesi (kret)", dolu + (yukselme or 0) + hava),
        ("taskin", "Taşkında en yüksek su", dolu + (yukselme or 0)),
        ("maks", "En yüksek işletme kotu", dolu),
        ("min", "En düşük işletme kotu", float(kot(en_az))),
        ("agiz", "Su alma ağzının altı", olu_kot + 1.0),
        ("olu", "Çamurun dolduracağı kot", olu_kot),
        ("dere", "Dere yatağı", taban),
        ("kuyruk_tam", "Kuyruksuyu, tam yükte", float(kuyruk(tur + can.mean()))),
        ("kuyruk", "Kuyruksuyu, ortalama akışta", kuyruk0),
    ]
    if yukselme is None:
        liste = [x for x in liste if x[0] != "taskin"]
    fark = np.linspace(-max(tur, akis.max()), max(tur, akis.max() * sulu), 41)
    orta_v = (en_az + en_cok) / 2
    alan_km2 = {}
    for ad, h in (("min", en_az), ("orta", orta_v), ("maks", en_cok)):
        d = max(1e-6, (en_cok - en_az) * 0.02)
        a, b = max(v[0], h - d), min(v[-1], h + d)
        dz = float(np.interp(b, v, z) - np.interp(a, v, z))
        alan_km2[ad] = (b - a) / dz if dz > 0 else None  # hm3/m = km2
    return {
        "bant_alt": kot(egri["alt"]),
        "bant_ust": kot(egri["ust"]),
        "guvenli_m3s": egri["guvenli_m3s"],
        "en_cok_guvenli_m3s": egri["en_cok_guvenli_m3s"],
        "ortalama_m3s": float(akis.mean()),
        "depo_gun": (en_cok - en_az) / max(1e-9, akis.mean() * HM3_GUN),
        "yillar": yillar,
        "aylik": aylik,
        "kotlar": [{"kod": k, "ad": a, "kot_m": float(x)} for k, a, x in liste],
        "en_az_oneri_m": en_az_oneri,
        "batiklik_m": batik,
        "agiz_capi_m": cap,
        "kuyruk_egrisi": [
            [float(q), float(kuyruk(q))] for q in np.linspace(0, 2 * max(tur, akis.max()), 40)
        ],
        "dere_genisligi_m": gen,
        "hiz": {
            ad: [[float(q), float(q * HM3_GUN / a)] for q in fark]
            for ad, a in alan_km2.items()
            if a
        },
        "dusu_m": [
            float(min((y["gol"] - y["kuyruk"]).min() for y in yillar.values())),
            float(max((y["gol"] - y["kuyruk"]).max() for y in yillar.values())),
        ],
    }


def seyir(g: dict) -> dict:
    """Sabit gelen ve giden debiyle göl kotunun günlere göre gidişi."""
    v, z = _egri(g)
    r, taban = g["rezervuar"], g.get("dere_kotu_m") or 0.0
    gun = g.get("gun", 10)
    for ad, x in (("Gelen debi", g["gelen_m3s"]), ("Giden debi", g["giden_m3s"])):
        _sayi(ad, x)
        if not 0 <= x <= 1e5:
            raise SenaryoHatasi(f"{ad} 0 ile 100000 m³/s arasında olmalı")
    _sayi("Başlangıç kotu", g["kot_m"])
    _sayi("Gün sayısı", gun)
    if not 1 <= gun <= 365:
        raise SenaryoHatasi("Gün sayısı 1 ile 365 arasında olmalı")
    alt, ust = (taban + float(np.interp(r[k], v, z)) for k in ("min_hm3", "maks_hm3"))
    if not alt - 1e-6 <= g["kot_m"] <= ust + 1e-6:
        raise SenaryoHatasi(f"Başlangıç kotu {alt:.2f} ile {ust:.2f} m arasında olmalı")
    bas = float(np.interp(g["kot_m"] - taban, z, v))
    net = (g["gelen_m3s"] - g["giden_m3s"]) * HM3_GUN
    hedef = r["maks_hm3"] if net > 0 else r["min_hm3"]
    sure = (hedef - bas) / net if net else None
    t = np.linspace(0, gun, 101)
    hacim = np.clip(bas + net * t, r["min_hm3"], r["maks_hm3"])
    return {
        "gun": t,
        "kot": taban + np.interp(hacim, v, z),
        "alt_m": alt,
        "ust_m": ust,
        "sinira_gun": sure,
        "yon": "dolar" if net > 0 else "boşalır" if net < 0 else "değişmez",
        "son_kot_m": float(taban + np.interp(hacim[-1], v, z)),
    }
