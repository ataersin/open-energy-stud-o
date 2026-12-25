"""Fiyat tahmini tutmazsa plan ne kazanır? Geçmişteki tahmin hatalarıyla kurulan fiyat yolları.

Yöntem ve sınırları: docs/kararlar/0054-fiyat-riski.md
"""

from datetime import date

import numpy as np

from hesplan import iptal
from hesplan.denetim import SenaryoHatasi
from hesplan.isletme import fiyat_tahmini, takvim

BILEN_YOL = {1: 20, 3: 12, 7: 8}  # gün: fiyatı bilen planı çözülen yol sayısı
CALISMA_ESIGI = 0.05  # plandaki en büyük güce oran
SAGLAM, BAGLI = 0.8, 0.4  # saatin en iyi planlarda çalışma payı


def fiyat_riski(g: dict, calistir) -> dict:
    """g: üretim planının girdisi. calistir: uygulamanın hesap işlevi."""
    gun = g["gun"]
    if gun not in BILEN_YOL:
        raise SenaryoHatasi("Fiyat riski 1, 3 veya 7 günlük plan için hesaplanır")
    if not g.get("ptf"):
        raise SenaryoHatasi("Fiyat riski için PTF geçmişi gerekli; ortalama fiyattan bulunamaz")
    yollar = []
    fiyat_tahmini(g["ptf"], None, date.fromisoformat(g["baslangic"]), gun, yollar)
    if len(yollar) < 10:
        raise SenaryoHatasi(
            "Tahmin hatası ölçülemiyor. Planın günleri geçmişte yoksa en az iki aylık PTF geçmişi yükleyin; "
            "fiyatı bilinen günde risk yoktur"
        )
    fiyat = np.array(yollar).reshape(len(yollar), -1)  # yol x saat
    sec = np.unique(np.linspace(0, len(yollar) - 1, BILEN_YOL[gun]).round().astype(int))
    iptal.basla(len(sec) + 1)
    plan = takvim(g, calistir)
    iptal.ilerle()
    proje, s = plan["proje"], plan["sonuc"]["santraller"][0]
    guc, beklenen = np.array(s["guc"]), np.array(plan["sonuc"]["fiyat"])
    gider = plan["sonuc"]["ozet"]["start_gideri_tl"]
    sabit = fiyat @ guc - gider
    esik = CALISMA_ESIGI * guc.max()  # yalnız suyun artığını kullanan saat çalışma sayılmaz
    calisan, bilen = np.zeros(len(guc)), np.zeros(len(sec))
    planlar = iptal.kollarda(
        lambda yol: calistir(proje | {"fiyat_tl_mwh": fiyat[yol].tolist()}), sec
    )
    for k, (yol, r) in enumerate(zip(sec, planlar, strict=True)):
        calisan += np.array(r["santraller"][0]["guc"]) > max(esik, 1e-6)
        # Değişken düşüde plan yaklaşıktır; elde daha iyisi varken kötüsü sayılmaz
        bilen[k] = max(r["ozet"]["gelir_tl"], sabit[yol])
        iptal.ilerle()
    pay = calisan / len(sec)
    kotu = np.sort(sabit)[: max(1, round(len(sabit) / 10))]
    alt, ust = np.quantile(fiyat, [0.1, 0.9], axis=0)
    kayip = float((bilen - sabit[sec]).mean())
    return {
        "tahminle_tl": float(beklenen @ guc - gider),
        "ortalama_tl": float(sabit.mean()),
        "p10_tl": float(np.quantile(sabit, 0.1)),
        "p50_tl": float(np.quantile(sabit, 0.5)),
        "p90_tl": float(np.quantile(sabit, 0.9)),
        "en_kotu_tl": float(kotu.mean()),
        "gelirler_tl": np.sort(sabit).tolist(),
        "bilen_tl": float(bilen.mean()),
        "kayip_tl": kayip,
        "yol": len(yollar),
        "bilen_yol": len(sec),
        "gun": gun,
        "ilk": g["baslangic"],
        "sentetik": bool(g["ptf"].get("sentetik")),
        "saatler": [
            {
                "fiyat": float(beklenen[t]),
                "p10": float(alt[t]),
                "p90": float(ust[t]),
                "guc_mw": float(guc[t]),
                "pay": float(pay[t]),
                "durum": _durum(guc[t] > max(esik, 1e-6), pay[t]),
            }
            for t in range(len(guc))
        ],
    }


def _durum(planda: bool, pay: float) -> str:
    if planda:
        return "saglam" if pay >= SAGLAM else "bagli" if pay >= BAGLI else "zayif"
    return "yedek" if pay >= BAGLI else "bos"
