"""Hava ve PTF tahminiyle işletme takvimi: günlük gelen su tahmini ve saatlik üretim planı.

Kurallar ve kabuller: docs/kararlar/0009-isletme-takvimi.md
"""

import math
from datetime import date, datetime, timedelta

import numpy as np

from hesplan import fiyat
from hesplan.denetim import SenaryoHatasi, _sayi
from hesplan.fizibilite import AY, ay_serisi, yil_fiyati
from hesplan.havza import AY_GUN, YERALTI_PAYI

HIZLI_GUN = 3.0  # yağıştan gelen suyun akarsuda boşalma süresi, gün
ERIME_MM_DERECE = 3.0  # kar erimesi, mm / derece / gün
EN_COK_KAT = 10.0  # aşırı yağışta hızlı akış payının üst sınırı
UFUKLAR = (1, 7, 30)


def gelen_su(
    akis_m3s: list[float],
    gunler: list[date],
    yagis_normal_mm: list[float] | None = None,
    hava: dict | None = None,
    bugunku_akis_m3s: float | None = None,
) -> list[float]:
    """Günlük gelen su, m3/s.

    Mevsim normali Q'nun %40'ı yeraltından gelir ve yağıştan etkilenmez. %60'ı, son günlerin
    yağışının mevsim normaline oranıyla çarpılır; oran üç günlük doğrusal depodan geçer. Sıcaklık 0
    derecenin altındaysa yağış kar sayılır ve birikir; hava ısınınca derece başına günde
    ERIME_MM_DERECE erir ve o günün yağmuruna eklenir. Hava tahmini olmayan gün normaldir."""
    yil = ay_serisi(akis_m3s)
    normal = [float(yil[min(364, g.timetuple().tm_yday - 1)]) for g in gunler]
    oranlar = [1.0] * len(gunler)
    if hava and yagis_normal_mm and sum(yagis_normal_mm) > 0:
        kayit = {
            date.fromisoformat(t): (y, s)
            for t, y, s in zip(hava["tarih"], hava["yagis_mm"], hava["sicaklik"], strict=True)
            if y is not None
        }
        # Kurak ayın normali sıfıra yakınsa tek yağış akışı uçurmasın diye yıl ortalamasının beşte biri
        taban = sum(yagis_normal_mm) / 365.25 / 5
        depo, kar, ilk = 1.0, 0.0, min([*kayit, gunler[0]])
        a = 1 - math.exp(-1 / HIZLI_GUN)
        for i in range((gunler[-1] - ilk).days + 1):
            g = ilk + timedelta(days=i)
            kat = 1.0
            if g in kayit:
                y, s = kayit[g]
                gunluk = max(taban, yagis_normal_mm[g.month - 1] / AY_GUN[g.month - 1])
                if s is not None and s < 0:
                    kar, y = kar + y, 0.0
                elif s is not None:
                    erime = min(kar, ERIME_MM_DERECE * s)
                    kar, y = kar - erime, y + erime
                kat = y / gunluk
            depo += a * (min(EN_COK_KAT, kat) - depo)
            if g >= gunler[0]:
                oranlar[(g - gunler[0]).days] = depo
    q = [n * (YERALTI_PAYI + (1 - YERALTI_PAYI) * o) for n, o in zip(normal, oranlar, strict=True)]
    if bugunku_akis_m3s is not None:
        _sayi("Bugünkü akış", bugunku_akis_m3s)
        if bugunku_akis_m3s < 0:
            raise SenaryoHatasi("Bugünkü akış negatif olamaz")
        if q[0] > 0:  # ölçümle tahminin farkı on günde yavaşça kaybolur
            fark = bugunku_akis_m3s / q[0] - 1
            q = [x * (1 + fark * math.exp(-i / 10)) for i, x in enumerate(q)]
    return q


def fiyat_tahmini(ptf: dict | None, ortalama: float | None, ilk: date, gun: int) -> dict:
    """İstenen günlerin 24 saatlik fiyatları. Geçmiş eskiyse aradaki günler de tahmin edilir."""
    if not ptf:
        if ortalama is None:
            raise SenaryoHatasi("PTF geçmişi yapıştırın veya ortalama fiyat yazın")
        _sayi("Ortalama fiyat", ortalama)
        yil, kaynak = yil_fiyati(None, ortalama)
        gunler = [(ilk + timedelta(days=i)).timetuple().tm_yday for i in range(gun)]
        return {
            "fiyat": [yil[min(364, g - 1)].tolist() for g in gunler],
            "kaynak": kaynak,
            "uyari": "Gerçek PTF geçmişi yok; saatlik fiyatlar örnek biçimdir.",
        }
    if ptf.get("sentetik"):  # uydurma geçmişin tarihi yoktur; başlangıçtan bir gün önce bitirilir
        once = timedelta(days=len(ptf["fiyat_tl_mwh"]) // 24)
        yeni = {"ilk_gun": f"{ilk - once}T00:00+03:00"}
        ptf = ptf | yeni | ({"etken": ptf["etken"] | yeni} if ptf.get("etken") else {})
    g = fiyat.gecmis_kur(ptf)
    bosluk = (ilk - g.son.date()).days
    if bosluk < 0:  # geçmiş bu günleri içeriyor
        bas = len(g.fiyat) + bosluk
        if bas < 0:
            raise SenaryoHatasi("Başlangıç günü PTF geçmişinden önce")
        bilinen = g.fiyat[bas : bas + gun].tolist()
        eksik = gun - len(bilinen)
        if eksik:
            t = fiyat.tahmin_et(g, eksik)["tahmin"]
            bilinen += np.reshape(t, (-1, 24)).tolist()
        return {"fiyat": bilinen, "kaynak": "geçmişteki gerçek fiyat ve tahmin", "uyari": None}
    if bosluk + gun > 366:
        raise SenaryoHatasi("PTF geçmişi çok eski. Daha yeni fiyatları yapıştırın")
    t = fiyat.tahmin_et(g, bosluk + gun)
    seri = np.reshape(t["tahmin"], (-1, 24))[bosluk:].tolist()
    uyari = f"PTF geçmişi {bosluk} gün önce bitiyor; tahmin zayıflar." if bosluk > 7 else None
    return {"fiyat": seri, "kaynak": t["yontem"], "uyari": uyari}


def takvim(g: dict, calistir) -> dict:
    """Bugünden başlayan günlük, haftalık veya aylık plan. calistir: uygulamanın hesap işlevi."""
    gun = g["gun"]
    if gun not in UFUKLAR:
        raise SenaryoHatasi("Plan 1, 7 veya 30 gün olabilir")
    ilk = date.fromisoformat(g["baslangic"])
    gunler = [ilk + timedelta(days=i) for i in range(gun)]
    akis = gelen_su(
        g["akis_m3s"], gunler, g.get("yagis_normal_mm"), g.get("hava"), g.get("bugunku_akis_m3s")
    )
    f = fiyat_tahmini(g.get("ptf"), g.get("ortalama_fiyat_tl_mwh"), ilk, gun)
    ort = float(np.bincount(AY, ay_serisi(g["akis_m3s"]), 12) @ np.ones(12) / 365)
    can = [min(q, g.get("can_suyu_orani", 0.1) * ort) for q in akis]
    rez = g["rezervuar"] | {"baslangic_hm3": g["baslangic_hm3"]}
    rez["dusu_egrisi"] = g.get("dusu_egrisi")
    son = g.get("son_hacim_hm3")
    if son is None:
        son = _son_hacim(rez, akis, can, ort)
    proje = {
        "ad": "İşletme takvimi",
        "baslangic": f"{ilk}T00:00+03:00",
        "adim_saat": 1,
        "fiyat_tl_mwh": [x for d in f["fiyat"] for x in d],
        "santraller": [
            {
                "ad": g.get("ad") or "Santral",
                "santral": g["santral"],
                "rezervuar": rez | {"son_min_hm3": son},
                "giris_m3s": np.repeat(akis, 24).tolist(),
                "can_suyu_m3s": np.repeat(can, 24).tolist(),
            }
        ],
    }
    r = calistir(proje)
    s = r["santraller"][0]
    guc = np.reshape(s["guc"], (gun, 24))
    hava = dict(zip((g.get("hava") or {}).get("tarih", []), range(10**6), strict=False))
    satirlar = []
    for i, d in enumerate(gunler):
        j = hava.get(d.isoformat())
        satirlar.append(
            {
                "tarih": d.isoformat(),
                "yagis_mm": g["hava"]["yagis_mm"][j] if j is not None else None,
                "sicaklik": g["hava"]["sicaklik"][j] if j is not None else None,
                "gelen_m3s": akis[i],
                "fiyat_tl_mwh": float(np.mean(f["fiyat"][i])),
                "enerji_mwh": float(guc[i].sum()),
                "gelir_tl": float(np.sum(s["gelir"][24 * i : 24 * i + 24])),
                "calisma_saati": int((guc[i] > 1e-6).sum()),
                "araliklar": _araliklar(guc[i]),
                "son_hacim_hm3": s["hacim"][24 * i + 23],
                "savak_hm3": float(np.sum(s["savak"][24 * i : 24 * i + 24]) * 0.0036),
            }
        )
    return {
        "gunler": satirlar,
        "sonuc": r,
        "proje": proje,
        "fiyat_kaynagi": f["kaynak"],
        "uyari": f["uyari"],
        "son_hacim_hm3": son,
    }


def _son_hacim(rez: dict, akis: list[float], can: list[float], ort: float) -> float:
    """Dönem sonunda istenen hacim. Kurak mevsimde akışın ortalamadan eksiği depodan karşılanır,
    ama kullanılabilir hacim en az 120 güne yayılır. Bol suda hacim en az korunur."""
    gelen = sum(akis) / len(akis)
    gun = len(akis)
    bas = rez["baslangic_hm3"]
    cekis = min(max(0.0, ort - gelen) * gun * 0.0864, (bas - rez["min_hm3"]) * gun / 120)
    acik = max(0.0, sum(c - q for c, q in zip(can, akis, strict=True)) * 0.0864)
    return max(rez["min_hm3"], bas - max(cekis, acik))


def _araliklar(guc) -> list[list[int]]:
    """Çalışılan saat aralıkları: [[başlangıç, bitiş], ...]."""
    acik = [bool(x > 1e-6) for x in guc]
    sonuc = []
    for saat, a in enumerate(acik):
        if a and (saat == 0 or not acik[saat - 1]):
            sonuc.append([saat, saat + 1])
        elif a:
            sonuc[-1][1] = saat + 1
    return sonuc


def bugun() -> str:
    """Türkiye'de bugünün tarihi."""
    return (datetime.now(fiyat.TR)).date().isoformat()
