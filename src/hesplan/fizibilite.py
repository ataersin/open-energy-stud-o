"""Bir HES yerinin ön fizibilitesi: yıllık üretim, gelir, maliyet ve boyut seçimi.

Kurallar, kaynaklar ve kabuller: docs/kararlar/0008-fizibilite.md
"""

import math
from dataclasses import asdict
from datetime import datetime, timedelta

import numpy as np

from hesplan import fiyat
from hesplan.denetim import SenaryoHatasi, _sayi
from hesplan.ekonomi import Proje, degerlendir
from hesplan.havza import hat_kaybi
from hesplan.makine import boru_kaybi_m
from hesplan.planlayici import planla
from hesplan.senaryo import Rezervuar, Santral, Senaryo

ADIM_SAAT = 3  # yıl bu adımla planlanır
AY_SON = (31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334, 365)
AY = np.repeat(np.arange(12), np.diff((0, *AY_SON)))  # 365 günün ayı
CELIK_GERILMESI_PA = 140e6
CELIK_KG_M3 = 7850
PURUZLULUK_MM = 0.1
# Türbin tipinin yıl boyunca ortalama verim kaybı: kısmi yükte çalışmanın payı
KISMI_YUK = 0.97
# Birim maliyet kabulleri, ABD doları. Kullanıcı değiştirir.
BIRIM = {
    "beton_usd_m3": 130.0,
    "dolgu_usd_m3": 14.0,
    "celik_usd_kg": 4.5,
    "elektromekanik_usd_kw": 450.0,
    "santral_yapisi_usd_kw": 250.0,
    "hat_usd_km": 150_000.0,
    "sabit_usd": 1_000_000.0,
    "diger_orani": 0.35,
    "isletme_orani": 0.025,
}


def ay_serisi(aylik) -> np.ndarray:
    """Aylık ortalamalardan 365 günlük seri; ay ortaları arasında doğrusal, ay toplamı korunur."""
    a = np.asarray(aylik, float)
    if a.shape != (12,) or not np.isfinite(a).all() or a.min() < 0:
        raise SenaryoHatasi("Aylık akış 12 tane negatif olmayan sayı olmalı")
    orta = np.array([(b + s) / 2 for b, s in zip((0, *AY_SON[:-1]), AY_SON, strict=True)])
    x = np.concatenate([[orta[-1] - 365], orta, [orta[0] + 365]])
    y = np.interp(np.arange(365) + 0.5, x, np.concatenate([a[-1:], a, a[:1]]))
    toplam = np.bincount(AY, y, 12) / np.bincount(AY)
    return y * np.divide(a, toplam, out=np.zeros(12), where=toplam > 0)[AY]


def yil_fiyati(ptf: dict | None, ortalama_tl_mwh: float | None) -> tuple[np.ndarray, str]:
    """Ocaktan başlayan 365 x 24 fiyat ve kaynağı."""
    ornek = not ptf
    if ornek:
        if ortalama_tl_mwh is None:
            raise SenaryoHatasi("Gelir için PTF geçmişi veya ortalama fiyat gerekli")
        ptf = fiyat.sentetik_gecmis()
    g = fiyat.gecmis_kur(ptf)
    ay_saat, hepsi = np.zeros((12, 24)), np.asarray(g.fiyat)
    ilk = g.son.date() - timedelta(days=len(hepsi))  # g.son, son günün ertesi
    aylar = np.array([(ilk + timedelta(days=i)).month - 1 for i in range(len(hepsi))])
    for ay in range(12):
        secim = hepsi[aylar == ay]
        ay_saat[ay] = secim.mean(axis=0) if len(secim) else hepsi.mean(axis=0)
    kaynak = "PTF geçmişinin ay ve saat ortalamaları"
    if len(hepsi) < 365:
        kaynak += "; geçmiş bir yıldan kısa olduğu için eksik aylarda genel ortalama"
    if ptf.get("sentetik"):
        kaynak = "uydurma gün içi biçim" if ornek else "uydurma PTF geçmişi"
    if ortalama_tl_mwh is not None:
        _sayi("Ortalama fiyat", ortalama_tl_mwh)
        ort = float(ay_saat[AY].mean())
        if ort > 0:
            ay_saat = ay_saat * ortalama_tl_mwh / ort
        kaynak += ", yazılan ortalamaya ölçeklenmiş"
    # Aydan aya sıçramasın: her saatin fiyatı ay ortaları arasında yumuşak geçer
    return np.column_stack([ay_serisi(np.maximum(0, ay_saat[:, s])) for s in range(24)]), kaynak


def govde_hacmi_m3(tip: str, yukseklik_m: float, tepe_boyu_m: float) -> float:
    """V biçimli vadide baraj gövdesi. Beton ağırlık: tepe 6 m, taban 0,8H; dolgu: tepe 8 m,
    iki yüzün eğimleri toplamı 3,5 (yatay/düşey)."""
    h, b = yukseklik_m, tepe_boyu_m
    if tip == "beton":
        return b * (0.4 * h**2 / 3 + 3 * h)
    if tip == "dolgu":
        return b * (1.75 * h**2 / 3 + 4 * h)
    raise SenaryoHatasi("Baraj tipi beton veya dolgu olmalı")


def boru_agirligi_kg(cap_m: float, boy_m: float, brut_dusu_m: float) -> float:
    """Et kalınlığı: %30 su darbesi payıyla çember gerilmesi veya taşıma için (D + 0,5)/400."""
    basinc = 1.3 * 1000 * 9.81 * brut_dusu_m / 2  # boru boyunca doğrusal artan basıncın ortalaması
    en_az = (cap_m + 0.5) / 400
    kalinlik = max(en_az, basinc * cap_m / (2 * CELIK_GERILMESI_PA))
    return math.pi * cap_m * kalinlik * boy_m * CELIK_KG_M3


def _oku(g: dict) -> dict:
    s = g["santral"]
    makine = s.get("makine") or {}
    brut, tam = s["net_dusu_m"], s["turbin_maks_m3s"]
    for ad, x in (("Düşü", brut), ("Türbin debisi", tam), ("Verim", s["verim"])):
        _sayi(ad, x)
        if x <= 0:
            raise SenaryoHatasi(f"{ad} pozitif olmalı")
    return {
        "brut": brut,
        "debi": tam,
        "verim": s["verim"] * (KISMI_YUK if makine else 1),
        "cap": makine.get("boru_capi_m"),
        "boy": makine.get("boru_boyu_m"),
        "kayip": makine.get("boru_kaybi_m") or 0.0,
    }


def _boru_kaybi(o: dict, debi: float, cap: float | None) -> float:
    if cap and o["boy"]:
        return boru_kaybi_m(debi, cap, o["boy"], PURUZLULUK_MM)
    return o["kayip"] * (debi / o["debi"]) ** 2


def _yil_plani(debi, rez, akis, can, yil_f) -> dict:
    """Birim güç katsayısıyla (1 m3/s = 1 MW) yıllık plan. Düşü sabit olduğu için geliri en yüksek
    yapan su planı güç katsayısına bağlı değildir; sonuç sonra ölçeklenir."""
    adim = 24 // ADIM_SAAT
    f = yil_f.reshape(365 * adim, ADIM_SAAT).mean(axis=1)
    q, c = np.repeat(akis, adim), np.repeat(can, adim)
    # Yıl, deponun doğal olarak boşaldığı gün başlar: akış ile ortalama arasındaki farkın birikimi
    # orada en küçüktür. Depo o gün en az hacimdedir; böylece yıl kendini tekrarlar.
    kay = (int(np.argmin(np.cumsum(akis - akis.mean()))) + 1) % 365 * adim
    bas = rez["min_hm3"]
    s = Senaryo(
        "yıl",
        datetime.fromisoformat("2027-01-01T00:00+03:00"),
        ADIM_SAAT,
        Santral(1000 / 9.81, 1.0, debi),
        Rezervuar(rez["min_hm3"], rez["maks_hm3"], bas),
        np.roll(q, -kay).tolist(),
        np.roll(c, -kay).tolist(),
        np.roll(f, -kay).tolist(),
    )
    r = planla(s)
    t = np.roll(r.turbin_m3s, kay)
    savak, hacim = np.roll(r.savak_m3s, kay), np.roll(r.hacim_hm3, kay)
    ay = np.repeat(AY, adim)
    return {
        "su_mwh": np.bincount(ay, t * ADIM_SAAT, 12),  # x güç katsayısı = MWh
        "su_tl": np.bincount(ay, t * ADIM_SAAT * f, 12),
        "savak_hm3": np.bincount(ay, savak * ADIM_SAAT * 0.0036, 12),
        "hacim": hacim[np.searchsorted(ay, np.arange(12), side="right") - 1],
        "hacim_gun": hacim[adim - 1 :: adim],
        "saat": float((t > 1e-6).sum() * ADIM_SAAT),
        "pahali": _saat_dagilimi(t, adim),
    }


def _saat_dagilimi(t, adim) -> np.ndarray:
    return np.repeat(t.reshape(365, adim).mean(axis=0), ADIM_SAAT)


def maliyet(g: dict, o: dict, debi: float, cap: float | None, mw: float) -> list[tuple[str, float]]:
    """Kalem kalem yatırım, ABD doları."""
    b = BIRIM | {k: v for k, v in (g.get("birim") or {}).items() if v is not None}
    for ad, x in b.items():
        _sayi(ad, x)
        if x < 0:
            raise SenaryoHatasi(f"{ad} negatif olamaz")
    baraj, hat = g.get("baraj") or {}, g.get("hat") or {}
    kalemler = []
    if baraj.get("yukseklik_m") and baraj.get("tepe_boyu_m"):
        tip = baraj.get("tip", "dolgu")
        hacim = govde_hacmi_m3(tip, baraj["yukseklik_m"], baraj["tepe_boyu_m"])
        kalemler.append(("Baraj gövdesi", hacim * b[f"{tip}_usd_m3"]))
    if cap and o["boy"]:
        ag = boru_agirligi_kg(cap, o["boy"], o["brut"])
        kalemler.append(("Cebri boru", ag * b["celik_usd_kg"]))
    kalemler += [
        ("Türbin, jeneratör, trafo", mw * 1000 * b["elektromekanik_usd_kw"]),
        ("Santral yapısı", mw * 1000 * b["santral_yapisi_usd_kw"]),
        ("İletim hattı", (hat.get("km") or 0) * b["hat_usd_km"]),
        ("Yol, şantiye, sabit işler", b["sabit_usd"]),
    ]
    ara = sum(x for _, x in kalemler)
    kalemler.append(("Proje, arazi, beklenmeyen", ara * b["diger_orani"]))
    return kalemler


def _ekonomi(g: dict, yatirim_tl: float, enerji: float, gelir: float, isletme: float) -> Proje:
    e = g.get("ekonomi") or {}
    pay = {1: (1.0,), 2: (0.5, 0.5)}.get(e.get("insaat_yil", 3), (0.3, 0.4, 0.3))
    return Proje(
        ad="fizibilite",
        yatirim_tl=tuple(yatirim_tl * p for p in pay),
        omur_yil=e.get("omur_yil", 40),
        yillik_enerji_mwh=enerji,
        ortalama_fiyat_tl_mwh=gelir / enerji if enerji > 0 else 0.0,
        iskonto_orani=e.get("iskonto_orani", 0.08),
        sabit_gider_tl_yil=isletme,
        vergi_orani=e.get("vergi_orani", 0.25),
    )


def _kur(g: dict) -> float:
    kur = g.get("kur_tl_usd")
    _sayi("Dolar kuru", kur)
    if kur <= 0:
        raise SenaryoHatasi("Dolar kuru pozitif olmalı")
    return kur


def _girdi(g: dict):
    akis = ay_serisi(g["akis_m3s"])
    ort = float(akis.mean())
    can = np.minimum(akis, g.get("can_suyu_orani", 0.1) * ort)
    yil_f, kaynak = yil_fiyati(g.get("ptf"), g.get("ortalama_fiyat_tl_mwh"))
    return akis, can, yil_f, kaynak


def _katsayi(o: dict, debi: float, cap: float | None, g: dict) -> tuple[float, float]:
    """MW / (m3/s) ve net düşü (tam debide); iletim kaybı düşülmüş."""
    net = o["brut"] - _boru_kaybi(o, debi, cap)
    if net <= o["brut"] / 2:
        return 0.0, net
    mw = 9.81 * debi * net * o["verim"] / 1000
    kayip = g["santral"].get("iletim_kaybi_orani") or 0.0
    hat = g.get("hat") or {}
    if not kayip and hat.get("kv") and hat.get("km"):
        kayip = min(0.5, hat_kaybi(mw, hat["km"], hat["kv"]))
    return 9.81 * net * o["verim"] * (1 - kayip) / 1000, net


def _oran(g: dict) -> float:
    oran = g.get("gerceklesme_orani", 0.85)
    if not 0 < oran <= 1:
        raise SenaryoHatasi("Gelir gerçekleşme oranı 0 ile 1 arasında olmalı")
    return oran


def fizibilite(g: dict) -> dict:
    """Yıllık üretim, gelir, maliyet, NPV ve bunların akış, fiyat, maliyet belirsizliğine tepkisi."""
    o, kur, oran = _oku(g), _kur(g), _oran(g)
    akis, can, yil_f, kaynak = _girdi(g)
    y = _yil_plani(o["debi"], g["rezervuar"], akis, can, yil_f)
    k, net = _katsayi(o, o["debi"], o["cap"], g)
    if k <= 0:
        raise SenaryoHatasi("Boru kaybı düşünün yarısını geçiyor. Boru çapını büyütün")
    mw = 9.81 * o["debi"] * net * o["verim"] / 1000
    kalemler = maliyet(g, o, o["debi"], o["cap"], mw)
    birim = BIRIM | {a: v for a, v in (g.get("birim") or {}).items() if v is not None}
    yatirim = sum(x for _, x in kalemler) * kur
    if g.get("yatirim_tl") is not None:  # teklif veya keşif varsa o kullanılır
        yatirim = g["yatirim_tl"]
    isletme = yatirim * birim["isletme_orani"]
    enerji, gelir = k * y["su_mwh"], k * y["su_tl"] * oran
    proje = _ekonomi(g, yatirim, float(enerji.sum()), float(gelir.sum()), isletme)
    e = degerlendir(proje)

    def npv(x_enerji=1.0, x_gelir=1.0, x_yatirim=1.0):
        p = _ekonomi(
            g,
            yatirim * x_yatirim,
            float(enerji.sum()) * x_enerji,
            float(gelir.sum()) * x_gelir,
            isletme * x_yatirim,
        )
        return degerlendir(p).npv_tl

    def akisla(kat):
        z = _yil_plani(o["debi"], g["rezervuar"], akis * kat, np.minimum(akis * kat, can), yil_f)
        return z["su_mwh"].sum() / y["su_mwh"].sum(), z["su_tl"].sum() / y["su_tl"].sum()

    tornado = [
        ("Fiyat, %20", npv(x_gelir=0.8), npv(x_gelir=1.2)),
        ("Yatırım, %30", npv(x_yatirim=1.3), npv(x_yatirim=0.7)),
    ]
    if y["su_tl"].sum() > 0:
        tornado.insert(0, ("Akış, %40", npv(*akisla(0.6)), npv(*akisla(1.4))))
    sirali = np.sort(np.asarray(g.get("sureklilik_m3s") or akis))[::-1]
    sureklilik = np.interp(np.linspace(0, 1, 101), np.linspace(0, 1, len(sirali)), sirali)
    gelen = float(akis.sum() * 0.0864)
    return {
        "guc_mw": mw,
        "net_dusu_m": net,
        "boru_kaybi_m": o["brut"] - net,
        "enerji_mwh": float(enerji.sum()),
        "gelir_tl": float(gelir.sum()),
        "kapasite_faktoru": float(enerji.sum()) / (mw * 8760),
        "ortalama_satis_tl_mwh": float(gelir.sum() / enerji.sum()) if enerji.sum() > 0 else None,
        "ortalama_fiyat_tl_mwh": float(yil_f.mean()),
        "fiyat_kaynagi": kaynak,
        "savak_orani": float(y["savak_hm3"].sum()) / gelen if gelen > 0 else 0.0,
        "calisma_saati": y["saat"],
        "aylik": {
            "enerji_mwh": enerji.tolist(),
            "gelir_tl": gelir.tolist(),
            "savak_hm3": y["savak_hm3"].tolist(),
            "gelen_hm3": (np.bincount(AY, akis, 12) * 0.0864).tolist(),
            "hacim_hm3": y["hacim"].tolist(),
        },
        "hacim_gun": y["hacim_gun"].tolist(),
        "saatlik_guc_mw": (k * y["pahali"]).tolist(),
        "saatlik_fiyat": yil_f.mean(axis=0).tolist(),
        "sureklilik_m3s": sureklilik.tolist(),
        "guvenilir_debi_m3s": float(sureklilik[95]),
        "maliyet": [[a, x * kur] for a, x in kalemler],
        "yatirim_tl": yatirim,
        "yatirim_usd_kw": yatirim / kur / (mw * 1000),
        "isletme_tl_yil": isletme,
        "ekonomi": asdict(e) | {"net_tl": [x.net_tl for x in e.yillar]},
        "tornado": tornado,
    }


def tasarim(g: dict) -> dict:
    """Boru çapı, türbin debisi ve (kot-hacim eğrisi varsa) baraj yüksekliği için NPV taraması.

    Yıl planı yalnız debiye ve hacme bağlıdır; boru çapı güç katsayısını değiştirir. Bu yüzden her
    debi için bir plan yeter."""
    o, kur, oran = _oku(g), _kur(g), _oran(g)
    akis, can, yil_f, _ = _girdi(g)
    isletme_orani = (BIRIM | (g.get("birim") or {}))["isletme_orani"]

    def npv(debi, cap, plan, o2, g2):
        k, net = _katsayi(o2, debi, cap, g2)
        if k <= 0:
            return None
        mw = 9.81 * debi * net * o2["verim"] / 1000
        yatirim = sum(x for _, x in maliyet(g2, o2, debi, cap, mw)) * kur
        enerji = float(k * plan["su_mwh"].sum())
        gelir = float(k * plan["su_tl"].sum()) * oran
        if enerji <= 0:
            return None
        e = degerlendir(_ekonomi(g2, yatirim, enerji, gelir, yatirim * isletme_orani))
        return {
            "debi_m3s": debi,
            "cap_m": cap,
            "hiz_m_s": 4 * debi / math.pi / cap**2 if cap else None,
            "guc_mw": mw,
            "enerji_mwh": enerji,
            "yatirim_tl": yatirim,
            "npv_tl": e.npv_tl,
            "irr": e.irr,
        }

    ort = float(akis.mean())
    debiler = {_yuvarla(ort * x) for x in (0.5, 0.75, 1, 1.5, 2, 2.5, 3, 4)}
    debiler = sorted({d for d in debiler if abs(d / o["debi"] - 1) > 0.05} | {o["debi"]})
    planlar = {d: _yil_plani(d, g["rezervuar"], akis, can, yil_f) for d in debiler}
    noktalar = []
    for d in debiler:
        if o["boy"]:  # hız yaklaşık 1,5 ile 7 m/s arası
            caplar = {
                round(math.sqrt(4 * d / math.pi / v), 1) or 0.1 for v in (7, 6, 5, 4, 3, 2, 1.5)
            }
            if d == o["debi"] and o["cap"]:
                caplar |= {o["cap"]} | {
                    round(o["cap"] * x, 2) for x in (0.6, 0.7, 0.8, 0.9, 1.1, 1.2, 1.35, 1.5)
                }
        else:
            caplar = {None}
        noktalar += [
            n for c in sorted(caplar, key=lambda x: x or 0) if (n := npv(d, c, planlar[d], o, g))
        ]
    if not noktalar:
        raise SenaryoHatasi("Denenen hiçbir boyutta üretim çıkmadı")
    en_iyi = max(noktalar, key=lambda n: n["npv_tl"])
    simdiki = npv(o["debi"], o["cap"], planlar[o["debi"]], o, g)
    return {
        "noktalar": noktalar,
        "en_iyi": en_iyi,
        "simdiki": simdiki,
        "yukseklik": _yukseklik_tara(g, o, akis, can, yil_f, npv),
    }


def boru_egrisi(g: dict) -> list[dict]:
    """Boru çapına göre tam debideki kayıp, hız ve çelik ağırlığı."""
    o = _oku(g)
    if not o["boy"]:
        raise SenaryoHatasi("Boru boyunu yazın")
    sonuc = []
    for i in range(25):
        hiz = 9 * (1.2 / 9) ** (i / 24)  # 9 ile 1,2 m/s arası
        cap = math.sqrt(4 * o["debi"] / math.pi / hiz)
        sonuc.append(
            {
                "cap_m": cap,
                "hiz_m_s": hiz,
                "kayip_m": boru_kaybi_m(o["debi"], cap, o["boy"], PURUZLULUK_MM),
                "agirlik_t": boru_agirligi_kg(cap, o["boy"], o["brut"]) / 1000,
            }
        )
    return sonuc


def _yukseklik_tara(g, o, akis, can, yil_f, npv) -> list[dict]:
    """Baraj alçaldıkça düşü, hacim ve gövde birlikte küçülür. Haritadaki eğrinin üstüne çıkılmaz."""
    baraj = g.get("baraj") or {}
    egri, h = baraj.get("egri"), baraj.get("yukseklik_m")
    if not egri or not h or not baraj.get("tepe_boyu_m"):
        return []
    dere = egri[-1][0] - h
    kot, hacim = [dere] + [n[0] for n in egri], [0.0] + [n[1] for n in egri]
    oran = baraj.get("en_az_oran", 0.6)

    def orta_kot(yuk):
        ust, alt = np.interp(dere + yuk, kot, hacim), np.interp(dere + yuk * oran, kot, hacim)
        return float(np.interp((ust + alt) / 2, hacim, kot)), float(alt), float(ust)

    simdiki, sonuc = orta_kot(h)[0], []
    for pay in (0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0):
        orta, alt, ust = orta_kot(h * pay)
        brut = o["brut"] - (simdiki - orta)
        if brut <= 1 or ust <= alt:
            continue
        rez = {"min_hm3": alt, "maks_hm3": ust}
        g2 = g | {
            "rezervuar": rez,
            # V vadi kabulü: tepe boyu yükseklikle orantılı kısalır
            "baraj": baraj | {"yukseklik_m": h * pay, "tepe_boyu_m": baraj["tepe_boyu_m"] * pay},
        }
        n = npv(
            o["debi"],
            o["cap"],
            _yil_plani(o["debi"], rez, akis, can, yil_f),
            o | {"brut": brut},
            g2,
        )
        if n:
            sonuc.append(n | {"yukseklik_m": h * pay, "hacim_hm3": ust})
    return sonuc


def _yuvarla(x: float) -> float:
    return float(f"{x:.3g}")
