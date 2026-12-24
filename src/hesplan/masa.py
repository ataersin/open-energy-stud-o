"""İşletme masası: yarının satış teklifi, plan ile gerçekleşenin farkı ve bakım zamanı.

Kurallar ve kaynaklar: docs/kararlar/0019-isletme-masasi.md
"""

import math
from datetime import date, timedelta

import numpy as np

from hesplan.denetim import SenaryoHatasi, _sayi
from hesplan.fizibilite import ADIM_SAAT, _girdi, _guc, _guc_veya_hata, _oku, _oran, _yil_plani
from hesplan.makine import es_unite_iste

LOT_MWH = 0.1
EN_AZ_BLOK_SAAT = 3
BLOK_MIKTAR_KATI = 3  # bir bloktaki en büyük ve en küçük saatlik miktarın oranı en çok bu kadar
# EPDK 14030 sayılı karar, 2026: sistemin yönü -> (l, k)
KATSAYI = {"acik": (0.03, 0.06), "fazla": (0.06, 0.03), "denge": (0.03, 0.03)}


def _dizi(ad: str, x, n: int | None = 24) -> np.ndarray:
    if not isinstance(x, (list, tuple)) or not x or (n is not None and len(x) != n):
        raise SenaryoHatasi(f"{ad} {n or 'en az bir'} saatlik değer olmalı")
    for v in x:
        _sayi(ad, v)
    return np.array(x, float)


# ---- Teklif ----
def teklif(g: dict) -> dict:
    """Planın ilk gününden gün öncesi piyasası teklifi.

    Taban fiyat, satılmayan suyun dönemin boş saatlerinde getireceği gelirdir: teklif kabul edilmezse
    su kaybolmaz, sonra kullanılır. Kullanılamadan savaktan akacak pay için sıfır sayılır."""
    fiyat, guc = _dizi("Fiyat", g["fiyat"], None), _dizi("Güç", g["guc"], None)
    hacim, maks = _dizi("Hacim", g["hacim"], None), g["maks_hm3"]
    if len(fiyat) != len(guc) or len(hacim) != len(guc) or len(guc) % 24:
        raise SenaryoHatasi("Fiyat, güç ve hacim aynı uzunlukta tam günler olmalı")
    tavan, mwh_hm3 = float(g["guc_maks"]), g["mwh_hm3"]
    for ad, x in (("En yüksek güç", tavan), ("Suyun enerjisi", mwh_hm3)):
        _sayi(ad, x)
        if x <= 0:
            raise SenaryoHatasi(f"{ad} pozitif olmalı")
    lot = np.floor(np.maximum(guc, 0) / LOT_MWH + 1e-6).astype(int)
    bos = np.maximum(tavan - guc, 0)
    satirlar, bloklar = [], []
    for bas, son in _parcalar(lot[:24]):
        enerji = float(guc[bas:son].sum())
        yer = np.maximum(maks - hacim, 0) * mwh_hm3
        baska, saklanan = _baska_saatler(fiyat, bos, yer, enerji, bas, son)
        taban = baska + g.get("start_gideri_tl", 0.0) / enerji
        ort = float((fiyat[bas:son] * guc[bas:son]).sum() / enerji)
        blok = son - bas >= EN_AZ_BLOK_SAAT
        kayit = {
            "bas": bas,
            "son": son,
            "mwh": round(int(lot[bas:son].sum()) * LOT_MWH, 1),
            "taban_tl_mwh": math.ceil(taban * 10 - 1e-6) / 10,
            "beklenen_tl_mwh": ort,
            "saklanan": saklanan,
            "blok": blok,
        }
        bloklar.append(kayit)
        for s in range(bas, son):
            satirlar.append(
                {
                    "saat": s,
                    "mwh": round(int(lot[s]) * LOT_MWH, 1),
                    "taban_tl_mwh": kayit["taban_tl_mwh"],
                    "ptf": float(fiyat[s]),
                    "blok": len(bloklar) if blok else None,
                }
            )
    return {"satirlar": satirlar, "bloklar": bloklar, "lot": int(lot[:24].sum())}


def _parcalar(lot) -> list[tuple[int, int]]:
    """Ardışık çalışma saatleri; miktar üç kattan çok değişirse yeni parça başlar."""
    sonuc, bas = [], None
    for s in range(len(lot) + 1):
        dolu = s < len(lot) and lot[s] > 0
        if bas is not None:
            parca = lot[bas : s + 1] if dolu else None
            if not dolu or parca.max() > BLOK_MIKTAR_KATI * parca.min():
                sonuc.append((bas, s))
                bas = None
        if dolu and bas is None:
            bas = s
    return sonuc


def _baska_saatler(fiyat, bos, yer, enerji: float, bas: int, son: int) -> tuple[float, float]:
    """Satılmayan suyun başka saatlerdeki ortalama geliri (TL/MWh) ve kullanılabilen payı.

    Su, dönemin en pahalı boş saatlerine dağıtılır. Göl dolmadan önceki saatlere hepsi, dolduktan
    sonrasına yalnız gölde yer bulan kadarı gidebilir; kalanı savaktan akar. yer: her saatin
    sonunda gölde kalan boşluk, MWh."""
    dolu = np.flatnonzero(yer[son - 1 :] < enerji - 1e-9)
    dolma = son - 1 + int(dolu[0]) if len(dolu) else len(fiyat)
    sonraki = float(yer[dolma:].min()) if len(dolu) else enerji
    kalan, tl = enerji, 0.0
    for i in np.argsort(-fiyat, kind="stable"):
        if bas <= i < son or fiyat[i] <= 0:
            continue
        al = min(kalan, float(bos[i]))
        if i > dolma:
            al = min(al, sonraki)
            sonraki -= al
        tl += al * float(fiyat[i])
        kalan -= al
    return tl / enerji, 1 - kalan / enerji


# ---- Gerçekleşen ----
def gerceklesen(g: dict) -> dict:
    """Bir günün planı ile sayaç değerinin farkı ve dengesizliğin parası (DUY madde 110)."""
    plan, gercek = _dizi("Plan", g["plan_mw"]), _dizi("Gerçekleşen üretim", g["gercek_mw"])
    ptf, plan_fiyat = _dizi("PTF", g["ptf"]), _dizi("Plan fiyatı", g["plan_fiyat"])
    if (gercek < 0).any():
        raise SenaryoHatasi("Gerçekleşen üretim eksi olamaz")
    smf = _dizi("SMF", g["smf"]) if g.get("smf") else ptf
    fark, saatler = gercek - plan, []
    for d, p, s in zip(fark, ptf, smf, strict=True):
        yon = "acik" if s > p else "fazla" if s < p else "denge"
        eksi_pay, arti_pay = KATSAYI[yon][1], KATSAYI[yon][0]
        fiyat = max(p, s) * (1 + eksi_pay) if d < 0 else min(p, s) * (1 - arti_pay)
        saatler.append((d * fiyat, d * (p - fiyat)))
    akis, bedel = np.array(saatler).T
    return {
        "fark_mw": fark.tolist(),
        "plan_mwh": float(plan.sum()),
        "gercek_mwh": float(gercek.sum()),
        "plan_tl": float((plan * plan_fiyat).sum()),
        "gercek_tl": float((plan * ptf).sum() + akis.sum()),
        "fiyat_etkisi_tl": float((plan * (ptf - plan_fiyat)).sum()),
        "uretim_etkisi_tl": float((fark * ptf).sum()),
        "dengesizlik_tl": float(bedel.sum()),
        "smf_var": bool(g.get("smf")),
    }


# ---- Bakım ----
def bakim(g: dict) -> dict:
    """Bir üniteyi durdurmanın yıl içinde en az para kaybettirdiği dönem.

    Her hafta başı için yıllık su planı yeniden çözülür. Düşü ortalama göl seviyesinde sabittir."""
    gun, o = g.get("bakim_gun", 14), _oku(g)
    _sayi("Bakım süresi", gun)
    if gun != int(gun) or not 1 <= gun <= 120:
        raise SenaryoHatasi("Bakım süresi 1 ile 120 gün arasında tam sayı olmalı")
    es_unite_iste(g["santral"])
    unite = int((g["santral"].get("makine") or {}).get("unite_sayisi") or 1)
    akis, can, yil_f, kaynak = _girdi(g)
    egri = _guc_veya_hata(o, g)
    adim, can = 24 // ADIM_SAAT, np.minimum(akis, can)

    az = _guc(o, o["debi"], o["cap"], g, unite - 1) if unite > 1 else None  # kalan ünitelerle

    def gelir(bakim) -> float:
        p = _yil_plani(
            o["debi"],
            g["rezervuar"],
            akis,
            can,
            yil_f,
            egri=egri,
            santral=g["santral"],
            bakim=bakim,
        )
        return float((egri.uret(p, bakim) * p["fiyat"]).sum() * ADIM_SAAT) * _oran(g)

    tam, satirlar = gelir(None), []
    for bas in range(0, 365, 7):
        kapali = np.zeros(365 * adim, bool)
        kapali[[i % len(kapali) for i in range(bas * adim, (bas + int(gun)) * adim)]] = True
        satirlar.append(
            {
                "tarih": (date(2027, 1, 1) + timedelta(days=bas)).isoformat()[5:],
                "kayip_tl": max(0.0, tam - gelir((kapali, az))),
            }
        )
    sira = sorted(satirlar, key=lambda x: x["kayip_tl"])
    return {
        "satirlar": satirlar,
        "en_iyi": sira[0],
        "en_kotu": sira[-1],
        "gelir_tl": tam,
        "unite": unite,
        "gun": int(gun),
        "fiyat_kaynagi": kaynak,
    }
