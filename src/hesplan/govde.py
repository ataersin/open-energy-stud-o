"""Baraj gövdesinin ön hesabı: beton ağırlıkta denge, dolguda şev, ikisinde dalga ve hava payı.

Kaynaklar ve kabuller: docs/kararlar/0025-govde-ve-karlilik.md
"""

import math

import numpy as np

from hesplan.denetim import SenaryoHatasi, _sayi
from hesplan.fizibilite import TABAN_ORANI, TEPE_M

G = 9.81
SU = 9.81  # kN/m3
VARSAYILAN = {
    "beton_kn_m3": 24.0,
    "temel_surtunme_derece": 45.0,
    "temel_kohezyon_kpa": 300.0,
    "dren_etkisi": 0.5,
    "deprem_katsayisi": 0.1,
    "taskin_yukselme_m": 1.0,
    "kuyruk_m": 0.0,
    "camur_m": 0.0,
    "camur_kn_m3": 9.0,  # su altında birim ağırlık
    "camur_surtunme_derece": 25.0,
    "zemin_tasima_kpa": 3000.0,
    "dolgu_kn_m3": 21.0,
    "dolgu_doygun_kn_m3": 22.5,
    "dolgu_surtunme_derece": 40.0,
    "ruzgar_m_s": 25.0,
    "fec_km": 3.0,
}
SINIR = {
    "beton_kn_m3": (20, 27),
    "temel_surtunme_derece": (10, 70),
    "temel_kohezyon_kpa": (0, 5000),
    "dren_etkisi": (0, 0.67),
    "deprem_katsayisi": (0, 0.6),
    "taskin_yukselme_m": (0, 30),
    "kuyruk_m": (0, 100),
    "camur_m": (0, 200),
    "camur_kn_m3": (1, 15),
    "camur_surtunme_derece": (0, 45),
    "zemin_tasima_kpa": (100, 50_000),
    "dolgu_kn_m3": (15, 26),
    "dolgu_doygun_kn_m3": (16, 27),
    "dolgu_surtunme_derece": (20, 50),
    "ruzgar_m_s": (5, 60),
    "fec_km": (0.05, 100),
}
# Durum: (ad, en az kayma güvenliği, bileşkenin orta kaç/kaçta kalacağı)
DURUM = {
    "olagan": ("Göl dolu", 2.0, 1 / 3),
    "taskin": ("Taşkın", 1.7, 1 / 2),
    "deprem": ("Göl dolu ve deprem", 1.3, 1.0),
    "bos": ("Göl boş", 1.7, 1 / 2),
}


def dalga(ruzgar_m_s: float, fec_m: float) -> tuple[float, float]:
    """Belirgin dalga yüksekliği ve boyu, m (TR-69; karadaki rüzgâr hızı)."""
    x = G * fec_m / ruzgar_m_s**2
    periyot = 0.46 * ruzgar_m_s / G * x**0.28
    return 0.0026 * ruzgar_m_s**2 / G * x**0.47, G / (2 * math.pi) * periyot**2


def tirmanma(yukseklik_m: float, boy_m: float, yatay_dusey: float) -> float:
    """Dalganın kaya kaplı yüzde tırmandığı düşey yükseklik, m."""
    return yukseklik_m / (0.4 + math.sqrt(yukseklik_m / boy_m) * yatay_dusey)


def kabarma(ruzgar_su_m_s: float, fec_m: float, derinlik_m: float) -> float:
    """Rüzgârın suyu baraja yığması, m. Zuider Zee: S = U² F / (1400 D), mil/saat, mil, ayak."""
    u, f = ruzgar_su_m_s / 0.44704, fec_m / 1609.344
    return u**2 * f / (1400 * derinlik_m / 0.3048) * 0.3048


def beton(h: float, tepe: float, taban: float, durum: str, a: dict) -> dict:
    """Dik yüzlü üçgen kesitin 1 m'lik dilimi; h temelden tepeye. Dolu göl tepenin `tepe_payi_m`
    altındadır. Kuvvetler kN, momentler mansap ucundan."""
    _, _, pay = DURUM[durum]
    w = a["beton_kn_m3"]
    # Tepe dikdörtgeni ve arkasındaki üçgen; mansap yüzü tepeden tabana düz iner
    parca = [(w * tepe * h, taban - tepe / 2, h / 2)]
    if taban > tepe:
        parca.append((w * (taban - tepe) * h / 2, 2 * (taban - tepe) / 3, h / 3))
    agirlik = sum(p[0] for p in parca)
    ayak = sum(p[0] * p[1] for p in parca)
    su = 0.0 if durum == "bos" else h - a["tepe_payi_m"]
    if durum == "taskin":  # tepeden aşan suyun derinliği sayılmaz
        su = min(h, su + a["taskin_yukselme_m"])
    kuyruk = 0.0 if durum == "bos" else min(a["kuyruk_m"], su)
    yatay = SU * (su**2 - kuyruk**2) / 2
    devirme = SU * (su**3 - kuyruk**3) / 6
    if durum != "bos":
        ka = math.tan(math.radians(45 - a["camur_surtunme_derece"] / 2)) ** 2
        c = min(a["camur_m"], h)
        yatay += ka * a["camur_kn_m3"] * c**2 / 2
        devirme += ka * a["camur_kn_m3"] * c**3 / 6
    if durum == "deprem":
        k = a["deprem_katsayisi"]
        yatay += k * agirlik + 7 / 12 * k * SU * su**2  # Westergaard, tabandan 0,4 h yukarıda
        devirme += k * sum(p[0] * p[2] for p in parca) + 7 / 12 * k * SU * su**2 * 0.4 * su

    def kaldirma(catlak):
        """Topuktan (memba) `catlak` kadar açılmış tabanda su kaldırması ve momenti."""
        if su <= 0:
            return 0.0, 0.0
        dren = min(0.1 * su, taban / 3)
        x = [0.0, catlak, taban]
        y = [su, su, kuyruk]
        if catlak < dren and a["dren_etkisi"] > 0:
            duz = su + (kuyruk - su) * (dren - catlak) / (taban - catlak)
            x.insert(2, dren)
            y.insert(2, kuyruk + (1 - a["dren_etkisi"]) * (duz - kuyruk))
        u = m = 0.0
        for x0, x1, y0, y1 in zip(x, x[1:], y, y[1:], strict=False):
            b = x1 - x0
            if b <= 0:
                continue
            f = SU * (y0 + y1) / 2 * b
            agir = b * (y0 + 2 * y1) / (3 * (y0 + y1)) if y0 + y1 > 0 else b / 2
            u, m = u + f, m + f * (taban - x0 - agir)
        return u, m

    catlak = 0.0
    for _ in range(60):
        u, um = kaldirma(0.0 if durum == "deprem" else catlak)
        n = agirlik - u
        kol = (ayak - um - devirme) / n if n > 0 else -1.0  # bileşkenin mansap ucundan uzaklığı
        basinc_boyu = min(taban, 3 * min(kol, taban - kol)) if 0 < kol < taban else 0.0
        yeni = taban - basinc_boyu if kol < taban / 2 else 0.0
        if basinc_boyu <= 0 or abs(yeni - catlak) < 1e-6 * taban:
            break
        catlak = yeni
    phi = math.tan(math.radians(a["temel_surtunme_derece"]))
    kayma = None
    if yatay > 1e-9:
        kayma = max(0.0, n * phi + a["temel_kohezyon_kpa"] * basinc_boyu) / yatay
    en_cok = 2 * n / basinc_boyu if 0 < basinc_boyu < taban else math.inf
    if basinc_boyu >= taban:
        en_cok = n / taban * (1 + 6 * abs(taban / 2 - kol) / taban)
    kenar = (1 - pay) / 2 * taban
    tasima = a["zemin_tasima_kpa"] * (4 / 3 if durum == "deprem" else 1)
    return {
        "durum": durum,
        "ad": DURUM[durum][0],
        "su_m": su,
        "agirlik_kn": agirlik,
        "kaldirma_kn": u,
        "yatay_kn": yatay,
        "kayma": kayma,
        "en_az_kayma": DURUM[durum][1],
        "devrilme": (ayak / (devirme + um)) if devirme + um > 0 else None,
        "bileske_orani": kol / taban,
        "bileske_alt": kenar / taban,
        "bileske_ust": 1 - kenar / taban,
        "gerilme_kpa": en_cok if math.isfinite(en_cok) else None,
        "catlak_orani": 1 - basinc_boyu / taban,
        "kayma_tamam": kayma is None or kayma >= DURUM[durum][1],
        "devrilme_tamam": kenar - 1e-9 <= kol <= taban - kenar + 1e-9,
        "gerilme_tamam": en_cok <= tasima,
    }


def _saglam(r) -> bool:
    return r["kayma_tamam"] and r["devrilme_tamam"] and r["gerilme_tamam"]


def sev_guvenligi(yatay_dusey: float, phi_derece: float, k: float = 0.0, oran: float = 1.0):
    """Yüzeye paralel kayan kohezyonsuz dolgu. oran: su altında doygun / batık birim ağırlık."""
    phi, e = math.tan(math.radians(phi_derece)), yatay_dusey
    return max(0.0, (e - k * oran) * phi / (1 + k * oran * e))


def _gereken_egim(phi, guvenlik, k=0.0, oran=1.0) -> float | None:
    """sev_guvenligi = guvenlik olan yatay/düşey eğim."""
    t, s = math.tan(math.radians(phi)), k * oran
    pay = t - guvenlik * s
    return (guvenlik + s * t) / pay if pay > 0 else None


def hesapla(g: dict) -> dict:
    """Gövdenin güvenliği, gereken taban veya eğim ve hava payı."""
    a = VARSAYILAN | {k: v for k, v in g.items() if v is not None}
    h, tip = a["yukseklik_m"], a.get("tip", "beton")
    _sayi("Baraj yüksekliği", h)
    if not 1 <= h <= 400:
        raise SenaryoHatasi("Baraj yüksekliği 1 ile 400 m arasında olmalı")
    for ad, (alt, ust) in SINIR.items():
        _sayi(ad, a[ad])
        if not alt <= a[ad] <= ust:
            raise SenaryoHatasi(f"{ad} {alt:g} ile {ust:g} arasında olmalı")
    tepe = TEPE_M[tip]
    egim = 0.0 if tip == "beton" else a.get("memba_egimi") or 1.9
    # Hava payı: kabarma + tırmanma; su üstünde rüzgâr karadakinden yaklaşık %20 hızlıdır
    fec = a["fec_km"] * 1000
    hs, boy = dalga(a["ruzgar_m_s"], fec)
    tir = tirmanma(hs, boy, egim) if egim else 1.5 * hs
    kab = kabarma(1.2 * a["ruzgar_m_s"], fec, max(1.0, h / 2))
    en_az = 0.9 if tip == "beton" else 1.5
    hava = max(en_az, kab + tir)
    sonuc = {
        "tip": tip,
        "yukseklik_m": h,
        "tepe_m": tepe,
        "dalga_m": hs,
        "dalga_boyu_m": boy,
        "tirmanma_m": tir,
        "kabarma_m": kab,
        "hava_payi_m": hava,
        "hava_payi_taskinli_m": hava + a["taskin_yukselme_m"],
    }
    if a.get("tepe_payi_m") is None:
        a["tepe_payi_m"] = hava + a["taskin_yukselme_m"]
    _sayi("Dolu göl ile tepe arası", a["tepe_payi_m"])
    if not 0 <= a["tepe_payi_m"] <= 50:
        raise SenaryoHatasi("Dolu göl ile tepe arası 0 ile 50 m arasında olmalı")
    toplam = h + a["tepe_payi_m"]  # temelden tepeye
    sonuc |= {"toplam_m": toplam, "tepe_payi_m": a["tepe_payi_m"]}
    if tip == "beton":
        oran = a.get("taban_orani") or TABAN_ORANI
        _sayi("Taban genişliği oranı", oran)
        if not 0.3 <= oran <= 3:
            raise SenaryoHatasi("Taban genişliği yüksekliğin 0,3 ile 3 katı arasında olmalı")

        def hepsi(o):
            return [beton(toplam, tepe, max(tepe, o * h), d, a) for d in DURUM]

        gereken = None
        for o in np.arange(0.4, 2.505, 0.01):
            if all(map(_saglam, hepsi(o))):
                gereken = round(float(o), 2)
                break
        durumlar = hepsi(oran)
        egri = []
        for o in np.linspace(0.4, 1.6, 25):
            r = beton(toplam, tepe, max(tepe, o * h), "olagan", a)
            q = beton(toplam, tepe, max(tepe, o * h), "deprem", a)
            # Devrilen kesitin kayma güvenliği anlamsızdır
            egri.append(
                [float(o)] + [x["kayma"] if x["catlak_orani"] < 1 else None for x in (r, q)]
            )
        return sonuc | {
            "taban_m": max(tepe, oran * h),
            "taban_orani": oran,
            "durumlar": durumlar,
            "guvenli": all(map(_saglam, durumlar)),
            "gereken_oran": gereken,
            "kayma_egrisi": egri,
        }
    phi, k = a["dolgu_surtunme_derece"], a["deprem_katsayisi"]
    doygun = a["dolgu_doygun_kn_m3"]
    batik = doygun / (doygun - SU)
    memba, mansap = egim, a.get("mansap_egimi") or 1.6
    for ad, x in (("Memba eğimi", memba), ("Mansap eğimi", mansap)):
        _sayi(ad, x)
        if not 1 <= x <= 8:
            raise SenaryoHatasi(f"{ad} 1 ile 8 arasında olmalı")
    durumlar = [
        ("Mansap yüzü, göl dolu", sev_guvenligi(mansap, phi), 1.5),
        ("Memba yüzü, göl dolu", sev_guvenligi(memba, phi), 1.5),
        ("Mansap yüzü, deprem", sev_guvenligi(mansap, phi, k), 1.0),
        ("Memba yüzü, deprem", sev_guvenligi(memba, phi, k, batik), 1.0),
    ]
    adaylar = {
        "mansap": [_gereken_egim(phi, 1.5), _gereken_egim(phi, 1.0, k)],
        "memba": [_gereken_egim(phi, 1.5), _gereken_egim(phi, 1.0, k, batik)],
    }
    return sonuc | {
        "memba_egimi": memba,
        "mansap_egimi": mansap,
        "taban_m": tepe + (memba + mansap) * toplam,
        "tepe_oneri_m": h / 5 + 3,  # USBR, Design of Small Dams
        "durumlar": [
            {"ad": ad, "guvenlik": x, "en_az": en, "tamam": x >= en} for ad, x, en in durumlar
        ],
        "guvenli": all(x >= en for _, x, en in durumlar),
        "gereken": {
            yuz: None if None in s else math.ceil(max(s) * 20 - 1e-9) / 20
            for yuz, s in adaylar.items()
        },
    }
