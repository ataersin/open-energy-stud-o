"""Yeni baraj gölünün dolması ve yüzeyinden buharlaşan su.

Kurallar ve kaynaklar: docs/kararlar/0043-gol.md
"""

import math

import numpy as np

from hesplan.denetim import SenaryoHatasi
from hesplan.havza import AY_GUN, SICAKLIK_DUSUSU

GUN_FARKI_C = 12.0  # günün en yüksek ve en düşük sıcaklığı arasındaki fark, kabul
GOL_KATSAYISI = 1.05  # sığ su yüzeyi / çim referansı (FAO-56, Tablo 12)
YILLAR = {"kurak": 0.7, "olagan": 1.0, "sulu": 1.3}  # olağan akışın katı
EN_COK_AY = 120
DILIM = 30  # bir aydaki hesap adımı


def goldeki_buharlasma_mm(sicaklik: list[float], enlem: float) -> list[float]:
    """Göl yüzeyinin aylık buharlaşması, mm/ay. Hargreaves (FAO-56, Eşitlik 52) x GOL_KATSAYISI."""
    fi, sonuc = math.radians(enlem), []
    for ay, (t, gun) in enumerate(zip(sicaklik, AY_GUN, strict=True)):
        j = 15 + 30.4 * ay
        egim = 0.409 * math.sin(2 * math.pi * j / 365 - 1.39)
        aci = math.acos(max(-1.0, min(1.0, -math.tan(fi) * math.tan(egim))))
        isinim = (  # atmosfer dışı ışınım, MJ/m2/gün
            (24 * 60 / math.pi * 0.0820 * (1 + 0.033 * math.cos(2 * math.pi * j / 365)))
            * (aci * math.sin(fi) * math.sin(egim) + math.cos(fi) * math.cos(egim) * math.sin(aci))
        )
        et0 = 0.0023 * isinim / 2.45 * max(0.0, t + 17.8) * math.sqrt(GUN_FARKI_C)
        sonuc.append(GOL_KATSAYISI * et0 * gun)
    return sonuc


def _kayip_mm(g: dict) -> tuple[list[float], list[float]]:
    """Net kayıp ve buharlaşma. Net kayıp, göl alanının birim yüzeyinde sudan eksilen, mm/ay: buharlaşma - göle yağan + eski akış.

    Suyun altında kalan toprağın dereye verdiği akış gelen suyun içinde zaten sayılıydı. Göl olunca
    o alana düşen yağışın tamamı göle girer, bu yüzden eski akış düşülür. Sulu ayda değer eksi
    olabilir: göl, toprağın vereceğinden çok su kazanır."""
    fark = SICAKLIK_DUSUSU * (g["gol_kotu_m"] - g["olcum_kotu_m"])
    buhar = goldeki_buharlasma_mm([t - fark for t in g["sicaklik"]], g["enlem"])
    eski = [
        q * gun * 86.4 / g["alan_km2"] for q, gun in zip(g["yerel_akis_m3s"], AY_GUN, strict=True)
    ]
    return [b - p + e for b, p, e in zip(buhar, g["yagis_mm"], eski, strict=True)], buhar


def dolum(g: dict) -> dict:
    """Gölün boşken dolması ve dolduktan sonra yılda kaybettiği su.

    g: egri [[kot m, hacim hm3, alan km2], ...] artan, en_az_hm3, akis_m3s (12 ay, ayların ortalaması),
    yerel_akis_m3s (yağıştan hesaplanan 12 ay), alan_km2 (yağış alanı), yagis_mm, sicaklik (12 ay),
    olcum_kotu_m, gol_kotu_m, enlem, can_suyu_orani, bas_ay (0 = ocak), dusu_m."""
    egri = np.array([[0.0, 0.0, 0.0], *g["egri"]], float)
    hacim, alan = np.maximum.accumulate(egri[:, 1]), np.maximum.accumulate(egri[:, 2])
    dolu, en_az = float(hacim[-1]), float(g["en_az_hm3"])
    if not dolu > 0:
        raise SenaryoHatasi("Göl hacmi sıfır; önce baraj yüksekliğini seçin.")
    akis = np.array(g["akis_m3s"], float)
    kayip, buhar = _kayip_mm(g)
    can = np.minimum(g["can_suyu_orani"] * akis.mean(), 0.9 * akis)

    def yuzey(v: float) -> float:
        return float(np.interp(v, hacim, alan))

    sonuc = {}
    for ad, kat in YILLAR.items():
        v, seri, ulasti = 0.0, [0.0], {"en_az_ay": None, "dolu_ay": None}
        for k in range(EN_COK_AY):
            ay = (g["bas_ay"] + k) % 12
            hm3_gun = 0.0864
            for d in range(DILIM):
                gun = AY_GUN[ay] / DILIM
                giren = (
                    max(0.0, kat * akis[ay] - min(can[ay], 0.9 * kat * akis[ay])) * hm3_gun * gun
                )
                v += giren - kayip[ay] / DILIM * yuzey(v) / 1000  # mm x km2 / 1000 = hm3
                v = min(dolu, max(0.0, v))
                for ad2, sinir in (("en_az_ay", en_az), ("dolu_ay", dolu)):
                    if ulasti[ad2] is None and v >= sinir * (1 - 1e-9):
                        ulasti[ad2] = k + (d + 1) / DILIM
            seri.append(v)
            if ulasti["dolu_ay"] is not None:
                break
        sonuc[ad] = {**ulasti, "hacim_hm3": seri}
    orta = yuzey((dolu + en_az) / 2)
    net = [k * orta / 1000 for k in kayip]
    yil_hm3 = sum(net)
    gelen = float((akis * np.array(AY_GUN)).sum() * 0.0864)
    return {
        "yillar": sonuc,
        "buharlasma_mm": buhar,
        "buharlasma_yil_mm": sum(buhar),
        "yuzey_km2": orta,
        "net_kayip_hm3": net,
        "net_kayip_yil_hm3": yil_hm3,
        "net_kayip_orani": yil_hm3 / gelen if gelen > 0 else None,
        # hm3 x 1e6 m3 x 1000 kg x 9,81 x düşü x 0,9 verim / 3,6e9 J = MWh
        "kayip_mwh": yil_hm3 * 1e9 * 9.81 * g["dusu_m"] * 0.9 / 3.6e9,
        "net_kayip_m3s": [n / (0.0864 * gun) for n, gun in zip(net, AY_GUN, strict=True)],
    }
